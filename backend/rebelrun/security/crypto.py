"""Encryption at rest for third-party tokens (Fernet: AES-128-CBC + HMAC-SHA256).

The key is derived from SECRET_KEY with HKDF, so it never needs separate
storage. Rotating SECRET_KEY makes old ciphertexts unreadable, which simply
means "reconnect Spotify" — no plaintext tokens ever touch the database.
"""

from __future__ import annotations

import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from flask import current_app


def _fernet() -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"rebelrun-at-rest-v1", info=b"third-party-tokens").derive(
        current_app.config["SECRET_KEY"].encode("utf-8")
    )
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(ciphertext: str) -> str | None:
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
