// What past fishing voyages found in each 256-tile sector of the ocean (GET /api/fishing/plan, harness/fishing_opt.py heat).

import { OCEAN_WRAP_WIDTH } from "./boating.ts";

/** The ocean runs from x = WEST to EAST (harness/ocean_nav.py); sailing past either end leads on at the other. */
const WEST = 32;
const EAST = WEST + OCEAN_WRAP_WIDTH;
/** This near our ship, water across the seam is shown beyond the map's edge too, as the ships there are (seamX). */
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

/** From where to where in x a column of sectors is drawn: its place, and the one beyond the seam from a ship at `refX`. */
export function sectorSpans(size: number, sx: number, refX: number): [number, number][] {
  const a = Math.max(WEST, sx * size);
  const b = Math.min(EAST, (sx + 1) * size);
  if (a >= b) return [];
  return [0, OCEAN_WRAP_WIDTH, -OCEAN_WRAP_WIDTH]
    .filter((d) => d === 0 || (a + d < refX + SEAM_NEAR && b + d > refX - SEAM_NEAR))
    .map((d) => [a + d, b + d]);
}

/** What is known of the sector a tile lies in, for the hover line; null when it was never searched. */
export function sectorText(m: SectorMap, x: number, y: number, refX: number): string | null {
  const s = m.sectors.find(
    ([sx, sy]) => sy === Math.floor(y / m.size) && sectorSpans(m.size, sx, refX).some(([a, b]) => x >= a && x < b),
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
