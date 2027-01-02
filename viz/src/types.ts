// Types for the state-port contract (docs/VISUALIZER.md §1, §1.4, §2.1).
// Snapshot serials are '0x%08X' strings; event serials are ints (serial.ts normalizes).

import type { SpyglassKind } from "./boating.ts";
import type { FieldClock } from "./fieldtimer.ts";
import type { GroundsStatus } from "./grounds.ts";

/** Snapshot-side serial key, always '0x%08X'. */
export type HexSerial = string;

export interface Movement {
  /** Server-true [x, y, z, facing] from the proxy's MoveAuthority. */
  pos: [number, number, number, number] | null;
  self_serial: number | null;
  inflight: number;
  next_seq: number;
  resync_pending: boolean;
  rejects_in_row: number;
  stalled: boolean;
  client_stale: boolean;
}

export interface SkillEntry {
  value: number;
  base: number;
  cap: number;
  lock: number;
}

export interface SelfState {
  serial?: HexSerial;
  name?: string;
  account?: string;
  x: number;
  y: number;
  z: number;
  direction: number;
  position_absolute: boolean;
  position_changes: number;
  hits?: number;
  hits_max?: number;
  mana?: number;
  mana_max?: number;
  stam?: number;
  stam_max?: number;
  gold?: number;
  weight?: number;
  warmode: boolean;
  notoriety?: number;
  /** Facet index (S2C 0xBF sub 8); null before the server names one. */
  map?: number | null;
  /** Body graphic (from S2C 0x20). */
  body?: number;
  /** The body is a ghost (the client's own Mobile.IsDead rule); absent on older proxies. */
  dead?: boolean;
  stats: Record<string, number>;
  skills: Record<string, SkillEntry>;
  skill_names: string[];
}

export interface Mobile {
  name?: string;
  graphic?: number;
  hue?: number;
  hits?: number;
  hits_max?: number;
  mana?: number;
  mana_max?: number;
  stam?: number;
  stam_max?: number;
  notoriety?: number;
  poisoned?: boolean;
  flags?: number;
  x?: number;
  y?: number;
  z?: number;
  direction?: number;
  /** Epoch seconds of the last S2C packet that updated it; absent on older proxies. */
  seen_t?: number;
}

/** A mobile the client dropped (world `last_seen`), as it was then. */
export interface LastSeen extends Mobile {
  /** When it left the live table (epoch seconds; null in untimed replays). */
  t: number | null;
  facet: number | null;
  why: "range" | "facet" | "dead" | "delete";
  dead_t?: number | null;
}

export interface Item {
  name?: string;
  graphic?: number;
  amount?: number;
  x?: number;
  y?: number;
  z?: number;
  dir?: number;
  hue?: number;
  flags?: number;
  /** Parent serial (hex); absent = on the ground. */
  container?: HexSerial;
  layer?: number;
  grid?: number;
  data_type?: number;
  v11?: number;
  v12?: number;
}

export interface Gump {
  serial: HexSerial;
  gump_id: HexSerial;
  x: number;
  y: number;
  layout: string;
  lines: string[];
  open: boolean;
  compressed: boolean;
  responses: number;
}

export interface Target {
  active: boolean;
  target_type: number | null;
  cursor_id: number | null;
  cursor_type: number | null;
}

export interface CensusEntry {
  queries: number;
  sources: string[];
}

export type Buff = { icon_id: number; title?: string; cliloc?: number; description?: string } & Record<string, unknown>;

export interface TrackingArrow {
  arrow_id: number;
  serial: HexSerial;
  x: number;
  y: number;
  z: number;
  text: string;
  mode?: string | null;
  seq?: number;
}

export interface TrackingState {
  hunting: boolean;
  mode: string | null;
  seq: number;
  arrow: TrackingArrow | null;
  hits: TrackingArrow[];
}

export interface BoatState {
  facing: number;
  moving: number;
  speed: number;
  x: number;
  y: number;
  z: number;
  t: number | null;
  passengers: HexSerial[];
}

export interface SpyglassScan {
  x: number;
  y: number;
  z: number;
  t: number | null;
}

