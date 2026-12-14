"""The 20:17 death on Mount Petram level 1 (hunt-20261213-201609-79f4, a level 3 run on its walk in; capture
session_20261213_201000, 2026-12-13) in the simulator (docs/NOTES.md "Mount Petram: dead to the idols at level 1's
strip"). The live team (phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, the walk in's first
leg (HuntLoop.walk_in_legs) to the north strip (5517, 2780) from where it started at 20:16:53.6, the four idols round the
strip where the capture had them (scenario `watcher idol` / `broken idol`: their casts, volleys and hold), idle, no
respawns, each woken (if the world hasn't) when its war flag came live and onto whom it went for (WAKES); an error out of the walk goes to HuntLoop.on_error (the escape), as the runner's main does.

Live: Logan at (5543, 2788, 15) on 100 hits after a loot, AlaFlambe (98 %) and Bussin (96 %) beside him on guard: the
runner's "All Guard Me" at 20:16:53.33 and its "All Follow Me" 0.27 s later, which the server ignored ("Ignoring speech
request (speech throttle)"; World.SPEECH_THROTTLE_S): the replay's world took a speech 0.27 s before its start. The pets
fought the idols by the way (the broken idol at (5526, 2794) woke 20:16:57 with Logan 7 off), "waiting for the pets
(Bussin at 9)" 2 tiles from the strip, then "attacked on the way in; the pets guard": Logan stood 8 s at (5518, 2782)
5-11 tiles from all four, their casts and two volleys, 100 -> 0 with one potion, dead at 20:17:08.55.

Per seed: death, through the strip (on level 2), Logan's lowest hits, the damage on him by source, the seconds he stood
alive on level 1 in an awake idol's shot (within its 12 and its sight), the cover walks; then the totals.

    python harness/sim/fight2017.py <seeds> [--lost-follow] [--log] [--seconds S] [--harness DIR]

--lost-follow: the walk's first "All Follow Me" is lost whenever it comes (live it was, to the speech throttle; the
runner since spaces its commands, Team.say's SAY_GAP_S): the pets guarding into the idols and the wait at the strip in
their shots, as live.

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


POS = [a for i, a in enumerate(ARGS)
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds"))]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECONDS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 90.0
LOST_FOLLOW = "--lost-follow" in ARGS

import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

TEAM = "phoenix_incubus"
AREA = [5502, 2750, 5643, 2830]              # level 1
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "off"]
START = (5543, 2788, 15)
STRIP = (5517, 2780)
PETS = {"AlaFlambe": ((5543, 2789, 15), 0.98), "Bussin": ((5542, 2787, 15), 0.96)}
# where the capture had them at 20:16:53-56, all idle (no war flag)
IDOLS = [("watcher idol", (5524, 2780, 0)), ("broken idol", (5513, 2783, 7)), ("watcher idol", (5511, 2792, 10)),
         ("broken idol", (5526, 2794, 2))]
# each idol's war flag live, seconds after 20:16:53.6, and whom it went for (its volley's or casts' victim, the pets'
# swings on it): (IDOLS index, seconds, "Logan" or a pet's name). Here each wakes then, if the world hasn't woken it
WAKES = [(3, 3.46, "Bussin"), (0, 4.12, "AlaFlambe"), (1, 6.25, "Logan"), (2, 6.87, "Logan")]
SPOKE_AGO_S = 0.27                           # the live "All Guard Me" before the walk's "All Follow Me"
SHOT_R = 12                                  # the idols' reach (scenario ranged_observed range, the volley's reach)


class Stop(BaseException):
    """The replay's end (Logan dead, on level 2 a while, or SECONDS gone): out through the runner, past its excepts."""


def one(seed, lost_follow=LOST_FOLLOW):
    sc = load("petram")
    simpets.select(sc, TEAM, None, None)
    sc["area"] = list(AREA)
    sc["spawns"] = [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at in IDOLS]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = list(START)
    sc["others"] = {**(sc.get("others") or {}), "enabled": False}
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, ((x, y, z), frac) in PETS.items():
        p = pets[name]
        p.x, p.y, p.z = x, y, z
        p.hits = p.hits_max * frac
        p.mode = "guard"                     # the live "All Guard Me" at 20:16:53.33, taken
    w.speech_t = w.t - SPOKE_AGO_S
    if lost_follow:
        speech, lost = w._speech, []

        def first_follow_lost(p):
            from world.parsers import parse_packet
            if not lost and (parse_packet("c2s", p).get("text") or "").strip().lower() == "all follow me":
                lost.append(w.t)
                w.metrics["speech_throttled"] += 1
                w._sys("Ignoring speech request (speech throttle).")
                return
            speech(p)
        w._speech = first_follow_lost
    idols = [m for m in w.mobs.values() if m.kind == "monster"]
    for m in idols:
        key, at = min(((k, a) for k, a in IDOLS if k == m.key), key=lambda ka: cheb(m.pos, ka[1]))
        m.x, m.y, m.z = at
        m.home = at
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10) + ["--memory", db, "--seed", str(seed)])
    hits = []                                # (t, source, kind, amount)
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits)))
        return r
    w.hurt = hurt
    low, shot, last, t0, down = [pl.hits], [0.0], [w.t], w.t, [None]
    wakes = list(WAKES)
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if pl.ghost or not pl.alive or w.t - t0 > SECONDS:
            raise Stop()
        while wakes and w.t - t0 >= wakes[0][1]:
            i, _s, on = wakes.pop(0)
            m = next(m for m in idols if m.spawn == i)
            who = pl if on == "Logan" else pets[on]
            if m.alive and not m.warmode and pl.y <= AREA[3]:
                m.target, m.threat = who.serial, {who.serial: 50}
                w._warm(m, True)
        if pl.y > AREA[3]:
            down[0] = down[0] or w.t
            if w.t - down[0] > 3.0:
                raise Stop()
        elif any(m.alive and m.warmode and cheb(m.pos, pl.pos) <= SHOT_R and w.can_see(m, pl) for m in idols):
            shot[0] += w.t - last[0]
        last[0] = w.t
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    why = None
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.team.said_t = clock.monotonic() - SPOKE_AGO_S     # its own "All Guard Me" (Team.say's SAY_GAP_S)
            try:
                try:
                    loop.walk_in_legs([STRIP])
                except Abort as e:
                    why = str(e)[:90]
                    loop.on_error(e)
                while True:                  # through, or the runner gone: the world runs on to the replay's end
                    clock.advance(0.25)
            except Stop:
                pass
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, kind, n in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    return {"seed": seed, "dead": w.metrics["deaths"], "through": down[0] is not None,
            "s": round((down[0] or w.t) - t0, 1), "low": round(low[0]), "taken": sum(h[3] for h in hits), "by": by,
            "shot_s": round(shot[0], 1), "covers": sum(" cover: the " in ln and "; to (" in ln for ln in logl),
            "throttled": w.metrics["speech_throttled"], "why": why, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, through {sum(r['through'] for r in rows)}, "
            f"lowest hits median {sorted(r['low'] for r in rows)[n // 2]} (under 50: {sum(r['low'] < 50 for r in rows)}), "
            f"damage on Logan {sum(r['taken'] for r in rows)} (mean {sum(r['taken'] for r in rows) / n:.0f}), "
            f"seconds in an idol's shot {sum(r['shot_s'] for r in rows):.1f} (mean "
            f"{sum(r['shot_s'] for r in rows) / n:.1f}), covers {sum(r['covers'] for r in rows)}, speech throttled "
            f"{sum(r['throttled'] for r in rows)}, errors {sum(r['why'] is not None for r in rows)}; by source "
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
