// The left-column Crawl pane's model (docs/VISUALIZER.md §2.23): the user's own play while no runner plays.
// A crawl starts at the first kill and ends IDLE_END_S after the last kill or gold gain, or when a runner
// starts. Kills come from the event stream (an in-view death whose corpse is ours to loot), gold looted from
// the state's backpack gold (a rise right after a lift out of one of the crawl's corpses), XP (est.) from the
// gold a kill's corpse holds, as the hunt runner estimates it. The store folds it (store.ts) and keeps it in
// localStorage per character in live mode, so a page reload keeps the crawl.
import { ALLY, RATE_MIN_S, RATE_WINDOW_S, damageAmount, isPlayer } from "./huntjob.ts";
import { toHex } from "./serial.ts";
import type { AgentIntent, EventEnvelope, HexSerial, Snapshot, StateResponse } from "./types.ts";

/** A crawl ends this long after its last kill or gold gain. */
export const IDLE_END_S = 600;
/** An ended crawl's pane stays up this long after its end. */
export const SHOW_ENDED_S = 1800;
/** An in-view death is S2C 0xAF + 0x1D + 0xFF sub 0xDEAD in one flush (`prune` why dead, then
 *  `mobile_death`); a corpse sent alone (walking up to an older one) has no `prune` before it. */
const IN_VIEW_DEATH_S = 3;
/** The first damage number on each mobile is kept this long: the first kill's fight starts the crawl. */
const HIT_KEEP_S = 120;
/** A lift whose item no state frame showed yet waits this long for the backpack gold's rise. */
const LOOT_GOLD_S = 5;
/** A gold sample older than this (the page was closed) is a new baseline, not a gain. */
const GOLD_GAP_S = 30;
/** A kill corpse: not opened yet, its contents came (0x3C), its gold valued for XP. Before the 0x3C a corpse
 *  holds only the equipment its 0x89 sent, never its gold. */
const KILLED = 0;
const OPENED = 1;
const VALUED = 2;
type CorpseState = typeof KILLED | typeof OPENED | typeof VALUED;
/** 0xDEAD corpse notoriety: 3 (grey) = ours to loot, 1 (blue) = someone else's kill (docs/NOTES.md). */
const GREY = 3;
const GOLD_GRAPHIC = 0x0eed;
/** Intent kinds that end any runner's run (hunt, lumber, mining). */
const RUN_ENDED: Record<string, true> = { done: true, stopped: true, break_due: true };
const STORAGE_KEY = "uo-viz-crawl:";

export interface CrawlKill {
  t: number;
  name: string;
}

export interface CrawlGain {
  t: number;
  n: number;
}

export interface CrawlSession {
  /** The first damage number on the first kill (else its death). */
  start: number;
  /** The latest kill or gold gain. */
  last: number;
  /** A runner started: the crawl ended at `last`. */
  closed: boolean;
  kills: CrawlKill[];
  gold: CrawlGain[];
  /** One entry per kill corpse valued: the gold it held (wiki Experience_Gain: damage share x gold value). */
  xp: CrawlGain[];
  /** Damage numbers on us while the crawl was open. */
  taken: number;
}

export interface CrawlStream {
  /** Whose crawl (the self serial). */
  serial: HexSerial | null;
  /** [t, seq] of the newest envelope folded: anything at or before it is skipped (a reload replays the ring). */
  at: [number, number] | null;
  session: CrawlSession | null;
  /** Mobile -> time of its in-view death (`prune` why dead). */
  deadAt: Record<HexSerial, number>;
  /** Mobile -> time of the first damage number on it. */
  hitFrom: Record<HexSerial, number>;
  /** The crawl's kill corpses. */
  corpses: Record<HexSerial, CorpseState>;
  /** Item -> the kill corpse a 0x3C put it in. */
  inCorpse: Record<HexSerial, HexSerial>;
  /** Lifts out of a kill corpse of an item no state frame showed (looted within a frame of opening): the
   *  next rise of the backpack gold tells whether it was gold. */
  lifts: Array<{ t: number; n: number; corpse: HexSerial }>;
  /** Gold counted from lifts of known piles that no frame's backpack gold showed yet: not a rise of `lifts`. */
  owed: number;
  /** [t, gold] of the latest state frame with the backpack gold. */
  gold: [number, number] | null;
}

