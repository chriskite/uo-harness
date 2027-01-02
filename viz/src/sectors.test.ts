import { describe, expect, test } from "bun:test";
import { OCEAN_WRAP_HEIGHT } from "./boating.ts";
import { sectorColor, sectorSpans, sectorText, type SectorMap } from "./sectors.ts";

const map: SectorMap = { size: 256, voyages: 3, sectors: [[2, 5, 1.4, 4.1, 2, 0], [3, 5, 0.7, 2, 0, 1]] };

describe("ocean sectors", () => {
  test("rich water is gold, poor water blue, the average left clear", () => {
    expect(sectorColor(1.0)).toBeNull();
    expect(sectorColor(1.4)).toContain("250, 204, 21");
    expect(sectorColor(0.6)).toContain("59, 130, 246");
    expect(sectorColor(9)).toBe(sectorColor(1.5));
  });
  test("the hover line names the sector under the pointer", () => {
    expect(sectorText(map, 2 * 256 + 255, 5 * 256, [2000, 1300])).toBe("water: 1.40x the average's Fishing Spots (searched 4.1x) · 2 NPC ships came");
    expect(sectorText(map, 3 * 256, 5 * 256 + 9, [2000, 1300])).toContain("hunted here");
    expect(sectorText(map, 0, 0, [2000, 1300])).toBeNull();
  });
  test("the water across the seam shows beyond the edge, for a ship near it only", () => {
    expect(sectorSpans(256, 0, 2000)).toEqual([[32, 256]]);
    expect(sectorSpans(256, 18, 2000)).toEqual([[4608, 4700]]);
    expect(sectorSpans(256, 0, 4650)).toEqual([[32, 256], [4700, 4924]]);
    expect(sectorSpans(256, 18, 60)).toEqual([[4608, 4700], [-60, 32]]);
    const west: SectorMap = { ...map, sectors: [[0, 5, 1.4, 1, 0, 0]] };
    expect(sectorText(west, 4750, 5 * 256, [4650, 1300])).toContain("1.40x");
    expect(sectorText(west, 4750, 5 * 256, [2000, 1300])).toBeNull();
  });
  test("and the water north of the seam from a ship south of it", () => {
    expect(sectorSpans(256, 0, 6000, OCEAN_WRAP_HEIGHT)).toEqual([[32, 256], [6113, 6337]]);
    expect(sectorSpans(256, 0, 2000, OCEAN_WRAP_HEIGHT)).toEqual([[32, 256]]);
    const north: SectorMap = { ...map, sectors: [[16, 0, 1.4, 1, 0, 0]] };
    expect(sectorText(north, 4176, 6150, [4176, 6000])).toContain("1.40x");
    expect(sectorText(north, 4176, 6150, [4176, 1300])).toBeNull();
  });
});
