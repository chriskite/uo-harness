"""The 18:00 death on the Ossuary's level 2 (hunt-20261213-174912-d3df, capture session_20261213_125400, 2026-12-13) in
the simulator (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2"). The live team
(phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, each monster where the capture had it at
17:59:49.34, no respawns.

Live: Logan at (5623, 1343) on 100 hits after the cover from the slinger and the step off the tank (17:59:47-49); the
pets at (5627, 1346) (AlaFlambe 94 %, Bussin 89 %), on the executioner from there; an ossuarian executioner at (5623,
1342) on Logan (its swings on him), its first '*prepares execution*' at 17:59:50.20;
an ossuarian huntress at (5624, 1343) that went back beside the pets; an ossuarian slinger at (5618, 1355) in war mode.
Logan stood beside the executioner through two executions (-46, -50) and their bleeds, dead at 18:00:05.29. Here the
first wind-up comes 0.86 s in, as live; the slinger's target is AlaFlambe [INFERENCE: no swing or number of it on Logan
17:59:47-18:00:05; the pets' numbers were on it at 17:59:48]. Per seed: death, Logan's lowest hits, his damage by
source, the executions landed on him (and wound up with him within 1), the seconds he stood within 1 of a live
executioner, the steps out of one's reach; then the totals.

    python harness/sim/fight1800.py <seeds> [--log] [--harness DIR]

--harness runs another checkout's runner (a snapshot, with this simulator copied in) for a before/after comparison.
"""
import contextlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:]
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)


def seeds(arg):
    if "-" in arg:
        lo, hi = arg.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in arg.split(",")]


POS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or ARGS[i - 1] != "--harness")]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS

import loop_hunt  # noqa: E402
import memory  # noqa: E402
import tamer  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import chain as simchain  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

TEAM = "phoenix_incubus"                     # live: Bussin (incubus) and AlaFlambe (phoenix)
TIER = 14                                    # live: his Command tier then (15 from 2026-12-19)
LIVE_CHAIN = "current, effective_barding=4+2:silver"   # live: the 18-link chain (Effective Barding 6, +19.50) of 12-11..14
AREA = [5581, 1225, 5689, 1363]              # level 2 (the batch's --area)
Z = -40
EXTRA = ["--heal-in-place", "--vet-range", "5", "--human", "off",
         "--leave-gate", "5672", "1277"]
START = (5623, 1343)
PETS = {"AlaFlambe": ((5627, 1346), 0.94), "Bussin": ((5627, 1346), 0.89)}
# (type, (x, y), its target: a pet's name or "Logan")
SPAWNS = [("ossuarian executioner", (5623, 1342), "Logan"),
          ("ossuarian huntress", (5624, 1343), "Bussin"),
          ("ossuarian slinger", (5618, 1355), "AlaFlambe")]
FIRST_EXECUTION_S = 0.86                     # 17:59:50.20, 0.86 s after the layout's 17:59:49.34
SECS = 25.0                                  # live dead 16 s in
SPACED_AGO_S = 1.3                           # the step off the tank to this tile, 17:59:48.0


def one(seed):
    sc = load("ossuary")
    sc["player"]["armor"]["suit"]["aspect_tier"] = TIER
    simchain.apply(sc, LIVE_CHAIN)
    simpets.select(sc, TEAM, None, None)
    sc["area"] = list(AREA)
    sc["spawns"] = [{"key": k, "at": [x, y, Z], "respawn_s": [99999, 99999]} for k, (x, y), _t in SPAWNS]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = [*START, Z]
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, ((x, y), frac) in PETS.items():
        p = pets[name]
        p.x, p.y, p.z = x, y, Z
        p.hits = p.hits_max * frac
    link.send(tamer.command("all guard me"))
    mobs = [m for m in w.mobs.values() if m.kind == "monster"]
    execs = []
    for key, (x, y), on in SPAWNS:
        # the World spawned it beside a pet that stood on its tile at the start: where the capture had it
        m = min((m for m in mobs if m.key == key), key=lambda m: cheb(m.pos, (x, y)))
        m.x, m.y, m.z = x, y, Z
        who = pl if on == "Logan" else pets[on]
        m.target, m.threat = who.serial, {who.serial: 50}
        w._warm(m, True)
        if key == "ossuarian executioner":
            m.cd["execution"] = w.t + FIRST_EXECUTION_S
            # live it stayed on Logan to his death while the pets' numbers took it 98 -> 3 % (17:59:49.5-57.6): its
            # threat on him held over theirs, as live (the simulator's threat turned it onto a pet in 1 s)
            m.threat = {pl.serial: 1e9}
            execs.append(m)
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []                                 # (t, source, kind, amount, distance from the source)
    orig_hurt, orig_overhead = w.hurt, w._overhead
    windups = []                              # (t, Logan within 1 of it then)

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits),
                         cheb(by.pos, pl.pos) if by is not None else None))
        return r
    w.hurt = hurt

    def overhead(m, text, *a, **kw):
        if text == "*prepares execution*":
            windups.append((round(w.t, 2), cheb(m.pos, pl.pos) <= 1))
        return orig_overhead(m, text, *a, **kw)
    w._overhead = overhead
    low, beside, last = [pl.hits], [0.0], [w.t]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if pl.alive and not pl.ghost and any(m.alive and cheb(m.pos, pl.pos) <= 1 for m in execs):
            beside[0] += w.t - last[0]
        last[0] = w.t
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    outcome = "done"
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            # live this tile was the step off the tank's (17:59:48, "keeping off the tank: (5623, 1343)"), 1.3 s before
            # the layout: its next one not before SPACING_REPEAT_S; the vet channel began 0.31 s in (17:59:49.65)
            loop.team.spacing_t = clock.monotonic() - SPACED_AGO_S
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            t_end = w.t + SECS
            try:
                while w.t < t_end and pl.alive and not pl.ghost:
                    loop.tick()
            except Abort as e:
                outcome = f"aborted: {str(e)[:60]}"
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, kind, n, _d in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    return {"seed": seed, "dead": w.metrics["deaths"], "low": round(low[0]), "taken": sum(h[3] for h in hits),
            "by": by, "executions": sum(1 for _, s, k, _n, _d in hits if s == "ossuarian executioner" and k == "burst"),
            "windups": len(windups), "windups_beside": sum(b for _, b in windups),
            "beside_s": round(beside[0], 1),
            "steps_out": sum("winds up its execution" in ln and "reach to" in ln for ln in logl),
            "outcome": outcome, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, lowest hits median {sorted(r['low'] for r in rows)[n // 2]}, "
            f"damage on Logan {sum(r['taken'] for r in rows)}, executions on Logan {sum(r['executions'] for r in rows)} "
            f"(wind-ups {sum(r['windups'] for r in rows)}, {sum(r['windups_beside'] for r in rows)} with him within 1), "
            f"seconds within 1 of an executioner {sum(r['beside_s'] for r in rows):.1f} "
            f"(mean {sum(r['beside_s'] for r in rows) / n:.1f}), steps out {sum(r['steps_out'] for r in rows)}")


if __name__ == "__main__":
    rows = []
    for s in SEEDS:
        r = one(s)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print(r)
        if SHOW_LOG:
            print("    HITS", hl)
            print("\n".join("    " + line[:170] for line in log))
    if len(rows) > 1:
        print(summary(rows))
