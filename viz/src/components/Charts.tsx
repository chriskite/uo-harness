// Plain-SVG charts for the Jobs and Events pages (geometry in chart.ts).
import type { ReactNode } from "react";
import { axisLabel, barSlots, linePath, linScale, niceTicks, timeTicks } from "../chart.ts";
import { fmtInt, fmtNum, fmtStamp, oneLocalDay, tripHome, type HuntVisit, type JobTrip } from "../jobs.ts";
import { fmtDuration } from "../format.ts";
import { legendKeys, sessionClass, sessionTitle, type ScorePoint, type SessionBar, type WlSession } from "../winterlands.ts";

const W = 560;
const H = 190;
// l: room for a 5-character axisLabel at 12px mono plus the 6px gap
const M = { l: 46, r: 12, t: 12, b: 24 };

function YAxis({ ticks, y }: { ticks: number[]; y: (v: number) => number }) {
  return (
    <g className="axis">
      {ticks.map((v) => (
        <g key={v}>
          <line x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} className="grid" />
          <text x={M.l - 6} y={y(v) + 4} textAnchor="end">
            {axisLabel(v)}
          </text>
        </g>
      ))}
    </g>
  );
}

function Empty({ text }: { text: string }) {
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img">
      <rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} className="chart-empty" />
      <text x={W / 2} y={H / 2 + 4} textAnchor="middle" className="chart-empty-text">
        {text}
      </text>
    </svg>
  );
}

/** Time labels; the outermost ones anchor inward so they aren't clipped at the edges. */
function TimeAxis({ t0, t1, x, y, sameDay }: { t0: number; t1: number; x: (t: number) => number; y: number; sameDay: boolean }) {
  return (
    <g className="axis">
      {timeTicks(t0, t1, 4).map((t) => {
        const px = x(t);
        const anchor = px < M.l + 24 ? "start" : px > W - M.r - 24 ? "end" : "middle";
        return (
          <text key={t} x={px} y={y} textAnchor={anchor}>
            {fmtStamp(t, sameDay)}
          </text>
        );
      })}
    </g>
  );
}

export interface RateSeries {
  label: string;
  /** `line-<cls>` / `sw-<cls>` styles */
  cls: string;
  /** one value per point; null = no rate there */
  values: (number | null)[];
  /** dots with a tooltip on this series' points */
  dots?: boolean;
  /** what the series measures, shown on hover over its legend entry */
  hint?: string;
}

