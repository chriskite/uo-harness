// Left-column Fishing job panel helpers (docs/FISHING_LOOP.md).
import type { AgentIntent, FishingAi } from "./types.ts";

export const FISHING_ENDED: Record<string, true> = { done: true, break_due: true, stopped: true };

/** The current intent when it belongs to an active fishing run, else null. */
export function runningFishing(intent: AgentIntent | null | undefined): AgentIntent | null {
  return intent?.loop === "fishing" && !FISHING_ENDED[intent.kind ?? ""] ? intent : null;
}

export type FishingPhase =
  | "travel"
  | "launch"
  | "sail"
  | "to_spot"
  | "fish"
  | "fight"
  | "loot"
  | "evade"
  | "castaway"
  | "to_dock"
  | "dock"
  | "home";

/** Every intent `kind` harness/loop_fishing.py passes to `_set_intent` while a run is on (its "done" and
 *  "stopped" end the run: FISHING_ENDED). */
const PHASE_MAP: Record<string, FishingPhase> = {
  travel: "travel",
  launch: "launch",
  sail: "sail",
  to_spot: "to_spot",
  fish: "fish",
  fight: "fight",
  loot_corpse: "loot",
  evade: "evade",
  castaway: "castaway",
  to_dock: "to_dock",
  dock: "dock",
  home: "home",
};

export function fishingPhase(intent: AgentIntent): FishingPhase {
  return PHASE_MAP[intent.kind ?? ""] ?? "sail";
}

/** The flight from a player ship in a sentence: what it gains and what it costs. */
export function escapeText(e: NonNullable<FishingAi["escape"]>): string {
  if (e.kind === "open") return `away over open water, out of her guns for ${e.lasts_s >= 240 ? "good" : `${e.lasts_s} s`}`;
  const risk = e.fire_s > 0 ? `${e.fire_s} s of it in reach of her guns` : `${e.margin_s} s ahead of her guns`;
  return `running for ${e.dock ?? "a dock"}: ${e.eta_s} s, ${risk}`;
}

/** Green: a dock reached ahead of her guns; red: caught on the way there; amber: open water. */
export function escapeColor(e: NonNullable<FishingAi["escape"]>): string {
  return e.kind === "open" ? "#fbbf24" : e.fire_s > 0 ? "#f87171" : "#4ade80";
}

/** What stands beside the end of the way out on the map. */
export function escapeLabel(e: NonNullable<FishingAi["escape"]>): string {
  if (e.kind === "open") return e.lasts_s >= 240 ? "open water" : `open water, ${e.lasts_s} s`;
  return `${e.dock ?? "dock"} ${e.fire_s > 0 ? `${e.fire_s} s under fire` : `+${e.margin_s} s`}`;
}

export interface Meter {
  label: string;
  text: string;
  title: string;
  /** 0-1: how full the bar is. */
  share: number;
}

const kGold = (gp: number) => (gp >= 1000 ? `${Math.round(gp / 1000)}k` : String(Math.round(gp)));

/** What is aboard, as a share of what makes a dock worth the way; null before it was weighed. */
export function bankMeter(ai: FishingAi | undefined): Meter | null {
  const b = ai?.bank;
  if (b?.aboard === undefined || !b.at) return null;
  return {
    label: "aboard",
    text: `${kGold(b.aboard)} / ${kGold(b.at)}`,
    title: `gold's worth in the pack and the Hold; from ${kGold(b.at)} on the nearest dock, ${b.dock_s} s away, is worth the way`,
    share: Math.min(1, b.aboard / b.at),
  };
}

/** Pending Salvage (crew contracts & ship upgrades), against the salvage needed for a guarded Touch-and-Go to pay. */
export function salvageMeter(ai: FishingAi | undefined): Meter | null {
  const b = ai?.bank;
  if (!b?.salvage || b.salvage <= 0 || !b.tng_at) return null;
  const aboard = b.aboard ?? 0;
  const wantCrate = b.at != null && aboard >= b.at;
  const need = Math.max(b.tng_at - aboard, wantCrate ? (b.salv_inc_at ?? 0) : 0);
  const goal = Math.max(need, b.salvage);
  const parts: string[] = [];
  if (b.contracts) parts.push(`${b.contracts} contract${b.contracts === 1 ? "" : "s"}`);
  if (b.upgrades) parts.push(`${b.upgrades} upgrade${b.upgrades === 1 ? "" : "s"}`);
  const detail = parts.length > 0 ? ` (${parts.join(", ")})` : "";
  const ready = b.mode === "tng" || need <= 0 || b.salvage >= need;
  return {
    label: "salvage",
    text: need > 0 ? `${kGold(b.salvage)} / ${kGold(need)}` : `${kGold(b.salvage)} tng`,
    title: `pending salvage${detail}, locked in only by Dock Ship; Touch-and-Go at guarded dock (${b.tng_dock_s ?? "?"} s away) pays at ${kGold(b.tng_at)} total`,
    share: ready ? 1 : Math.min(1, b.salvage / goal),
  };
}

/** The best Fishing Spots weighed, in gold a second with the way there, the one it goes to first marked. */
export function spotMeters(ai: FishingAi | undefined): (Meter & { next: boolean })[] {
  const options = ai?.options ?? [];
  const top = Math.max(1, ...options.map((o) => o.gp_s));
  const next = ai?.tour?.[0];
  return options.map((o) => ({
    label: `${o.at[0]},${o.at[1]}`,
    text: `${Math.round(o.gp_s)}/s`,
    title: `gold a second, sailing there and fishing it out (an average second earns ${Math.round(ai?.rate ?? 0)})`,
    share: o.gp_s / top,
    next: next !== undefined && next[0] === o.at[0] && next[1] === o.at[1],
  }));
}
