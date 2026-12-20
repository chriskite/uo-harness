// The Events page's Winterlands 2026 tab (docs/VISUALIZER.md §2.24): GET /api/winterlands
// (harness/winterlands_stats.py) shaped for the charts, tiles and the sessions table.
import { fmtInt, fmtNum, fmtStamp, localDay, type Kpi } from "./jobs.ts";
import { fmtDuration } from "./format.ts";

export type WlMode = "runner" | "manual" | "mixed";
export type WlInstance = "normal" | "hard";

export interface WlKind {
  kind: string;
  kills: number;
  points: number;
  avg?: number | null;
}

export interface WlSession {
  n: number;
  char: string | null;
  start: number;
  end: number;
  duration_s: number;
  instance: WlInstance | null;
  /** who scored: runner = every score line while a runner task played, manual = none, mixed = both */
  mode: WlMode;
  tasks: string[];
  /** still being played (the capture is being written and the session clock hasn't run out) */
  live: boolean;
  clock: { start: boolean; end: boolean };
  points: number;
  runner_points: number;
  manual_points: number;
  kill_points: number;
  gift_points: number;
  /** score lines */
  paid: number;
  /** score lines that weren't a gift's */
  kills: number;
  /** the runner's kill lines, the ones that pay nothing included; null without a runner task */
  runner_kills: number | null;
  runner_claim: { points: number; paid: number; score: number } | null;
  points_per_min: number | null;
  score_end: number | null;
  deaths: number;
  resurrections: number;
  gifts: Record<string, number>;
  gifts_opened: number;
  items: Record<string, number>;
  gold: number;
  kinds: WlKind[];
  /** [seconds into the session, points so far] per score line */
  curve: [number, number][];
}

export interface WlGroup {
  mode: WlMode;
  instance: WlInstance | "unknown";
  sessions: number;
  points: number;
  duration_s: number;
  kills: number;
  deaths: number;
  best: number;
  avg_points: number;
  points_per_min: number | null;
}

export interface WlAggregates {
  sessions: number;
  points: number;
  outside_points: number;
  runner_points: number;
  manual_points: number;
  score: number | null;
  score_t: number | null;
  points_per_min: number | null;
  duration_s: number;
  kills: number;
  deaths: number;
  gold: number;
  gifts: Record<string, number>;
  items: Record<string, number>;
  best: { n: number; points: number; start: number } | null;
  groups: WlGroup[];
  kinds: WlKind[];
}

export interface WinterlandsResponse {
  event: { id: string; name: string; start: number; end: number };
  generated?: number;
  characters: string[];
  sessions: WlSession[];
  /** [t, event score after the line, 1 = a runner task was playing] per score line */
  timeline: [number, number, number][];
  aggregates: WlAggregates | null;
  sources?: { captures: { tag: string; bytes: number; live: boolean; cached: boolean }[]; tasks: number };
  scanning: boolean;
  error?: string | null;
}

export const MODE_LABEL: Record<WlMode, string> = { runner: "runner", manual: "manual", mixed: "runner + manual" };

/** The CSS class of a session's bars and swatches: its mode and copy (`wl-runner-normal`, …). */
export function sessionClass(s: Pick<WlSession, "mode" | "instance">): string {
  return `wl-${s.mode}-${s.instance ?? "unknown"}`;
}

/** "Normal", "Hard", "?" */
export function instanceLabel(i: string | null): string {
  return i === "normal" ? "Normal" : i === "hard" ? "Hard" : "?";
}

/** The mode × copy combinations present, in a fixed order, for the legend. */
export function legendKeys(sessions: readonly WlSession[]): { cls: string; label: string }[] {
  const order: WlMode[] = ["runner", "mixed", "manual"];
  const out: { cls: string; label: string }[] = [];
  for (const mode of order)
    for (const inst of ["normal", "hard", null] as const) {
      if (sessions.some((s) => s.mode === mode && s.instance === inst))
        out.push({ cls: sessionClass({ mode, instance: inst }), label: `${MODE_LABEL[mode]} · ${instanceLabel(inst)}` });
    }
  return out;
}

export interface SessionBar {
  n: number;
  value: number;
  cls: string;
  /** the part of `value` the runner scored, drawn as the bar's lower segment (points charts only) */
  runner?: number;
  live: boolean;
  deaths: number;
  tip: string;
}

/** One bar per session of `value(s)` (sessions where it's null are left out), with its class and tooltip. */
export function sessionBars(sessions: readonly WlSession[], value: (s: WlSession) => number | null, unit: string): SessionBar[] {
  const out: SessionBar[] = [];
  for (const s of sessions) {
    const v = value(s);
    if (v === null || !Number.isFinite(v)) continue;
    out.push({ n: s.n, value: v, cls: sessionClass(s), live: s.live, deaths: s.deaths, tip: `${sessionTitle(s)}: ${fmtInt(v)} ${unit}` });
  }
  return out;
}

/** Points per session, the runner's share marked for mixed sessions. */
export function pointBars(sessions: readonly WlSession[]): SessionBar[] {
  return sessionBars(sessions, (s) => s.points, "points").map((b, i) => {
    const s = sessions[i]!;
    return s.mode === "mixed" ? { ...b, runner: s.runner_points, tip: `${b.tip} (runner ${fmtInt(s.runner_points)}, manual ${fmtInt(s.manual_points)})` } : b;
  });
}

