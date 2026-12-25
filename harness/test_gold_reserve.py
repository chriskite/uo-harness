"""HuntLoop.return_reason under --gold-reserve: the marginal value theorem's leave once the gold stays on the corpses
(docs/HUNT_LOOP.md "Gold kept off the pack for items").

Run:  python harness/test_gold_reserve.py
"""
import os
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import loop_hunt  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def reason(carried_now, cut_ago_s, cut_total, cycle_ago_s=600.0, cycle_total=0, visit_ago_s=300.0, floor=30000):
    """return_reason with `carried_now` gp in the pack, the gold stopped `cut_ago_s` ago at `cut_total` carried, the
    recall in `cycle_ago_s` ago with `cycle_total`, the hunt level reached `visit_ago_s` ago with `floor` carried."""
    now = time.monotonic()
    h = object.__new__(loop_hunt.HuntLoop)
    h.args = SimpleNamespace(leave_recall=0x444AB1F3, return_at="auto", xp_farm=False, winterlands=None)
    h.gold_no_room = None
    h.prices = {}
    h.loot_bags = lambda st: ()
    h.return_model = {"v_star": 50000, "r": 3000, "h": 0.02, "trip_min": 4.1,
                      "trip": {"out": 1.0, "dropoff": 0.1, "in": 3.0}}
    h.visit_t0, h.return_floor = now - visit_ago_s, floor
    h.cycle = (now - cycle_ago_s, cycle_total)
    h.gold_cut = (now - cut_ago_s, cut_total)
    saved = loop_hunt.hunt_return.carried
    loop_hunt.hunt_return.carried = lambda *a, **k: {"total": carried_now, "gold": carried_now, "items_gp": 0}
    try:
        st = {"world": {"self": {"weight": 380, "weight_max": 450}}}
        return h.return_reason(st)
    finally:
        loop_hunt.hunt_return.carried = saved


# the walk in's gold is the load's: 36k carried, all of it from the walk across levels 1-2 before the hunt level (the
# simulator's seed 18: the gold stopped 1.4 min after the arrival); the visit's own average is 0 and no item came, which
# kept the first version in the dungeon till the vet supplies ran out; the load's is ~3.2k a minute: home
r = reason(36000, 150, 36000, floor=36000)
check("items alone under the load's rate (the walk in's gold counted): home", r is not None and "items alone" in r[0],
      str(r))
check("...not before GOLD_CUT_MIN_S of items", reason(36300, 100, 36000) is None)
check("items coming faster than the load's rate: stay",
      reason(36000 + 12000, 150, 36000) is None)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
