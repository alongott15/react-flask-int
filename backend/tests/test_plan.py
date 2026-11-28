from datetime import date, timedelta

import pytest

from rebelrun.services.lore import RUN_KINDS
from rebelrun.services.plan_generator import MIN_WEEKS, PlanError, PlanParams, compute_paces, generate_plan

MONDAY = date(2026, 11, 30)


def _plan(**kw):
    params = {"start_date": MONDAY, "race_date": MONDAY + timedelta(weeks=28, days=6), "ability": "returning",
              "days_per_week": 4, "long_run_day": 5, **kw}
    return generate_plan(PlanParams(**params))


@pytest.mark.parametrize("ability", ["couch", "returning", "base", "trained"])
@pytest.mark.parametrize("days", [3, 4, 5, 6])
def test_long_run_progression_is_safe(ability, days):
    weeks = 36 if ability == "couch" else 28
    p = _plan(ability=ability, days_per_week=days, race_date=MONDAY + timedelta(weeks=weeks, days=6))
    weekly = [w for w in p["summary"]["weekly"] if w["phase"] not in ("foundation", "race")]
    prev = None
    for w in weekly:
        if prev and not w["cutback"] and not prev["cutback"] and w["phase"] != "taper":
            jump = w["long_run_km"] - prev["long_run_km"]
            assert jump <= max(3.0, prev["long_run_km"] * 0.16) + 0.5, (ability, days, w)
        prev = w
    # cutback weeks are actually lighter
    for i, w in enumerate(weekly):
        if w["cutback"]:
            assert w["long_run_km"] < weekly[i - 1]["long_run_km"]


@pytest.mark.parametrize("days", [3, 4, 5, 6])
def test_run_days_per_week_respected(days):
    p = _plan(days_per_week=days, ability="base")
    by_week = {}
    for w in p["workouts"]:
        if w["kind"] in RUN_KINDS:
            by_week.setdefault(w["week_index"], []).append(w)
    full_weeks = [ws for wk, ws in by_week.items() if 1 < wk < p["summary"]["weeks"]]
    assert all(len(ws) == days for ws in full_weeks)
    # never two runs on the same day
    dates = [w["date"] for w in p["workouts"] if w["kind"] in RUN_KINDS]
    assert len(dates) == len(set(dates))


def test_race_is_last_and_on_race_day():
    p = _plan()
    last = p["workouts"][-1]
    assert last["kind"] == "race"
    assert last["date"].isoformat() == p["summary"]["race_date"]
    assert last["target_distance_km"] == pytest.approx(42.195)


def test_taper_reduces_volume():
    s = _plan()["summary"]
    weekly = s["weekly"]
    peak_km = max(w["km"] for w in weekly if w["phase"] == "peak")
    tapers = [w for w in weekly if w["phase"] == "taper"]
    assert len(tapers) == 2
    assert all(t["km"] < peak_km for t in tapers)
    assert tapers[1]["km"] < tapers[0]["km"]


def test_returning_runner_starts_with_run_walk_and_reaches_30k():
    p = _plan()
    first_runs = [w for w in p["workouts"] if w["kind"] in RUN_KINDS][:3]
    assert all(w["phase"] == "foundation" for w in first_runs)
    assert any(seg["kind"] == "walk" for seg in first_runs[0]["structure"]["segments"])
    assert p["summary"]["peak_long_run_km"] >= 29
    assert p["summary"]["warnings"] == []


def test_short_timeline_warns_and_too_short_rejected():
    p = _plan(race_date=MONDAY + timedelta(weeks=14))
    assert p["summary"]["warnings"]
    with pytest.raises(PlanError):
        _plan(race_date=MONDAY + timedelta(weeks=MIN_WEEKS - 2))
    with pytest.raises(PlanError):
        _plan(race_date=MONDAY + timedelta(weeks=60))


def test_late_week_start_gets_calibration_flight():
    thursday = MONDAY + timedelta(days=3)
    p = _plan(start_date=thursday)
    first = p["workouts"][0]
    assert first["title"] == "Calibration Flight" and first["week_index"] == 0
    assert first["date"] == thursday + timedelta(days=1)
    assert all(w["date"] >= thursday for w in p["workouts"])


def test_paces_and_time_capped_long_run():
    paces = compute_paces(25 * 60)
    assert paces["easy"][0] < paces["easy"][1]
    assert 3.7 * 3600 < paces["projected_marathon_sec"] < 4.2 * 3600
    slow = _plan(recent_5k_sec=38 * 60)
    assert slow["summary"]["peak_long_run_km"] <= 28


def test_plan_api_regeneration_keeps_history(auth_client):
    plan1 = auth_client.make_plan(race_date="auto")
    today_mission = next((w for w in plan1["workouts"] if w["status"] == "today"), None)
    r = auth_client.log_run(km=5)
    assert r.status_code == 201
    preview = auth_client.post("/api/plan/preview", json={
        "race_date": (date.today() + timedelta(weeks=20)).isoformat(), "ability": "base", "days_per_week": 3, "long_run_day": 6,
    })
    assert preview.status_code == 200 and preview.json["summary"]["weeks"] >= 20
    plan2 = auth_client.make_plan(race_date=(date.today() + timedelta(weeks=24)).isoformat(), ability="base", days=3)
    assert plan2["id"] != plan1["id"]
    runs = auth_client.get("/api/runs").json["runs"]
    assert len(runs) == 1
    if today_mission:
        assert runs[0]["workout_id"] == today_mission["id"]
    me = auth_client.get("/api/auth/me").json
    assert me["profile"]["ability"] == "base" and me["profile"]["onboarded"] is True


def test_plan_api_validation(auth_client):
    r = auth_client.post("/api/plan", json={"race_date": "2020-01-01", "ability": "returning", "days_per_week": 4, "long_run_day": 5})
    assert r.status_code == 400 and r.json["error"] == "plan_error"
    r = auth_client.post("/api/plan", json={"race_date": "2027-09-01", "ability": "jedi", "days_per_week": 9, "long_run_day": 5})
    assert r.status_code == 400 and r.json["error"] == "validation_error"


def test_workout_move_skip_and_strength(auth_client):
    plan = auth_client.make_plan(race_date="auto")
    today = date.today()
    future_run = next(w for w in plan["workouts"] if w["kind"] in RUN_KINDS and date.fromisoformat(w["date"]) > today + timedelta(days=1))
    new_date = (date.fromisoformat(future_run["date"]) + timedelta(days=1)).isoformat()
    r = auth_client.patch(f"/api/workouts/{future_run['id']}", json={"date": new_date})
    assert r.status_code == 200 and r.json["date"] == new_date
    r = auth_client.patch(f"/api/workouts/{future_run['id']}", json={"date": (today - timedelta(days=1)).isoformat()})
    assert r.status_code == 400
    r = auth_client.patch(f"/api/workouts/{future_run['id']}", json={"status": "done"})
    assert r.status_code == 400  # runs are completed by logging a run
    assert auth_client.patch(f"/api/workouts/{future_run['id']}", json={"status": "skipped"}).json["status"] == "skipped"
    strength = next(w for w in plan["workouts"] if w["kind"] == "strength")
    assert auth_client.patch(f"/api/workouts/{strength['id']}", json={"status": "done"}).json["status"] == "done"