export function emptyCrawl(serial: HexSerial | null = null): CrawlStream {
  return { serial, at: null, session: null, deadAt: {}, hitFrom: {}, corpses: {}, inCorpse: {}, lifts: [], owed: 0, gold: null };
}

/** `n` gold looted out of `corpse` at `t`; the corpse's XP is that gold when no frame showed its contents. */
function looted(c: CrawlStream, s: CrawlSession, t: number, n: number, corpse: HexSerial): void {
  s.gold.push({ t, n });
  s.last = Math.max(s.last, t);
  if (c.corpses[corpse] !== VALUED) {
    s.xp.push({ t, n });
    c.corpses[corpse] = VALUED;
  }
}

/** A runner (hunt, lumber, mining, …) is playing: its intent names a loop and a kind that isn't an end. The
 *  overseer's single steps (`ctl`, loop "overseer") are no runner. */
export function runnerActive(intent: AgentIntent | null | undefined): boolean {
  return Boolean(intent?.loop) && intent?.loop !== "overseer" && !RUN_ENDED[intent?.kind ?? ""];
}

/** Whether a runner played at `t`, from the state's intent history: the step that began at or before `t`, if
 *  it had not ended; before the history's oldest step, that step's. (A page load replays the ring's minute or
 *  two of events, which may predate the current intent: a runner's last kills before it stopped.) */
export function runnerAt(state: StateResponse | null | undefined, t: number): boolean {
  const hist = state?.intents;
  if (!hist?.length) return runnerActive(state?.intent);
  for (let i = hist.length - 1; i >= 0; i--) {
    const it = hist[i]!;
    if (it.since <= t) return (it.until === undefined || t < it.until) && runnerActive(it);
  }
  return runnerActive(hist[0]);
}

/** The crawl still open at `t`, else null. */
function openAt(c: CrawlStream, t: number): CrawlSession | null {
  const s = c.session;
  return s && !s.closed && t - s.last <= IDLE_END_S ? s : null;
}

/** "a bloodworm corpse" -> "bloodworm". */
export function killName(corpseName: unknown): string {
  const n = typeof corpseName === "string" ? corpseName.trim() : "";
  return n.replace(/\s+corpse$/i, "").replace(/^(an?|the)\s+/i, "") || "a monster";
}

function trim(rec: Record<HexSerial, number>, before: number): void {
  for (const k in rec) if (rec[k]! < before) delete rec[k];
}

/** Fold one envelope (mutates `c`). Returns true when it changed what the crawl has counted (worth saving).
 *  `running`: a runner plays now, so nothing counts and an open crawl ends. */
