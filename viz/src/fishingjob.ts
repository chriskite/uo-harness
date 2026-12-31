// Left-column Fishing job panel helpers (docs/FISHING_LOOP.md).
import type { AgentIntent } from "./types.ts";

export const FISHING_ENDED: Record<string, true> = { done: true, break_due: true, stopped: true };

/** The current intent when it belongs to an active fishing run, else null. */
export function runningFishing(intent: AgentIntent | null | undefined): AgentIntent | null {
  return intent?.loop === "fishing" && !FISHING_ENDED[intent.kind ?? ""] ? intent : null;
}

export type FishingPhase = "launch" | "sail" | "to_spot" | "fish" | "fight" | "evade" | "castaway" | "to_dock" | "dock" | "home";

const PHASE_MAP: Record<string, FishingPhase> = {
  launch: "launch",
  sail: "sail",
  to_spot: "to_spot",
  fish: "fish",
  fight: "fight",
  loot: "fish",
  evade: "evade",
  castaway: "castaway",
  to_dock: "to_dock",
  dock: "dock",
  home: "home",
};

export function fishingPhase(intent: AgentIntent): FishingPhase {
  return PHASE_MAP[intent.kind ?? ""] ?? "sail";
}
