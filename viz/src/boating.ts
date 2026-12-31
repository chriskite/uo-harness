/**
 * Boating & ship-fishing visualization helpers (docs/BOATING.md):
 * - Separates ship multis from land houses and identifies our own ship
 * - Parses the 4 Ship Hotbars + Spyglass continuous-search gump (0xAC42384C)
 * - Classifies Spyglass radar contacts (Fishing Spots, NPC ships, Player ships, Bosses)
 * - Clusters in-view Fishing Spot water items and detects active 3x3 fishing nets
 */
import type { FootprintTile, House } from "./multis.ts";
import type { BoatState, Gump, HexSerial, Item, Snapshot, SpyglassScan, Tile, TrackingArrow } from "./types.ts";

export const GUMP_SHIP_STATUS = 0x492824c5;
export const GUMP_SHIP_ABILITIES = 0x69c42589;
export const GUMP_SHIP_CONTROLS = 0x1b2ddd64;
export const GUMP_SHIP_CREW = 0x66b1acf3;
export const GUMP_SPYGLASS = 0xac42384c;

export const HOLD_HATCH_GRAPHIC = 0x3eb9;
export const TILLERMAN_GRAPHIC = 0x3e4b;
export const GOLD_GRAPHIC = 0x0eed;
export const DOUBLOON_GRAPHIC = 0x0f33;

/** 3x3 fishing net tile graphics spawned in water (z = -5) while fishing a spot. */
export const NET_GRAPHICS = new Set<number>([
  0x0dc8, 0x0dc9, 0x0dca, 0x0dcb, 0x0dd1, 0x0dd2, 0x0dd3, 0x0dd4, 0x0dd5,
]);

/** Primary clickable Fishing Spot item graphics observed across ocean spot themes. */
export const FISHING_SPOT_GRAPHICS = new Set<number>([
  0x70b9, 0x70c1, // floating baskets
  0x7094, // swordfish / school
  0x3421, 0x3486, 0x348e, 0x34ac, 0x34b0, // animated water ripples / rocks
  0x683b, 0x683e, 0x683f, // marsh foliage / seaweed
  0x6bf9, // submerged rowboat
  0x99b1, // mushroom formation / coral
  0x1444, // floating barrel wreck
]);

const FISH_LOOT_GRAPHICS = new Set<number>([
  0x1e1e, 0x1e1c, 0x09cc, 0x44d1, 0x44d3, 0x0dca, 0x709d, 0x70a8, 0x3b04,
  0xb881, 0xb884, 0xb885, 0xb89f, 0xacc3, 0xace4,
]);

/** Approximate ocean East-West wrap width (observed 4699 -> 31 in 20261230_181501). */
export const OCEAN_WRAP_JUMP = 32;
export const OCEAN_WRAP_THRESHOLD = 2400;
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
        if (comp.graphic === HOLD_HATCH_GRAPHIC) ship.holdPos = [comp.x, comp.y];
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
      if (it.graphic === HOLD_HATCH_GRAPHIC && !ownShip.holdPos) ownShip.holdPos = [it.x, it.y];
      if (it.graphic === TILLERMAN_GRAPHIC && !ownShip.tillermanPos) ownShip.tillermanPos = [it.x, it.y];
    }
  }

  return { houses, ships, ownShip };
}

/** Classify a Spyglass 0xAC42384C row by icon and Outlands hue (docs/BOATING.md §3.3). */
export function classifySpyglassHit(icon: number, hue: number, name: string): SpyglassKind {
  if (icon === 28837 || hue === 2603 || name.toLowerCase().includes("fishing spot")) {
    return "fishing_spot";
  }
  if (icon === 5363) {
    if (hue === 2102) return "npc_ship";
    if (hue === 1256) return "player_unknown";
    if ((hue >= 60 && hue <= 79) || (hue >= 1400 && hue <= 1450) || (hue >= 2125 && hue <= 2135)) {
      return "player_friendly";
    }
    if ((hue >= 30 && hue <= 45) || (hue >= 1640 && hue <= 1650) || (hue >= 2115 && hue <= 2122)) {
      return "player_infamous";
    }
    return "player_unknown";
  }
  return "boss";
}

/** Shorten verbose Spyglass names for clean map labels. */
export function shortenSpyglassName(name: string, kind: SpyglassKind): string {
  if (kind === "fishing_spot") return "Spot";
  let s = name.replace(/^(a|an)\s+/i, "");
  s = s.replace(/\bship of the line\b/i, "SotL");
  s = s.replace(/\bship\b/i, "").replace(/\s+/g, " ").trim();
  if (s.length > 18) s = s.slice(0, 17) + "…";
  return s || name;
}