export function foldCrawl(c: CrawlStream, env: EventEnvelope, world: Snapshot | null | undefined, running: boolean): boolean {
  if (c.at && (env.t < c.at[0] || (env.t === c.at[0] && env.seq <= c.at[1]))) return false;
  c.at = [env.t, env.seq];
  const t = env.t;
  if (running) {
    const s = openAt(c, t);
    if (s) s.closed = true;
    return s !== null;
  }
  if (env.origin !== "world") return false;
  const d = env.data;
  switch (d.ev) {
    case "damage":
    case "speech_heard": {
      const amount = damageAmount(d);
      const serial = amount !== null ? toHex(d.serial) : null;
      if (amount === null || serial === null) return false;
      if (c.hitFrom[serial] === undefined) {
        if (Object.keys(c.hitFrom).length >= 256) trim(c.hitFrom, t - HIT_KEEP_S);
        c.hitFrom[serial] = t;
      }
      const s = openAt(c, t);
      if (s && serial === world?.self.serial) s.taken += amount;
      return false;
    }
    case "prune": {
      const serial = toHex(d.serial);
      if (d.why === "dead" && serial !== null) c.deadAt[serial] = t;
      return false;
    }
    case "mobile_death": {
      const serial = toHex(d.serial);
      const corpse = toHex(d.corpse);
      const died = serial === null ? undefined : c.deadAt[serial];
      if (serial === null || corpse === null || d.notoriety !== GREY || died === undefined || t - died > IN_VIEW_DEATH_S)
        return false;
      // not a pet or guildmate (notoriety 2), not a player; a mobile the world no longer knows counts (its grey
      // corpse already says it was ours to loot)
      const m = world?.mobiles[serial] ?? world?.last_seen?.[serial];
      if (m && (m.notoriety === ALLY || isPlayer(m))) return false;
      let s = openAt(c, t);
      if (!s) {
        const from = c.hitFrom[serial];
        s = c.session = {
          start: from !== undefined && t - from <= HIT_KEEP_S ? from : t,
          last: t,
          closed: false,
          kills: [],
          gold: [],
          xp: [],
          taken: 0,
        };
        c.corpses = {};
        c.inCorpse = {};
        c.lifts = [];
        c.owed = 0;
      }
      s.kills.push({ t, name: killName(d.name) });
      s.last = t;
      c.corpses[corpse] = KILLED;
      delete c.hitFrom[serial];
      trim(c.deadAt, t - IN_VIEW_DEATH_S);
      trim(c.hitFrom, t - HIT_KEEP_S);
      return true;
    }
    case "container_content": {
      if (!Array.isArray(d.containers)) return false;
      for (const entry of d.containers as unknown[]) {
        if (!Array.isArray(entry)) continue;
        const corpse = toHex(entry[0]);
        if (corpse === null || c.corpses[corpse] === undefined || !Array.isArray(entry[1])) continue;
        if (c.corpses[corpse] === KILLED) c.corpses[corpse] = OPENED;
        for (const item of entry[1] as unknown[]) {
          const k = toHex(item);
          if (k !== null) c.inCorpse[k] = corpse;
        }
      }
      return false;
    }
    case "lift": {
      const serial = toHex(d.serial);
      const corpse = serial === null ? undefined : c.inCorpse[serial];
      const s = openAt(c, t);
      if (corpse === undefined || !s || typeof d.amount !== "number") return false;
      delete c.inCorpse[serial!];
      const item = world?.items[serial!];
      if (!item) {
        c.lifts.push({ t, n: d.amount, corpse });
        return false;
      }
      if (item.graphic !== GOLD_GRAPHIC) return false;
      looted(c, s, t, d.amount, corpse);
      c.owed += d.amount;
      return true;
    }
  }
  return false;
}

/** Fold one state frame (mutates `c`) at `now` (the newest envelope's time). Returns true when it counted
 *  gold or XP. Gold looted is each lift of a gold pile out of a kill corpse (foldCrawl); a lift of an item
 *  no frame showed is gold when the backpack gold rose since the previous frame (by at most the lifts'
 *  amounts), else dropped after LOOT_GOLD_S. XP: each opened kill corpse's gold in the first frame after
 *  its 0x3C (else, looted before a frame showed it, the gold lifted out of it). */
export function foldCrawlState(c: CrawlStream, world: Snapshot | null | undefined, running: boolean): boolean {
  const now = c.at?.[0];
  if (!world || now === undefined) return false;
  const s = running ? null : openAt(c, now);
  let changed = false;
  const gold = world.self.gold;
  if (typeof gold === "number") {
    const prev = c.gold;
    c.gold = [now, gold];
    let rise = s && prev && now - prev[0] <= GOLD_GAP_S ? gold - prev[1] : 0;
    const owed = Math.min(c.owed, Math.max(rise, 0));
    rise -= owed;
    c.owed = c.lifts.length ? c.owed - owed : 0; // with no lift to tell apart, nothing is owed any more
    // largest first: a gold pile is hundreds or thousands, the reagents and gems lifted beside it a few
    for (const l of rise > 0 ? [...c.lifts].sort((a, b) => b.n - a.n) : []) {
      const n = Math.min(l.n, rise);
      looted(c, s!, l.t, n, l.corpse);
      rise -= n;
      changed = true;
      if (rise <= 0) break;
    }
    c.lifts = changed ? [] : c.lifts.filter((l) => now - l.t <= LOOT_GOLD_S);
  }
  if (!s) return changed;
  let opened: Record<HexSerial, number> | null = null;
  for (const k in c.corpses) {
    // a lift out of it waiting for the gold's rise: its gold may be gone already, that lift values it
    if (c.corpses[k] === OPENED && !c.lifts.some((l) => l.corpse === k)) (opened ??= {})[k] = 0;
  }
  if (!opened) return changed;
  for (const it of Object.values(world.items)) {
    const at = it.container;
    if (at !== undefined && opened[at] !== undefined && it.graphic === GOLD_GRAPHIC) opened[at] += it.amount ?? 1;
  }
  for (const k in opened) {
    c.corpses[k] = VALUED;
    if (opened[k]! > 0) s.xp.push({ t: now, n: opened[k]! });
  }
  return true;
}

