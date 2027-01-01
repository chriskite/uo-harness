import { describe, expect, test } from "bun:test";
import {
  IDLE_END_S,
  SHOW_ENDED_S,
  crawlView,
  emptyCrawl,
  foldCrawl,
  foldCrawlState,
  loadCrawl,
  runnerActive,
  runnerAt,
  saveCrawl,
  type CrawlStream,
} from "./crawl.ts";
import { VizStore } from "./store.ts";
import type { EventData, EventEnvelope, Item, Mobile, Origin, Snapshot, StateResponse } from "./types.ts";

const SELF = "0x00104A60";
const WORM = 0x95f69; // "0x00095F69"
const CORPSE = 0x429a63d8;
const GOLD = 0x429a63d9;
let seq = 0;
const ev = (t: number, data: EventData, origin: Origin = "world"): EventEnvelope => ({ seq: seq++, t, origin, data });
const hit = (t: number, serial: number, n: number) => ev(t, { ev: "speech_heard", serial, text: `-${n}`, type: 0 });
const hitV13 = (t: number, serial: number, n: number) =>
  ev(t, { ev: "damage", serial, amount: n, kind: "damage_taken", kind_id: 6, source: WORM });
const prune = (t: number, serial: number) => ev(t, { ev: "prune", serial, why: "dead" });
const death = (t: number, serial: number, corpse: number, notoriety = 3, name = "a bloodworm corpse") =>
  ev(t, { ev: "mobile_death", serial, corpse, name, notoriety });
const contents = (t: number, corpse: number, items: number[]) =>
  ev(t, { ev: "container_content", count: items.length, containers: [[corpse, items]] });
const lift = (t: number, serial: number, amount: number) => ev(t, { ev: "lift", serial, amount });
const keepalive = (t: number) => ev(t, { ev: "keepalive" });
const world = (gold: number, items: Record<string, Item> = {}, mobiles: Record<string, Mobile> = {}): Snapshot =>
  ({ self: { serial: SELF, gold }, mobiles, last_seen: {}, items }) as unknown as Snapshot;
const worm: Record<string, Mobile> = { "0x00095F69": { name: "a bloodworm", notoriety: 3, graphic: 0x33 } };

/** Fold envelopes against one world. */
function fold(c: CrawlStream, envs: EventEnvelope[], w: Snapshot | null = world(0, {}, worm), running = false): boolean {
  let changed = false;
  for (const e of envs) changed = foldCrawl(c, e, w, running) || changed;
  return changed;
}

/** A kill at t (fought from t - 10), its corpse holding `gold`. */
const kill = (t: number, serial = WORM, corpse = CORPSE) => [hit(t - 10, serial, 20), prune(t, serial), death(t, serial, corpse)];

