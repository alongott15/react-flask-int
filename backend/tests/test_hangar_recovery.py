from datetime import timedelta

from rebelrun.extensions import db
from rebelrun.models import CheckIn, User
from rebelrun.services.gamification import user_today


def _earn(client, km=21.2, sec=8400):
    """One half-marathon run: ~1,400 XP (Pilot rank) → ~350 credits."""
    r = client.log_run(km=km, sec=sec)
    assert r.status_code == 201, r.json
    return r.json["reward"]


def _item(state, code):
    return next(i for i in state["items"] if i["code"] == code)


def test_hangar_starts_with_free_loadout(auth_client):
    h = auth_client.get("/api/hangar").json
    assert h["credits"] == {"earned": 0, "spent": 0, "balance": 0}
    assert h["loadout"]["hull"] == "scout" and h["loadout"]["title_name"] == "Recruit"
    assert _item(h, "blade_violet")["owned"] and _item(h, "hull_scout")["equipped"]
    assert not _item(h, "paint_sand")["owned"]
    assert _item(h, "hull_interceptor")["locked_reason"].startswith("Requires rank")
    assert "Dunerra" in _item(h, "droid_dune")["locked_reason"]


def test_credits_are_earned_from_training_and_shown_in_rewards(auth_client):
    reward = _earn(auth_client)
    assert reward["credits_gained"] == reward["xp_total"] // 4 > 0
    h = auth_client.get("/api/hangar").json
    assert h["credits"]["balance"] == reward["xp_total"] // 4


def test_purchase_rules(auth_client):
    _earn(auth_client)
    balance = auth_client.get("/api/hangar").json["credits"]["balance"]
    assert balance >= 200
    # free items can't be bought, locked items can't be bought
    assert auth_client.post("/api/hangar/purchase", json={"code": "hull_scout"}).status_code == 400
    assert auth_client.post("/api/hangar/purchase", json={"code": "hull_interceptor"}).json["error"] == "locked"
    assert auth_client.post("/api/hangar/purchase", json={"code": "droid_dune"}).status_code == 403
    assert auth_client.post("/api/hangar/purchase", json={"code": "nope_nothing"}).status_code == 404
    assert auth_client.post("/api/hangar/purchase", json={"code": "../etc"}).status_code == 400
    # a legit purchase spends credits exactly once
    r = auth_client.post("/api/hangar/purchase", json={"code": "paint_sand"})
    assert r.status_code == 200, r.json
    assert r.json["credits"]["spent"] == 200 and _item(r.json, "paint_sand")["owned"]
    assert auth_client.post("/api/hangar/purchase", json={"code": "paint_sand"}).status_code == 409
    # not enough left for an expensive item
    r = auth_client.post("/api/hangar/purchase", json={"code": "blade_solar"})
    assert r.status_code in (402, 403)


def test_equip_requires_ownership(auth_client):
    _earn(auth_client)
    assert auth_client.post("/api/hangar/equip", json={"code": "paint_midnight"}).status_code == 403
    auth_client.post("/api/hangar/purchase", json={"code": "paint_sand"})
    r = auth_client.post("/api/hangar/equip", json={"code": "paint_sand"})
    assert r.status_code == 200 and r.json["loadout"]["paint"] == "sand"
    assert auth_client.post("/api/hangar/equip", json={"code": "title_dune"}).status_code == 403
    me = auth_client.get("/api/auth/me").json
    assert me["profile"]["ship"]["paint"] == "sand"


def test_achievement_titles_unlock_for_free(auth_client):
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    auth_client.log_run(km=3, sec=1200, started=now - timedelta(days=15))
    auth_client.log_run(km=3, sec=1200, started=now)  # 15-day gap → Comeback Pilot
    r = auth_client.post("/api/hangar/equip", json={"code": "title_comeback"})
    assert r.status_code == 200 and r.json["loadout"]["title_name"] == "Comeback Pilot"


def test_premium_blade_needs_unlock_even_via_profile(auth_client):
    assert auth_client.patch("/api/profile", json={"blade_color": "solar"}).status_code == 403
    assert auth_client.patch("/api/profile", json={"blade_color": "violet"}).json["profile"]["blade_color"] == "violet"
    assert auth_client.patch("/api/profile", json={"blade_color": "rainbow"}).status_code == 400


def test_hangar_is_per_user(client, other_client):
    client.register("a@example.com", name="A")
    _earn(client)
    client.post("/api/hangar/purchase", json={"code": "paint_sand"})
    other_client.register("b@example.com", name="B")
    h = other_client.get("/api/hangar").json
    assert h["credits"]["spent"] == 0 and not _item(h, "paint_sand")["owned"]


# ----------------------------------------------------------------- recovery


