import io
from datetime import UTC, datetime, timedelta

from rebelrun.services.ics import _fold

GPX_TMPL = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <trk><name>Morning Run</name><trkseg>
{points}
  </trkseg></trk>
</gpx>"""


def make_gpx(n=400, step_deg=0.00005, dt=3, start=None):
    start = start or (datetime.now(UTC) - timedelta(hours=3)).replace(microsecond=0)
    pts = []
    for i in range(n):
        t = (start + timedelta(seconds=i * dt)).strftime("%Y-%m-%dT%H:%M:%SZ")
        pts.append(
            f'<trkpt lat="{32.08 + i * step_deg:.6f}" lon="34.78"><ele>{10 + (i % 20)}</ele><time>{t}</time>'
            f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>150</gpxtpx:hr></gpxtpx:TrackPointExtension></extensions></trkpt>"
        )
    return GPX_TMPL.format(points="\n".join(pts)).encode()


def upload(client, data, name="run.gpx"):
    return client.post("/api/runs/import", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


def test_gpx_import(auth_client):
    r = upload(auth_client, make_gpx())
    assert r.status_code == 201, r.json
    run = r.json["run"]
    assert run["source"] == "gpx" and 2.1 < run["distance_km"] < 2.3
    assert run["avg_hr"] == 150 and run["elevation_gain_m"] > 0 and run["notes"] == "Morning Run"
    again = upload(auth_client, make_gpx(start=datetime.fromisoformat(run["started_at"].replace("Z", "+00:00"))))
    assert again.status_code in (200, 201)


def test_gpx_duplicate_upload_is_idempotent(auth_client):
    data = make_gpx()
    assert upload(auth_client, data).status_code == 201
    r = upload(auth_client, data)
    assert r.status_code == 200 and r.json["duplicate"] is True


def test_gpx_xxe_rejected(auth_client):
    xxe = b"""<?xml version="1.0"?>
<!DOCTYPE gpx [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<gpx><trk><trkseg><trkpt lat="1" lon="1"><name>&xxe;</name></trkpt></trkseg></trk></gpx>"""
    r = upload(auth_client, xxe)
    assert r.status_code == 400 and b"root:" not in r.data


def test_gpx_billion_laughs_rejected(auth_client):
    bomb = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>
<gpx>&lol2;</gpx>"""
    assert upload(auth_client, bomb).status_code == 400


def test_gpx_bad_inputs(auth_client):
    assert upload(auth_client, b"not xml at all").status_code == 400
    assert upload(auth_client, make_gpx(), name="run.exe").status_code == 400
    assert upload(auth_client, b"<svg></svg>").status_code == 400
    bike = make_gpx(step_deg=0.0004)  # ~44 m every 3 s = 53 km/h
    assert upload(auth_client, bike).status_code == 400


def test_calendar_feed_lifecycle(app, auth_client):
    auth_client.make_plan(race_date="auto")
    r = auth_client.post("/api/account/calendar")
    url = r.json["url"].replace("http://localhost", "")
    assert r.json["webcal_url"].startswith("webcal://")
    feed = app.test_client().get(url)  # no cookies: token is the credential
    assert feed.status_code == 200 and feed.mimetype == "text/calendar"
    body = feed.data.decode()
    assert body.count("BEGIN:VEVENT") > 50 and "BEGIN:VALARM" in body
    assert all(len(line.encode()) <= 75 for line in body.split("\r\n"))
    # rotate: old link dies
    auth_client.post("/api/account/calendar")
    assert app.test_client().get(url).status_code == 404
    auth_client.delete("/api/account/calendar")
    assert app.test_client().get("/cal/not-a-valid-token.ics").status_code == 404


def test_ics_folding_handles_multibyte():
    line = "SUMMARY:" + "🚀" * 40
    folded = _fold(line)
    assert all(len(part.encode()) <= 75 for part in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == line
