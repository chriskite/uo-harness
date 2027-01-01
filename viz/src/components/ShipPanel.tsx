import { DIR_NAMES } from "../format.ts";
import {
  DOCKMASTER_COLORS,
  OCEAN_WRAP_THRESHOLD,
  SKILL_PARTS,
  SPYGLASS_COLORS,
  compassBearing,
  matchTracks,
  oceanDistance,
  skillBar,
  trackChips,
  type Dockmaster,
  type ShipHud,
} from "../boating.ts";
import type { FisherState, OceanBelief, Tile } from "../types.ts";
import { Badge, Bar, Panel } from "./common.tsx";

function barColor(pct: number, base: string): string {
  if (pct < 40) return "#ef4444";
  if (pct < 75) return "#f59e0b";
  return base;
}

/** The spot skill as a bar of its parts against the skill at which small fish stop; nothing while no part is known. */
function SpotSkill({ fisher }: { fisher: FisherState }) {
  const bar = skillBar(fisher);
  if (!bar) return null;
  return (
    <div className="ship-skill">
      <div className="ship-subhead ship-spy-head">
        <span>
          Spot skill{" "}
          {fisher.aspect_full && (
            <Badge kind="warn" title="the Harvest tier is at its xp cap: it earns nothing until it is upgraded">
              Harvest tier full
            </Badge>
          )}
        </span>
        <span className="mono" title={`plain / with Mariner's Fortune${fisher.fortune ? " (running now)" : ""}; small fish stop at ${fisher.target}`}>
          <span className={fisher.fortune ? "dim" : ""}>{fisher.skill ?? "?"}</span>
          <span className="dim"> / </span>
          <span className={fisher.fortune ? "" : "dim"}>{fisher.with_fortune ?? "?"}</span>
        </span>
      </div>
      <div className="ship-skill-track">
        {bar.segments.map((s) => (
          <span
            key={s.part}
            className={s.old ? "ship-skill-seg old" : "ship-skill-seg"}
            style={{ width: `${s.pct}%`, background: SKILL_PARTS[s.part].color }}
            title={s.title}
          />
        ))}
        {bar.targetPct < 100 && <span className="ship-skill-target" style={{ left: `${bar.targetPct}%` }} title={`target ${fisher.target}`} />}
      </div>
      {bar.unknown.length > 0 && (
        <div className="ship-skill-unknown dim">
          {bar.unknown.map((p) => (
            <span key={p} title={`not seen yet: ${SKILL_PARTS[p].where}`}>
              {SKILL_PARTS[p].label} ?
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function ShipPanel({
  hud,
  truth,
  belief,
  fisher,
  trackedDock,
  onClearDock,
  alarmOn = true,
  onToggleAlarm,
  onTestAlarm,
}: {
  hud: ShipHud;
  truth: Tile | null;
  /** The ocean belief (/api/ocean/belief): chips on the Spyglass rows. Null: plain rows. */
  belief: OceanBelief | null;
  /** The character's spot skill (same route). Null: no row. */
  fisher: FisherState | null;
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
  const tracks = spy && belief ? matchTracks(spy.hits, belief.tracks) : [];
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
              {alarmOn ? "bell on" : "bell off"}
            </button>
          )}
          {onTestAlarm && (
            <button
              type="button"
              className="ship-alarm-btn"
              title="Test the urgent 3-strike ship's bell alarm"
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

      {fisher && <SpotSkill fisher={fisher} />}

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
                const track = tracks[i];
                return (
                  <li key={`${h.name}-${h.distance}-${i}`} className={`ship-radar-row kind-${h.kind}`}>
                    <span className="ship-radar-dot" style={{ background: col.stroke }} />
                    <span className="ship-radar-name" style={{ color: col.text }} title={h.name}>
                      {h.kind === "player_unknown" || h.kind === "player_infamous" ? `${col.tag}: ` : ""}
                      {h.name}
                    </span>
                    {track &&
                      trackChips(track).map((c) => (
                        <span key={c.kind} className={`ship-chip ship-chip-${c.kind}`} title={c.title}>
                          {c.text}
                        </span>
                      ))}
                    <span className="mono dim ship-radar-dist">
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
