from datetime import timedelta

from rebelrun.extensions import db
from rebelrun.models import AuthSession, User, utcnow

from .conftest import PASSWORD, ApiClient


def test_register_sets_httponly_session_and_me_works(client):
    r = client.post("/api/auth/register", json={"email": "Pilot@Example.COM", "password": PASSWORD, "display_name": "Alon"})
    assert r.status_code == 201
    assert r.json["email"] == "pilot@example.com"
    cookies = r.headers.getlist("Set-Cookie")
    session_cookie = next(c for c in cookies if c.startswith("rebelrun_session="))
    assert "HttpOnly" in session_cookie and "SameSite=Lax" in session_cookie
    csrf_cookie = next(c for c in cookies if c.startswith("rebelrun_csrf="))
    assert "HttpOnly" not in csrf_cookie and "SameSite=Strict" in csrf_cookie
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json["display_name"] == "Alon"


def test_password_is_argon2_hashed_and_session_token_hashed(auth_client):
    user = db.session.scalar(db.select(User))
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash
    raw = auth_client.c.get_cookie("rebelrun_session").value
    sess = db.session.scalar(db.select(AuthSession))
    assert sess.token_hash != raw and len(sess.token_hash) == 64


def test_weak_and_common_passwords_rejected(client):
    for pw in ["short", "password1234", "aaaaaaaaaaaaaaaa", "maytheforcebewithyou"]:
        r = client.post("/api/auth/register", json={"email": "a@example.com", "password": pw, "display_name": "A"})
        assert r.status_code == 400, pw
        assert r.json["error"] in {"weak_password", "validation_error"}


def test_password_containing_email_rejected(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "skywalkerish@example.com", "password": "skywalkerish-rocks-123", "display_name": "S"},
    )
    assert r.status_code == 400


def test_duplicate_email(client, other_client):
    client.register()
    r = other_client.post("/api/auth/register", json={"email": "pilot@example.com", "password": PASSWORD, "display_name": "B"})
    assert r.status_code == 409


def test_unknown_fields_rejected(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "password": PASSWORD, "display_name": "A", "is_admin": True},
    )
    assert r.status_code == 400 and r.json["error"] == "validation_error"


def test_first_user_mode_closes_registration(app, client, other_client):
    app.config["REGISTRATION_MODE"] = "first_user"
    assert client.get("/api/auth/config").json["registration"] == "open"
    client.register()
    assert other_client.get("/api/auth/config").json["registration"] == "closed"
    r = other_client.post("/api/auth/register", json={"email": "b@example.com", "password": PASSWORD, "display_name": "B"})
    assert r.status_code == 403


def test_invite_mode_requires_code(app, client):
    app.config["REGISTRATION_MODE"] = "invite"
    app.config["INVITE_CODE"] = "letmein-to-the-galaxy"
    body = {"email": "b@example.com", "password": PASSWORD, "display_name": "B"}
    assert client.post("/api/auth/register", json={**body, "invite_code": "nope"}).status_code == 403
    assert client.post("/api/auth/register", json={**body, "invite_code": "letmein-to-the-galaxy"}).status_code == 201


def test_login_generic_errors(app, client):
    client.register()
    client.post("/api/auth/logout")
    fresh = ApiClient(app)
    bad_pw = fresh.post("/api/auth/login", json={"email": "pilot@example.com", "password": "wrong-password-123"})
    no_user = fresh.post("/api/auth/login", json={"email": "ghost@example.com", "password": "wrong-password-123"})
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json["message"] == no_user.json["message"]
    ok = fresh.post("/api/auth/login", json={"email": "PILOT@example.com", "password": PASSWORD})
    assert ok.status_code == 200


def test_lockout_after_repeated_failures(app, client):
    client.register()
    client.post("/api/auth/logout")
    for _ in range(app.config["LOCKOUT_THRESHOLD"]):
        assert client.post("/api/auth/login", json={"email": "pilot@example.com", "password": "nope-nope-nope"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers
    user = db.session.scalar(db.select(User))
    user.locked_until = utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD}).status_code == 200
    assert db.session.scalar(db.select(User)).failed_login_count == 0


def test_logout_revokes_server_side(app, auth_client):
    raw = auth_client.c.get_cookie("rebelrun_session").value
    assert auth_client.post("/api/auth/logout").status_code == 200
    replay = app.test_client()
    replay.set_cookie("rebelrun_session", raw)
    assert replay.get("/api/auth/me").status_code == 401


def test_idle_and_absolute_expiry(auth_client):
    sess = db.session.scalar(db.select(AuthSession))
    sess.last_seen_at = utcnow() - timedelta(days=30)
    db.session.commit()
    assert auth_client.get("/api/auth/me").status_code == 401

    auth_client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    sess = db.session.scalar(db.select(AuthSession).filter(AuthSession.revoked_at.is_(None)).order_by(AuthSession.created_at.desc()))
    sess.expires_at = utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert auth_client.get("/api/auth/me").status_code == 401


def test_password_change_revokes_other_sessions(app, auth_client):
    second = ApiClient(app)
    assert second.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD}).status_code == 200
    r = auth_client.post("/api/auth/password", json={"current_password": "wrong-one-12345", "new_password": "a-brand-new-hyperdrive-key"})
    assert r.status_code == 403
    r = auth_client.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "a-brand-new-hyperdrive-key"})
    assert r.status_code == 200 and r.json["other_sessions_revoked"] == 1
    assert second.get("/api/auth/me").status_code == 401
    assert auth_client.get("/api/auth/me").status_code == 200


def test_session_listing_and_revocation(app, auth_client):
    second = ApiClient(app)
    second.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    sessions = auth_client.get("/api/auth/sessions").json["sessions"]
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    other = next(s for s in sessions if not s["current"])
    assert auth_client.delete(f"/api/auth/sessions/{other['id']}").status_code == 200
    assert second.get("/api/auth/me").status_code == 401
