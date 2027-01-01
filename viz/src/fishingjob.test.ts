import { describe, expect, test } from "bun:test";
import { bankMeter, escapeColor, escapeLabel, escapeText, spotMeters } from "./fishingjob.ts";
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

describe("what the brain weighs", () => {
  test("what is aboard fills its bar to where a dock pays, and is left out until weighed", () => {
    expect(bankMeter({ bank: {} })).toBeNull();
    expect(bankMeter({ bank: { aboard: 5000, at: null, dock_s: null } })).toBeNull();
    const m = bankMeter({ bank: { aboard: 61_000, at: 122_000, dock_s: 38 } });
    expect(m?.text).toBe("61k / 122k");
    expect(m?.share).toBe(0.5);
    expect(bankMeter({ bank: { aboard: 200_000, at: 122_000, dock_s: 38 } })?.share).toBe(1);
  });

  test("the spot the tour starts with is marked, not simply the one worth most", () => {
    const ms = spotMeters({
      tour: [[2, 2], [1, 1]],
      options: [{ at: [1, 1], gp_s: 80 }, { at: [2, 2], gp_s: 60 }],
      rate: 50,
    });
    expect(ms.map((m) => [m.label, m.next, m.share])).toEqual([["1,1", false, 1], ["2,2", true, 0.75]]);
    expect(spotMeters(undefined)).toEqual([]);
  });
});
