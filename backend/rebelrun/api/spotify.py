"""Spotify: connect (OAuth + PKCE), mission soundtracks and playback remote control.

Every Spotify call is proxied here, so tokens stay server-side and the app's
Content-Security-Policy never has to allow scripts or connections to Spotify.
"""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, redirect, request

from ..extensions import db, limiter
from ..models import OAuthState, SpotifyLink, utcnow
from ..schemas import SoundtrackIn, SpotifyControlIn, SpotifyPlayIn
from ..security import audit
from ..security.crypto import decrypt, encrypt
from ..security.sessions import current_user, login_required
from ..security.tokens import hash_token, random_token, tokens_equal
from ..services import spotify as sp
from .common import ApiError, parse

bp = Blueprint("spotify", __name__, url_prefix="/api/spotify")
STATE_TTL = timedelta(minutes=10)


def _link():
    user = current_user()
    if user.spotify is None:
        raise ApiError(409, "not_connected", "Connect Spotify in Settings first.")
    return user.spotify


def _guard(fn, *args, **kwargs):
    """Run a Spotify call, persisting refreshed tokens and mapping errors to API errors."""
    try:
        result = fn(*args, **kwargs)
        db.session.commit()
        return result
    except sp.SpotifyError as exc:
        db.session.commit()  # keep any refreshed token
        extra = {"retry_after": exc.retry_after} if exc.retry_after else {}
        raise ApiError(exc.status, exc.code, exc.message, **extra) from None


def _status_dict(link: SpotifyLink | None) -> dict:
    settings = (link.settings or {}) if link else {}
    return {
        "configured": sp.configured(),
        "connected": link is not None,
        "display_name": link.display_name if link else None,
        "product": link.product if link else None,
        "premium": bool(link and link.product == "premium"),
        "settings": {
            "easy": settings.get("easy"), "long": settings.get("long"), "quality": settings.get("quality"),
            "race": settings.get("race"), "power": settings.get("power"),
            "autoplay": settings.get("autoplay", True), "shuffle": settings.get("shuffle", True),
        },
    }


@bp.get("/status")
@login_required
def status():
    return jsonify(_status_dict(current_user().spotify))


def _binding_cookie() -> str:
    return "__Host-rebelrun_oauth" if current_app.config["COOKIE_SECURE"] else "rebelrun_oauth"


@bp.post("/connect")
@login_required
@limiter.limit("20 per hour")
def connect():
    """Start the OAuth flow.

    * Web: returns Spotify's authorize URL; the callback is bound to the session cookie.
    * iOS (``{"client": "ios"}``): the app opens the flow in ASWebAuthenticationSession, which has
      its own cookie jar. We return a one-time handoff URL; opening it sets an httpOnly binding
      cookie in that browser, and the callback must present the same cookie.
    """
    if not sp.configured():
        raise ApiError(503, "not_configured", "Spotify isn't configured on this server yet (see docs/DEPLOY.md).")
    body = request.get_json(silent=True) if request.is_json else None
    client = (body or {}).get("client", "web")
    if client not in ("web", "ios"):
        raise ApiError(400, "validation_error", "Unknown client.")
    user = current_user()
    db.session.execute(db.delete(OAuthState).where(OAuthState.expires_at < utcnow()))
    verifier, challenge = sp.new_pkce()
    row = OAuthState(provider="spotify", client=client, verifier_enc=encrypt(verifier), expires_at=utcnow() + STATE_TTL)
    if client == "web":
        state = random_token(32)
        row.state_hash = hash_token(state)
        url = sp.authorize_url(state, challenge)
    else:
        handoff = random_token(32)
        row.state_hash = hash_token(random_token(32))  # placeholder until /start
        row.handoff_hash = hash_token(handoff)
        url = f"{current_app.config['APP_ORIGIN'].rstrip('/')}/api/spotify/start?handoff={handoff}"
    user.oauth_states.append(row)
    db.session.commit()
    return jsonify({"url": url})


@bp.get("/start")
@limiter.limit("30 per hour")
def start():
    """iOS only: redeem the one-time handoff, bind this browser with a cookie, go to Spotify."""
    handoff = request.args.get("handoff", "")
    row = (db.session.scalar(db.select(OAuthState).filter_by(handoff_hash=hash_token(handoff), provider="spotify"))
           if 20 <= len(handoff) <= 128 else None)
    if row is None or row.client != "ios" or row.expires_at < utcnow():
        return redirect("rebelrun://spotify?result=error")
    verifier = decrypt(row.verifier_enc)
    if not verifier:
        db.session.delete(row)
        db.session.commit()
        return redirect("rebelrun://spotify?result=error")
    state, binding = random_token(32), random_token(32)
    row.state_hash, row.binding_hash, row.handoff_hash = hash_token(state), hash_token(binding), None  # handoff is single use
    db.session.commit()
    challenge = sp.challenge_for(verifier)
    resp = redirect(sp.authorize_url(state, challenge))
    resp.set_cookie(_binding_cookie(), binding, max_age=int(STATE_TTL.total_seconds()), path="/",
                    secure=current_app.config["COOKIE_SECURE"], httponly=True, samesite="Lax")
    return resp


