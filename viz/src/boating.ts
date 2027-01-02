/**
 * Boating & ship-fishing visualization helpers (docs/BOATING.md):
 * - Separates ship multis from land houses and identifies our own ship
 * - Parses the 4 Ship Hotbars + Spyglass continuous-search gump (0xAC42384C)
 * - Classifies Spyglass radar contacts (Fishing Spots, NPC ships, Player ships, Bosses)
 * - Clusters in-view Fishing Spot water items and detects active 3x3 fishing nets
 */
import { withChar } from "./character.ts";
import type { FootprintTile, House } from "./multis.ts";
import type {
  BeliefTrack,
  BoatState,
  FisherState,
  Gump,
  HexSerial,
  Item,
  OceanBeliefResponse,
  SkillPart,
  Snapshot,
  SpyglassScan,
  Tile,
  TrackingArrow,
} from "./types.ts";

export const GUMP_SHIP_STATUS = 0x492824c5;
export const GUMP_SHIP_ABILITIES = 0x69c42589;
export const GUMP_SHIP_CONTROLS = 0x1b2ddd64;
export const GUMP_SHIP_CREW = 0x66b1acf3;
export const GUMP_SPYGLASS = 0xac42384c;

/** The Ship's Hold hatch, one graphic per ship facing: N 0x3EAE, E 0x3E65, S 0x3EB9, W 0x3E93
 *  (harness/fishing_spot.py HOLD_HATCH_GRAPHICS; each seen with its facing in capture 20261230_233551). */
export const HOLD_HATCH_GRAPHICS = new Set<number>([0x3e65, 0x3e93, 0x3eae, 0x3eb9]);
export const TILLERMAN_GRAPHIC = 0x3e4b;
export const GOLD_GRAPHIC = 0x0eed;
export const DOUBLOON_GRAPHIC = 0x0f33;

/** 3x3 fishing net tile graphics spawned in water (z = -5) while fishing a spot. */
export const NET_GRAPHICS = new Set<number>([
  0x0dc8, 0x0dc9, 0x0dca, 0x0dcb, 0x0dd1, 0x0dd2, 0x0dd3, 0x0dd4, 0x0dd5,
]);

/** Clickable Fishing Spot item graphics: the list the runner throws nets at (harness/fishing_spot.py
 *  FISHING_SPOT_GRAPHICS), which also takes any item labelled "fishing spot". */
export const FISHING_SPOT_GRAPHICS = new Set<number>([
  0x70b9, 0x70c1, // floating baskets
  0x7094, // swordfish / school
  0x3421, 0x3426, 0x3486, 0x348e, 0x34ac, 0x34b0, // water ripples / rocks
  0x683b, 0x683e, 0x683f, // marsh foliage / seaweed
  0x6bf5, 0x6bf9, // submerged rowboats (both orientations)
  0x99af, 0x99b1, 0x9a0a, // mushroom / coral / reef formations
  0x0e77, 0x1444, // floating barrels / wrecks
  0x64a2, 0x64a9, 0x4988, 0x7105, // fishing spot props
  0x0a56, 0x10b5, 0x4fcf, 0x72e2, // bedroll / horn / wreck props
]);
/** A spot's props float at or under the surface (find_spot_target skips z > 3). */
export const FISHING_SPOT_MAX_Z = 3;

const FISH_LOOT_GRAPHICS = new Set<number>([
  0x1e1e, 0x1e1c, 0x09cc, 0x44d1, 0x44d3, 0x0dca, 0x709d, 0x70a8, 0x3b04,
  0xb881, 0xb884, 0xb885, 0xb89f, 0xacc3, 0xace4,
]);

/** The ocean wraps East-West between x 4699 and x 31 (20261230_181501), 4668 tiles round, and North-South between y 30 and
 *  y 6111 (20270101_182223), 6081 tiles round, as harness/ocean_nav.py WRAP_WIDTH / WRAP_HEIGHT have it. */
export const OCEAN_WRAP_JUMP = 32;
export const OCEAN_WRAP_WIDTH = 4668;
export const OCEAN_WRAP_HEIGHT = 6081;
export const FISHING_CAST_RANGE = 12;

export type SpyglassKind =
  | "fishing_spot"
  | "npc_ship"
  | "player_unknown"
  | "player_friendly"
  | "player_infamous"
  | "boss";

export const SPYGLASS_COLORS: Record<SpyglassKind, { stroke: string; fill: string; text: string; tag: string }> = {
  fishing_spot: { stroke: "#38bdf8", fill: "rgba(56, 189, 248, 0.22)", text: "#7dd3fc", tag: "Spot" },
  npc_ship: { stroke: "#94a3b8", fill: "rgba(148, 163, 184, 0.16)", text: "#cbd5e1", tag: "NPC" },
  player_unknown: { stroke: "#f97316", fill: "rgba(249, 115, 22, 0.25)", text: "#fdba74", tag: "PLAYER" },
  player_friendly: { stroke: "#4ade80", fill: "rgba(74, 222, 128, 0.22)", text: "#86efac", tag: "ALLY" },
  player_infamous: { stroke: "#ef4444", fill: "rgba(239, 68, 68, 0.28)", text: "#fca5a5", tag: "RED" },
  boss: { stroke: "#f472b6", fill: "rgba(244, 114, 182, 0.25)", text: "#f9a8d4", tag: "BOSS" },
};

/** 8-way compass label -> angle in radians on top-down canvas (+x East, +y South). */
export const COMPASS_ANGLES: Record<string, number> = {
  north: -Math.PI / 2,
  northeast: -Math.PI / 4,
  east: 0,
  southeast: Math.PI / 4,
  south: Math.PI / 2,
  southwest: (3 * Math.PI) / 4,
  west: Math.PI,
  northwest: (-3 * Math.PI) / 4,
};

const COMPASS_SHORT: Record<string, string> = {
  north: "N",
  northeast: "NE",
  east: "E",
  southeast: "SE",
  south: "S",
  southwest: "SW",
  west: "W",
  northwest: "NW",
};

export interface ShipMulti extends House {
  facing: number;
  own: boolean;
  speedTps: number | null;
  movingDir: number | null;
  label: string;
  holdPos?: Tile;
  tillermanPos?: Tile;
}

export interface Gauge {
  cur: number;
  max: number;
  pct: number;
}

