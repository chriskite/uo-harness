"""The 16:25 death on Tidal Tomb level 3 (hunt-20261212-161224-46a8, capture session_20261212_135714, 2026-12-12), the
hunt runner's first level 3 run, in the simulator (docs/NOTES.md "Tidal Tomb level 3: first live run, dead to a greater
frenzyfin after a giant combustive zoa took both pets"). The live command's runner arguments (--xp-farm, level 3's ways
out), each monster where the capture had it, no respawns.

Live from 16:24:34: Logan at (7164, 2146) on 100 hits, the pets beside him at (7165, 2146) on guard, both 100 %; an idle
giant combustive zoa at (7153, 2144), 11 off, and an idle greater frenzyfin at (7147, 2131), 17 off; nothing else in
view. The runner sent the pets at the zoa ('All Patrol' to (7156, 2144) 16:24:36); AlaFlambe fought it from (7156, 2140),
9 off the frenzyfin, which woke on it 16:24:40.8 and swung from 2 every ~1.7 s; AlaFlambe died 16:25:00.9 (vet-resurrected
at 32 %), LayMore 16:25:13.1, then the frenzyfin turned on Logan 3 off and killed him in 2.7 s (-29, -33/-32 its spin,
-36; a potion between) at 16:25:16.6. Live team AlaFlambe and LayMore (a lemura, not a simulator pet): phoenix_incubus
(AlaFlambe, Bussin) stands in. Per seed: death and its time, Logan's lowest hits, his damage by source, the pet deaths,
the frenzyfin's wake (seconds in, on whom, from how far), the zoa's kill, the frenzyfin's swings on Logan by distance;
then the totals.

    python harness/sim/fight1625.py <seeds> [--wake S] [--no-frenzyfin] [--secs S] [--team T] [--log] [--harness DIR]

--wake S puts the frenzyfin on AlaFlambe S seconds in (live 6.8: 16:24:40.8) if it hasn't woken by itself: the
simulator's pets fight the zoa from beside it, 13+ off the frenzyfin, where live AlaFlambe stood 5 off the zoa and 9 off
the frenzyfin. --no-frenzyfin leaves it out (the zoa alone). --harness runs another checkout's runner and scenario (a
snapshot, with this simulator copied in) for a before/after comparison.
"""
import contextlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:]


def opt(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


HARNESS = os.path.abspath(opt("--harness")) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)


def seeds(arg):
    if "-" in arg:
        lo, hi = arg.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in arg.split(",")]


VALUED = {"--harness", "--secs", "--team", "--wake"}
POS = [a for i, a in enumerate(ARGS) if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in VALUED)]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
NO_FIN = "--no-frenzyfin" in ARGS
SECS = float(opt("--secs", 90.0))
WAKE = float(opt("--wake")) if "--wake" in ARGS else None
TEAM = opt("--team", "phoenix_incubus")     # live: AlaFlambe (phoenix) and LayMore (a lemura, no simulator pet)

import loop_hunt  # noqa: E402
import memory  # noqa: E402
import tamer  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load, select_level  # noqa: E402
from sim.world import World, cheb  # noqa: E402

EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--xp-farm", "--human", "off"]
START = (7164, 2146, -50)
PETS_AT = (7165, 2146)
ZOA, FIN = "giant combustive zoa", "greater frenzyfin"
SPAWNS = [(ZOA, (7153, 2144, -50)), (FIN, (7147, 2131, -50))]


