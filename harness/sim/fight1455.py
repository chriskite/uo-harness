"""The 14:55 witch harpies on Mount Petram level 3 (hunt-20261214-145316-4913, capture session_20261214_103906,
2026-12-14) in the simulator (docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)"). The live team
(phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, Challenger week (Mount Petram is the
week's Challenger dungeon), each of ours and theirs where the capture had it, no respawns.

Live (--at 1455, the default): 14:55:25.4 Logan at (5690, 2823, 35) on 100 hits by the living earth's corpse, the pets
beside him at (5689, 2822) ('All Guard Me' 14:55:21.4); a witch harpy 0x001EB201 at (5691, 2833) took its war flag
then, 10 off him, 11 off the pets [INFERENCE: on him, the nearest: its bolts went to him]; here it stands from the start
on (5691, 2831), where it cast from 14:55:29.9 to the end (the simulator's casters stand). Four cover walks ended 13
off it ("out of its shot": the runner's caster reach 12, its 14), two vet channels on himself and two potions there;
its numbers on him 35, 33, 29, 31 (and the pets beside him in its area). 14:55:38.0 a second witch harpy 0x001EB2A6
came into view idle at (5701, 2813), 9 off him [INFERENCE: a respawn]; the duck took him back behind the pets, the next
cover back to (5692, 2818) in its sight, its war flag 14:55:40.2; 'All Kill' at it 14:55:43.1 took the pets off the
first (14 % then, alive to the end). 14:55:43.3-46.0 the two took him 100 -> 4 (31, 33, 32), "LEAVING by the moongate:
hits 4/100" 14:55:46.
--at 1358: 13:58:55.8 (hunt-20261214-125733-04ed) Logan at (5715, 2803, 35) on 100, just arrived by a cover walk "out
of its shot" (from a third harpy's, 12 off on another player: left out), 13 and 14 off the witch harpies 0x001DF07F at
(5702, 2814) and 0x001DFDF2 at (5701, 2814), both awake, the pets at (5711, 2807) on the first [INFERENCE: both on the
pets, the nearer at their flags; 'All Guard Me' 13:58:32]; live two vet channels on himself and a potion there, 100 ->
71 -> 100 -> 65 -> 37 -> 4 by 13:59:07 (29, 35, 28, 33).

Per seed: death, Logan's lowest hits, his damage by source, the seconds he stood in an awake harpy's reach and sight,
the vet channels he began on himself in one's, the cover walks, the 'All Kill's, the leaves; then the totals.

    python harness/sim/fight1455.py <seeds> [--at 1455|1358] [--sighted] [--log] [--seconds S] [--harness DIR]
                                    [--set MODULE.NAME=VALUE ...]

--sighted: the harpy's spells need our map's line of sight (the scenario's: they don't, `sight` false).

--harness runs another checkout's runner (a snapshot, with this simulator and its data copied in) for a before/after
comparison; --set overrides a runner constant as run.py's does.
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
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds", "--set", "--at"))]
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 40.0
AT = ARGS[ARGS.index("--at") + 1] if "--at" in ARGS else "1455"
SIGHTED = "--sighted" in ARGS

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
HARPY = "witch harpy"
COVER_TO = re.compile(r"cover: the [^;]*witch harpy[^;]* shoots us here; to \((\d+), (\d+)\), \d+ steps, out of its shot")
ARRIVAL = (5699, 2801)                       # level 3's arrival, the live crawl's exit spot ("the hunt: arrival ...")
# the live command's; --pet: the live roster (taken at the run's start beside him)
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "off",
         "--leave-gate", "5690", "2885", "--pet", "Bussin", "--pet", "AlaFlambe"]
# start: Logan (x, y, z); pets: name -> (x, y, z); awake: (x, y, z, its target: "Logan" or a pet's name), the pets on
# the first;
# late: (x, y, z, seconds in) idle, into view then; spoke: the runner's last pet command that long before. Each z the
# map's surface there (los.surface_z; the capture's own z of Logan is stale)
LAYOUTS = {
    "1455": {"start": (5690, 2823, 35), "pets": {"Bussin": (5689, 2822, 35), "AlaFlambe": (5689, 2822, 35)},
             "awake": [(5691, 2831, 30, "Logan")], "late": [(5701, 2813, 35, 12.6)], "spoke": 4.0},
    "1358": {"start": (5715, 2803, 35), "pets": {"Bussin": (5711, 2807, 35), "AlaFlambe": (5711, 2807, 35)},
             "awake": [(5702, 2814, 35, "Bussin"), (5701, 2814, 35, "AlaFlambe")], "late": [], "spoke": 23.8},
}


def one(seed, secs=SECS, at=AT, sighted=SIGHTED):
    lay = LAYOUTS[at]
    sc = load("petram", week=WEEK)
    if sighted:                                  # the harpy's spells by our map's sight (the scenario: none needed)
        sc["creatures"][HARPY]["ranged"].pop("sight", None)
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = [{"key": HARPY, "at": [x, y, z], "respawn_s": [99999, 99999]} for x, y, z, _ in lay["awake"]]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = list(lay["start"])
    sc["others"] = {**(sc.get("others") or {}), "enabled": False}
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, (x, y, z) in lay["pets"].items():
        p = pets[name]
        p.x, p.y, p.z = x, y, z
        p.hits = p.hits_max
    harpies = sorted((m for m in w.mobs.values() if m.kind == "monster"), key=lambda m: m.pos)
    for m, (x, y, z, on) in zip(harpies, sorted(lay["awake"])):
        m.x, m.y, m.z = x, y, z
        tgt = pl if on == "Logan" else pets[on]
        m.target, m.threat = tgt.serial, {tgt.serial: 50}
        w._warm(m, True)
    first = next(m for m in harpies if m.pos[:2] == lay["awake"][0][:2])
    for p in pets.values():
        p.mode, p.target = "guard", first.serial     # on the layout's first harpy, 'All Guard Me' taken
        w._warm(p, True)
    for x, y, z, due in lay["late"]:                 # spawned then (World's respawn), never before
        w.spawns.append({"key": HARPY, "at": [x, y, z], "respawn_s": [99999, 99999], "mob": None})
        w.spawn_due.append((w.t + due, len(w.spawns) - 1))
    w.speech_t = w.t - lay["spoke"]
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
    hits = []                                # (t, source, kind, amount, distance from the source)
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits),
                         cheb(by.pos, pl.pos) if by is not None else None))
        return r
    w.hurt = hurt
    t0 = w.t
    low, shot, last = [pl.hits], [0.0], [w.t]
    vet_shot = []                            # (t) of each channel he began on himself in an awake harpy's shot
    covers_in = [0]                          # cover walks to a tile in an awake harpy's reach and sight
    world_tick = clock.on_advance

    def in_shot() -> bool:
        return any(m.kind == "monster" and m.key == HARPY and m.alive and m.warmode
                   and cheb(m.pos, pl.pos) <= m.spec["ranged"]["range"] and w._shot_sees(m, pl, m.spec["ranged"])
                   for m in w.mobs.values())

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if pl.alive and not pl.ghost and in_shot():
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
            loop.team.said_t = clock.monotonic() - lay["spoke"]
            # the live runner crawled (--crawl) from level 3's arrival: its idle holds while the pets fight, no walk
            # back to a fight spot
            loop.spot = loop.fight_spot = ARRIVAL
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(loop.memory.con, loop.spot, args.crawl_depth_risk))
            loop.crawl.setup(loop.state())
            loop.start_visit(loop.state())
            vet0 = loop.team.vet

            def vet(st, *a, **kw):
                mark = len(out.getvalue())
                r = vet0(st, *a, **kw)
                if r and ": us at " in out.getvalue()[mark:] and in_shot():
                    vet_shot.append(round(w.t - t0, 1))
                return r
            loop.team.vet = vet
            cover0 = loop.team.cover

            def cover(st, *a, **kw):
                """A cover walk "out of its shot" whose tile is within an awake harpy's reach and sight (its sight
                as the scenario has it: `sight` false, none needed) as it began (the live four ended 13 off the first:
                the runner's caster reach 12, its 14)."""
                mark = len(out.getvalue())
                r = cover0(st, *a, **kw)
                if r and (m := COVER_TO.search(out.getvalue()[mark:])) is not None:
                    x, y = int(m.group(1)), int(m.group(2))
                    z = los.surface_z(w.sight.walk, x, y, pl.z)
                    covers_in[0] += any(h.key == HARPY and h.alive and h.warmode
                                        and cheb(h.pos, (x, y)) <= h.spec["ranged"]["range"]
                                        and (h.spec["ranged"].get("sight") is False
                                             or w.sight.can_see((h.x, h.y, h.z), (x, y, z))) for h in w.mobs.values())
                return r
            loop.team.cover = cover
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
    for _, src, kind, n, _d in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    burst = max((sum(o[3] for o in hits if o[1] == HARPY and h[0] <= o[0] < h[0] + 4.0) for h in hits
                 if h[1] == HARPY), default=0)
    return {"seed": seed, "dead": w.metrics["deaths"], "low": round(low[0]), "taken": sum(h[3] for h in hits),
            "harpy": sum(h[3] for h in hits if h[1] == HARPY), "burst4": burst, "by": by,
            "shot_s": round(shot[0], 1), "vet_shot": vet_shot,
            "covers": sum(COVER_TO.search(ln) is not None for ln in logl), "covers_in_reach": covers_in[0],
            "kills": sum(x == "all kill" for _, x in said),
            "leaves": sum("LEAVING" in ln for ln in logl),
            "said": " ".join(f"{x[4:].replace(' me', '').title()}{t - t0:.1f}" for t, x in said),
            "outcome": outcome, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    lows = sorted(r["low"] for r in rows)
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, lowest hits median {lows[n // 2]} min {lows[0]} "
            f"(under 30: {sum(v < 30 for v in lows)}), damage on Logan {sum(r['taken'] for r in rows)} (mean "
            f"{sum(r['taken'] for r in rows) / n:.0f}; the harpies' {sum(r['harpy'] for r in rows)}), most from the "
            f"harpies in 4 s: median {sorted(r['burst4'] for r in rows)[n // 2]} max {max(r['burst4'] for r in rows)}, "
            f"seconds in an awake harpy's shot mean {sum(r['shot_s'] for r in rows) / n:.1f}, vet channels on himself "
            f"in one's shot {sum(len(r['vet_shot']) for r in rows)}, covers {sum(r['covers'] for r in rows)} (ending "
            f"in an awake harpy's reach and sight {sum(r['covers_in_reach'] for r in rows)}), "
            f"'All Kill's {sum(r['kills'] for r in rows)}, leaves {sum(r['leaves'] for r in rows)}; by source "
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
