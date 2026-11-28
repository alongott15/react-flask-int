from datetime import UTC, date, datetime, timedelta

from rebelrun.extensions import db
from rebelrun.models import User
from rebelrun.services.geo import decode_polyline, encode_polyline, haversine_m, is_negative_split, track_stats


def _today_run_mission(plan):
    return next((w for w in plan["workouts"] if w["status"] == "today" and w["kind"] != "strength"), None)


def test_run_links_to_todays_mission_and_awards_xp(auth_client):
    plan = auth_client.make_plan(race_date="auto")
    mission = _today_run_mission(plan)
    r = auth_client.log_run(km=6, sec=2400, rpe=4, notes="  felt great  ", client_id="11111111-aaaa")
    assert r.status_code == 201
    run, reward = r.json["run"], r.json["reward"]
    assert run["notes"] == "felt great"
    assert reward["xp_gained"] > 0
    assert any(a["code"] == "first_steps" for a in reward["unlocked"])
    assert any(a["code"] == "holo_5k" for a in reward["unlocked"])
    if mission:
        assert run["workout_id"] == mission["id"]


def test_idempotent_client_id(auth_client):
    a = auth_client.log_run(km=5, client_id="22222222-bbbb")
    b = auth_client.log_run(km=5, client_id="22222222-bbbb")
    assert a.status_code == 201 and b.status_code == 200 and b.json["duplicate"] is True
    assert a.json["run"]["id"] == b.json["run"]["id"]
    assert len(auth_client.get("/api/runs").json["runs"]) == 1


def test_implausible_and_invalid_runs_rejected(auth_client):
    assert auth_client.log_run(km=30, sec=1800).status_code == 400  # 60 km/h
    future = datetime.now(UTC) + timedelta(days=2)
    assert auth_client.log_run(started=future).status_code == 400
    assert auth_client.log_run(km=-1).status_code == 400
    assert auth_client.log_run(rpe=11).status_code == 400
    assert auth_client.log_run(notes="x" * 3000).status_code == 400


def test_xp_capped_beyond_planned_distance(auth_client):
    plan = auth_client.make_plan(race_date="auto")
    mission = next(w for w in plan["workouts"] if w["kind"] in ("easy", "runwalk", "long") and w["target_distance_km"])
    planned = mission["target_distance_km"]
    started = datetime.combine(date.fromisoformat(mission["date"]), datetime.min.time()).replace(hour=10, tzinfo=UTC)
    if started > datetime.now(UTC):
        started = datetime.now(UTC)
    r = auth_client.log_run(km=planned * 3, sec=int(planned * 3 * 420), workout_id=mission["id"], started=started)
    assert r.status_code == 201
    game = auth_client.get("/api/game").json
    run_events = [e for e in game["recent_xp"] if e["reason"] == "run"]
    assert run_events[0]["amount"] <= round(planned * 1.25 * 10) + 1


def test_deleting_run_removes_xp_and_badges(auth_client):
    r = auth_client.log_run(km=10.5, sec=4000)
    assert auth_client.get("/api/game").json["xp"] > 0
    assert auth_client.delete(f"/api/runs/{r.json['run']['id']}").status_code == 200
    game = auth_client.get("/api/game").json
    assert game["xp"] == 0 and game["unlocked_codes"] == []


def test_comeback_and_distance_badges(auth_client):
    now = datetime.now(UTC)
    auth_client.log_run(km=3, sec=1200, started=now - timedelta(days=20))
    r = auth_client.log_run(km=10, sec=3900, started=now)
    codes = {a["code"] for a in r.json["reward"]["unlocked"]}
    assert {"comeback", "holo_10k", "holo_5k", "hyperspace_jump"} <= codes