def one(seed):
    sc = load("tidal_tomb")
    select_level(sc, "3")
    simpets.select(sc, TEAM, None, None)
    spawns = [s for s in SPAWNS if not (NO_FIN and s[0] == FIN)]
    sc["spawns"] = [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = list(START)
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pl.hits = pl.hits_max
    for p in w.pets():
        p.x, p.y = PETS_AT
    link.send(tamer.command("all guard me"))
    mobs = {m.key: m for m in w.mobs.values() if m.kind == "monster"}
    names = {pl.serial: "Logan", **{p.serial: p.name for p in w.pets()}}
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits, burst_id = [], [None]               # (t, source, kind, amount, distance from the source)
    orig_hurt, orig_burst = w.hurt, w._burst

    def burst(m, sp, tgt=None, at=None):
        burst_id[0] = sp.get("id")
        try:
            return orig_burst(m, sp, tgt, at)
        finally:
            burst_id[0] = None
    w._burst = burst

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind,
                         burst_id[0] if kind == "burst" and burst_id[0] else kind, round(before - victim.hits),
                         cheb(by.pos, pl.pos) if by is not None else None))
        return r
    w.hurt = hurt
    t0 = w.t
    low, wake, dead_t, fin_pet, fin_logan = [pl.hits], [None], [None], [99], [99]
    fin = mobs.get(FIN)
    world_tick = clock.on_advance
    ala = next((p for p in w.pets() if p.name == "AlaFlambe"), None)

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if fin is None:
            return
        live_pets = [p for p in w.pets() if p.alive and not p.ghost]
        if live_pets:
            fin_pet[0] = min(fin_pet[0], min(cheb(fin.pos, p.pos) for p in live_pets))
        if WAKE is not None and fin.target is None and w.t - t0 >= WAKE and ala is not None and ala.alive:
            fin.target, fin.threat = ala.serial, {ala.serial: 50}
            w._warm(fin, True)
        if wake[0] is None and fin.target is not None:
            on = w.mobs.get(fin.target)
            wake[0] = (round(w.t - t0, 1), names.get(fin.target, "?"), cheb(fin.pos, on.pos) if on else None)
        if fin.alive and fin.target is not None and pl.alive and not pl.ghost:
            fin_logan[0] = min(fin_logan[0], cheb(fin.pos, pl.pos))
        if dead_t[0] is None and (not pl.alive or pl.ghost):
            dead_t[0] = round(w.t - t0, 1)
    clock.on_advance = watch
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
    zoa = mobs.get(ZOA)
    return {"seed": seed, "dead": w.metrics["deaths"], "dead_at": dead_t[0], "low": round(low[0]),
            "taken": sum(h[3] for h in hits), "by": by, "pet_deaths": len(w.metrics["pet_deaths"]),
            "fin_wake": wake[0], "fin_pet_min": fin_pet[0], "fin_logan_min": fin_logan[0],
            "zoa_killed": zoa is not None and not zoa.alive,
            "fin_on_logan_d": sorted(h[4] for h in hits if h[1] == FIN and h[2] == "melee"),
            "patrols": sum("said \"All Patrol\"" in ln for ln in logl),
            "dips": sum(" dip: " in ln for ln in logl), "ducks": sum(" duck: " in ln for ln in logl),
            "outcome": outcome, "log": logl, "hits": hits}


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
    n = len(rows)
    if n > 1:
        woke = [r["fin_wake"] for r in rows if r["fin_wake"]]
        print(f"all {n}{' (no frenzyfin)' if NO_FIN else ''}{f' (woken at {WAKE} s)' if WAKE is not None else ''}: "
              f"deaths {sum(r['dead'] for r in rows)}, "
              f"runs with both pets dead {sum(r['pet_deaths'] >= 2 for r in rows)}, pet deaths "
              f"{sum(r['pet_deaths'] for r in rows)}, lowest hits median {sorted(r['low'] for r in rows)[n // 2]}, "
              f"damage on Logan {sum(r['taken'] for r in rows)} (the frenzyfin "
              f"{sum(v for r in rows for k, v in r['by'].items() if k.startswith(FIN))}, the zoa "
              f"{sum(v for r in rows for k, v in r['by'].items() if k.startswith(ZOA))}), the frenzyfin awake in "
              f"{len(woke)} (on a pet {sum(wk[1] != 'Logan' for wk in woke)}), the zoa killed "
              f"{sum(r['zoa_killed'] for r in rows)}, 'All Patrol' in {sum(r['patrols'] > 0 for r in rows)}, Logan's "
              f"nearest to the awake frenzyfin median {sorted(r['fin_logan_min'] for r in rows)[n // 2]}, min "
              f"{min(r['fin_logan_min'] for r in rows)}, runs within 3 {sum(r['fin_logan_min'] <= 3 for r in rows)}")
