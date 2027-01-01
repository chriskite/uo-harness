"""What the ocean runner does next, decided by what it earns (docs/FISHING_AI.md §2, §6 Phase 5).

Everything is gold a second. A choice is worth what it brings in less what its time earns otherwise (RATE), and what it puts
at risk or makes safe. Pure functions: loop_ocean.py feeds them what it sees and carries out what they say.

Prices (Outlands Discord trade posts, 2026): special nets 7.5-10k each, doubloons 0.85, crew contracts and ship upgrades
100-800k for good ones, most far less. Only their proportions steer anything.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

NET_GP = 8_000.0
DOUBLOON_GP = 0.85
CASTAWAY_GP = 20_000.0          # a delivered one's contract or upgrade, [INFERENCE]: the good ones sell for 5-40 times this
CRATE_GP = 250.0                # a Shipping Crate costs (docs/BOATING.md)
NET_PER_THROW = 0.068           # special nets a throw at a Fishing Spot brings (the simulator's yardstick: 19 an hour, 280 throws)
GOLD_PER_THROW = 68.0
THROWS_PER_S = 270 / 3600.0     # what an hour at sea comes to, sailing and fights and docks in it (the same yardstick)
LOSS_PER_S = 1.0 / 36_000.0     # the ship lost once in 10 h at sea, [INFERENCE]: no player ship attacked in 7 h of captures
LOSS_SEEN_PER_S = 1.0 / 1_500.0  # and with a player ship that came after us in the last WARY_S: most such hunts sink us
WARY_S = 900.0
TOUR_MAX = 8
SPOT_THROWS, THROW_S = 10, 7.2   # a fresh spot's throws, and the seconds each takes with its share of the fights and the loot
KEEP = 1.2                      # another tour has to be this much better before the spot we are bound for is given up


@dataclass(frozen=True)
class Stop:
    key: object
    value: float                # gold it brings
    service_s: float            # seconds spent there


THROW_GP = NET_PER_THROW * NET_GP + GOLD_PER_THROW * (1 + DOUBLOON_GP)
# What a second at sea earns on average. Never what this voyage has earned so far: after a lucky hour every spot would seem
# not worth its time.
RATE = THROWS_PER_S * THROW_GP


def spot_stop(key, throws_left: int, throw_s: float) -> Stop:
    return Stop(key, throws_left * THROW_GP, throws_left * throw_s)


def tour(stops: list[Stop], first_s: list[float], between_s, *, rate: float = RATE, bound_for=None) -> list[int]:
    """Which of at most TOUR_MAX `stops` to visit and in what order: the order with the most gold over what its time earns
    otherwise. `first_s[i]`: seconds from here to stop i (inf: no way); `between_s[i][j]`: from i to j. A stop that isn't worth
    its time is left out. `bound_for`: the key of the stop we are on the way to, kept unless another tour is KEEP as good."""
    n = len(stops)
    assert n <= TOUR_MAX
    if n == 0:
        return []
    net = [s.value - rate * s.service_s for s in stops]
    full = 1 << n
    best = [[-math.inf] * n for _ in range(full)]
    prev = [[-1] * n for _ in range(full)]
    for i in range(n):
        if first_s[i] < math.inf:
            best[1 << i][i] = net[i] - rate * first_s[i]
    for mask in range(1, full):
        for i in range(n):
            g = best[mask][i]
            if g == -math.inf:
                continue
            for j in range(n):
                if mask >> j & 1 or between_s[i][j] == math.inf:
                    continue
                v = g + net[j] - rate * between_s[i][j]
                if v > best[mask | 1 << j][j]:
                    best[mask | 1 << j][j], prev[mask | 1 << j][j] = v, i

    def order(mask: int, i: int) -> list[int]:
        out = []
        while i >= 0:
            out.append(i)
            mask, i = mask & ~(1 << i), prev[mask][i]
        return out[::-1]

    # the best tour, and the best of those that go on to where we are bound
    top, kept = (0.0, None), (-math.inf, None)
    held = next((i for i, s in enumerate(stops) if s.key == bound_for), None) if bound_for is not None else None
    for mask in range(1, full):
        for i in range(n):
            v = best[mask][i]
            if v > top[0]:
                top = v, (mask, i)
            if held is not None and v > kept[0] and order(mask, i)[0] == held:
                kept = v, (mask, i)
    if kept[1] is not None and kept[0] > 0 and top[0] <= KEEP * kept[0]:
        top = kept
    return order(*top[1]) if top[1] is not None else []


def hold_gp(nets: int, gold: int, doubloons: int, castaways: int) -> float:
    return nets * NET_GP + gold + doubloons * DOUBLOON_GP + castaways * CASTAWAY_GP


def bank_at(detour_s: float, loss_per_s: float, rate: float = RATE) -> float:
    """The gold aboard from which a detour to a dock pays. Going every T seconds costs (crate + rate x detour) / T, and what
    lies aboard between, half of it on average, is at risk: V x loss / 2. The best V is where the two are even."""
    return math.sqrt(2.0 * rate * (CRATE_GP + rate * detour_s) / loss_per_s)