export interface SpyglassHit {
  name: string;
  shortName: string;
  kind: SpyglassKind;
  distance: number;
  direction: string;
  dirShort: string;
  angleRad: number;
  icon: number;
  hue: number;
  /** Midpoint estimate from scanOrigin along angleRad at distance tiles. */
  estX: number | null;
  estY: number | null;
}

export interface SpyglassState {
  open: boolean;
  continuous: boolean;
  playerRadius: number | null;
  otherRadius: number | null;
  scanOrigin: SpyglassScan | null;
  ageS: number | null;
  stale: boolean;
  hits: SpyglassHit[];
}

export interface CrewEntry {
  name: string;
  serial?: HexSerial;
  hp: number | null;
  hpMax: number | null;
}

export interface CastawayEntry {
  serial: HexSerial;
  name: string;
  town?: string;
}

export interface HoldSummary {
  serial: HexSerial;
  label?: string;
  itemCount?: number;
  itemCap?: number;
  loadedItems: number;
  gold: number;
  doubloons: number;
  fishCount: number;
}

export interface ShipHud {
  name: string;
  ownShip: ShipMulti | null;
  facing: number | null;
  movingDir: number | null;
  speedTps: number | null;
  hull: Gauge | null;
  sails: Gauge | null;
  guns: Gauge | null;
  repairStatus: string | null;
  targetingMode: string | null;
  crew: CrewEntry[];
  castaway: CastawayEntry | null;
  hold: HoldSummary | null;
  spyglass: SpyglassState | null;
  tracking: TrackingArrow | null;
}

export interface FishingSpotCluster {
  serial: HexSerial;
  x: number;
  y: number;
  count: number;
}

export interface FishingOverlay {
  spots: FishingSpotCluster[];
  netTiles: Tile[];
  netCenter: Tile | null;
  /** Serials of water ground items absorbed into spot clusters or active nets (hidden as raw dots). */
  absorbedSerials: Set<HexSerial>;
}

/** True when a data_type 2 multi is a ship rather than a land house (docs/BOATING.md §2.2). */
export function isShipMulti(id: number, z?: number, inBoats?: boolean): boolean {
  return Boolean(inBoats) || z === -5 || id < 0x60;
}

/** Parse hex or decimal gump_id strings safely to a number. */
export function gumpIdNum(gid: string): number {
  return Number.parseInt(gid, 16);
}

/** Find the newest gump matching `id` (preferring an open one). */
export function findGump(gumps: Gump[] | undefined, id: number): Gump | null {
  if (!gumps?.length) return null;
  let fallback: Gump | null = null;
  for (let i = gumps.length - 1; i >= 0; i--) {
    const g = gumps[i]!;
    if (gumpIdNum(g.gump_id) === id) {
      if (g.open) return g;
      if (!fallback) fallback = g;
    }
  }
  return fallback;
}

/** Ship speed in tiles/s from 0xF6 `speed` byte (centiseconds per tile), or 0 when idle. */
export function shipSpeedTps(boat?: BoatState, nowT?: number | null): number | null {
  if (!boat) return null;
  if (nowT != null && boat.t != null && nowT - boat.t > 2.5) return 0;
  if (!boat.speed || boat.speed <= 0) return 0;
  return 100 / boat.speed;
}

/** Separate multis into land houses vs ships, identifying our own ship. */
export function classifyMultis(
  world: Snapshot | undefined,
  selfSerial: HexSerial | null,
  truth: Tile | null,
  nowT: number | null,
  footprint?: (id: number) => FootprintTile[] | null,
): { houses: House[]; ships: ShipMulti[]; ownShip: ShipMulti | null } {
  const houses: House[] = [];
  const ships: ShipMulti[] = [];
  if (!world) return { houses, ships, ownShip: null };

  const boats = world.boats ?? {};
  const shipStatus = findGump(world.gumps, GUMP_SHIP_STATUS);
  const ownShipName = shipStatus?.lines?.[0]?.trim() || "Ship";

  let ownShip: ShipMulti | null = null;
  for (const [serial, it] of Object.entries(world.items)) {
    if (it.data_type !== 2 || it.container !== undefined || it.x === undefined || it.y === undefined) continue;
    const id = it.graphic ?? 0;
    const boat = boats[serial];
    if (!isShipMulti(id, it.z, Boolean(boat))) {
      houses.push({ serial, id, x: it.x, y: it.y });
      continue;
    }
    const carriesSelf = Boolean(selfSerial && boat?.passengers?.includes(selfSerial));
    let standsOn = false;
    if (!carriesSelf && truth) {
      const fp = footprint?.(id);
      if (fp) {
        standsOn = fp.some(([dx, dy]) => it.x! + dx === truth[0] && it.y! + dy === truth[1]);
      } else if (Math.abs(truth[0] - it.x) <= 6 && Math.abs(truth[1] - it.y) <= 6 && world.self.z <= 0) {
        standsOn = true;
      }
    }
    const own = carriesSelf || standsOn;
    const facing = boat ? boat.facing & 7 : (it.dir ?? ((id & 3) * 2)) & 7;
    const ship: ShipMulti = {
      serial,
      id,
      x: it.x,
      y: it.y,
      facing,
      own,
      speedTps: shipSpeedTps(boat, nowT),
      movingDir: boat && (nowT == null || boat.t == null || nowT - boat.t <= 2.5) ? boat.moving & 7 : null,
      label: own ? ownShipName : (it.name || world.labels?.[serial] || `ship ${serial.slice(-4)}`),
    };
    if (boat?.passengers?.length) {
      for (const ps of boat.passengers) {
        const comp = world.items[ps];
        if (!comp || comp.x === undefined || comp.y === undefined) continue;
        if (isHoldHatch(comp)) ship.holdPos = [comp.x, comp.y];
        else if (comp.graphic === TILLERMAN_GRAPHIC) ship.tillermanPos = [comp.x, comp.y];
      }
    }
    ships.push(ship);
    if (own) ownShip = ship;
  }

  // Fallback: if we haven't matched holdPos/tillermanPos via passengers yet (before first 0xF6),
  // look for nearby hatch/tillerman deck items around ownShip.
  if (ownShip && (!ownShip.holdPos || !ownShip.tillermanPos)) {
    for (const it of Object.values(world.items)) {
      if (it.container !== undefined || it.x === undefined || it.y === undefined) continue;
      if (Math.max(Math.abs(it.x - ownShip.x), Math.abs(it.y - ownShip.y)) > 8) continue;
      if (isHoldHatch(it) && !ownShip.holdPos) ownShip.holdPos = [it.x, it.y];
      if (it.graphic === TILLERMAN_GRAPHIC && !ownShip.tillermanPos) ownShip.tillermanPos = [it.x, it.y];
    }
  }

  return { houses, ships, ownShip };
}