describe("foldCrawl kills", () => {
  test("an in-view death with a grey corpse starts the crawl at the fight's first damage number", () => {
    const c = emptyCrawl(SELF);
    expect(fold(c, kill(1000))).toBe(true);
    expect(c.session?.start).toBe(990);
    expect(c.session?.kills).toEqual([{ t: 1000, name: "bloodworm" }]);
    // V13 `damage` event starts a fight and tallies self damage taken identically
    const c2 = emptyCrawl(SELF);
    expect(fold(c2, [hitV13(990, WORM, 25), prune(1000, WORM), death(1000, WORM, CORPSE), hitV13(1005, 0x00104a60, 12)])).toBe(true);
    expect(c2.session?.start).toBe(990);
    expect(c2.session?.taken).toBe(12);
  });
  test("someone else's kill (blue), a corpse sent alone, a pet's or a player's death are not kills", () => {
    const c = emptyCrawl(SELF);
    fold(c, [prune(1000, WORM), death(1000, WORM, CORPSE, 1, "a chaos knight corpse")]);
    fold(c, [death(1001, 0x95f70, CORPSE + 1)]); // out of view: no prune before it
    const pet = { "0x00095F71": { name: "Rex", notoriety: 2 } };
    fold(c, [prune(1002, 0x95f71), death(1002, 0x95f71, CORPSE + 2)], world(0, {}, pet));
    const player = { "0x00095F72": { name: "Bob", notoriety: 3, graphic: 0x190, flags: 0x20 } };
    fold(c, [prune(1003, 0x95f72), death(1003, 0x95f72, CORPSE + 3)], world(0, {}, player));
    expect(c.session).toBeNull();
  });
  test("a kill IDLE_END_S after the last one starts a new crawl; a runner starting ends the open one", () => {
    const c = emptyCrawl(SELF);
    fold(c, kill(1000));
    fold(c, kill(1000 + IDLE_END_S + 1, WORM + 1, CORPSE + 1));
    expect(c.session?.start).toBe(1000 + IDLE_END_S - 9);
    expect(c.session?.kills.length).toBe(1);
    expect(fold(c, [keepalive(2000)], null, true)).toBe(true);
    expect(c.session?.closed).toBe(true);
    fold(c, kill(2010, WORM + 2, CORPSE + 2));
    expect(c.session?.start).toBe(2000);
  });
  test("envelopes at or before the newest folded one are skipped (a reload replays the ring)", () => {
    const c = emptyCrawl(SELF);
    const k = kill(1000);
    fold(c, k);
    expect(fold(c, k)).toBe(false);
    expect(c.session?.kills.length).toBe(1);
  });
});

describe("foldCrawlState gold and XP", () => {
  test("a lift of a gold pile out of a kill corpse is looted gold, counted once against the gold's rise", () => {
    const c = emptyCrawl(SELF);
    fold(c, kill(1000));
    foldCrawlState(c, world(5000), false);
    const pile = { "0x429A63D9": { graphic: 0x0eed, amount: 300, container: "0x429A63D8" } };
    // the gold pile known from a frame; the second item no frame showed (looted at once)
    fold(c, [contents(1001, CORPSE, [GOLD, GOLD + 1]), lift(1002, GOLD, 300), lift(1002.5, GOLD + 1, 2)], world(5000, pile, worm));
    expect(c.session?.gold).toEqual([{ t: 1002, n: 300 }]);
    foldCrawlState(c, world(5300), false); // the rise is the pile's: the second lift was no gold
    expect(c.session?.gold).toEqual([{ t: 1002, n: 300 }]);
    expect(c.session?.xp).toEqual([{ t: 1002, n: 300 }]);
  });
  test("a lift no frame showed is gold when the backpack gold rises, and values the corpse's XP", () => {
    const c = emptyCrawl(SELF);
    fold(c, kill(1000));
    foldCrawlState(c, world(5000), false);
    // looted before any frame showed the corpse's contents, beside a reagent: the lift's gain is its XP
    fold(c, [contents(1001, CORPSE, [GOLD, GOLD + 1]), lift(1001.5, GOLD + 1, 1), lift(1002, GOLD, 946)]);
    expect(foldCrawlState(c, world(5946), false)).toBe(true);
    expect(c.session?.gold).toEqual([{ t: 1002, n: 946 }]);
    expect(c.session?.xp).toEqual([{ t: 1002, n: 946 }]);
  });
  test("XP is the gold a kill corpse shows the first frame after its contents came (0x3C)", () => {
    const c = emptyCrawl(SELF);
    fold(c, kill(1000));
    const inCorpse = { "0x429A63D9": { graphic: 0x0eed, amount: 300, container: "0x429A63D8" }, "0x429A63DA": { graphic: 0x1f03, container: "0x429A63D8" } };
    const equipment = { "0x429A63DA": inCorpse["0x429A63DA"] };
    expect(foldCrawlState(c, world(5000, equipment), false)).toBe(false); // its 0x89 equipment: not opened yet
    fold(c, [contents(1001, CORPSE, [GOLD, GOLD + 1])]);
    expect(foldCrawlState(c, world(5000, inCorpse), false)).toBe(true);
    foldCrawlState(c, world(5000, inCorpse), false);
    expect(c.session?.xp).toEqual([{ t: 1001, n: 300 }]);
  });
  test("a rise with no lift out of a corpse (bank, sale, trade), or after a gap, is not looted gold", () => {
    const c = emptyCrawl(SELF);
    fold(c, kill(1000));
    foldCrawlState(c, world(5000), false);
    fold(c, [keepalive(1001)]);
    expect(foldCrawlState(c, world(9000), false)).toBe(false);
    fold(c, [contents(1002, CORPSE, [GOLD]), lift(1100, GOLD, 500)]);
    expect(foldCrawlState(c, world(9500), false)).toBe(false); // the last frame was 99 s before
    expect(c.session?.gold).toEqual([]);
  });
});

