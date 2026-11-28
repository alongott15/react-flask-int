import base64
import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from rebelrun.config import ProductionConfig, validate_production
from rebelrun.extensions import db
from rebelrun.models import OAuthState, SpotifyLink, User, utcnow
from rebelrun.services import spotify as sp

from .conftest import PASSWORD

PLAYLIST = "spotify:playlist:" + "A" * 22
TRACK = "spotify:track:" + "B" * 22


class FakeSpotify:
    """Stands in for accounts.spotify.com + api.spotify.com."""

    def __init__(self):
        self.calls = []
        self.product = "premium"
        self.active = True
        self.access = "acc-1"
        self.refreshes = 0
        self.reject_next = False
        self.verifier = None

    def __call__(self, method, url, *, headers=None, form=None, body=None):
        self.calls.append((method, url, form, body))
        if url.endswith("/api/token"):
            assert form["client_id"] == "test-client-id"
            if form["grant_type"] == "authorization_code":
                if form["code"] != "good-code":
                    return 400, {}, {"error": "invalid_grant"}
                self.verifier = form["code_verifier"]
                return 200, {}, {"access_token": "acc-1", "refresh_token": "ref-1", "expires_in": 3600, "scope": "x"}
            assert form["refresh_token"] == "ref-1"
            self.refreshes += 1
            self.access = f"acc-r{self.refreshes}"
            return 200, {}, {"access_token": self.access, "expires_in": 3600}
        if self.reject_next:
            self.reject_next = False
            return 401, {}, {"error": {"status": 401, "message": "expired"}}
        if (headers or {}).get("Authorization") != f"Bearer {self.access}":
            return 401, {}, {"error": {"status": 401}}
        path = url.split("/v1", 1)[1]
        if path == "/me":
            return 200, {}, {"id": "courier-42", "display_name": "Alon", "product": self.product}
        if path.startswith("/me/player"):
            if self.product != "premium" and method != "GET":
                return 403, {}, {"error": {"status": 403, "reason": "PREMIUM_REQUIRED"}}
            if not self.active:
                return 404, {}, {"error": {"status": 404, "reason": "NO_ACTIVE_DEVICE"}}
            if method == "GET":
                return 200, {}, {"is_playing": True, "progress_ms": 61000, "device": {"name": "iPhone"},
                                 "item": {"name": "Hyperspace", "uri": TRACK, "duration_ms": 200000,
                                          "artists": [{"name": "Nebula Collective"}],
                                          "album": {"images": [{"url": "https://i.scdn.co/image/xyz", "width": 300}]}}}
            return 204, {}, None
        if path.startswith("/me/playlists"):
            return 200, {}, {"items": [{"uri": PLAYLIST, "name": "Long Run Lofi", "tracks": {"total": 42},
                                        "images": [{"url": "https://mosaic.scdn.co/640/abc", "width": 640}]},
                                       {"uri": "not-a-uri", "name": "junk"}]}
        if path.startswith("/search"):
            return 200, {}, {"tracks": {"items": [{"uri": TRACK, "name": "Power Surge", "artists": [{"name": "Nebula"}],
                                                   "album": {"images": []}}]}}
        return 404, {}, None


@pytest.fixture
def fake(monkeypatch):
    f = FakeSpotify()
    monkeypatch.setattr(sp, "_request", f)
    return f


def _connect(client, fake):
    r = client.post("/api/spotify/connect")
    assert r.status_code == 200, r.json
    q = parse_qs(urlparse(r.json["url"]).query)
    cb = client.get(f"/api/spotify/callback?code=good-code&state={q['state'][0]}")
    return q, cb


def test_connect_flow_uses_pkce_and_encrypts_tokens(auth_client, fake):
    assert auth_client.get("/api/spotify/status").json == {
        **auth_client.get("/api/spotify/status").json, "configured": True, "connected": False}
    q, cb = _connect(auth_client, fake)
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["test-client-id"]
    assert q["redirect_uri"] == ["http://localhost/api/spotify/callback"]
    assert "user-modify-playback-state" in q["scope"][0] and "user-read-email" not in q["scope"][0]
    assert cb.status_code == 302 and cb.headers["Location"].endswith("/settings?spotify=connected")
    # The verifier sent to Spotify matches the challenge we published.
    digest = base64.urlsafe_b64encode(hashlib.sha256(fake.verifier.encode()).digest()).rstrip(b"=").decode()
    assert digest == q["code_challenge"][0]
    link = db.session.scalar(db.select(SpotifyLink))
    assert link.display_name == "Alon" and link.product == "premium"
    assert "acc-1" not in link.access_token_enc and "ref-1" not in link.refresh_token_enc
    assert db.session.scalar(db.select(OAuthState)) is None  # single-use state consumed
    st = auth_client.get("/api/spotify/status").json
    assert st["connected"] and st["premium"] and "token" not in str(st).lower()