function isHoldHatch(it: Item): boolean {
  return it.graphic !== undefined && HOLD_HATCH_GRAPHICS.has(it.graphic);
}

function hueRange(from: number, to: number): number[] {
  return Array.from({ length: to - from + 1 }, (_, i) => from + i);
}

/** Spyglass ship-row hues, the same sets as harness/boat_alarm.py (SPYGLASS_NPC_HUE, FRIENDLY_HUES,
 *  INFAMOUS_HUES), which the runner and the proxy alarm act on. Only NPC grey 2102 and Unknown orange 1256
 *  have been seen live; a ship hue in none of these is an Unknown Player Ship, so it rings. */
export const SPYGLASS_NPC_HUE = 2102;
export const SPYGLASS_FRIENDLY_HUES = new Set<number>([...hueRange(60, 75), ...hueRange(2125, 2130), 1436, 2207]);
export const SPYGLASS_INFAMOUS_HUES = new Set<number>([...hueRange(32, 40), ...hueRange(2113, 2118), 1157, 1645]);

/** Classify a Spyglass 0xAC42384C row by its icon, and a ship row by its hue (docs/BOATING.md §3.3), as
 *  harness/fishing_spot.py _classify_spy_row does: the icon alone says ship, fishing spot or boss. */
export function classifySpyglassHit(icon: number, hue: number): SpyglassKind {
  if (icon === 28837) return "fishing_spot";
  if (icon === 5363) {
    if (hue === SPYGLASS_NPC_HUE) return "npc_ship";
    if (SPYGLASS_FRIENDLY_HUES.has(hue)) return "player_friendly";
    if (SPYGLASS_INFAMOUS_HUES.has(hue)) return "player_infamous";
    return "player_unknown";
  }
  return "boss";
}

interface GumpText {
  x: number;
  y: number;
  hue: number;
  text: string;
}

/** A gump layout's `{ ... }` tokens, each split into its words. */
function gumpTokens(layout: string): string[][] {
  return (layout.match(/\{[^}]+\}/g) ?? []).map((raw) => raw.slice(1, -1).trim().split(/\s+/));
}

/** The `text` (x y hue line) and `croppedtext` (x y w h hue line) tokens whose line exists. */
function gumpTexts(tokens: string[][], lines: string[]): GumpText[] {
  const out: GumpText[] = [];
  for (const p of tokens) {
    const cmd = p[0]?.toLowerCase();
    const at = cmd === "text" && p.length >= 5 ? 3 : cmd === "croppedtext" && p.length >= 7 ? 5 : 0;
    if (!at) continue;
    const text = lines[Number(p[at + 1])];
    if (text !== undefined) out.push({ x: Number(p[1]), y: Number(p[2]), hue: Number(p[at]), text });
  }
  return out;
}

/** Icons every Spyglass row carries beside its contact icon: the Track spyglass and the Map scroll. */
const SPYGLASS_ROW_TOOL_ICONS = new Set<number>([5365, 5357]);
const SPYGLASS_DIST_RE = /(\d+)\s+Tiles?\s+([A-Za-z]+)/i;

/** Shorten verbose Spyglass names for clean map labels. */
export function shortenSpyglassName(name: string, kind: SpyglassKind): string {
  if (kind === "fishing_spot") return "Spot";
  let s = name.replace(/^(a|an)\s+/i, "");
  s = s.replace(/\bship of the line\b/i, "SotL");
  s = s.replace(/\bship\b/i, "").replace(/\s+/g, " ").trim();
  if (s.length > 18) s = s.slice(0, 17) + "…";
  return s || name;
}

/** Parse Spyglass gump 0xAC42384C into radii, Continuous Search state, and radar hits. The rows are the
 *  ones harness/fishing_spot.py parse_spyglass_gump reads: every contact icon, top to bottom, with the texts
 *  laid out within 20 px of it (`text` or `croppedtext`), the first that is no distance being its name and
 *  that text's hue its colour. */
export function parseSpyglassGump(
  g: Gump,
  scanOrigin: SpyglassScan | null,
  nowT: number | null,
): SpyglassState {
  const lines = g.lines ?? [];
  const tokens = gumpTokens(g.layout ?? "");
  const texts = gumpTexts(tokens, lines).sort((a, b) => a.y - b.y);

  let continuous = false;
  const icons: Array<{ y: number; icon: number }> = [];
  for (const p of tokens) {
    const cmd = p[0]?.toLowerCase();
    if (cmd === "button" && p.length >= 8) {
      if (Number(p[7]) === 12) continuous = Number(p[3]) === 2154;
    } else if ((cmd === "tilepic" || cmd === "tilepichue") && p.length >= 4) {
      const icon = Number(p[3]);
      if (!SPYGLASS_ROW_TOOL_ICONS.has(icon)) icons.push({ y: Number(p[2]), icon });
    }
  }

  const hits: SpyglassHit[] = [];
  for (const { y, icon } of icons.sort((a, b) => a.y - b.y)) {
    let name: string | null = null;
    let hue = SPYGLASS_NPC_HUE;
    let dist: RegExpExecArray | null = null;
    for (const t of texts) {
      if (Math.abs(t.y - y) > 20) continue;
      const m = SPYGLASS_DIST_RE.exec(t.text);
      if (m) dist = m;
      else if (name === null && !/search|tiles/i.test(t.text)) {
        name = t.text.trim();
        hue = t.hue;
      }
    }
    if (name === null || !dist) continue;
    const distance = Number(dist[1]);
    const dirKey = dist[2]!.toLowerCase();
    const angleRad = COMPASS_ANGLES[dirKey] ?? 0;
    const kind = classifySpyglassHit(icon, hue);
    hits.push({
      name,
      shortName: shortenSpyglassName(name, kind),
      kind,
      distance,
      direction: dist[2]!,
      dirShort: COMPASS_SHORT[dirKey] ?? dist[2]!,
      angleRad,
      icon,
      hue,
      estX: scanOrigin ? scanOrigin.x + Math.cos(angleRad) * distance : null,
      estY: scanOrigin ? scanOrigin.y + Math.sin(angleRad) * distance : null,
    });
  }

  // Search radii from text lines: ['Search Radius', 'Player', '82', 'Other', '164']
  let playerRadius: number | null = null;
  let otherRadius: number | null = null;
  const pIdx = lines.indexOf("Player");
  if (pIdx >= 0 && pIdx + 1 < lines.length && /^\d+$/.test(lines[pIdx + 1]!)) {
    playerRadius = Number(lines[pIdx + 1]);
  }
  const oIdx = lines.indexOf("Other");
  if (oIdx >= 0 && oIdx + 1 < lines.length && /^\d+$/.test(lines[oIdx + 1]!)) {
    otherRadius = Number(lines[oIdx + 1]);
  }

  const ageS = nowT != null && scanOrigin?.t != null ? Math.max(0, nowT - scanOrigin.t) : null;
  const stale = ageS !== null && ageS > 15;

  return {
    open: g.open,
    continuous,
    playerRadius,
    otherRadius,
    scanOrigin,
    ageS,
    stale,
    hits,
  };
}

