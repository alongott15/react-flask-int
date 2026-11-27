"""Geometry helpers: distances, polyline encoding, splits and simplification."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_008.8

# A point is (lat, lon, t_seconds_since_start | None, elevation_m | None)
Point = tuple[float, float, float | None, float | None]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def encode_polyline(coords: Sequence[tuple[float, float]], precision: int = 5) -> str:
    factor = 10**precision
    out: list[str] = []
    prev_lat = prev_lon = 0
    for lat, lon in coords:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            v = ~(delta << 1) if delta < 0 else delta << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def decode_polyline(encoded: str, precision: int = 5) -> list[tuple[float, float]]:
    factor = 10**precision
    coords: list[tuple[float, float]] = []
    index = lat = lon = 0
    n = len(encoded)
    while index < n:
        vals = []
        for _ in range(2):
            shift = result = 0
            while True:
                if index >= n:
                    return coords
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            vals.append(~(result >> 1) if result & 1 else result >> 1)
        lat += vals[0]
        lon += vals[1]
        coords.append((lat / factor, lon / factor))
    return coords


def _perp_dist_m(p, a, b) -> float:
    """Approximate perpendicular distance using an equirectangular projection."""
    lat0 = math.radians((a[0] + b[0]) / 2)
    def xy(q):
        return (math.radians(q[1]) * math.cos(lat0) * EARTH_RADIUS_M, math.radians(q[0]) * EARTH_RADIUS_M)
    (px, py), (ax, ay), (bx, by) = xy(p), xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(coords: list[tuple[float, float]], tolerance_m: float = 4.0, max_points: int = 1500) -> list[tuple[float, float]]:
    """Iterative Ramer–Douglas–Peucker; increases tolerance until under max_points."""
    if len(coords) <= 2:
        return coords
    tol = tolerance_m
    while True:
        keep = [False] * len(coords)
        keep[0] = keep[-1] = True
        stack = [(0, len(coords) - 1)]
        while stack:
            s, e = stack.pop()
            best_d, best_i = 0.0, -1
            for i in range(s + 1, e):
                d = _perp_dist_m(coords[i], coords[s], coords[e])
                if d > best_d:
                    best_d, best_i = d, i
            if best_d > tol and best_i > 0:
                keep[best_i] = True
                stack.append((s, best_i))
                stack.append((best_i, e))
        out = [c for c, k in zip(coords, keep, strict=False) if k]
        if len(out) <= max_points:
            return out
        tol *= 1.6


@dataclass
class TrackStats:
    distance_m: float
    moving_sec: int
    elapsed_sec: int
    elevation_gain_m: float | None
    splits: list[int]
    polyline: str | None


def track_stats(segments: Sequence[Sequence[Point]], *, pause_gap_sec: float = 30.0, min_speed_mps: float = 0.4) -> TrackStats:
    """Distance, moving time, elevation gain and per-km splits over track segments.

    Distance between segments (i.e. while paused) is never counted.
    """
    distance = 0.0
    moving = 0.0
    split_marks: list[int] = []
    next_km = 1000.0
    t_first: float | None = None
    t_last: float | None = None
    gain = 0.0
    have_ele = False
    all_coords: list[tuple[float, float]] = []

    for seg in segments:
        prev = None
        ele_ref = None
        for p in seg:
            lat, lon, t, ele = p
            all_coords.append((lat, lon))
            if t is not None:
                t_first = t if t_first is None else min(t_first, t)
                t_last = t if t_last is None else max(t_last, t)
            if ele is not None:
                have_ele = True
                if ele_ref is None:
                    ele_ref = ele
                elif ele - ele_ref > 3:
                    gain += ele - ele_ref
                    ele_ref = ele
                elif ele < ele_ref:
                    ele_ref = ele
            if prev is not None:
                d = haversine_m(prev[0], prev[1], lat, lon)
                dt = (t - prev[2]) if (t is not None and prev[2] is not None) else None
                if dt is not None and dt > 0:
                    # Gaps longer than pause_gap_sec are pauses; standing still
                    # (e.g. at a traffic light) doesn't count as moving time.
                    if dt <= pause_gap_sec:
                        distance += d
                        if d / dt >= min_speed_mps:
                            moving += dt
                elif dt is None:
                    distance += d
                while distance >= next_km and moving > 0:
                    split_marks.append(round(moving))
                    next_km += 1000.0
            prev = p

    splits: list[int] = []
    last = 0
    for mark in split_marks:
        splits.append(mark - last)
        last = mark
    elapsed = int(round(t_last - t_first)) if t_first is not None and t_last is not None else 0
    poly = encode_polyline(simplify(all_coords)) if len(all_coords) >= 2 else None
    return TrackStats(
        distance_m=round(distance, 1),
        moving_sec=int(round(moving)),
        elapsed_sec=elapsed,
        elevation_gain_m=round(gain, 1) if have_ele else None,
        splits=splits,
        polyline=poly,
    )


def is_negative_split(splits: list[int] | None, distance_m: float) -> bool:
    if not splits or distance_m < 5000 or len(splits) < 4:
        return False
    half = len(splits) // 2
    first, second = splits[:half], splits[len(splits) - half:]
    return sum(second) < sum(first)
