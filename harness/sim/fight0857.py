"""The 2026-12-16 08:57 red flight on the Ossuary's level 3 (hunt-20261216-084456-552f, capture session_20261216_084141;
run review logs/reviews/hunt-20261216-084456-552f finding 3, docs/NOTES.md "The Ossuary: the 08:57 flight past idle
monsters"). Live: at 08:57:38 Logan at (5621, 1104) with Bussin and AlaFlambe 5-6 off on an awake ossuarian
pyromancer (8 %); Di ve nha came into view at (5603, 1090), 18 tiles WNW, two summons with him; level 3's crimson gate
(5577, 1095) lies past him. The flight walked east, 1 off an idle sand muck (5629, 1107), which woke and hit him; the
rope landed at (5637, 1106), 2 off an idle fiery leaper (5638, 1103), 9 tiles farther from the gate; the leaper and a
cave bat woke; back west past the red (hamstrung, three hits), hits down to 55, through the gate at 08:58:01.

The layout: level 3's scenario spawns farther than VIEW_R from Logan (out of the live view), the monsters live had in
view where they stood (the awake pyromancer on Bussin at its live hits). The red the scenario's mage kit (the
Ossuary's), a spellbook in hand, his first spell Corp Por as live, a summon; the AI from his first tile. The runner
starts REACT_S after the first sight.

Per seed, from the leave (HuntLoop.leave_by_gate "urgent", the runner's own flight): dead or through the gate, the
walk's seconds, Logan's lowest hits, damage on him by source, monsters woken onto him during the flight (idle at the
start, then on him), the ropes and each landing's idle monsters that see it within their aggro range.

    python harness/sim/fight0857.py <seeds: 1,2,3 or 1-24> [--log] [--harness DIR] [--set M.N=V]
"""
import ast
import contextlib
import importlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:] if __name__ == "__main__" else []
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]


def seeds(arg):
    if "-" in arg:
        a, b = arg.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(s) for s in arg.split(",")]


import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

for s in SETS:
    name, value = s.split("=", 1)
    mod, attr = name.rsplit(".", 1)
    m = importlib.import_module(mod)
    if not hasattr(m, attr):
        raise ValueError(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))

TEAM = "AlaFlambe, Bussin"
START = (5621, 1104, 0)
PETS = {"Bussin": ((5620, 1099), 0.98), "AlaFlambe": ((5620, 1098), 0.95)}
EXTRA = ["--heal-in-place", "--vet-range", "5"]
VIEW_R = 18
# (type, (x, y, z), hits fraction or None, on Bussin): the monsters live had in view at 08:57:37.55
LIVE = [("ossuarian pyromancer", (5623, 1089, 0), 0.08, True),
        ("sand muck", (5629, 1107, 0), None, False),
        ("cave bat", (5637, 1094, 0), None, False),
        ("fiery leaper", (5638, 1103, 0), None, False),
        ("ossuarian pyromancer", (5623, 1086, 0), None, False)]
RED_AT = (5603, 1090)                         # Di ve nha, 08:57:38.37
RED = {"hands": [[0x0EFA, 1, 1]], "opener": {"eb": 1}, "summon_share": 1.0}
REACT_S = 0.45                                # live: in view 08:57:38.37, the leave the same second


def layout(sc):
    keep = [dict(s, respawn_s=[99999, 99999]) for s in sc["spawns"] if cheb(s["at"], START) > VIEW_R]
    return keep + [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at, _f, _on in LIVE]


def one(seed):
    sc = load("ossuary")
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = layout(sc)
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = list(START)
    sc["reds"] = {**sc["reds"], "enabled": False}            # its levels and the kits; no arrivals
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    w = World(sc, seed=seed)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, (_xy, frac) in PETS.items():
        pets[name].x, pets[name].y, pets[name].z = START[0] - 1, START[1], START[2]   # in reach for the setup
        pets[name].hits = pets[name].hits_max * frac
    mobs = [m for m in w.mobs.values() if m.kind == "monster"]
    idle0 = set()
    for key, at, frac, on in LIVE:
        m = next(m for m in mobs if m.key == key and m.pos[:2] == tuple(at[:2]))
        if frac is not None:
            m.hits = m.hits_max * frac
        if on:
            m.target, m.threat = pets["Bussin"].serial, {pets["Bussin"].serial: 50}
            w._warm(m, True)
        else:
            idle0.add(m.serial)
    link = SimLink(w, clock)
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            src = (by.name if by.kind == "red" else by.key) if by is not None else kind
            hits.append((round(w.t, 2), src, by.kind if by is not None else None, round(before - victim.hits),
                         by.serial if by is not None else None))
        return r
    w.hurt = hurt
    w.add_red(*RED_AT, name="Di ve nha", spec=dict(RED))
    patched = simclock.install(clock)
    store = memory.Memory(db)
    t0, low = w.t, [pl.hits]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
    clock.on_advance = watch
    out = io.StringIO()
    res = {}
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for name, ((x, y), _f) in PETS.items():              # then where live had them, on the pyromancer
                pets[name].x, pets[name].y = x, y
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            loop.fleeing = True
            clock.advance(REACT_S)
            try:
                res = loop.leave_by_gate("urgent")
            except Abort as e:
                res = {"ok": False, "error": f"aborted: {str(e)[:60]}"}
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, _k, n, _s in hits:
        by[src] = by.get(src, 0) + n
    woke = sorted({w.mobs[s].key for *_x, s in hits if s in idle0 and s in w.mobs})
    return {"seed": seed, "dead": w.metrics["deaths"],
            "gate": res.get("ok") and pl.alive and not pl.ghost, "walk_s": round(w.t - t0, 1), "low": round(low[0]),
            "taken": sum(h[3] for h in hits), "by_monsters": sum(h[3] for h in hits if h[2] == "monster"),
            "by_reds": sum(h[3] for h in hits if h[2] == "red"), "woke_on_us": woke,
            "ropes": [ln.split("rope to ", 1)[1][:60] for ln in logl if "rope to " in ln],
            "by": dict(sorted(by.items(), key=lambda kv: -kv[1])), "log": logl}


if __name__ == "__main__":
    POS = [a for i, a in enumerate(ARGS) if not a.startswith("--")
           and (i == 0 or ARGS[i - 1] not in ("--harness", "--set"))]
    rows = []
    for s in seeds(POS[0]) if POS else [1]:
        r = one(s)
        log = r.pop("log")
        rows.append(r)
        print(r, flush=True)
        if "--log" in ARGS:
            print("\n".join("    " + line[:200] for line in log))
    n = len(rows)
    if n > 1:
        print(f"all {n}{' (' + ' '.join(SETS) + ')' if SETS else ''}: deaths {sum(r['dead'] for r in rows)}, through "
              f"the gate {sum(bool(r['gate']) for r in rows)}, walk s median {sorted(r['walk_s'] for r in rows)[n // 2]}"
              f", lowest hits median {sorted(r['low'] for r in rows)[n // 2]}, damage on Logan "
              f"{sum(r['taken'] for r in rows)} (monsters {sum(r['by_monsters'] for r in rows)}, reds "
              f"{sum(r['by_reds'] for r in rows)}), runs an idle monster woke onto him "
              f"{sum(bool(r['woke_on_us']) for r in rows)}, ropes {sum(len(r['ropes']) for r in rows)}")