def test_mission_conflict_and_relinking(auth_client):
    plan = auth_client.make_plan(race_date="auto")
    mission = next(w for w in plan["workouts"] if w["kind"] in ("easy", "runwalk"))
    a = auth_client.log_run(km=5, workout_id=mission["id"])
    assert a.status_code == 201
    b = auth_client.log_run(km=5, workout_id=mission["id"])
    assert b.status_code == 409
    rid = a.json["run"]["id"]
    r = auth_client.patch(f"/api/runs/{rid}", json={"unlink_workout": True})
    assert r.status_code == 200 and r.json["run"]["workout_id"] is None
    r = auth_client.patch(f"/api/runs/{rid}", json={"workout_id": mission["id"], "rpe": 6})
    assert r.json["run"]["workout_id"] == mission["id"] and r.json["run"]["rpe"] == 6


def test_gps_segments_compute_distance_and_ignore_pause_gaps(auth_client):
    # ~1.1 km north, then pause & teleport 5 km, then another ~1.1 km.
    seg1 = [[32.0 + i * 0.0001, 34.8, i * 3000] for i in range(100)]
    seg2 = [[32.05 + i * 0.0001, 34.8, 400000 + i * 3000] for i in range(100)]
    r = auth_client.log_run(km=2.2, sec=600, source="gps", segments=[seg1, seg2])
    assert r.status_code == 201, r.json
    run = r.json["run"]
    assert 2.1 < run["distance_km"] < 2.3
    assert run["route"] and len(run["splits"]) == 2
    assert "holo_cartographer" in {a["code"] for a in r.json["reward"]["unlocked"]}


def test_week_streak_and_heat(app, auth_client):
    plan = auth_client.make_plan(race_date="auto")
    game = auth_client.get("/api/game").json
    assert game["streak"]["current"] == 0
    assert game["heat"]["level"] == "cool"
    for d in range(5):
        auth_client.log_run(km=12, sec=4300, started=datetime.now(UTC) - timedelta(days=d))
    heat = auth_client.get("/api/game").json["heat"]
    assert heat["level"] in {"hot", "warm"}
    dash = auth_client.get("/api/dashboard").json
    assert dash["plan"]["planet"]["name"] and dash["week"]["km_done"] >= 12
    assert dash["game"]["achievements_total"] >= 25
    assert plan["summary"]["weeks"] >= 28


def test_stats_endpoint(auth_client):
    auth_client.make_plan(race_date="auto")
    auth_client.log_run(km=5.0, sec=1650)
    auth_client.log_run(km=10.2, sec=3600, started=datetime.now(UTC) - timedelta(days=2))
    s = auth_client.get("/api/stats").json
    assert len(s["weeks"]) == 16
    assert s["bests"]["5k"]["estimated_sec"] == 1650
    assert s["bests"]["10k"] is not None and s["bests"]["half"] is None


def test_export_and_delete_account(app, auth_client):
    auth_client.make_plan(race_date="auto")
    auth_client.log_run(km=5)
    exp = auth_client.get("/api/account/export")
    assert exp.status_code == 200 and exp.json["format"] == "rebelrun-export-v1" and len(exp.json["runs"]) == 1
    assert auth_client.post("/api/account/delete", json={"password": "wrong-password-xx"}).status_code == 403
    assert auth_client.post("/api/account/delete", json={"password": "nebula-runner-42-kilometres"}).status_code == 200
    assert db.session.scalar(db.select(User)) is None
    assert auth_client.get("/api/auth/me").status_code == 401


# --------------------------------------------------------------------------- geo unit tests


def test_polyline_roundtrip():
    coords = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    enc = encode_polyline(coords)
    assert enc == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    assert decode_polyline(enc) == coords


def test_haversine_and_splits():
    assert 1110 < haversine_m(0, 0, 0.01, 0) < 1113
    pts = [(0.0 + i * 0.0001, 0.0, float(i * 3), None) for i in range(300)]
    st = track_stats([pts])
    assert 3.2e3 < st.distance_m < 3.4e3 and len(st.splits) == 3
    assert is_negative_split([300, 300, 290, 280], 5000) is True
    assert is_negative_split([280, 290, 300, 300], 5000) is False
