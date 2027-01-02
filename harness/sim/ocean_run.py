"""Run an ocean fishing runner (loop_ocean.OceanLoop, or the legacy loop_fishing.FishingLoop) against the simulated ocean (docs/SIM.md "The ocean").

    python harness/sim/ocean_run.py [--runner ocean|legacy] [--runs N] [--seed S] [--minutes M] [--spyglass METAL] [--net LEATHER] [--tier N]
                                    [--hunters PER_HOUR] [--cannon-range R] [--set module.NAME=value] [--log PATH] [--json]

The runner is the real one in this process, its `time` replaced by the simulator's virtual clock (sim.clock), its Link
by `SimLink` over `sim.ocean.OceanWorld`. The voyage starts aboard Prom Night at sea off DTF's dock and ends when the
runner docks the ship, the ship is sunk, the runner returns (Logan dead, aborted) or its time is long past. Several runs
(seeds seed..seed+N-1) go to a pool on the lag governor's workers, one batch at a time beside a live task, as sim/run.py
(the same guard and result cache). Each run prints a line, then `all:` the batch's rates an hour.
"""
from __future__ import annotations

import argparse
import ast
import collections
import importlib
import json
import os
import random
import sys
import time as _wall

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import cpu_budget  # noqa: E402
import fishing_brain as brain  # noqa: E402

EPOCH = 1798761600.0        # 2026-12-31 16:00 local: no event week
SIM_CAP_S = 2400.0          # game time beyond --minutes after which a run is cut ("timeout")
RUNNERS = {"ocean": ("loop_ocean", "OceanLoop"), "legacy": ("loop_fishing", "FishingLoop")}


def scenario(a) -> dict:
    """The ocean's data with the batch's --spyglass, --net, --tier, --cannon-range, --player-ships over it."""
    from sim import ocean
    sc = ocean.load()
    f = sc["fisher"]
    if a.spyglass:
        if a.spyglass not in f["metals"]:
            raise ValueError(f"--spyglass: one of {', '.join(f['metals'])}")
        f["spyglass"]["metal"] = a.spyglass
    if a.net:
        if a.net not in f["leathers"]:
            raise ValueError(f"--net: one of {', '.join(f['leathers'])}")
        f["net"]["leather"] = a.net
    if a.tier is not None:
        f["harvest_tier"] = a.tier
    if a.hunter_aim is not None:
        sc["hunters"]["aim"] = a.hunter_aim
    if a.hunter_fire is not None:
        sc["hunters"]["fire"] = a.hunter_fire
    if a.cannon_range is not None:
        sc["npc_ships"]["fire_range"] = a.cannon_range
    if a.player_ships is not None:
        sc["player_ships"]["per_hour"] = a.player_ships
    return sc


class _Watch:
    """Looks at the runner once a simulated second: seconds in each phase, and which evasions no hunter caused."""

    def __init__(self, world, runner):
        self.world, self.runner = world, runner
        self.phases: collections.Counter = collections.Counter()
        self.evasions = self.false_evasions = 0
        world.after(1.0, self.look)

    def look(self):
        self.world.after(1.0, self.look)
        self.phases[self.runner.phase] += 1
        n = self.runner.stats.player_evasions
        if n > self.evasions:
            if not any(s.hunter is not None for s in self.world.players):
                self.false_evasions += n - self.evasions
            self.evasions = n


def _gone_home(*_a, **_kw):
    from sim.ocean import VoyageOver
    raise VoyageOver("docked")


def walker(world, sleep):
    """FishingLoop._walk_land in the simulator: no land but the tile he ends on, a fifth of a second a tile off. In the guild
    house he gets nowhere (the way out is Eject)."""
    from agent_link import WalkFailed

    def walk(goal, radius, label):
        if world.indoors:
            raise WalkFailed(f"{label}: no route")
        far = max(abs(world.player.x - goal[0]), abs(world.player.y - goal[1]))
        world.walk_ashore(goal)
        sleep(0.5 + 0.2 * far)
    return walk


