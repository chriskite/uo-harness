import { describe, expect, test } from "bun:test";
import { sectorColor, sectorText, type SectorMap } from "./sectors.ts";

const map: SectorMap = { size: 256, voyages: 3, sectors: [[2, 5, 1.4, 4.1, 2, 0], [3, 5, 0.7, 2, 0, 1]] };

describe("ocean sectors", () => {
  test("rich water is gold, poor water blue, the average left clear", () => {
    expect(sectorColor(1.0)).toBeNull();
    expect(sectorColor(1.4)).toContain("250, 204, 21");
    expect(sectorColor(0.6)).toContain("59, 130, 246");
    expect(sectorColor(9)).toBe(sectorColor(1.5));
  });
  test("the hover line names the sector under the pointer", () => {
    expect(sectorText(map, 2 * 256 + 255, 5 * 256)).toBe("water: 1.40x the average's Fishing Spots (searched 4.1x) · 2 NPC ships came");
    expect(sectorText(map, 3 * 256, 5 * 256 + 9)).toContain("hunted here");
    expect(sectorText(map, 0, 0)).toBeNull();
  });
});