/** True when a fuzzy Spyglass hit is already represented by an exact tracked arrow or visible ship. */
export function radarHitMatchesExact(
  hit: SpyglassHit,
  scanOrigin: SpyglassScan | null,
  tracking: TrackingArrow | null,
  ships: ShipMulti[],
): boolean {
  if (!scanOrigin) return false;
  const matchesPoint = (px: number, py: number) => {
    const dx = px - scanOrigin.x;
    const dy = py - scanOrigin.y;
    const dist = Math.hypot(dx, dy);
    if (Math.abs(dist - hit.distance) > Math.max(12, hit.distance * 0.12)) return false;
    let dAng = Math.atan2(dy, dx) - hit.angleRad;
    while (dAng > Math.PI) dAng -= 2 * Math.PI;
    while (dAng < -Math.PI) dAng += 2 * Math.PI;
    return Math.abs(dAng) <= (30 * Math.PI) / 180;
  };
  if (hit.kind === "fishing_spot" && tracking && tracking.text.toLowerCase().includes("fishing spot")) {
    if (matchesPoint(tracking.x, tracking.y)) return true;
  }
  if (hit.kind !== "fishing_spot" && hit.kind !== "boss") {
    for (const s of ships) {
      if (!s.own && matchesPoint(s.x, s.y)) return true;
    }
  }
  return false;
}

export async function fetchOceanBelief(): Promise<OceanBeliefResponse> {
  const res = await fetch(withChar("/api/ocean/belief"));
  if (!res.ok) throw new Error(`/api/ocean/belief ${res.status}`);
  return (await res.json()) as OceanBeliefResponse;
}

/** A track is known to lie within this many tiles (`spread`): drawn as a place, not an area. */
export const BELIEF_PINNED_TILES = 6;
/** A cloud wider than this (about a search's reach) says nothing about where the contact is: not drawn. */
export const BELIEF_LOST_TILES = 150;
/** Seconds of travel its course arrow shows. */
export const BELIEF_ARROW_S = 15;
/** Passive NPC ships: room for the hull only (docs/FISHING_AI.md §2, Layer A). */
export const PASSIVE_RING_TILES = 14;
/** Hostile NPC ships: how far their cannons reach (docs/NOTES.md "NPC cannons reach 21 tiles"). */
export const HOSTILE_RING_TILES = 21;

/** Each Spyglass row's track, in row order: same name and kind, the nearest distances paired first, and no track
 *  given to two rows. Null for a row the belief has no track for. */
export function matchTracks(hits: readonly SpyglassHit[], tracks: readonly BeliefTrack[]): Array<BeliefTrack | null> {
  const pairs: Array<{ hit: number; track: BeliefTrack; off: number }> = [];
  hits.forEach((h, hit) => {
    for (const track of tracks) {
      if (track.name === h.name && track.kind === h.kind) pairs.push({ hit, track, off: Math.abs(track.distance - h.distance) });
    }
  });
  pairs.sort((a, b) => a.off - b.off);
  const out = new Array<BeliefTrack | null>(hits.length).fill(null);
  const taken = new Set<number>();
  for (const { hit, track } of pairs) {
    if (out[hit] || taken.has(track.id)) continue;
    out[hit] = track;
    taken.add(track.id);
  }
  return out;
}

export interface TrackChip {
  kind: "infamy" | "infamy-unknown" | "evade" | "watch" | "nearing" | "leaving" | "passive" | "spread";
  text: string;
  title: string;
}

/** What is known of a player ship's Infamy: "INF ≥ 7", or "INF ?" when it showed no farther off than its hull would
 *  with none, which says nothing. Null for what is no player ship, and for a friend with nothing to say. */
export function infamyText(t: Pick<BeliefTrack, "kind" | "infamy">): string | null {
  if (t.kind !== "player_unknown" && t.kind !== "player_infamous" && t.kind !== "player_friendly") return null;
  if (t.infamy > 0) return `INF ≥ ${t.infamy}`;
  return t.kind === "player_friendly" ? null : "INF ?";
}

/** What the belief adds to a contact's Spyglass row. */
export function trackChips(t: BeliefTrack): TrackChip[] {
  const out: TrackChip[] = [];
  if (t.tier === "evade") out.push({ kind: "evade", text: "EVADE", title: t.why });
  else if (t.tier === "watch") out.push({ kind: "watch", text: "WATCH", title: t.why || "nothing says it is after us" });
  else if (t.tier === "passive_npc") out.push({ kind: "passive", text: "PASSIVE", title: t.why });
  const infamy = infamyText(t);
  if (infamy !== null) {
    out.push(
      t.infamy > 0
        ? { kind: "infamy", text: infamy, title: "the least its Infamy can be, inferred from how far off it showed, by the wiki's wake table" }
        : {
            kind: "infamy-unknown",
            text: infamy,
            title: "its Infamy is unknown: it has shown no farther off than its hull would with none. That does not make it safe",
          },
    );
  }
  if (t.range_rate !== null && Math.abs(t.range_rate) >= 0.5) {
    const nearing = t.range_rate < 0;
    out.push({
      kind: nearing ? "nearing" : "leaving",
      text: `${nearing ? "" : "+"}${t.range_rate.toFixed(1)}/s`,
      title: `${nearing ? "nearing" : "drawing away"}, tiles a second between its last two readings (our own sailing included)`,
    });
  }
  const spread = Math.round(t.spread);
  if (spread >= 1) out.push({ kind: "spread", text: `±${spread}`, title: `its place is known to about ${spread} tiles` });
  return out;
}

