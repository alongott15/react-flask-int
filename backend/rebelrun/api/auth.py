"""Password authentication, sessions and account security endpoints."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify

from ..extensions import db, limiter
from ..models import AuthSession, Profile, User, iso, utcnow
from ..schemas import LoginIn, PasswordChangeIn, RegisterIn
from ..security import audit
from ..security.passwords import (
    burn_hash_time,
    hash_password,
    needs_rehash,
    password_problems,
    verify_password,
)
from ..security.sessions import (
    create_session,
    current_user,
    end_current_session,
    login_required,
    revoke_all_sessions,
    revoke_session,
    session_is_valid,
)
from ..security.tokens import tokens_equal
from .common import ApiError, parse, user_dict

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def effective_registration_mode() -> str:
    mode = current_app.config["REGISTRATION_MODE"]
    if mode == "first_user":
        has_users = db.session.scalar(db.select(User.id).limit(1)) is not None
        return "closed" if has_users else "open"
    return mode if mode in {"open", "invite"} else "closed"


@bp.get("/config")
def config():
    return jsonify({"registration": effective_registration_mode(), "app_name": "Rebel Run"})


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    body = parse(RegisterIn)
    mode = effective_registration_mode()
    if mode == "closed":
        raise ApiError(403, "registration_closed", "Registration is closed on this Rebel Run base.")
    if mode == "invite" and not tokens_equal(body.invite_code, current_app.config["INVITE_CODE"]):
        raise ApiError(403, "invalid_invite", "That invite code isn't valid.")
    problems = password_problems(body.password, body.email, body.display_name)
    if problems:
        raise ApiError(400, "weak_password", problems[0], fields={"password": problems})
    if db.session.scalar(db.select(User.id).filter_by(email=body.email)):
        burn_hash_time(body.password)
        raise ApiError(409, "email_taken", "An account with that email already exists.")
    user = User(email=body.email, display_name=body.display_name, password_hash=hash_password(body.password))
    user.profile = Profile()
    db.session.add(user)
    db.session.flush()
    create_session(user, "password")
    audit.record("register", user.id)
    db.session.commit()
    return jsonify(user_dict(user)), 201


@bp.post("/login")
@limiter.limit("10 per minute;60 per hour")
def login():
    body = parse(LoginIn)
    cfg = current_app.config
    user = db.session.scalar(db.select(User).filter_by(email=body.email))
    now = utcnow()
    if user is not None and user.locked_until and user.locked_until > now:
        burn_hash_time(body.password)
        audit.record("login_locked", user.id)
        db.session.commit()
        wait = int((user.locked_until - now).total_seconds()) + 1
        raise ApiError(429, "locked", f"Too many failed attempts. Try again in {wait} seconds.", retry_after=wait)

    if not verify_password(user.password_hash if user else None, body.password):
        if user is not None:
            user.failed_login_count += 1
            over = user.failed_login_count - cfg["LOCKOUT_THRESHOLD"]
            if over >= 0:
                secs = min(cfg["LOCKOUT_BASE_SECONDS"] * (2**over), cfg["LOCKOUT_MAX_SECONDS"])
                user.locked_until = now + timedelta(seconds=secs)
            audit.record("login_failed", user.id)
            db.session.commit()
        raise ApiError(401, "invalid_credentials", "Invalid email or password.")

    user.failed_login_count = 0
    user.locked_until = None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    create_session(user, "password")
    audit.record("login", user.id, method="password")
    db.session.commit()
    return jsonify(user_dict(user))


@bp.post("/logout")
def logout():
    sess = g.get("auth_session")
    if sess is not None:
        audit.record("logout", sess.user_id)
    end_current_session()
    db.session.commit()
    return jsonify({"ok": True})


@bp.get("/me")
@login_required
def me():
    return jsonify(user_dict(current_user()))


@bp.get("/sessions")
@login_required
def list_sessions():
    user = current_user()
    now = utcnow()
    current_id = g.auth_session.id
    items = [
        {
            "id": s.id,
            "current": s.id == current_id,
            "created_at": iso(s.created_at),
            "last_seen_at": iso(s.last_seen_at),
            "user_agent": s.user_agent,
            "ip": s.ip,
            "method": s.auth_method,
        }
        for s in sorted(user.sessions, key=lambda s: s.last_seen_at, reverse=True)
        if session_is_valid(s, now)
    ]
    return jsonify({"sessions": items})


@bp.delete("/sessions/<sid>")
@login_required
def delete_session(sid: str):
    user = current_user()
    sess = db.session.scalar(db.select(AuthSession).filter_by(id=sid, user_id=user.id))
    if sess is None:
        raise ApiError(404, "not_found", "Session not found.")
    revoke_session(sess)
    if sess.id == g.auth_session.id:
        end_current_session()
    audit.record("session_revoked", user.id)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/sessions/revoke-others")
@login_required
def revoke_others():
    user = current_user()
    n = revoke_all_sessions(user, except_id=g.auth_session.id)
    audit.record("sessions_revoked", user.id, count=n)
    db.session.commit()
    return jsonify({"revoked": n})


@bp.post("/password")
@login_required
@limiter.limit("5 per hour")
def change_password():
    user = current_user()
    body = parse(PasswordChangeIn)
    if not verify_password(user.password_hash, body.current_password):
        audit.record("password_change_failed", user.id)
        db.session.commit()
        raise ApiError(403, "invalid_password", "Your current password is incorrect.")
    problems = password_problems(body.new_password, user.email, user.display_name)
    if problems:
        raise ApiError(400, "weak_password", problems[0], fields={"new_password": problems})
    user.password_hash = hash_password(body.new_password)
    revoked = revoke_all_sessions(user, except_id=g.auth_session.id)
    audit.record("password_changed", user.id, other_sessions_revoked=revoked)
    db.session.commit()
    return jsonify({"ok": True, "other_sessions_revoked": revoked})
