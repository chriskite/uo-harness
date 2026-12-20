// The Events page (docs/VISUALIZER.md §2.24): one tab per game event; Winterlands 2026 for now.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { fetchWinterlands } from "../api.ts";
import { fmtDuration } from "../format.ts";
import { fmtInt, fmtNum, fmtStamp, oneLocalDay } from "../jobs.ts";
import {
  fmtOutcomes,
  huntHref,
  instanceLabel,
  kindRows,
  MODE_LABEL,
  pointBars,
  scoreLine,
  sessionBars,
  sessionClass,
  wlKpis,
  type WinterlandsResponse,
} from "../winterlands.ts";
import { ScoreTimeChart, SessionBarsChart, SessionCurvesChart } from "./Charts.tsx";
import { Badge, Panel } from "./common.tsx";

export const EVENT_TABS = [{ key: "winterlands-2026", label: "Winterlands 2026" }] as const;
export type EventTab = (typeof EVENT_TABS)[number]["key"];

const REFRESH_MS = 15_000;
const SCANNING_MS = 3_000;

export function EventsPage({ tab, onTab }: { tab: EventTab; onTab: (t: EventTab) => void }) {
  const tabs = (
    <nav className="page-switch" aria-label="event">
      {EVENT_TABS.map((t) => (
        <button key={t.key} type="button" className={t.key === tab ? "active" : undefined} onClick={() => onTab(t.key)}>
          {t.label}
        </button>
      ))}
    </nav>
  );
  return <Winterlands tabs={tabs} />;
}