def test_checkin_upsert_readiness_and_xp(auth_client):
    r = auth_client.c.put("/api/checkins/today", json={"sleep": 5, "soreness": 1, "energy": 5},
                          headers={"X-CSRF-Token": auth_client.csrf()})
    assert r.status_code == 200, r.json
    assert r.json["today"]["readiness"] == 100 and r.json["today"]["level"] == "green"
    assert r.json["reward"]["xp_gained"] == 10
    # editing today's scan doesn't double-award XP or create a second row
    r = auth_client.c.put("/api/checkins/today", json={"sleep": 2, "soreness": 4, "energy": 2, "note": " legs heavy "},
                          headers={"X-CSRF-Token": auth_client.csrf()})
    assert r.json["reward"]["xp_gained"] == 0
    assert r.json["today"]["level"] == "red" and r.json["today"]["note"] == "legs heavy"
    assert "sleep" in r.json["advice"]["text"].lower()
    assert len(auth_client.get("/api/checkins").json["recent"]) == 1


def test_pain_means_rest(auth_client):
    r = auth_client.c.put("/api/checkins/today", json={"sleep": 5, "soreness": 2, "energy": 5, "pain": True},
                          headers={"X-CSRF-Token": auth_client.csrf()})
    assert r.json["today"]["readiness"] <= 30
    assert r.json["advice"]["suggest"] == "rest"


def test_recurring_pain_recommends_professional(app, auth_client):
    user = db.session.scalar(db.select(User))
    today = user_today(user)
    for d in (1, 2):
        user.checkins.append(CheckIn(date=today - timedelta(days=d), sleep=3, soreness=3, energy=3, pain=True))
    db.session.commit()
    r = auth_client.c.put("/api/checkins/today", json={"sleep": 3, "soreness": 3, "energy": 3, "pain": True},
                          headers={"X-CSRF-Token": auth_client.csrf()})
    assert "physio" in r.json["advice"]["text"]


def test_checkin_validation_and_csrf(auth_client):
    h = {"X-CSRF-Token": auth_client.csrf()}
    assert auth_client.c.put("/api/checkins/today", json={"sleep": 6, "soreness": 1, "energy": 3}, headers=h).status_code == 400
    assert auth_client.c.put("/api/checkins/today", json={"sleep": 3, "soreness": 1, "energy": 3, "date": "2020-01-01"},
                             headers=h).status_code == 400
    assert auth_client.c.put("/api/checkins/today", json={"sleep": 3, "soreness": 1, "energy": 3}).status_code == 403


def test_medbay_achievement(app, auth_client):
    user = db.session.scalar(db.select(User))
    today = user_today(user)
    for d in range(1, 7):
        user.checkins.append(CheckIn(date=today - timedelta(days=d), sleep=4, soreness=2, energy=4))
    db.session.commit()
    r = auth_client.c.put("/api/checkins/today", json={"sleep": 4, "soreness": 2, "energy": 4},
                          headers={"X-CSRF-Token": auth_client.csrf()})
    assert "medbay_7" in {a["code"] for a in r.json["reward"]["unlocked"]}


def test_checkins_are_private(client, other_client):
    client.register("a@example.com", name="A")
    client.c.put("/api/checkins/today", json={"sleep": 1, "soreness": 5, "energy": 1, "note": "secret"},
                 headers={"X-CSRF-Token": client.csrf()})
    other_client.register("b@example.com", name="B")
    assert other_client.get("/api/checkins").json["recent"] == []


def test_dashboard_includes_recovery_loadout_and_credits(auth_client):
    auth_client.make_plan(race_date="auto")
    d = auth_client.get("/api/dashboard").json
    assert d["recovery"]["today"] is None and d["recovery"]["advice"]["headline"]
    assert d["loadout"]["droid"] == "classic"
    assert "balance" in d["game"]["credits"] and isinstance(d["game"]["unlocked_codes"], list)
    assert d["plan"]["planet"]["ally"] == "sabo" and d["plan"]["planet"]["boss_code"] == "grusk"


# ----------------------------------------------------------------- story


def test_story_progress(auth_client):
    assert auth_client.post("/api/story/seen", json={"code": "arrive_dunerra"}).json["story_seen"] == ["arrive_dunerra"]
    assert auth_client.post("/api/story/seen", json={"code": "arrive_dunerra"}).json["story_seen"] == ["arrive_dunerra"]
    assert auth_client.post("/api/story/seen", json={"code": "<script>"}).status_code == 400
    assert auth_client.post("/api/story/seen", json={"code": "x" * 50}).status_code == 400
    assert auth_client.get("/api/auth/me").json["profile"]["story_seen"] == ["arrive_dunerra"]


def test_boss_names_match_story(auth_client):
    plan = auth_client.make_plan(race_date="auto")
    titles = {w["title"] for w in plan["workouts"] if w["kind"] == "long"}
    assert "Boss: Sandlord Grusk" in titles and "Boss: Admiral Vorrhal" in titles