/** The tiles Prom Night (a medium dragonship, multi 0xC) lies on at a pose: [x0, y0, x1, y1), ends left out. Her bow
 * reaches a tile less far from her middle than her stern. */
export function ghostHull([x, y, facing]: [number, number, number]): [number, number, number, number] {
  switch (facing & 6) {
    case 0:
      return [x - 2, y - 5, x + 3, y + 7];
    case 2:
      return [x - 6, y - 2, x + 6, y + 3];
    case 4:
      return [x - 2, y - 6, x + 3, y + 6];
    default:
      return [x - 5, y - 2, x + 7, y + 3];
  }
}

/** The tile a track's course leads to in BELIEF_ARROW_S, or null while it seems to lie still. */
export function trackHeading(t: BeliefTrack): Tile | null {
  const [vx, vy] = t.vel;
  if (t.still >= 0.5 || Math.hypot(vx, vy) <= 1) return null;
  return [t.pos[0] + vx * BELIEF_ARROW_S, t.pos[1] + vy * BELIEF_ARROW_S];
}

/** A fishing spot track the map already shows exactly: a spot in view, or the tracked arrow, on its place. */
export function spotShownExactly(t: BeliefTrack, exact: ReadonlyArray<{ x: number; y: number }>): boolean {
  if (t.kind !== "fishing_spot") return false;
  return exact.some((e) => {
    const [x, y] = seamTile(t.pos, [e.x, e.y]);
    return Math.max(Math.abs(x - e.x), Math.abs(y - e.y)) <= BELIEF_PINNED_TILES;
  });
}

/** A spot skill part's name, tint and where the game shows it. */
export const SKILL_PARTS: Record<SkillPart, { label: string; color: string; where: string }> = {
  fishing: { label: "Fishing", color: "#38bdf8", where: "read from the skill list on login" },
  links: { label: "links", color: "#a78bfa", where: "open the chain menu" },
  harvest: { label: "harvest", color: "#4ade80", where: "open [aspect" },
  ship: { label: "ship", color: "#fbbf24", where: "open the Ship Menu's stats, page 2" },
  net: { label: "net", color: "#f472b6", where: "click the net" },
};
const SKILL_PART_OLD_S = 3600;

export interface SkillSegment {
  part: SkillPart;
  /** Share of the bar, in percent. */
  pct: number;
  /** Read over an hour ago. */
  old: boolean;
  title: string;
}

export interface SkillBar {
  segments: SkillSegment[];
  unknown: SkillPart[];
  /** Where the target stands on the bar, in percent (100 until the parts add up to more). */
  targetPct: number;
}

/** The spot skill's parts as a stacked bar against the target; null while none has been seen. */
export function skillBar(f: FisherState): SkillBar | null {
  const known = f.parts.filter((p) => p.value !== null);
  if (known.length === 0) return null;
  const scale = Math.max(f.target, known.reduce((n, p) => n + p.value!, 0));
  return {
    segments: known.map((p) => {
      const notes = [`${SKILL_PARTS[p.part].label} ${p.value}`];
      if (p.part === "net" && f.net) {
        const { leather, exceptional, mastercrafted } = f.net;
        notes.push(`${mastercrafted ? "mastercrafted " : ""}${exceptional ? "exceptional " : ""}${leather}`);
        if (mastercrafted === null) notes.push("click the net to see whether it is mastercrafted (+8)");
      }
      const old = p.age_s !== null && p.age_s > SKILL_PART_OLD_S;
      if (old) notes.push(`read ${Math.floor(p.age_s! / SKILL_PART_OLD_S)} h ago: ${SKILL_PARTS[p.part].where}`);
      return { part: p.part, pct: (p.value! / scale) * 100, old, title: notes.join(" · ") };
    }),
    unknown: f.parts.filter((p) => p.value === null).map((p) => p.part),
    targetPct: (f.target / scale) * 100,
  };
}

function parseGauge(lines: string[], label: string): Gauge | null {
  const idx = lines.indexOf(label);
  if (idx < 0 || idx + 1 >= lines.length) return null;
  const m = /^(\d+)\/(\d+)$/.exec(lines[idx + 1]!.trim());
  if (!m) return null;
  const cur = Number(m[1]);
  const max = Number(m[2]);
  return { cur, max, pct: max > 0 ? Math.round((cur / max) * 100) : 0 };
}

const SHIP_REPAIR_BUTTON = 13;

/** Ship Repair's status on the Ship Abilities hotbar 0x69C42589: "Ready" or its cooldown ("2m 26s"). The
 *  hotbar also shows a "Ready"/cooldown line for each installed ability (Mariner's Fortune) in its left
 *  column, and equal strings share one line, so the line order says nothing: the repair status is the text
 *  laid out at the repair button (`{ text 267 286 2655 n … }{ button 272 254 2151 2154 1 0 13 }`). */
export function parseShipRepairStatus(g: Gump): string | null {
  const tokens = gumpTokens(g.layout ?? "");
  const btn = tokens.find((p) => p[0]?.toLowerCase() === "button" && p.length >= 8 && Number(p[7]) === SHIP_REPAIR_BUTTON);
  if (!btn) return null;
  const bx = Number(btn[1]);
  const by = Number(btn[2]);
  let status: string | null = null;
  let nearest = Infinity;
  for (const t of gumpTexts(tokens, g.lines ?? [])) {
    const dx = Math.abs(t.x - bx);
    const dy = Math.abs(t.y - by);
    if (dx <= 48 && dy <= 48 && dx + dy < nearest) {
      nearest = dx + dy;
      status = t.text.trim();
    }
  }
  return status;
}