def test_state_is_single_use_and_user_bound(app, auth_client, other_client, fake):
    r = auth_client.post("/api/spotify/connect")
    state = parse_qs(urlparse(r.json["url"]).query)["state"][0]
    other_client.register("b@example.com", name="B")
    # another user can't complete my flow
    assert other_client.get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"].endswith("spotify=error")
    assert auth_client.get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"].endswith("spotify=connected")
    # replay fails
    assert auth_client.get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"].endswith("spotify=error")
    assert auth_client.get("/api/spotify/callback?code=x&state=forged-state-value-1234567890").headers["Location"].endswith("spotify=error")


def test_expired_state_and_denied_consent(auth_client, fake):
    r = auth_client.post("/api/spotify/connect")
    state = parse_qs(urlparse(r.json["url"]).query)["state"][0]
    row = db.session.scalar(db.select(OAuthState))
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert auth_client.get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"].endswith("spotify=error")
    r = auth_client.post("/api/spotify/connect")
    state = parse_qs(urlparse(r.json["url"]).query)["state"][0]
    assert auth_client.get(f"/api/spotify/callback?error=access_denied&state={state}").headers["Location"].endswith("spotify=denied")
    assert db.session.scalar(db.select(SpotifyLink)) is None


def test_callback_requires_login_and_connect_requires_csrf(client, fake):
    assert client.get("/api/spotify/callback?code=a&state=b").headers["Location"].endswith("/login")
    client.register()
    assert client.c.post("/api/spotify/connect").status_code == 403


def test_playlists_search_and_now_playing_are_proxied(auth_client, fake):
    _connect(auth_client, fake)
    pls = auth_client.get("/api/spotify/playlists").json["items"]
    assert pls == [{"uri": PLAYLIST, "name": "Long Run Lofi", "image": "https://mosaic.scdn.co/640/abc", "subtitle": "42 tracks"}]
    tracks = auth_client.get("/api/spotify/search?q=power").json["items"]
    assert tracks[0]["uri"] == TRACK and tracks[0]["subtitle"] == "Nebula"
    assert auth_client.get("/api/spotify/search?q=").status_code == 400
    now = auth_client.get("/api/spotify/now").json
    assert now["active"] and now["track"] == "Hyperspace" and now["device"] == "iPhone"


def test_soundtrack_settings_validation(auth_client, fake):
    _connect(auth_client, fake)
    good = {"long": {"uri": PLAYLIST, "name": "Long Run Lofi", "image": "https://evil.example/x.png"},
            "power": {"uri": TRACK, "name": "Power Surge"}, "autoplay": True}
    r = auth_client.c.put("/api/spotify/settings", json=good, headers={"X-CSRF-Token": auth_client.csrf()})
    assert r.status_code == 200 and r.json["settings"]["long"]["image"] is None  # foreign image host dropped
    bad_slot = {"long": {"uri": TRACK, "name": "x"}}
    assert auth_client.c.put("/api/spotify/settings", json=bad_slot, headers={"X-CSRF-Token": auth_client.csrf()}).status_code == 400
    bad_uri = {"easy": {"uri": "javascript:alert(1)", "name": "x"}}
    assert auth_client.c.put("/api/spotify/settings", json=bad_uri, headers={"X-CSRF-Token": auth_client.csrf()}).status_code == 400
    extra = {"autoplay": True, "token": "steal"}
    assert auth_client.c.put("/api/spotify/settings", json=extra, headers={"X-CSRF-Token": auth_client.csrf()}).status_code == 400


def test_play_and_control(auth_client, fake):
    _connect(auth_client, fake)
    assert auth_client.post("/api/spotify/play", json={"slot": "long"}).json["error"] == "no_soundtrack"
    auth_client.c.put("/api/spotify/settings", headers={"X-CSRF-Token": auth_client.csrf()},
                      json={"long": {"uri": PLAYLIST, "name": "Long Run Lofi"}, "power": {"uri": TRACK, "name": "P"}})
    assert auth_client.post("/api/spotify/play", json={"slot": "long"}).status_code == 200
    play_call = next(c for c in fake.calls if c[1].endswith("/me/player/play"))
    assert play_call[3] == {"context_uri": PLAYLIST}
    assert any("/me/player/shuffle" in c[1] for c in fake.calls)
    auth_client.post("/api/spotify/play", json={"slot": "power"})
    assert fake.calls[-1][3] == {"uris": [TRACK]}
    assert auth_client.post("/api/spotify/control", json={"action": "next"}).status_code == 200
    assert auth_client.post("/api/spotify/control", json={"action": "selfdestruct"}).status_code == 400
    fake.active = False
    r = auth_client.post("/api/spotify/play", json={"slot": "long"})
    assert r.status_code == 409 and r.json["error"] == "no_device"
    fake.active, fake.product = True, "free"
    r = auth_client.post("/api/spotify/control", json={"action": "pause"})
    assert r.status_code == 403 and r.json["error"] == "premium_required"


def test_tokens_refresh_when_expired_and_on_401(auth_client, fake):
    _connect(auth_client, fake)
    link = db.session.scalar(db.select(SpotifyLink))
    link.expires_at = utcnow() - timedelta(minutes=1)
    db.session.commit()
    assert auth_client.get("/api/spotify/now").status_code == 200 and fake.refreshes == 1
    fake.reject_next = True
    assert auth_client.get("/api/spotify/now").status_code == 200 and fake.refreshes == 2


