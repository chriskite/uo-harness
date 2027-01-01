// Left-column Fishing job pane: auto-shown while a fishing runner (`loop_fishing.py`) is active.
import { useEffect, useState } from "react";
import { fmtDuration } from "../format.ts";
import { escapeText, fishingPhase, type FishingPhase } from "../fishingjob.ts";
import type { Tone } from "../jobs.ts";
import type { AgentIntent } from "../types.ts";
import { Badge, Panel } from "./common.tsx";

const PHASE_BADGE: Record<FishingPhase, { label: string; tone: Tone }> = {
  travel: { label: "travelling", tone: "info" },
  launch: { label: "launching", tone: "info" },
  sail: { label: "patrolling", tone: "info" },
  to_spot: { label: "to spot", tone: "info" },
  fish: { label: "fishing", tone: "ok" },
  fight: { label: "fighting", tone: "warn" },
  loot: { label: "looting corpse", tone: "ok" },
  evade: { label: "evading player", tone: "bad" },
  castaway: { label: "escort", tone: "ok" },
  to_dock: { label: "to dock", tone: "info" },
  dock: { label: "shipping crate", tone: "ok" },
  home: { label: "home", tone: "dim" },
};

export function FishingJobPanel({ intent }: { intent: AgentIntent }) {
  const [wallNow, setWallNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const t = setInterval(() => setWallNow(Date.now() / 1000), 1000);
    return () => clearInterval(t);
  }, []);
  const phase = fishingPhase(intent);
  const badge = PHASE_BADGE[phase];
  const tally = intent.tally ?? {};
  const elapsed = intent.started ? Math.max(0, wallNow - intent.started) : null;
  const target = intent.target ? `${intent.target[0]},${intent.target[1]}` : null;

  return (
    <Panel
      title="Fishing job"
      className="fishing-job"
      extra={elapsed !== null ? <span className="mono dim">{fmtDuration(elapsed)}</span> : undefined}
    >
      <div className="pad">
        <div className="lj-spot">
          <Badge kind={badge.tone} title={intent.kind}>
            {badge.label}
          </Badge>
          {intent.spot && <b>{intent.spot}</b>}
          {target && <span className="mono dim">{target}</span>}
        </div>
        <div className="small dim" style={{ marginTop: 4 }}>
          {intent.text}
        </div>
        {intent.ai?.helm?.cmd && (
          <div className="small" style={{ marginTop: 4 }} title="the pilot's steering command">
            helm <span className="mono">{intent.ai.helm.cmd}</span>
          </div>
        )}
        {intent.ai?.escape && (
          <div className="small" style={{ marginTop: 4 }} title="the way out from a player ship">
            {escapeText(intent.ai.escape)}
          </div>
        )}
        <div className="kv-grid" style={{ marginTop: 8 }}>
          <span>special nets</span>
          <span className="mono">{tally.special_nets ?? 0}</span>
          <span>spots fished</span>
          <span className="mono">{tally.spots ?? 0}</span>
          <span>sea serpents</span>
          <span className="mono">
            {tally.serpents ?? 0}
            {tally.kills ? ` (${tally.kills} kills)` : ""}
          </span>
          <span>shipping crates</span>
          <span className="mono">{tally.crates ?? 0}</span>
          <span>castaways</span>
          <span className="mono">{tally.castaways ?? 0}</span>
          <span>evasions / repairs</span>
          <span className="mono">
            {tally.evasions ?? 0} / {tally.repairs ?? 0}
          </span>
        </div>
      </div>
    </Panel>
  );
}