/** Who a ship is to us (harness/ocean_belief.py OceanBelief.assess). */
export type BeliefTier = "evade" | "watch" | "hostile_npc" | "passive_npc" | "friendly";

/** One contact as the ocean belief follows it over the Spyglass searches (harness/ocean_belief.py to_json). */
export interface BeliefTrack {
  id: number;
  kind: SpyglassKind;
  name: string;
  /** The middle of its cloud, and the cloud's mean velocity in tiles/s. */
  pos: [number, number];
  vel: [number, number];
  /** Root mean square distance of the cloud from `pos`, in tiles. */
  spread: number;
  /** Share (0..1) of the cloud that lies still. */
  still: number;
  /** Its last reading (tiles) and how many searches have shown it. */
  distance: number;
  rows: number;
  /** Tiles/s between its last two readings, negative = nearing; null with one reading. */
  range_rate: number | null;
  /** Seconds since a search or our own eyes last showed it. */
  age_s: number;
  /** A ship multi in view: `pos` is exact and `cloud` empty. */
  in_view: boolean;
  tier: BeliefTier | null;
  why: string;
  /** The least Infamy that explains how far off it showed, by the wiki's wake table. */
  infamy: number;
  /** Player ships: the mean closest approach (tiles) and the time to it (s). */
  cpa: number | null;
  cpa_s: number | null;
  /** Up to 24 places it may be. */
  cloud: Array<[number, number]>;
}

export interface OceanBelief {
  available: true;
  t: number;
  player_radius: number | null;
  other_radius: number | null;
  tracks: BeliefTrack[];
}

export type SkillPart = "fishing" | "links" | "harvest" | "ship" | "net";

/** The fishing character's spot skill from its parts as the game last showed them (harness/fisher.py to_json). */
export interface FisherState {
  /** The sum of the parts, plain and with Mariner's Fortune; null until every part was seen. */
  skill: number | null;
  with_fortune: number | null;
  /** The skill at which small fish stop. */
  target: number;
  /** Mariner's Fortune runs now. */
  fortune: boolean;
  /** The Harvest tier earns nothing more until it is upgraded. */
  aspect_full: boolean;
  /** `mastercrafted` null: not shown yet (a click on the net shows it). */
  net: { leather: string; exceptional: boolean; mastercrafted: boolean | null } | null;
  parts: Array<{ part: SkillPart; value: number | null; age_s: number | null }>;
}

/** GET /api/ocean/belief: `fisher` whenever the character is aboard a ship, the belief once a search was seen too. */
export type OceanBeliefResponse = (OceanBelief | { available: false }) & { fisher?: FisherState };

export interface Snapshot {
  self: SelfState;
  protocol_version?: number | null;
  characters: string[];
  mobiles: Record<HexSerial, Mobile>;
  /** Mobiles pruned from `mobiles` in the last 30 s (proxies since 2026-10-01; before 2026-12-16 the newest 500). */
  last_seen?: Record<HexSerial, LastSeen>;
  /** Town NPCs (notoriety 7) pruned from `mobiles`, kept for the session (proxies since 2026-12-16). */
  npcs?: Record<HexSerial, LastSeen>;
  /** Latest S2C 0x2F swing per attacker. */
  swings?: Record<HexSerial, { defender: HexSerial; t: number | null }>;
  /** The client's view range (S2C 0xC8). */
  view_range?: number;
  items: Record<HexSerial, Item>;
  gumps: Gump[];
  target: Target;
  tracking?: TrackingState;
  census: Record<HexSerial, CensusEntry>;
  names: Record<HexSerial, string>;
  /** Latest type-6 click label per serial ("Len the banker"), whole session.
   * Absent from proxies started before the field existed. */
  labels?: Record<HexSerial, string>;
  buffs: Record<HexSerial, Record<string, Buff>>;
  containers: HexSerial[];
  /** Active ships updated via S2C 0xF6 (docs/BOATING.md §2.1). */
  boats?: Record<HexSerial, BoatState>;
  /** Player world position when Spyglass gump 0xAC42384C last refreshed. */
  spyglass_scan?: SpyglassScan | null;
}

