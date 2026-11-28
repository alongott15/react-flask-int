"""Passkeys (WebAuthn): sign in with Face ID / Touch ID.

Passkeys are phishing-resistant: the private key never leaves the iPhone's
Secure Enclave (synced via iCloud Keychain), and signatures are bound to this
site's origin. Challenges are single-use, expire after 5 minutes and are bound
to the browser via an httpOnly cookie.
"""

from __future__ import annotations

import json
from datetime import timedelta
from urllib.parse import urlparse

from flask import Blueprint, current_app, jsonify, request
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from ..extensions import db, limiter
from ..models import PasskeyCredential, User, WebAuthnChallenge, iso, utcnow
from ..schemas import PasskeyLoginVerifyIn, PasskeyRegisterOptionsIn, PasskeyRegisterVerifyIn
from ..security import audit
from ..security.passwords import verify_password
from ..security.sessions import create_session, current_user, login_required
from ..security.tokens import hash_token, random_token
from .common import ApiError, parse, user_dict

bp = Blueprint("passkeys", __name__, url_prefix="/api/auth/passkeys")

CHALLENGE_TTL = timedelta(minutes=5)
MAX_PASSKEYS = 10


def _rp_id() -> str:
    return urlparse(current_app.config["APP_ORIGIN"]).hostname or "localhost"


def _cookie_name() -> str:
    return "__Host-rebelrun_wa" if current_app.config["COOKIE_SECURE"] else "rebelrun_wa"


def _store_challenge(challenge: bytes, purpose: str, user_id: str | None) -> str:
    handle = random_token(32)
    # Opportunistic cleanup of expired challenges.
    db.session.execute(db.delete(WebAuthnChallenge).where(WebAuthnChallenge.expires_at < utcnow()))
    db.session.add(
        WebAuthnChallenge(
            handle_hash=hash_token(handle), user_id=user_id, purpose=purpose,
            challenge=challenge, expires_at=utcnow() + CHALLENGE_TTL,
        )
    )
    return handle


def _pop_challenge(purpose: str, user_id: str | None) -> bytes:
    handle = request.cookies.get(_cookie_name())
    if not handle:
        raise ApiError(400, "challenge_missing", "Passkey request expired. Please try again.")
    row = db.session.scalar(db.select(WebAuthnChallenge).filter_by(handle_hash=hash_token(handle)))
    if row is None:
        raise ApiError(400, "challenge_missing", "Passkey request expired. Please try again.")
    db.session.delete(row)  # single use, whatever happens next
    db.session.flush()
    if row.purpose != purpose or row.expires_at < utcnow() or row.user_id != user_id:
        db.session.commit()
        raise ApiError(400, "challenge_invalid", "Passkey request expired. Please try again.")
    return row.challenge


def _with_challenge_cookie(payload: dict, handle: str):
    resp = jsonify(payload)
    resp.set_cookie(
        _cookie_name(), handle, max_age=int(CHALLENGE_TTL.total_seconds()), path="/",
        secure=current_app.config["COOKIE_SECURE"], httponly=True, samesite="Strict",
    )
    return resp


def _clear_challenge_cookie(resp):
    resp.delete_cookie(_cookie_name(), path="/", secure=current_app.config["COOKIE_SECURE"], httponly=True, samesite="Strict")
    return resp


# --------------------------------------------------------------------------- registration


@bp.post("/register/options")
@login_required
@limiter.limit("10 per hour")
def register_options():
    user = current_user()
    body = parse(PasskeyRegisterOptionsIn)
    if not verify_password(user.password_hash, body.password):
        audit.record("passkey_add_denied", user.id)
        db.session.commit()
        raise ApiError(403, "invalid_password", "Confirm with your current password to add a passkey.")
    if len(user.passkeys) >= MAX_PASSKEYS:
        raise ApiError(400, "too_many_passkeys", f"You can register up to {MAX_PASSKEYS} passkeys.")
    opts = generate_registration_options(
        rp_id=_rp_id(),
        rp_name=current_app.config["WEBAUTHN_RP_NAME"],
        user_id=user.webauthn_user_handle,
        user_name=user.email,
        user_display_name=user.display_name,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c.credential_id) for c in user.passkeys],
    )
    handle = _store_challenge(opts.challenge, "register", user.id)
    db.session.commit()
    return _with_challenge_cookie(json.loads(options_to_json(opts)), handle)


