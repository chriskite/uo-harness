// What past fishing voyages found in each 256-tile sector of the ocean (GET /api/fishing/plan, harness/fishing_opt.py heat).

import { OCEAN_WRAP_HEIGHT, OCEAN_WRAP_WIDTH } from "./boating.ts";
import type { Tile } from "./types.ts";

/** The ocean runs from EDGE to EDGE + its size each way (harness/ocean_nav.py); sailing past either end leads on at the other. */
const EDGE = 32;
/** This near our ship, water across a seam is shown beyond the map's edge too, as the ships there are (seamTile). */
const SEAM_NEAR = 400;

export interface SectorMap {
  size: number;
  voyages: number;
  /** [sector x, sector y, worth against the average water, times searched, NPC ships that came, player ships that came] */
  sectors: [number, number, number, number, number, number][];
}

/** Gold for water richer in Fishing Spots than the average, blue for poorer, the fainter the nearer to it; null when there
 * is nothing to show. */
export function sectorColor(worth: number): string | null {
  const off = Math.min(1, Math.abs(worth - 1) / 0.5);
  if (off < 0.05) return null;
  return worth > 1 ? `rgba(250, 204, 21, ${(0.5 * off).toFixed(3)})` : `rgba(59, 130, 246, ${(0.5 * off).toFixed(3)})`;
}

/** From where to where a column of sectors is drawn (a row of them with OCEAN_WRAP_HEIGHT for `round`): its place, and the
 * one beyond the seam from a ship at `ref`. */
export function sectorSpans(size: number, i: number, ref: number, round = OCEAN_WRAP_WIDTH): [number, number][] {
  const a = Math.max(EDGE, i * size);
  const b = Math.min(EDGE + round, (i + 1) * size);
  if (a >= b) return [];
  return [0, round, -round]
    .filter((d) => d === 0 || (a + d < ref + SEAM_NEAR && b + d > ref - SEAM_NEAR))
    .map((d) => [a + d, b + d]);
}

/** What is known of the sector a tile lies in, for the hover line; null when it was never searched. */
export function sectorText(m: SectorMap, x: number, y: number, ref: Tile): string | null {
  const s = m.sectors.find(
    ([sx, sy]) =>
      sectorSpans(m.size, sy, ref[1], OCEAN_WRAP_HEIGHT).some(([a, b]) => y >= a && y < b) &&
      sectorSpans(m.size, sx, ref[0]).some(([a, b]) => x >= a && x < b),
  );
  if (!s) return null;
  const [, , worth, swept, npc, hunted] = s;
  const ships = [npc >= 0.5 ? `${Math.round(npc)} NPC ships came` : "", hunted >= 0.2 ? "hunted here" : ""].filter(Boolean);
  return [`water: ${worth.toFixed(2)}x the average's Fishing Spots (searched ${swept.toFixed(1)}x)`, ...ships].join(" · ");
}

export async function fetchSectors(): Promise<SectorMap> {
  const r = await fetch("/api/fishing/plan", { cache: "no-store" });
  if (!r.ok) throw new Error(`/api/fishing/plan: HTTP ${r.status} ${await r.text()}`);
  return (await r.json()) as SectorMap;
}
