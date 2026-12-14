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

`--at 0032`: the 00:32 pass instead (hunt-20261214-003132-87b9, 2026-12-14 00:32:25-37, the same capture; docs/NOTES.md
"Mount Petram: the four live strip passes of 2026-12-14"): Logan at (5549, 2779, 15) on 100 hits after a loot, the pets
beside him (Bussin (5549, 2780), AlaFlambe (5549, 2782), both 100 %), the last speech the "All Guard Me" 6.4 s before the
walk's "All Follow Me"; the four idols where the capture had them that pass, idle, each woken by the world alone (no
WAKES). Live: the walk round the south-east broken idol (1-4 off) on follow, three volleys on Logan (2, 3 and 2 bolts,
-97 in all), "attacked 4 steps from it; through it now", a potion 73 -> 100, on level 2 at 30/100 4.2 s after the first
number.

Every run is the week's Challenger week (scenario.load(week="challenger"): Mount Petram is this week's Challenger
dungeon; docs/NOTES.md "The week's Challenger and Sanctuary dungeons").

Per seed: death, through the strip (on level 2), Logan's lowest hits, the damage on him by source, his hits at the step
through, the seconds from the first idol number on him to the teleport, the seconds he stood alive on level 1 in an
awake idol's shot (within its 12 and its sight), the cover walks, the pets left on level 1, the runner's pet commands on
the walk ("G" 'All Guard Me', "F" 'All Follow Me', seconds from the start); then the totals.

    python harness/sim/fight2017.py <seeds> [--at 2017|0032] [--lost-follow] [--log] [--seconds S] [--harness DIR]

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
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds", "--at"))]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECONDS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 90.0
LOST_FOLLOW = "--lost-follow" in ARGS
AT = ARGS[ARGS.index("--at") + 1] if "--at" in ARGS else "2017"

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
WEEK = "challenger"                          # Mount Petram is the week's Challenger dungeon (2026-12-14)
AREA = [5502, 2750, 5643, 2830]              # level 1
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "off"]
STRIP = (5517, 2780)
LAYOUTS = {
    # 20:16:53.6: the pets on guard beside him (the live "All Guard Me" taken), all idle (no war flag); each idol's war
    # flag live, seconds after 20:16:53.6, and whom it went for (its volley's or casts' victim, the pets' swings on it):
    # (IDOLS index, seconds, "Logan" or a pet's name), each woken then if the world hasn't; a speech 0.27 s before (the
    # live "All Guard Me" before the walk's "All Follow Me")
    "2017": {"start": (5543, 2788, 15), "pet_mode": "guard", "spoke_ago_s": 0.27,
             "pets": {"AlaFlambe": ((5543, 2789, 15), 0.98), "Bussin": ((5542, 2787, 15), 0.96)},
             "idols": [("watcher idol", (5524, 2780, 0)), ("broken idol", (5513, 2783, 7)),
                       ("watcher idol", (5511, 2792, 10)), ("broken idol", (5526, 2794, 2))],
             "wakes": [(3, 3.46, "Bussin"), (0, 4.12, "AlaFlambe"), (1, 6.25, "Logan"), (2, 6.87, "Logan")]},
    # 00:32:25.19 (the walk's "All Follow Me"): the pets beside him, the idols idle where the capture had them
    # (0x0015E2B5, 0x0015CA81, 0x0015C687, 0x0015E1AD), the last speech the "All Guard Me" at 00:32:18.79
    "0032": {"start": (5549, 2779, 15), "pet_mode": "guard", "spoke_ago_s": 6.4,
             "pets": {"Bussin": ((5549, 2780, 15), 1.0), "AlaFlambe": ((5549, 2782, 15), 1.0)},
             "idols": [("watcher idol", (5526, 2782, 2)), ("broken idol", (5512, 2783, 7)),
                       ("watcher idol", (5511, 2792, 10)), ("broken idol", (5528, 2794, 0))],
             "wakes": []},
}
IDOL_KEYS = ("watcher idol", "broken idol")
SHOT_R = 12                                  # the idols' reach (scenario ranged_observed range, the volley's reach)


