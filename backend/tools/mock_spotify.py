"""A tiny local stand-in for Spotify's accounts + Web API — for development and demos only.

It lets you exercise Rebel Run's Spotify flow (consent → PKCE token exchange →
playlists → playback control → now playing) without a Spotify account or
network access. All playlists, tracks and artists are fictional.

Run:   python tools/mock_spotify.py            (listens on http://127.0.0.1:5055)
Then start the API with:
       SPOTIFY_CLIENT_ID=dev-client \
       SPOTIFY_ACCOUNTS_BASE=http://127.0.0.1:5055 \
       SPOTIFY_API_BASE=http://127.0.0.1:5055/v1  flask --app wsgi run
Production refuses to start with these overrides.
"""

from __future__ import annotations

import base64
import hashlib
import html
import secrets
import time
from urllib.parse import urlencode, urlparse

from flask import Flask, abort, jsonify, redirect, request

app = Flask(__name__)

CODES: dict[str, str] = {}  # auth code -> PKCE challenge
TOKENS: set[str] = set()
REFRESH: set[str] = set()


def cover(hue: int, glyph: str) -> str:
    svg = f"""<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120'>
<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>
<stop offset='0' stop-color='hsl({hue},85%,62%)'/><stop offset='1' stop-color='hsl({(hue + 60) % 360},80%,22%)'/>
</linearGradient></defs><rect width='120' height='120' fill='url(#g)'/>
<circle cx='86' cy='34' r='18' fill='rgba(255,255,255,.25)'/>
<text x='14' y='100' font-family='Arial' font-weight='700' font-size='30' fill='white'>{glyph}</text></svg>"""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def sid(seed: str) -> str:
    return base64.b32encode(hashlib.sha256(seed.encode()).digest()).decode().replace("=", "")[:22].replace("O", "Q")


TRACKS = [
    ("Twin Sun Rise", "The Nebula Collective", 20), ("Sandstorm Stride", "Dune Echo", 35),
    ("Frozen Cadence", "Glacier Lines", 195), ("Ridge Runner", "Canopy Club", 130),
    ("Magma Pulse", "Foundry Lights", 12), ("Cloud City Drift", "Aerin Strings", 285),
    ("Wall at 32", "The Couriers", 48), ("Power Surge", "Nova Riot", 330),
    ("Second Wind", "Hyperlight", 165), ("Kilometre Zero", "Orbit Unit", 220),
    ("Slow Is Smooth", "Kiri & the Scouts", 200), ("Run Walk Repeat", "Old Sabo Trio", 40),
]
TRACK_OBJS = [
    {"name": n, "uri": f"spotify:track:{sid(n)}", "duration_ms": 180000 + i * 7000,
     "artists": [{"name": a}], "album": {"name": n, "images": [{"url": cover(h, n[:2].upper()), "width": 300, "height": 300}]}}
    for i, (n, a, h) in enumerate(TRACKS)
]
PLAYLISTS = [
    ("Dune Patrol Beats", 35, "DP", [0, 1, 11, 9]), ("Long Run Lofi", 200, "LR", [10, 2, 5, 8, 0]),
    ("Hyperspace Tempo", 300, "HT", [7, 4, 3, 8]), ("Final Jump Anthems", 45, "FJ", [6, 7, 8, 4]),
    ("Rebel Morning Mix", 160, "RM", [0, 9, 3]), ("Cooldown Nebula", 260, "CN", [5, 2, 10]),
]
PL_OBJS = [
    {"name": n, "uri": f"spotify:playlist:{sid(n)}", "images": [{"url": cover(h, g), "width": 300, "height": 300}],
     "tracks": {"total": 30 + len(idx) * 7}, "owner": {"display_name": "Alon"}, "_tracks": idx}
    for n, h, g, idx in PLAYLISTS
]
PLAYER = {"queue": [0, 1, 2], "pos": 0, "playing": False, "started": time.time(), "offset": 0.0, "active": True}


def _auth() -> None:
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    if token not in TOKENS:
        abort(401)


@app.get("/authorize")
def authorize():
    redirect_uri = request.args.get("redirect_uri", "")
    host = urlparse(redirect_uri).hostname
    if host not in ("localhost", "127.0.0.1"):
        abort(400, "redirect_uri must be local")
    q = {k: request.args.get(k, "") for k in ("redirect_uri", "state", "code_challenge")}
    scopes = "".join(f"<li>{html.escape(s)}</li>" for s in request.args.get("scope", "").split())
    return f"""<!doctype html><html><head><meta name='viewport' content='width=device-width, initial-scale=1'>
<title>Mock music service</title><style>
body{{font-family:-apple-system,system-ui,sans-serif;background:#f4f4f6;color:#222;margin:0;padding:28px 20px}}
.card{{max-width:420px;margin:0 auto;background:#fff;border-radius:16px;padding:22px;box-shadow:0 6px 24px rgba(0,0,0,.08)}}
.tag{{display:inline-block;background:#ffe9a8;color:#5a4300;border-radius:6px;padding:3px 8px;font-size:12px;font-weight:700}}
h1{{font-size:20px;margin:12px 0 6px}} li{{font-size:14px;margin:3px 0;color:#444}}
a.btn{{display:block;text-align:center;padding:13px;border-radius:10px;text-decoration:none;font-weight:700;margin-top:10px}}
.ok{{background:#222;color:#fff}} .no{{background:#eee;color:#333}}</style></head><body><div class='card'>
<span class='tag'>LOCAL MOCK · DEVELOPMENT ONLY</span>
<h1>Allow Rebel Run to use your music account?</h1>
<p style='font-size:14px;color:#555'>This page stands in for Spotify's consent screen so the integration can be
tested offline. Rebel Run is asking for:</p><ul>{scopes}</ul>
<a class='btn ok' href='/authorize/decision?{urlencode({**q, "ok": "1"})}'>Agree</a>
<a class='btn no' href='/authorize/decision?{urlencode({**q, "ok": "0"})}'>Cancel</a></div></body></html>"""