/** Build the Ship HUD snapshot when onboard a ship (null when on land/not boating). */
export function parseShipHud(
  world: Snapshot | undefined,
  selfSerial: HexSerial | null,
  truth: Tile | null,
  nowT: number | null,
  ownShip: ShipMulti | null,
): ShipHud | null {
  if (!world) return null;
  const statusG = findGump(world.gumps, GUMP_SHIP_STATUS);
  const abilitiesG = findGump(world.gumps, GUMP_SHIP_ABILITIES);
  const controlsG = findGump(world.gumps, GUMP_SHIP_CONTROLS);
  const crewG = findGump(world.gumps, GUMP_SHIP_CREW);
  const spyG = findGump(world.gumps, GUMP_SPYGLASS);

  const hasOpenShipUi = Boolean(statusG?.open || abilitiesG?.open || controlsG?.open || crewG?.open);
  if (!ownShip && !hasOpenShipUi) return null;

  const sLines = statusG?.lines ?? [];
  const name = sLines[0]?.trim() || ownShip?.label || "Ship";
  const hull = parseGauge(sLines, "Hull");
  const sails = parseGauge(sLines, "Sails");
  const guns = parseGauge(sLines, "Guns");

  const repairStatus = abilitiesG ? parseShipRepairStatus(abilitiesG) : null;

  const cLines = controlsG?.lines ?? [];
  const tIdx = cLines.indexOf("Targeting Mode");
  const targetingMode = tIdx >= 0 && tIdx + 1 < cLines.length ? cLines[tIdx + 1]! : null;

  // Match crew names from 0x66B1ACF3 against live mobiles for HP bars
  const crewNames = (crewG?.lines ?? []).filter((l) => l.trim().length > 0);
  const mobilesByName = new Map<string, { serial: HexSerial; hp: number | null; hpMax: number | null }>();
  for (const [ms, m] of Object.entries(world.mobiles)) {
    const nm = m.name || world.labels?.[ms];
    if (nm) {
      mobilesByName.set(nm.toLowerCase(), {
        serial: ms,
        hp: m.hits ?? null,
        hpMax: m.hits_max ?? null,
      });
    }
  }
  const crew: CrewEntry[] = crewNames.map((cn) => {
    const match = mobilesByName.get(cn.toLowerCase());
    return {
      name: cn,
      serial: match?.serial,
      hp: match?.hp ?? null,
      hpMax: match?.hpMax ?? null,
    };
  });

  // Detect any Castaway escort aboard our ship
  let castaway: CastawayEntry | null = null;
  const ownBoat = ownShip ? world.boats?.[ownShip.serial] : undefined;
  const candidateMobs = ownBoat?.passengers?.length ? ownBoat.passengers : Object.keys(world.mobiles);
  for (const ms of candidateMobs) {
    if (ms === selfSerial) continue;
    const m = world.mobiles[ms];
    if (!m) continue;
    const nm = m.name || world.labels?.[ms] || "";
    if (nm.toLowerCase().includes("castaway")) {
      const lbl = world.labels?.[ms] ?? "";
      const tm = /\(([^)]+)\)/.exec(lbl);
      castaway = { serial: ms, name: nm, town: tm?.[1] };
      break;
    }
  }

  // Ship's hold hatch + contents
  let hold: HoldSummary | null = null;
  const holdSerial = findHoldSerial(world, ownShip, truth);
  if (holdSerial) {
    const hi = world.items[holdSerial];
    const lbl = hi?.name || world.labels?.[holdSerial] || "";
    const cm = /\[(\d+)\/(\d+)\s+items\]/i.exec(lbl);
    let loadedItems = 0;
    let gold = 0;
    let doubloons = 0;
    let fishCount = 0;
    for (const it of Object.values(world.items)) {
      if (it.container !== holdSerial) continue;
      loadedItems++;
      const amt = it.amount ?? 1;
      if (it.graphic === GOLD_GRAPHIC) gold += amt;
      else if (it.graphic === DOUBLOON_GRAPHIC) doubloons += amt;
      else if (it.graphic !== undefined && FISH_LOOT_GRAPHICS.has(it.graphic)) fishCount += amt;
    }
    hold = {
      serial: holdSerial,
      label: lbl || undefined,
      itemCount: cm ? Number(cm[1]) : undefined,
      itemCap: cm ? Number(cm[2]) : undefined,
      loadedItems,
      gold,
      doubloons,
      fishCount,
    };
  }

  const fallbackOrigin: SpyglassScan | null =
    world.spyglass_scan ?? (truth ? { x: truth[0], y: truth[1], z: world.self.z, t: nowT } : null);
  const spyglass = spyG ? parseSpyglassGump(spyG, fallbackOrigin, nowT) : null;

  return {
    name,
    ownShip,
    facing: ownShip?.facing ?? null,
    movingDir: ownShip?.movingDir ?? null,
    speedTps: ownShip?.speedTps ?? null,
    hull,
    sails,
    guns,
    repairStatus,
    targetingMode,
    crew,
    castaway,
    hold,
    spyglass,
    tracking: world.tracking?.arrow ?? null,
  };
}

function findHoldSerial(world: Snapshot, ownShip: ShipMulti | null, truth: Tile | null): HexSerial | null {
  const boat = ownShip ? world.boats?.[ownShip.serial] : undefined;
  if (boat?.passengers) {
    for (const ps of boat.passengers) {
      const comp = world.items[ps];
      if (comp && isHoldHatch(comp)) return ps;
    }
  }
  const ref: Tile | null = ownShip ? [ownShip.x, ownShip.y] : truth;
  if (!ref) return null;
  for (const [s, it] of Object.entries(world.items)) {
    if (it.container === undefined && isHoldHatch(it) && it.x !== undefined && it.y !== undefined) {
      if (Math.max(Math.abs(it.x - ref[0]), Math.abs(it.y - ref[1])) <= 10) return s;
    }
  }
  return null;
}