/** Parse Spyglass gump 0xAC42384C into radii, Continuous Search state, and radar hits. */
export function parseSpyglassGump(
  g: Gump,
  scanOrigin: SpyglassScan | null,
  nowT: number | null,
): SpyglassState {
  const lines = g.lines ?? [];
  const lay = g.layout ?? "";
  const tokens = lay.match(/\{[^}]+\}/g) ?? [];

  let continuous = false;
  interface RawRow {
    btn: number;
    y: number;
    icon: number;
    hue: number;
    texts: Array<{ y: number; hue: number; text: string }>;
  }
  const rows: RawRow[] = [];

  for (const raw of tokens) {
    const parts = raw.slice(1, -1).trim().split(/\s+/);
    const cmd = parts[0]?.toLowerCase();
    if (cmd === "button" && parts.length >= 8) {
      const y = Number(parts[2]);
      const artUp = Number(parts[3]);
      const bid = Number(parts[7]);
      if (bid === 12) {
        continuous = artUp === 2154;
      } else if (bid >= 100 && bid < 120) {
        rows.push({ btn: bid, y, icon: 0, hue: 0, texts: [] });
      }
    }
  }

  for (const raw of tokens) {
    const parts = raw.slice(1, -1).trim().split(/\s+/);
    const cmd = parts[0]?.toLowerCase();
    if ((cmd === "tilepic" || cmd === "tilepichue") && parts.length >= 4) {
      const x = Number(parts[1]);
      const y = Number(parts[2]);
      const art = Number(parts[3]);
      const hue = cmd === "tilepichue" && parts.length >= 5 ? Number(parts[4]) : 0;
      if (x >= 130) {
        const row = rows.find((r) => Math.abs(y - r.y) <= 15);
        if (row) {
          row.icon = art;
          row.hue = hue;
        }
      }
    } else if (cmd === "text" && parts.length >= 5) {
      const x = Number(parts[1]);
      const y = Number(parts[2]);
      const hue = Number(parts[3]);
      const idx = Number(parts[4]);
      const text = lines[idx];
      if (x >= 190 && text !== undefined) {
        const row = rows.find((r) => Math.abs(y - r.y) <= 20);
        if (row) row.texts.push({ y, hue, text });
      }
    }
  }

  const hits: SpyglassHit[] = [];
  for (const row of rows.sort((a, b) => a.y - b.y)) {
    row.texts.sort((a, b) => a.y - b.y);
    if (row.texts.length < 2) continue;
    const nameTxt = row.texts[0]!.text.trim();
    const distTxt = row.texts[1]!.text.trim();
    const m = /^(\d+)\s+Tiles?\s+([A-Za-z]+)$/i.exec(distTxt);
    if (!m) continue;
    const distance = Number(m[1]);
    const dirKey = m[2]!.toLowerCase();
    const angleRad = COMPASS_ANGLES[dirKey];
    if (angleRad === undefined) continue;
    const hue = row.hue || row.texts[0]!.hue;
    const kind = classifySpyglassHit(row.icon, hue, nameTxt);
    hits.push({
      name: nameTxt,
      shortName: shortenSpyglassName(nameTxt, kind),
      kind,
      distance,
      direction: m[2]!,
      dirShort: COMPASS_SHORT[dirKey] ?? m[2]!,
      angleRad,
      icon: row.icon,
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

function parseGauge(lines: string[], label: string): Gauge | null {
  const idx = lines.indexOf(label);
  if (idx < 0 || idx + 1 >= lines.length) return null;
  const m = /^(\d+)\/(\d+)$/.exec(lines[idx + 1]!.trim());
  if (!m) return null;
  const cur = Number(m[1]);
  const max = Number(m[2]);
  return { cur, max, pct: max > 0 ? Math.round((cur / max) * 100) : 0 };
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

  const aLines = abilitiesG?.lines ?? [];
  const repairStatus = aLines.find((l) => l === "Ready" || /^\d+[ms]/.test(l)) ?? null;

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

  // Ship's hold hatch (0x3EB9) + contents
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
      if (world.items[ps]?.graphic === HOLD_HATCH_GRAPHIC) return ps;
    }
  }
  const ref: Tile | null = ownShip ? [ownShip.x, ownShip.y] : truth;
  if (!ref) return null;
  for (const [s, it] of Object.entries(world.items)) {
    if (it.container === undefined && it.graphic === HOLD_HATCH_GRAPHIC && it.x !== undefined && it.y !== undefined) {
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
    if (z <= -2 && FISHING_SPOT_GRAPHICS.has(g)) {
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

/** Distance from `from` to `to`, flagging East-West ocean wrap when |dx| > OCEAN_WRAP_THRESHOLD. */
export function oceanDistance(from: Tile, to: Tile): { tiles: number; wrapped: boolean } {
  const dx = Math.abs(to[0] - from[0]);
  const dy = Math.abs(to[1] - from[1]);
  if (dx > OCEAN_WRAP_THRESHOLD) {
    const wdx = Math.max(0, 4700 - dx);
    return { tiles: Math.round(Math.hypot(wdx, dy)), wrapped: true };
  }
  return { tiles: Math.round(Math.hypot(dx, dy)), wrapped: false };
}

/** Shortest 8-way compass direction from `from` to `to`, accounting for East-West ocean wrap. */
export function compassBearing(from: Tile, to: Tile): string {
  let dx = to[0] - from[0];
  const dy = to[1] - from[1];
  if (Math.abs(dx) > OCEAN_WRAP_THRESHOLD) {
    dx = dx > 0 ? dx - 4700 : dx + 4700;
  }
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

export interface PlayerShipAlarmState {
  active: boolean;
  count: number;
  closest: number | null;
  lastSeenT: number | null;
}

export const PLAYER_SHIP_CLOSE_TILES = 60;
export const PLAYER_SHIP_CLEAR_S = 15;

/** Anti-spam state machine for player-ship sightings (mirrors harness/boat_alarm.py):
 *  triggers on 0 -> >=1 new contact, count increase, or crossing inside 60 tiles; re-arms after 15 s clear. */
export function stepPlayerShipAlarm(
  prev: PlayerShipAlarmState,
  hits: SpyglassHit[],
  nowS: number,
): { fire: boolean; next: PlayerShipAlarmState } {
  const threats = hits.filter((h) => h.kind === "player_unknown" || h.kind === "player_infamous");
  if (threats.length === 0) {
    if (prev.lastSeenT !== null && nowS - prev.lastSeenT >= PLAYER_SHIP_CLEAR_S) {
      return { fire: false, next: { active: false, count: 0, closest: null, lastSeenT: prev.lastSeenT } };
    }
    return {
      fire: false,
      next: prev.active ? prev : { active: false, count: 0, closest: null, lastSeenT: prev.lastSeenT },
    };
  }
  const closest = Math.min(...threats.map((h) => h.distance));
  const staleClear = prev.lastSeenT !== null && nowS - prev.lastSeenT >= PLAYER_SHIP_CLEAR_S;
  const fire =
    !prev.active ||
    staleClear ||
    threats.length > prev.count ||
    (closest <= PLAYER_SHIP_CLOSE_TILES && (prev.closest === null || prev.closest > PLAYER_SHIP_CLOSE_TILES));
  return {
    fire,
    next: { active: true, count: threats.length, closest, lastSeenT: nowS },
  };
}

let cachedFoghornAudio: HTMLAudioElement | null = null;

/** Synthesize brass ship's bell + dual-tone marine foghorn via Web Audio API (fallback if /api/sound/foghorn.wav is unavailable). */
function playWebAudioFoghorn(): void {
  const AC = window.AudioContext;
  if (!AC) return;
  const ctx = new AC();
  const t0 = ctx.currentTime + 0.02;
  const master = ctx.createGain();
  master.gain.setValueAtTime(0.45, t0);
  master.connect(ctx.destination);

  // Brass ship's bell double-strike (F5 = 698.46 Hz + bronze partials)
  const bellPartials: Array<[number, number, number]> = [
    [1.0, 0.35, 0.5],
    [1.19, 0.18, 0.38],
    [2.0, 0.16, 0.25],
    [2.76, 0.11, 0.16],
  ];
  for (const strike of [0, 0.25]) {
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

  // Deep dual-tone marine diaphone foghorn (Bb2 + Db3 minor-third brass chord, filtered sawtooth)
  const hStart = t0 + 0.52;
  const hEnd = t0 + 2.25;
  const filter = ctx.createBiquadFilter();
  filter.type = "lowpass";
  filter.frequency.setValueAtTime(520, hStart);
  filter.connect(master);

  for (const [hz, amp] of [[58.27, 0.22], [116.54, 0.42], [138.59, 0.34]] as const) {
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sawtooth";
    osc.frequency.setValueAtTime(hz, hStart);
    osc.frequency.setValueAtTime(hz, hEnd - 0.3);
    osc.frequency.exponentialRampToValueAtTime(hz * 0.935, hEnd);
    g.gain.setValueAtTime(0.0001, hStart);
    g.gain.linearRampToValueAtTime(amp, hStart + 0.09);
    g.gain.setValueAtTime(amp, hEnd - 0.28);
    g.gain.exponentialRampToValueAtTime(0.0001, hEnd);
    osc.connect(g).connect(filter);
    osc.start(hStart);
    osc.stop(hEnd + 0.05);
  }
  window.setTimeout(() => void ctx.close(), 2600);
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