def run_once(sc: dict, seed: int, minutes: float, *, hunters: float = 0.0, log: str | None = None, sets=(),
             epoch: float = EPOCH, runner: str = "ocean") -> dict:
    """One simulated voyage of `minutes` by the `runner` of RUNNERS; its summary."""
    import boat_dock
    import escape
    import loop_fishing as lf
    import ocean_nav
    from agent_link import Abort
    from humanize import Human
    from sim import clock as simclock
    from sim.link import SimLink
    from sim.ocean import OceanWorld, VoyageOver

    mod, cls = RUNNERS[runner]
    runner_mod = importlib.import_module(mod)
    om = ocean_nav.OceanMap.load()
    world = OceanWorld(sc, seed=seed, hunters_per_hour=hunters, ocean_map=om, land=runner == "ocean")
    clock = simclock.SimClock(epoch=epoch)
    link = SimLink(world, clock)
    cap = minutes * 60 + SIM_CAP_S

    def advance(t):
        world.run_until(t)
        if t > cap:
            raise VoyageOver("timeout")
    clock.on_advance = advance
    olds = []
    for s in sets:
        name, _, val = s.partition("=")
        mod_name, _, attr = name.rpartition(".")
        m = importlib.import_module(mod_name)
        olds.append((m, attr, getattr(m, attr)))
        setattr(m, attr, ast.literal_eval(val))
    out = open(log, "w", encoding="utf-8") if log else open(os.devnull, "w")
    stdout, sys.stdout = sys.stdout, out
    patched = simclock.install(clock)
    state = random.getstate()
    random.seed(seed)
    human = Human("off", seed=seed)
    old_bd_human = boat_dock._HUMAN
    boat_dock._HUMAN = human
    wall0, held0 = _wall.perf_counter(), simclock.PAUSED_S
    error, loop, watch = None, None, None
    try:
        loop = getattr(runner_mod, cls)(
            escape.LinkIO(link), om, lf.FishingConfig(max_min=minutes), clock=clock.monotonic, wall=clock.time,
            sleep=clock.sleep, human=human, intent_fn=link.intent)
        watch = _Watch(world, loop)
        if world.land:
            # going home ends the voyage
            loop._walk_land = walker(world, clock.sleep)
            loop._recall_own_rune = _gone_home
        outcome = str(loop.run().get("end_reason"))
    except VoyageOver as e:
        outcome = e.why
    except Abort as e:
        outcome, error = "abort", str(e)
    except Exception as e:  # noqa: BLE001 - a crash is a result too
        import traceback
        outcome, error = "crashed", f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
    finally:
        wall = _wall.perf_counter() - wall0 - (simclock.PAUSED_S - held0)
        boat_dock._HUMAN = old_bd_human
        simclock.uninstall(patched)
        random.setstate(state)
        sys.stdout = stdout
        out.close()
        for m, attr, v in olds:
            setattr(m, attr, v)
    m = world.m
    throws = m["throws"] or 1
    return {"seed": seed, "outcome": outcome, "error": error, "sim_s": round(clock.elapsed, 1), "wall_s": round(wall, 2),
            "speed_x": round(clock.elapsed / wall, 1) if wall > 0 else None, **{k: round(v, 3) if isinstance(v, float) else v
                                                                               for k, v in m.items()},
            "skill": round(m["skill_sum"] / throws, 1), "stalls": loop.stats.stalls if loop else 0,
            "evasions": loop.stats.player_evasions if loop else 0,
            "false_evasions": watch.false_evasions if watch else 0, "phases": dict(watch.phases) if watch else {}}


RATES = ("nets_dropped", "nets_looted", "nets_banked", "gold", "doubloons", "serpents", "kills", "spots", "throws", "unique",
         "large", "crab", "lobster", "small", "castaways", "scans", "spyglasses", "hull_lost", "sails_lost", "guns_lost",
         "hits_lost", "volleys", "board_tries", "npc_engaged", "player_contacts", "evasions", "false_evasions", "stalls", "blocked",
         "repairs", "tiles")