def _finish(row_client: str, result: str):
    if row_client == "ios":
        resp = redirect(f"rebelrun://spotify?result={result}")
        resp.delete_cookie(_binding_cookie(), path="/", secure=current_app.config["COOKIE_SECURE"], httponly=True, samesite="Lax")
        return resp
    return redirect(f"/settings?spotify={result}")


@bp.get("/callback")
@limiter.limit("30 per hour")
def callback():
    """Spotify redirects the browser here (top-level GET, so Lax cookies are sent)."""
    state = request.args.get("state", "")
    row = db.session.scalar(db.select(OAuthState).filter_by(state_hash=hash_token(state), provider="spotify")) if 20 <= len(state) <= 128 else None
    session_user = g.get("current_user")
    binding = request.cookies.get(_binding_cookie())
    fallback_client = "ios" if binding else "web"
    if row is None or row.expires_at < utcnow():
        if row is not None:
            db.session.delete(row)
            db.session.commit()
        if fallback_client == "web" and session_user is None:
            return redirect("/login")
        return _finish(fallback_client, "error")
    # Bind the callback to whoever started the flow: the web session, or the iOS browser cookie.
    if row.client == "ios":
        allowed = bool(binding and row.binding_hash and tokens_equal(hash_token(binding), row.binding_hash))
    else:
        if session_user is None:
            return redirect("/login")
        allowed = session_user.id == row.user_id
    user = row.user
    if not allowed:
        if row.client == "web" and session_user is not None:
            audit.record("spotify_connect_failed", session_user.id, reason="state")
        db.session.commit()
        return _finish(row.client, "error")
    client = row.client
    verifier = decrypt(row.verifier_enc)
    db.session.delete(row)  # single use
    if request.args.get("error") or not verifier:
        db.session.commit()
        return _finish(client, "denied")
    code = request.args.get("code", "")
    if not code or len(code) > 1024:
        db.session.commit()
        return _finish(client, "error")
    try:
        tok = sp.exchange_code(code, verifier)
        _s, (_h, me) = sp.api_with_token(tok["access_token"], "GET", "/me")
        if not isinstance(me, dict) or not me.get("id"):
            raise sp.SpotifyError(502, "spotify_unavailable", "Couldn't read your Spotify profile.")
    except sp.SpotifyError:
        audit.record("spotify_connect_failed", user.id, reason="exchange")
        db.session.commit()
        return _finish(client, "error")
    link = user.spotify or SpotifyLink(user_id=user.id, settings={})
    link.spotify_user_id = str(me["id"])[:128]
    link.display_name = (me.get("display_name") or None) and str(me["display_name"])[:120]
    link.product = (me.get("product") or None) and str(me["product"])[:20]
    sp.store_tokens(link, tok)
    if not link.refresh_token_enc:
        link.refresh_token_enc = encrypt("")
    user.spotify = link
    audit.record("spotify_connected", user.id, client=client)
    db.session.commit()
    return _finish(client, "connected")


@bp.post("/disconnect")
@login_required
def disconnect():
    user = current_user()
    if user.spotify is not None:
        db.session.delete(user.spotify)
        user.spotify = None
        audit.record("spotify_disconnected", user.id)
        db.session.commit()
    return jsonify(_status_dict(None))


@bp.get("/playlists")
@login_required
@limiter.limit("120 per hour")
def playlists():
    return jsonify({"items": _guard(sp.playlists, _link())})


@bp.get("/search")
@login_required
@limiter.limit("240 per hour")
def search():
    q = (request.args.get("q") or "").strip()
    if not 1 <= len(q) <= 100:
        raise ApiError(400, "validation_error", "Search for 1–100 characters.")
    return jsonify({"items": _guard(sp.search_tracks, _link(), q)})


@bp.put("/settings")
@login_required
def save_settings():
    link = _link()
    body = parse(SoundtrackIn)
    link.settings = body.model_dump(mode="json")
    db.session.commit()
    return jsonify(_status_dict(link))


@bp.post("/play")
@login_required
@limiter.limit("120 per hour")
def play():
    link = _link()
    body = parse(SpotifyPlayIn)
    item = (link.settings or {}).get(body.slot)
    if not item:
        raise ApiError(400, "no_soundtrack", "Pick a soundtrack for this mission type first.")
    shuffle = body.slot != "power" and (link.settings or {}).get("shuffle", True)
    _guard(sp.play, link, item["uri"], shuffle)
    return jsonify({"ok": True, "playing": item})


@bp.post("/control")
@login_required
@limiter.limit("600 per hour")
def control():
    link = _link()
    body = parse(SpotifyControlIn)
    _guard(sp.control, link, body.action)
    return jsonify({"ok": True})


@bp.get("/now")
@login_required
@limiter.limit("900 per hour")
def now():
    return jsonify(_guard(sp.now_playing, _link()))
