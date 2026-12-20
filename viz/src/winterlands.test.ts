import { describe, expect, test } from "bun:test";
import { fmtOutcomes, huntHref, kindRows, legendKeys, pointBars, scoreLine, sessionBars, sessionClass, wlKpis, type WinterlandsResponse, type WlSession } from "./winterlands.ts";
import { localDay } from "./jobs.ts";

// 2026-12-19's first sessions (capture 20261219_115610, task hunt-20261219-142804-4ad5), trimmed
const T0 = 1797707979.4; // 13:19:39 local, the user's Hard run
const session = (o: Partial<WlSession>): WlSession => ({
  n: 1, char: "Logan Wolf", start: T0, end: T0 + 889, duration_s: 889, instance: "hard", mode: "manual", tasks: [], live: false,
  clock: { start: true, end: true }, points: 41564, runner_points: 0, manual_points: 41564, kill_points: 41564, gift_points: 0,
  paid: 31, kills: 31, runner_kills: null, runner_claim: null, points_per_min: 2805, score_end: 41564, deaths: 0, resurrections: 0,
  gifts: { trap: 4 }, gifts_opened: 4, items: { "Train item": 2 }, gold: 36233, kinds: [], curve: [[45, 212], [889, 41564]], ...o,
});
const HARD = session({});
const MIXED = session({
  n: 2, start: T0 + 4129, end: T0 + 5031, duration_s: 902, instance: "normal", mode: "mixed", tasks: ["hunt-20261219-142804-4ad5"],
  points: 26954, runner_points: 10242, manual_points: 16712, gift_points: 3000, kills: 26, runner_kills: 13, points_per_min: null,
  score_end: 68518, deaths: 1, gifts: { trap: 4, "event score": 1 }, gifts_opened: 5,
});
const LIVE = session({ n: 3, start: T0 + 37000, end: T0 + 37400, duration_s: 400, instance: "normal", mode: "runner", tasks: ["hunt-x"], points: 9000, runner_points: 9000, manual_points: 0, live: true });

describe("sessionClass and legendKeys", () => {
  test("a session's class names who scored and the copy; the legend lists only the combinations shown, runner first", () => {
    expect(sessionClass(HARD)).toBe("wl-manual-hard");
    expect(sessionClass({ mode: "runner", instance: null })).toBe("wl-runner-unknown");
    expect(legendKeys([HARD, MIXED, LIVE]).map((k) => k.cls)).toEqual(["wl-runner-normal", "wl-mixed-normal", "wl-manual-hard"]);
  });
});

describe("pointBars and sessionBars", () => {
  test("a mixed session's bar carries the runner's part; others don't", () => {
    const bars = pointBars([HARD, MIXED]);
    expect(bars.map((b) => [b.n, b.value, b.runner])).toEqual([[1, 41564, undefined], [2, 26954, 10242]]);
    expect(bars[1]!.tip).toContain("runner 10,242, manual 16,712");
    expect(bars[1]!.deaths).toBe(1);
  });
  test("a session without the value (too short for points/min) has no bar, the others keep their number", () => {
    const bars = sessionBars([HARD, MIXED, LIVE], (s) => s.points_per_min, "points/min");
    expect(bars.map((b) => b.n)).toEqual([1, 3]);
    expect(bars[1]!.live).toBe(true);
  });
});

describe("scoreLine", () => {
  test("flat from one session's last line to the next session's start, then each line in order", () => {
    const pts = scoreLine({
      sessions: [MIXED, HARD],
      timeline: [
        [T0 + 45, 212, 0],
        [T0 + 889, 41564, 0],
        [T0 + 4200, 42000, 1],
        [T0 + 5000, 68518, 0],
      ],
    });
    expect(pts.map((p) => [p.t - T0, p.score, p.runner])).toEqual([
      [45, 212, false],
      [889, 41564, false],
      [4129, 41564, true],
      [4200, 42000, true],
      [5000, 68518, false],
    ]);
  });
  test("no score lines: nothing to draw", () => {
    expect(scoreLine({ sessions: [HARD], timeline: [] })).toEqual([]);
  });
});

describe("kindRows", () => {
  test("most points first (ties by name), with each kind's share of the kill points and points per kill", () => {
    const rows = kindRows([
      { kind: "tree spirit", kills: 2, points: 1179 },
      { kind: "arctic arachnid", kills: 2, points: 4192 },
      { kind: "yeti", kills: 1, points: 1179 },
    ]);
    expect(rows.map((r) => r.kind)).toEqual(["arctic arachnid", "tree spirit", "yeti"]);
    expect(rows[0]!.avg).toBe(2096);
    expect(rows[1]!.avg).toBe(590);
    expect(rows.reduce((a, r) => a + r.share, 0)).toBeCloseTo(1, 9);
    expect(rows[0]!.share).toBeCloseTo(4192 / 6550, 9);
  });
});

describe("fmtOutcomes and huntHref", () => {
  test("gift outcomes most first with short labels; none is a dash", () => {
    expect(fmtOutcomes({ "temporary damage bonus": 1, trap: 4 })).toBe("4 trap · 1 damage bonus");
    expect(fmtOutcomes({})).toBe("—");
  });
  test("a runner session links to the Jobs hunt view of its day; a manual one has no task to link", () => {
    expect(huntHref(HARD)).toBeNull();
    const day = localDay(MIXED.start);
    expect(huntHref(MIXED)).toBe(`#jobs/hunt?from=${day}&to=${day}`);
  });
});

describe("wlKpis", () => {
  const data: WinterlandsResponse = {
    event: { id: "winterlands-2026", name: "Winterlands 2026", start: 0, end: 0 },
    characters: ["Logan Wolf"],
    sessions: [HARD, MIXED],
    timeline: [],
    scanning: false,
    aggregates: {
      sessions: 2, points: 68518, outside_points: 0, runner_points: 10242, manual_points: 58276, score: 68518, score_t: T0 + 5000,
      points_per_min: 2290, duration_s: 1791, kills: 57, deaths: 1, gold: 36233, gifts: { trap: 8, "event score": 1 }, items: {},
      best: { n: 1, points: 41564, start: T0 }, groups: [], kinds: [],
    },
  };
  test("the event score, the runner's and the manual points with their session counts (a mixed one counts for both)", () => {
    const k = Object.fromEntries(wlKpis(data).map((x) => [x.key, x]));
    expect(k.score!.value).toBe("68,518");
    expect(k.runner!.value).toBe("10,242");
    expect(k.runner!.sub).toBe("1 session · avg 26,954");
    expect(k.manual!.sub).toBe("2 sessions · avg 34,259");
    expect(k.deaths!.tone).toBe("warn");
    expect(k.best!.value).toBe("41,564");
  });
  test("no aggregates yet (the server's first scan): no tiles", () => {
    expect(wlKpis({ ...data, aggregates: null })).toEqual([]);
  });
});