/** Polls /api/winterlands every 15 s, every 3 s while the server is still reading captures. */
function useWinterlands() {
  const [data, setData] = useState<WinterlandsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [at, setAt] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  useEffect(() => {
    let live = true;
    let timer: Timer | undefined;
    fetchWinterlands().then(
      (d) => {
        if (!live) return;
        setData(d);
        setError(null);
        setAt(Date.now() / 1000);
        timer = setTimeout(reload, d.scanning ? SCANNING_MS : REFRESH_MS);
      },
      (e: unknown) => {
        if (!live) return;
        setError(String(e));
        timer = setTimeout(reload, REFRESH_MS);
      },
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [tick, reload]);
  return { data, error, at, reload };
}

function Winterlands({ tabs }: { tabs: ReactNode }) {
  const { data, error, at, reload } = useWinterlands();
  const head = (title: ReactNode) => (
    <div className="jobs-head">
      {tabs}
      <h3>{title}</h3>
      {data?.scanning && <Badge kind="info">reading captures…</Badge>}
      {(error ?? data?.error) && <span className="error">{error ?? data?.error}</span>}
      <span className="spacer" />
      <span className="dim mono">{at ? `updated ${fmtStamp(at, true)}` : ""}</span>
      <button type="button" onClick={reload}>
        ↻ refresh
      </button>
    </div>
  );
  if (!data || !data.aggregates) {
    return (
      <div className="jobs pad">
        {head(<span className="dim">{error ? "no answer" : "reading the captures for the Winterlands sessions…"}</span>)}
      </div>
    );
  }
  const a = data.aggregates;
  const sessions = data.sessions;
  const sameDay = oneLocalDay(sessions.map((s) => s.start));
  const kinds = kindRows(a.kinds);
  const maxKind = Math.max(1, ...kinds.map((k) => k.points));
  const first = sessions[0];
  const last = sessions[sessions.length - 1];
  return (
    <div className="jobs">
      {head(
        <>
          {data.event.name}{" "}
          <span className="dim">
            · {data.characters.join(", ") || "no character yet"}
            {first && last ? ` · ${fmtStamp(first.start)} → ${fmtStamp(last.end)}` : " · no sessions yet"}
          </span>
        </>,
      )}

      <div className="kpis">
        {wlKpis(data).map((k) => (
          <div key={k.key} className={`kpi kpi-${k.tone}`} title={k.hint}>
            <span className="kpi-label">{k.label}</span>
            <span className="kpi-value">{k.value}</span>
            <span className="kpi-sub">{k.sub ?? " "}</span>
          </div>
        ))}
      </div>
      <div className="jobs-sub dim">
        From the proxy captures (the server's score lines, the session clock, our position for the copy, deaths, gifts) and the
        runner's task logs: a score line while a runner task played is the runner's, any other manual (the user, or the pets on
        their own between tasks).
        {a.outside_points > 0 && ` · ${fmtInt(a.outside_points)} points scored outside any session are in the event score only.`}
        {data.sources && ` · ${data.sources.captures.length} capture${data.sources.captures.length === 1 ? "" : "s"}, ${data.sources.tasks} runner task${data.sources.tasks === 1 ? "" : "s"}.`}
      </div>

      <div className="jobs-charts">
        <Panel title="Points per session">
          <SessionBarsChart bars={pointBars(sessions)} sessions={sessions} unit="points" empty="no sessions yet" />
        </Panel>
        <Panel title="Event score over time">
          <ScoreTimeChart points={scoreLine(data)} />
        </Panel>
      </div>
      <div className="jobs-charts">
        <Panel title="Points per minute">
          <SessionBarsChart bars={sessionBars(sessions, (s) => s.points_per_min, "points/min")} sessions={sessions} unit="points/min" empty="no timed sessions yet" />
        </Panel>
        <Panel title="Paid kills per session">
          <SessionBarsChart bars={sessionBars(sessions, (s) => s.kills, "paid kills")} sessions={sessions} unit="kills" empty="no sessions yet" />
        </Panel>
      </div>
      <div className="jobs-charts">
        <Panel title="Pace: points by minute into the session">
          <SessionCurvesChart sessions={sessions} />
        </Panel>
        <Panel title="Runner and manual by copy">
          <table className="counts">
            <thead>
              <tr>
                <th>who</th>
                <th>copy</th>
                <th className="num">sessions</th>
                <th className="num">points</th>
                <th className="num">avg</th>
                <th className="num">best</th>
                <th className="num">pts/min</th>
                <th className="num">kills</th>
                <th className="num">deaths</th>
              </tr>
            </thead>
            <tbody>
              {a.groups.map((g) => (
                <tr key={`${g.mode}-${g.instance}`}>
                  <td>
                    <i className={`sw sw-bar ${sessionClass({ mode: g.mode, instance: g.instance === "unknown" ? null : g.instance })}`} /> {MODE_LABEL[g.mode]}
                  </td>
                  <td>{instanceLabel(g.instance)}</td>
                  <td className="mono num">{g.sessions}</td>
                  <td className="mono num">{fmtInt(g.points)}</td>
                  <td className="mono num">{fmtInt(g.avg_points)}</td>
                  <td className="mono num">{fmtInt(g.best)}</td>
                  <td className="mono num">{fmtNum(g.points_per_min, 0)}</td>
                  <td className="mono num">{g.kills}</td>
                  <td className="mono num">{g.deaths}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="dim wl-note">
            Gifts opened: {fmtOutcomes(a.gifts)} · items received: {fmtOutcomes(a.items, {})} · backpack gold gained inside:{" "}
            {fmtInt(a.gold)} gp
          </p>
        </Panel>
      </div>

      <Panel title={`Points by creature (${kinds.length})`}>
        {kinds.length === 0 ? (
          <p className="dim">No paid kills yet.</p>
        ) : (
          <table className="counts">
            <thead>
              <tr>
                <th>creature</th>
                <th />
                <th className="num">points</th>
                <th className="num">share</th>
                <th className="num">kills</th>
                <th className="num">points / kill</th>
              </tr>
            </thead>
            <tbody>
              {kinds.map((k) => (
                <tr key={k.kind}>
                  <td>{k.kind}</td>
                  <td className="monster-bar">
                    <div className="bar-track">
                      <div className="bar-fill monster-fill" style={{ width: `${(k.points / maxKind) * 100}%` }} />
                    </div>
                  </td>
                  <td className="mono num">{fmtInt(k.points)}</td>
                  <td className="mono num">{fmtNum(k.share * 100, 1)}%</td>
                  <td className="mono num">{k.kills}</td>
                  <td className="mono num">{fmtInt(k.avg)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>

      <Panel title={`Sessions (${sessions.length})`}>
        {sessions.length === 0 ? (
          <p className="dim">No Winterlands sessions in the captures yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="counts trips-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>start</th>
                  <th className="num">time</th>
                  <th>copy</th>
                  <th>who</th>
                  <th className="num">points</th>
                  <th className="num">pts/min</th>
                  <th className="num" title="Score lines that weren't a gift's; the runner's own kill count (those that pay nothing too) after the slash">
                    kills
                  </th>
                  <th className="num">deaths</th>
                  <th>gifts</th>
                  <th>items</th>
                  <th className="num">gold</th>
                  <th className="num">score after</th>
                  <th>task</th>
                </tr>
              </thead>
              <tbody>
                {[...sessions].reverse().map((s) => {
                  const href = huntHref(s);
                  return (
                    <tr key={s.n}>
                      <td className="mono">{s.n}</td>
                      <td className="mono">{fmtStamp(s.start, sameDay)}</td>
                      <td className="mono num">
                        {fmtDuration(s.duration_s)}
                        {s.live && (
                          <>
                            {" "}
                            <Badge kind="ok">playing</Badge>
                          </>
                        )}
                      </td>
                      <td>{instanceLabel(s.instance)}</td>
                      <td>
                        <i className={`sw sw-bar ${sessionClass(s)}`} /> {MODE_LABEL[s.mode]}
                      </td>
                      <td
                        className="mono num"
                        title={
                          s.mode === "mixed"
                            ? `runner ${fmtInt(s.runner_points)}, manual ${fmtInt(s.manual_points)}`
                            : s.gift_points
                              ? `${fmtInt(s.gift_points)} from a gift`
                              : undefined
                        }
                      >
                        {fmtInt(s.points)}
                      </td>
                      <td className="mono num">{fmtNum(s.points_per_min, 0)}</td>
                      <td className="mono num">
                        {s.kills}
                        {s.runner_kills !== null && <span className="dim"> / {s.runner_kills}</span>}
                      </td>
                      <td className="mono num">{s.deaths || ""}</td>
                      <td className="dim">{s.gifts_opened ? fmtOutcomes(s.gifts) : ""}</td>
                      <td className="dim">{fmtOutcomes(s.items, {}).replace("—", "")}</td>
                      <td className="mono num">{s.gold ? fmtInt(s.gold) : ""}</td>
                      <td className="mono num">{fmtInt(s.score_end)}</td>
                      <td className="mono">
                        {s.tasks.length === 0 ? (
                          <span className="dim">manual</span>
                        ) : (
                          s.tasks.map((id) => (
                            <div key={id}>
                              <a href={href ?? undefined} title={`${id}: the Jobs page's hunting view of that day`}>
                                {id.replace(/^hunt-/, "")}
                              </a>
                            </div>
                          ))
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