@app.get("/authorize/decision")
def decision():
    redirect_uri = request.args.get("redirect_uri", "")
    if urlparse(redirect_uri).hostname not in ("localhost", "127.0.0.1"):
        abort(400)
    state = request.args.get("state", "")
    if request.args.get("ok") != "1":
        return redirect(f"{redirect_uri}?{urlencode({'error': 'access_denied', 'state': state})}")
    code = "mock-" + secrets.token_urlsafe(16)
    CODES[code] = request.args.get("code_challenge", "")
    return redirect(f"{redirect_uri}?{urlencode({'code': code, 'state': state})}")


@app.post("/api/token")
def token():
    f = request.form
    if f.get("grant_type") == "authorization_code":
        challenge = CODES.pop(f.get("code", ""), None)
        verifier = f.get("code_verifier", "")
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if challenge is None or challenge != expected:
            return jsonify({"error": "invalid_grant", "error_description": "PKCE verification failed"}), 400
        refresh = secrets.token_urlsafe(24)
        REFRESH.add(refresh)
    elif f.get("grant_type") == "refresh_token" and f.get("refresh_token") in REFRESH:
        refresh = None
    else:
        return jsonify({"error": "invalid_grant"}), 400
    access = secrets.token_urlsafe(24)
    TOKENS.add(access)
    body = {"access_token": access, "token_type": "Bearer", "expires_in": 3600, "scope": "mock"}
    if refresh:
        body["refresh_token"] = refresh
    return jsonify(body)


@app.get("/v1/me")
def me():
    _auth()
    return jsonify({"id": "mock-courier", "display_name": "Alon", "product": "premium"})


@app.get("/v1/me/playlists")
def playlists():
    _auth()
    return jsonify({"items": [{k: v for k, v in p.items() if not k.startswith("_")} for p in PL_OBJS]})


@app.get("/v1/search")
def search():
    _auth()
    q = request.args.get("q", "").lower()
    items = [t for t in TRACK_OBJS if q in t["name"].lower() or q in t["artists"][0]["name"].lower()] or TRACK_OBJS[:5]
    return jsonify({"tracks": {"items": items}})


def _progress() -> float:
    return PLAYER["offset"] + ((time.time() - PLAYER["started"]) if PLAYER["playing"] else 0)


@app.get("/v1/me/player")
def player():
    _auth()
    if not PLAYER["active"]:
        return "", 204
    t = TRACK_OBJS[PLAYER["queue"][PLAYER["pos"] % len(PLAYER["queue"])]]
    prog = min(int(_progress() * 1000), t["duration_ms"] - 1000)
    return jsonify({"is_playing": PLAYER["playing"], "progress_ms": prog, "item": t,
                    "device": {"name": "Alon's iPhone", "type": "Smartphone"}})


@app.put("/v1/me/player/play")
def play():
    _auth()
    body = request.get_json(silent=True) or {}
    if "context_uri" in body:
        pl = next((p for p in PL_OBJS if p["uri"] == body["context_uri"]), None)
        if pl is None:
            abort(404)
        PLAYER.update(queue=list(pl["_tracks"]), pos=0, offset=0.0)
    elif "uris" in body:
        idx = next((i for i, t in enumerate(TRACK_OBJS) if t["uri"] == body["uris"][0]), None)
        if idx is None:
            abort(404)
        PLAYER.update(queue=[idx], pos=0, offset=0.0)
    else:
        PLAYER["offset"] = _progress()
    PLAYER.update(playing=True, started=time.time(), active=True)
    return "", 204


@app.put("/v1/me/player/pause")
def pause():
    _auth()
    PLAYER.update(offset=_progress(), playing=False)
    return "", 204


@app.post("/v1/me/player/next")
def nxt():
    _auth()
    PLAYER.update(pos=PLAYER["pos"] + 1, offset=0.0, started=time.time(), playing=True)
    return "", 204


@app.post("/v1/me/player/previous")
def prev():
    _auth()
    PLAYER.update(pos=max(0, PLAYER["pos"] - 1), offset=0.0, started=time.time(), playing=True)
    return "", 204


@app.put("/v1/me/player/shuffle")
def shuffle():
    _auth()
    return "", 204


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055)  # nosec B104 - loopback only
