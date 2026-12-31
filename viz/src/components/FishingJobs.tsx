import { fmtDuration } from "../format.ts";
import {
  EVENT_HELP,
  eventName,
  fishingEventView,
  fishingKpis,
  fishingOutcomeKind,
  fmtCounts,
  fmtInt,
  fmtNum,
  fmtStamp,
  oneLocalDay,
  type FishingVoyage,
} from "../jobs.ts";
import { RateChart } from "./Charts.tsx";
import { Badge, Panel } from "./common.tsx";
import { fetchFishing, JobsHead, JobsLoading, useJobPoll, type JobDashboardProps } from "./JobsCommon.tsx";

/** Fishing job dashboard from /api/jobs?job=fishing (harness/jobs.py compute_fishing). */
export function FishingJobs({ onJob, range, onRange }: JobDashboardProps) {
  const { data, error, at, reload, loading } = useJobPoll(fetchFishing, range);
  if (!data) return <JobsLoading job="fishing" onJob={onJob} error={error} />;
  const t = data.totals;
  const voyages = data.voyages;
  const sameDay = oneLocalDay(voyages.flatMap((v) => (v.t_start === null ? [] : [v.t_start])));
  const windowMin = Math.round(data.window_s / 60);
  const recorded = t.voyages > 0 || data.events.length > 0;
  const maxDockNets = Math.max(1, ...data.docks.map((d) => d.special_nets));
  const maxDockSpots = Math.max(1, ...data.docks.map((d) => d.spots));
  const timedVoyages = [...voyages]
    .filter((v): v is FishingVoyage & { t_end: number; duration_s: number } => v.t_end !== null && (v.duration_s ?? 0) > 0)
    .sort((a, b) => a.t_end - b.t_end);
  const rollingByN = new Map(data.rolling.map((p) => [p.n, p]));

  return (
    <div className="jobs">
      <JobsHead
        job="fishing"
        onJob={onJob}
        title={
          <>
            Fishing job{" "}
            <span className="dim">
              ·{" "}
              {recorded && t.first_t !== null
                ? `${fmtStamp(t.first_t)} → ${fmtStamp(t.last_t!)}`
                : data.since > 0 || data.until !== null
                  ? "no voyages in this range"
                  : "no voyages recorded"}
            </span>
          </>
        }
        store={data.store}
        error={error}
        at={at}
        onRefresh={reload}
        range={range}
        onRange={onRange}
        loading={loading}
      />

      <div className="kpis">
        {fishingKpis(t).map((k) => (
          <div key={k.key} className={`kpi kpi-${k.tone}`} title={k.hint}>
            <span className={k.hint ? "kpi-label hint" : "kpi-label"}>{k.label}</span>
            <span className="kpi-value">{k.value}</span>
            <span className="kpi-sub">{k.sub ?? " "}</span>
          </div>
        ))}
      </div>
      <div className="jobs-sub dim">
        Active time is the sum of voyage durations; idle time between runs doesn't dilute nets/hr or spots/hr.
        {t.voyages > 0 && ` · outcomes: ${fmtCounts(t.outcomes)}`}
      </div>

      <div className="jobs-charts">
        <Panel title="Special nets / hr over time">
          <RateChart
            points={data.rolling}
            series={[
              {
                label: `rolling ${windowMin} min`,
                cls: "roll",
                values: data.rolling.map((p) => p.nets_per_hour),
                dots: true,
                hint: `At each voyage's end: special nets per active hour over the voyages that ended in the last ${windowMin} min of wall time`,
              },
              {
                label: "cumulative",
                cls: "cum",
                values: data.rolling.map((p) => p.cum_nets_per_hour),
                hint: "At each voyage's end: all special nets so far over all active time so far",
              },
            ]}
            what="voyage"
            unit="nets/hr"
            note="active time only; one point per voyage end"
          />
        </Panel>
        <Panel title="Spots / hr per voyage">
          <RateChart
            points={timedVoyages.map((v) => ({ t: v.t_end, n: v.n }))}
            series={[
              {
                label: "voyage spots/hr",
                cls: "field",
                values: timedVoyages.map((v) => v.spots_per_hour),
                dots: true,
                hint: "Fishing spots completed per hour on that voyage",
              },
              {
                label: "cumulative",
                cls: "cum",
                values: timedVoyages.map((v) => rollingByN.get(v.n)?.cum_spots_per_hour ?? null),
                hint: "Cumulative fishing spots per active hour across all voyages so far",
              },
            ]}
            what="voyage"
            unit="spots/hr"
            note="each voyage's own spot rate against cumulative"
          />
        </Panel>
      </div>

      <div className="jobs-charts">
        <Panel title={`Launch docks (${data.docks.length})`}>
          {data.docks.length === 0 ? (
            <p className="dim">No voyages launched yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="counts">
                <thead>
                  <tr>
                    <th>dock</th>
                    <th />
                    <th className="num">voyages</th>
                    <th className="num">active</th>
                    <th className="num">spots</th>
                    <th className="num">spots/hr</th>
                    <th className="num">serpents</th>
                    <th className="num">nets</th>
                    <th className="num">nets/hr</th>
                    <th className="num">crates</th>
                    <th className="num">evasions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.docks.map((d) => {
                    const share = t.special_nets > 0 ? d.special_nets / maxDockNets : d.spots / maxDockSpots;
                    return (
                      <tr key={d.dock}>
                        <td>{d.dock}</td>
                        <td className="monster-bar">
                          <div className="bar-track">
                            <div className="bar-fill monster-fill" style={{ width: `${share * 100}%` }} />
                          </div>
                        </td>
                        <td className="mono num">{d.voyages}</td>
                        <td className="mono num">{fmtDuration(d.active_s)}</td>
                        <td className="mono num">{fmtInt(d.spots)}</td>
                        <td className="mono num">{fmtNum(d.spots_per_hour, 1)}</td>
                        <td className="mono num">{fmtInt(d.serpents)}</td>
                        <td className="mono num">{fmtInt(d.special_nets)}</td>
                        <td className="mono num">{fmtNum(d.nets_per_hour, 1)}</td>
                        <td className="mono num">{fmtInt(d.crates)}</td>
                        <td className="mono num">{fmtInt(d.evasions)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        <Panel title={`Sea events (${data.events.length})`}>
          {data.events.length === 0 ? (
            <p className="dim">No shipping crates, evasions, or castaway rescues recorded.</p>
          ) : (
            <ol className="job-events">
              {[...data.events].reverse().map((e, i) => {
                const v = fishingEventView(e);
                return (
                  <li key={e.id ?? i}>
                    <span className="mono dim">{fmtStamp(e.t)}</span>
                    <Badge kind={v.tone} title={EVENT_HELP[e.kind]}>
                      {v.label}
                    </Badge>
                    <span className="dim">{v.detail}</span>
                  </li>
                );
              })}
            </ol>
          )}
        </Panel>
      </div>

      <Panel title={`Voyages (${voyages.length})`}>
        {voyages.length === 0 ? (
          <p className="dim">No fishing voyages yet. Rows appear here after each voyage ends (recorded in the Codex).</p>
        ) : (
          <div className="table-wrap">
            <table className="counts trips-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>start</th>
                  <th>ship</th>
                  <th>dock</th>
                  <th className="num">time</th>
                  <th className="num">spots</th>
                  <th className="num">spots/hr</th>
                  <th className="num">serpents</th>
                  <th className="num">kills</th>
                  <th className="num">nets</th>
                  <th className="num">nets/hr</th>
                  <th className="num">crates</th>
                  <th className="num">castaways</th>
                  <th className="num">evasions</th>
                  <th className="num">repairs · breaks</th>
                  <th>outcome</th>
                  <th>events</th>
                </tr>
              </thead>
              <tbody>
                {[...voyages].reverse().map((v) => (
                  <tr key={v.n}>
                    <td className="mono">{v.n}</td>
                    <td className="mono">{v.t_start ? fmtStamp(v.t_start, sameDay) : "—"}</td>
                    <td>{v.ship ?? "—"}</td>
                    <td>{v.launch_dock ?? "—"}</td>
                    <td className="mono num">{v.duration_s === null ? "—" : fmtDuration(v.duration_s)}</td>
                    <td className="mono num">{fmtInt(v.spots)}</td>
                    <td className="mono num">{fmtNum(v.spots_per_hour, 1)}</td>
                    <td className="mono num">{fmtInt(v.serpents)}</td>
                    <td className="mono num">{fmtInt(v.kills)}</td>
                    <td className="mono num">{fmtInt(v.special_nets)}</td>
                    <td className="mono num">{fmtNum(v.nets_per_hour, 1)}</td>
                    <td className="mono num">{fmtInt(v.crates)}</td>
                    <td className="mono num">{fmtInt(v.castaways)}</td>
                    <td className="mono num">{fmtInt(v.evasions)}</td>
                    <td className="mono num">
                      {v.repairs} · {v.net_breaks}
                    </td>
                    <td>
                      <Badge kind={fishingOutcomeKind(v.outcome)} title={v.end_reason ?? undefined}>
                        {v.outcome}
                      </Badge>
                    </td>
                    <td>
                      {Object.entries(v.events).map(([k, n]) => (
                        <Badge
                          key={k}
                          kind={
                            k === "death" || k === "gm_suspected" || k === "staff_hold"
                              ? "bad"
                              : k === "shipping_crate" || k === "castaway_rescued"
                                ? "ok"
                                : "warn"
                          }
                          title={EVENT_HELP[k]}
                        >
                          {eventName(k)} {n}
                        </Badge>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {data.days.length > 0 && (
        <Panel title="Per day">
          <div className="table-wrap">
            <table className="counts">
              <thead>
                <tr>
                  <th>day</th>
                  <th className="num">voyages</th>
                  <th className="num">active</th>
                  <th className="num">spots</th>
                  <th className="num">spots/hr</th>
                  <th className="num">serpents</th>
                  <th className="num">kills</th>
                  <th className="num">nets</th>
                  <th className="num">nets/hr</th>
                  <th className="num">crates</th>
                  <th className="num">castaways</th>
                  <th className="num">evasions</th>
                </tr>
              </thead>
              <tbody>
                {data.days.map((d) => (
                  <tr key={d.day}>
                    <td className="mono">{d.day}</td>
                    <td className="mono num">{d.voyages}</td>
                    <td className="mono num">{fmtDuration(d.active_s)}</td>
                    <td className="mono num">{fmtInt(d.spots)}</td>
                    <td className="mono num">{fmtNum(d.spots_per_hour, 1)}</td>
                    <td className="mono num">{fmtInt(d.serpents)}</td>
                    <td className="mono num">{fmtInt(d.kills)}</td>
                    <td className="mono num">{fmtInt(d.special_nets)}</td>
                    <td className="mono num">{fmtNum(d.nets_per_hour, 1)}</td>
                    <td className="mono num">{fmtInt(d.crates)}</td>
                    <td className="mono num">{fmtInt(d.castaways)}</td>
                    <td className="mono num">{fmtInt(d.evasions)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