def aggregate(results: list[dict]) -> dict:
    ok = [r for r in results if r["outcome"] != "crashed"]
    n, hours = len(ok) or 1, sum(r["sim_s"] for r in ok) / 3600 or 1.0
    nets = sorted(r["nets_dropped"] / (r["sim_s"] / 3600) for r in ok)
    mean = sum(nets) / n
    sd = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    phases: collections.Counter = collections.Counter()
    hull: collections.Counter = collections.Counter()
    hits: collections.Counter = collections.Counter()
    for r in ok:
        phases.update(r["phases"])
        hull.update(r["hull_lost_to"])
        hits.update(r["hits_lost_to"])
    secs = sum(phases.values()) or 1
    # what got home, in gold: a ship never docked has lost what was aboard and its castaways' contracts (pending salvage)
    home = sum(brain.hold_gp(r["nets_banked"], 0, 0, 0)
               + (brain.hold_gp(0, r["gold"], r["doubloons"], r["castaways"]) if r["docked"]
                  else brain.hold_gp(0, 0, 0, r["castaways_home"])) for r in ok)
    return {"runs": len(results), "hours": round(hours, 1), "outcomes": dict(collections.Counter(r["outcome"] for r in results)),
            "per_hour": {k: round(sum(r[k] for r in ok) / hours, 2) for k in RATES},
            "nets_dropped_se": round(sd / n ** 0.5, 2), "home_gp_per_hour": round(home / hours),
            "over_the_north_seam": {"voyages": sum(r["seam_crossings"] > 0 for r in ok), "crossings": sum(r["seam_crossings"] for r in ok),
                                    "minutes_on_the_far_side": round(sum(r["far_s"] for r in ok) / 60, 1)},
            "relaunches": sum(r["relaunches"] for r in ok), "sunk": sum(bool(r["sunk"]) for r in ok), "deaths": sum(r["deaths"] for r in ok),
            "min_hull": min((r["min_hull"] for r in ok), default=None), "min_hits": min((r["min_hits"] for r in ok), default=None),
            "skill": round(sum(r["skill"] for r in ok) / n, 1),
            "phase_share": {k: round(v / secs, 3) for k, v in phases.most_common()},
            "hull_lost_to": dict(hull.most_common()), "hits_lost_to": {k: round(v) for k, v in hits.most_common()},
            "speed_x": round(sum(r["sim_s"] for r in ok) / (sum(r["wall_s"] for r in ok) or 1), 1)}


def _pool_run(job):
    from sim import governor
    sc, seed, minutes, hunters, log, sets, runner = job
    governor.enter()
    try:
        return run_once(sc, seed, minutes, hunters=hunters, log=log, sets=sets, runner=runner)
    finally:
        governor.leave()


def build_jobs(a, sc: dict) -> list[tuple]:
    if a.log and a.runs > 1:
        os.makedirs(a.log, exist_ok=True)
    return [(sc, s, a.minutes, a.hunters,
             (os.path.join(a.log, f"ocean_{s}.log") if a.runs > 1 else a.log) if a.log else None,
             tuple(a.set), a.runner) for s in range(a.seed, a.seed + a.runs)]


