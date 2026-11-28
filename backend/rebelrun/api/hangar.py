"""Hangar: spend credits on cosmetics and equip them."""

from __future__ import annotations

from flask import Blueprint, jsonify

from ..extensions import db, limiter
from ..schemas import HangarActionIn
from ..security import audit
from ..security.sessions import current_user, login_required
from ..services.gamification import compute_state
from ..services.hangar import HangarError, equip, hangar_state, purchase
from .common import ApiError, parse

bp = Blueprint("hangar", __name__, url_prefix="/api/hangar")


@bp.get("")
@login_required
def get_hangar():
    user = current_user()
    return jsonify(hangar_state(user, compute_state(user)))


@bp.post("/purchase")
@login_required
@limiter.limit("60 per hour")
def buy():
    user = current_user()
    body = parse(HangarActionIn)
    state = compute_state(user)
    try:
        purchase(user, body.code, state)
    except HangarError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from None
    audit.record("hangar_purchase", user.id, item=body.code)
    db.session.commit()
    return jsonify(hangar_state(user, state))


@bp.post("/equip")
@login_required
def wear():
    user = current_user()
    body = parse(HangarActionIn)
    state = compute_state(user)
    try:
        equip(user, body.code, state)
    except HangarError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from None
    db.session.commit()
    return jsonify(hangar_state(user, state))
