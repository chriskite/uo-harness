import { describe, expect, test } from "bun:test";
import { escapeColor, escapeLabel, escapeText } from "./fishingjob.ts";
import type { FishingAi } from "./types.ts";

type Way = NonNullable<FishingAi["escape"]>;
const dock: Way = { kind: "dock", to: [4160, 1420], dock: "Terran", margin_s: 12, fire_s: 0, eta_s: 40, lasts_s: 0, way: [[4160, 1420]] };
const open: Way = { ...dock, kind: "open", dock: null, lasts_s: 240 };

describe("the way out from a player ship", () => {
  test("a dock reached ahead of her, one reached under fire, and open water read and look apart", () => {
    const hit = { ...dock, margin_s: -30, fire_s: 33 };
    expect(escapeText(dock)).toBe("running for Terran: 40 s, 12 s ahead of her guns");
    expect(escapeText(hit)).toBe("running for Terran: 40 s, 33 s of it in reach of her guns");
    expect(escapeText(open)).toBe("away over open water, out of her guns for good");
    expect(escapeText({ ...open, lasts_s: 31 })).toBe("away over open water, out of her guns for 31 s");
    expect(new Set([dock, hit, open].map(escapeColor)).size).toBe(3);
    expect([dock, hit, open].map(escapeLabel)).toEqual(["Terran +12 s", "Terran 33 s under fire", "open water"]);
  });
});
