"""Public (token-protected) calendar feed for iOS Calendar subscriptions."""

from __future__ import annotations

import re

from flask import Blueprint, Response, abort, current_app

from ..extensions import db, limiter
from ..models import Plan, PlannedWorkout, User
from ..security.tokens import hash_token
from ..services.gamification import user_today
from ..services.ics import build_calendar, feed_window_start

bp = Blueprint("calendar", __name__)
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{30,64}$")


@bp.get("/cal/<token>.ics")
@limiter.limit("120 per hour")
def feed(token: str):
    if not TOKEN_RE.match(token):
        abort(404)
    user = db.session.scalar(db.select(User).filter_by(calendar_token_hash=hash_token(token)))
    if user is None:
        abort(404)
    today = user_today(user)
    workouts = db.session.scalars(
        db.select(PlannedWorkout)
        .join(Plan)
        .filter(
            PlannedWorkout.user_id == user.id,
            Plan.active.is_(True),
            PlannedWorkout.date >= feed_window_start(today),
        )
        .order_by(PlannedWorkout.date)
        .limit(500)
    ).all()
    body = build_calendar(workouts, user.profile.reminder_time, current_app.config["APP_ORIGIN"].rstrip("/"))
    return Response(
        body,
        mimetype="text/calendar",
        headers={"Content-Disposition": 'inline; filename="rebelrun.ics"', "X-Robots-Tag": "noindex"},
    )
