"""Recovery check-ins: a readiness score and plain-language coaching advice.

This is deliberately conservative: pain that changes how you move always means
rest, and recurring pain recommends seeing a professional. It is guidance, not
medical advice.
"""

from __future__ import annotations

from typing import Any

from ..models import CheckIn
from .lore import QUALITY_KINDS

HARD_KINDS = QUALITY_KINDS | {"long", "race"}


def readiness(c: CheckIn) -> int:
    score = (c.sleep - 1) / 4 * 35 + (c.energy - 1) / 4 * 30 + (5 - c.soreness) / 4 * 35
    if c.pain:
        score = min(score, 30)
    return round(score)


def level(c: CheckIn) -> str:
    score = readiness(c)
    if c.pain or score < 45:
        return "red"
    if score < 70:
        return "amber"
    return "green"


def advice(today: CheckIn | None, recent: list[CheckIn], mission_kind: str | None, mission_title: str | None,
           heat: str) -> dict[str, Any]:
    """Coaching advice for today. `recent` is newest-first and includes today."""
    if today is None:
        return {
            "level": None, "suggest": None, "headline": "Run a med-bay scan",
            "text": "30 seconds: sleep, soreness, energy. BX-42 will tune today's advice.",
        }
    lvl = level(today)
    hard = mission_kind in HARD_KINDS
    mission = mission_title or "today's mission"
    pain_days = sum(1 for c in recent[:5] if c.pain)
    extra = " Prioritise 8 hours of sleep tonight." if today.sleep <= 2 else ""

    if today.pain:
        text = ("Pain that changes how you move is a stop sign. Skip running today, rest, and see how it feels "
                "tomorrow.")
        if pain_days >= 3:
            text += " You've flagged pain on 3 of your last 5 scans — please get it checked by a physio or doctor."
        return {"level": "red", "suggest": "rest", "headline": "Med-bay orders: rest", "text": text}
    if lvl == "red":
        if hard:
            return {"level": "red", "suggest": "easy", "headline": "Low charge — downgrade today",
                    "text": f"Readiness is low. Swap {mission} for rest or a gentle 20-minute jog — the plan has "
                            f"room for it.{extra}"}
        return {"level": "red", "suggest": "easy", "headline": "Low charge — keep it gentle",
                "text": f"Readiness is low. If you run, keep it short and truly easy, or take a rest day.{extra}"}
    if lvl == "amber":
        if hard:
            return {"level": "amber", "suggest": "go-easy", "headline": "Partial charge",
                    "text": f"Fly {mission}, but cap the effort and skip the last rep if your form fades.{extra}"}
        return {"level": "amber", "suggest": "go", "headline": "Partial charge",
                "text": f"An easy run will help — keep it conversational and enjoy it.{extra}"}
    if heat == "hot":
        return {"level": "green", "suggest": "go-easy", "headline": "Feeling good — but load spiked",
                "text": "Readiness is good, yet this week's load is far above normal. Keep today controlled."}
    return {"level": "green", "suggest": "go", "headline": "All systems green",
            "text": "Fly the mission as planned." if mission_kind else "Enjoy your rest day — you're recovering well."}


def checkin_dict(c: CheckIn) -> dict[str, Any]:
    return {
        "date": c.date.isoformat(),
        "sleep": c.sleep,
        "soreness": c.soreness,
        "energy": c.energy,
        "pain": c.pain,
        "note": c.note,
        "readiness": readiness(c),
        "level": level(c),
    }
