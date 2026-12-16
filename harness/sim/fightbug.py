"""Two radiant burrowbugs on the Ossuary's level 3 met as live 2026-12-16 14:43:05-30 (hunt-20261216-144044-ce82, run
review findings 1 and 2; docs/NOTES.md "The Ossuary: the radiant burrowbug's Fiery Dig (2026-12-16)").

    python harness/sim/fightbug.py [SEEDS] [--log] [--set MODULE.NAME=VALUE] [--harness DIR]

The layout is the capture's (session_20261216_084141 at 14:43:07): Logan at (5684, 1019) with Bussin and AlaFlambe
beside him on guard, the burrowbugs at (5674, 1030) and (5690, 1022), a fiery leaper idle at (5684, 1033); no respawns,
no wander. The bugs wake as live, the first at once (14:43:10.06), the second 2.4 s later (14:43:12.47), each on the
one of us nearest it. The runner hunts from there (HuntLoop.tick) for 90 s: the pets' fight, both bugs' digs
(`ossuary.json` `specials."radiant burrowbug"`, n=7 live) and their melee.
Per seed: the digs, those whose hit took Logan, the damage on him by source, his lowest hits, his retreats, his death;
then the totals. --set tamer.DIG_MARK=False is the runner before the dig's marks; --set tamer.RETREAT_DRY=False before
the dry retreat; --harness runs another checkout's runner on this simulator. harness/test_sim.py
test_burrowbug_dig_step tests the step on one dig.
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
        lo, hi = arg.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in arg.split(",")]


POS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--set"))]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS

import loop_hunt  # noqa: E402
import memory  # noqa: E402
import tamer  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World  # noqa: E402

for s in SETS:
    name, value = s.split("=", 1)
    mod, attr = name.rsplit(".", 1)
    m = importlib.import_module(mod)
    if not hasattr(m, attr):
        raise SystemExit(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))

TEAM = "AlaFlambe, Bussin"
EXTRA = ["--heal-in-place", "--vet-range", "5", "--human", "off"]
START = (5684, 1019, 0)
PETS = {"Bussin": (5684, 1018), "AlaFlambe": (5685, 1018)}
BUG = "radiant burrowbug"
SPAWNS = [(BUG, (5674, 1030, 0)), (BUG, (5690, 1022, 0)), ("fiery leaper", (5684, 1033, 0))]
WAKE_S = (0.0, 2.4)           # each bug's war flag after the start, as live
SECS = 90.0


def one(seed):
    sc = load("ossuary")
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at in SPAWNS]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = list(START)
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, (x, y) in PETS.items():
        pets[name].x, pets[name].y = x, y
    link.send(tamer.command("all guard me"))
    bugs = [m for m in w.mobs.values() if m.kind == "monster" and m.key == BUG]
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits, digs = [], []       # (t, source, kind, amount); (t, Logan hit)
    lowest = [pl.hits]
    orig_hurt, orig_burst = w.hurt, w._burst

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits)))
            lowest[0] = min(lowest[0], victim.hits)
        return r

    def burst(m, sp, tgt=None, at=None):
        n = len(hits)
        orig_burst(m, sp, tgt, at)
        if sp.get("dig"):
            digs.append((round(w.t, 2), any(h[1] == BUG and h[2] == "burst" for h in hits[n:])))
    w.hurt, w._burst = hurt, burst
    world_tick, woke = clock.on_advance, set()

    def wake(now):
        world_tick(now)
        for b, after in zip(bugs, WAKE_S):
            if b.serial not in woke and w.t >= after and b.alive:
                woke.add(b.serial)
                near = min([pl] + [p for p in w.pets() if p.alive], key=lambda o: max(abs(o.x - b.x), abs(o.y - b.y)))
                b.target, b.threat = near.serial, {near.serial: 1.0}
                w._warm(b, True)
    clock.on_advance = wake
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    outcome = "done"
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            t_end = w.t + SECS
            try:
                while w.t < t_end and any(b.alive for b in bugs) and pl.alive and not pl.ghost:
                    loop.tick()
            except Abort as e:
                outcome = f"aborted: {str(e)[:60]}"
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    by = {}
    for _, src, kind, n in hits:
        key = f"{kind}: {src}"
        by[key] = by.get(key, 0) + n
    log = out.getvalue().splitlines()
    return {"seed": seed, "digs": len(digs), "digs_on_logan": sum(1 for _t, on in digs if on),
            "dig_dmg": by.get(f"burst: {BUG}", 0), "taken": sum(h[3] for h in hits), "lowest": round(lowest[0]),
            "retreats": sum(1 for ln in log if "retreating" in ln), "bugs_dead": sum(not b.alive for b in bugs),
            "dead": w.metrics["deaths"], "secs": round(w.t), "outcome": outcome, "by": by, "log": log, "hits": hits}


if __name__ == "__main__":
    rows = []
    for s in SEEDS:
        r = one(s)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print({k: v for k, v in r.items() if k != "by"})
        if SHOW_LOG:
            print("    BY", r["by"])
            print("    HITS", hl)
            print("\n".join("    " + line[:170] for line in log))
    n = len(rows)
    if n > 1:
        print(f"all {n}{' ' + ' '.join(SETS) if SETS else ''}: digs {sum(r['digs'] for r in rows)}, on Logan "
              f"{sum(r['digs_on_logan'] for r in rows)} ({sum(r['dig_dmg'] for r in rows)} damage); damage on Logan "
              f"{sum(r['taken'] for r in rows)}; lowest hits under 50 in {sum(r['lowest'] < 50 for r in rows)} "
              f"(median {sorted(r['lowest'] for r in rows)[n // 2]}); retreats {sum(r['retreats'] for r in rows)}; "
              f"both bugs dead in {sum(r['bugs_dead'] == 2 for r in rows)}; Logan dead in {sum(r['dead'] for r in rows)}")