export interface CrawlRates {
  gold: number;
  xp: number;
  kills: number;
  /** seconds measured over */
  spanS: number;
}

export interface CrawlView {
  open: boolean;
  start: number;
  /** now while open, else the last kill or gold gain */
  end: number;
  spanS: number;
  kills: number;
  /** time of the latest kill */
  lastKill: number;
  gold: number;
  xp: number;
  taken: number;
  /** per hour over the whole crawl; null under RATE_MIN_S */
  average: CrawlRates | null;
  /** per hour over the last RATE_WINDOW_S (shorter early in the crawl); null under RATE_MIN_S or once ended */
  recent: CrawlRates | null;
  /** kills by name, most first */
  byName: Array<[string, number]>;
}

const sum = (xs: readonly CrawlGain[], from = -Infinity) => xs.reduce((a, g) => (g.t >= from ? a + g.n : a), 0);

function rates(s: CrawlSession, from: number, to: number): CrawlRates | null {
  const spanS = to - from;
  if (spanS < RATE_MIN_S) return null;
  const h = 3600 / spanS;
  return {
    gold: sum(s.gold, from) * h,
    xp: sum(s.xp, from) * h,
    kills: s.kills.reduce((a, k) => (k.t >= from ? a + 1 : a), 0) * h,
    spanS,
  };
}

/** The pane's view at `now`; null without a crawl, or SHOW_ENDED_S after it ended. */
export function crawlView(c: CrawlStream, now: number | null): CrawlView | null {
  const s = c.session;
  if (!s || now === null) return null;
  const open = openAt(c, now) !== null;
  if (!open && now - s.last > SHOW_ENDED_S) return null;
  const end = open ? Math.max(now, s.last) : s.last;
  const counts = new Map<string, number>();
  for (const k of s.kills) counts.set(k.name, (counts.get(k.name) ?? 0) + 1);
  return {
    open,
    start: s.start,
    end,
    spanS: end - s.start,
    kills: s.kills.length,
    lastKill: s.kills.at(-1)?.t ?? s.start,
    gold: sum(s.gold),
    xp: sum(s.xp),
    taken: s.taken,
    average: rates(s, s.start, end),
    recent: open ? rates(s, Math.max(s.start, end - RATE_WINDOW_S), end) : null,
    byName: [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
  };
}

export interface CrawlStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

/** The saved crawl of `serial`, else a fresh one. */
export function loadCrawl(serial: HexSerial, storage: CrawlStorage | null): CrawlStream {
  try {
    const raw = storage?.getItem(STORAGE_KEY + serial);
    const c = raw ? (JSON.parse(raw) as CrawlStream) : null;
    if (c && c.serial === serial && typeof c.deadAt === "object") return c;
  } catch {
    // unreadable: start afresh
  }
  return emptyCrawl(serial);
}

export function saveCrawl(c: CrawlStream, storage: CrawlStorage | null): void {
  if (!storage || c.serial === null) return;
  try {
    storage.setItem(STORAGE_KEY + c.serial, JSON.stringify(c));
  } catch {
    // quota or private mode: the crawl lives on in memory
  }
}
