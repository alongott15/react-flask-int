from __future__ import annotations

from datetime import UTC, datetime

import pytest

from rebelrun import create_app
from rebelrun.extensions import db

PASSWORD = "nebula-runner-42-kilometres"


class ApiClient:
    """Test client that behaves like the real frontend: echoes the CSRF cookie."""

    def __init__(self, app):
        self.app = app
        self.c = app.test_client()
        self.c.get("/api/auth/config")

    def csrf(self) -> str | None:
        ck = self.c.get_cookie("rebelrun_csrf")
        return ck.value if ck else None

    def _h(self, headers):
        h = {"X-CSRF-Token": self.csrf() or ""}
        h.update(headers or {})
        return h

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, json=None, headers=None, **kw):
        return self.c.post(url, json=json, headers=self._h(headers), **kw)

    def patch(self, url, json=None, headers=None, **kw):
        return self.c.patch(url, json=json, headers=self._h(headers), **kw)

    def delete(self, url, headers=None, **kw):
        return self.c.delete(url, headers=self._h(headers), **kw)

    def register(self, email="pilot@example.com", password=PASSWORD, name="Pilot"):
        r = self.post("/api/auth/register", json={"email": email, "password": password, "display_name": name})
        assert r.status_code == 201, r.json
        return r.json

    def make_plan(self, race_date="2027-09-12", ability="returning", days=4, lr_day=5):
        from datetime import date, timedelta

        # Always ~30 weeks out from the real "today" so tests don't rot.
        race = (date.today() + timedelta(weeks=30)).isoformat() if race_date == "auto" else race_date
        r = self.post(
            "/api/plan",
            json={"race_date": race, "ability": ability, "days_per_week": days, "long_run_day": lr_day},
        )
        assert r.status_code == 201, r.json
        return r.json

    def log_run(self, km=5.0, sec=1800, started=None, **extra):
        started = started or datetime.now(UTC)
        body = {"started_at": started.isoformat(), "distance_km": km, "duration_sec": sec, **extra}
        return self.post("/api/runs", json=body)


@pytest.fixture
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return ApiClient(app)


@pytest.fixture
def other_client(app):
    return ApiClient(app)


@pytest.fixture
def auth_client(client):
    client.register()
    return client
