import { describe, expect, it } from "vitest";
import { buildTimeline, cueFor, phaseAt } from "./intervals";
import { clock, dist, distShort, pace, missionTarget, toKm } from "./format";
import { decodePolyline, haversine, projectRoute } from "./geo";
import { openUrl, slotFor } from "./spotify";

describe("interval timeline", () => {
  const structure = {
    type: "intervals" as const, warmup_sec: 300, cooldown_sec: 300, reps: 3,
    segments: [{ kind: "run", sec: 240 }, { kind: "walk", sec: 60 }],
  };

  it("builds warm-up, reps without trailing recovery, cool-down and free flight", () => {
    const tl = buildTimeline(structure);
    expect(tl.map((p) => p.kind)).toEqual(["warmup", "run", "walk", "run", "walk", "run", "cooldown", "free"]);
    expect(tl[tl.length - 2].end).toBe(300 + 3 * 240 + 2 * 60 + 300);
    expect(tl[0].label).toBe("Warm-up walk");
  });

  it("finds the phase for a moving time", () => {
    const tl = buildTimeline(structure);
    expect(phaseAt(tl, 10)?.phase.kind).toBe("warmup");
    const p = phaseAt(tl, 300 + 240 + 30)!;
    expect(p.phase.kind).toBe("walk");
    expect(p.remaining).toBe(30);
    expect(phaseAt(tl, 99999)?.phase.kind).toBe("free");
  });

  it("speaks helpful cues", () => {
    const tl = buildTimeline(structure);
    expect(cueFor(tl[1])).toBe("Run for 4 minutes. Rep 1 of 3");
    expect(cueFor(tl[2])).toBe("Walk for 1 minute");
  });

  it("ignores non-interval structures", () => {
    expect(buildTimeline({ zone: "easy" })).toEqual([]);
    expect(buildTimeline(null)).toEqual([]);
  });
});

describe("formatting", () => {
  it("formats clocks and paces", () => {
    expect(clock(59)).toBe("0:59");
    expect(clock(3725)).toBe("1:02:05");
    expect(pace(360, "km")).toBe("6:00");
    expect(pace(360, "mi")).toBe("9:39");
    expect(pace(null, "km")).toBe("—:—");
  });

  it("converts units", () => {
    expect(dist(10, "km")).toBe("10.0");
    expect(dist(42.195, "mi")).toBe("26.2");
    expect(distShort(5, "km")).toBe("5");
    expect(toKm(1, "mi")).toBeCloseTo(1.609, 3);
  });

  it("describes mission targets", () => {
    expect(missionTarget({ target_distance_km: 12.5, target_duration_sec: null, phase: "build", kind: "long" }, "km")).toBe("12.5 km");
    expect(missionTarget({ target_distance_km: 4.7, target_duration_sec: 2340, phase: "foundation", kind: "runwalk" }, "km")).toBe("39 min · ≈4.7 km");
  });
});

describe("geo", () => {
  it("decodes Google polylines", () => {
    expect(decodePolyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")).toEqual([[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]);
  });

  it("measures distances", () => {
    expect(haversine(0, 0, 0.01, 0)).toBeGreaterThan(1110);
    expect(haversine(0, 0, 0.01, 0)).toBeLessThan(1113);
  });

  it("projects routes inside the box", () => {
    const pts = projectRoute([[32, 34.8], [32.01, 34.81], [32.02, 34.8]], 320, 180, 10);
    for (const [x, y] of pts) {
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(320);
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(180);
    }
  });
});

describe("spotify helpers", () => {
  it("maps mission kinds to soundtrack slots", () => {
    expect(slotFor("long")).toBe("long");
    expect(slotFor("tempo")).toBe("quality");
    expect(slotFor("race")).toBe("race");
    expect(slotFor("runwalk")).toBe("easy");
    expect(slotFor(null)).toBe("easy");
  });
  it("builds safe open.spotify.com links only from valid URIs", () => {
    expect(openUrl("spotify:playlist:" + "A".repeat(22))).toBe("https://open.spotify.com/playlist/" + "A".repeat(22));
    expect(openUrl("javascript:alert(1)")).toBe("https://open.spotify.com/");
  });
});
