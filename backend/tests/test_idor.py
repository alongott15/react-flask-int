"""Broken object-level authorization (IDOR) checks: users can never touch each other's data."""


def test_users_cannot_access_each_others_data(client, other_client):
    client.register("a@example.com", name="A")
    plan_a = client.make_plan(race_date="auto")
    run_a = client.log_run(km=5).json["run"]
    workout_a = plan_a["workouts"][3]
    session_a = client.get("/api/auth/sessions").json["sessions"][0]

    other_client.register("b@example.com", name="B")
    other_client.make_plan(race_date="auto")

    assert other_client.get(f"/api/runs/{run_a['id']}").status_code == 404
    assert other_client.patch(f"/api/runs/{run_a['id']}", json={"notes": "pwned"}).status_code == 404
    assert other_client.delete(f"/api/runs/{run_a['id']}").status_code == 404
    assert other_client.get(f"/api/workouts/{workout_a['id']}").status_code == 404
    assert other_client.patch(f"/api/workouts/{workout_a['id']}", json={"status": "skipped"}).status_code == 404
    assert other_client.delete(f"/api/auth/sessions/{session_a['id']}").status_code == 404
    # Linking your run to someone else's mission is refused.
    r = other_client.log_run(km=5, workout_id=workout_a["id"])
    assert r.status_code == 404

    # Lists only ever show your own items.
    assert other_client.get("/api/runs").json["runs"] == []
    assert client.get(f"/api/runs/{run_a['id']}").json["notes"] is None
    assert client.get("/api/auth/me").status_code == 200
