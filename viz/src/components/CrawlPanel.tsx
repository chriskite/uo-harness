// The left-column Crawl pane: the user's own play while no runner plays (App.tsx), from the store's crawl
// fold (crawl.ts) and the damage numbers the Hunt job pane's fold keeps (huntjob.ts damageRates).
import { useEffect, useState } from "react";
import { crawlView } from "../crawl.ts";
import { fmtDuration } from "../format.ts";
import { DPS_MIN_S, DPS_WINDOW_S, RATE_MIN_S, damageRates } from "../huntjob.ts";
import { fmtAgo, intentClock } from "../intent.ts";
import { fmtGp, fmtInt, fmtNum, fmtStamp } from "../jobs.ts";
import type { VizSnapshot } from "../store.ts";
import { Badge, Panel } from "./common.tsx";

const BY_NAME_ROWS = 6;

export function CrawlPanel({ viz }: { viz: VizSnapshot }) {
  const [wallNow, setWallNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const t = setInterval(() => setWallNow(Date.now() / 1000), 1000);
    return () => clearInterval(t);
  }, []);
  const now = intentClock(viz.state, viz.events, wallNow);
  const view = crawlView(viz.agg.crawl, now);
  if (!view || now === null) return null;
  const dps = view.open ? damageRates(viz.agg.hunt, viz.state?.world, now) : null;
  const { average: avg, recent } = view;
  const measuring = `— measuring (needs ${RATE_MIN_S} s)`;

  return (
    <Panel
      title="Crawl"
      className="hunt-job"
      extra={
        view.open ? (
          <span className="mono dim">since {fmtStamp(view.start, true)}</span>
        ) : (
          <span className="mono dim">ended {fmtAgo(now - view.end)}</span>
        )
      }
    >
      <div className="pad">
        <div className="lj-spot">
          {view.open ? <Badge kind="ok">crawling</Badge> : <Badge kind="dim">ended</Badge>}
          <span className="dim">by hand · last kill {fmtAgo(now - view.lastKill)}</span>
        </div>

        {view.open && (
          <>
            <h3>Now</h3>
            <div className="lj-rate" title="Gold looted over the last 5 min, per hour (shorter early in the crawl)">
              {recent ? (
                <>
                  <b className="mono">{fmtInt(recent.gold)}</b>
                  <span>gold/hr</span>
                  <b className="mono">{fmtInt(recent.xp)}</b>
                  <span>XP/hr</span>
                  <span className="dim small">over {fmtDuration(recent.spanS)}</span>
                </>
              ) : (
                <span className="dim">gold/hr {measuring}</span>
              )}
            </div>
            <div
              className="lj-rate"
              title={`Damage numbers over the last ${DPS_WINDOW_S} s, per second. Dealt: on hostile creatures in view (whoever hit them); taken: on us and our pets.`}
            >
              {dps ? (
                <>
                  <b className="mono">{fmtNum(dps.dealt, 1)}</b>
                  <span>dmg/s dealt</span>
                  <b className={dps.taken > 0 ? "mono warn" : "mono"}>{fmtNum(dps.taken, 1)}</b>
                  <span>taken</span>
                  <span className="dim small">last {fmtDuration(dps.spanS)}</span>
                </>
              ) : (
                <span className="dim">dmg/s — measuring (needs {DPS_MIN_S} s)</span>
              )}
            </div>
            <div className="lj-rate" title="Kills over the last 5 min, per hour">
              {recent ? (
                <>
                  <b className="mono">{fmtNum(recent.kills, 0)}</b>
                  <span>kills/hr</span>
                </>
              ) : (
                <span className="dim">kills/hr {measuring}</span>
              )}
            </div>
          </>
        )}

        <h3>This crawl</h3>
        <div className="kv-grid">
          <span>time</span>
          <span className="mono">{fmtDuration(view.spanS)}</span>
          <span>kills</span>
          <span className="mono">
            {view.kills}
            {avg ? <span className="dim"> · {fmtNum(avg.kills, 0)}/hr</span> : null}
          </span>
          <span>gold looted</span>
          <span className="mono">
            {fmtGp(view.gold)}
            {avg ? <span className="dim"> · {fmtInt(avg.gold)}/hr</span> : null}
          </span>
          <span>XP (est.)</span>
          <span className="mono">
            {fmtInt(view.xp)}
            {avg ? <span className="dim"> · {fmtInt(avg.xp)}/hr</span> : null}
          </span>
          <span>gold/kill</span>
          <span className="mono">{view.kills ? fmtInt(view.gold / view.kills) : "—"}</span>
          <span title="Damage numbers on us while the crawl was open">damage taken</span>
          <span className="mono">{fmtInt(view.taken)}</span>
        </div>

        {view.byName.length > 0 && (
          <>
            <h3>Kills</h3>
            <table className="counts">
              <tbody>
                {view.byName.slice(0, BY_NAME_ROWS).map(([name, n]) => (
                  <tr key={name}>
                    <td>{name}</td>
                    <td className="mono num">{n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {view.byName.length > BY_NAME_ROWS && (
              <div className="dim small">+{view.byName.length - BY_NAME_ROWS} more kinds</div>
            )}
          </>
        )}
      </div>
    </Panel>
  );
}
