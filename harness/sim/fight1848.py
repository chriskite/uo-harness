"""The 18:48 volt wisp on Mount Petram level 3 (hunt-20261214-174001-302b, capture session_20261214_173716,
2026-12-14) in the simulator (docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan
(2026-12-14)"). The live team (phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, Challenger
week, each of ours and the wisp where the capture had them, nothing else (the minotaurs 30 off on another player's
pets, the other players: left out), no respawns.

Live: 18:47:42.1 Logan at (5741, 2855) on 100 with both pets beside him on guard ('All Guard Me' 18:47:26), crawling
south; a volt wisp 0x00216B7E idle at (5739, 2870), 15 off. "volt wisp ... would see us before the pets at 11 tiles";
back to (5741, 2856), 'All Patrol' 18:47:44.9 to (5736, 2867) "at 14 tiles: the pets wake it, not us"; its first cast
18:47:47.39 on the pets, AlaFlambe at (5738, 2863) and Bussin at (5736, 2867) on it; the cover to (5747, 2856), 14 off,
out of its sight by our map (none of its shots at the pets reached him there); 18:47:57 "to a hurt pet: AlaFlambe (78%)
in reach from the volt wisp's shot, not a disease shooter: going in" back to (5741, 2859), 11 off; 18:48:00.97 its bolt
at all three of us, his shock -36 and "You have been shocked and cannot move!", 01.49 its spell -41 (AlaFlambe -38,
Bussin -30), a potion +53 at 02.15 (late behind the vet supplies' dclick), 04.37 the second shock -33, 04.94 the spell
-41: 100 -> 2 in 3.97 s, "LEAVING by the moongate: hits 2/100" 18:48:05, "held in place" 1.8 s. The replay starts at
18:47:47.3, the wisp awake on AlaFlambe, both pets on it, Logan at (5741, 2856) 14 off ('All Patrol' 2.4 s before).

Per seed: death, Logan's lowest hits, his damage by source, the most from the wisp in 4 s, his shocks, the seconds he
stood in its reach while it was awake, the walks to a hurt pet into its reach ("going in") and those held off it, the
cover walks (and those "not held by the pets"), 'All Patrol', the leaves; then the totals.

    python harness/sim/fight1848.py <seeds> [--land-p P] [--log] [--seconds S] [--harness DIR] [--set MODULE.NAME=VALUE ...]

--land-p: the wisp's share of casts that land on us (its scenario `land_p`, 0.2, fitted to the day's damage an hour);
1.0 is the live fight's own: a shot at us on every 3.4 s turn from 18:47:50 to 18:48:04.

--harness runs another checkout's runner (a snapshot, with this simulator and its data copied in) for a before/after
comparison; --set overrides a runner constant as run.py's does (main's runner on this data: --set
"aggro._BLIND={'witch harpy'}", its reach the scenario's `range` alone).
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


def seeds(arg):
    if "-" in arg:
        lo, hi = arg.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in arg.split(",")]


POS = [a for i, a in enumerate(ARGS)
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds", "--set", "--land-p"))]
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 40.0
LAND_P = float(ARGS[ARGS.index("--land-p") + 1]) if "--land-p" in ARGS else None

import crawl  # noqa: E402
import los  # noqa: E402
import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

for _s in SETS:
    _name, _value = _s.split("=", 1)
    _mod, _attr = _name.rsplit(".", 1)
    if not hasattr(importlib.import_module(_mod), _attr):
        raise SystemExit(f"--set {_s}: {_mod} has no {_attr}")
    setattr(importlib.import_module(_mod), _attr, ast.literal_eval(_value))

TEAM = "phoenix_incubus"                     # live: Bussin (incubus, body 141) and AlaFlambe (phoenix, body 832)
WEEK = "challenger"
WISP = "volt wisp"
ARRIVAL = (5699, 2801)                       # level 3's arrival, the live crawl's exit spot
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "off",
         "--leave-gate", "5690", "2885", "--pet", "Bussin", "--pet", "AlaFlambe"]
START = (5741, 2856)                         # Logan at 18:47:47.3, the capture's
PETS = {"Bussin": (5736, 2867), "AlaFlambe": (5738, 2863)}
AT = (5739, 2870)                            # the wisp, awake on AlaFlambe; it cast from there to the end
SPOKE = 2.4                                  # 'All Patrol' 18:47:44.9
GOING = re.compile(r"to a hurt pet: .*volt wisp.*: going in")
HELD = re.compile(r"to a hurt pet: .*is only in reach from the [^;]*volt wisp[^;]*'s shot; staying out of it")
COVER = re.compile(r"cover: the [^;]*volt wisp[^;]* shoots us here; to \(\d+, \d+\)")


def one(seed, secs=SECS, land_p=LAND_P):
    sc = load("petram", week=WEEK)
    if land_p is not None:
        sc["creatures"][WISP]["ranged"]["land_p"] = land_p
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = [{"key": WISP, "at": [AT[0], AT[1], 15], "respawn_s": [99999, 99999]}]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # where the capture had it
    sc["player"]["start"] = [START[0], START[1], 15]
    sc["others"] = {**(sc.get("others") or {}), "enabled": False}
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    walk = w.sight.walk
    pl.x, pl.y, pl.z = START[0], START[1], los.surface_z(walk, START[0], START[1], 15)
    pets = {p.name: p for p in w.pets()}
    wisp = next(m for m in w.mobs.values() if m.kind == "monster" and m.key == WISP)
    wisp.x, wisp.y, wisp.z = AT[0], AT[1], los.surface_z(walk, AT[0], AT[1], 15)
    for name, (x, y) in PETS.items():
        p = pets[name]
        p.x, p.y, p.z = x, y, los.surface_z(walk, x, y, 15)
        p.hits = p.hits_max
        p.mode, p.target = "guard", wisp.serial     # on it, 'All Guard Me' after the patrol taken
        w._warm(p, True)
    ala = pets["AlaFlambe"]
    wisp.target, wisp.threat = ala.serial, {ala.serial: 50}
    w._warm(wisp, True)
    w.speech_t = w.t - SPOKE
    said = []                                # the runner's pet commands: (t, text)
    speech0 = w._speech

    def speech_seen(p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        if text.startswith("all "):
            said.append((round(w.t, 2), text))
        speech0(p)
    w._speech = speech_seen
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []                                # (t, source, kind, amount)
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits)))
        return r
    w.hurt = hurt
    t0 = w.t
    low, shot, last = [pl.hits], [0.0], [w.t]
    pet_low = {n: 1.0 for n in pets}
    world_tick = clock.on_advance

    def in_reach() -> bool:
        r = wisp.spec["ranged"]
        return wisp.alive and wisp.warmode and cheb(wisp.pos, pl.pos) <= r.get("all_r", r["range"])

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        for n, p in pets.items():
            pet_low[n] = min(pet_low[n], p.pct() / 100 if p.alive else 0.0)
        if pl.alive and not pl.ghost and in_reach():
            shot[0] += w.t - last[0]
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
            loop.team.said_t = clock.monotonic() - SPOKE
            loop.spot = loop.fight_spot = ARRIVAL
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(loop.memory.con, loop.spot, args.crawl_depth_risk))
            loop.crawl.setup(loop.state())
            loop.start_visit(loop.state())
            t_end = w.t + secs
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
    for _, src, kind, n in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    burst = max((sum(o[3] for o in hits if o[1] == WISP and h[0] <= o[0] < h[0] + 4.0) for h in hits if h[1] == WISP),
                default=0)
    return {"seed": seed, "dead": w.metrics["deaths"], "low": round(low[0]), "taken": sum(h[3] for h in hits),
            "wisp": sum(h[3] for h in hits if h[1] == WISP), "burst4": burst, "by": by,
            "shocks": (w.metrics.get("shocks") or {}).get("logan", 0), "shot_s": round(shot[0], 1),
            "going_in": sum(GOING.search(ln) is not None for ln in logl),
            "held_off": sum(HELD.search(ln) is not None for ln in logl),
            "covers": sum(COVER.search(ln) is not None for ln in logl),
            "covers_unheld": sum(COVER.search(ln) is not None and "not held by the pets" in ln for ln in logl),
            "patrols": sum(x == "all patrol" for _, x in said),
            "leaves": sum("LEAVING" in ln for ln in logl),
            "pet_low": {n: round(v, 2) for n, v in pet_low.items()}, "wisp_dead": not wisp.alive,
            "said": " ".join(f"{x[4:].replace(' me', '').title()}{t - t0:.1f}" for t, x in said),
            "outcome": outcome, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    lows = sorted(r["low"] for r in rows)
    bursts = sorted(r["burst4"] for r in rows)
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, lowest hits median {lows[n // 2]} min {lows[0]} "
            f"(under 30: {sum(v < 30 for v in lows)}), damage on Logan {sum(r['taken'] for r in rows)} (mean "
            f"{sum(r['taken'] for r in rows) / n:.0f}; the wisp's {sum(r['wisp'] for r in rows)}), most from the wisp in "
            f"4 s: median {bursts[n // 2]} max {bursts[-1]} (60+: {sum(b >= 60 for b in bursts)}), shocks on him "
            f"{sum(r['shocks'] for r in rows)}, seconds in its reach awake mean {sum(r['shot_s'] for r in rows) / n:.1f}, "
            f"'going in' {sum(r['going_in'] for r in rows)}, held off {sum(r['held_off'] for r in rows)}, covers "
            f"{sum(r['covers'] for r in rows)} (not held by the pets {sum(r['covers_unheld'] for r in rows)}), 'All "
            f"Patrol's {sum(r['patrols'] for r in rows)}, leaves {sum(r['leaves'] for r in rows)}, the wisp dead "
            f"{sum(r['wisp_dead'] for r in rows)}, pets' lowest median "
            f"{ {k: sorted(r['pet_low'][k] for r in rows)[n // 2] for k in rows[0]['pet_low']} }; by source "
            f"{dict(sorted(tot.items(), key=lambda kv: -kv[1]))}")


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
