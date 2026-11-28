"""Capture real API responses as JSON fixtures for the iOS unit tests.

    cd backend && python tools/export_ios_fixtures.py ../ios/RebelRunTests/Fixtures
"""

from __future__ import annotations

import json
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from conftest import ApiClient  # noqa: E402

from rebelrun import create_app  # noqa: E402
from rebelrun.extensions import db  # noqa: E402


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        c = ApiClient(app)

        def save(name: str, resp) -> dict:
            assert resp.status_code < 300, (name, resp.status_code, resp.json)
            (out / f"{name}.json").write_text(json.dumps(resp.json, indent=1, sort_keys=True) + "\n")
            return resp.json

        user = c.register(name="Fixture Pilot")
        (out / "user.json").write_text(json.dumps(user, indent=1, sort_keys=True) + "\n")
        save("auth_config", c.get("/api/auth/config"))
        race = (date.today() + timedelta(weeks=30)).isoformat()
        save("plan_preview", c.post("/api/plan/preview", json={"race_date": race, "ability": "returning",
                                                                "days_per_week": 4, "long_run_day": 5}))
        c.post("/api/plan", json={"race_date": race, "ability": "returning", "days_per_week": 4,
                                  "long_run_day": 5, "goal_time_sec": 4 * 3600 + 30 * 60,
                                  "recent_5k_sec": 32 * 60})
        save("plan", c.get("/api/plan"))
        start = datetime.now(UTC) - timedelta(hours=2)
        # A curved loop (straight lines get simplified away by the server).
        pts = [[32.08 + 0.003 * math.sin(i / 19), 34.78 + 0.003 * math.cos(i / 19), i * 4000] for i in range(120)]
        save("run_save", c.post("/api/runs", json={
            "started_at": start.isoformat(), "distance_km": 1.3, "duration_sec": 480, "source": "gps",
            "rpe": 4, "notes": "Fixture run", "segments": [pts[:60], pts[60:]],
        }))
        c.log_run(km=6.2, sec=2300, started=start - timedelta(days=2))
        runs = save("runs", c.get("/api/runs?limit=100"))
        save("run_detail", c.get(f"/api/runs/{runs['runs'][0]['id']}"))
        save("checkin", c.c.put("/api/checkins/today", json={"sleep": 4, "soreness": 2, "energy": 4, "pain": False},
                                headers={"X-CSRF-Token": c.csrf() or ""}))
        save("dashboard", c.get("/api/dashboard"))
        save("game", c.get("/api/game"))
        save("stats", c.get("/api/stats"))
        save("hangar", c.get("/api/hangar"))
        save("spotify_status", c.get("/api/spotify/status"))
        save("sessions", c.get("/api/auth/sessions"))
        print("wrote", len(list(out.glob("*.json"))), "fixtures to", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../ios/RebelRunTests/Fixtures")
