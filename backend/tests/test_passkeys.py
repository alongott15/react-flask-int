"""End-to-end WebAuthn tests using a minimal software authenticator (ES256, 'none' attestation)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from .conftest import PASSWORD, ApiClient

ORIGIN = "http://localhost"
RP_ID = "localhost"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SoftAuthenticator:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.sign_count = 0
        self.user_handle: bytes | None = None

    def _cose(self) -> bytes:
        nums = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})

    def create(self, options: dict, origin: str = ORIGIN) -> dict:
        self.user_handle = unb64u(options["user"]["id"])
        client_data = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": origin,
                                  "crossOrigin": False}).encode()
        rp_hash = hashlib.sha256(options["rp"]["id"].encode()).digest()
        flags = 0x01 | 0x04 | 0x40  # UP | UV | AT
        auth_data = (rp_hash + bytes([flags]) + struct.pack(">I", self.sign_count) + b"\x00" * 16
                     + struct.pack(">H", len(self.cred_id)) + self.cred_id + self._cose())
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {
            "id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
            "response": {"clientDataJSON": b64u(client_data), "attestationObject": b64u(att), "transports": ["internal", "hybrid"]},
            "clientExtensionResults": {},
        }

    def get(self, options: dict, origin: str = ORIGIN, uv: bool = True) -> dict:
        self.sign_count += 1
        client_data = json.dumps({"type": "webauthn.get", "challenge": options["challenge"], "origin": origin,
                                  "crossOrigin": False}).encode()
        rp_hash = hashlib.sha256(options["rpId"].encode()).digest()
        flags = 0x01 | (0x04 if uv else 0)
        auth_data = rp_hash + bytes([flags]) + struct.pack(">I", self.sign_count)
        sig = self.key.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
            "response": {"clientDataJSON": b64u(client_data), "authenticatorData": b64u(auth_data),
                         "signature": b64u(sig), "userHandle": b64u(self.user_handle or b"")},
            "clientExtensionResults": {},
        }


def register_passkey(client: ApiClient, auth: SoftAuthenticator) -> None:
    opts = client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD})
    assert opts.status_code == 200, opts.json
    assert opts.json["authenticatorSelection"]["residentKey"] == "required"
    assert opts.json["authenticatorSelection"]["userVerification"] == "required"
    r = client.post("/api/auth/passkeys/register/verify", json={"credential": auth.create(opts.json), "name": "iPhone"})
    assert r.status_code == 200, r.json


def test_register_and_login_with_passkey(app, auth_client):
    auth = SoftAuthenticator()
    register_passkey(auth_client, auth)
    assert auth_client.get("/api/auth/passkeys").json["passkeys"][0]["name"] == "iPhone"
    assert auth_client.get("/api/auth/me").json["passkey_count"] == 1

    fresh = ApiClient(app)
    opts = fresh.post("/api/auth/passkeys/login/options").json
    assert opts["allowCredentials"] == [] and opts["userVerification"] == "required"
    r = fresh.post("/api/auth/passkeys/login/verify", json={"credential": auth.get(opts)})
    assert r.status_code == 200, r.json
    assert fresh.get("/api/auth/me").json["email"] == "pilot@example.com"
    sessions = auth_client.get("/api/auth/sessions").json["sessions"]
    assert {s["method"] for s in sessions} == {"password", "passkey"}


def test_adding_passkey_requires_password(auth_client):
    r = auth_client.post("/api/auth/passkeys/register/options", json={"password": "wrong-password-1"})
    assert r.status_code == 403


def test_challenge_is_single_use(app, auth_client):
    auth = SoftAuthenticator()
    register_passkey(auth_client, auth)
    fresh = ApiClient(app)
    opts = fresh.post("/api/auth/passkeys/login/options").json
    cred = auth.get(opts)
    assert fresh.post("/api/auth/passkeys/login/verify", json={"credential": cred}).status_code == 200
    fresh.post("/api/auth/logout")
    replay = fresh.post("/api/auth/passkeys/login/verify", json={"credential": cred})
    assert replay.status_code == 400


def test_wrong_origin_and_missing_uv_rejected(app, auth_client):
    auth = SoftAuthenticator()
    register_passkey(auth_client, auth)
    fresh = ApiClient(app)
    opts = fresh.post("/api/auth/passkeys/login/options").json
    assert fresh.post("/api/auth/passkeys/login/verify",
                      json={"credential": auth.get(opts, origin="https://phish.example")}).status_code == 401
    opts = fresh.post("/api/auth/passkeys/login/options").json
    assert fresh.post("/api/auth/passkeys/login/verify",
                      json={"credential": auth.get(opts, uv=False)}).status_code == 401
    assert fresh.get("/api/auth/me").status_code == 401


def test_unknown_passkey_and_forged_signature(app, auth_client):
    auth = SoftAuthenticator()
    register_passkey(auth_client, auth)
    fresh = ApiClient(app)
    stranger = SoftAuthenticator()
    stranger.user_handle = b"x" * 32
    opts = fresh.post("/api/auth/passkeys/login/options").json
    assert fresh.post("/api/auth/passkeys/login/verify", json={"credential": stranger.get(opts)}).status_code == 401
    # Right credential id, wrong private key.
    stranger.cred_id = auth.cred_id
    stranger.user_handle = auth.user_handle
    opts = fresh.post("/api/auth/passkeys/login/options").json
    assert fresh.post("/api/auth/passkeys/login/verify", json={"credential": stranger.get(opts)}).status_code == 401


def test_passkey_deletion_is_scoped(app, auth_client, other_client):
    auth = SoftAuthenticator()
    register_passkey(auth_client, auth)
    pid = auth_client.get("/api/auth/passkeys").json["passkeys"][0]["id"]
    other_client.register("b@example.com", name="B")
    assert other_client.delete(f"/api/auth/passkeys/{pid}").status_code == 404
    assert auth_client.delete(f"/api/auth/passkeys/{pid}").status_code == 200
    assert auth_client.get("/api/auth/passkeys").json["passkeys"] == []
