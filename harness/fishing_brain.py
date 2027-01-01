"""What the ocean runner does next, decided by what it earns (docs/FISHING_AI.md §2, §6 Phase 5).

Everything is gold a second. A choice is worth what it brings in less what its time earns otherwise (RATE), and what it puts
at risk or makes safe. Pure functions: loop_ocean.py feeds them what it sees and carries out what they say.

Prices (Outlands Discord trade posts, 2026): special nets 7.5-10k each, crew contracts and ship upgrades
100-800k for good ones, most far less. Only their proportions steer anything.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

NET_GP = 8_000.0
DOUBLOON_GP = 0.91              # the lowest offer to buy them, user 2027-01-01
CASTAWAY_GP = 20_000.0          # a delivered one's contract or upgrade, [INFERENCE]: the good ones sell for 5-40 times this
CRATE_GP = 250.0                # a Shipping Crate costs (docs/BOATING.md)
NET_PER_THROW = 0.068           # special nets a throw at a Fishing Spot brings (the simulator's yardstick: 21 an hour, 315 throws)
GOLD_PER_THROW = 68.0
THROWS_PER_S = 315 / 3600.0     # what an hour at sea comes to, sailing and fights and docks in it (the same yardstick)
LOSS_PER_S = 1.0 / 36_000.0     # the ship lost once in 10 h at sea, [INFERENCE]: no player ship attacked in 7 h of captures
LOSS_SEEN_PER_S = 1.0 / 10_000.0  # and in the WARY_S after one came our way: about a third of the time at sea is that, and
WARY_S = 900.0                  # nearly all of the risk has to lie in it
CASTAWAY_WAIT_GP_S = 5.0        # what each second costs a castaway aboard, [INFERENCE]: the voyage may end first (20k in an
                                # hour), and with two aboard the next is left at his spot
TOUR_MAX = 8
SPOT_THROWS, THROW_S = 10, 6.1   # a fresh spot's throws, and the seconds each takes with its share of the fights and the loot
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
    top = _best_order(net, first_s, between_s, rate)
    held = next((i for i, s in enumerate(stops) if s.key == bound_for), None) if bound_for is not None else None
    if held is not None and top[1][:1] != [held]:
        kept = _best_order(net, [f if i == held else math.inf for i, f in enumerate(first_s)], between_s, rate)
        if kept[0] > 0 and top[0] <= KEEP * kept[0]:
            top = kept
    return top[1]


def _best_order(net: list[float], first_s, between_s, rate: float) -> tuple[float, list[int]]:
    """(its worth, the order) of the best tour, by every set of stops and the last of them; (0, []): none is worth it."""
    n = len(net)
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

    worth, mask, i = max((best[mask][i], mask, i) for mask in range(1, full) for i in range(n))
    if worth <= 0:
        return 0.0, []
    out = []
    while i >= 0:
        out.append(i)
        mask, i = mask & ~(1 << i), prev[mask][i]
    return worth, out[::-1]


def wait_gp_s(aboard_gp: float, loss_per_s: float, castaways: int) -> float:
    """What a second costs on the way to a dock or a castaway's town: what it earns otherwise, the risk to what is aboard,
    and the castaways."""
    return RATE + aboard_gp * loss_per_s + castaways * CASTAWAY_WAIT_GP_S


# What one Ship Repair Kit mends, in points of 100 (docs/NOTES.md), and where a player ship may board us (know 11885)
REPAIRS = {"hull": 11.2, "sails": 31.2, "guns": 22.0}
REPAIR_S = 11.0                 # from its button till it is mended
BOARD_AT = 33.0
REPAIR_SPARE_S = 15.0
FALL0, FALL0_S = 0.7, 10.0      # points a second, as the NPC ship of 2026-12-31 took them off us, for so long before a hit is seen


def fall_rate(falls: float, seconds: float) -> float:
    """Points a second a gauge falls, that lost `falls` in `seconds` under fire."""
    return (falls + FALL0 * FALL0_S) / (seconds + FALL0_S)


def repair_first(left: dict[str, float], falls: dict[str, float], need_s: float) -> str | None:
    """Which of hull, sails and guns the one repair of a chase goes to. `left`: percent; `falls`: points a second; `need_s`:
    till we are safe. Hull if it won't last till then; else Sails or Guns, whichever is sooner where she can board us (Sails
    when both are as soon: they are our speed too). Not one that would be nearly full by the time it is mended. None: nothing
    presses."""
    used = {p: 100.0 - left[p] + falls[p] * REPAIR_S >= 0.7 * REPAIRS[p] for p in REPAIRS}
    if used["hull"] and left["hull"] / falls["hull"] < need_s + REPAIR_SPARE_S:
        return "hull"
    soon = {p: max(0.0, left[p] - BOARD_AT) / falls[p] for p in ("sails", "guns") if used[p]}
    return min(soon, key=soon.__getitem__) if soon else None


def hold_gp(nets: int, gold: int, doubloons: int, castaways: int) -> float:
    return nets * NET_GP + gold + doubloons * DOUBLOON_GP + castaways * CASTAWAY_GP


def bank_at(detour_s: float, loss_per_s: float, left_s: float = math.inf) -> float:
    """The gold aboard from which a detour to a dock pays. Going every T seconds costs (crate + rate x detour) / T, and what
    lies aboard between, half of it on average, is at risk: V x loss / 2. The best V is where the two are even. `left_s`:
    the voyage ends at a dock that soon anyway, and the risk till then has to be worth the detour."""
    cost = CRATE_GP + RATE * detour_s
    return max(math.sqrt(2.0 * RATE * cost / loss_per_s), cost / (loss_per_s * left_s) if left_s > 0 else math.inf)