/** Cluster in-view Fishing Spot water items and detect active 3x3 fishing nets. */
export function detectFishingOverlay(world: Snapshot | undefined, ownShip: ShipMulti | null): FishingOverlay {
  const absorbedSerials = new Set<HexSerial>();
  const netTiles: Tile[] = [];
  let netCenter: Tile | null = null;
  if (!world) return { spots: [], netTiles, netCenter, absorbedSerials };

  const spotSeeds: Array<{ serial: HexSerial; x: number; y: number }> = [];
  const waterDecor: Array<{ serial: HexSerial; x: number; y: number; it: Item }> = [];

  for (const [serial, it] of Object.entries(world.items)) {
    if (it.container !== undefined || it.data_type === 2 || it.x === undefined || it.y === undefined) continue;
    const g = it.graphic ?? 0;
    const z = it.z ?? 0;
    if (z === -5 && NET_GRAPHICS.has(g)) {
      netTiles.push([it.x, it.y]);
      absorbedSerials.add(serial);
      if (g === 0x0dca) netCenter = [it.x, it.y];
      continue;
    }
    const label = it.name || world.labels?.[serial] || "";
    if (z <= FISHING_SPOT_MAX_Z && (FISHING_SPOT_GRAPHICS.has(g) || label.toLowerCase().includes("fishing spot"))) {
      spotSeeds.push({ serial, x: it.x, y: it.y });
      absorbedSerials.add(serial);
    } else if (z <= 10 && (!ownShip || Math.max(Math.abs(it.x - ownShip.x), Math.abs(it.y - ownShip.y)) > 6)) {
      waterDecor.push({ serial, x: it.x, y: it.y, it });
    }
  }

  if (!netCenter && netTiles.length > 0) {
    const sx = netTiles.reduce((a, t) => a + t[0], 0) / netTiles.length;
    const sy = netTiles.reduce((a, t) => a + t[1], 0) / netTiles.length;
    netCenter = [Math.round(sx), Math.round(sy)];
  }

  // Connected-component clustering of spot seeds within Chebyshev 5 tiles
  const spots: FishingSpotCluster[] = [];
  const used = new Array<boolean>(spotSeeds.length).fill(false);
  for (let i = 0; i < spotSeeds.length; i++) {
    if (used[i]) continue;
    used[i] = true;
    const members = [spotSeeds[i]!];
    for (let k = 0; k < members.length; k++) {
      const a = members[k]!;
      for (let j = 0; j < spotSeeds.length; j++) {
        if (used[j]) continue;
        const b = spotSeeds[j]!;
        if (Math.max(Math.abs(a.x - b.x), Math.abs(a.y - b.y)) <= 5) {
          used[j] = true;
          members.push(b);
        }
      }
    }
    const cx = Math.round(members.reduce((s, m) => s + m.x, 0) / members.length);
    const cy = Math.round(members.reduce((s, m) => s + m.y, 0) / members.length);
    spots.push({ serial: members[0]!.serial, x: cx, y: cy, count: members.length });
  }

  // Absorb nearby decorative water items (wooden logs, palm fronds, reeds, waves) around each cluster
  // so MapGrid shows a clean Fishing Spot marker rather than 60 grey ground-item dots.
  if (spots.length > 0) {
    for (const d of waterDecor) {
      if (spots.some((sp) => Math.max(Math.abs(d.x - sp.x), Math.abs(d.y - sp.y)) <= 4)) {
        absorbedSerials.add(d.serial);
      }
    }
  }

  return { spots, netTiles, netCenter, absorbedSerials };
}

/** Whether the shorter way from `a` to `b` leads over a seam of the ocean. */
export function overSeam(a: Tile, b: Tile): boolean {
  return Math.abs(b[0] - a[0]) > OCEAN_WRAP_WIDTH / 2 || Math.abs(b[1] - a[1]) > OCEAN_WRAP_HEIGHT / 2;
}

/** Distance from `from` to `to`, and whether it is over a seam (harness/ocean_nav.py ocean_dist). */
export function oceanDistance(from: Tile, to: Tile): { tiles: number; wrapped: boolean } {
  const [x, y] = seamTile(to, from);
  return { tiles: Math.round(Math.hypot(x - from[0], y - from[1])), wrapped: overSeam(from, to) };
}

/** `p` as seen from `ref`, the short way round the ocean: past a seam it runs on beyond the map's edge. */
export function seamTile(p: Tile, ref: Tile): Tile {
  const near = (v: number, from: number, size: number) =>
    Math.abs(v - from) <= size / 2 ? v : v > from ? v - size : v + size;
  return [near(p[0], ref[0], OCEAN_WRAP_WIDTH), near(p[1], ref[1], OCEAN_WRAP_HEIGHT)];
}

/** Shortest 8-way compass direction from `from` to `to`, accounting for the ocean's wrap. */
export function compassBearing(from: Tile, to: Tile): string {
  const [x, y] = seamTile(to, from);
  const dx = x - from[0];
  const dy = y - from[1];
  const deg = ((Math.atan2(dy, dx) * 180) / Math.PI + 90 + 360) % 360;
  const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  return dirs[Math.round(deg / 45) % 8] ?? "N";
}

export type DockmasterKind = "owned" | "allied" | "public";

export interface Dockmaster {
  id: string;
  name: string;
  kind: DockmasterKind;
  facet: number;
  x: number;
  y: number;
  z: number | null;
  serial: HexSerial | null;
  source: string;
  note?: string | null;
  last_used_t?: number | null;
}

export interface DockmastersResponse {
  dockmasters: Dockmaster[];
  store: boolean;
}

export const DOCKMASTER_COLORS: Record<DockmasterKind, { stroke: string; fill: string; text: string; tag: string }> = {
  owned: { stroke: "#facc15", fill: "rgba(250, 204, 21, 0.28)", text: "#fef08a", tag: "Owned" },
  allied: { stroke: "#4ade80", fill: "rgba(74, 222, 128, 0.26)", text: "#bbf7d0", tag: "Allied" },
  public: { stroke: "#2dd4bf", fill: "rgba(45, 212, 191, 0.22)", text: "#99f6e4", tag: "Public" },
};

export async function fetchDockmasters(): Promise<DockmastersResponse> {
  const res = await fetch("/api/dockmasters");
  if (!res.ok) throw new Error(`/api/dockmasters ${res.status}`);
  return (await res.json()) as DockmastersResponse;
}

/** Whether a mobile is a land NPC to hide while in boat mode: invulnerable (notoriety 7)
 *  mobiles that are not carried on any boat and are not a Castaway. */
export function isBoatLandNpc(notoriety: number | undefined, caption: string, onBoat: boolean): boolean {
  if (notoriety !== 7 || onBoat) return false;
  return !/\bcastaway\b/i.test(caption);
}

/** A player-ship contact the alarm remembers: what its Spyglass row said, when it was last read, and whether
 *  its coming inside 60 tiles rings (not again until it has been out past 70). */
export interface PlayerShipContact {
  kind: SpyglassKind;
  name: string;
  distance: number;
  angleRad: number;
  t: number;
  armed: boolean;
}

export interface PlayerShipAlarmState {
  /** Remembered contacts not yet forgotten; absent before the first scan. */
  contacts?: PlayerShipContact[];
  active: boolean;
  count: number;
  closest: number | null;
  lastSeenT: number | null;
}

