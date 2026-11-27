"""Server-side sessions with httpOnly cookies, plus CSRF protection.

Why not JWTs in localStorage? Tokens readable by JavaScript can be stolen by any
XSS bug; server-side sessions are instantly revocable ("log out everywhere")
and the cookie is invisible to scripts.

* Session cookie: random 256-bit token, httpOnly, Secure, SameSite=Lax,
  ``__Host-`` prefixed in production. Only its SHA-256 hash is stored.
* CSRF: double-submit token. A readable ``csrf`` cookie must be echoed in the
  ``X-CSRF-Token`` header on every state-changing request; once logged in it
  must also match the token bound to the server-side session. On top of that,
  cross-site ``Origin`` / ``Sec-Fetch-Site`` requests are rejected outright.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from functools import wraps
from typing import TypeVar

from flask import Response, abort, current_app, g, request

from ..extensions import db
from ..models import AuthSession, User, utcnow
from .audit import client_ip, user_agent
from .tokens import hash_token, random_token, tokens_equal

F = TypeVar("F", bound=Callable)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
LAST_SEEN_RESOLUTION = timedelta(minutes=5)


def _cookie_name(base: str) -> str:
    return f"__Host-{base}" if current_app.config["COOKIE_SECURE"] else base


def session_cookie_name() -> str:
    return _cookie_name(current_app.config["SESSION_COOKIE_NAME_BASE"])


def csrf_cookie_name() -> str:
    return _cookie_name(current_app.config["CSRF_COOKIE_NAME_BASE"])


# --------------------------------------------------------------------------- sessions


def create_session(user: User, method: str) -> tuple[AuthSession, str]:
    raw = random_token(32)
    now = utcnow()
    sess = AuthSession(
        user_id=user.id,
        token_hash=hash_token(raw),
        csrf_token=random_token(32),
        auth_method=method,
        created_at=now,
        last_seen_at=now,
        expires_at=now + current_app.config["SESSION_ABSOLUTE_LIFETIME"],
        user_agent=user_agent(),
        ip=client_ip(),
    )
    db.session.add(sess)
    user.last_login_at = now
    g.new_session = (sess, raw)
    g.auth_session = sess
    g.current_user = user
    return sess, raw


def revoke_session(sess: AuthSession) -> None:
    if sess.revoked_at is None:
        sess.revoked_at = utcnow()


def revoke_all_sessions(user: User, except_id: str | None = None) -> int:
    count = 0
    for sess in user.sessions:
        if sess.id != except_id and sess.revoked_at is None:
            sess.revoked_at = utcnow()
            count += 1
    return count


def session_is_valid(sess: AuthSession, now: datetime) -> bool:
    if sess.revoked_at is not None or sess.expires_at <= now:
        return False
    return sess.last_seen_at + current_app.config["SESSION_IDLE_TIMEOUT"] > now


def load_session() -> None:
    """before_request hook: resolve the session cookie to a user."""
    g.auth_session = None
    g.current_user = None
    g.new_session = None
    g.clear_session = False
    g.issue_anon_csrf = None
    raw = request.cookies.get(session_cookie_name())
    if not raw or len(raw) > 128:
        return
    sess = db.session.scalar(db.select(AuthSession).filter_by(token_hash=hash_token(raw)))
    now = utcnow()
    if sess is None or not session_is_valid(sess, now):
        g.clear_session = True
        return
    if now - sess.last_seen_at > LAST_SEEN_RESOLUTION:
        sess.last_seen_at = now
        db.session.commit()
    g.auth_session = sess
    g.current_user = sess.user


def current_user() -> User:
    user = g.get("current_user")
    if user is None:
        abort(401)
    return user


def login_required[F: Callable](fn: F) -> F:
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if g.get("current_user") is None:
            abort(401)
        return fn(*args, **kwargs)

    return wrapper  # type: ignore[return-value]


def end_current_session() -> None:
    sess = g.get("auth_session")
    if sess is not None:
        revoke_session(sess)
    g.auth_session = None
    g.current_user = None
    g.clear_session = True


# --------------------------------------------------------------------------- CSRF


def _origin_allowed(origin: str) -> bool:
    allowed = current_app.config["ALLOWED_ORIGINS"]
    return origin.rstrip("/") in allowed


def csrf_protect() -> None:
    """before_request hook (runs after load_session)."""
    if request.method not in UNSAFE_METHODS or not request.path.startswith("/api/"):
        return
    origin = request.headers.get("Origin")
    if origin is not None and not _origin_allowed(origin):
        abort(403, description="Cross-origin request blocked.")
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        abort(403, description="Cross-site request blocked.")

    header = request.headers.get("X-CSRF-Token")
    cookie = request.cookies.get(csrf_cookie_name())
    if not tokens_equal(header, cookie):
        abort(403, description="Missing or invalid CSRF token. Reload the app and try again.")
    sess = g.get("auth_session")
    if sess is not None and not tokens_equal(header, sess.csrf_token):
        abort(403, description="CSRF token does not match your session. Reload the app and try again.")


def ensure_csrf_cookie() -> None:
    """Issue an anonymous CSRF cookie for visitors that don't have one yet."""
    if not request.cookies.get(csrf_cookie_name()) and g.get("auth_session") is None:
        g.issue_anon_csrf = random_token(32)


# --------------------------------------------------------------------------- cookies


def apply_session_cookies(response: Response) -> Response:
    """after_request hook: write/clear cookies according to what happened."""
    secure = current_app.config["COOKIE_SECURE"]
    new = g.get("new_session")
    if new is not None:
        sess, raw = new
        max_age = int(current_app.config["SESSION_ABSOLUTE_LIFETIME"].total_seconds())
        response.set_cookie(
            session_cookie_name(), raw, max_age=max_age, path="/",
            secure=secure, httponly=True, samesite="Lax",
        )
        response.set_cookie(
            csrf_cookie_name(), sess.csrf_token, max_age=max_age, path="/",
            secure=secure, httponly=False, samesite="Strict",
        )
        return response
    if g.get("clear_session"):
        response.delete_cookie(session_cookie_name(), path="/", secure=secure, httponly=True, samesite="Lax")
        anon = random_token(32)
        response.set_cookie(
            csrf_cookie_name(), anon, path="/", secure=secure, httponly=False, samesite="Strict"
        )
        return response
    anon = g.get("issue_anon_csrf")
    if anon:
        response.set_cookie(
            csrf_cookie_name(), anon, path="/", secure=secure, httponly=False, samesite="Strict"
        )
    return response