/** A world-model event (runtime.py `_emit`) or a proxy event; fields vary by `ev`. */
export interface EventData {
  ev: string;
  [field: string]: unknown;
}

export type Origin = "world" | "proxy";

export interface EventEnvelope {
  seq: number;
  /** Wall-clock seconds when the proxy saw the packet. */
  t: number;
  origin: Origin;
  data: EventData;
}

/** Counter-like diagnostics. The backend sends packet_counts/unhandled as
 * [dir, id, count] rows and anomalies as {name: count}; any row form whose last
 * element is the count is accepted. */
export type Counts = Record<string, number> | Array<Array<string | number>>;

export interface Diagnostics {
  packet_counts?: Counts;
  unhandled?: Counts;
  parse_failures?: number;
  anomalies?: Counts;
  world_errors?: number;
}

export interface Playback {
  playing: boolean;
  rate: number;
  position: number;
  total: number;
  /** Session clock (epoch s) and the capture's first and last times. */
  t: number;
  t0: number;
  t_end: number;
  /** The session time a seek is moving to, else null. */
  seeking: number | null;
}

export interface VizInfo {
  mode: "live" | "replay";
  session: string | null;
  order: "exact" | "approx" | null;
  playback: Playback | null;
  connected: boolean;
}

/** Cumulative proxy traffic since session start (independent of the event ring). */
export interface TrafficCounts {
  /** Proxy event name -> count. */
  proxy_events: Record<string, number>;
  /** [src, "0xNN", count] per non-client C2S source and packet id. */
  c2s: Array<[string, string, number]>;
}

export interface StateResponse {
  ok: boolean;
  movement: Movement;
  world: Snapshot;
  events?: EventEnvelope[];
  next: number;
  world_errors: number;
  diagnostics?: Diagnostics;
  traffic?: TrafficCounts;
  viz?: VizInfo;
  /** The proxy's agent gate; present on every response of a gate-aware proxy (also ok:false). */
  gate?: Gate;
  /** What the agent runner says it is trying to do (state-port `intent` op);
   * null/absent when no runner has reported one this session. */
  intent?: AgentIntent | null;
  /** Recent intents, oldest first (at most 30); updates of the same step are merged,
   * past steps carry `until`. The last entry is the current intent unless it was cleared. */
  intents?: AgentIntent[];
  /** The Field of Souls session while we're in it (harness/fos_field.py FieldLog.status), else null/absent. */
  field?: FieldClock | null;
  /** The Hunting Grounds run while we're in it (harness/hunting_grounds.py GroundsLog.status), else null/absent. */
  grounds?: GroundsStatus | null;
}

/** The ocean runner's reasoning (harness/loop_ocean.py `_ai`), passed through the intent as it is. */
export interface FishingAi {
  helm?: {
    /** The steering command in force, e.g. "[ForwardLeft"; null before the first. */
    cmd: string | null;
    /** Where the ship is bound, and the facing it is drawn with (0 N, 2 E, 4 S, 6 W). */
    pose?: [number, number, number];
    /** Tiles along the way the pilot chose, and along the other commands it weighed. */
    chosen: Tile[];
    rejected: Tile[][];
  };
  /** The way out from a player ship it is on (harness/ocean_fields.py Escape). */
  escape?: {
    kind: "dock" | "open";
    to: Tile;
    dock: string | null;
    /** Seconds ahead of her guns where it is closest; negative: caught on the way. */
    margin_s: number;
    /** Seconds of the way in reach of her guns. */
    fire_s: number;
    eta_s: number;
    /** Open water: how long it keeps the ship out of her guns. */
    lasts_s: number;
    way: Tile[];
  };
  /** What the brain weighs (harness/fishing_brain.py), in gold: what is aboard, Pending Salvage awaiting a Dock Ship,
   * and from how much on a Shipping Crate (`at`, `dock_s` away) or guarded Touch-and-Go (`tng_at`, `tng_dock_s` away) pays. */
  bank?: {
    aboard?: number;
    salvage?: number;
    contracts?: number;
    upgrades?: number;
    at?: number | null;
    tng_at?: number | null;
    salv_inc_at?: number | null;
    dock_s?: number | null;
    tng_dock_s?: number | null;
    mode?: "crate" | "tng" | null;
  };
  /** The Fishing Spots to fish next, in order; the best of those weighed; and what a second earns on average. */
  tour?: Tile[];
  options?: { at: Tile; gp_s: number }[];
  rate?: number;
  /** An NPC ship being drawn off a Fishing Spot (harness/ocean_lure.py). */
  lure?: { stage: string; foe: Tile; spot: Tile; drawn: Tile[] };
}