/** Rates at each trip / visit end, one line per series (all share the points' times). */
export function RateChart({ points, series, what, unit, note }: { points: { t: number; n: number }[]; series: RateSeries[]; what: string; unit: string; note: string }) {
  const idx = points.map((_, i) => i).filter((i) => series.some((s) => s.values[i] !== null && s.values[i] !== undefined));
  if (idx.length === 0) return <Empty text={`no timed ${what}s yet`} />;
  const val = (s: RateSeries, i: number) => s.values[i] ?? null;
  const ymax = Math.max(...idx.flatMap((i) => series.map((s) => val(s, i) ?? 0)));
  const ticks = niceTicks(ymax);
  const t0 = points[idx[0]!]!.t;
  const t1 = points[idx[idx.length - 1]!]!.t;
  const pad = t1 > t0 ? (t1 - t0) * 0.04 : 0;
  const x = linScale(t0 - pad, t1 + pad, M.l, W - M.r);
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const sameDay = oneLocalDay([t0, t1]);
  const tip = (i: number) =>
    `${what} #${points[i]!.n} ended ${fmtStamp(points[i]!.t)}: ` + series.map((s) => `${s.label} ${fmtNum(val(s, i), 0)} ${unit}`).join(", ");
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${unit} over time`}>
        <YAxis ticks={ticks} y={y} />
        <TimeAxis t0={t0} t1={t1} x={x} y={H - 6} sameDay={sameDay} />
        {[...series].reverse().map((s) => (
          <path key={s.cls} d={linePath(idx.filter((i) => val(s, i) !== null).map((i) => [x(points[i]!.t), y(val(s, i)!)] as const))} className={`line line-${s.cls}`} />
        ))}
        {series
          .filter((s) => s.dots)
          .flatMap((s) =>
            idx
              .filter((i) => val(s, i) !== null)
              .map((i) => (
                <circle key={`${s.cls}-${points[i]!.n}`} cx={x(points[i]!.t)} cy={y(val(s, i)!)} r={3.5} className={`pt pt-${s.cls}`}>
                  <title>{tip(i)}</title>
                </circle>
              )),
          )}
      </svg>
      <div className="legend">
        {series.map((s) => (
          <span key={s.cls} className={s.hint ? "hint" : undefined} title={s.hint}>
            <i className={`sw sw-${s.cls}`} /> {s.label}
          </span>
        ))}
        <span className="dim">{note}</span>
      </div>
    </>
  );
}

/** Logs per trip as bars, with the mean, captcha dots and death marks. */
export function LogsPerTripChart({ trips }: { trips: JobTrip[] }) {
  if (trips.length === 0) return <Empty text="no trips yet" />;
  const ticks = niceTicks(Math.max(...trips.map((t) => Math.max(t.logs, t.stored))));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const slots = barSlots(trips.length, M.l, W - M.r);
  const mean = trips.reduce((a, t) => a + t.logs, 0) / trips.length;
  const every = Math.ceil(trips.length / 20);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="logs per trip">
        <YAxis ticks={ticks} y={y} />
        {trips.map((t, i) => {
          const s = slots[i]!;
          const deaths = t.events.death ?? 0;
          return (
            <g key={t.n}>
              <rect x={s.x} y={y(t.logs)} width={s.w} height={Math.max(0, y(0) - y(t.logs))} className="bar-logs">
                <title>
                  {`trip #${t.n}${t.t_start ? ` · ${fmtStamp(t.t_start)}` : ""}: ${t.logs} logs, ${t.stored} put away` +
                    `${t.duration_s ? ` in ${fmtDuration(t.duration_s)}` : ""}` +
                    `${t.captchas ? ` · ${t.captchas} captcha` : ""}${deaths ? ` · ${deaths} death` : ""}`}
                </title>
              </rect>
              <line x1={s.x} x2={s.x + s.w} y1={y(t.stored)} y2={y(t.stored)} className="mark-stored" />
              {t.captchas > 0 && <circle cx={s.cx} cy={y(t.logs) - 8} r={3.5} className="mark-captcha" />}
              {deaths > 0 && (
                <text x={s.cx} y={y(t.logs) - (t.captchas ? 16 : 6)} textAnchor="middle" className="mark-death">
                  ✕
                </text>
              )}
              {i % every === 0 && (
                <text x={s.cx} y={H - 6} textAnchor="middle" className="axis-label">
                  #{t.n}
                </text>
              )}
            </g>
          );
        })}
        <line x1={M.l} x2={W - M.r} y1={y(mean)} y2={y(mean)} className="mean" />
      </svg>
      <div className="legend">
        <span className="hint" title="Logs the trip chopped (bar height); hover a bar for the numbers">
          <i className="sw sw-bar" /> logs
        </span>
        <span className="hint" title="Boards put away at home at the end of the trip (stockpile, chest or bank); can exceed the trip's logs when it also stored wood carried from an earlier aborted trip">
          <i className="sw sw-stored" /> boards put away
        </span>
        <span className="hint" title="The trip met at least one real captcha">
          <i className="sw sw-captcha" /> captcha
        </span>
        <span className="hint" title="Mean logs per trip over the trips shown">
          <i className="sw sw-mean" /> mean {fmtNum(mean, 1)}
        </span>
        <span className="hint" title="We died during the trip">
          <span className="mark-death-key">✕</span> death
        </span>
      </div>
    </>
  );
}

