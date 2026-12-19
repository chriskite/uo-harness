"""HuntLoop.stable_first: the saved roster fetched from the stable at a run's start only when no pet stands beside
Logan (user 2026-12-18: "it's supposed to go with whatever pets I have with Logan").

Run:  python harness/test_stable_first.py
"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import loop_hunt  # noqa: E402

FAILS = []
ME = 0x104A60
HOME = (3575, 3251)
SAVED = [{"serial": "0x0001AAAA", "name": "Bussin"}, {"serial": "0x0026EF56", "name": "AlaFlambe"}]


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def state(pets):
    mobiles = {f"0x{s:08X}": {"x": HOME[0] + d, "y": HOME[1], "graphic": 11, "notoriety": 2, "name": n, "pet": tag}
               for s, n, d, tag in pets}
    return {"movement": {"pos": [*HOME, 6], "self_serial": ME},
            "world": {"self": {"serial": f"0x{ME:08X}", "name": "Logan Wolf"}, "mobiles": mobiles, "items": {}}}


def hunt():
    h = object.__new__(loop_hunt.HuntLoop)
    h.args = SimpleNamespace(go_home=False, enter_recall=0x444AB1F3)
    h.is_dead = lambda st: False
    h.regear_home = lambda st: {"stable": {"rune": "DTF Loot Chest"}}
    h.pos = lambda st: st["movement"]["pos"]
    h.doing = lambda *a, **k: None
    h.link, h.human = SimpleNamespace(events=[]), None
    h.memory = SimpleNamespace(job_event=lambda *a, **k: None, juncture=lambda *a, **k: None)
    h.state = lambda: None
    h._where = lambda st: {}
    return h


def run(st):
    fetched = []
    saved = (loop_hunt.regear_mod.plan_for, loop_hunt.regear_mod.backpack, loop_hunt.regear_mod.fetch_pets)
    loop_hunt.regear_mod.plan_for = lambda *a, **k: {"pets": SAVED}
    loop_hunt.regear_mod.backpack = lambda st: {"serial": 1}
    loop_hunt.regear_mod.fetch_pets = lambda *a, **k: fetched.append(1) or {"ok": True, "done": []}
    try:
        tried = hunt().stable_first(st)
    finally:
        loop_hunt.regear_mod.plan_for, loop_hunt.regear_mod.backpack, loop_hunt.regear_mod.fetch_pets = saved
    return tried, bool(fetched)


# live hunt-20261218-234847-ee7b: ScarletUOhansson and FlUOrencePugh beside him, the saved roster Bussin and AlaFlambe
check("the user's other pets beside Logan: no stable trip",
      run(state([(0x00233E0B, "ScarletUOhansson", 0, "tame"), (0x0036D440, "FlUOrencePugh", 1, "bonded")]))
      == (False, False))
check("a pet beside him whose tame line hasn't come yet: no stable trip",
      run(state([(0x00233E0B, "ScarletUOhansson", 0, None)])) == (False, False))
check("no pet beside him (after a death): the saved roster fetched", run(state([])) == (True, True))
check("one of the saved roster back with him and none else: the other fetched",
      run(state([(0x0026EF56, "AlaFlambe", 0, "bonded")])) == (True, True))
check("a tamed pet 5 tiles off isn't beside him: fetched",
      run(state([(0x00233E0B, "ScarletUOhansson", 5, "tame")])) == (True, True))

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