class Stop(BaseException):
    """The replay's end (Logan dead, on level 2 a while, or SECONDS gone): out through the runner, past its excepts."""


def one(seed, lost_follow=LOST_FOLLOW, at=AT):
    L = LAYOUTS[at]
    START, PETS, IDOLS, WAKES, SPOKE_AGO_S = L["start"], L["pets"], L["idols"], L["wakes"], L["spoke_ago_s"]
    sc = load("petram", week=WEEK)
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
        p.mode = L["pet_mode"]               # the live "All Guard Me" before the walk, taken
    said = []                                # the runner's pet commands: (t, "G" / "F")
    speech0 = w._speech

    def speech_seen(p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        if text in ("all guard me", "all follow me"):
            said.append((w.t, text))
        speech0(p)
    w._speech = speech_seen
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
    pet_hits = {}                            # pet name -> idol damage on it
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits)))
        elif victim.kind == "pet" and by is not None and by.key in IDOL_KEYS and before != victim.hits:
            pet_hits[victim.name] = pet_hits.get(victim.name, 0) + round(before - victim.hits)
        return r
    w.hurt = hurt
    low, shot, last, t0, down, at_step = [pl.hits], [0.0], [w.t], w.t, [None], [None]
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
            if down[0] is None:
                at_step[0] = pl.hits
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
    idol = [h for h in hits if h[1] in IDOL_KEYS and (down[0] is None or h[0] <= down[0])]
    left = [p.name for p in pets.values() if p.alive and not p.ghost and p.y <= AREA[3]] if down[0] is not None else []
    return {"seed": seed, "dead": w.metrics["deaths"], "through": down[0] is not None,
            "s": round((down[0] or w.t) - t0, 1), "low": round(low[0]), "taken": sum(h[3] for h in hits), "by": by,
            "idol": sum(h[3] for h in idol), "pets_idol": pet_hits,
            "step_hits": None if at_step[0] is None else round(at_step[0]),
            "shot_to_tp": round(down[0] - idol[0][0], 1) if down[0] is not None and idol else None,
            "shot_s": round(shot[0], 1), "covers": sum(" cover: the " in ln and "; to (" in ln for ln in logl),
            "left": left, "said": " ".join(f"{'G' if x == 'all guard me' else 'F'}{t - t0:.1f}" for t, x in said),
            "cmds": [(round(t - t0, 2), "G" if x == "all guard me" else "F") for t, x in said],
            "first_idol_s": round(idol[0][0] - t0, 2) if idol else None,
            "throttled": w.metrics["speech_throttled"], "why": why, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    thr = [r for r in rows if r["through"]]
    tp = sorted(r["shot_to_tp"] for r in thr if r["shot_to_tp"] is not None)
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, through {len(thr)}, "
            f"lowest hits median {sorted(r['low'] for r in rows)[n // 2]} min {min(r['low'] for r in rows)} (under 50: "
            f"{sum(r['low'] < 50 for r in rows)}), "
            f"damage on Logan {sum(r['taken'] for r in rows)} (mean {sum(r['taken'] for r in rows) / n:.0f}), "
            f"from the idols to the step mean {sum(r['idol'] for r in rows) / n:.0f} median "
            f"{sorted(r['idol'] for r in rows)[n // 2]} max {max(r['idol'] for r in rows)}, "
            f"on the pets {sum(sum(r['pets_idol'].values()) for r in rows)}, "
            f"hits at the step median {sorted(r['step_hits'] for r in thr)[len(thr) // 2] if thr else None}, "
            f"seconds to the teleport median {sorted(r['s'] for r in thr)[len(thr) // 2] if thr else None}, from the "
            f"first idol number median {tp[len(tp) // 2] if tp else None} (n {len(tp)}), "
            f"pets left on level 1 {sum(len(r['left']) for r in rows)} (runs {sum(bool(r['left']) for r in rows)}), "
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
