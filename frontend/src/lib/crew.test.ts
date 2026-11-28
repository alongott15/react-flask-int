import { describe, expect, it } from "vitest";
import { CREW, fill, metCharacters, nextStoryEvent, PLANET_CAST } from "./crew";
import type { Dashboard } from "./types";

function dash(planet: string, unlocked: string[] = []): Dashboard {
  return {
    plan: { planet: { code: planet, name: planet } },
    game: { unlocked_codes: unlocked },
  } as unknown as Dashboard;
}

describe("cast", () => {
  it("every planet has a rebel ally and a Dominion boss with lines", () => {
    for (const [planet, cast] of Object.entries(PLANET_CAST)) {
      expect(CREW[cast.ally].faction, planet).toBe("rebel");
      expect(CREW[cast.boss].faction, planet).toBe("dominion");
      expect(CREW[cast.boss].taunts?.length).toBe(3);
      expect(CREW[cast.boss].defeat?.length).toBeGreaterThan(0);
      expect(CREW[cast.ally].start?.length).toBeGreaterThan(0);
    }
  });

  it("fills the pilot's first name", () => {
    expect(fill("Go, {name}!", "Alon Gott")).toBe("Go, Alon!");
  });
});

describe("story transmissions", () => {
  it("plays intro first, then planet arrival, then nothing", () => {
    expect(nextStoryEvent(dash("dunerra"), [], "Alon")?.code).toBe("intro");
    const arrive = nextStoryEvent(dash("dunerra"), ["intro"], "Alon");
    expect(arrive?.code).toBe("arrive_dunerra");
    expect(arrive?.speaker.code).toBe("sabo");
    expect(arrive?.intercept?.speaker.code).toBe("grusk");
    expect(nextStoryEvent(dash("dunerra"), ["intro", "arrive_dunerra"], "Alon")).toBeNull();
  });

  it("celebrates liberation before the next arrival", () => {
    const d = dash("glacivar", ["liberated_dunerra"]);
    expect(nextStoryEvent(d, ["intro", "arrive_dunerra"], "Alon")?.code).toBe("liberate_dunerra");
    expect(nextStoryEvent(d, ["intro", "arrive_dunerra", "liberate_dunerra"], "Alon")?.code).toBe("arrive_glacivar");
  });

  it("finale after finishing the marathon", () => {
    const d = dash("aurelia", ["legend"]);
    expect(nextStoryEvent(d, ["intro", "arrive_aurelia"], "Alon")?.code).toBe("finale");
  });
});

describe("crew roster", () => {
  it("reveals characters as planets are reached", () => {
    const met = metCharacters(new Set(["dunerra"]), []);
    expect(met.has("sabo") && met.has("grusk") && met.has("vela")).toBe(true);
    expect(met.has("kiri")).toBe(false);
  });
});