def simulate(a, sc: dict) -> list[dict]:
    from sim import governor
    from sim.run import SMALL_RUNS, live_db, live_tasks, other_batches
    cpu_budget.confine()
    jobs = build_jobs(a, sc)
    workers = max(1, min(a.jobs, len(jobs)))
    db = live_db()
    gov = governor.Governor(workers, lambda: live_tasks(db), others_fn=None if a.runs <= SMALL_RUNS else other_batches)
    gov.start()
    try:
        if workers == 1:
            governor.attach(*gov.initargs())
            return [_pool_run(j) for j in jobs]
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers, initializer=governor.worker_init, initargs=gov.initargs()) as ex:
            return list(ex.map(_pool_run, jobs))
    finally:
        governor.detach()
        gov.stop()


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runner", choices=RUNNERS, default="ocean", help="the new runner, or the one it replaces")
    ap.add_argument("--runs", type=int, default=1, help="voyages, seeds seed..seed+runs-1")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--minutes", type=float, default=60.0, help="the runner's --max-min")
    ap.add_argument("--jobs", type=int, default=cpu_budget.workers(), help="worker processes (leave it to the lag governor)")
    ap.add_argument("--spyglass", default=None, help="its metal (ocean.json fisher.metals)")
    ap.add_argument("--net", default=None, help="its leather (ocean.json fisher.leathers)")
    ap.add_argument("--tier", type=int, default=None, help="the Harvest aspect's tier")
    ap.add_argument("--hunters", type=float, default=0.0, help="player ships that hunt us, an hour (a stress test)")
    ap.add_argument("--hunter-fire", choices=("salvo", "volley"), default=None,
                    help="as the one player ship on record fired (ocean.json hunters.salvos), or the guess before it")
    ap.add_argument("--hunter-aim", choices=("even", "hull", "sails", "guns"), default=None,
                    help="what they all shoot at (default: each its own)")
    ap.add_argument("--player-ships", type=float, default=None, help="player ships passing, an hour")
    ap.add_argument("--cannon-range", type=int, default=None, help="how far NPC ships fire (21 tiles live)")
    ap.add_argument("--set", action="append", default=[], metavar="module.NAME=value", help="a runner constant for this batch")
    ap.add_argument("--log", default=None, help="the runner's log: a file (one run) or a directory (several)")
    ap.add_argument("--json", action="store_true", help="print the summaries as JSON lines")
    ap.add_argument("--no-cache", action="store_true", help="simulate it even if its result is cached")
    ap.add_argument("--local", action="store_true",
                    help="run on this machine instead of dispatching batches (>2 runs) to Modal")
    ap.add_argument("--modal", action="store_true",
                    help="force execution on Modal even for 1-2 runs (cannot be combined with --log)")
    return ap


_UNCACHED = ("jobs", "log", "json", "no_cache", "local", "modal")


def main(argv=None) -> int:
    from sim import cache, modal_run
    from sim.run import SMALL_RUNS, batch_guard
    argv = sys.argv[1:] if argv is None else argv
    ap = arg_parser()
    a = ap.parse_args(argv)
    try:
        sc = scenario(a)
        use_modal, strict_modal = modal_run.should_use_modal(
            runs=a.runs, small_runs=SMALL_RUNS, local=a.local, modal_flag=a.modal, log=a.log
        )
    except ValueError as e:
        ap.error(str(e))
    key = None if a.no_cache or a.log else cache.key(
        {"sim": "ocean", **{k: v for k, v in vars(a).items() if k not in _UNCACHED}}, [], None)
    hit = cache.load(key) if key else None
    if hit is None:
        results = modal_run.dispatch_ocean(build_jobs(a, sc), strict=strict_modal) if use_modal else None
        if results is None:
            batch_guard(a.jobs, False, a.runs)
            hit = cache.load(key) if key else None
            if hit is not None:
                results = hit["results"]
                print(f"sim cache: {key[:12]} hit: {len(results)} runs from {hit['created']}", file=sys.stderr)
            else:
                results = simulate(a, sc)
        if hit is None and key and not any(r["outcome"] == "crashed" for r in results):
            cache.store(key, list(argv), results)
    else:
        results = hit["results"]
        print(f"sim cache: {key[:12]} hit: {len(results)} runs from {hit['created']}", file=sys.stderr)
    for r in results:
        if a.json:
            print(json.dumps(r))
            continue
        print(f"seed {r['seed']}: {r['outcome']:9s} {r['sim_s'] / 60:5.1f} min x{r['speed_x']} spots {r['spots']} throws {r['throws']} "
              f"nets {r['nets_dropped']}/{r['nets_looted']}/{r['nets_banked']} gold {r['gold']} hull -{r['hull_lost']:.0f} "
              f"(min {r['min_hull']:.0%}) hits -{r['hits_lost']:.0f} evasions {r['evasions']} stalls {r['stalls']}")
        if r["error"]:
            print("   " + r["error"].strip().splitlines()[-1])
    agg = aggregate(results)
    print(json.dumps({"all": agg}) if a.json else "all: " + json.dumps(agg))
    return 1 if any(r["outcome"] == "crashed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
