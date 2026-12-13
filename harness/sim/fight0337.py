"""Maus 3 on 2026-12-13 00:03:37 (hunt-20261212-235847-e6e2, capture session_20261212_135714) in the simulator: the
corpse purgers and bound souls by (5270, 653) the runner walked away from (docs/NOTES.md "Maus 3: the patrol walked away
from two corpse purgers and their bound souls"). The live team (phoenix_incubus: Bussin and AlaFlambe), the live
command's runner arguments, each monster where the capture had it, no respawns.

Live (case 0337, the default): Logan at (5257, 653) with both pets beside him at (5255, 653) after a patrol leg toward a
bound soul; corpse purgers idle at (5266, 650) and (5273, 655), bound souls idle at (5265, 661), (5265, 648), (5273, 657)
and (5274, 646). Every way in was refused (back off, no 'All Patrol' for the other purger's or a soul's eyes, passed over
for a purger seeing the approach, the crawl's avoid of the waypoint); one purger woke on a patrol step and died at
00:04:04; at 00:04:16 the crawl walked 119 steps to (5258, 628) with the other purger and three souls never fought.
Case 0409: the layout after that kill, Logan at (5260, 653) by its corpse, the pets at (5259, 653).
Case 0848: the same run at 00:08:48 (docs/NOTES.md "Maus 3: the pets called off a master reanimator they fought"):
Logan at (5244, 717), the pets at (5243, 720), a master reanimator at (5239, 724) just woken on Bussin, a shadowguard
idle at (5227, 720); live the pets cast at it from 4 off (100 -> 73 %), and at 00:08:54 the stuck pet's 'All Follow
Me' called them off it for a 73-step patrol.

    python harness/sim/fight0337.py [0337|0409|0848] [SEEDS: 1,2,3 or 1-24] [--log] [--minutes M]
                                    [--set MODULE.NAME=VALUE] [--harness DIR]

Per seed: the cluster's kills (0848: the reanimator), deaths, Logan's damage taken and lowest hits, the patrol legs that
went away before the cluster was cleared (a waypoint CLUSTER_FAR+ from the cluster's middle), and the farthest Logan
got from the middle while one lived.
"""
import ast
import contextlib
import importlib
import io
import os
import re
import sys
import tempfile

ARGS = sys.argv[1:]
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)
POS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in
                                                                     ("--harness", "--set", "--minutes"))]
CASE = POS[0] if POS and POS[0] in ("0337", "0409", "0848") else "0337"
SEED_ARG = next((a for a in POS if a != CASE), "1")
SEEDS = [s for part in SEED_ARG.split(",") for s in (range(int(part.split("-")[0]), int(part.split("-")[1]) + 1)
                                                      if "-" in part else [int(part)])]
SHOW_LOG = "--log" in ARGS
MINUTES = float(ARGS[ARGS.index("--minutes") + 1]) if "--minutes" in ARGS else 4.0
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]

import loop_hunt  # noqa: E402
import memory  # noqa: E402
import tamer  # noqa: E402,F401
import crawl  # noqa: E402,F401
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
        raise SystemExit(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))
TEAM = "phoenix_incubus"                     # live: Bussin (incubus) and AlaFlambe (phoenix)
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--xp-farm"]
# each case: Logan's and the pets' tiles, the monsters (type, tile), the cluster's middle, the types of the cluster
LAYOUT = {
    "0337": {"start": (5257, 653), "pets": ((5255, 653), (5255, 653)), "centre": (5269, 653),
             "spawns": [("corpse purger", (5266, 650)), ("corpse purger", (5273, 655)), ("bound soul", (5265, 661)),
                        ("bound soul", (5265, 648)), ("bound soul", (5273, 657)), ("bound soul", (5274, 646))]},
    "0409": {"start": (5260, 653), "pets": ((5259, 653), (5259, 653)), "centre": (5269, 653),
             "spawns": [("corpse purger", (5274, 655)), ("bound soul", (5265, 660)), ("bound soul", (5265, 647)),
                        ("bound soul", (5273, 657)), ("bound soul", (5273, 647))]},
    # 00:08:48.2: the master reanimator at (5239, 724) in war mode on the pets (its war flag 00:08:47.97), both pets at
    # (5243, 720) in war mode casting at it, Logan backing off to (5244, 717); an idle shadowguard (a shy caster, not the
    # cluster) at (5227, 720). Live they fought it from 4 off until 'All Follow Me' at 00:08:54
    "0848": {"start": (5244, 717), "pets": ((5243, 720), (5243, 720)), "centre": (5239, 724),
             "spawns": [("master reanimator", (5239, 724)), ("shadowguard", (5227, 720))],
             "cluster": ("master reanimator",), "awake_on": "Bussin",
             # live 00:08:42 "passing over a master reanimator ...: it can't see us from 8 tiles; skipping it for 60 s",
             # 00:08:44 back_off's "keeping out of sight of the master reanimator ... for 60 s"
             "skipped_s": 54.0, "kept_off_s": 56.0},
}
CLUSTER_FAR = 20                             # a patrol leg to a waypoint this far from the middle: away
LEG = re.compile(r"patrol to \((\d+), (\d+)\): route (\d+) steps")


