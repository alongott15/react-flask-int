from datetime import UTC, datetime

import pytest

from rebelrun import create_app
from rebelrun.config import ProductionConfig, TestingConfig, validate_production


def test_csrf_required_for_mutations(auth_client):
    body = {"started_at": datetime.now(UTC).isoformat(), "distance_km": 5, "duration_sec": 1800}
    assert auth_client.c.post("/api/runs", json=body).status_code == 403
    assert auth_client.c.post("/api/runs", json=body, headers={"X-CSRF-Token": "forged"}).status_code == 403
    assert auth_client.post("/api/runs", json=body).status_code == 201


def test_csrf_token_bound_to_session(app, auth_client):
    # An attacker who plants their own csrf cookie+header pair still fails: the
    # token must match the one bound to the victim's server-side session.
    auth_client.c.set_cookie("rebelrun_csrf", "attacker-token")
    r = auth_client.c.post("/api/auth/logout", headers={"X-CSRF-Token": "attacker-token"})
    assert r.status_code == 403


def test_cross_origin_requests_blocked(auth_client):
    r = auth_client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = auth_client.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    r = auth_client.post("/api/auth/logout", headers={"Origin": "http://localhost"})
    assert r.status_code == 200


def test_login_csrf_protected(client):
    r = client.c.post("/api/auth/login", json={"email": "a@example.com", "password": "whatever-123456"})
    assert r.status_code == 403


def test_security_headers(client):
    r = client.get("/api/auth/config")
    h = r.headers
    assert "default-src 'self'" in h["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert "script-src 'self'" in h["Content-Security-Policy"] and "unsafe-inline" not in h["Content-Security-Policy"]
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "no-referrer"
    assert "geolocation=(self)" in h["Permissions-Policy"]
    assert h["Cache-Control"] == "no-store"


def test_secure_cookie_mode_uses_host_prefix(app):
    app.config["COOKIE_SECURE"] = True
    c = app.test_client()
    r = c.get("/api/auth/config")
    cookie = r.headers["Set-Cookie"]
    assert cookie.startswith("__Host-rebelrun_csrf=") and "Secure" in cookie


def test_requires_auth(client):
    for url in ["/api/auth/me", "/api/dashboard", "/api/runs", "/api/plan", "/api/game", "/api/account/export"]:
        r = client.get(url)
        assert r.status_code == 401, url
        assert r.json["error"] == "unauthorized"


def test_body_size_limit(auth_client):
    big = b"x" * (7 * 1024 * 1024)
    r = auth_client.post("/api/runs/import", data={"file": (__import__("io").BytesIO(big), "big.gpx")},
                         content_type="multipart/form-data")
    assert r.status_code == 413


def test_non_json_rejected(auth_client):
    r = auth_client.c.post("/api/runs", data="distance=5", headers={"X-CSRF-Token": auth_client.csrf(),
                                                                       "Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415


def test_production_refuses_insecure_config(monkeypatch):
    cfg = ProductionConfig()
    cfg.SECRET_KEY = "short"
    cfg.APP_ORIGIN = "http://rebelrun.example.com"
    with pytest.raises(RuntimeError) as exc:
        validate_production(cfg)
    assert "SECRET_KEY" in str(exc.value) and "https" in str(exc.value)


def test_production_app_boots_with_secure_config(monkeypatch, tmp_path):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "x" * 48)
    monkeypatch.setattr(ProductionConfig, "APP_ORIGIN", "https://rebelrun.example.com")
    monkeypatch.setattr(ProductionConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'p.db'}")
    app = create_app("production")
    r = app.test_client().get("/api/health")
    assert r.status_code == 200
    assert "max-age=63072000" in r.headers["Strict-Transport-Security"]
    assert "upgrade-insecure-requests" in r.headers["Content-Security-Policy"]


def test_frontend_serving_and_traversal(monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>shell</html>")
    (dist / "assets" / "app.123.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("top secret")
    monkeypatch.setattr(TestingConfig, "FRONTEND_DIST", dist)
    app = create_app("testing")
    c = app.test_client()
    assert c.get("/").data == b"<html>shell</html>"
    assert c.get("/missions/abc").data == b"<html>shell</html>"
    asset = c.get("/assets/app.123.js")
    assert asset.status_code == 200 and "immutable" in asset.headers["Cache-Control"]
    for evil in ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/missing.js"]:
        r = c.get(evil)
        assert b"top secret" not in r.data
        assert r.status_code == 404 or r.data == b"<html>shell</html>"