export const PLAYER_SHIP_CLOSE_TILES = 60;
export const PLAYER_SHIP_CLEAR_S = 15;
/** harness/boat_alarm.py REARM_TILES, SCAN_S, MAX_CLOSING_TPS, JUMP_SLACK_TILES, NEAR_JUMP_TILES. */
const PLAYER_SHIP_REARM_TILES = 70;
const SPYGLASS_SCAN_S = 6;
const PLAYER_SHIP_MAX_CLOSING_TPS = 16;
const PLAYER_SHIP_JUMP_SLACK_TILES = 10;
const PLAYER_SHIP_NEAR_JUMP_TILES = 35;

/** Fewest tiles a ship has moved, relative to us, between two Spyglass readings (harness/boat_alarm.py
 *  least_displacement): a compass word stands for the bearings within 22.5 degrees of it. */
function leastDisplacement(a: { distance: number; angleRad: number }, b: { distance: number; angleRad: number }): number {
  const sep = Math.abs(a.angleRad - b.angleRad) % (2 * Math.PI);
  const gap = Math.max(0, Math.min(sep, 2 * Math.PI - sep) - Math.PI / 4);
  return Math.sqrt(Math.max(0, a.distance ** 2 + b.distance ** 2 - 2 * a.distance * b.distance * Math.cos(gap)));
}

/** Player-ship alarm over successive Spyglass scans (the twin of harness/boat_alarm.py PlayerShipWatch): every
 *  threat row is matched to a remembered contact of the same kind and name that could have sailed there: at most
 *  one scan's travel however long ago it was seen, and at most 35 tiles within 70 tiles of us. Fires for
 *  - a row that matches none: a new ship, also when another left in the same scan, and a red one among known
 *    orange ones;
 *  - a known contact coming inside 60 tiles, again only after it has been out past 70;
 *  - a contact back after a missed scan when the scan shows more threats than the last one that showed any.
 *  A contact is forgotten 15 s after its last sighting: a lone one back where it was after one missed scan
 *  stays quiet. */
export function stepPlayerShipAlarm(
  prev: PlayerShipAlarmState,
  hits: SpyglassHit[],
  nowS: number,
): { fire: boolean; next: PlayerShipAlarmState } {
  const known = (prev.contacts ?? []).filter((c) => nowS - c.t < PLAYER_SHIP_CLEAR_S);
  const lastT = Math.max(...known.map((c) => c.t)); // the last scan that showed a threat
  const lastCount = known.filter((c) => c.t === lastT).length;
  const seen: PlayerShipContact[] = [];
  let fire = false;
  let back = false; // a row matched to a contact that scan did not show
  const threats = hits.filter((h) => h.kind === "player_unknown" || h.kind === "player_infamous");
  for (const h of threats.sort((a, b) => a.distance - b.distance)) {
    const near = h.distance <= PLAYER_SHIP_REARM_TILES;
    let match = -1;
    let matchD = Infinity;
    for (let i = 0; i < known.length; i++) {
      const c = known[i]!;
      if (c.kind !== h.kind || c.name !== h.name) continue;
      const reach = PLAYER_SHIP_MAX_CLOSING_TPS * Math.min(nowS - c.t, SPYGLASS_SCAN_S) + PLAYER_SHIP_JUMP_SLACK_TILES;
      const d = leastDisplacement(c, h);
      if (d <= (near ? Math.min(reach, PLAYER_SHIP_NEAR_JUMP_TILES) : reach) && d < matchD) {
        match = i;
        matchD = d;
      }
    }
    let armed = true;
    if (match < 0) fire = true;
    else {
      const c = known.splice(match, 1)[0]!;
      armed = c.armed;
      if (c.t < lastT) back = true;
    }
    if (h.distance <= PLAYER_SHIP_CLOSE_TILES) {
      if (match >= 0 && armed) fire = true;
      armed = false;
    } else if (h.distance > PLAYER_SHIP_REARM_TILES) armed = true;
    seen.push({ kind: h.kind, name: h.name, distance: h.distance, angleRad: h.angleRad, t: nowS, armed });
  }
  if (back && threats.length > lastCount) fire = true;
  const contacts = [...seen, ...known];
  return {
    fire,
    next: {
      contacts,
      active: contacts.length > 0,
      count: contacts.length,
      closest: contacts.length > 0 ? Math.min(...contacts.map((c) => c.distance)) : null,
      lastSeenT: seen.length > 0 ? nowS : prev.lastSeenT,
    },
  };
}

let cachedFoghornAudio: HTMLAudioElement | null = null;

/** Synthesize urgent 3-strike brass ship's bell via Web Audio API (fallback if /api/sound/foghorn.wav is unavailable). */
function playWebAudioFoghorn(): void {
  const AC = window.AudioContext;
  if (!AC) return;
  const ctx = new AC();
  const t0 = ctx.currentTime + 0.02;
  const master = ctx.createGain();
  master.gain.setValueAtTime(0.55, t0);
  master.connect(ctx.destination);

  // Urgent 3-strike brass ship's bell (F5 = 698.46 Hz + warm bronze partials)
  const bellPartials: Array<[number, number, number]> = [
    [1.0, 0.35, 0.5],
    [1.19, 0.18, 0.38],
    [2.0, 0.16, 0.25],
    [2.76, 0.11, 0.16],
  ];
  for (const strike of [0, 0.17, 0.34]) {
    for (const [ratio, amp, decay] of bellPartials) {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(698.46 * ratio, t0 + strike);
      g.gain.setValueAtTime(0.0001, t0 + strike);
      g.gain.linearRampToValueAtTime(amp, t0 + strike + 0.005);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + strike + decay * 2.2);
      osc.connect(g).connect(master);
      osc.start(t0 + strike);
      osc.stop(t0 + strike + decay * 2.3);
    }
  }
  window.setTimeout(() => void ctx.close(), 1700);
}

/** Play the nautical player-ship alarm (server-synthesized WAV, falling back to Web Audio API). */
export function playFoghorn(): void {
  try {
    if (!cachedFoghornAudio) {
      cachedFoghornAudio = new Audio("/api/sound/foghorn.wav");
    }
    cachedFoghornAudio.currentTime = 0;
    const p = cachedFoghornAudio.play();
    if (p) {
      p.catch(() => {
        playWebAudioFoghorn();
      });
    }
  } catch {
    playWebAudioFoghorn();
  }
}
