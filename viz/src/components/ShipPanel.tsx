import { DIR_NAMES } from "../format.ts";
import {
  DOCKMASTER_COLORS,
  OCEAN_WRAP_THRESHOLD,
  SPYGLASS_COLORS,
  compassBearing,
  oceanDistance,
  type Dockmaster,
  type ShipHud,
} from "../boating.ts";
import type { Tile } from "../types.ts";
import { Badge, Bar, Panel } from "./common.tsx";

function barColor(pct: number, base: string): string {
  if (pct < 40) return "#ef4444";
  if (pct < 75) return "#f59e0b";
  return base;
}

export function ShipPanel({
  hud,
  truth,
  trackedDock,
  onClearDock,
  alarmOn = true,
  onToggleAlarm,
  onTestAlarm,
}: {
  hud: ShipHud;
  truth: Tile | null;
  trackedDock?: Dockmaster | null;
  onClearDock?: () => void;
  alarmOn?: boolean;
  onToggleAlarm?: () => void;
  onTestAlarm?: () => void;
}) {
  const facing = hud.facing !== null ? DIR_NAMES[hud.facing] : null;
  const speedText =
    hud.speedTps !== null && hud.speedTps > 0.1
      ? `${hud.speedTps.toFixed(1)}/s${hud.movingDir !== null ? " " + DIR_NAMES[hud.movingDir] : ""}`
      : "stopped";

  const spy = hud.spyglass;
  const trackDist = hud.tracking && truth ? oceanDistance(truth, [hud.tracking.x, hud.tracking.y]) : null;
  const dockDist = trackedDock && truth ? oceanDistance(truth, [trackedDock.x, trackedDock.y]) : null;
  const dockDir = trackedDock && truth ? compassBearing(truth, [trackedDock.x, trackedDock.y]) : null;
  const playerHits = spy?.hits.filter((h) => h.kind === "player_unknown" || h.kind === "player_infamous") ?? [];

  return (
    <Panel
      title={
        <>
          {hud.name}
          {facing && <span className="mono dim"> · {facing}</span>}
        </>
      }
      extra={
        <span className="ship-head-badges">
          <Badge kind={hud.speedTps && hud.speedTps > 0.1 ? "ok" : "dim"}>{speedText}</Badge>
          {playerHits.length > 0 && <Badge kind="warn">{playerHits.length} player</Badge>}
          {onToggleAlarm && (
            <button
              type="button"
              className={`ship-alarm-btn${alarmOn ? " on" : ""}`}
              title={
                alarmOn
                  ? "Nautical player-ship alarm ON (browser audio; click to mute)"
                  : "Nautical player-ship alarm muted in browser (click to enable)"
              }
              onClick={onToggleAlarm}
            >
              {alarmOn ? "horn on" : "horn off"}
            </button>
          )}
          {onTestAlarm && (
            <button
              type="button"
              className="ship-alarm-btn"
              title="Test the nautical ship's bell + foghorn alarm"
              onClick={onTestAlarm}
            >
              test
            </button>
          )}
        </span>
      }
      className="ship-panel"
    >
      {hud.hull && (
        <Bar label="Hull" value={hud.hull.cur} max={hud.hull.max} color={barColor(hud.hull.pct, "#22c55e")} />
      )}
      {hud.sails && (
        <Bar label="Sails" value={hud.sails.cur} max={hud.sails.max} color={barColor(hud.sails.pct, "#38bdf8")} />
      )}
      {hud.guns && (
        <Bar label="Guns" value={hud.guns.cur} max={hud.guns.max} color={barColor(hud.guns.pct, "#a78bfa")} />
      )}

      <div className="inline-kv ship-meta">
        {hud.repairStatus && (
          <span>
            <span className="dim">repair</span>{" "}
            <strong className={hud.repairStatus === "Ready" ? "ship-ready" : "ship-cd"}>{hud.repairStatus}</strong>
          </span>
        )}
        {hud.targetingMode && (
          <span>
            <span className="dim">target</span> <strong>{hud.targetingMode}</strong>
          </span>
        )}
        {hud.hold && (
          <span>
            <span className="dim">hold</span>{" "}
            <strong>
              {hud.hold.itemCount !== undefined && hud.hold.itemCap !== undefined
                ? `${hud.hold.itemCount}/${hud.hold.itemCap}`
                : `${hud.hold.loadedItems} items`}
            </strong>
          </span>
        )}
      </div>

      {hud.hold && (hud.hold.doubloons > 0 || hud.hold.gold > 0 || hud.hold.fishCount > 0) && (
        <div className="inline-kv ship-hold-loot">
          {hud.hold.doubloons > 0 && (
            <span>
              <span className="dim">doubloons</span> <strong>{hud.hold.doubloons.toLocaleString()}</strong>
            </span>
          )}
          {hud.hold.gold > 0 && (
            <span>
              <span className="dim">gold</span> <strong>{hud.hold.gold.toLocaleString()}</strong>
            </span>
          )}
          {hud.hold.fishCount > 0 && (
            <span>
              <span className="dim">fish</span> <strong>{hud.hold.fishCount}</strong>
            </span>
          )}
        </div>
      )}

      {hud.castaway && (
        <div className="ship-castaway">
          <Badge kind="ok">escort</Badge>
          <span>
            {hud.castaway.name}
            {hud.castaway.town ? ` → ${hud.castaway.town}` : ""}
          </span>
        </div>
      )}

      {hud.crew.length > 0 && (
        <div className="ship-crew">
          <div className="ship-subhead">Crew ({hud.crew.length})</div>
          <div className="ship-crew-list">
            {hud.crew.map((c) => {
              const pct = c.hp !== null && c.hpMax ? Math.round((c.hp / c.hpMax) * 100) : null;
              return (
                <span key={c.name} className="ship-crew-chip">
                  <span>{c.name}</span>
                  {pct !== null && (
                    <span className="mono dim" style={{ color: pct < 60 ? "#f87171" : undefined }}>
                      {pct}%
                    </span>
                  )}
                </span>
              );
            })}
          </div>
        </div>
      )}

      {hud.tracking && (
        <div className="ship-tracking">
          <div className="ship-subhead">Tracking</div>
          <div className="ship-track-row">
            <span className="ship-track-label">{hud.tracking.text}</span>
            <span className="mono dim">
              {hud.tracking.x},{hud.tracking.y}
              {trackDist
                ? ` · ${trackDist.tiles}t${trackDist.wrapped || (truth && Math.abs(hud.tracking.x - truth[0]) > OCEAN_WRAP_THRESHOLD) ? " (wrap)" : ""}`
                : ""}
            </span>
          </div>
        </div>
      )}

      {trackedDock && (
        <div className="ship-tracking ship-dock-track">
          <div className="ship-subhead ship-spy-head">
            <span>
              Dockmaster{" "}
              <span
                className="ship-dock-kind"
                style={{ color: DOCKMASTER_COLORS[trackedDock.kind].text }}
              >
                {DOCKMASTER_COLORS[trackedDock.kind].tag}
              </span>
            </span>
            {onClearDock && (
              <button
                type="button"
                className="ship-dock-clear"
                title="clear dockmaster tracking line"
                onClick={onClearDock}
              >
                × clear
              </button>
            )}
          </div>
          <div className="ship-track-row">
            <span className="ship-track-label" style={{ color: DOCKMASTER_COLORS[trackedDock.kind].text }}>
              {trackedDock.name}
            </span>
            <span className="mono dim">
              {trackedDock.x},{trackedDock.y}
              {dockDist
                ? ` · ${dockDist.tiles}t${dockDir ? " " + dockDir : ""}${dockDist.wrapped ? " (wrap)" : ""}`
                : ""}
            </span>
          </div>
        </div>
      )}

      {spy && (
        <div className="ship-spyglass">
          <div className="ship-subhead ship-spy-head">
            <span>
              Spyglass{" "}
              <Badge kind={spy.continuous ? "ok" : "dim"}>{spy.continuous ? "continuous" : "manual"}</Badge>
            </span>
            <span className="mono dim">
              {spy.playerRadius !== null ? `P:${spy.playerRadius}` : ""}
              {spy.otherRadius !== null ? ` O:${spy.otherRadius}` : ""}
              {spy.ageS !== null ? ` · ${Math.round(spy.ageS)}s` : ""}
            </span>
          </div>
          {spy.hits.length === 0 ? (
            <div className="dim ship-empty">no contacts in range</div>
          ) : (
            <ul className={`ship-radar-list${spy.stale ? " stale" : ""}`}>
              {spy.hits.map((h, i) => {
                const col = SPYGLASS_COLORS[h.kind];
                return (
                  <li key={`${h.name}-${h.distance}-${i}`} className={`ship-radar-row kind-${h.kind}`}>
                    <span className="ship-radar-dot" style={{ background: col.stroke }} />
                    <span className="ship-radar-name" style={{ color: col.text }}>
                      {h.kind === "player_unknown" || h.kind === "player_infamous" ? `${col.tag}: ` : ""}
                      {h.name}
                    </span>
                    <span className="mono dim">
                      {h.distance}t {h.dirShort}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