def one(case, seed):
    lay = LAYOUT[case]
    sc = load()
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = [{"key": k, "at": [x, y, 0], "respawn_s": [99999, 99999]} for k, (x, y) in lay["spawns"]]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = [*lay["start"], 0]
    sc["others"] = {**sc["others"], "enabled": False}
    w = World(sc, seed=seed)
    for p, xy in zip(w.pets(), lay["pets"]):
        p.x, p.y = xy
    cluster = [m for m in w.mobs.values() if m.kind == "monster" and m.key in lay.get("cluster", (m.key,))]
    centre = lay["centre"]
    if lay.get("awake_on"):
        pet = next(p for p in w.pets() if p.name == lay["awake_on"])
        for m in cluster:
            m.target, m.threat = pet.serial, {pet.serial: 50}
            w._warm(m, True)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, MINUTES, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 1), by.key if by is not None else kind, round(before - victim.hits)))
        return r
    w.hurt = hurt
    low, far, out, cleared = [pl.hits], [0], io.StringIO(), [None]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if any(m.alive for m in cluster):
            far[0] = max(far[0], cheb(pl.pos, centre))
        elif cleared[0] is None:
            cleared[0] = clock.elapsed       # the log's clock: its stamps count from the run's start
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    outcome = "done"
    legs_away = []
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            for m in cluster:
                if lay.get("skipped_s"):
                    loop.skip[m.serial] = loop_hunt.time.monotonic() + lay["skipped_s"]
                if lay.get("kept_off_s"):
                    loop.team.kept_off[m.serial] = loop_hunt.time.monotonic() + lay["kept_off_s"]
            try:
                loop.run()
            except Abort as e:
                outcome = f"aborted: {str(e)[:60]}"
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    killed = sum(1 for m in cluster if not m.alive)
    for line in logl:
        stamp = line[:8].split(":")
        if len(stamp) != 3 or not all(x.isdigit() for x in stamp):
            continue
        at = int(stamp[0]) * 3600 + int(stamp[1]) * 60 + int(stamp[2])
        if cleared[0] is not None and at > cleared[0]:
            break
        if (mt := LEG.search(line)) and cheb((int(mt.group(1)), int(mt.group(2))), centre) >= CLUSTER_FAR:
            legs_away.append(line.split(" ", 1)[1][:90])
    return {"case": case, "seed": seed, "dead": w.metrics["deaths"], "cluster_kills": f"{killed}/{len(cluster)}",
            "kills": w.metrics["kills"], "taken": sum(h[2] for h in hits), "low": round(low[0]),
            "farthest_while_alive": far[0], "legs_away": len(legs_away), "first_away": legs_away[:1],
            "pet_deaths": len(w.metrics["pet_deaths"]), "outcome": outcome, "sim_s": round(clock.elapsed),
            "cleared_s": None if cleared[0] is None else round(cleared[0]), "log": logl, "hits": hits}


if __name__ == "__main__":
    rows = []
    for s in SEEDS:
        r = one(CASE, s)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print(r)
        if SHOW_LOG:
            print("    HITS", hl)
            print("\n".join("    " + line[:200] for line in log))
    if len(rows) > 1:
        n = len(rows)
        print(f"all {n}: deaths {sum(r['dead'] for r in rows)}, pet deaths {sum(r['pet_deaths'] for r in rows)}, "
              f"cluster kills {sum(int(r['cluster_kills'].split('/')[0]) for r in rows)}/"
              f"{sum(int(r['cluster_kills'].split('/')[1]) for r in rows)}, runs with a leg away "
              f"{sum(1 for r in rows if r['legs_away'])}, damage on Logan mean {sum(r['taken'] for r in rows) / n:.0f}, "
              f"lowest hits median {sorted(r['low'] for r in rows)[n // 2]}")