describe("crawlView", () => {
  test("rates over the crawl and the last 5 min; ended after IDLE_END_S, hidden SHOW_ENDED_S later", () => {
    const c = emptyCrawl(SELF);
    for (let i = 0; i < 6; i++) fold(c, kill(1000 + i * 120, WORM + i, CORPSE + i));
    foldCrawlState(c, world(0), false);
    fold(c, [contents(1601, CORPSE + 5, [GOLD]), lift(1602, GOLD, 1200)]);
    foldCrawlState(c, world(1200), false);
    const v = crawlView(c, 1990)!;
    expect(v.open).toBe(true);
    expect([v.start, v.spanS, v.kills, v.gold]).toEqual([990, 1000, 6, 1200]);
    expect(v.average?.kills).toBeCloseTo((6 / 1000) * 3600);
    // the last 300 s (1690..1990): no kills, no gold
    expect(v.recent).toEqual({ gold: 0, xp: 0, kills: 0, spanS: 300 });
    expect(v.byName).toEqual([["bloodworm", 6]]);
    const ended = crawlView(c, 1602 + IDLE_END_S + 1)!;
    expect([ended.open, ended.end, ended.recent]).toEqual([false, 1602, null]);
    expect(crawlView(c, 1602 + SHOW_ENDED_S + 1)).toBeNull();
  });
});

describe("runnerActive and storage", () => {
  test("a loop's intent plays until done, stopped or break_due; an overseer step without a loop does not", () => {
    expect(runnerActive({ text: "x", kind: "fight", loop: "hunt", since: 0 })).toBe(true);
    for (const kind of ["done", "stopped", "break_due"]) expect(runnerActive({ text: "x", kind, loop: "lumber", since: 0 })).toBe(false);
    expect(runnerActive({ text: "x", kind: "attack", since: 0 })).toBe(false);
    expect(runnerActive({ text: "x", kind: "store", loop: "overseer", since: 0 })).toBe(false);
  });
  test("runnerAt: the step at the envelope's time; a page load's older ring events are the runner's", () => {
    const hist = [
      { text: "x", kind: "fight", loop: "hunt", since: 900, until: 1000 },
      { text: "x", kind: "stopped", loop: "hunt", since: 1000, until: 1100 },
      { text: "x", kind: "fight", loop: "hunt", since: 1200 },
    ];
    const st = { intents: hist, intent: hist[2] } as unknown as StateResponse;
    expect([800, 950, 1050, 1150, 1250].map((t) => runnerAt(st, t))).toEqual([true, true, false, false, true]);
  });
  test("a live store keeps the crawl across a reload, per character", () => {
    const mem = new Map<string, string>();
    const storage = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
    const state = (events: EventEnvelope[]): StateResponse =>
      ({ ok: true, next: seq, viz: { mode: "live" }, world: world(0, {}, worm), events }) as unknown as StateResponse;
    const ring = kill(1000);
    new VizStore((f) => f(), storage).setState(state(ring));
    const again = new VizStore((f) => f(), storage);
    again.setState(state(ring)); // the reload gets the same ring: no second kill
    expect(again.getSnapshot().agg.crawl.session?.kills.length).toBe(1);
    expect(loadCrawl("0x00000001", storage).session).toBeNull();
    saveCrawl(emptyCrawl(null), storage);
    expect(mem.size).toBe(1);
  });
});