def test_requires_connection_and_is_per_user(client, other_client, fake):
    client.register("a@example.com", name="A")
    _connect(client, fake)
    other_client.register("b@example.com", name="B")
    assert other_client.get("/api/spotify/status").json["connected"] is False
    assert other_client.get("/api/spotify/now").json["error"] == "not_connected"


def test_disconnect_export_and_account_deletion(auth_client, fake):
    _connect(auth_client, fake)
    exp = auth_client.get("/api/account/export")
    assert exp.json["spotify"]["display_name"] == "Alon" and "acc-1" not in exp.get_data(as_text=True)
    assert auth_client.post("/api/spotify/disconnect").json["connected"] is False
    _connect(auth_client, fake)
    assert auth_client.post("/api/account/delete", json={"password": PASSWORD}).status_code == 200
    assert db.session.scalar(db.select(SpotifyLink)) is None and db.session.scalar(db.select(User)) is None


def test_not_configured(app, auth_client):
    app.config["SPOTIFY_CLIENT_ID"] = ""
    assert auth_client.get("/api/spotify/status").json["configured"] is False
    assert auth_client.post("/api/spotify/connect").status_code == 503


def test_production_rejects_spotify_url_overrides():
    cfg = ProductionConfig()
    cfg.SECRET_KEY, cfg.APP_ORIGIN = "x" * 48, "https://rebelrun.example.com"
    cfg.SPOTIFY_API_BASE = "http://127.0.0.1:5055/v1"
    with pytest.raises(RuntimeError, match="SPOTIFY"):
        validate_production(cfg)


def test_csp_allows_spotify_images_only(auth_client):
    csp = auth_client.get("/api/auth/me").headers["Content-Security-Policy"]
    assert "img-src 'self' data: blob: https://*.scdn.co https://*.spotifycdn.com" in csp
    assert "connect-src 'self'" in csp and "script-src 'self'" in csp


# ----------------------------------------------------------------- native iOS flow


def test_ios_connect_uses_one_time_handoff_and_browser_binding(app, auth_client, fake):
    r = auth_client.post("/api/spotify/connect", json={"client": "ios"})
    handoff_url = r.json["url"]
    assert handoff_url.startswith("http://localhost/api/spotify/start?handoff=")
    browser = app.test_client()  # ASWebAuthenticationSession: no app session cookie
    start = browser.get(handoff_url.replace("http://localhost", ""))
    assert start.status_code == 302 and start.headers["Location"].startswith("https://accounts.spotify.test/authorize")
    assert "HttpOnly" in start.headers["Set-Cookie"] and "rebelrun_oauth=" in start.headers["Set-Cookie"]
    state = parse_qs(urlparse(start.headers["Location"]).query)["state"][0]
    # the handoff link is single use
    assert browser.get(handoff_url.replace("http://localhost", "")).headers["Location"] == "rebelrun://spotify?result=error"
    # a different browser (no binding cookie) can't complete the flow
    assert app.test_client().get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"] == "rebelrun://spotify?result=error"
    cb = browser.get(f"/api/spotify/callback?code=good-code&state={state}")
    assert cb.headers["Location"] == "rebelrun://spotify?result=connected"
    assert auth_client.get("/api/spotify/status").json["connected"] is True


def test_ios_callback_rejects_wrong_binding_cookie(app, auth_client, fake):
    url = auth_client.post("/api/spotify/connect", json={"client": "ios"}).json["url"].replace("http://localhost", "")
    browser = app.test_client()
    state = parse_qs(urlparse(browser.get(url).headers["Location"]).query)["state"][0]
    attacker = app.test_client()
    attacker.set_cookie("rebelrun_oauth", "forged-binding-value")
    assert attacker.get(f"/api/spotify/callback?code=good-code&state={state}").headers["Location"] == "rebelrun://spotify?result=error"
    assert db.session.scalar(db.select(SpotifyLink)) is None


def test_ios_denied_and_unknown_client(app, auth_client, fake):
    assert auth_client.post("/api/spotify/connect", json={"client": "android-tv"}).status_code == 400
    url = auth_client.post("/api/spotify/connect", json={"client": "ios"}).json["url"].replace("http://localhost", "")
    browser = app.test_client()
    state = parse_qs(urlparse(browser.get(url).headers["Location"]).query)["state"][0]
    assert browser.get(f"/api/spotify/callback?error=access_denied&state={state}").headers["Location"] == "rebelrun://spotify?result=denied"


def test_apple_app_site_association(app, client):
    assert client.get("/.well-known/apple-app-site-association").status_code == 404
    app.config["APPLE_APP_IDS"] = ["ABCDE12345.run.rebel.app", "bad id"]
    r = client.get("/.well-known/apple-app-site-association")
    assert r.status_code == 200 and r.mimetype == "application/json"
    assert r.json == {"webcredentials": {"apps": ["ABCDE12345.run.rebel.app"]}}