const SPLIT_KEYS = ["travel", "lockout", "field", "other"] as const;
const SPLIT_LABEL: Record<(typeof SPLIT_KEYS)[number], string> = {
  travel: "recalls + walk to the library",
  lockout: "travel lockout",
  field: "field (chopping, between trees)",
  other: "walks, convert, bank",
};
const SPLIT_HELP: Record<(typeof SPLIT_KEYS)[number], string> = {
  travel: "Recall casts out, home and away from threats, plus the walk from the landing to a library tome",
  lockout: "The 60 s harvest lockout after any travel, as far as it wasn't spent walking",
  field: "Time at the grove: walking between stands and chopping, holds and escapes there included",
  other: "Everything else: walks at home (to the landing tile and the library runes), converting logs, storing boards",
};

/** Where each trip's time went (harness/jobs.py time_split) as stacked bars in minutes. */
export function TimeSplitChart({ trips }: { trips: JobTrip[] }) {
  const split = trips.filter((t) => t.time_split !== null);
  if (split.length === 0) return <Empty text="no timed trips yet" />;
  const ticks = niceTicks(Math.max(...split.map((t) => SPLIT_KEYS.reduce((a, k) => a + t.time_split![k], 0) / 60)));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const slots = barSlots(split.length, M.l, W - M.r);
  const every = Math.ceil(split.length / 20);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="trip time split">
        <YAxis ticks={ticks} y={y} />
        {split.map((t, i) => {
          const s = slots[i]!;
          let acc = 0;
          const tip =
            `trip #${t.n} ${t.spot ?? ""} (${t.outcome})${t.t_start ? ` · ${fmtStamp(t.t_start)}` : ""}: ` +
            SPLIT_KEYS.map((k) => `${k} ${fmtDuration(t.time_split![k])}`).join(", ");
          return (
            <g key={t.n}>
              {SPLIT_KEYS.map((k) => {
                const v = t.time_split![k] / 60;
                const top = y(acc + v);
                const h = Math.max(0, y(acc) - top);
                acc += v;
                return (
                  <rect key={k} x={s.x} y={top} width={s.w} height={h} className={`seg seg-${k}`}>
                    <title>{tip}</title>
                  </rect>
                );
              })}
              {!tripHome(t.outcome) && t.outcome !== "hopped" && (
                <text x={s.cx} y={y(acc) - 4} textAnchor="middle" className="mark-abort">
                  {t.place_fail ? "∅" : "!"}
                  <title>{t.why ?? t.outcome}</title>
                </text>
              )}
              {i % every === 0 && (
                <text x={s.cx} y={H - 6} textAnchor="middle" className="axis-label">
                  #{t.n}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <div className="legend">
        {SPLIT_KEYS.map((k) => (
          <span key={k} className="hint" title={SPLIT_HELP[k]}>
            <i className={`sw sw-seg seg-${k}`} /> {SPLIT_LABEL[k]}
          </span>
        ))}
        <span className="dim hint" title="Bar height in minutes. ! = the trip was aborted (why on hover); ∅ = aborted with no logs because the place couldn't be worked (no reachable tree, or harvesting refused)">
          minutes · ! aborted · ∅ the place gave nothing
        </span>
      </div>
    </>
  );
}

/** The Events page's mode × copy swatches (runner/manual/mixed, Normal/Hard) of the sessions shown. */
function SessionLegend({ sessions, children }: { sessions: readonly WlSession[]; children?: ReactNode }) {
  return (
    <div className="legend">
      {legendKeys(sessions).map((k) => (
        <span key={k.cls}>
          <i className={`sw sw-bar ${k.cls}`} /> {k.label}
        </span>
      ))}
      {children}
    </div>
  );
}

/** One bar per session (Events page), coloured by who played and which copy; a mixed session's runner part is the
 *  bar's lower segment; ✕ = a death, ● = still playing; the dashed line is the mean. */
export function SessionBarsChart({ bars, sessions, unit, empty }: { bars: SessionBar[]; sessions: readonly WlSession[]; unit: string; empty: string }) {
  if (bars.length === 0) return <Empty text={empty} />;
  const ticks = niceTicks(Math.max(...bars.map((b) => b.value)));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const slots = barSlots(bars.length, M.l, W - M.r);
  const mean = bars.reduce((a, b) => a + b.value, 0) / bars.length;
  const every = Math.ceil(bars.length / 20);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${unit} per session`}>
        <YAxis ticks={ticks} y={y} />
        {bars.map((b, i) => {
          const s = slots[i]!;
          const top = y(b.value);
          return (
            <g key={b.n}>
              <rect x={s.x} y={top} width={s.w} height={Math.max(0, y(0) - top)} className={`wl-bar ${b.cls}`}>
                <title>{b.tip}</title>
              </rect>
              {b.runner !== undefined && b.runner > 0 && (
                <rect x={s.x} y={y(b.runner)} width={s.w} height={Math.max(0, y(0) - y(b.runner))} className="wl-bar wl-runner-part">
                  <title>{b.tip}</title>
                </rect>
              )}
              {b.deaths > 0 && (
                <text x={s.cx} y={top - 5} textAnchor="middle" className="mark-death">
                  {"✕".repeat(Math.min(b.deaths, 3))}
                </text>
              )}
              {b.live && <circle cx={s.cx} cy={top - (b.deaths ? 18 : 7)} r={3.5} className="mark-live" />}
              {i % every === 0 && (
                <text x={s.cx} y={H - 6} textAnchor="middle" className="axis-label">
                  #{b.n}
                </text>
              )}
            </g>
          );
        })}
        <line x1={M.l} x2={W - M.r} y1={y(mean)} y2={y(mean)} className="mean" />
      </svg>
      <SessionLegend sessions={sessions}>
        <span>
          <i className="sw sw-mean" /> mean {fmtNum(mean, 0)}
        </span>
      </SessionLegend>
    </>
  );
}

/** The event score over time (Events page): the line through every score line, a dot per line (runner or not). */
export function ScoreTimeChart({ points }: { points: ScorePoint[] }) {
  if (points.length === 0) return <Empty text="no score lines yet" />;
  const t0 = points[0]!.t;
  const t1 = points[points.length - 1]!.t;
  const pad = t1 > t0 ? (t1 - t0) * 0.02 : 60;
  const x = linScale(t0 - pad, t1 + pad, M.l, W - M.r);
  const ticks = niceTicks(Math.max(...points.map((p) => p.score)));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const sameDay = oneLocalDay([t0, t1]);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="event score over time">
        <YAxis ticks={ticks} y={y} />
        <TimeAxis t0={t0 - pad} t1={t1 + pad} x={x} y={H - 6} sameDay={sameDay} />
        <path d={linePath(points.map((p) => [x(p.t), y(p.score)] as const))} className="line line-roll" />
        {points.map((p, i) => (
          <circle key={i} cx={x(p.t)} cy={y(p.score)} r={2.2} className={p.runner ? "pt-runner" : "pt-manual"}>
            <title>{`${fmtStamp(p.t)}: ${fmtInt(p.score)}${p.runner ? " (runner)" : ""}`}</title>
          </circle>
        ))}
      </svg>
      <div className="legend">
        <span>
          <i className="sw sw-roll" /> event score
        </span>
        <span>
          <i className="sw sw-dot pt-runner" /> scored by the runner
        </span>
        <span>
          <i className="sw sw-dot pt-manual" /> manual
        </span>
      </div>
    </>
  );
}

/** Each session's points by minute into it (Events page): one line per session, coloured as its bars. */
export function SessionCurvesChart({ sessions }: { sessions: readonly WlSession[] }) {
  const shown = sessions.filter((s) => s.curve.length > 0);
  if (shown.length === 0) return <Empty text="no sessions yet" />;
  const xmax = Math.max(15, ...shown.map((s) => s.duration_s / 60));
  const x = linScale(0, xmax, M.l, W - M.r);
  const ticks = niceTicks(Math.max(...shown.map((s) => s.curve[s.curve.length - 1]![1])));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="points by minute into each session">
        <YAxis ticks={ticks} y={y} />
        <g className="axis">
          {[0, 5, 10, 15].filter((m) => m <= xmax).map((m) => (
            <text key={m} x={x(m)} y={H - 6} textAnchor={m === 0 ? "start" : x(m) > W - M.r - 24 ? "end" : "middle"}>
              {m} min
            </text>
          ))}
        </g>
        {shown.map((s) => (
          <path key={s.n} d={linePath([[x(0), y(0)], ...s.curve.map(([dt, v]) => [x(dt / 60), y(v)] as const)])} className={`line wl-curve ${sessionClass(s)}`}>
            <title>{`${sessionTitle(s)}: ${fmtInt(s.points)} points`}</title>
          </path>
        ))}
      </svg>
      <SessionLegend sessions={shown} />
    </>
  );
}

/** XP per visit as bars, with the gold mark, the kill count on top, death marks and the mean. */
export function VisitBarsChart({ visits }: { visits: HuntVisit[] }) {
  if (visits.length === 0) return <Empty text="no visits yet" />;
  const ticks = niceTicks(Math.max(...visits.map((v) => Math.max(v.xp, v.gold))));
  const y = linScale(0, ticks[ticks.length - 1]!, H - M.b, M.t);
  const slots = barSlots(visits.length, M.l, W - M.r);
  const mean = visits.reduce((a, v) => a + v.xp, 0) / visits.length;
  const every = Math.ceil(visits.length / 20);
  return (
    <>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="XP and gold per visit">
        <YAxis ticks={ticks} y={y} />
        {visits.map((v, i) => {
          const s = slots[i]!;
          const deaths = v.events.death ?? 0;
          const top = y(Math.max(v.xp, v.gold));
          return (
            <g key={v.n}>
              <rect x={s.x} y={y(v.xp)} width={s.w} height={Math.max(0, y(0) - y(v.xp))} className="bar-xp">
                <title>
                  {`visit #${v.n}${v.t_start ? ` · ${fmtStamp(v.t_start)}` : ""}: ${v.kills} kill${v.kills === 1 ? "" : "s"}, ${fmtInt(v.xp)} XP, ${fmtInt(v.gold)} gold` +
                    `${v.duration_s ? ` in ${fmtDuration(v.duration_s)}` : ""}${v.ended ? ` · ended: ${v.ended}` : ""}${deaths ? ` · ${deaths} death` : ""}`}
                </title>
              </rect>
              <line x1={s.x} x2={s.x + s.w} y1={y(v.gold)} y2={y(v.gold)} className="mark-gold" />
              {s.w >= 10 && (
                <text x={s.cx} y={top - 4} textAnchor="middle" className="axis-label">
                  {v.kills}
                </text>
              )}
              {deaths > 0 && (
                <text x={s.cx} y={top - (s.w >= 10 ? 16 : 6)} textAnchor="middle" className="mark-death">
                  ✕
                </text>
              )}
              {i % every === 0 && (
                <text x={s.cx} y={H - 6} textAnchor="middle" className="axis-label">
                  #{v.n}
                </text>
              )}
            </g>
          );
        })}
        <line x1={M.l} x2={W - M.r} y1={y(mean)} y2={y(mean)} className="mean" />
      </svg>
      <div className="legend">
        <span>
          <i className="sw sw-xp-bar" /> XP
        </span>
        <span>
          <i className="sw sw-gold" /> gold looted
        </span>
        <span className="dim">number above: kills</span>
        <span>
          <i className="sw sw-mean" /> mean {fmtNum(mean, 0)} XP
        </span>
        <span>
          <span className="mark-death-key">✕</span> death
        </span>
      </div>
    </>
  );
}