/** An agent runner's current intent (harness/proxy.py SessionTap.set_intent).
 * Proxy-side display data only; nothing reaches the server. */
export interface AgentIntent {
  text: string;
  /** Phase key set by the runner (agent_link intent), e.g. to_tree, chop, captcha, speech
   * (held for the overseer), lockout, convert, store, trip_done, done, stopped. */
  kind?: string;
  /** Tile the agent is heading to / working on. */
  target?: Tile;
  /** An entity the marker follows (e.g. the mob being fought); wins over `target` while the world knows it. */
  target_serial?: HexSerial;
  loop?: string;
  trip?: number;
  trips?: number;
  /** Lumber runs: the spot id (lumber_opt / plan spot id). */
  spot?: string;
  /** Lumber runs: this trip's logs by wood name (the runner's pack ledger). */
  woods?: Record<string, number>;
  /** Hunt runs: the run's totals so far (loop_hunt `totals`: kills, gold, xp, hits_lost, heals, potions, …). */
  tally?: Record<string, number>;
  /** Hunt runs: when the run began (epoch s). */
  started?: number;
  /** Planned waypoints (e.g. fishing ocean A* route). */
  route?: Tile[];
  /** What the ocean runner (loop_ocean) weighs. */
  ai?: FishingAi;
  /** Proxy wall clock (epoch s) when this step started (kept across merged updates). */
  since: number;
  /** History entries only: when the next intent replaced it (or it was cleared). */
  until?: number;
}

/** Precedence killed > paused > break > budget_exhausted > break_due > running.
 * `break_due` is open (agents still act): the break starts by itself at the end of its
 * grace unless the overseer starts it earlier (`ctl break`). */
export type GateState = "running" | "paused" | "break" | "budget_exhausted" | "break_due" | "killed";

/** The proxy's agent gate (harness/agent_gate.py). While blocked, every agent
 * injection on the control port gets `ERR <reason>`; nothing reaches the server. */
export interface Gate {
  state: GateState;
  blocked: boolean;
  /** The ERR text agents get; null while running. */
  reason: string | null;
  paused: boolean;
  killed: boolean;
  /** Wall-clock (epoch s) end of the current scheduled break. */
  break_until: number | null;
  /** Wall-clock (epoch s) the break became due; null when none is due (optional: older proxies). */
  break_due_at?: number | null;
  /** Seconds until a due break starts by itself; null when none is due. */
  break_starts_in_s?: number | null;
  /** Agent-active seconds left before the next forced break; null during a break. */
  next_break_in_s: number | null;
  active_today_s: number;
  daily_cap_s: number;
  daily_remaining_s: number;
  /** YYYY-MM-DD */
  day: string;
  /** Proxy wall clock (epoch s) when the gate was read. */
  now: number;
}

/** What the viz may ask of the gate. `rearm` is CLI-only by policy. */
export type GateAction = "pause" | "resume" | "kill";

/** `/api/gate` reply: the proxy's JSON verbatim, or viz_server's own error. */
export interface GateResponse {
  ok: boolean;
  error?: string;
  gate?: Gate;
}

export type Tile = [number, number];

/** harness/data/walkmem.json as written by nav.WalkMemory.save:
 * tiles [x, y]; edges [x1, y1, x2, y2]; blocked [x, y, dir]. */
export interface WalkMemoryFile {
  version?: number;
  tiles: number[][];
  edges: Array<number[] | number[][]>;
  blocked: Array<number[] | [number[], number]>;
}

export type PlaybackAction =
  | { action: "play" }
  | { action: "pause" }
  | { action: "step" }
  | { action: "rate"; rate: number }
  | { action: "seek"; t: number };