/** "#3 12-19 14:28 · Normal · runner + manual (playing)" */
export function sessionTitle(s: WlSession): string {
  return `#${s.n} ${fmtStamp(s.start)} · ${instanceLabel(s.instance)} · ${MODE_LABEL[s.mode]}${s.live ? " (playing)" : ""}`;
}

export interface ScorePoint {
  t: number;
  score: number;
  runner: boolean;
}

/** The event score over time: one point per score line, plus a point at each session's start holding the score
 *  before it, so the line is flat between sessions and rises through each. */
export function scoreLine(data: Pick<WinterlandsResponse, "timeline" | "sessions">): ScorePoint[] {
  const pts: ScorePoint[] = data.timeline.map(([t, score, r]) => ({ t, score, runner: r === 1 }));
  const out: ScorePoint[] = [];
  let si = 0;
  const starts = [...data.sessions].sort((a, b) => a.start - b.start);
  let last: ScorePoint | null = null;
  for (const p of pts) {
    while (si < starts.length && starts[si]!.start <= p.t) {
      const s = starts[si++]!;
      if (last !== null && s.start > last.t) out.push({ t: s.start, score: last.score, runner: s.mode !== "manual" });
    }
    out.push(p);
    last = p;
  }
  return out;
}

export interface KindRow extends WlKind {
  /** share of all kill points, 0..1 */
  share: number;
}

/** Points by creature kind, most first, with each kind's share of the kill points. */
export function kindRows(kinds: readonly WlKind[]): KindRow[] {
  const total = kinds.reduce((a, k) => a + k.points, 0);
  return [...kinds]
    .sort((a, b) => b.points - a.points || a.kind.localeCompare(b.kind))
    .map((k) => ({ ...k, avg: k.kills ? Math.round(k.points / k.kills) : null, share: total > 0 ? k.points / total : 0 }));
}

const GIFT_LABEL: Record<string, string> = { trap: "trap", "event score": "event score", "temporary damage bonus": "damage bonus" };

/** "4 trap · 1 event score", most first; "—" for none. */
export function fmtOutcomes(c: Record<string, number>, labels: Record<string, string> = GIFT_LABEL): string {
  const e = Object.entries(c).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  return e.length === 0 ? "—" : e.map(([k, n]) => `${n} ${labels[k] ?? k}`).join(" · ");
}

/** The Jobs page's hunt view of the session's day (the runner's visits that day), for a runner session. */
export function huntHref(s: WlSession): string | null {
  if (s.tasks.length === 0) return null;
  const day = localDay(s.start);
  return `#jobs/hunt?from=${day}&to=${day}`;
}

/** The KPI tiles: event score, sessions, best, points/min, runner vs manual, deaths. */
export function wlKpis(d: WinterlandsResponse): Kpi[] {
  const a = d.aggregates;
  if (!a) return [];
  const runnerS = d.sessions.filter((s) => s.mode !== "manual");
  const manualS = d.sessions.filter((s) => s.mode !== "runner");
  const avg = (xs: WlSession[], f: (s: WlSession) => number) => (xs.length ? xs.reduce((acc, s) => acc + f(s), 0) / xs.length : null);
  return [
    {
      key: "score",
      label: "Event score",
      value: fmtInt(a.score),
      sub: a.score_t ? `as of ${fmtStamp(a.score_t)}` : "no score line yet",
      hint: "The server's latest \"Current score is M\": our Winterlands 2026 total",
      tone: "info",
    },
    {
      key: "sessions",
      label: "Sessions",
      value: String(a.sessions),
      sub: `${fmtDuration(a.duration_s)} inside`,
      hint: "15-minute Winterlands sessions in the captures, the runner's and the user's",
      tone: "dim",
    },
    {
      key: "best",
      label: "Best session",
      value: fmtInt(a.best?.points),
      sub: a.best ? `#${a.best.n} · ${fmtStamp(a.best.start)}` : " ",
      hint: "The most points one session scored",
      tone: "ok",
    },
    {
      key: "ppm",
      label: "Points / min",
      value: fmtNum(a.points_per_min, 0),
      sub: `${fmtInt(a.points / Math.max(1, a.sessions))} per session`,
      hint: "All sessions' points over their time inside",
      tone: "dim",
    },
    {
      key: "runner",
      label: "Runner",
      value: fmtInt(a.runner_points),
      sub: runnerS.length ? `${runnerS.length} session${runnerS.length === 1 ? "" : "s"} · avg ${fmtInt(avg(runnerS, (s) => s.points))}` : "no runner session",
      hint: "Points scored while a runner task played (its task log's window)",
      tone: "info",
    },
    {
      key: "manual",
      label: "Manual",
      value: fmtInt(a.manual_points),
      sub: manualS.length ? `${manualS.length} session${manualS.length === 1 ? "" : "s"} · avg ${fmtInt(avg(manualS, (s) => s.points))}` : "no manual session",
      hint: "Points scored with no runner task playing: the user's own play (or the pets alone between runner tasks)",
      tone: "dim",
    },
    {
      key: "deaths",
      label: "Deaths",
      value: String(a.deaths),
      sub: `${fmtInt(a.kills)} paid kills · ${fmtOutcomes(a.gifts)}`,
      hint: "Deaths inside a session; paid kills = score lines that weren't a gift's; gifts opened by outcome",
      tone: a.deaths > 0 ? "warn" : "ok",
    },
  ];
}
