"""Spotify integration: OAuth (authorization code + PKCE) and a small Web API client.

* The browser never sees a Spotify token: every call is proxied by our server.
* Tokens are encrypted at rest and refreshed automatically.
* Playback control (play/pause/skip) is a Spotify Premium feature; music
  plays in the Spotify app on the phone, which we remote-control.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from typing import Any

from flask import current_app

from ..models import SpotifyLink, utcnow
from ..security.crypto import decrypt, encrypt

SCOPES = [
    "user-read-private",  # account type, to know if playback control (Premium) is available
    "user-read-playback-state",
    "user-read-currently-playing",
    "user-modify-playback-state",
    "playlist-read-private",
    "playlist-read-collaborative",
]
URI_RE = re.compile(r"^spotify:(playlist|album|track):[A-Za-z0-9]{22}$")
TIMEOUT = 8


class SpotifyError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after = status, code, message, retry_after


def configured() -> bool:
    return bool(current_app.config.get("SPOTIFY_CLIENT_ID"))


def redirect_uri() -> str:
    return current_app.config["APP_ORIGIN"].rstrip("/") + "/api/spotify/callback"


def challenge_for(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def new_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    return verifier, challenge_for(verifier)


def authorize_url(state: str, challenge: str) -> str:
    q = urllib.parse.urlencode({
        "client_id": current_app.config["SPOTIFY_CLIENT_ID"],
        "response_type": "code",
        "redirect_uri": redirect_uri(),
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
    })
    return f"{current_app.config['SPOTIFY_ACCOUNTS_BASE']}/authorize?{q}"


# --------------------------------------------------------------------------- HTTP


def _request(method: str, url: str, *, headers: dict[str, str] | None = None, form: dict[str, str] | None = None,
             body: dict[str, Any] | None = None) -> tuple[int, dict[str, str], Any]:
    """Minimal HTTPS client. Returns (status, headers, parsed JSON or None)."""
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise SpotifyError(500, "bad_url", "Refusing to call a non-HTTPS Spotify URL.")
    data = None
    hdrs = {"Accept": "application/json", **(headers or {})}
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif method in ("PUT", "POST"):
        data = b""
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)  # noqa: S310  # scheme checked above
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310  # nosec B310
            raw = resp.read()
            return resp.status, dict(resp.headers), (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw) if raw else None
        except ValueError:
            parsed = None
        return exc.code, dict(exc.headers or {}), parsed
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SpotifyError(502, "spotify_unavailable", "Couldn't reach Spotify. Try again in a moment.") from exc


def _token(form: dict[str, str]) -> dict[str, Any]:
    status, _h, data = _request("POST", f"{current_app.config['SPOTIFY_ACCOUNTS_BASE']}/api/token",
                                form={**form, "client_id": current_app.config["SPOTIFY_CLIENT_ID"]})
    if status != 200 or not isinstance(data, dict) or "access_token" not in data:
        if status == 400 and isinstance(data, dict) and data.get("error") == "invalid_grant":
            raise SpotifyError(401, "spotify_reauth", "Spotify access expired — reconnect Spotify in Settings.")
        raise SpotifyError(502, "spotify_unavailable", "Spotify sign-in failed. Try connecting again.")
    return data


def exchange_code(code: str, verifier: str) -> dict[str, Any]:
    return _token({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(),
                   "code_verifier": verifier})


def store_tokens(link: SpotifyLink, tok: dict[str, Any]) -> None:
    link.access_token_enc = encrypt(tok["access_token"])
    if tok.get("refresh_token"):
        link.refresh_token_enc = encrypt(tok["refresh_token"])
    link.expires_at = utcnow() + timedelta(seconds=max(60, int(tok.get("expires_in", 3600))) - 30)
    if tok.get("scope"):
        link.scopes = str(tok["scope"])[:400]


def _refresh(link: SpotifyLink) -> None:
    refresh_token = decrypt(link.refresh_token_enc)
    if not refresh_token:
        raise SpotifyError(401, "spotify_reauth", "Spotify access expired — reconnect Spotify in Settings.")
    store_tokens(link, _token({"grant_type": "refresh_token", "refresh_token": refresh_token}))


def _access_token(link: SpotifyLink) -> str:
    if link.expires_at <= utcnow() + timedelta(seconds=30):
        _refresh(link)
    token = decrypt(link.access_token_enc)
    if not token:
        _refresh(link)
        token = decrypt(link.access_token_enc)
    if not token:
        raise SpotifyError(401, "spotify_reauth", "Spotify access expired — reconnect Spotify in Settings.")
    return token


def api_with_token(token: str, method: str, path: str, *, params: dict[str, Any] | None = None,
                   body: dict[str, Any] | None = None) -> tuple[int, Any]:
    url = current_app.config["SPOTIFY_API_BASE"] + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    status, headers, data = _request(method, url, headers={"Authorization": f"Bearer {token}"}, body=body)
    return status, (headers, data)


def call(link: SpotifyLink, method: str, path: str, *, params: dict[str, Any] | None = None,
         body: dict[str, Any] | None = None, _retry: bool = True) -> tuple[int, Any]:
    status, (headers, data) = api_with_token(_access_token(link), method, path, params=params, body=body)
    if status == 401 and _retry:
        _refresh(link)
        return call(link, method, path, params=params, body=body, _retry=False)
    err = data.get("error") if isinstance(data, dict) else None
    reason = err.get("reason") if isinstance(err, dict) else None
    if status == 404 and path.startswith("/me/player"):
        raise SpotifyError(409, "no_device", "Open Spotify on your iPhone and start any song, then try again.")
    if status == 403 and (reason == "PREMIUM_REQUIRED" or path.startswith("/me/player")):
        raise SpotifyError(403, "premium_required", "Controlling playback needs Spotify Premium. You can still open your soundtrack in Spotify.")
    if status == 429:
        retry = int(headers.get("Retry-After", "5")) if str(headers.get("Retry-After", "5")).isdigit() else 5
        raise SpotifyError(429, "rate_limited", "Spotify asked us to slow down — try again shortly.", retry)
    if status == 401:
        raise SpotifyError(401, "spotify_reauth", "Spotify access expired — reconnect Spotify in Settings.")
    if status >= 400:
        raise SpotifyError(502, "spotify_unavailable", "Spotify didn't accept that request. Try again.")
    return status, data


# --------------------------------------------------------------------------- helpers


def _image(images: list[dict[str, Any]] | None) -> str | None:
    if not images:
        return None
    best = sorted(images, key=lambda i: abs((i.get("width") or 300) - 300))[0]
    url = best.get("url")
    return url if isinstance(url, str) and len(url) < 30000 else None


def playlists(link: SpotifyLink) -> list[dict[str, Any]]:
    _s, data = call(link, "GET", "/me/playlists", params={"limit": 50})
    out = []
    for p in (data or {}).get("items", []) or []:
        if not p or not URI_RE.match(str(p.get("uri", ""))):
            continue
        tracks = (p.get("tracks") or p.get("items") or {}).get("total") if isinstance(p.get("tracks") or p.get("items"), dict) else None
        out.append({"uri": p["uri"], "name": str(p.get("name", ""))[:120], "image": _image(p.get("images")),
                    "subtitle": f"{tracks} tracks" if tracks is not None else (p.get("owner") or {}).get("display_name")})
    return out


def search_tracks(link: SpotifyLink, q: str) -> list[dict[str, Any]]:
    _s, data = call(link, "GET", "/search", params={"q": q, "type": "track", "limit": 12})
    out = []
    for t in ((data or {}).get("tracks") or {}).get("items", []) or []:
        if not t or not URI_RE.match(str(t.get("uri", ""))):
            continue
        out.append({"uri": t["uri"], "name": str(t.get("name", ""))[:120],
                    "subtitle": ", ".join(a.get("name", "") for a in t.get("artists", []))[:120],
                    "image": _image((t.get("album") or {}).get("images"))})
    return out


def now_playing(link: SpotifyLink) -> dict[str, Any]:
    status, data = call(link, "GET", "/me/player")
    if status == 204 or not data:
        return {"active": False}
    item = data.get("item") or {}
    return {
        "active": True,
        "is_playing": bool(data.get("is_playing")),
        "device": (data.get("device") or {}).get("name"),
        "track": item.get("name"),
        "artists": ", ".join(a.get("name", "") for a in item.get("artists", [])) or None,
        "image": _image((item.get("album") or {}).get("images")),
        "uri": item.get("uri"),
        "progress_ms": data.get("progress_ms"),
        "duration_ms": item.get("duration_ms"),
    }


def play(link: SpotifyLink, uri: str, shuffle: bool = False) -> None:
    if not URI_RE.match(uri):
        raise SpotifyError(400, "bad_uri", "That isn't a Spotify playlist, album or track.")
    body = {"uris": [uri]} if uri.startswith("spotify:track:") else {"context_uri": uri}
    call(link, "PUT", "/me/player/play", body=body)
    if shuffle and not uri.startswith("spotify:track:"):
        try:
            call(link, "PUT", "/me/player/shuffle", params={"state": "true"})
        except SpotifyError:
            pass  # shuffle is a nicety; playback already started


def control(link: SpotifyLink, action: str) -> None:
    routes = {"pause": ("PUT", "/me/player/pause"), "resume": ("PUT", "/me/player/play"),
              "next": ("POST", "/me/player/next"), "previous": ("POST", "/me/player/previous")}
    method, path = routes[action]
    call(link, method, path)