@bp.post("/register/verify")
@login_required
@limiter.limit("10 per hour")
def register_verify():
    user = current_user()
    body = parse(PasskeyRegisterVerifyIn)
    challenge = _pop_challenge("register", user.id)
    try:
        verified = verify_registration_response(
            credential=body.credential,
            expected_challenge=challenge,
            expected_rp_id=_rp_id(),
            expected_origin=current_app.config["APP_ORIGIN"],
            require_user_verification=True,
        )
    except (InvalidRegistrationResponse, ValueError, KeyError, TypeError) as exc:
        audit.record("passkey_add_failed", user.id)
        db.session.commit()
        raise ApiError(400, "passkey_invalid", "Couldn't verify that passkey. Please try again.") from exc
    if db.session.scalar(db.select(PasskeyCredential.id).filter_by(credential_id=verified.credential_id)):
        db.session.commit()
        raise ApiError(409, "passkey_exists", "That passkey is already registered.")
    transports = body.credential.get("response", {}).get("transports") or []
    pk = PasskeyCredential(
        user_id=user.id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        transports=",".join(str(t)[:16] for t in transports[:6]) or None,
        name=body.name,
        backed_up=bool(verified.credential_backed_up),
    )
    db.session.add(pk)
    audit.record("passkey_added", user.id, name=body.name)
    db.session.commit()
    return _clear_challenge_cookie(jsonify({"id": pk.id, "name": pk.name}))


# --------------------------------------------------------------------------- authentication


@bp.post("/login/options")
@limiter.limit("20 per minute")
def login_options():
    opts = generate_authentication_options(
        rp_id=_rp_id(),
        allow_credentials=[],  # discoverable credentials: no username needed
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    handle = _store_challenge(opts.challenge, "login", None)
    db.session.commit()
    return _with_challenge_cookie(json.loads(options_to_json(opts)), handle)


@bp.post("/login/verify")
@limiter.limit("20 per minute")
def login_verify():
    body = parse(PasskeyLoginVerifyIn)
    challenge = _pop_challenge("login", None)
    cred = body.credential
    try:
        raw_id = base64url_to_bytes(str(cred.get("rawId") or cred.get("id") or ""))
    except Exception as exc:  # noqa: BLE001
        db.session.commit()
        raise ApiError(400, "passkey_invalid", "Couldn't verify that passkey.") from exc
    pk = db.session.scalar(db.select(PasskeyCredential).filter_by(credential_id=raw_id))
    if pk is None:
        db.session.commit()
        raise ApiError(401, "passkey_unknown", "That passkey isn't registered here. Sign in with your password.")
    user_handle = cred.get("response", {}).get("userHandle")
    if user_handle:
        try:
            if base64url_to_bytes(user_handle) != pk.user.webauthn_user_handle:
                raise ValueError("user handle mismatch")
        except Exception as exc:  # noqa: BLE001
            db.session.commit()
            raise ApiError(401, "passkey_invalid", "Couldn't verify that passkey.") from exc
    try:
        verified = verify_authentication_response(
            credential=cred,
            expected_challenge=challenge,
            expected_rp_id=_rp_id(),
            expected_origin=current_app.config["APP_ORIGIN"],
            credential_public_key=pk.public_key,
            credential_current_sign_count=pk.sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, ValueError, KeyError, TypeError) as exc:
        audit.record("passkey_login_failed", pk.user_id)
        db.session.commit()
        raise ApiError(401, "passkey_invalid", "Couldn't verify that passkey.") from exc
    pk.sign_count = verified.new_sign_count
    pk.last_used_at = utcnow()
    user: User = pk.user
    user.failed_login_count = 0
    user.locked_until = None
    create_session(user, "passkey")
    audit.record("login", user.id, method="passkey")
    db.session.commit()
    return _clear_challenge_cookie(jsonify(user_dict(user)))


# --------------------------------------------------------------------------- management


@bp.get("")
@login_required
def list_passkeys():
    user = current_user()
    return jsonify(
        {
            "passkeys": [
                {"id": p.id, "name": p.name, "created_at": iso(p.created_at), "last_used_at": iso(p.last_used_at),
                 "backed_up": p.backed_up}
                for p in sorted(user.passkeys, key=lambda p: p.created_at)
            ]
        }
    )


@bp.delete("/<pid>")
@login_required
def delete_passkey(pid: str):
    user = current_user()
    pk = db.session.scalar(db.select(PasskeyCredential).filter_by(id=pid, user_id=user.id))
    if pk is None:
        raise ApiError(404, "not_found", "Passkey not found.")
    if not user.password_hash and len(user.passkeys) <= 1:
        raise ApiError(400, "last_credential", "You can't remove your only way to sign in.")
    db.session.delete(pk)
    audit.record("passkey_removed", user.id, name=pk.name)
    db.session.commit()
    return jsonify({"ok": True})
