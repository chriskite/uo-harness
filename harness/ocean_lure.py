"""Drawing a hostile NPC ship off a Fishing Spot it lies on (docs/FISHING_AI.md §2 policy 2, layer C).

NPC ships lie still until a ship comes within 24 tiles, then come at it and follow it up to 28 tiles; their guns reach 21
(docs/NOTES.md). So: come to the edge of its sight on the side away from the spot, keep just out of its guns and back off
as it comes, until a side of the spot is out of its reach; then run out of its sight and go round to that side.

    round -> graze -> draw -> shake -> done            (any of them -> off, with the reason in `why`)

`Lure.step` says where the ship should go this tick, or to lie still; the runner steers and, when `done`, fishes.
Untested at sea: no capture shows an NPC ship drawn off a spot on purpose, so the runner does it only when asked to.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ocean_nav import ocean_cheb, wrap_dx

SIGHT_R, LEASH_R, GUN_R = 24, 28, 21
ROUND_R = 28.0                    # where it goes in from, out of sight
GRAZE_R = 20.0                    # what the ship steers for to be seen: it stops as soon as it is, and steering for the
                                  # edge itself it lay down a tile short of that and was never seen
HOLD_FAR = 24.0                   # the gap it keeps while it draws the other off: seen, and out of its guns
NO_CHASE_S = 4.0                  # seen, and not come a tile nearer for this long: it lies at anchor
DRAW_MAX_S, LURE_MAX_S = 30.0, 75.0
SLOWER_TPS = 0.7                  # it has to be this much slower than we are, in tiles a second: one as fast catches us
HULL_LEAST = 0.85
CLEAR_R = 30.0
BACK_TILES = 40.0


@dataclass
class Order:
    """What the ship does now: sail to `to`, or lie still (None)."""
    to: tuple[float, float] | None
    why: str
    routed: bool = False            # by a route that keeps clear of it, not straight there


class Lure:
    def __init__(self, spot: tuple[float, float], foe: tuple[float, float], now: float):
        self.spot, self.stage, self.why, self.t0, self.stage_t = spot, "round", "", now, now
        self.foe0 = self.foe = (float(foe[0]), float(foe[1]))
        dx, dy = wrap_dx(spot[0], foe[0]), foe[1] - spot[1]
        n = math.hypot(dx, dy)
        # away from the spot, through the ship; one that lies on its very middle is drawn east
        self.away = (dx / n, dy / n) if n >= 1.0 else (1.0, 0.0)
        self._near_t, self._near_d = None, math.inf
        self.track: list[tuple[float, float]] = []          # for the map: where the ship has lain so far

    @staticmethod
    def fits(spot, foe, others, *, hull: float, our_tps: float, its_tps: float) -> str | None:
        """Why not to try it, or None. `others`: the other hostile ships."""
        if hull < HULL_LEAST:
            return "the hull is not sound enough"
        if our_tps - its_tps < SLOWER_TPS:
            return "it is not slower than we are"
        if any(ocean_cheb(foe, o) <= 2 * LEASH_R or ocean_cheb(spot, o) <= 2 * LEASH_R for o in others):
            return "another ship is near"
        return None

    def _go(self, stage: str, now: float):
        self.stage, self.stage_t = stage, now

    def off(self, why: str) -> Order:
        self.stage, self.why = "off", why
        return Order(None, why)

    def step(self, pos, foe, now: float, *, far_side_clear: bool, hull: float) -> Order:
        """`foe`: where the ship is now. `far_side_clear`: some side of the spot is out of its reach."""
        self.foe = (float(foe[0]), float(foe[1]))
        if not self.track or ocean_cheb(self.track[-1], self.foe) >= 2:
            self.track.append(self.foe)
        if hull < HULL_LEAST - 0.1:
            return self.off("hull lost to it")
        if now - self.t0 > LURE_MAX_S:
            return self.off("it takes too long")
        d = ocean_cheb(pos, foe)
        ux, uy = self.away
        if self.stage == "round":
            if self._beyond(pos, foe) and d <= ROUND_R + 2:
                self._go("graze", now)
            else:
                k = ROUND_R / max(abs(ux), abs(uy))
                return Order((foe[0] + ux * k, foe[1] + uy * k), "round to the side away from the spot", routed=True)
        if self.stage == "graze":
            # a place at the edge of its sight
            k = GRAZE_R / max(abs(ux), abs(uy))
            to = foe[0] + ux * k, foe[1] + uy * k
            if d <= SIGHT_R and self._beyond(pos, foe):
                if self._near_t is None:
                    self._near_t, self._near_d = now, d
                if d < self._near_d - 0.5 or ocean_cheb(foe, self.foe0) >= 1:
                    self._go("draw", now)
                elif now - self._near_t >= NO_CHASE_S:
                    return self.off("it does not come after us")
                else:
                    return Order(None, "waiting for it to come")
            else:
                return Order(to, "to the edge of its sight")
        if self.stage == "draw":
            if far_side_clear:
                self._go("shake", now)
            elif now - self.stage_t > DRAW_MAX_S:
                return self.off("it does not leave the spot")
            elif d > LEASH_R:
                return self.off("it let go of us")
            elif d >= HOLD_FAR:
                return Order(None, "letting it come")
            else:
                return Order((pos[0] + ux * BACK_TILES, pos[1] + uy * BACK_TILES), "drawing it off")
        if self.stage == "shake":
            if d >= CLEAR_R:
                self._go("done", now)
                return Order(None, "drawn off")
            return Order((pos[0] + ux * BACK_TILES, pos[1] + uy * BACK_TILES), "out of its sight")
        return Order(None, self.why)

    def _beyond(self, pos, foe) -> bool:
        """We lie on the side of it that is away from the spot."""
        dx, dy = wrap_dx(foe[0], pos[0]), pos[1] - foe[1]
        return dx * self.away[0] + dy * self.away[1] > 0.5 * math.hypot(dx, dy)
