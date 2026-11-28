"""Safe GPX parsing.

GPX is XML, and XML parsers are a classic attack surface (XXE, billion laughs).
``defusedxml`` forbids DTDs/entities outright; we also cap file size and points.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from .geo import Point, TrackStats, track_stats

MAX_GPX_BYTES = 5 * 1024 * 1024
MAX_POINTS = 100_000


class GpxError(ValueError):
    pass


@dataclass
class ParsedGpx:
    started_at: datetime
    stats: TrackStats
    avg_hr: int | None
    name: str | None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_time(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(tzinfo=None)


def parse_gpx(data: bytes) -> ParsedGpx:
    if len(data) > MAX_GPX_BYTES:
        raise GpxError("GPX file is too large (max 5 MB).")
    try:
        root = SafeET.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except DefusedXmlException as exc:
        raise GpxError("GPX file contains forbidden XML constructs.") from exc
    except SafeET.ParseError as exc:
        raise GpxError("That file isn't valid GPX.") from exc
    if _local(root.tag) != "gpx":
        raise GpxError("That file isn't a GPX track.")

    name = None
    segments_raw: list[list[tuple[float, float, datetime | None, float | None, int | None]]] = []
    count = 0
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "name" and name is None and el.text:
            name = el.text.strip()[:80]
        if tag != "trkseg":
            continue
        seg = []
        for pt in el:
            if _local(pt.tag) != "trkpt":
                continue
            count += 1
            if count > MAX_POINTS:
                raise GpxError("GPX track has too many points.")
            try:
                lat = float(pt.attrib["lat"])
                lon = float(pt.attrib["lon"])
            except (KeyError, ValueError) as exc:
                raise GpxError("GPX point is missing coordinates.") from exc
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise GpxError("GPX point has invalid coordinates.")
            t = ele = hr = None
            for child in pt.iter():
                ctag = _local(child.tag)
                if ctag == "time":
                    t = _parse_time(child.text)
                elif ctag == "ele" and child.text:
                    try:
                        ele = float(child.text)
                    except ValueError:
                        ele = None
                elif ctag == "hr" and child.text:
                    try:
                        hr = int(float(child.text))
                    except ValueError:
                        hr = None
            seg.append((lat, lon, t, ele, hr))
        if seg:
            segments_raw.append(seg)

    if not segments_raw or sum(len(s) for s in segments_raw) < 2:
        raise GpxError("No track points found in that GPX file.")
    times = [p[2] for s in segments_raw for p in s if p[2] is not None]
    if not times:
        raise GpxError("GPX track has no timestamps, so duration can't be computed. Log it manually instead.")
    t0 = min(times)
    segments: list[list[Point]] = [
        [(lat, lon, (t - t0).total_seconds() if t else None, ele) for lat, lon, t, ele, _hr in s]
        for s in segments_raw
    ]
    stats = track_stats(segments)
    hrs = [p[4] for s in segments_raw for p in s if p[4] and 30 <= p[4] <= 240]
    avg_hr = round(sum(hrs) / len(hrs)) if hrs else None
    if stats.distance_m < 50 or stats.moving_sec < 30:
        raise GpxError("That track is too short to count as a run.")
    return ParsedGpx(started_at=t0, stats=stats, avg_hr=avg_hr, name=name)
