"""Daily recovery check-ins ("med-bay scans")."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from flask import Blueprint, jsonify

from ..extensions import db
from ..models import CheckIn, Plan, PlannedWorkout, User
from ..schemas import CheckInIn
from ..security.sessions import current_user, login_required
from ..services import lore
from ..services.gamification import compute_state, diff_states, user_today
from ..services.recovery import advice, checkin_dict
from .common import parse

bp = Blueprint("recovery", __name__, url_prefix="/api/checkins")


def recovery_block(user: User, heat: str) -> dict[str, Any]:
    today = user_today(user)
    recent = db.session.scalars(
        db.select(CheckIn)
        .filter(CheckIn.user_id == user.id, CheckIn.date > today - timedelta(days=14))
        .order_by(CheckIn.date.desc())
    ).all()
    todays = next((c for c in recent if c.date == today), None)
    mission = db.session.scalars(
        db.select(PlannedWorkout)
        .join(Plan)
        .filter(PlannedWorkout.user_id == user.id, PlannedWorkout.date == today, Plan.active.is_(True),
                PlannedWorkout.kind.in_(lore.RUN_KINDS), PlannedWorkout.status != "skipped")
    ).first()
    return {
        "today": checkin_dict(todays) if todays else None,
        "advice": advice(todays, list(recent), mission.kind if mission else None, mission.title if mission else None, heat),
        "recent": [checkin_dict(c) for c in recent],
    }


@bp.get("")
@login_required
def get_checkins():
    user = current_user()
    state = compute_state(user)
    return jsonify(recovery_block(user, state["heat"]["level"]))


@bp.put("/today")
@login_required
def put_today():
    user = current_user()
    body = parse(CheckInIn)
    before = compute_state(user)
    today = user_today(user)
    c = db.session.scalar(db.select(CheckIn).filter_by(user_id=user.id, date=today))
    if c is None:
        c = CheckIn(date=today, sleep=body.sleep, soreness=body.soreness, energy=body.energy)
        user.checkins.append(c)
    c.sleep, c.soreness, c.energy, c.pain, c.note = body.sleep, body.soreness, body.energy, body.pain, body.note
    db.session.flush()
    after = compute_state(user)
    db.session.commit()
    return jsonify({**recovery_block(user, after["heat"]["level"]), "reward": diff_states(before, after)})
