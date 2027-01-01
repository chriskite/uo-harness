// Left-column Fishing job panel helpers (docs/FISHING_LOOP.md).
import type { AgentIntent } from "./types.ts";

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
