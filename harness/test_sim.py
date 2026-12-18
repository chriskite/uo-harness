"""Tests of the Mausoleum simulator (harness/sim/, docs/SIM.md).

The world on the real map (walls, sight), its mechanics as the runner meets them through SimLink and
the client's world model, and an end-to-end hunt of the unmodified --pets runner on virtual time.
Skips when the install's map files are absent (another computer).

Run: python harness/test_sim.py
"""
import collections
import contextlib
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
import oxygen  # noqa: E402
import pathfind  # noqa: E402
import tamer  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import bard_chance, bard_eff, bard_secs, load, play  # noqa: E402
from sim.world import Mob, World, cheb as sim_cheb  # noqa: E402

FAILURES = []
WALL_FROM, WALL_TO = (5266, 648, 0), (5265, 657, 0)     # live: "Target cannot be seen." (a stone wall at 5265,656)
SEEN_FROM = (5268, 661, 0)                              # live: Discordance at the same corpse purger, answered
FLOOR = (5266, 648)                                     # walkable; south of it is floor, the wall is at 5265,656


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def world_with(spawns, seed=1, start=FLOOR, others=False, team=None, bestiary=None):
    sc = load()
    if team or bestiary:
        from sim import pets
        pets.select(sc, team, bestiary)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0   # the tests place each monster on its tile
    sc["player"]["start"] = [start[0], start[1], 0]
    if others:
        sc["others"] = {**sc["others"], "enabled": True, "arrive_per_h": 0.0,   # the test places its own (add_other)
                        "unseen": {}}                                         # and its monsters stay
    return World(sc, seed=seed)


def link_for(world, epoch=1_800_000_000.0):
    clock = simclock.SimClock(epoch=epoch)
    return SimLink(world, clock), clock


def test_clock():
    print("== the virtual clock stands in for the runner's time ==")
    import agent_link
    c = simclock.SimClock(epoch=1_800_000_000.0)
    ticks = []
    c.on_advance = ticks.append
    patched = simclock.install(c)
    try:
        t0 = agent_link.time.monotonic()
        agent_link.time.sleep(2.5)
        check("sleep advances the clock, not the wall", agent_link.time.monotonic() - t0 == 2.5 and ticks == [2.5])
        check("time() is the run's epoch plus elapsed", agent_link.time.time() == 1_800_000_002.5)
        check("the harness modules are patched (agent_link, tamer)", agent_link in patched and tamer in patched)
    finally:
        simclock.uninstall(patched)
    import time
    check("uninstall restores the real module", agent_link.time is time)


def test_geometry():
    print("== walls and sight from the map, as the live server answered ==")
    w = world_with([])
    check("a wall blocks sight where the live server said 'Target cannot be seen.'",
          not w.sight.can_see(WALL_FROM, WALL_TO))
    check("the live server's accepted target is in sight", w.sight.can_see(SEEN_FROM, WALL_TO))
    link, clock = link_for(w)
    pl = w.player
    x, y = pl.x, pl.y
    for d in (4, 4):                             # turn (already facing north: a turn first), then step south
        link.send(actions.walk(d, run=True))
    check("a step on the floor is confirmed and moves us", (pl.x, pl.y) == (x, y + 1)
          and link.state()["movement"]["pos"][:2] == [x, y + 1], str(pl.pos))
    w2 = world_with([], start=(5265, 655))
    link2, _ = link_for(w2)
    for d in (4, 4):
        link2.send(actions.walk(d, run=True))
    check("a step into the wall is denied (0x21) and we stay", (w2.player.x, w2.player.y) == (5265, 655)
          and w2.metrics["denied_steps"] == 1, str(w2.player.pos))


def test_shove():
    print("== mobiles in the way: shoved through at full stamina (-10), refused below it; stamina's step cost and regen ==")
    # user 2026-10-22: "in Outlands I can run through mobs when I have full stamina, and they block me when I don't";
    # the captures (sim/shove_scan.py): "You shove something out of the way." and 25 -> 15 at each shove into a monster,
    # a point every 15 steps, a point back every 2.04 s, a Total Refresh to full
    bats = [{"key": "vampire bat", "at": [5266, 647, 0]}, {"key": "vampire bat", "at": [5266, 646, 0]}]
    w = world_with(bats)
    link, clock = link_for(w)
    pl = w.player
    for p in w.pets():
        p.mode = "stay"
    for m in w.mobs.values():
        if m.kind == "monster":
            m.next_step = 1e9                      # they stand where placed
    seq = iter(range(1, 255))

    def step(d):
        link.send(actions.walk(d, run=True, seq=next(seq)))
    step(0)                                        # facing north already: a step into the first bat at 25/25
    first = (pl.pos[:2], pl.stam, w.metrics["shoves"],
             any(e.get("cliloc") == 1019042 for e in link.events))
    step(0)                                        # the second bat at 15/25
    refused = (pl.pos[:2], pl.stam, w.metrics["denied_steps"])
    clock.advance(2.1)
    regen = pl.stam
    refresh = next(s for s, it in w.items.items() if it.get("kind") == "refresh_potion")
    left = w.items[refresh]["amount"]
    link.send(actions.dclick(refresh))
    drank = (pl.stam, w.items[refresh]["amount"])
    step(0)
    through = (pl.pos[:2], pl.stam)
    check("at 25/25 a step into a bat goes through: the cliloc, stamina 15",
          first == ((5266, 647), 15, 1, True), str(first))
    check("at 15/25 a step into the next bat is refused (0x21) and we stay", refused == ((5266, 647), 15, 1),
          str(refused))
    check("a point back after 2.04 s", regen == 16, str(regen))
    check("a Total Refresh: stamina to full, one potion fewer", drank == (25, left - 1), str(drank))
    check("...and the bat is shoved through again", through == ((5266, 646), 15), str(through))
    w2 = world_with([{"key": "vampire bat", "at": [5266, 647, 0]}])
    link2, clock2 = link_for(w2)
    for p in w2.pets():
        p.mode = "stay"
    for m in w2.mobs.values():
        if m.kind == "monster":
            m.next_step = 1e9
    s2 = iter(range(1, 255))
    for _ in range(15):                            # west and back, a turn before each step
        for d in ((6, 6) if w2.player.x == 5266 else (2, 2)):
            link2.send(actions.walk(d, run=True, seq=next(s2)))
    after15 = (w2.player.pos[:2], w2.player.stam)
    if w2.player.x != 5266:
        for d in (2, 2):
            link2.send(actions.walk(d, run=True, seq=next(s2)))
    for d in (0, 0):
        link2.send(actions.walk(d, run=True, seq=next(s2)))
    check("15 steps on foot cost a point (24/25), and at 24/25 the bat blocks",
          after15[1] == 24 and w2.player.pos[:2] == (5266, 648) and w2.metrics["shoves"] == 0,
          f"{after15} then {w2.player.pos} shoves {w2.metrics['shoves']}")
    gr = next(p for p in w2.pets() if (p.x, p.y) == (5267, 648))
    for d in (2, 2):                               # east, onto GraveRobber's tile, at 24/25
        link2.send(actions.walk(d, run=True, seq=next(s2)))
    check("our own pet doesn't block, below full stamina too (live 244 of 255), and costs nothing",
          w2.player.pos[:2] == gr.pos[:2] and w2.player.stam == 24 and w2.metrics["shoves"] == 0,
          f"{w2.player.pos} {gr.name} {gr.pos} stam {w2.player.stam}")


def test_aggro():
    print("== monsters aggro within range and sight; guarding pets take it ==")
    behind = world_with([{"key": "corpse purger", "at": [5265, 657, 0]}])
    link, clock = link_for(behind)
    clock.advance(3.0)
    m = next(m for m in behind.mobs.values() if m.kind == "monster")
    check("a monster 9 tiles off behind a wall doesn't aggro", m.target is None, str(m.target))
    open_ = world_with([{"key": "shade wolf", "at": [5266, 654, 0]}])
    link, clock = link_for(open_)
    link.send(tamer.command("all guard me"))
    clock.advance(4.0)                         # the scenario's wake delay, 1.5-3 s after first sight
    m = next(m for m in open_.mobs.values() if m.kind == "monster")
    pets = {p.serial for p in open_.pets()}
    check("one 6 tiles off in the open aggroes, on a guarding pet", m.target in pets, str(m.target))
    clock.advance(10.0)
    check("the pets fight it ('-N' over it) and it fights back", m.hits < m.hits_max
          and sum(open_.metrics["pet_damage_taken"].values()) > 0, f"{m.hits}/{m.hits_max}")


def discord(link, m):
    """Discordance at `m` through the client: the skill, then the cursor answered with it."""
    import combat
    link.send(actions.use_skill(tamer.SKILL_DISCORD))
    st = link.state()
    link.send(combat.target_mobile(st["world"]["target"], m.serial, st["world"]["mobiles"][f"0x{m.serial:08X}"]))


def test_aggro_rules():
    print("== a monster goes for whichever of us it sees first, a guarding Tank behind us drawing it at "
          "tank_draw; our act pulls it only before the pets hit ==")
    results = {}
    for where, ys, draw in (("behind", 646, 0.0), ("behind, Tank draw", 646, 1.0), ("between", 650, 0.0)):
        w = world_with([{"key": "shade wolf", "at": [5266, 654, 0]}])
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.spec = {**m.spec, "aggro_range": 7}                   # we at 6; the pets at 8 (behind) or 4 (between)
        w.sc["defaults"]["wake_s"] = None                       # who it picks, at once: no wake delay here
        w.sc["defaults"]["tank_draw"] = draw
        for p, x in zip(w.pets(), (5266, 5267)):
            p.x, p.y = x, ys
        link, clock = link_for(w)
        link.send(tamer.command("all guard me"))
        clock.advance(0.6)
        tgt = w.mobs.get(m.target)
        results[where] = tgt.key if tgt and tgt.kind == "pet" else tgt.kind if tgt else None
    check("pets behind us, out of its range: us; with the Tank draw: the gravebug (live first contact 61 %); "
          "the pets between: a pet",
          results["behind"] == "player" and results["behind, Tank draw"] == "gravebug"
          and results["between"] in ("gravebug", "phoenix"), str(results))
    pulled = {}
    for hurt_first in (False, True):
        w = world_with([{"key": "shade wolf", "at": [5266, 651, 0]}], seed=3)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        m.target, m.threat = gb.serial, {gb.serial: 1}
        if hurt_first:
            m.damage_by, m.threat = {gb.serial: 50}, {gb.serial: 200}
        link, clock = link_for(w)
        discord(link, m)
        clock.advance(0.6)
        pulled[hurt_first] = m.target == w.player.serial
    check("Discordance before the pets hurt it turns it on us; after, it stays on the pet",
          pulled == {False: True, True: False}, str(pulled))


def test_shy_wake():
    print("== a shy monster's wake (docs/NOTES.md \"Shooters' and casters' first target\"): no sooner than 1.6 s after one "
          "of us comes into its range and sight; then the nearest of us in its sight, not the first seen; near ties "
          "2:1 to Logan when he is the slightly nearer ==")
    sg = (5266, 654, 0)                                        # a shadowguard (aggro.shy); Logan at (5266, 648): 6 off

    def wake(seed, pets_at, move=None):
        w = world_with([{"key": "shadowguard", "at": list(sg)}], seed=seed)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.spec = {**m.spec, "aggro_range": 7}
        for p, at in zip(w.pets(), pets_at):
            p.x, p.y = at
            p.mode = "stay"
        link, clock = link_for(w)
        for _ in range(80):
            clock.advance(0.1)
            if move and m.seen_onset is not None and w.t - m.seen_onset >= move[0]:
                for p in w.pets():
                    p.x, p.y = move[1]
                move = None
            if m.target is not None:
                break
        return w, m
    far = ((5266, 637), (5267, 637))                           # 17 off: out of its sight's 14
    delays, took = [], collections.Counter()
    for seed in range(1, 41):
        w, m = wake(seed, far)
        r = m.wake_rec
        delays.append(round(r["flip"] - r["on"], 2) if r else None)
        took["logan" if m.target == w.player.serial else "other"] += 1
    d = sorted(x for x in delays if x is not None)
    check("Logan alone in its sight: taken every time, the wake 1.6 s or more after the onset (median ~2.2)",
          len(d) == 40 and took["logan"] == 40 and d[0] >= 1.6 and 1.9 <= d[20] <= 2.6,
          f"min {d[:1]} median {d[20:21]} max {d[-1:]} took {dict(took)}")
    first = collections.Counter()
    for seed in range(1, 21):                                  # seen first, then a pet 3 off by the flip
        w, m = wake(seed, far, move=(0.8, (5266, 651)))
        first["logan" if m.target == w.player.serial else "pet"] += 1
    check("Logan seen first, a pet the nearest at the flip (3 against 6): the pet every time", first["pet"] == 20,
          str(dict(first)))
    tie = {}
    for name, pets_at in (("Logan nearer", ((5261, 650), (5271, 650))),     # the pets 6.40 against Logan's 6.0
                          ("a pet nearer", ((5262, 650), (5271, 650)))):    # a pet 5.66
        c = collections.Counter()
        for seed in range(1, 91):
            w, m = wake(seed, pets_at)
            c["logan" if m.target == w.player.serial else "pet"] += 1
        tie[name] = c["logan"]
    check("near ties of 90: Logan 6.0 against the pets 6.40, Logan about 2 in 3 (TIE_LOGAN_P); against a pet 5.66, "
          "about 1 in 2 (TIE_PET_P)", 48 <= tie["Logan nearer"] <= 72 and 33 <= tie["a pet nearer"] <= 57, str(tie))


def test_specials():
    print("== the specials that reached Logan live: bleeds, the Charge, transfixed copies ==")
    w = world_with([{"key": "bound soul", "at": [5267, 649, 0]}], seed=2)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "specials": [{**m.spec["specials"][0], "chance": 1.0}]}
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    link, clock = link_for(w)
    seen = []
    for _ in range(200):                                    # 20 s: the opener, its 5 ticks, the next opener
        clock.advance(0.1)
        seen += [e for e in w.player_log if e not in seen]
    link.state()                                            # the client takes the server's texts
    texts = [e.get("text") for e in link.events]
    t0, opener = next(((e[0], e[2]) for e in seen if e[1] == "bound soul"), (None, None))
    ticks = [e for e in seen if e[1] == "bleed" and t0 is not None and t0 < e[0] <= t0 + 15.2]
    check("a bound soul meleeing the gravebug bleeds us a tile off: the opener, then 8-10 every 3 s x5, "
          "'You are no longer bleeding.'",
          t0 is not None and 23 <= opener <= 32 and len(ticks) == 5 and all(8 <= e[2] <= 10 for e in ticks)
          and all(abs(b[0] - a[0] - 3.0) < 0.15 for a, b in zip(ticks, ticks[1:]))
          and "They begin to draw blood from you!" in texts and "You are no longer bleeding." in texts,
          f"opener {t0} {opener} ticks {[(round(e[0], 1), e[2]) for e in ticks]}")
    w = world_with([{"key": "nightstalker", "at": [5265, 654, 0]}], seed=4)   # 6 tiles, in sight of the gravebug
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    link, clock = link_for(w)
    called = landed = None
    for _ in range(20):
        clock.advance(0.1)
        if called is None and m.charge_at is not None:
            called = clock.elapsed
        if landed is None and any(o.hits < o.hits_max for o in w.team()):
            landed = clock.elapsed
    link.state()
    charged = [o for o in w.team() if cheb_(o, m) <= 1]
    check("the nightstalker calls its Charge, then 0.8-1.0 s later jumps 6 tiles onto the gravebug and hits each "
          "of us within 1 tile of it (live n=25)",
          any(e.get("text") == "*charges*" for e in link.events) and cheb_(gb, m) <= 1
          and called is not None and landed is not None and 0.7 <= landed - called <= 1.15
          and all(o.hits < o.hits_max for o in charged),
          f"called {called} landed {landed} at {m.pos}, hit {[(o.name, o.hits) for o in charged]}")
    w = world_with([{"key": "vampire countess", "at": [5266, 651, 0]}], seed=5)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "specials": [{**sp, "chance": 1.0} if sp["kind"] == "transfix" else sp
                                     for sp in m.spec["specials"]]}
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    link, clock = link_for(w)
    clock.advance(3.0)                                  # past the copy's wake (live 0-2.5 s)
    copies = [c for c in w.mobs.values() if c.key == "transfixed copy"]
    seen = link.state()["world"]["mobiles"]
    c = copies[0] if copies else None
    ours = {p.name for p in w.pets()}
    orig = next((p for p in w.pets() if c is not None and p.serial == c.spec.get("copy_of")), None)
    check("transfix: a hostile copy named as one of our pets, on its tile, going for one of us but its original",
          c is not None and c.name in ours and seen.get(f"0x{c.serial:08X}", {}).get("notoriety") == 3
          and c.target in {o.serial for o in w.team()} and c.target != (orig.serial if orig else None),
          str([(c.name, c.noto, c.target) for c in copies]))
    m.spec = {**m.spec, "specials": []}
    at = orig.pos if orig else None
    clock.advance(1.5)
    check("...while its original stands transfixed: no target, not a step",
          orig is not None and orig.target is None and orig.pos == at, f"{orig and (orig.target, orig.pos, at)}")
    clock.advance(9.0)
    check("...and the copy vanishes after 9.9-11 s, leaving no corpse",
          c is not None and c.serial not in w.mobs
          and not any(it.get("owner") == c.serial for it in w.items.values()), "")
    w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=6)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    m.hits = m.hits_max = 1e7
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    link, clock = link_for(w)
    gone = back = None
    for _ in range(300):
        clock.advance(0.1)
        if gone is None and m.hidden_until:
            gone = clock.elapsed
            unseen = f"0x{m.serial:08X}" not in link.state()["world"]["mobiles"]
        if gone is not None and not m.hidden_until:
            back = clock.elapsed
            break
    check("a shade wolf vanishes from the client mid-fight and comes back 3.5-6 s later on the gravebug",
          gone is not None and unseen and back is not None and 3.5 <= back - gone <= 6.2 and m.target == gb.serial,
          f"gone {gone} back {back} target {m.target}")


def cheb_(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y))


def test_bard_and_vet():
    print("== bard skills and vet supplies answer as the live server did ==")
    w = world_with([{"key": "shade wolf", "at": [5266, 651, 0]}], seed=3)
    link, clock = link_for(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    mark = len(link.events)
    link.send(actions.use_skill(tamer.SKILL_DISCORD))
    cur = link.state()["world"]["target"]
    check("Discordance: the prompt and a target cursor", cur.get("active") and any(
        e.get("text", "").startswith("What do you wish to discord?") for e in link.events[mark:]), str(cur))
    st = link.state()
    mob = st["world"]["mobiles"][f"0x{m.serial:08X}"]
    import combat
    link.send(combat.target_mobile(cur, m.serial, mob))
    answers = [tamer.bard_answer(e) for e in link.events[mark:] if tamer.bard_answer(e)]
    check("the answer parses with tamer.bard_answer (ok or fail, discord)",
          any(a[0] == tamer.SKILL_DISCORD and a[1] in ("ok", "fail") for a in answers), str(answers))
    mark = len(link.events)
    link.send(actions.use_skill(tamer.SKILL_PEACE))
    check("another skill within the 5 s gap: cliloc 500118", any(e.get("cliloc") == tamer.CLILOC_SKILL_WAIT
                                                                 for e in link.events[mark:]))
    w = world_with([])
    link, clock = link_for(w)
    gb = next(p for p in w.pets() if p.key == "gravebug")
    gb.hits = gb.hits_max * 0.5
    vet = next(s for s, it in w.items.items() if it.get("kind") == "vet")

    def until(texts, limit=10.0):
        end = clock.elapsed + limit
        while clock.elapsed < end and not any(e.get("text") in texts for e in link.events[mark:]):
            link.state()
    mark = len(link.events)
    link.send(actions.dclick(vet))
    t_begin = clock.elapsed
    until((tamer.TEXT_VET_FINISH, tamer.TEXT_VET_FAR))
    took = clock.elapsed - t_begin
    check("vet supplies: begin, then finish 5.0-5.3 s later, the gravebug healed",
          any(e.get("text") == tamer.TEXT_VET_BEGIN for e in link.events[mark:]) and 4.9 <= took <= 5.5
          and gb.hits > gb.hits_max * 0.5, f"{took:.2f} s, {gb.hits}/{gb.hits_max}")
    for p in w.pets():
        p.mode = "stay"
    gb.hits, gb.x, gb.y = gb.hits_max * 0.5, w.player.x, w.player.y + 3
    w.player.hits = w.player.hits_max
    clock.advance(1.0)
    mark = len(link.events)
    link.send(actions.dclick(vet))
    clock.advance(1.0)
    link.send(actions.walk(4, seq=1))                 # a turn south, then a step mid-channel: the gravebug 2 off then
    link.send(actions.walk(4, seq=2))
    until((tamer.TEXT_VET_FINISH, tamer.TEXT_VET_FAR))
    check("a step during the channel: the gravebug 2 tiles off at the finish healed (live 126 of 128 channels with "
          "steps finished)", w.player.pos[:2] == (FLOOR[0], FLOOR[1] + 1) and gb.hits > gb.hits_max * 0.5,
          f"at {w.player.pos[:2]}, {gb.hits}/{gb.hits_max}")
    for p in w.pets():
        p.mode = "stay"
        p.x, p.y = w.player.x + w.sc["vet"]["range"] + 2, w.player.y   # beyond the supplies' reach (the codex's 5)
    gb.hits = gb.hits_max * 0.5
    w.player.hits = w.player.hits_max
    clock.advance(1.0)
    mark = len(link.events)
    link.send(actions.dclick(vet))
    until((tamer.TEXT_VET_FINISH, tamer.TEXT_VET_FAR))
    check("a pet 2 tiles beyond the supplies' reach at the finish: 'You are too far away ...'",
          any(e.get("text") == tamer.TEXT_VET_FAR for e in link.events[mark:]))
    mark = len(w.metrics["violations"])
    link.send(actions.say_unicode("GraveRobber release"))
    check("a release phrase reaches the sim only as a recorded violation (nothing released)",
          w.metrics["violations"][mark:] and all(p.alive for p in w.pets()))


def test_hunt():
    print("== the unmodified --pets runner hunts the simulated level on virtual time ==")
    from sim import run as simrun
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = simrun.run_once(1, [], minutes=8)
    check("the run ends without a crash", r["outcome"] in ("done", "aborted"), f"{r['outcome']} {r['error']}")
    # survival and leaving are the batch numbers' business (docs/SIM.md), not this plumbing check (it once required a
    # leave or a death within 8 min of seed 1: an incidental outcome of the draws)
    check("it recalled in, killed and looted", r["recalls"] >= 1 and r["kills"] >= 1 and r["gold_looted"] > 0,
          f"recalls {r['recalls']} deaths {r['deaths']} kills {r['kills']} gold {r['gold_looted']}")
    check("no war mode, attack, spell, menu pick or release", r["violations"] == [], str(r["violations"]))
    check("'All Guard Me' after arriving; vet supplies used", r["guard_commands"] >= 1 and r["vet_uses"] >= 1,
          f"guard {r['guard_commands']} vet {r['vet_uses']}")
    check("much faster than real time", (r["speed_x"] or 0) > 20, f"{r['speed_x']}x")


def test_standoff():
    print("== a charger fighting the gravebug: stand 3 tiles off, unless the gravebug needs the vet ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    out = {}
    for frac in (0.9, 0.5):
        w = world_with([{"key": "nightstalker", "at": [5268, 648, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.spec = {**m.spec, "specials": [], "melee": [1, 1]}       # no Charge in the test: only who stands where
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        gb.hits = gb.hits_max = 100000
        gb.hits = int(gb.hits_max * frac)
        m.target, m.threat = gb.serial, {gb.serial: 1e9}
        link, clock = link_for(w)
        link.send(tamer.command("all guard me"))
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                clock.advance(1.0)
                walked = loop.team.stand_off(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
        out[frac] = (walked, cheb_(w.player, m), cheb_(w.player, gb))
    check("gravebug at 90%: walk out to 3+ tiles from the nightstalker and the gravebug; at 50%: stay to heal it",
          out[0.9][0] and min(out[0.9][1:]) >= 3 and out[0.5][0] is False, str(out))


def test_fire():
    print("== a forgotten soul's spell leaves fire under us: step off it, the pets kept in vet reach ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([{"key": "forgotten soul", "at": [5268, 648, 0]}], seed=7)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "melee": None, "ranged": {**m.spec["ranged"], "damage": [1, 1], "every_s": 1.0, "keep": 10}}
    m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for _ in range(40):
                clock.advance(0.5)
                if w.player.pos[:2] in tamer.Team.fire_tiles(loop.state()):
                    break
            under = w.player.pos[:2] in tamer.Team.fire_tiles(loop.state())
            walked = loop.team.out_of_fire(loop.state())
            st = loop.state()
    finally:
        store.close()
        simclock.uninstall(patched)
    fire = tamer.Team.fire_tiles(st)
    pets = [p for p in w.pets() if p.alive]
    check("fire under us, then a step off it with every pet within --vet-range",
          under and walked and w.player.pos[:2] not in fire
          and all(cheb_(w.player, p) <= args.vet_range for p in pets),
          f"under {under} walked {walked} at {w.player.pos} fire {fire} pets {[cheb_(w.player, p) for p in pets]}")


def test_pet_res():
    print("== a pet dies: 'All Follow Me', the vet supplies resurrect its ghost; no leave meanwhile ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([], seed=7)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    leaves, said = [], []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            mark = w.metrics["follow_commands"]
            w.die(gb, None)
            for _ in range(30):
                clock.advance(0.5)
                st = loop.state()
                leaves.append(loop.leave_reason(st))
                loop.team.care(st)
                if not gb.ghost:
                    break
            said = w.metrics["follow_commands"] - mark
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the ghost followed ('All Follow Me'), came back from a vet channel, and no leave was asked meanwhile",
          said >= 1 and not gb.ghost and gb.hits > 0 and not any(leaves),
          f"follow {said} ghost {gb.ghost} hits {gb.hits:.0f} leaves {[l for l in leaves if l][:2]}")


def test_unfollow_after_res():
    print("== a pet raised from its ghost: 'All Guard Me' within a tick of it, before any step or vet channel ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 2026-11-13 18:26:14-24 (Tidal Tomb level 2): after Clicquot's res the pets stayed on the ghost's 'All Follow
    # Me' through a stand-off, a potion, two steps and a vet channel, glued to Logan in an astral zoa's and a razorfin's
    # area hits, dead with both pets (docs/NOTES.md "Tidal Tomb level 2: dead with the pets on follow after a
    # resurrection"). Here the raised pet is hurt, so the vet channel came first and 'All Guard Me' only after it.
    w = world_with([], seed=7)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    guards, follows, raised = None, 0, False
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.team.guard_needed, loop.team.guard_t = False, loop_hunt.time.monotonic()   # guarding, as live
            mark = w.metrics["follow_commands"]
            w.die(gb, None)
            for _ in range(60):
                clock.advance(0.5)
                st = loop.state()
                loop.combat_step(st, loop.attackers(st), False)
                if not gb.ghost:
                    raised = True
                    break
            follows = w.metrics["follow_commands"] - mark
            clock.advance(0.5)                    # the raise seen in the tick that saw it, or the next
            st = loop.state()
            loop.combat_step(st, loop.attackers(st), False)
            guards = w.metrics["guard_commands"]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the ghost followed and was raised; 'All Guard Me' within a tick of it",
          follows >= 1 and raised and guards == 1, f"follow {follows} raised {raised} 'All Guard Me' by then {guards}")


def test_retreat_sight():
    print("== backing off: to a tile no idle monster sees; an apparition: stand off it and its pet ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 20261015_090607: the apparition on Logan at (5210, 726), a second one idle at (5195, 722)
    w = world_with([{"key": "apparition", "at": [5210, 726, 0]}, {"key": "apparition", "at": [5195, 722, 0]}],
                   seed=7, start=(5211, 725))
    a, b = sorted((m for m in w.mobs.values() if m.kind == "monster"), key=lambda m: -m.x)
    a.spec = {**a.spec, "specials": [], "melee": [1, 1], "step_s": 999.0}    # stays put: only where we stand matters
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    a.target, a.threat = gb.serial, {gb.serial: 1e9}
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for _ in range(20):
                clock.advance(0.5)
            st = loop.state()
            seen = st["world"]["mobiles"][f"0x{a.serial:08X}"]
            to = loop.team.retreat_tile(st, [(seen["x"], seen["y"])])
            v = loop.team.view(st)
            seen_by_b = to is not None and any(m["serial"] == b.serial for m in v.wakes(to, margin=0))
            zone = loop.team.area_zone(st)
            walked = loop.team.stand_off(st)
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the back-off tile is 7+ from the apparition on us and out of the idle one's sight",
          to is not None and max(abs(to[0] - a.x), abs(to[1] - a.y)) >= tamer.RETREAT_R and not seen_by_b,
          f"to {to} seen by B {seen_by_b} A {a.pos} B {b.pos}")
    check("the apparition in war mode is an area hitter: we step AREA_R off it", (a.x, a.y) in zone and walked
          and cheb_(w.player, a) >= tamer.AREA_R["apparition"], f"zone {zone} walked {walked} at {w.player.pos}")


def test_spacing():
    print("== --vet-range 5: a pet tanking: step 3 off it and its monster, every pet within 4 ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    out = {}
    for vr in (2, 5):
        w = world_with([{"key": "shade wolf", "at": [5212, 726, 0]}], seed=7, start=(5211, 724))
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.spec = {**m.spec, "specials": [], "melee": [1, 1], "step_s": 999.0}
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        gb.hits = gb.hits_max = 100000
        m.target, m.threat = gb.serial, {gb.serial: 1e9}
        link, clock = link_for(w)
        link.send(tamer.command("all guard me"))
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off", "--vet-range", str(vr)])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                for _ in range(10):
                    clock.advance(0.5)
                walked = loop.team.spacing(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
        out[vr] = (walked, cheb_(w.player, gb), cheb_(w.player, m), max(cheb_(w.player, p) for p in w.pets()))
    check("vet range 2: no spacing; 5: 3+ from the gravebug and the wolf, every pet within 4",
          out[2][0] is False and out[5][0] and min(out[5][1:3]) >= tamer.SPACING_R and out[5][3] <= 4, str(out))


def test_no_spacing_after_fight():
    print("== --vet-range 5, the fight over (the wolf dead): no step off the pets coming back to us ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # user 2026-10-24: "stepping off the tank repeatedly when there are no monsters around"; until then spacing went on
    # for FIGHT_LINGER_S 8 s after the last monster, a step every SPACING_REPEAT_S as the guarding pets followed
    w = world_with([{"key": "shade wolf", "at": [5212, 726, 0]}], seed=7, start=(5211, 724))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "specials": [], "melee": [1, 1], "step_s": 999.0}
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    link, clock = link_for(w)
    link.send(tamer.command("all guard me"))
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off", "--vet-range", "5"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    steps, nearest = 0, 99
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for _ in range(10):
                clock.advance(0.5)
            during = loop.team.spacing(loop.state())
            w.die(m, gb)
            for _ in range(12):                       # 6 s: within the old FIGHT_LINGER_S, the pets back beside us
                clock.advance(0.5)
                nearest = min(nearest, min(cheb_(w.player, p) for p in w.pets()))
                steps += bool(loop.team.spacing(loop.state()))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("a step off the tank in the fight; none once it is over, with a pet within 2 of us",
          during and steps == 0 and nearest <= tamer.SPACING_R - 1, f"during {during} steps after {steps} "
                                                                     f"nearest pet {nearest}")


def test_calm_heal():
    print("== no fight on: a pet a few hits short doesn't hold the patrol nor get the vet supplies; one below "
          "CALM_HEAL_AT does ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # user 2026-10-24: "waiting to heal before moving on when a pet is just missing a few HP"; until then any pet below
    # --pet-heal-at 0.95 started a channel after the fight and busy_healing held the patrol through it
    w = world_with([], seed=7, start=(5211, 724))
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off", "--vet-range", "5"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for frac in (0.9, 0.7):
                gb.hits = gb.hits_max
                w.hurt(gb, gb.hits_max * (1 - frac), None)
                clock.advance(1.0)
                st = loop.state()
                out[frac] = (gb.pct(), loop.team.busy_healing(st), loop.team.vet_needed(st, loop.team.pets(st)) is not None,
                             loop.team.vet_needed(st, loop.team.pets(st), calm=True) is not None)
    finally:
        store.close()
        simclock.uninstall(patched)
    a, b = out[0.9], out[0.7]
    check("at ~90 %: no hold, no vet when calm (a fight's threshold still calls for it); at ~70 %: hold and vet",
          a[0] > tamer.CALM_HEAL_AT * 100 and not a[1] and a[2] and not a[3]
          and b[0] < tamer.CALM_HEAL_AT * 100 and b[1] and b[3], str(out))


def test_vet_tile_off_tank():
    print("== --vet-range 5, the gravebug hurt beside a reanimated daemon: vet it from out of the bone burst, not "
          "from beside it ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live hunt-20261021-091743-38b6 09:53:52-56: "to a hurt pet" walked 9 steps to (5241, 674), beside the gravebug and
    # the daemon at (5241, 675); its bone burst took Logan -41 a second later (user: "we seem to go stand directly on
    # our tank")
    out = {}
    for case, start in (("to_pet", (5247, 668)), ("stand_off", (5242, 673))):
        w = world_with([{"key": "reanimated daemon", "at": [5241, 675, 0]}], seed=7, start=start)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        burst = next(sp for sp in m.spec["specials"] if sp["kind"] == "burst")
        m.spec = {**m.spec, "specials": [], "melee": [1, 1], "step_s": 999.0}
        m.hits = m.hits_max = 10 ** 6
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        af = next(p for p in w.pets() if p.name == "AlaFlambe")
        gb.hits = int(gb.hits_max * 0.4)       # below tamer.TO_PET_CASTER_AT: the daemon is a caster out of our sight
        m.target, m.threat = gb.serial, {gb.serial: 1e9}
        w._warm(m, True)
        link, clock = link_for(w)
        link.send(tamer.command("all guard me"))
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off", "--vet-range", "5"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())                # the pets beside us, then on the test's tiles
                for p, xy in ((gb, (5240, 674)), (af, (5243, 676))):
                    p.x, p.y = xy
                    p.mode, p.target = "stay", None          # they hold their tiles: the test's geometry
                gb.target = m.serial
                clock.advance(0.5)
                if case == "to_pet":
                    walked = loop.team.to_pet(loop.state())
                else:
                    loop.team.standoff_t = -1e9
                    walked = loop.team.stand_off(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
        out[case] = (walked, cheb_(w.player, gb), cheb_(w.player, m), w.player.pos[:2],
                     [l for l in buf.getvalue().splitlines() if "hurt pet:" in l or "heal the tank:" in l])
    r = burst["radius"]
    check(f"to a hurt pet / stepping in to heal the tank: within 5 of the gravebug, 3+ off it, out of the bone burst's "
          f"{r} tiles", all(o[0] and tamer.SPACING_R <= o[1] <= 5 and o[2] > r for o in out.values()), str(out))


def test_stairs():
    print("== the Mausoleum stairs beside the arrival: routes keep off them; an accidental trip up steps back ==")
    import tempfile
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    w = world_with([], seed=7, start=(5201, 739))      # SE of the stairs: the straight way to the landing crosses them
    for m in [w.player, *w.pets()]:
        m.z = 17                                                   # the fight level's arrival floor
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    stairs = {(5199, 738), (5200, 738), (5200, 736)}
    went_up = []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            mv = loop.mover
            path, _ = mv.plan(loop.state(), nav.within((5199, 737), 0), mobiles=False)
            known = stairs <= mv.teleporter_tiles(0)
            mv.teleporter_tiles(0).difference_update(stairs)        # as before the seeds: walk over them
            n0 = mv.teleports
            try:
                mv.walk_to(lambda: (5199, 737), 0, "test", max_moves=12)
            except Exception as e:                                 # noqa: BLE001 - the end position is the check
                went_up.append(str(e))
            went_up.append(mv.teleports - n0)
            back = w.player.pos
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the seeded stairs are known and no route crosses them", known and path and not set(path) & stairs,
          f"known {known} path {path}")
    check("a walk over them went up and came straight back down to Maus 3",
          went_up[-1] >= 2 and abs(back[0] - 5199) <= 6 and abs(back[1] - 738) <= 6, f"at {back} {went_up}")


def test_boss_room_door():
    print("== Maus 3's mini-boss room door: a walk onto it as a stand tile steps back out and ends, the way out known "
          "or not ==")
    # live 2026-10-24 12:22:36 (hunt-20261024-112241-b911): "keeping off the tank: (5242, 612)", the step onto it put
    # Logan in the mini-boss room at (5242, 587); the walk took the tile as its goal (aimed), so no step back, and he
    # stood in the room under the custodian until the user stepped him off the arrival and back on, out at (5243, 612)
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    door, room = (5242, 612), (5242, 587)
    for known_out in (True, False):
        w = world_with([], seed=7, start=(5242, 615))
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        err, out = None, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                loop = loop_hunt.HuntLoop(link, store, args)
                mv = loop.mover
                seeded = {door, room} <= mv.teleporter_tiles(0)
                mv.teleporter_tiles(0).discard(door)                # as before the seed: the door unknown
                mv._tele_to[0].pop(door, None)
                if not known_out:
                    mv.teleporter_tiles(0).discard(room)
                    mv._tele_to[0].pop(room, None)
                n0 = mv.teleports
                try:
                    mv.walk_to(lambda: door, 0, "off the tank", max_moves=12)
                except Exception as e:                             # noqa: BLE001 - the end position is the check
                    err = str(e)
                n = mv.teleports - n0
        finally:
            store.close()
            simclock.uninstall(patched)
        how = "known" if known_out else "unknown (stepped off the arrival and back on)"
        check(f"way out {how}: in and straight back out to Maus 3, the walk ended at the door", seeded and n == 2
              and sim_cheb(w.player.pos, door) <= 2 and err is not None and "is a teleporter" in err,
              f"at {w.player.pos}, {n} teleports, {err!r}; "
              + " | ".join(ln for ln in out.getvalue().splitlines() if "teleport" in ln or "back" in ln)[-500:])


def test_out_of_boss_room():
    print("== in Maus 3's mini-boss room: the crawl's patrol and the leave go out through its door, not 'no route' ==")
    # live 2026-11-04 21:35:33-21:37:10 (hunt-20261104-211543-d101): a double step back left Logan in the room at
    # (5242, 587); "patrol to (5258, 628): no route from (5242, 587); skipping it for 600 s", the run fought and healed
    # there; the --go-home run (test_go_home) tried the tome; the custodian killed him. (5243, 587) beside him leads out
    from agent_link import Abort
    room, wp = (5242, 587), (5258, 628)
    out = {}
    for what in ("patrol", "leave"):
        w = world_with([], seed=7, start=room)
        for p, d in zip(w.pets(), ((-1, -1), (1, -1))):
            w._teleport(p, (room[0] + d[0], room[1] + d[1], 0))
        loop, clock, store, patched = red_loop(w)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                try:
                    if what == "patrol":
                        res = loop.mover.walk_to(lambda: wp, 1, f"patrol to {wp}")
                    else:
                        res = loop.leave_by_gate("info")
                except Abort as e:
                    res = {"ok": False, "error": str(e)}
        finally:
            store.close()
            simclock.uninstall(patched)
        out[what] = (res, w.player.pos, buf.getvalue())
    res, pos, log_ = out["patrol"]
    check("the patrol from the room: out through (5243, 587), on to its waypoint",
          res is None and sim_cheb(pos, wp) <= 1 and f"patrol to {wp}: no route from {room}; out through the teleporter "
                                                     f"at (5243, 587) (to (5243, 612))" in log_,
          f"{res} at {pos}: " + " | ".join(ln for ln in log_.splitlines() if "route" in ln or "teleport" in ln)[-500:])
    res, pos, log_ = out["leave"]
    check("the leave from the room: out through its door first, then through the gate at 5203,703",
          res.get("ok") and "to the moongate: no route from (5242, 587); out through the teleporter at (5243, 587)" in log_
          and sim_cheb(pos, (5203, 703)) > 100,
          f"{res} at {pos}: " + " | ".join(ln for ln in log_.splitlines() if "route" in ln or "teleport" in ln)[-500:])


def test_backspawn():
    print("== backspawn: a tile in the open near a stealther's spawn scores worse than one with the pets between ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 20261015_171928 18:40:10: Logan at (5176, 688), 3 south of the pets, the shade wolves' and the stalker's
    # room behind him; a nightstalker unseen till then hit him from (5176, 690)
    w = world_with([], seed=7, start=(5176, 688))
    for p, xy in zip(w.pets(), ((5176, 685), (5177, 684))):
        p.x, p.y = xy
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            clock.advance(0.5)
            v = loop.team.view(loop.state())
            open_, behind = v.stand_score((5176, 688)), v.stand_score((5176, 684))
            kinds = set(loop.team.backspawn.values())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the scenario's stealthers seed spawn spots; south of the pets scores worse than beside them",
          {"nightstalker", "shade wolf"} <= kinds and open_ > behind, f"{kinds} open {open_} behind {behind}")


def hurt_loop(w, hits, extra=(), pets_at=None):
    """A HuntLoop at the hunt with a visit started, Logan at `hits`, the pets beside him on guard (or on `pets_at`)."""
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    for p, xy in zip(w.pets(), pets_at or ((w.player.x - 1, w.player.y), (w.player.x, w.player.y + 1))):
        p.x, p.y = xy
    w.player.hits = hits
    link, clock = link_for(w)
    link.send(tamer.command("all guard me"))
    w.speech_t = -1e9                    # the layout's own guard, before the scene: no speech throttle on the runner's next
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off", "--vet-range", "5",
                                                "--heal-in-place", *extra])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    with contextlib.redirect_stdout(io.StringIO()):
        loop = loop_hunt.HuntLoop(link, store, args)
        loop.team.setup(loop.state())
        loop.spot = loop.fight_spot = tuple(w.player.pos[:2])
        loop.start_visit(loop.state())
    return loop, clock, store, patched


def test_gate_dash():
    print("== attacked on a planned walk out within GATE_DASH_R of the gate: through it at once, no stand ==")
    import loop_hunt
    from agent_link import cheb
    # live 2026-10-17 19:04:08-18.7: 2 tiles from the gate, an apparition on Logan, the pets guarding: dead there.
    # Here something unseen takes a hit point every 0.5 s, so a stand never ends by itself
    gate = (5203, 703)
    w = world_with([], seed=7, start=(5209, 695))           # 8 tiles off: GATE_DASH_R
    loop, clock, store, patched = hurt_loop(w, 100)
    world_tick, last = clock.on_advance, [None]

    def bleed(now):
        world_tick(now)
        if last[0] is None or now - last[0] >= 0.5:
            last[0] = now
            if w.player.hits > 60:
                w.hurt(w.player, 1, None, kind="bleed")
    clock.on_advance = bleed
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = loop_hunt.time.monotonic()
            res = loop.leave_by_gate("info")
            took = loop_hunt.time.monotonic() - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    check("through the gate within seconds (not a stand while the pets fight)",
          res.get("ok") and took < 15 and cheb(w.player.pos, gate) > 100,
          f"ok {res.get('ok')} {res.get('error')} in {took:.1f} s at {w.player.pos}")


def test_gate_after_vet():
    print("== hurt at the leave gate: the vet supplies, then the gate refused (500119): clicked again, through ==")
    import loop_hunt
    from agent_link import cheb
    # live 2026-10-19 10:19:32.30-35 (hunt-20261019-100618-80b2): beside the gate at 79/100, the vet supplies at
    # 32.55, the gate's double-click at 32.75 answered 500119 "You must wait to perform another action.", no menu:
    # "ABORTED: recall home failed (moongate: no 'Moongate Destinations' menu at (5204, 702))", Logan left standing
    gate = (5203, 703)
    w = world_with([], seed=7, start=(5209, 697))
    loop, clock, store, patched = hurt_loop(w, 79)            # a potion at the start: none ready at the gate
    world_tick, hit = clock.on_advance, [False]

    def at_gate(now):
        world_tick(now)
        if not hit[0] and cheb(w.player.pos, gate) <= 1:
            hit[0] = True
            w.hurt(w.player, 21, None, kind="bleed")       # 100 -> 79 there, as live
    clock.on_advance = at_gate
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            res = loop.leave_by_gate("info")
    finally:
        store.close()
        simclock.uninstall(patched)
    check("through the gate", res.get("ok") and cheb(w.player.pos, gate) > 100,
          f"ok {res.get('ok')} {res.get('error')} at {w.player.pos} vet uses {w.metrics['vet_uses']}")


def test_gate_one_follow():
    print("== a planned leave by Maus 3's gate, nothing about: one 'All Follow Me', the pets through with us ==")
    from agent_link import cheb
    # user 2026-11-17: "Why does the runner say 'All Follow Me' twice before leaving through the crimson gate?" (live
    # 2026-11-16 21:36:06 and 07, hunt-20261116-201415-0e84: walk_in_fought's end, then leave_by_one_gate's own)
    gate = (5203, 703)
    w = world_with([], seed=7, start=(5209, 697))
    loop, clock, store, patched = hurt_loop(w, 100)
    f0 = w.metrics["follow_commands"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            res = loop.leave_by_gate("info")
    finally:
        store.close()
        simclock.uninstall(patched)
    follows = w.metrics["follow_commands"] - f0
    pets = [cheb(p.pos, w.player.pos) for p in w.pets()]
    check("through the gate with one 'All Follow Me', both pets beside us at Totem",
          res.get("ok") and cheb(w.player.pos, gate) > 100 and follows == 1 and all(d <= 3 for d in pets),
          f"ok {res.get('ok')} {res.get('error')} at {w.player.pos} follows {follows} pets at {pets}")


def test_area_first():
    print("== an apparition on our tile: a ready potion at once, then out of its reach, mid-channel ==")
    import time
    from agent_link import cheb
    # live 20261015_171928 18:57:09-19.5: on Logan's tile, -59; 4 s on a potion (its satchel opened first) and a
    # vet channel there, then -60 more
    out = {}
    for ready in (True, False):
        w = world_with([{"key": "apparition", "at": [5207, 726, 0]}], seed=7, start=(5207, 726))
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.spec = {**m.spec, "step_s": 999.0}
        loop, clock, store, patched = hurt_loop(w, 41)
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        m.target, m.threat = gb.serial, {gb.serial: 1e9}         # it fights the gravebug beside us
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                loop.team.vet_busy_until = time.monotonic() + 5.0            # a channel running
                if not ready:
                    loop.potions.started(time.monotonic())                   # one drunk just now
                loop.tick()
                first = (loop.visit.get("potions", 0), cheb(w.player.pos, m.pos))
                loop.tick()
                out[ready] = (first, (loop.visit.get("potions", 0), cheb(w.player.pos, m.pos)))
        finally:
            store.close()
            simclock.uninstall(patched)
    r = tamer.AREA_R["apparition"]
    check("a potion ready: drunk on the first tick, 3+ tiles off it on the second; none: off it on the first",
          out[True][0][0] == 1 and out[True][1][1] >= r and out[False][0] == (0, out[False][0][1])
          and out[False][0][1] >= r, str(out))


def test_blink_stepoff():
    print("== an apparition phases beside the tank we stand next to: off it at once, before the landing ==")
    import time
    from agent_link import cheb
    # live 20261017_110506 11:10:32: an apparition on the gravebug phased with Logan 1 from the gravebug, -40 at the
    # landing (user: "when an apparition vanishes we know its going to pop out on the player/pet it was aggro'd on ...
    # right now we just wait there to get hit for like -47"). Here the stand-off has just moved (its 2 s repeat gap).
    w = world_with([{"key": "apparition", "at": [5205, 726, 0]}], seed=7, start=(5207, 726))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "step_s": 999.0}
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")         # at (5206, 726): between us and it
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    m.cd = {"blink": w.t + 0.05}
    loop.team.standoff_t = time.monotonic()
    hurts = []
    orig = w.hurt
    w.hurt = lambda victim, amount, by, kind="melee", song_pets=True, **kw: (
        hurts.append((victim.name, kind, round(cheb(victim.pos, gb.pos)))), orig(victim, amount, by, kind, song_pets, **kw))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(40):
                clock.advance(0.1)
                loop.tick()
                if any(k == "burst" for _, k, _ in hurts):
                    break
    finally:
        store.close()
        simclock.uninstall(patched)
    bursts = [(n, d) for n, k, d in hurts if k == "burst"]
    check("it landed on the gravebug with its area hit, and Logan was 3+ off it by then, unhurt",
          bursts and all(n != "Logan Wolf" for n, _ in bursts) and cheb(w.player.pos, gb.pos) >= tamer.AREA_R["apparition"],
          f"bursts {bursts} Logan {cheb(w.player.pos, gb.pos)} from the gravebug")


def test_standoff_sight():
    print("== the stand-off never goes nearer an idle monster that would see us first: it stays ==")
    import aggro
    from agent_link import cheb
    # live 20261015_204514 21:02:02: the only clear tiles in the pets' reach were 3 from an idle reanimated knight;
    # it woke and hit Logan -46. Here every tile is in its first sight (stand_score patched), so only nearness differs.
    w = world_with([{"key": "nightstalker", "at": [5268, 649, 0]}, {"key": "reanimated knight", "at": [5268, 640, 0]}],
                   seed=7, start=(5268, 648))
    ns = next(m for m in w.mobs.values() if m.key == "nightstalker")
    kn = next(m for m in w.mobs.values() if m.key == "reanimated knight")
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    ns.target, ns.threat = gb.serial, {gb.serial: 1e9}
    w._warm(ns, True)
    knight = {"kind": "reanimated knight", "pos": kn.pos, "weight": 1.2}
    score, first = aggro.View.stand_score, aggro.View.first_on_us
    aggro.View.stand_score = lambda self, t, ignore=(): 12.0
    aggro.View.first_on_us = lambda self, t, margin=1: [knight]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.3)
            here = cheb(w.player.pos, kn.pos)
            walked = loop.team.stand_off(loop.state())
    finally:
        aggro.View.stand_score, aggro.View.first_on_us = score, first
        store.close()
        simclock.uninstall(patched)
    after = cheb(w.player.pos, kn.pos)
    check("no tile farther from it than here: no stand-off, or one no nearer it",
          (not walked and after == here) or (walked and after >= here), f"walked {walked}, {here} -> {after} tiles")


def test_standoff_ties():
    print("== stand-off tiles that rank alike: the fewest steps, then the lowest tile (x, y, z), not tiles_within's walk "
          "order ==")
    # fbf76ab (2026-10-28) left the tile out of standoff_tile's ranking, so a tie went to tiles_within's walk order (north
    # first) in every stand-off; Tidal Tomb level 2 in the simulator, 768 runs: pet deaths 123 with the lowest tile, 175
    # in the walk order (docs/SIM.md "Tidal Tomb: Logan in the bedrock's spray")
    import aggro
    w = world_with([], seed=7, start=(5268, 648))
    loop, clock, store, patched = hurt_loop(w, 100)
    score, first = aggro.View.stand_score, aggro.View.first_on_us
    aggro.View.stand_score = lambda self, t, ignore=(): 0.0    # no idle eyes anywhere: only the steps and the tile differ
    aggro.View.first_on_us = lambda self, t, margin=1: []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.3)
            st = loop.state()
            x, y = w.player.pos[:2]
            zone = {(x + 1, y): 2}                             # an area hitter a tile east: the tiles west of us clear
            to, stay = loop.team.standoff_tile(st, zone)
            clear = [(k, t) for t, k in tamer.Team.tiles_within(loop.team.view(st), tamer.STANDOFF_MOVES).items()
                     if tamer.ClearOf(zone)(t)]
    finally:
        aggro.View.stand_score, aggro.View.first_on_us = score, first
        store.close()
        simclock.uninstall(patched)
    want, walk_first = min(clear)[1], min(clear, key=lambda c: c[0])[1]
    check("the clear tile the fewest steps off with the lowest (x, y, z), not the walk order's first",
          stay is None and to == want and want != walk_first,
          f"to {to} stay {stay!r}, lowest {want}, walk order's first {walk_first}")


def test_pet_death_readout():
    print("== a pet's death in the run summary (pet_deaths): who hurt it and what healed it in its last 15 s, where it "
          "and Logan stood, the vet supplies' reach, who fought it, what the runner was doing ==")
    w = world_with([{"key": "nightstalker", "at": [5268, 655, 0]}], seed=7, start=(5268, 648))
    ns = next(o for o in w.mobs.values() if o.kind == "monster")
    link, clock = link_for(w)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    w._place(gb, (5268, 654, 0), d=0)
    ns.target = gb.serial
    link.intent("Veterinary supplies: GraveRobber at 50%", "vet")
    gb.hits = gb.hits_max // 2
    w.heal(gb, 10, "vet")
    for _ in range(50):
        if gb.ghost:
            break
        w.hurt(gb, gb.hits_max, ns)
    d = w.metrics["pet_deaths"][-1] if w.metrics["pet_deaths"] else {}
    check("GraveRobber's death: the nightstalker's damage, the vet heal, Logan 6 off and the reach by the scenario's vet "
          "range, the nightstalker fighting it, the intent",
          len(w.metrics["pet_deaths"]) == 1 and d["pet"] == "GraveRobber" and d["last_15s"].get("nightstalker", 0) > 0
          and d["healed_15s"].get("vet", 0) > 0 and d["dist"] == 6 and d["vet_reach"] == (6 <= w.sc["vet"]["range"])
          and d["fighting"] == ["nightstalker"] and d["doing_15s"] == {"vet": 1}
          and d["doing"] == "Veterinary supplies: GraveRobber at 50%" and len(d["pets"]) == len(w.pets()) - 1,
          str(d))


def test_area_peace():
    print("== two monsters on us within 3: Peacemaking on ourselves, the area pacified for 2 s ==")
    # user 2026-10-15: "in a jam you can peace the area around you by activating Peacemaking and targeting yourself";
    # live 20261015_171928 17:22:01 the user's own answered "You play successfully, briefly pacifying ..."
    w = world_with([{"key": "shade wolf", "at": [5268, 649, 0]}, {"key": "shade wolf", "at": [5269, 648, 0]}],
                   seed=7, start=(5268, 648))
    wolves = [m for m in w.mobs.values() if m.kind == "monster"]
    loop, clock, store, patched = hurt_loop(w, 100)
    for p, x in zip(w.pets(), (5262, 5261)):
        p.x, p.y, p.mode = x, 648, "stay"                  # out of the wolves' way: both come on us (the test's jam)
    for k in w.sc["bard"]["d"]["median"]:
        w.sc["bard"]["d"][k]["shade wolf"] = -100.0             # a sure check, to test the action itself
    for m in wolves:
        m.spec = {**m.spec, "difficulty": 20.0}            # and a rare Barding Break
        m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
        w._warm(m, True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(12):
                clock.advance(0.5)
                loop.tick()
                if w.metrics["bard"].get("area_peace_ok"):
                    break
            calmed = [m.calm_until > w.t for m in wolves]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the area peace went out and pacified both", w.metrics["bard"].get("area_peace_ok") and all(calmed),
          f"{w.metrics['bard']} calmed {calmed}")


def test_bard_provoke():
    print("== two monsters on the pets, the target discorded: Provocation of the other onto it, both cursors answered ==")
    # the simulator's link delivers the server's second cursor ("Whom do you wish them to attack?") inside the send of
    # the first answer; Team.use took the second cursor's mark after that send, so every provocation ended "no second
    # target" (0 in every batch since the trip compare in docs/SIM.md)
    w = world_with([{"key": "shade wolf", "at": [5268, 651, 0]}, {"key": "shade wolf", "at": [5269, 651, 0]}],
                   seed=7, start=(5268, 648))
    wolves = [m for m in w.mobs.values() if m.kind == "monster"]
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 10 ** 6
    for m, dx in zip(wolves, (0, 1)):
        m.x, m.y = gb.x + dx, gb.y + 1                      # both beside the gravebug, in our sight
        m.next_step = 1e9
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "difficulty": 20.0}            # a rare Barding Break
        m.target, m.threat = gb.serial, {gb.serial: 1e9}
        w._warm(m, True)
    for k in w.sc["bard"]["d"]["median"]:
        w.sc["bard"]["d"][k]["shade wolf"] = -100.0         # a sure check, to test the action itself
    first, other = wolves
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.5)
            for m in wolves:
                w.hurt(gb, 5, m)                            # the gravebug hurt by both: the wolves are in the fight
            clock.advance(0.5)
            st = loop.state()
            loop.team.effects[first.serial] = {"discord": tamer.time.monotonic() + 1e6}   # discord done: provoke next
            fighting = loop.team.others(st, first.serial)
            loop.team.bard(st, first.serial, st["world"]["mobiles"][f"0x{first.serial:08X}"])
            clock.advance(1.0)
    finally:
        store.close()
        simclock.uninstall(patched)
    bard = w.metrics["bard"]
    check("the other wolf is in the fight; the provocation is answered and incites it onto the target",
          fighting == [other.serial] and bard.get("provoke_ok") == 1 and other.provoke
          and other.provoke[0] == first.serial, f"others {fighting} bard {bard} provoke {other.provoke}")


def test_idle_pet():
    print("== a pet standing idle beside the other pet's fight gets 'All Kill' and joins it ==")
    # live 20261015_210709 21:19:51-20:43: AlaFlambe out of a transfix stood 45 s out of war mode while GraveRobber
    # fought the vampire countess alone
    w = world_with([{"key": "shade wolf", "at": [5268, 651, 0]}], seed=7, start=(5268, 648))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    gb.mode, gb.kill, gb.target = "kill", m.serial, m.serial
    af.mode, af.target = "stay", None                 # out of the fight, as the transfix left it
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mark = w.metrics["kill_commands"]
            for _ in range(40):
                clock.advance(0.5)
                if w.metrics["kill_commands"] == mark:
                    af.mode, af.target = "stay", None   # the sim's guard would join on its own; live it didn't
                    w._warm(af, False)
                loop.tick()
                if w.metrics["kill_commands"] > mark and af.target == m.serial:
                    break
            said = w.metrics["kill_commands"] - mark
    finally:
        store.close()
        simclock.uninstall(patched)
    check("'All Kill' at the gravebug's target, the phoenix on it", said >= 1 and af.target == m.serial,
          f"kill commands {said}, phoenix target {af.target}")


def test_lone_pet_kill():
    print("== the live 11:53 layout: the gravebug fights a drowned mariner alone 13 off up a slope, the phoenix beside "
          "Logan: 'All Kill' at it within seconds, the phoenix on it ==")
    # live 2026-11-01 11:53:33-11:55:32 (hunt-20261101-114614-f76c): GraveRobber at (6944, 2018) on the mariner at
    # (6944, 2017, z -83), Logan at (6951, 2031, z -126) 13 off him, AlaFlambe on guard beside Logan; only "to a hurt
    # pet: ... staying out of it" for 2 min, no target (pick_target's floor rule: 19 steps up, budget 17), no 'All Kill'.
    # Live the phoenix on guard stayed out of it; the sim's guard would join on its own, so she is held out until the
    # command (as test_idle_pet)
    w = tidal_world((6951, 2031), [{"key": "drowned mariner", "at": [6944, 2017, -83]}], z=-126)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    m.spec = {**m.spec, "step_s": 999.0}                    # it stood there live throughout
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    w._teleport(gb, (6944, 2018, -87))
    w._moved(gb)
    gb.hits = gb.hits_max = 10 ** 6                         # no walk to vet him in the test
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    w._warm(m, True)
    gb.target = m.serial
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            mark, sent_t = w.metrics["kill_commands"], None
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 20:
                if w.metrics["kill_commands"] == mark:
                    af.mode, af.target = "stay", None
                elif sent_t is None:
                    sent_t = tamer.time.monotonic() - t0
                loop.tick()
                if sent_t is not None and af.target == m.serial:
                    break
                clock.advance(0.2)
            said = w.metrics["kill_commands"] - mark
            for _ in range(40):                             # 8 s more: no second one (KILL_REPEAT_S)
                loop.tick()
                clock.advance(0.2)
            again = w.metrics["kill_commands"] - mark
    finally:
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue()
    lines = [ln for ln in log.splitlines() if "alone" in ln]
    check("'All Kill' at the mariner within 8 s, once in 8 s more, the phoenix on it; 'GraveRobber fights the drowned "
          "mariner ... alone (13 tiles off)' (before: none in 20 s)",
          said == 1 and again == 1 and sent_t is not None and sent_t <= 8 and af.target == m.serial
          and any("GraveRobber fights the drowned mariner" in ln and "alone (13 tiles off)" in ln for ln in lines),
          f"kill commands {said} then {again}, at {sent_t}, phoenix target {af.target}, {lines[:2]}")


def test_pet_shot():
    print("== the phoenix blind to its target (the pillar row, the gravebug in its one gap): it moves to a shot ==")
    # the simulator 2026-10-20 (seed 20, 285-385 s): AlaFlambe at (5265, 651) on a bound soul at (5265, 649) stood
    # 100 s without an attack, stepping only straight at it; live the phoenix went 10+ s without one in 1.5 % of the
    # gravebug's fighting time (35 visits)
    w = world_with([{"key": "bound soul", "at": [5265, 649, 0]}], seed=7, start=(5265, 655))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    (gb.x, gb.y), (af.x, af.y) = (5266, 650), (5265, 651)
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    for p in (gb, af):
        p.mode, p.target = "guard", m.serial
    link, clock = link_for(w)
    check("blind at the start", not w.can_see(af, m))
    clock.advance(10.0)
    check("the phoenix hit it within 10 s", af.serial in m.damage_by, f"phoenix at {af.pos[:2]}")


def test_countess_held_pet():
    print("== a vampire countess transfixes the gravebug: she fights the phoenix or us until it is free again ==")
    # live (41 visits, 2026-10-20): of the countesses' 47 hits on us while a copy of the gravebug was up, 2 on the
    # gravebug, 28 on the phoenix, 17 on Logan; with the gravebug free 107 of 134 on it
    w = world_with([{"key": "vampire countess", "at": [5266, 650, 0]}], seed=5, start=(5266, 653))
    m = next(m for m in w.mobs.values() if m.key == "vampire countess")
    m.hits = m.hits_max = 10 ** 6
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for p in w.pets():
        p.mode = "stay"
    gb.x, gb.y = 5266, 651
    m.target, m.threat, m.warmode = gb.serial, {gb.serial: 1e6}, True
    sp = next(sp for sp in m.spec["specials"] if sp["kind"] == "transfix")
    w._transfix(gb, {**sp, "pet_damage": None}, m)
    m.spec = {**m.spec, "specials": [s for s in m.spec["specials"] if s["kind"] != "transfix"] + [
        {**sp, "every_s": 10 ** 6}]}           # no second transfix in the test
    m.cd["transfix"] = 10 ** 6
    copy = next(o for o in w.mobs.values() if o.spec.get("copy_of") == gb.serial)
    link, clock = link_for(w)
    clock.advance(2.0)
    during = m.target
    clock.advance(max(0.0, copy.expires - w.t) + 2.0)
    check("the gravebug held: she is on another of us", during not in (None, gb.serial), f"target {during}")
    check("the copy gone: back on the gravebug (its threat)", m.target == gb.serial, f"target {m.target}")


def test_countess_reguard():
    print("== the gravebug out of a countess' transfix with her on us: 'All Guard Me' at once; transfixed ourselves, "
          "the command waits the hold out ==")
    # live hunt-20261021-091743-38b6 09:48:44-09:49:53 (user 2026-10-21): six releases, the countess fight on
    # throughout, no "All Guard Me" from 09:48:53 until her kill
    w = world_with([{"key": "vampire countess", "at": [5267, 649, 0]}], seed=5, start=(5266, 648))
    m = next(m for m in w.mobs.values() if m.key == "vampire countess")
    m.hits = m.hits_max = 10 ** 6
    sp = next(sp for sp in m.spec["specials"] if sp["kind"] == "transfix")
    m.spec = {**m.spec, "specials": [s for s in m.spec["specials"] if s["kind"] != "transfix"]}  # only the test's own
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    buf = io.StringIO()
    world_tick = clock.on_advance

    def topped_up(now):
        world_tick(now)
        w.player.hits = max(w.player.hits, 90)          # she stays on us, beside the pets: no retreat, no leave
    clock.on_advance = topped_up
    try:
        with contextlib.redirect_stdout(buf):
            w._transfix(gb, {**sp, "pet_damage": None}, m)
            copy = next(o for o in w.mobs.values() if o.spec.get("copy_of") == gb.serial)
            freed = copy.expires
            pl = w.player
            m.target, m.threat, m.warmode = pl.serial, {pl.serial: 1e9}, True    # she turns on us (user's report)
            mark, recent = None, False
            while w.t < freed + 3.0:
                if not recent and w.t >= freed - 1.5:
                    # a guard 1-1.5 s before the release, as live (09:48:53.69 after a kill, the gravebug free at 54.77):
                    # GUARD_REPEAT_S would hold the next one (a lost target's) back 6.5 s
                    loop.team.guard_t, recent = tamer.time.monotonic(), True
                clock.advance(0.5)
                if mark is None and w.t >= freed:
                    mark = (w.metrics["guard_commands"], w.t)    # before the runner's tick: a guard in it counts
                loop.tick()
                if mark is not None and w.metrics["guard_commands"] > mark[0]:
                    break
            took = w.t - freed
            guarded = mark is not None and w.metrics["guard_commands"] > mark[0]
            mode = gb.mode
            w.transfix_player(11.1)                                              # now Logan himself
            clock.advance(0.2)
            loop.state()                                                         # the runner's read before its care
            g0, t0 = w.metrics["guard_commands"], w.t
            loop.team.guard_t = -1e9
            loop.team.guard()
            waited = w.t - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    log = buf.getvalue()
    check("released with her on us: 'All Guard Me' within 2 s of the copy's vanish, the gravebug on guard",
          guarded and took <= 2.0 and mode == "guard" and "GraveRobber free of the transfix after" in log
          and "on us: 'All Guard Me'" in log,
          f"guarded {guarded} {took:.1f} s after, mode {mode}; "
          f"{[l for l in log.splitlines() if 'transfix' in l or 'Guard' in l]}")
    check("transfixed ourselves: the guard waits the hold out (not silenced) and lands",
          w.metrics["silenced"] == 0 and w.metrics["guard_commands"] == g0 + 1 and waited >= 10.0,
          f"silenced {w.metrics['silenced']}, guards {w.metrics['guard_commands'] - g0}, waited {waited:.1f} s")


def test_loot_lift_gap():
    print("== a corpse of several items: lifts 0.5 s+ apart, a 'must wait' refusal tried again; every item taken ==")
    import combat
    # live hunt-20261021-091743-38b6: 5 items left in corpses, each "You must wait another moment before you may pick
    # up an item from here." 0.04 s after a lift 0.41-0.49 s after the last taken (user: "it just moves on")
    from sim import world as simworld
    out = {}
    for server_gap in (simworld.LIFT_GAP_S, 0.75):      # as live; slower than combat.LIFT_GAP_S: a refusal, a retry
        w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        buf, gap0 = io.StringIO(), simworld.LIFT_GAP_S
        simworld.LIFT_GAP_S = server_gap
        try:
            with contextlib.redirect_stdout(buf):
                w.die(m, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == m.serial)
                for amount in (111, 222, 333):
                    w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": amount,
                                                 "container": corpse, "kind": "gold"}
                total = sum(it["amount"] for it in w.items.values() if it.get("container") == corpse)
                g0 = w.metrics["gold_looted"]
                clock.advance(0.5)
                c = {"mob": m.serial, "name": "a shade wolf", "x": m.x, "y": m.y, "t": tamer.time.monotonic(),
                     "corpse": corpse}
                loop.corpses.append(c)
                loop.loot(c)
        finally:
            simworld.LIFT_GAP_S = gap0
            store.close()
            simclock.uninstall(patched)
        out[server_gap] = (sum(1 for it in w.items.values() if it.get("container") == corpse),
                           f"{w.metrics['gold_looted'] - g0}/{total}", w.metrics["lift_waits"],
                           [l for l in buf.getvalue().splitlines() if "lift" in l or "looted" in l])
    live, slow = out[simworld.LIFT_GAP_S], out[0.75]
    check("the server's 0.5 s: all 4 items taken, none refused; a slower server: refused, tried again, all taken",
          live[0] == 0 and live[2] == 0 and slow[0] == 0 and slow[2] > 0
          and any("trying again in" in l for l in slow[3]), str(out))


def test_loot_open_pace():
    print("== a corpse looted at the user's pace: our 0x06 at once on arrival (no 'use' pause), none when the client's "
          "Auto Open Corpses already opened it; the first lift a 'find' pause after, the next ones a 'drag' ==")
    import actions
    import combat
    out = {}
    for client_open in (False, True):
        w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        order, sleep0, act0 = [], loop.human.sleep, loop.link.act

        def sleep(seconds, kind):
            order.append(kind)
            sleep0(seconds, kind)

        def act(pkt):
            order.append(f"0x{pkt[0]:02X}")
            act0(pkt)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                w.die(m, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == m.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 321, "container": corpse,
                                             "kind": "gold"}
                w.items[w._item_serial()] = {"graphic": 0x0F15, "amount": 2, "container": corpse}
                clock.advance(0.5)
                loop.open_for((loop.backpack(loop.state()), True))
                if client_open:
                    # live 2026-12-16: 426 of the runner's 428 corpses opened by the client first, on the step in reach
                    loop.link.send(actions.dclick(corpse))
                    clock.advance(0.1)
                c = {"mob": m.serial, "name": "a shade wolf", "x": m.x, "y": m.y, "t": tamer.time.monotonic(),
                     "corpse": corpse}
                loop.human.sleep, loop.link.act = sleep, act
                loop.corpses.append(c)
                loop.loot(c)
        finally:
            store.close()
            simclock.uninstall(patched)
        out[client_open] = (order, sum(1 for it in w.items.values() if it.get("container") == corpse))
    (ours, left), (theirs, left2) = out[False], out[True]

    def lifts(order):
        n = order.count("0x07")
        return ["find", "0x07", "0x08"] + ["drag", "0x07", "0x08"] * (n - 1) if n >= 2 else None
    check("not opened yet: the corpse's 0x06 first, no pause before it; a 'find' pause, then the lifts, a 'drag' "
          "between them; every item taken", ours == ["0x06"] + (lifts(ours) or ["2+ lifts"]) and left == 0,
          str(out[False]))
    check("opened by the client: no second 0x06; a 'find' pause, then the lifts; every item taken",
          theirs == (lifts(theirs) or ["2+ lifts"]) and left2 == 0, str(out[True]))


def test_loot_bag():
    print("== the loot goes into the loot bag (the user's trapped pouch in the pack), closed, as his grid loot's 'Set "
          "loot bag' sends it; --loot-bag pack: the backpack as before ==")
    import actions
    import combat
    import hunt_return
    from sim import world as simworld
    out = {}
    for bag in (None, "pack"):
        w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, extra=["--loot-bag", "pack"] if bag else [])
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                w.die(m, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == m.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 321, "container": corpse,
                                             "kind": "gold"}
                gem = w._item_serial()
                w.items[gem] = {"graphic": 0x0F15, "amount": 2, "container": corpse}
                clock.advance(0.5)
                c = {"mob": m.serial, "name": "a shade wolf", "x": m.x, "y": m.y, "t": tamer.time.monotonic(),
                     "corpse": corpse}
                mark = len(loop.link.sent)
                loop.corpses.append(c)
                loop.loot(c)
                st = loop.state()
        finally:
            store.close()
            simclock.uninstall(patched)
        drops = [p for _, p in loop.link.sent[mark:] if p[0] == 0x08]
        out[bag] = {"drops_into": sorted({int.from_bytes(p[18:22], "big") for p in drops}),
                    "xy": {p[5:13] for p in drops}, "gem_in": w.items[gem]["container"],
                    "pouch_clicked": actions.dclick(simworld.LOOT_BAG) in [p for _, p in loop.link.sent[mark:]],
                    "left": sum(1 for it in w.items.values() if it.get("container") == corpse),
                    "carried": hunt_return.carried(st, {}, loop.loot_bags(st))["gold"],
                    "status_gold": st["world"]["self"].get("gold"), "hue": w.items[simworld.LOOT_BAG].get("hue")}
    bagged, packed = out[None], out["pack"]
    check("into the pouch: both drops' container the pouch, x and y 0x7FFFFFFF, the pouch never double-clicked (its "
          "trap kept), the corpse emptied; the pouch's gold counts as carried",
          bagged["drops_into"] == [simworld.LOOT_BAG] and bagged["xy"] == {b"\x7f\xff\xff\xff" * 2}
          and bagged["gem_in"] == simworld.LOOT_BAG and not bagged["pouch_clicked"] and bagged["hue"] == 38
          and bagged["left"] == 0 and bagged["carried"] == packed["carried"], str(out))
    check("--loot-bag pack: into the backpack, as before", packed["drops_into"] == [w.backpack]
          and packed["gem_in"] == w.backpack and packed["left"] == 0, str(packed))


def test_spare_armor():
    print("== after a corpse run: the platemail taken back from our corpse is spare once the suit is worn again (to be "
          "repaired and restocked onto the shelf); none while a suit layer is empty ==")
    import json
    import charsel
    import regear
    import task_wrap
    import tempfile
    import types
    import loop_hunt
    import memory
    me, pack, bag = 0x00104A60, 0x445E9F92, 0x429DE7C8
    worn_chest, spare_chest, spare_gorget = 0x40000001, 0x46CB0001, 0x46CB0002
    store = memory.Memory(os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db"))
    outfit = {"worn": {}, "armor": {"0x0D": {"serial": f"0x{worn_chest:08X}", "name": "platemail"}},
              "armor_hue": None, "spellbook": None, "bag": None, "pets": []}
    task_wrap.meta_set(store, charsel.meta_key(regear.OUTFIT_KEY, me), json.dumps(outfit))
    store.char_serial = me
    # what loot_own recorded as taken back from our corpse; the Kasa (the user's kit) is no part of it (live 16:42:27)
    kasa = 0x4097783F
    task_wrap.meta_set(store, charsel.meta_key(loop_hunt.CORPSE_SPARES_KEY, me),
                       json.dumps([spare_chest, spare_gorget]))
    runner = types.SimpleNamespace(memory=store, me=lambda st: me)

    def spares(chest_worn: bool) -> tuple[list, list]:
        items = {f"0x{pack:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{me:08X}"},
                 f"0x{bag:08X}": {"graphic": 0x0E76, "container": f"0x{pack:08X}"},
                 # the corpse run's take (live 14:42:15 "took 8 item(s) from our corpse: platemail gloves, ..."):
                 f"0x{spare_chest:08X}": {"graphic": 0x1415, "container": f"0x{pack:08X}"},
                 f"0x{spare_gorget:08X}": {"graphic": 0x1413, "container": f"0x{bag:08X}"},
                 f"0x{kasa:08X}": {"graphic": 0x2798, "container": f"0x{bag:08X}"}}
        if chest_worn:
            items[f"0x{worn_chest:08X}"] = {"graphic": 0x1415, "layer": 0x0D, "container": f"0x{me:08X}"}
        st = {"movement": {"self_serial": me}, "world": {"items": items, "self": {}}}
        return sorted(loop_hunt.HuntLoop.spare_armor(runner, st)), sorted([spare_chest, spare_gorget])
    got, want = spares(True)
    check("the suit worn: the corpse run's platemail and gorget are spare, the Kasa in the bag is not", got == want,
          (got, want))
    got, _ = spares(False)
    check("the chest layer empty: nothing spare (the re-gear wants a piece)", got == [], got)
    store.close()


def test_loot_bag_popped():
    print("== the loot bag popped mid-run (a Paralyze): the next live trapped pouch takes the loot; the popped one's "
          "loot still counts as carried ==")
    import combat
    import hunt_return
    from sim import world as simworld
    old, simworld.POUCHES = simworld.POUCHES, 1
    try:
        w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}, {"key": "shade wolf", "at": [5267, 650, 0]}],
                       seed=7)
    finally:
        simworld.POUCHES = old
    other = next(s for s, it in w.items.items() if it.get("kind") == "pouch" and s != simworld.LOOT_BAG)
    loop, clock, store, patched = hurt_loop(w, 100)
    buf, drops = io.StringIO(), []
    try:
        with contextlib.redirect_stdout(buf):
            for i, m in enumerate([m for m in w.mobs.values() if m.kind == "monster"][:2]):
                if i == 1:
                    w._dclick(simworld.LOOT_BAG)          # popped: hue 0, a hit
                    clock.advance(0.5)
                w.die(m, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == m.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 100 + i, "container": corpse,
                                             "kind": "gold"}
                clock.advance(0.5)
                mark = len(loop.link.sent)
                c = {"mob": m.serial, "name": "a shade wolf", "x": m.x, "y": m.y, "t": tamer.time.monotonic(),
                     "corpse": corpse}
                loop.corpses.append(c)
                loop.loot(c)
                drops.append(sorted({int.from_bytes(p[18:22], "big") for _, p in loop.link.sent[mark:]
                                     if p[0] == 0x08}))
            st = loop.state()
            carried = hunt_return.carried(st, {}, loop.loot_bags(st))["gold"]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the first corpse into the loot bag, the second (after its pop) into the other live pouch; both pouches' "
          "gold carried; 'loot bag now: any live trapped pouch: 0x…'",
          drops == [[simworld.LOOT_BAG], [other]] and carried == w._pack_gold()
          and f"loot bag now: any live trapped pouch: 0x{other:08X}" in buf.getvalue(),
          f"{drops} other 0x{other:08X} carried {carried} pack {w._pack_gold()}")


def test_loot_off_area_hitter():
    print("== a corpse beside a reanimated daemon still fighting the pets: no loot walk into its bone burst; looted "
          "from a clear tile, or once it is dead ==")
    import combat
    # live hunt-20261021-091743-38b6 09:54:10: "to the corpse: route 5 steps from (5247, 675)", "arrived at (5242, 676)",
    # a tile from the daemon at (5241, 675) fighting the pets, 8 s before its death (user 2026-10-21)
    out = {}
    for case, corpse_at, start in (("every tile near it in reach", (5242, 677), (5247, 675)),
                                   ("a clear tile within reach", (5245, 676), (5250, 672))):
        w = world_with([{"key": "reanimated daemon", "at": [5241, 675, 0]},
                        {"key": "shade wolf", "at": [corpse_at[0], corpse_at[1], 0]}], seed=7, start=start)
        d = next(m for m in w.mobs.values() if m.key == "reanimated daemon")
        wolf = next(m for m in w.mobs.values() if m.key == "shade wolf")
        d.spec = {**d.spec, "specials": [], "melee": [1, 1], "step_s": 999.0}
        d.hits = d.hits_max = 10 ** 6
        loop, clock, store, patched = hurt_loop(w, 100)
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        af = next(p for p in w.pets() if p.name == "AlaFlambe")
        world_tick, near = clock.on_advance, [99]

        def watch(now):
            world_tick(now)
            if d.alive:
                near[0] = min(near[0], sim_cheb(w.player.pos, d.pos))
        clock.on_advance = watch
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                for p, xy in ((gb, (5240, 674)), (af, (5236, 675))):
                    p.x, p.y = xy
                    p.mode, p.target = "stay", None
                d.target, d.threat = gb.serial, {gb.serial: 1e9}
                w._warm(d, True)
                w.die(wolf, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == wolf.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 500, "container": corpse,
                                             "kind": "gold"}
                clock.advance(1.0)
                c = {"mob": wolf.serial, "name": "a shade wolf", "x": corpse_at[0], "y": corpse_at[1],
                     "t": tamer.time.monotonic(), "corpse": corpse}
                loop.corpses.append(c)
                loop.loot(c)
                first = (c in loop.corpses, sum(1 for it in w.items.values() if it.get("container") == corpse),
                         w.player.pos[:2])
                if c in loop.corpses:                    # waiting: the daemon dies, then the corpse is looted
                    w.die(d, gb)
                    clock.advance(1.5)                   # past LOOT_DEFER_S
                    nxt = loop.loot_next()
                    if nxt is not None:
                        loop.loot(nxt)
        finally:
            store.close()
            simclock.uninstall(patched)
        out[case] = {"first": first, "nearest to the live daemon": near[0], "left": sum(
            1 for it in w.items.values() if it.get("container") == corpse), "queued": c in loop.corpses,
            "log": [l for l in buf.getvalue().splitlines() if "corpse" in l or "looting" in l or "looted" in l]}
    a, b = out["every tile near it in reach"], out["a clear tile within reach"]
    r = tamer.AREA_R["reanimated daemon"]
    check(f"never within {r - 1} of the live daemon; every tile near the corpse in reach: kept queued, then looted after "
          f"its death; a clear tile in reach: looted from there at once",
          a["nearest to the live daemon"] >= r and a["first"][0] and a["left"] == 0 and not a["queued"]
          and b["nearest to the live daemon"] >= r and not b["first"][0] and b["first"][1] == 0, str(out))


def test_loot_chased():
    print("== a vampire bat biting us, 2 tiles off after a step away: no loot walk; one that bites on the walk ends it ==")
    import combat
    import loop_hunt
    # live 2026-11-17 14:52:44-49 (hunt-20261117-133539-5af1): no swing packet from the bat, a duck 2 tiles off it, so
    # attackers() came back empty; "to the corpse: looting from (5177, 681)", 6 steps with it biting, 62 -> 26, dead there
    out = {}
    for case in ("gate", "walk"):
        start = (5247, 675)
        w = world_with([{"key": "vampire bat", "at": [5249 if case == "gate" else 5248, 675, 0]},
                        {"key": "shade wolf", "at": [5242, 677, 0]}], seed=7, start=start)
        bat = next(m for m in w.mobs.values() if m.key == "vampire bat")
        wolf = next(m for m in w.mobs.values() if m.key == "shade wolf")
        bat.hits = bat.hits_max = 10 ** 6
        if case == "gate":
            bat.hinder_until = 1e12                         # stays 2 off, no swing: the decision only
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5246, 674), (5246, 676)))
        buf, calls = io.StringIO(), {"loot": 0, "fight": []}
        try:
            with contextlib.redirect_stdout(buf):
                for p in w.pets():
                    p.mode, p.target = "stay", None
                bat.target, bat.threat = w.player.serial, {w.player.serial: 1e9}
                w._warm(bat, True)
                w.die(wolf, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == wolf.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 500, "container": corpse,
                                             "kind": "gold"}
                clock.advance(0.5)
                c = {"mob": wolf.serial, "name": "a shade wolf", "x": 5242, "y": 677, "t": tamer.time.monotonic(),
                     "corpse": corpse}
                loop.corpses.append(c)
                if case == "gate":
                    st = loop.state()
                    loop.hurt_t[loop.me(st)] = tamer.time.monotonic()      # bitten just now, as live 2.9 s before
                    real_loot = loop.loot
                    loop.loot = lambda cc: calls.__setitem__("loot", calls["loot"] + 1)
                    loop.fight = lambda t: calls["fight"].append(t)
                    for _ in range(6):                   # the decisions while it stands within CHASE_R of us
                        st = loop.state()
                        if sim_cheb(w.player.pos, bat.pos) > loop_hunt.CHASE_R or calls["loot"] or calls["fight"]:
                            break
                        loop.combat_step(st, loop.attackers(st), False)
                    loop.loot = real_loot
                    out[case] = {"loot calls": calls["loot"], "fight": calls["fight"], "pos": w.player.pos[:2],
                                 "bat": bat.pos[:2], "held": "not looting yet: " in buf.getvalue()}
                else:
                    h0, step = w.player.hits, clock.on_advance

                    def bite(now):                       # a bite once we are a step on the way
                        step(now)
                        if tuple(w.player.pos[:2]) != start and w.player.hits == h0:
                            w.hurt(w.player, 20, bat)
                    clock.on_advance = bite
                    loop.loot(c)
                    clock.on_advance = step
                    out[case] = {"queued": c in loop.corpses, "pos": w.player.pos[:2], "hits": (h0, w.player.hits),
                                 "stopped": "hit on the way" in buf.getvalue(),
                                 "left": sum(1 for it in w.items.values() if it.get("container") == corpse)}
        finally:
            store.close()
            simclock.uninstall(patched)
        out[case]["log"] = [l for l in buf.getvalue().splitlines() if "corpse" in l or "loot" in l][:6]
    g, k = out["gate"], out["walk"]
    check("bitten 2 tiles off a war-mode bat: no loot walk ('not looting yet'); a bite on the walk to the corpse: "
          "stopped, the corpse kept queued",
          g["loot calls"] == 0 and g["held"] and k["stopped"] and k["queued"] and k["left"] > 0, str(out))


def test_ally_left_alone():
    print("== a monster an ally (green) is fighting in sight: no 'All Kill' at it, the pets never hit it, its corpse "
          "not opened ==")
    # user 2026-10-28: "detect when a player already killing a mob is an ally (member of DTF or an allied guild, a
    # 'green' player) and not attack that mob ... we can loot the corpse, but we shouldn't". A tormented soul on Lord Phaze
    # (live 2026-10-19 10:10:57) with him green to us (notoriety 2): before the change, 'All Kill' within 6 s
    w = world_with([{"key": "tormented soul", "at": [5236, 677, 0]}], seed=7, start=(5243, 674), others=True)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 3000
    phaze = w.add_other(5236, 676, w.stand_z(5236, 676, w.player.z), name="Lord Phaze", stay=1e6, dps=100.0, noto=2)
    m.target, m.threat, phaze.target = phaze.serial, {phaze.serial: 1e9}, m.serial
    w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            after = 0
            for _ in range(120):
                clock.advance(0.5)
                for p in w.pets():
                    if p.target is None:
                        w._warm(p, True)    # live: guarding, in war mode at Logan's side between fights
                loop.tick()
                after += m.serial not in w.mobs or not m.alive
                if after > 20:
                    break
    finally:
        store.close()
        simclock.uninstall(patched)
    ours = sum(v for s, v in m.damage_by.items() if s in {p.serial for p in w.pets()} | {w.player.serial})
    corpse = next((it for it in w.items.values() if it.get("kind") == "corpse" and it["owner"] == m.serial), None)
    check("Lord Phaze killed it alone: no 'All Kill' at it, no damage of ours, its (grey) corpse never opened",
          not m.alive and w.metrics["kill_on_allies"] == 0 and ours == 0 and corpse is not None and corpse["ally"]
          and w.metrics["ally_corpse_opens"] == 0,
          f"alive {m.alive} kill commands {w.metrics['kill_on_allies']} ours {ours} corpse "
          f"{corpse and corpse['noto']} opens {w.metrics['ally_corpse_opens']}")


def daemon_on_elsa(start):
    """Live 2026-10-23 23:29 (hunt-20261023-220741-f118): a reanimated daemon at (5240, 700) fighting LiquidElsa, Logan
    at `start`, the pets beside him held out of it (live they never engaged it)."""
    w = world_with([{"key": "reanimated daemon", "at": [5240, 700, 0]}], seed=7, start=start, others=True)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    elsa = w.add_other(5239, 701, w.stand_z(5239, 701, w.player.z), name="LiquidElsa", stay=1e6, dps=1.0)
    m.target, m.threat, elsa.target = elsa.serial, {elsa.serial: 1e9}, m.serial
    w._warm(m, True)
    return w, m


def test_kill_unseen_once():
    print("== 'All Kill' answered 'Target cannot be seen.': not again while we and it stand where it was refused ==")
    # live 23:29:47 and 23:29:59 from (5241, 693): the daemon on us behind a wall, refused twice 12 s apart (LOS_BLOCK_S
    # then KILL_REPEAT_S); the user: "keeps trying to 'All Kill' a reanimated demon that is not in line of sight"
    w, m = daemon_on_elsa((5241, 693))
    loop, clock, store, patched = hurt_loop(w, 100)
    loop.attackers = lambda st: [{"serial": f"0x{m.serial:08X}"}]
    sent = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for phase, xy in (("behind the wall", None), ("a tile that sees it", (5242, 694))):
                if xy is not None:
                    w.player.x, w.player.y = xy
                mark = w.metrics["kill_commands"]
                for _ in range(80):
                    clock.advance(0.5)
                    for p in w.pets():
                        p.mode, p.target = "stay", None
                    loop.team.fight(m.serial)
                sent[phase] = w.metrics["kill_commands"] - mark
    finally:
        store.close()
        simclock.uninstall(patched)
    check("one refused 'All Kill' in 40 s behind the wall; sent again once a step sees it",
          sent["behind the wall"] == 1 and sent["a tile that sees it"] >= 1, str(sent))


def test_theirs_passed_over():
    print("== a monster on another player, on neither us nor the pets: passed over at full hits and at half, no 'All "
          "Kill' (playbook P16: their fight, their kill) ==")
    # until 2026-12-17 'All Kill' at it from 96 % of its hits up (simulator 2026-10-24: 63 of 63 such kills left a blue
    # corpse); live 2026-12-16 22:03:55 the Seer: "a barbed prowler is fighting Lord WillowH: All Kill at it"
    from sim import packets as P
    out = {}
    for frac in (1.0, 0.5):
        w, m = daemon_on_elsa((5242, 694))
        m.hits = m.hits_max * frac
        loop, clock, store, patched = hurt_loop(w, 100)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                w.send(P.hits(m.serial, m.pct(), 100))
                for _ in range(10):
                    clock.advance(0.5)
                    loop.team.fight(m.serial)
                out[frac] = (w.metrics["kill_on_others"], loop.skip.get(m.serial, 0) > tamer.time.monotonic())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("full hits and half: passed over, no 'All Kill'", out[1.0] == (0, True) and out[0.5] == (0, True), str(out))


def test_patrol_off_passed_over_area_hitter():
    print("== the patrol stays out of a passed-over reanimated daemon's bone burst: no patrol/stand-off ping-pong ==")
    # live 23:29:34-23:30:19: dropped (pinned 15 s), the patrol went on to (5243, 698) 3 tiles from it, the bone burst
    # (-34, -41) and the stand-off back to (5241, 693): six rounds
    import crawl
    import time
    w, m = daemon_on_elsa((5241, 693))
    loop, clock, store, patched = hurt_loop(w, 100)
    inside = standoffs = 0
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5243, 698)))
            c.seek_for = m.serial
            loop.skip[m.serial] = time.monotonic() + 60
            for _ in range(80):
                clock.advance(0.5)
                for p in w.pets():
                    p.mode, p.target = "stay", None
                loop.tick()
                inside += sim_cheb(w.player.pos, m.pos) <= tamer.AREA_R["reanimated daemon"]
            standoffs = out.getvalue().count("stand-off to")
    finally:
        store.close()
        simclock.uninstall(patched)
    check("40 s: never in its reach, no stand-off", inside == 0 and standoffs == 0,
          f"half-seconds in reach {inside}, stand-offs {standoffs}")


def test_walk_past_purger_on_another():
    print("== an awake corpse purger on another player's pets in the corridor: the patrol walks past it; no cover, "
          "no 'GraveRobber is fighting' ==")
    # live 2026-10-24 19:01:21-19:02:07 (hunt-20261024-185409-49f0): Gix's boreal faerie wyrm and colossal blade on a
    # purger at (5267, 653), passed over at 19:01:08; "patrol to (5243, 716)" south past it stopped in its shot
    # ("GraveRobber is fighting"), "cover: the corpse purger shoots us here; to (5267, 648)", the patrol again: nine
    # rounds in 46 s. User: "We can just walk past when one is fighting someone else"
    import crawl
    import threats
    import time
    w = world_with([{"key": "corpse purger", "at": [5267, 653, 0]}], seed=7, start=(5267, 648), others=True)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    other = w.add_other(5266, 654, w.stand_z(5266, 654, w.player.z), name="Gix of Phyrexia", stay=1e6, dps=1.0)
    m.target, m.threat, other.target = other.serial, {other.serial: 1e9}, m.serial
    w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 100)
    south = []
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            loop.skip[m.serial] = time.monotonic() + 1e6          # passed over, as live
            clock.advance(1.0)
            # guarding pets keep war mode on between fights live (f64 on GraveRobber all through 19:01:18-50); the
            # simulator drops it without a target, so the state is set as live: beside the fight, in war mode
            st = loop.state()
            gbm = st["world"]["mobiles"][f"0x{next(p for p in w.pets() if p.name == 'GraveRobber').serial:08X}"]
            gbm["x"], gbm["y"] = 5267, 652
            gbm["flags"] = (gbm.get("flags") or 0) | threats.FLAG_WARMODE
            busy = loop.pets_busy(st)
            c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5243, 716)))
            for _ in range(80):                           # 40 s
                clock.advance(0.5)
                loop.tick()
                south.append(w.player.pos[1])
            covers = out.getvalue().count("cover: the corpse purger shoots us here")
    finally:
        store.close()
        simclock.uninstall(patched)
    check("40 s: no cover, no wait out of its shot, the patrol on south past it", covers == 0
          and "waiting out of it" not in out.getvalue() and max(south) >= 700,
          f"covers {covers}, southmost y {max(south) if south else None}")
    check("...a guarding pet beside it isn't 'fighting' it (it is on Gix's)", busy is None, str(busy))


def test_pets_stuck_off_fight():
    print("== the pets standing locked on a monster on someone else's side, out of their reach: 'All Follow Me', not a "
          "rejoin/patrol ping-pong ==")
    # live 2026-10-24 21:40:53-21:41:31 (hunt-20261024-211218-bab0): 'All Kill' at a reanimated daemon at (5237, 701) on
    # another player's giant swamp beetle, the target dropped, 'All Guard Me'; the three pets stood 34 s in war mode at
    # (5243, 692), 9-10 off it, with no attack of their own (capture replay), and the patrol (stopped "GirthyEarthy at
    # 9"), the reposition out of its reach and "back to GirthyEarthy" went round seven times in 45 s. 'All Guard Me'
    # mid-fight doesn't call them off (docs/NOTES.md); 'All Follow Me' does (the simulator's command rules)
    import crawl
    w = world_with([{"key": "reanimated daemon", "at": [5237, 701, 0]}], seed=7, start=(5243, 691), others=True)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    other = w.add_other(5236, 702, w.stand_z(5236, 702, w.player.z), name="Gix of Phyrexia", stay=1e6, dps=1.0)
    m.target, m.threat, other.target = other.serial, {other.serial: 1e9}, m.serial
    w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 100)
    stuck = {p.serial for p in w.pets()}          # standing locked on it, out of their reach, until a command calls
    pet_step = w._pet                             # them off: in war mode, no step, no attack (the capture replay)

    def locked(p):
        if p.mode == "follow":
            stuck.discard(p.serial)
        if p.serial not in stuck:
            return pet_step(p)
        p.target = None
        w._warm(p, True)
    w._pet = locked
    rejoins = follows = 0
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5231, 722)))
            now = tamer.time.monotonic()                          # the simulator's clock
            loop.skip[m.serial] = now + 1e6                       # passed over, as live
            loop.team.guard_needed, loop.team.guard_t = False, now   # 'All Guard Me' just said
            f0, g0 = w.metrics["follow_commands"], w.metrics["guard_commands"]
            for _ in range(120):                                  # 60 s
                clock.advance(0.5)
                loop.tick()
            follows = w.metrics["follow_commands"] - f0
            guards = w.metrics["guard_commands"] - g0
            rejoins = out.getvalue().count("back to the pets: route")
            # the patrol reaches its waypoint: on its tile, or in sight within crawl.SEEN_R (Crawl.interrupt's stop)
            on = any(s in out.getvalue() for s in ("patrol to (5231, 722): arrived",
                                                   "patrol to (5231, 722): stopped (looked at it from"))
    finally:
        store.close()
        simclock.uninstall(patched)
    far = max(sim_cheb(p.pos, w.player.pos) for p in w.pets())
    modes = sorted({p.mode for p in w.pets()})
    check("60 s: one walk back to the stuck pets, then 'All Follow Me'; they come, the patrol goes on, 'All Guard Me'",
          rejoins <= 1 and follows == 1 and not stuck and on and far <= 8 and guards >= 1 and modes == ["guard"],
          f"walks back {rejoins}, 'All Follow Me' {follows}, still stuck {len(stuck)}, patrol on {on}, pets {far} off, "
          f"'All Guard Me' {guards}, modes {modes}")


def test_pets_locked_off_floor():
    print("== the pets on a wall top locked on a monster 20 z below them: 'All Follow Me', not a hold on 'X is fighting' ==")
    # live 2026-11-15 14:19:29-14:26 (hunt-20261115-131045-6072, Ossuary level 2): the pets up the ramp at (5634-5629,
    # 1290) onto the z 0 level and the wall top at (5627, 1284, 0), a black cat at (5627, 1283, -20) below them, war mode
    # on both sides, no hit either way; "crawl: not patrolling yet: SlipAndSlide is fighting" for 6.5 min
    import crawl
    cat_at = (5627, 1283)
    w = ossuary_world((5633, 1281), [{"key": "black cat", "at": [*cat_at, -20]}], seed=7, z=-20)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "melee": None, "ranged": None, "step_s": 1e9}     # live: it stood there and struck nothing
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():                            # claimed beside us, then up on the wall top
        p.x, p.y, p.z = 5627, 1284, 0
    m.target, m.threat = w.pets()[0].serial, {w.pets()[0].serial: 1e6}
    w._warm(m, True)
    stuck = {p.serial for p in w.pets()}          # locked on it until a command calls them off: war mode, no step
    pet_step = w._pet

    def locked(p):
        if p.mode == "follow":
            stuck.discard(p.serial)
        if p.serial not in stuck:
            return pet_step(p)
        p.target = None
        w._warm(p, True)
    w._pet = locked
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            f0 = w.metrics["follow_commands"]
            for _ in range(120):                                  # 60 s
                clock.advance(0.5)
                loop.tick()
            follows = w.metrics["follow_commands"] - f0
    finally:
        store.close()
        simclock.uninstall(patched)
    text = out.getvalue()
    zs = sorted({p.z for p in w.pets()})
    check("60 s: 'All Follow Me' at the locked pets, once; they come off the wall top, the patrol goes on, they with us",
          follows == 1 and not stuck and "stands locked on a black cat" in text
          and all(abs(p.z - w.player.z) <= 10 and sim_cheb(p.pos, w.player.pos) <= 8 for p in w.pets()),
          f"'All Follow Me' {follows}, still stuck {len(stuck)}, pets' z {zs}, ours {w.player.z}, "
          f"pets {max(sim_cheb(p.pos, w.player.pos) for p in w.pets())} off, holds {text.count('is fighting')}")


def test_to_pets_floor():
    print("== a jackal spirit on Logan at z 20 in Ossuary level 3's two-layer room, the pets at z 0 under them: onto the "
          "pets' floor, the jackal after him, the pets on it ==")
    # simulator, Ossuary level 3 (seed 48 01:16:00-01:16:51): the room at x 5619-5638, y 1116-1141 has a floor at z 0 and
    # one at z 20 over it; a jackal spirit at z 20 on Logan, the pets 1-2 tiles off at z 0 swinging at nothing, dead
    w = ossuary_world((5627, 1123), [{"key": "jackal spirit", "at": [5627, 1122, 20]}], seed=7, z=20)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    m.hits = m.hits_max = 100000                  # it lives; its melee on Logan small, so he lives too
    m.spec = {**m.spec, "melee_player": [1, 2], "specials": []}
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5628, 1125), (5626, 1125)))
    for p in w.pets():
        p.z = 0
    m.target, m.threat = w.player.serial, {w.player.serial: 1e6}
    w._warm(m, True)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            for _ in range(60):                   # 30 s
                clock.advance(0.5)
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    by_pets = sum(m.damage_by.get(p.serial, 0) for p in w.pets())
    # before: 3,175 in 30 s, all GraveRobber's where the jackal's walk brought it within 15 z; the phoenix none
    check("30 s: Logan onto the pets' floor, the jackal spirit after him, both pets on it (10,000+ of theirs on it)",
          by_pets >= 10000 and abs(m.z - w.pets()[0].z) <= 15,
          f"Logan {w.player.pos}, jackal {m.pos}, pets {[p.pos for p in w.pets()]}, the pets' damage on it {by_pets}")


def test_passed_over_then_on_us():
    print("== a monster passed over that comes on us: 'All Kill' at it stands, no 'All Guard Me' a second later ==")
    # simulator, Ossuary level 3 (seed 13 00:25:32-00:26:45): a jackal spirit passed over ("it can't see us from 6
    # tiles"), on Logan 6 s later; each 'All Kill' at it read as dropped a second after (its skip still on) and
    # 'All Guard Me' sent, for the skip's 60 s
    import time as _time
    x, y = OSS_L3
    w = ossuary_world(OSS_L3, [{"key": "jackal spirit", "at": [x, y - 1, 0]}], seed=7)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "melee_player": [1, 2], "specials": []}
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x + 3, y + 1), (x + 3, y + 2)))
    m.target, m.threat = w.player.serial, {w.player.serial: 1e6}
    w._warm(m, True)
    loop.skip[m.serial] = _time.monotonic() + 60.0
    pet_step = w._pet

    def kill_only(p):                             # guarding, they don't take it on (in the run they couldn't reach it)
        if p.mode == "kill":
            return pet_step(p)
        p.target = None
    w._pet = kill_only
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            for _ in range(30):                   # 15 s
                clock.advance(0.5)
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    text = out.getvalue()
    kills, dropped = text.count('said "All Kill"'), text.count("dropped: the pets off guard")
    by_pets = sum(m.damage_by.get(p.serial, 0) for p in w.pets())
    check("15 s: 'All Kill' at it, never read as dropped, the pass-over gone; the pets on it",
          kills > 0 and not dropped and m.serial not in loop.skip and by_pets > 0,
          f"All Kill {kills}, dropped {dropped}, skip {m.serial in loop.skip}, the pets' damage on it {by_pets}")


def test_others_corpse_not_looted():
    print("== a monster another player did most of the damage to: its corpse is blue, the runner doesn't open it ==")
    # live loot rights (docs/HUNT_LOOP.md "Loot rights"): the most damage takes the corpse; 160 of 164 monsters seen
    # killed by another player on Maus 3 left a blue one (docs/NOTES.md "Other players at the Mausoleum")
    # the shade wolf fights a pet of ours as Lord Phaze fights it: on the pets, so the pets fight it (another player's
    # monster on neither us nor the pets is passed over: test_theirs_passed_over)
    w = world_with([{"key": "shade wolf", "at": [5236, 677, 0]}], seed=7, start=(5243, 674), others=True)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 6000
    other = w.add_other(5236, 676, w.stand_z(5236, 676, w.player.z), name="Lord Phaze", stay=1e6, dps=1500.0)
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5237, 677), (5242, 674)))
    pet = w.pets()[0]
    m.target, m.threat, other.target = pet.serial, {pet.serial: 1e9}, m.serial
    w._warm(m, True)
    gold0 = w.metrics["gold_looted"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            after = 0
            for _ in range(120):
                clock.advance(0.5)
                loop.tick()
                after += m.serial not in w.mobs
                if after > 20 and not loop.corpses:      # 10 s after the death: the runner's loot pass is over
                    break
    finally:
        store.close()
        simclock.uninstall(patched)
    corpse = next((it for it in w.items.values() if it.get("kind") == "corpse" and it["owner"] == m.serial), None)
    hurt_by_pets = sum(v for s, v in m.damage_by.items() if s in {p.serial for p in w.pets()})
    check("the kill is the other player's: a blue corpse", corpse is not None and corpse["others"] and corpse["noto"] == 1,
          f"corpse {corpse and {k: corpse[k] for k in ('noto', 'others')}}, damage {m.damage_by}")
    check("the pets fought it (the runner's kill to credit), the corpse never opened, no gold from it",
          hurt_by_pets > 0 and w.metrics["blue_corpse_opens"] == 0 and w.metrics["gold_looted"] == gold0
          and loop.totals["lost_kills"] == 1,
          f"pets' damage {hurt_by_pets}, opens {w.metrics['blue_corpse_opens']}, gold {w.metrics['gold_looted'] - gold0}, "
          f"lost kills {loop.totals['lost_kills']}")


def test_leave_called_off():
    print("== a hurt leave healed on the way out is called off; one still hurt goes through ==")
    from agent_link import Abort, cheb
    # live 20261015_171928 18:57:20-40: out at 8/100, 98 by the gate, then waited there in a banshee's sight
    out = {}
    for healed in (True, False):
        w = world_with([], seed=7, start=(5207, 726))
        loop, clock, store, patched = hurt_loop(w, 8)
        world_tick, t0 = clock.on_advance, []

        def heal_up(now, world_tick=world_tick, t0=t0, w=w, healed=healed):
            world_tick(now)
            t0.append(now)
            if now - t0[0] > 3:
                w.player.hits = 98 if healed else min(w.player.hits, 40)
        clock.on_advance = heal_up
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    loop.tick()
                except Abort:
                    pass                                   # gone: no --enter-recall in the test
            out[healed] = (loop.visit is not None, cheb(w.player.pos, loop.leave_gate),
                           sorted({p.mode for p in w.pets()}))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("healed: still on the visit, short of the gate, the pets back on guard; hurt: through it",
          out[True][0] and out[True][1] > 1 and out[True][2] == ["guard"] and not out[False][0], str(out))


def test_leave_from_far():
    print("== a leave from more than GATE_THROUGH_R tiles off the gate walks to it and through ==")
    from agent_link import Abort, cheb
    # live 18:28:22-45 (hunt-20261017-181520-e0ca): the hits leave at (5261, 652), 58 tiles from the gate, read
    # as through it before a step; four recalls in the dungeon, then aborted at 9/100
    w = world_with([], seed=7, start=(5261, 652))
    loop, clock, store, patched = hurt_loop(w, 8)
    world_tick = clock.on_advance

    def stay_hurt(now):
        world_tick(now)
        w.player.hits = min(w.player.hits, 30)          # no heal calls the leave off (test_leave_called_off)
    clock.on_advance = stay_hurt
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                loop.tick()
            except Abort:
                pass                                   # gone: no --enter-recall in the test
    finally:
        store.close()
        simclock.uninstall(patched)
    check("out of the Mausoleum (through the gate), not standing where the leave fired",
          cheb(w.player.pos, (5261, 652)) > 100, str(w.player.pos))


def test_leave_pet_out_of_view():
    print("== a planned leave (time up) with a pet out of view: back to where it was last seen first, then out with "
          "both pets; no 'going on' without it ==")
    # live 2026-10-31 19:14:58 (hunt-20261031-184304-5745): the V* leave walked to the gate from 31 tiles off the pets
    # fighting out of view, "to the moongate: waiting for the pets (Bussin out of view)", "the pets aren't within 3
    # tiles after 20 s; going on"; they died there, then Logan (docs/NOTES.md "Tidal Tomb level 2: the leave without the
    # pets"). Before: the same walk here, through the gate without the pet ("PETS LEFT BEHIND")
    import loop_hunt
    from agent_link import Abort, cheb
    w = world_with([], seed=7, start=(5207, 726))
    loop, clock, store, patched = hurt_loop(w, 100)
    far = w.pets()[1]
    spec = far.spec
    world_tick, buf = clock.on_advance, io.StringIO()

    def tick(now):
        world_tick(now)
        if far.spec is not spec and cheb(w.player.pos, far.pos) <= 12:
            far.spec, far.next_step = spec, w.t              # it stood where it was last seen till we came near
    try:
        with contextlib.redirect_stdout(buf):
            w._teleport(far, (5261, 652, 0))
            w._moved(far)
            far.spec = {**spec, "step_s": 1e9}
            clock.advance(1.0)
            loop.team.seen_at[far.serial] = (5261, 652)      # last seen alive there
            clock.on_advance = tick
            loop.args.timeout, loop.t0 = 60, loop_hunt.time.monotonic() - 61     # time is up: a planned leave
            gone = False
            while not gone and clock.elapsed < 600 and w.player.alive:
                try:
                    gone = loop.tick()
                except Abort:
                    break
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("'back to the pets before leaving', out of the Mausoleum with both pets beside Logan; no 'going on', no "
          "PETS LEFT BEHIND (before: through the gate without it)",
          "back to the pets before leaving" in out and "going on" not in out and "PETS LEFT BEHIND" not in out
          and cheb(w.player.pos, (5207, 726)) > 100 and all(cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          f"at {w.player.pos} pets {[(p.name, p.pos) for p in w.pets()]} "
          f"{[ln for ln in out.splitlines() if 'pets' in ln or 'LEAVING' in ln][:6]}")


def test_leave_pet_hurt_held():
    print("== a planned leave's walk back to a pet stopped by our own hits: the tick heals first, then walks; no "
          "'back to' ticks without a heal ==")
    # live 2026-12-11 00:28:55-58 (hunt-20261210-223923-2dbf, Tidal Tomb level 2): the stop's walk back to Bussin, Logan at
    # 21-57 hits, "back to Bussin at (6916, 2026) (12 tiles)" 20 times in 3 s, the walk stopped at once (gather_stop:
    # hurt) and the tick ended on it, no heal, no fight; dead. Before: 500 such ticks here, no heal, the clock stood still
    import loop_hunt
    from agent_link import Abort
    w = world_with([], seed=7, start=(5207, 726))
    loop, clock, store, patched = hurt_loop(w, 40)
    far = w.pets()[1]
    buf, hits = io.StringIO(), []
    try:
        with contextlib.redirect_stdout(buf):
            w._teleport(far, (5261, 652, 0))
            w._moved(far)
            far.spec = {**far.spec, "step_s": 1e9}
            clock.advance(1.0)
            loop.team.seen_at[far.serial] = (5261, 652)      # last seen alive there
            loop.args.timeout, loop.t0 = 60, loop_hunt.time.monotonic() - 61     # time is up: a planned leave
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 20 and w.player.alive and len(hits) < 200:
                try:
                    if loop.tick():
                        break
                except Abort:
                    break
                hits.append(w.player.hits)
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    backs = sum("back to AlaFlambe" in ln for ln in out.splitlines())
    check("healed above --heal-at within 20 s, at most 5 'back to AlaFlambe' lines (before: 500 ticks at 40-45 hits)",
          max(hits, default=0) >= 80 and backs <= 5 and "heal potion" in out,
          f"hits {hits[:2]}..{hits[-2:]} over {len(hits)} ticks, {backs} 'back to' lines")


def test_leave_pets_fight_in_view():
    print("== a planned leave with the pets 12 off in view, fighting a combustive zoa: wait out of their fight, no walk "
          "back into its scorch's reach ==")
    # live 2026-12-11 00:28:43-58 (hunt-20261210-223923-2dbf, Tidal Tomb level 2): the stop's "done: Bussin at 12; back to
    # the pets before leaving" walked Logan from his stand-off to 4 off Bussin on a combustive zoa, its scorch, a frenzyfin,
    # dead. Before: here the walk to 4 off the pets and the stand-off back out
    import loop_hunt
    from agent_link import Abort, cheb
    pets_at = (6887, 2068)                                  # 2 from the zoa: fighting it (PET_BUSY_R)
    w, z, rolled, (loop, clock, store, patched) = _zoa_case((6899, 2066), loop_hits=100, extra=("--no-peace",))
    for p in w.pets():
        w._place(p, (pets_at[0], pets_at[1], ZOA_L2[2]), d=0)
        w._warm(p, True)
    buf, near = io.StringIO(), 99
    try:
        with contextlib.redirect_stdout(buf):
            loop.args.timeout, loop.t0 = 60, loop_hunt.time.monotonic() - 61     # time is up: a planned leave
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 40 and w.player.alive:
                try:
                    if loop.tick():
                        break
                except Abort:
                    break
                near = min(near, cheb(w.player.pos, pets_at))
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("'waiting out of their fight', never nearer the pets than 8, no scorch on Logan (before: walked to 4 off)",
          "waiting out of their fight" in out and near >= 8 and not any(v is w.player for _, v, _ in rolled),
          f"nearest {near} {[ln for ln in out.splitlines() if 'back to' in ln or 'waiting out' in ln][:3]}")



def test_levels():
    print("== run.py --level: each scenario's levels arrive where their last teleporter lands; a level's ways in and out "
          "become the runner's defaults, given ones win ==")
    from sim import run as simrun
    from sim.scenario import levels, select_level
    for name in ("mausoleum", "tidal_tomb", "ossuary", "cavernam"):
        sc = load(name)
        lvs = levels(sc)
        tps = {tuple(t["from"]): t["to"] for t in sc["teleporters"]}
        bad = []
        for lv in lvs:
            if lv.get("default"):
                continue
            via = lv.get("enter_via", sc["runner"].get("enter_via") or [])
            missing = [p for p in via if tuple(p) not in tps]
            arrival = tps.get(tuple(via[-1])) if via else sc["recall"]["rows"][1]["at"]
            if missing or "area" not in lv or lv.get("start") != arrival:
                bad.append((lv["name"], missing, lv.get("start"), arrival))
        check(f"{name}: one level is the scenario's own, every other has an area and starts on its arrival",
              sum(1 for lv in lvs if lv.get("default")) == 1 and not bad, str(bad))
    sc = load("tidal_tomb")
    select_level(sc, "3")
    pairs = lambda args, flag: [args[i + 1:i + 3] for i, a in enumerate(args) if a == flag]  # noqa: E731
    walk = simrun.runner_args(sc, [], 10)
    at = simrun.runner_args(sc, [], 10, at_hunt=True)
    own = simrun.runner_args(sc, ["--enter-via", "6718", "1984", "--leave-gate", "6913", "2071"], 10)
    check("level 3: in by both strips, level 2 fought through, out up the strip to level 2's gate",
          pairs(walk, "--enter-via") == [["6609", "2060"], ["6884", "1929"]]
          and pairs(walk, "--fight-via") == [["6884", "1929"]] and pairs(walk, "--leave-gate") == [["6897", "1992"]]
          and pairs(walk, "--leave-via") == [["7161", "2221"]] and sc["area"] == [7047, 1906, 7257, 2223], str(walk))
    check("--at-hunt: no way in, the start on level 3's arrival",
          "--enter-via" not in at and "--fight-via" not in at and sc["player"]["start"] == [7162, 2221, -50], str(at))
    check("given ways in and out replace the level's (no --fight-via or --leave-via of its own left)",
          pairs(own, "--enter-via") == [["6718", "1984"]] and "--fight-via" not in own and "--leave-via" not in own
          and pairs(own, "--leave-gate") == [["6913", "2071"]], str(own))
    trips = {}
    for name in ("2", "3", "4"):
        sc = load("ossuary")
        select_level(sc, name)
        trips[name] = sc.get("trip", {}).get("hunt_s")
    check("--compare's live trip is the level's own: the Ossuary's level 2 its runner visits, level 3 (the default) the "
          "scenario's, level 4 none (not level 3's)",
          trips["2"] == 6151.0 and trips["3"] == load("ossuary")["trip"]["hunt_s"] and trips["4"] is None, str(trips))
    crawl = {}
    for name in (None, "3", "2", "4"):
        sc = load("ossuary")
        select_level(sc, name)
        a = simrun.runner_args(sc, [], 30)
        crawl[name] = (pairs(a, "--fight-via"), [a[i + 1:i + 5] for i, v in enumerate(a) if v == "--crawl-avoid"],
                       pairs(a, "--leave-gate"))
    l3 = ([["5683", "1363"]], [["5618", "1114", "5640", "1142"], ["5558", "985", "5605", "1046"],
                               ["5645", "1078", "5662", "1102"]],
          [["5577", "1095"]])
    check("the Ossuary's level 3 (the default, named or not): level 2 fought through, the two-layer room's, the "
          "north-west room's and the pillared hall's boxes kept out of, out by its crimson gate; levels 2 and 4 neither (a level's own "
          "crawl_avoid over the scenario's)",
          crawl[None] == crawl["3"] == l3 and crawl["2"] == ([], [], [["5672", "1277"]])
          and crawl["4"][:2] == ([], []), str(crawl))
    given = simrun.runner_args(load("ossuary"), ["--no-crawl-avoid"], 30)
    check("...and --no-crawl-avoid after -- drops them",
          "--crawl-avoid" not in given and "--no-crawl-avoid" not in given, str(given))
    try:
        select_level(load("mausoleum"), "9")
        refused = None
    except ValueError as e:
        refused = str(e)
    check("a level the scenario hasn't (the Mausoleum's 9) is refused, naming the ones it has (1, 2, 3)",
          refused is not None and all(n in refused for n in ("1", "2", "3")),
          str(refused))


def test_instrument():
    print("== the instrument last played is gone: the prompt answered with one from the pack (a lap harp, a psaltery, a "
          "shawm, a vielle, a hurdy-gurdy); none: skills off, and no recall in ==")
    # live 20261015_171928 after the 18:40 death: 54 "What instrument shall you play?" answered with the
    # skill's target ("That is not a musical instrument."), every bard skill and song lost for two runs. Live
    # 2026-10-25 17:24:23 Logan's durable psaltery (0x4E2A, not in INSTRUMENT_GRAPHICS then) broke; the visit went on
    # without bard skills, and nothing kept a run from recalling in without one
    import loop_hunt
    out = {}
    for spare in (0x0EB2, 0x4E2A, 0x4E2E, 0x4E30, 0x4E28, None):   # shawm: live 2026-10-26 18:41 refused, his only one;
        #                 vielle 0x4E30: live 2026-10-31 14:41:43, hurdy-gurdy 0x4E28: 2026-11-10 22:40:39, the same
        w = world_with([{"key": "shade wolf", "at": [5268, 648, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        lute = w.played
        del w.items[lute]
        if spare is not None:
            w.items[0x416ACB89] = {"graphic": spare, "amount": 1, "container": w.backpack, "kind": "instrument"}
        loop, clock, store, patched = hurt_loop(w, 100)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                try:
                    loop.check_instrument()
                    refused = None
                except loop_hunt.Abort as e:
                    refused = str(e)
                mark = len(loop.link.events)
                loop.team.use(tamer.SKILL_DISCORD, m.serial)
                answers = [tamer.bard_answer(e) for e in loop.link.events[mark:] if tamer.bard_answer(e)]
                low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                       if j[0] == "low_supplies" and "instrument" in (j[1] or "")]
                out[spare] = (w.played == (0x416ACB89 if spare else lute), any(a[1] in ("ok", "fail") for a in answers),
                              loop.team.no_instrument, refused is not None and "no instrument" in refused, len(low) > 0)
        finally:
            store.close()
            simclock.uninstall(patched)
    check("the lap harp, the psaltery, the shawm, the vielle or the hurdy-gurdy picked and the discord answered, the "
          "recall in allowed; with none, the bard skills off and no recall in (low_supplies)",
          out[0x0EB2] == out[0x4E2A] == out[0x4E2E] == out[0x4E30] == out[0x4E28] == (True, True, False, False, False)
          and out[None] == (True, False, True, True, True),
          str(out))


def test_recall_charges():
    print("== no recall in without a charge for the way in and the way home (no Recall to cast) ==")
    # live 2026-10-25 17:53:38-49 (hunt-20261025-172927-2bc3): the recall home took the tome's last charge, the recall
    # in failed on the spell ("reagents"); at 1 charge the home recall would have failed at Totem with the loot
    import loop_hunt
    out = {}
    for charges in (36, 2, 1):
        w = world_with([{"key": "shade wolf", "at": [5268, 648, 0]}], seed=7)
        w.items[0x444AB1F3]["charges"] = charges
        loop, clock, store, patched = hurt_loop(w, 100)
        loop.args.enter_recall = 0x444AB1F3            # §5's command: in and home by the same tome
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                try:
                    loop.check_charges()
                    refused = None
                except loop_hunt.Abort as e:
                    refused = str(e)
                low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                       if j[0] == "low_supplies" and "recall charges" in (j[1] or "")]
                out[charges] = (refused is not None and "not going in" in refused, len(low))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("36 or 2 charges (in and home, one tome): in; 1: not going in, one low_supplies",
          out == {36: (False, 0), 2: (False, 0), 1: (True, 1)}, str(out))


@contextlib.contextmanager
def aspect_menu(charges):
    """loop_hunt's Aspect Mastery read and armor verdict stubbed (the simulator has no menu): the armor's Command
    aspect on, `charges` Arcane Essence."""
    import loop_hunt
    saved = loop_hunt.aspects.read, loop_hunt.aspects.armor_check
    loop_hunt.aspects.read = lambda io, human: {"charges": charges}
    loop_hunt.aspects.armor_check = lambda menu, world, me: {
        "ok": True, "why": None, "aspect": "Command", "hue": 1782, "charges": menu["charges"],
        "aspected": ["arms", "chest", "gloves", "gorget", "legs"], "plain": []}
    try:
        yield
    finally:
        loop_hunt.aspects.read, loop_hunt.aspects.armor_check = saved


def test_essence():
    print("== Arcane Essence: no trip in under 15 kills' worth, the leave under 5 kills' worth or on the revert line ==")
    # live hunt-20261105-185811-1dd8: home readings 365, 246, 210, 116, 20 over 25, 8, 18, 18 kills; it went in at 20
    # and the aspect reverted mid-visit
    import loop_hunt
    from aspects import REVERT_TEXT
    out = {}
    for have in (20, 116):
        w = world_with([], seed=7)
        loop, clock, store, patched = hurt_loop(w, 100, extra=("--armor-aspect",))
        try:
            with contextlib.redirect_stdout(io.StringIO()), aspect_menu(have):
                try:
                    loop.check_aspect()
                    refused = None
                except loop_hunt.Abort as e:
                    refused = str(e)
                low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                       if j[0] == "low_supplies" and "arcane essence" in (j[1] or "")]
                out[have] = (refused, len(low))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("home: 20 refused (under the 75 a trip needs, one low_supplies), 116 goes in",
          out[20][0] == "Arcane Essence 20, under the 75 a trip needs (15 kills x 5.0): not going in "
                        "(--no-armor-aspect to go without)" and out[20][1] == 1 and out[116] == (None, 0), str(out))

    w = world_with([], seed=7)
    loop, clock, store, patched = hurt_loop(w, 100, extra=("--armor-aspect",))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.essence_reading(100)
            loop.totals["kills"] += 15
            at15 = loop.leave_reason(loop.state())
            loop.totals["kills"] += 1
            at16 = loop.leave_reason(loop.state())
            loop.leave_reason(loop.state())
            low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                   if j[0] == "low_supplies" and "arcane essence" in (j[1] or "")]
            loop.essence_reading(300)
            fresh = loop.leave_reason(loop.state())
            w._sys(REVERT_TEXT + " (no arcane essence remaining).")
            clock.advance(0.5)
            loop.scan_events(loop.state())
            reverted = loop.essence_reverted, loop.essence_leave()
    finally:
        store.close()
        simclock.uninstall(patched)
    check("100 at home: no leave at 15 kills (25 left), the leave at 16 (20 < 25), planned, one juncture a visit",
          at15 is None and at16 is not None and at16[1] == "return" and "about 20 left" in at16[0] and len(low) == 1,
          f"{at15} {at16} {len(low)}")
    check("300 at home: no leave; the server's revert line: the leave at once",
          fresh is None and reverted[0] and reverted[1] is not None and "reverted" in reverted[1][0], f"{fresh} {reverted}")

    w = world_with([], seed=7)
    loop, clock, store, patched = hurt_loop(w, 100, extra=("--armor-aspect",))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rates = [loop.essence_rate()]
            for have, kills in ((365, 0), (246, 25), (210, 8), (300, 10)):   # the last: essence added, not a drop
                loop.totals["kills"] += kills
                loop.essence_reading(have)
                rates.append(round(loop.essence_rate(), 2))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the rate: 5.0 until measured, then 119/25, (119+36)/33; a rise leaves it", rates == [5.0, 5.0, 4.76, 4.7, 4.7],
          str(rates))


def test_essence_sim():
    print("== a simulated hunt: the essence drains a kill, the runner leaves before it runs out ==")
    import loop_hunt
    w = world_with([{"key": "shade wolf", "at": [5262 + 2 * i, 652, 0]} for i in range(5)], seed=7)
    w.essence = {"charges": 40.0, "per_kill": 5.0}        # the scenario's player.essence
    # the four left behind the wall are a pack worth more than the default --pull-budget 3: the loot walk no longer
    # steps into their sight ahead of the pets (Team.front_stop), so a budget that lets front take them together
    loop, clock, store, patched = hurt_loop(w, 100, extra=("--armor-aspect", "--pull-budget", "6"))
    buf, err = io.StringIO(), None
    try:
        with contextlib.redirect_stdout(buf):
            loop.essence_reading(int(w.essence["charges"]))   # the home reading check_aspect keeps
            for _ in range(2400):
                clock.advance(0.5)
                try:
                    if loop.tick():
                        break
                except loop_hunt.Abort as e:
                    err = str(e)
                    break
                if "LEAVING" in buf.getvalue():
                    break
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln for ln in buf.getvalue().splitlines() if "essence" in ln.lower() or "LEAVING" in ln or "killed" in ln]
    print("\n".join("    " + ln for ln in lines[-8:]))
    check("the leave by the essence rule before the essence ran out",
          any("LEAVING" in ln and "Arcane Essence" in ln for ln in lines) and w.essence["charges"] > 0,
          f"{err} {w.essence} {lines[-4:]}")


def test_vet_supplies():
    print("== vet supplies: no trip in under 15 kills' worth, the leave under 5 kills' worth ==")
    # live hunt-20261208-175504-fd50 (Tidal Tomb 2): 140, 100, 49, 14 at the recalls in (147 uses over 130 kills), the
    # house shelf out of them; it went in at 14 and hunted on with none left
    import loop_hunt
    out = {}
    for have, kills, used in ((14, 0, 0), (40, 0, 0), (14, 130, 147), (20, 130, 147)):
        w = world_with([], seed=7)
        vet = next(s for s, it in w.items.items() if it.get("kind") == "vet")
        w._consume(vet, w.items[vet]["amount"] - have)
        loop, clock, store, patched = hurt_loop(w, 100)
        loop.totals["kills"], loop.totals["vet"] = kills, used
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                try:
                    loop.check_vet()
                    refused = None
                except loop_hunt.Abort as e:
                    refused = str(e)
                low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                       if j[0] == "low_supplies" and "veterinary supplies" in (j[1] or "")]
                out[(have, kills)] = (refused, len(low))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("home at 1.5 a kill until measured: 14 refused (one low_supplies), 40 goes in; at the run's 147/130: 14 "
          "refused (under 17), 20 goes in",
          out[(14, 0)][0] == "vet supplies 14, under the 22 a trip needs (15 kills x 1.50): not going in"
          and out[(14, 0)][1] == 1 and out[(40, 0)] == (None, 0)
          and out[(14, 130)][0] is not None and "under the 17" in out[(14, 130)][0] and out[(20, 130)] == (None, 0),
          str(out))

    w = world_with([], seed=7)
    vet = next(s for s, it in w.items.items() if it.get("kind") == "vet")
    w._consume(vet, w.items[vet]["amount"] - 8)
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.5)
            at8 = loop.leave_reason(loop.state())
            w._consume(vet, 1)
            clock.advance(0.5)
            at7 = loop.leave_reason(loop.state())
            loop.leave_reason(loop.state())
            low = [j for j in store.con.execute("SELECT kind, data FROM junctures").fetchall()
                   if j[0] == "low_supplies" and "veterinary supplies" in (j[1] or "")]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("8 in the pack (5 kills' worth: 7.5): no leave; 7: the leave, planned, one juncture a visit",
          at8 is None and at7 is not None and at7[1] == "return" and "vet supplies 7 left" in at7[0] and len(low) == 1,
          f"{at8} {at7} {len(low)}")


def test_heal_in_place():
    print("== --heal-in-place: a pet below --pet-leave-at is no leave while vet supplies last ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    out = {}
    for supplies in (True, False):
        sc = load()
        if not supplies:
            sc["loadout"]["items"] = [it for it in sc["loadout"]["items"] if it.get("kind") != "vet"]
        w = World(sc, seed=1)
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        gb.hits = int(gb.hits_max * 0.15)
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, ["--pet-leave-at", "0.35"], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                out[supplies] = loop.leave_reason(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("gravebug at 15 %: with vet supplies no leave (heal it), without them the pet leave",
          args.heal_in_place and out[True] is None and out[False] and "GraveRobber" in out[False][0], str(out))


def test_cure_potion():
    print("== poisoned: the runner's tick drinks a cure potion (none while not poisoned) ==")
    # user 2026-10-26: "the runner seems not to use cure potions when Logan is poisoned"; live 22:31:09-49 Logan stayed
    # poisoned 40 s on Tidal Tomb level 1 until the user drank one
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    sc = load()
    w = World(sc, seed=1)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, ["--no-songs"], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    cures = lambda: sum(it["amount"] for it in w.items.values() if it.get("kind") == "cure_potion")  # noqa: E731
    patched = simclock.install(clock)
    store = memory.Memory(db)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.spot = loop.fight_spot = tuple(w.player.pos[:2])
            loop.start_visit(loop.state())
            before = cures()
            end = clock.elapsed + 8
            while clock.elapsed < end:
                loop.tick()
                clock.advance(0.2)
            unpoisoned = cures()
            w.player.poison_until, w.player.poison_next = w.t + 60, w.t + 2
            clock.advance(0.2)
            poisoned_at = w.t
            while w.player.poison_until > w.t and w.t - poisoned_at < 10:
                loop.tick()
                clock.advance(0.2)
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no cure potion while not poisoned", unpoisoned == before, f"{before} -> {unpoisoned}")
    check("poisoned: a cure potion drunk and the poison gone within 3 s",
          w.player.poison_until <= w.t and w.t - poisoned_at <= 3 and cures() == before - 1
          and "cure potion: cured" in buf.getvalue(),
          f"after {w.t - poisoned_at:.1f} s, potions {before} -> {cures()}; "
          + " | ".join(ln for ln in buf.getvalue().splitlines() if "cure" in ln)[-300:])


def test_songs_tidal_floor():
    print("== songs on Tidal Tomb's floor (statics over the invalid land 0x244, or over valid land under a raised floor): "
          "the floor static named, in sight ==")
    # live 2026-10-26 21:52-21:54 (hunt-20261026-215149-a52b): every song at a tile beside Logan with graphic 0 got
    # 500237 "Target cannot be seen." (the server takes graphic 0 for the land, at z -100 under the floor)
    # live 2026-10-27 01:04:42-01:05:22 (hunt-20261027-233648-7e3b): level 1's ledge, land at z 19 under the stone 0x71E
    # and the floor 0x51E at 24: four songs at graphic 0, z 24, "cannot be seen"
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    for where, start, z in (("the arrival", TIDAL_L1, None), ("the ledge", (6675, 2022), 24)):
        w = tidal_world(start, z=z)
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        buf, sent = io.StringIO(), []
        act = link.act

        def spy(data, act=act, sent=sent):
            if data[:1] == b"\x6c":
                sent.append(data)
            return act(data)
        link.act = spy
        try:
            with contextlib.redirect_stdout(buf):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                end = clock.elapsed + 60
                while len(w.songs) < 3 and clock.elapsed < end:
                    if not loop.team.song(loop.state()):
                        clock.advance(0.5)
        finally:
            store.close()
            simclock.uninstall(patched)
        graphics = [int.from_bytes(d[23:27], "big") for d in sent if d[1] == 1]
        check(f"all three songs play at {where}, at a floor static (graphic not 0), no 'cannot be seen'",
              set(w.songs) == {"discord", "peace", "provoke"} and graphics and all(graphics)
              and "cannot be seen" not in buf.getvalue(), f"{w.songs} graphics {[hex(g) for g in graphics]} | "
              + " | ".join(ln for ln in buf.getvalue().splitlines() if "Song" in ln)[-500:])


def test_songs():
    print("== --songs: the runner plays the three barding songs at the ground; they cut the damage we take ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    sc = load()
    # on Maus 3's land floor where a live song played (18:58:11 2026-10-26), nothing spawned: the arrival (5199, 737, 17)
    # is the stairs' top over land at 0, and a song there names the land under the stone, refused as on Tidal Tomb's
    # ledge 2026-10-27
    sc["player"]["start"], sc["spawns"] = [5232, 651, 0], []
    w = World(sc, seed=1)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            end = clock.elapsed + 60
            while len(w.songs) < 3 and clock.elapsed < end:
                if not loop.team.song(loop.state()):
                    clock.advance(0.5)
            again = loop.team.song(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    starts = sorted(until - sc["bard"]["song_s"] for until in w.songs.values())
    check("all three songs play, each 10 s or more after the last (the song cooldown)",
          args.songs and set(w.songs) == {"discord", "peace", "provoke"}
          and all(b - a >= 10.0 - 1e-6 for a, b in zip(starts, starts[1:])), f"{w.songs} {starts}")
    check("...and none is played again while all run", again is False)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    m = Mob(10**6, "monster", "shade wolf", "a shade wolf", 23, gb.x + 1, gb.y, gb.z, hits=100, hits_max=100)
    gb.hurt_by = {}
    h0 = gb.hits
    w.hurt(gb, 100, m, "wail")
    sung = h0 - gb.hits
    del w.songs["discord"]
    gb.hurt_by = {}
    h0 = gb.hits
    w.hurt(gb, 100, m, "wail")
    plain = h0 - gb.hits
    x = 1 - w.song_x
    check(f"Song of Discordance: a creature's hit on our pet x {x:.2f}", abs(sung - plain * x) <= 1, f"{sung} of {plain}")


def test_pull_budget():
    print("== aggro.py: the pull budget counts what would see us (line of sight); a --never-aggro type in sight is "
          "no-go ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    out = {}
    for case, spawns, budget in (
            ("wolf in sight", [("nightstalker", (5266, 650)), ("shade wolf", (5266, 659))], 2.5),
            ("wolf behind the wall", [("nightstalker", (5266, 650)), ("shade wolf", (5267, 659))], 2.5),
            ("wolf in sight, budget 3", [("nightstalker", (5266, 650)), ("shade wolf", (5266, 659))], 3.0),
            ("idle wolf alone", [("shade wolf", (5266, 659))], 2.5),
            ("consort in sight", [("vampiric consort", (5266, 660))], 2.5)):
        w = world_with([{"key": k, "at": [x, y, 0]} for k, (x, y) in spawns])
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--pull-budget", str(budget),
                                                                           "--no-hold-first-sight"], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1"]
                                                 + (["--never-aggro", "vampiric consort"] if "consort" in case else []))
        patched = simclock.install(clock)
        store = memory.Memory(db)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                for m in w.mobs.values():
                    if m.key == "nightstalker":
                        w._warm(m, True)                 # the pets are fighting it
                out[case] = loop.team.pull_check(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("fighting a nightstalker (1.8), a shade wolf (0.9) in sight at 11 tiles: hold (budget 2.5)",
          out["wolf in sight"] and "would wake" in out["wolf in sight"], str(out))
    check("...not when the wall hides it, nor with budget 3",
          out["wolf behind the wall"] is None and out["wolf in sight, budget 3"] is None, str(out))
    check("nothing fighting: a pack is pulled whole", out["idle wolf alone"] is None, str(out))
    check("an idle vampiric consort (--never-aggro) in sight at 12 tiles: hold, whatever fights",
          out["consort in sight"] and "vampiric consort" in out["consort in sight"], str(out))


def test_hold_first_sight():
    print("== --hold-first-sight: nothing fighting, an idle monster sees us: hold up to 10 s, then pass it over ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([{"key": "shade wolf", "at": [5266, 658, 0]}])
    wolf = next(m for m in w.mobs.values() if m.kind == "monster")
    wolf.calm_until = 1e9                               # it stays idle: the expiry is what's tested
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            first = loop.team.hold_reason(loop.state())
            clock.advance(tamer.HOLD_S + 1)
            later = loop.team.hold_reason(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("a shade wolf in sight at 10 tiles: hold", first and "shade wolf" in first, str(first))
    check("...and after HOLD_S without it coming, no longer", later is None, str(later))


def test_bard_sight():
    print("== a bard skill only at a target in sight (the live 'Target cannot be seen.' wall and its seen tile) ==")
    # live 2026-10-17: 44 of 418 bard uses answered "Target cannot be seen."; the 17 replayed (18:12, 18:31, 21:05
    # captures) were all out of our sight by los.Sight, 78 of the 79 answered ones in it
    out = {}
    for start in (WALL_FROM[:2], SEEN_FROM[:2]):
        # the live answers were at a corpse purger; a bound soul stands in (no bard skill at an idle ranged one now)
        w = world_with([{"key": "bound soul", "at": list(WALL_TO)}], seed=7, start=start)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.calm_until = 1e9
        loop, clock, store, patched = hurt_loop(w, 100)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                st = loop.state()
                loop.team.bard(st, m.serial, st["world"]["mobiles"][f"0x{m.serial:08X}"])
            out[start] = loop.team.counts.get("bard", 0)
        finally:
            store.close()
            simclock.uninstall(patched)
    check("behind the stone wall: no skill; from the tile the live server answered: the skill goes out",
          out[WALL_FROM[:2]] == 0 and out[SEEN_FROM[:2]] == 1, str(out))


def test_bard_peek():
    print("== a caster or shy one on a pet, out of our sight by the care: a step into its sight and the skill at once ==")
    # live 2026-10-25 (hunt-20261025-214237-36a7): 21:45:55 a blightmare at (5244, 688) on GraveRobber, Logan at (5240,
    # 698) where cover put him; 21:48:40 a reanimated daemon at (5242, 695) on GraveRobber, Logan at (5240, 705) where the
    # reposition put him. The pets killed both with no bard skill: bard_step counted the target's own sight of us
    # (user: "patrolled the pets correctly to a blightmare but did not try to discord or peace it")
    out = {}
    for key, at, me, pets in (("blightmare", (5244, 688, 0), (5240, 698), ((5244, 689), (5243, 694))),
                              ("reanimated daemon", (5242, 695, 0), (5240, 705), ((5242, 696), (5244, 706)))):
        w = world_with([{"key": key, "at": list(at)}], seed=7, start=me)
        m = next(m for m in w.mobs.values() if m.key == key)
        loop, clock, store, patched = hurt_loop(w, 100)
        gr = next(p for p in w.pets() if p.name == "GraveRobber")
        for p, xy in zip(sorted(w.pets(), key=lambda p: p is not gr), pets):
            p.x, p.y = xy
        m.target, m.threat = gr.serial, {gr.serial: 50}
        w._warm(m, True)
        m.next_step = 1e9
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop.link.send(tamer.command("all kill"))
                clock.advance(4.0)                      # the pets on it: hurt within ENGAGED_S
                st = loop.state()
                seen = loop.team.bard_sees(st, m.serial)
                went = loop.team.bard(st, m.serial, st["world"]["mobiles"][f"0x{m.serial:08X}"])
            out[key] = (seen, went, loop.team.counts.get("bard", 0), tuple(w.player.pos[:2]))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("out of its sight at the start, then a step and the skill, for both",
          all(not s and went and n == 1 for s, went, n, _ in out.values()), str(out))


def test_bard_peek_corner():
    print("== four monsters on the pets round a corner, two of them awake purgers: a peek and a skill all the same ==")
    # live 2026-10-25 23:31:10-23:32:02 (hunt-20261025-231940-5e67, capture replay): Logan at (5262, 647) out of both
    # purgers' shot, the fight 4-7 tiles off round the wall, one Discordance in 50 s (user: "lots of mobs are fighting
    # the pets and we are not barding any of them"). The only tile that saw it was 4 steps off, out of vet range of
    # AlaFlambe and in the second purger's sight
    w = world_with([{"key": "corpse purger", "at": [5266, 651, 0]}, {"key": "corpse purger", "at": [5265, 652, 0]},
                    {"key": "bound soul", "at": [5266, 652, 0]}, {"key": "bound soul", "at": [5269, 652, 0]}],
                   seed=7, start=(5262, 647))
    loop, clock, store, patched = hurt_loop(w, 100)
    gr = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    gr.x, gr.y, af.x, af.y = 5265, 651, 5268, 652
    mobs = [m for m in w.mobs.values() if m.kind == "monster"]
    for m, pet in zip(mobs, (gr, gr, gr, af)):
        m.target, m.threat = pet.serial, {pet.serial: 50}
        w._warm(m, True)
        m.next_step = 1e9
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.link.send(tamer.command("all kill"))
            clock.advance(4.0)                      # the pets on the first purger: hurt within ENGAGED_S
            st = loop.state()
            seen = loop.team.bard_sees(st, mobs[0].serial)
            went = loop.team.bard(st, mobs[0].serial, st["world"]["mobiles"][f"0x{mobs[0].serial:08X}"])
    finally:
        store.close()
        simclock.uninstall(patched)
    check("out of its sight in the corner, then the peek and the skill", not seen and went
          and loop.team.counts.get("bard", 0) == 1, f"seen {seen} went {went} counts {loop.team.counts} at {w.player.pos}")


def pocket_loop(spawns, pets_at, seed=7):
    """The live 2026-11-05 10:16:56 layout (hunt-20261105-094620-aa2f, capture replay): Logan vetting from the pocket at
    (5262, 657) (its one way out west), the live team as then (AlaFlambe at (5267, 652), Bussin at (5269, 651)); each
    monster of `spawns` in war on the pet of `pets_at` ((name, (x, y)) pairs) moved there, both held. -> (world, loop,
    clock, store, patched, [monsters])."""
    w = world_with(spawns, seed=seed, start=(5262, 657), team="phoenix_incubus")
    loop, clock, store, patched = hurt_loop(w, 100)
    pets = {p.name: p for p in w.pets()}
    for name, xy in (("AlaFlambe", (5267, 652)), ("Bussin", (5269, 651))):
        pets[name].x, pets[name].y = xy
    mobs = [next(m for m in w.mobs.values() if m.kind == "monster" and m.pos[:2] == tuple(s["at"][:2])) for s in spawns]
    for (name, xy), m in zip(pets_at, mobs):
        p = pets[name]
        p.x, p.y = xy
        p.mode, p.kill = "kill", m.serial
        m.target, m.threat = p.serial, {p.serial: 50}
        w._warm(m, True)
        m.next_step = 1e9
    return w, loop, clock, store, patched, mobs


def test_bard_kill_tile_spot():
    print("== a bound soul on the pets out of sight of the pocket, a stored shade wolf kill beside the peek tile: the "
          "peek and the skill (spawn spots from sightings only) ==")
    # live 2026-11-05 10:16:55-10:17:30 (hunt-20261105-094620-aa2f): "The pets are fighting bound soul" 41 + 32 times, no
    # bard skill. The only tiles that saw the souls, (5260, 655)/(5260, 656), 4 steps off, scored 9.2 against 0 here for a
    # shade wolf "spawn spot" at (5259, 653): Logan's tile at a 2026-10-25 22:40 kill in the store (seed_backspawn's kill
    # source, gone)
    w, loop, clock, store, patched, (soul,) = pocket_loop([{"key": "bound soul", "at": [5267, 653, 0]}],
                                                          [("AlaFlambe", (5267, 652))])
    store.job_event("hunt", "kill", {"serial": "0x000E0001", "name": "a shade wolf", "hits_max": 100}, facet=0,
                    x=5259, y=653, t=1_792_000_000.0)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.team.seed_backspawn(loop.state())
            clock.advance(4.0)                          # the pets on it: hurt within ENGAGED_S
            st = loop.state()
            seen = loop.team.bard_sees(st, soul.serial)
            went = loop.team.bard(st, soul.serial, st["world"]["mobiles"][f"0x{soul.serial:08X}"])
    finally:
        store.close()
        simclock.uninstall(patched)
    spots = [s for s in loop.team.backspawn if sim_cheb(s, (5259, 653)) <= tamer.BACKSPAWN_MERGE]
    check("no spot from the kill record; out of sight, then the peek and the skill (before: no step, no skill)",
          not spots and not seen and went and soul.barded and w.player.pos[:2] != (5262, 657),
          f"spots {spots} seen {seen} went {went} counts {loop.team.counts} at {w.player.pos[:2]}")


def test_bard_skip_logged():
    print("== a bard target that gets no skill: one line why, once per target and reason ==")
    # live 2026-11-05 10:16:55-10:17:30: 35 s of "The pets are fighting bound soul" with no skill and no word why. A
    # spawn spot by the peek tile (here a sighting's, as the kill record's was live) makes it worse than the pocket
    w, loop, clock, store, patched, (soul,) = pocket_loop([{"key": "bound soul", "at": [5267, 653, 0]}],
                                                          [("AlaFlambe", (5267, 652))])
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            loop.team.add_backspawn((5259, 653), "shade wolf")
            clock.advance(4.0)
            for _ in range(3):                          # three rounds, each past the step's REPOSITION_S
                st = loop.state()
                loop.team.bard(st, soul.serial, st["world"]["mobiles"][f"0x{soul.serial:08X}"])
                clock.advance(tamer.REPOSITION_S + 0.5)
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln.split(" ", 1)[1] for ln in out.getvalue().splitlines() if " no bard at " in ln]
    want = f"no bard at bound soul 0x{soul.serial:08X}: no tile within 4 steps sees it better than here (9.2 vs 0.0)"
    check("one line naming the target, the rule and both scores, not one a round", lines == [want], str(lines))


def test_bard_other_on_pets():
    print("== two monsters on the pets, the target out of sight with no step, the other in sight: Discordance at the "
          "other ==")
    # live 2026-11-05 10:16:45-10:17:30: a corpse purger and a second bound soul fought the pets beside the target with
    # no skill at either (discord and peace went only at the target). Here mid vet channel: every tile that sees the
    # target is out of --vet-range of AlaFlambe; the second soul on Bussin is in sight of the pocket
    out = {}
    for vet, hurt in ((True, True), (False, True), (True, False), (True, "pair")):
        w, loop, clock, store, patched, (a, b) = pocket_loop(
            [{"key": "bound soul", "at": [5267, 653, 0]}, {"key": "bound soul", "at": [5261, 660, 0]}],
            [("AlaFlambe", (5267, 652)), ("Bussin", (5260, 660))])
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                clock.advance(4.0)
                st = loop.state()
                seen = (loop.team.bard_sees(st, a.serial), loop.team.bard_sees(st, b.serial))
                if vet:
                    loop.team.vet_busy_until = tamer.time.monotonic() + 5.0
                if not hurt:
                    loop.hurt_t.pop(b.serial, None)     # nothing has hurt the other yet
                elif hurt == "pair":                    # ...or only the one we provoked onto it
                    loop.team.effects[b.serial] = {"calm": tamer.time.monotonic() + 30.0, "onto": a.serial}
                went = loop.team.bard(st, a.serial, st["world"]["mobiles"][f"0x{a.serial:08X}"])
        finally:
            store.close()
            simclock.uninstall(patched)
        out[vet, hurt] = (seen, went, a.barded, b.barded,
                          b.discord_until > w.t or loop.team.counts.get("discord_fail", 0),
                          loop.team.counts.get("bard_other", 0),
                          [ln.split(" ", 1)[1] for ln in log.getvalue().splitlines()
                           if "bard at" in ln or "on the pets" in ln])
    seen, went, a_b, b_b, disc, other, lines = out[True, True]
    check("mid-channel: the target unseen with no step (logged), Discordance at the other",
          seen == (False, True) and went and not a_b and b_b and disc and other == 1
          and lines == [f"no bard at bound soul 0x{a.serial:08X}: the tiles within 4 steps that see it are out of "
                        f"--vet-range 5 of a pet",
                        f"Discordance at bound soul 0x{b.serial:08X}: on the pets, not the target (bound soul "
                        f"0x{a.serial:08X})"], str(out[True, True]))
    seen, went, a_b, b_b, disc, other, lines = out[False, True]
    check("...the step open: the target keeps priority (the step and a skill at it, none for the other alone)",
          went and a_b and other == 0, str(out[False, True]))
    # simulator, Tidal Tomb level 2, 144 runs: 128 an hour on Logan from monsters our skill turned to him ("Discordance
    # at voidfin ...: on the pets, not the target", the first act at it ours: World._act)
    seen, went, a_b, b_b, disc, other, lines = out[True, False]
    check("...the other not hurt by anything yet (tamer.BARD_OTHERS_HURT): no skill at it, ours would be the first act "
          "at it and bring it on us", not b_b and other == 0, str(out[True, False]))
    # simulator, Tidal Tomb level 2, 144 runs with the rule above: 6 Discordances an hour at the victim of our own
    # provocation ("Provocation on a giant pincer crab: success", then "Discordance at lighthouse shellpod ...: on the
    # pets, not the target"), 70 an hour on Logan from those monsters once their pair ended
    seen, went, a_b, b_b, disc, other, lines = out[True, "pair"]
    check("...the other hurt only as one of a pair we provoked (tamer.BARD_PAIR_HURT): its partner's hits are not the "
          "pets'; no skill at it", not b_b and other == 0, str(out[True, "pair"]))


def test_purger_back_off():
    print("== an idle corpse purger would see us before the pets: back behind them; no skill at it ==")
    # live 2026-10-17 23:14:08-12: "holding here: corpse purger in sight at 10 tiles: letting it come"; it woke at 9 with
    # Logan the nearest of us and its barrage diseased him (-23, -26), the gravebug beside it
    import aggro
    w = world_with([{"key": "corpse purger", "at": [5265, 655, 0]}], seed=7, start=(5256, 654))   # live 23:14:11
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.calm_until = 1e9
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            st = loop.state()
            before = [x["kind"] for x in aggro.View(loop, st).first_on_us(loop.pos(st), margin=1)]
            stepped = loop.team.back_off(st)
            clock.advance(2.0)                          # the guarding pets trail us
            st = loop.state()
            after = [x["kind"] for x in aggro.View(loop, st).first_on_us(loop.pos(st), margin=1)]
            skill = loop.team.bard(st, m.serial, st["world"]["mobiles"][f"0x{m.serial:08X}"])
    finally:
        store.close()
        simclock.uninstall(patched)
    check("first in its sight, then stepped back: no longer before the pets; no bard skill at it",
          before == ["corpse purger"] and stepped and after == [] and not skill and loop.team.counts.get("bard", 0) == 0,
          f"before {before} stepped {stepped} after {after} at {w.player.pos} pets {[p.pos for p in w.pets()]}")


def test_purger_no_ping_pong():
    print("== an idle corpse purger backed off from: the crawl doesn't walk back into its sight ==")
    # live 2026-10-18 12:05:09-25: back off, then "toward a target" / "patrol to (5283, 651)" (seeking the purger) on
    # into its sight, "letting it come", back off, four times; then its barrage and a foul disease
    import aggro
    import crawl
    w = world_with([{"key": "corpse purger", "at": [5265, 655, 0]}], seed=7, start=(5256, 654))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.calm_until = 1e9                                  # never wakes by sight: only the pets' attack does
    loop, clock, store, patched = hurt_loop(w, 100)
    seen = ticks = 0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            loop.crawl.setup(loop.state())
            t0 = crawl.time.monotonic()
            while crawl.time.monotonic() - t0 < 90 and m.hits > 0 and m.target is None:
                loop.tick()
                st = loop.state()
                v = aggro.View(loop, st)
                ticks += 1
                seen += bool([x for x in v.first_on_us(v.pos, margin=1) if x["shy"]])
    finally:
        store.close()
        simclock.uninstall(patched)
    backs = loop.team.counts.get("back_offs", 0)
    check("at most 2 back-offs and in its first sight on at most 2 looks (it fights the pets or is left alone)",
          backs <= 2 and seen <= 2, f"back_offs {backs}, first sight on {seen} of {ticks} looks, purger on "
          f"{m.target}, hits {m.hits}, at {w.player.pos}")


def test_caster_room_pets_first():
    print("== the master reanimator's room from its doorway: the pets first on the casters, not Logan ==")
    # live 2026-10-26 19:30:06-16 (hunt-20261026-184350-3c20): "holding here: shadowguard in sight at 6 tiles: letting it
    # come" in the doorway (5241, 723); it woke on Logan (ensnared, diseased), the reanimator after, dead at 19:30:23. The
    # user from the same place at 19:45: "All Patrol" into the room from out of sight, both woke on the pets, no damage
    # (aggro.shy since: the casters too)
    w = world_with([{"key": "shadowguard", "at": [5235, 723, 0]}, {"key": "master reanimator", "at": [5230, 722, 0]}],
                   seed=7, start=(5241, 723))
    for m in w.mobs.values():
        m.next_step = 1e9                               # they stand where the capture had them
    loop, clock, store, patched = hurt_loop(w, 100)
    first = {}
    tick = w._tick

    def watch():
        tick()
        for m in w.mobs.values():
            if m.kind == "monster" and m.target is not None and m.serial not in first:
                first[m.serial] = "Logan" if m.target == w.player.serial else "pet"
    w._tick = watch
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import crawl
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            loop.crawl.setup(loop.state())
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 40 and len(first) < 2 and w.player.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    by = {k: round(v) for k, v in w.metrics.get("player_damage_by", {}).items() if k in ("shadowguard", "master reanimator")}
    check("both woke on a pet, none on Logan; little of their damage on him", first and "Logan" not in first.values()
          and sum(by.values()) < 30, f"first targets {first} damage on Logan {by} at {w.player.pos}")


def test_patrol_pull():
    print("== an idle corpse purger 12 tiles off: 'All Patrol' beside it, the pets wake it, it shoots them ==")
    # live demo 2026-10-18 17:55:57.5: Logan 14 tiles from an idle purger, the spot 3 from it; it woke on GraveRobber
    # and fought the pets, Logan 100/100 throughout
    w = world_with([{"key": "corpse purger", "at": [5265, 655, 0]}], seed=7, start=(5253, 653))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100, extra=("--patrol-pull",))
    targets = set()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 90 and m.alive:
                loop.tick()
                if m.target is not None:
                    targets.add(m.target)
    finally:
        store.close()
        simclock.uninstall(patched)
    pets = {p.serial for p in w.pets()}
    hit = w.metrics.get("player_damage_by", {}).get("corpse purger", 0) + w.metrics.get("player_damage_by", {}).get(
        "disease", 0)
    check("one patrol, the purger killed on the pets alone (its target never Logan; a shot of its may stray to him in "
          "reach, world.SHOT_AT_PLAYER_P), 'All Guard Me' after",
          loop.team.counts.get("patrols", 0) == 1 and w.metrics["patrol_commands"] == 1 and not m.alive
          and targets and targets <= pets and w.metrics["guard_commands"] >= 2,
          f"patrols {loop.team.counts.get('patrols', 0)} cmds {w.metrics['patrol_commands']} purger alive {m.alive} "
          f"targets {targets} pets {pets} on Logan {hit} guards {w.metrics['guard_commands']}")


def test_patrol_after_back_off():
    print("== an idle corpse purger seeing us first at 11: back off within reach of a patrol spot, then 'All Patrol' ==")
    # live 2026-10-25 15:57:40 (hunt-20261025-152542-5ab5): back off from 11 to (5251, 654), 14 off, where no spot is
    # within PATROL_MAX_R of us and PATROL_SPOT_R of it; no patrol, and the crawl walked away (30 of 38 such back-offs
    # 10-22..25 had none)
    import crawl
    w = world_with([{"key": "corpse purger", "at": [5265, 653, 0]}], seed=7, start=(5254, 653))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    targets = set()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            loop.crawl.setup(loop.state())
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 120 and m.alive:
                loop.tick()
                if m.target is not None:
                    targets.add(m.target)
    finally:
        store.close()
        simclock.uninstall(patched)
    pets = {p.serial for p in w.pets()}
    c = loop.team.counts
    check("backed off, then one patrol; the purger killed on the pets alone",
          c.get("back_offs", 0) >= 1 and c.get("patrols", 0) == 1 and not m.alive and targets and targets <= pets,
          f"back_offs {c.get('back_offs', 0)} patrols {c.get('patrols', 0)} purger alive {m.alive} targets {targets} "
          f"pets {pets} at {w.player.pos}")


def test_patrol_after_pass_over():
    print("== an idle corpse purger passed over ('it can't see us'): still patrolled at ==")
    # live 2026-10-25 15:52:21-29: "passing over a corpse purger ...: it can't see us from 8 tiles; skipping it for 60
    # s", then backed off from at 4 tiles and never patrolled at (HuntLoop.skip stopped patrol_pull; 11 of 11 such
    # back-offs 10-22..25)
    w = world_with([{"key": "corpse purger", "at": [5265, 655, 0]}], seed=7, start=(5253, 653))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.skip[m.serial] = tamer.time.monotonic() + 60.0
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 20 and not loop.team.counts.get("patrols", 0):
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    check("one patrol at it within 20 s", loop.team.counts.get("patrols", 0) == 1,
          f"patrols {loop.team.counts.get('patrols', 0)} at {w.player.pos}")


def test_vet_channel_not_ours():
    print("== a vet channel begun by his own Razor loop: the runner's try neither goes out nor waits for a reply ==")
    # live 2026-10-18 21:14:29.1 his loop began a channel mid-flight; the runner's tries at 30.8 and 33.8 got "You must
    # wait a few moments before you may use this item again." and each stood out the 1.5 s reply wait
    import healing
    w = world_with([], seed=7, start=(5253, 653))
    loop, clock, store, patched = hurt_loop(w, 60)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            st = loop.state()
            serial, _ = healing.in_pack(st["world"], loop.me(st), tamer.VET_SUPPLIES_GRAPHIC)[0]
            loop.link.send(actions.dclick(serial))           # the client's own use
            clock.advance(0.3)
            uses = w.metrics["vet_uses"]
            t0 = tamer.time.monotonic()
            went = loop.team.vet(loop.state(), us_below=1.0)
            took = tamer.time.monotonic() - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no try (the channel known busy), no wait", not went and took < 0.3 and w.metrics["vet_uses"] == uses,
          f"went {went} took {took:.2f} s uses {w.metrics['vet_uses']} (was {uses})")


def test_vet_waits_for_us():
    print("== a number on Logan just now: no vet channel on a pet at 90 % (the item-use slot kept for his potion); a pet "
          "under 75 % still gets one, and so does the 90 % pet once he is left alone ==")
    # live hunt-20261216-134533-0090 14:31:21.80: vet supplies on Bussin at 92 % with Logan 85 -> 70 under a hierarch's
    # channel; 23.0 "heal potion refused" at 53/100, dead 0.9 s later (run review finding 3)
    from sim import packets as P
    out = {}
    for frac, hurt_ago in ((0.9, 0.5), (0.7, 0.5), (0.9, 5.0)):
        w = world_with([], seed=7, start=(5253, 653))
        loop, clock, store, patched = hurt_loop(w, 90)
        pet = w.pets()[0]
        pet.hits = round(pet.hits_max * frac)
        w.send(P.hits(pet.serial, pet.pct(), 100))
        clock.advance(0.3)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                st = loop.state()
                loop.hurt_t[loop.me(st)] = tamer.time.monotonic() - hurt_ago
                uses = w.metrics["vet_uses"]
                went = loop.team.vet(loop.state())
                out[(frac, hurt_ago)] = went and w.metrics["vet_uses"] > uses
        finally:
            store.close()
            simclock.uninstall(patched)
    check("pet at 90 %, Logan hit 0.5 s ago: no channel; at 70 %: a channel; at 90 % with his last hit 5 s ago: a "
          "channel", out == {(0.9, 0.5): False, (0.7, 0.5): True, (0.9, 5.0): True}, str(out))


def test_restart_inside():
    print("== started on Maus 3 far from --spot with the walk-in arguments: hunts from there, no recall ==")
    # live 2026-10-18 21:29:58 (hunt-20261018-212957-c791): from (5209, 689), 48 tiles from --spot 5199 737,
    # "recall to Maus Near 2 failed: unusable no recall from (5209, 689): inside the Mausoleum"
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([], seed=7, start=(5209, 689))
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--spot", "5199", "737"], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    err, hunted = None, []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.hunt = lambda: hunted.append(loop.pos(loop.state())[:2])
            try:
                loop.run()
            except loop_hunt.Abort as e:
                err = str(e)
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no abort, no recall, the hunt begins where it stands with the crawl's floor",
          err is None and hunted and w.metrics["recalls"] == 0 and loop.crawl is not None,
          f"err {err!r} hunted {hunted} recalls {w.metrics['recalls']}")


def test_walk_in_through_neighbour():
    print("== the walk-in put through a teleporter by another step: on, not 'no route' ==")
    # live 2026-10-18 21:05:41-43 (hunt-20261018-210443-1cbe): attacked 3 tiles from the last teleporter (5522, 637),
    # the step off the tank went onto (5522, 636) and out to Maus 3 (5199, 736); the walk on aborted "no route"
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([], seed=7, start=(5199, 736))
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    store.teleporter_record(0, 5522, 637, 0, 5199, 737, 17)       # learned on earlier walks in
    err = None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            try:
                loop.walk_in([tuple(t) for t in args.enter_via][-1:])
            except loop_hunt.Abort as e:
                err = str(e)
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the last teleporter counted as passed: no abort, still on Maus 3", err is None
          and sim_cheb(w.player.pos, (5199, 737)) <= 3, f"err {err!r} at {w.player.pos}")



def test_unseen_target_passed_over():
    print("== an idle target within APPROACH_R that can't see us (a wall between): passed over, not waited for ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 20261017_181210 18:17:02-17: Logan stopped at (5182, 712) 6 tiles from an idle shade wolf at
    # (5186, 706) that couldn't see him (sight blocked at (5183, 711)), "waiting for a shade wolf to come on"
    w = world_with([{"key": "shade wolf", "at": [5186, 706, 0]}], start=(5182, 712))
    wolf = next(m for m in w.mobs.values() if m.kind == "monster")
    wolf.calm_until = 1e9                               # stays idle
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            start = w.player.pos
            t0 = loop_hunt.time.monotonic()
            loop.team.fight(wolf.serial)
            skipped = loop.skip.get(wolf.serial, 0) > loop_hunt.time.monotonic()
            took = loop_hunt.time.monotonic() - t0
            picked = loop.pick_target(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("passed over at once (skipped, not picked again), Logan where he was",
          skipped and took < 1.0 and picked != wolf.serial and w.player.pos == start,
          f"skipped {skipped} in {took:.1f} s, picked {picked}, at {w.player.pos}")


def test_ledge_target_not_picked():
    print("== a monster on a ledge above, a long way round by the stairs: not a target in reach ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 2026-10-17 21:10-21:11: a vampire at (5200, 648, 45), Logan at (5200, 647, 25), 11 steps by the stairs;
    # picked, passed over as out of sight, picked again 60 s later, the waypoint held meanwhile
    w = world_with([{"key": "vampire bat", "at": [5200, 648, 45]}], start=(5200, 647))
    w.player.z = 25
    bat = next(m for m in w.mobs.values() if m.kind == "monster")
    bat.calm_until = 1e9                                # stays idle up there
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            st = loop.state()
            picked = loop.pick_target(st)
            mob = st["world"]["mobiles"].get(f"0x{bat.serial:08X}")
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the bat on the ledge (in view, 1 tile off on the map) is not picked", mob is not None and picked is None,
          f"in view {mob is not None}, picked {picked}, us {w.player.pos}")


def test_crawl_seeks_in_view():
    print("== the crawl patrols toward a monster in view beyond the pull range, not away from it ==")
    import tempfile
    import crawl
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 22:08-22:40: 102 of 159 patrol starts had a monster we'd fight within 18 tiles; 68 walked away from all
    out = []
    for seed in (1, 2, 3):
        w = world_with([{"key": "shade wolf", "at": [5251, 651, 0]}])     # 15 tiles west of FLOOR (old: walked to 19)
        wolf = next(m for m in w.mobs.values() if m.kind == "monster")
        wolf.calm_until = 1e9
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", str(seed)])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                st = loop.state()
                loop.spot = loop.fight_spot = tuple(loop.pos(st)[:2])
                loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
                loop.crawl.setup(loop.state())
                c = loop.crawl
                # its area patrolled a moment ago, as live: the waypoint score (staleness) sends the patrol elsewhere
                c.visited[c.cell_of[c.floor.nearest(wolf.pos[:2])]] = crawl.time.monotonic()
                before = sim_cheb(w.player.pos, wolf.pos)
                loop.crawl.idle(loop.state())
                out.append((before, sim_cheb(w.player.pos, wolf.pos)))
        finally:
            store.close()
            simclock.uninstall(patched)
    check("each of 3 seeds: the first patrol ends nearer the wolf, within the pull range",
          all(a > b and b <= 8 for a, b in out), str(out))


def test_never_aggro_walk_out():
    print("== a --never-aggro monster in sight: an advance stops on a step nearer it, not on one out of it ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 2026-10-17 21:12-21:16: 3225 "patrol to ...: stopped (a elder vampire would see us)" lines, every patrol
    # stopped before its first step while Logan stood in the elder vampire's sight
    w = world_with([{"key": "elder vampire", "at": [5266, 660, 0]}])
    ev = next(m for m in w.mobs.values() if m.kind == "monster")
    ev.calm_until = 1e9                                 # stays idle
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            for y in (648, 648, 647, 648):              # stand, stand again (a new walk's first look), away, nearer
                w.player.y = y
                clock.advance(0.3)
                out.append(loop.team.pull_check(loop.state()))
    finally:
        store.close()
        simclock.uninstall(patched)
    first, again, away, nearer = out
    check("first sight stops; the same spot again and a step away go on; a step nearer stops",
          first and "would see us" in first and again is None and away is None and nearer and "would see us" in nearer,
          str(out))


def test_rope():
    print("== --rope: an Adventurer's Rope jump along the route, the following pets along; 5 s cooldown ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([])
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    rope = next(it for it in w.items.values() if it.get("kind") == "rope")
    n0, start = rope["amount"], w.player.pos
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            first = loop.rope_jump((5266, 659))
            landed = w.player.pos
            again = loop.rope_jump((5266, 659))
    finally:
        store.close()
        simclock.uninstall(patched)
    d = sim_cheb(start, w.player.pos)
    check("a jump of 4-9 tiles toward the goal, one rope used", first and 4 <= d <= 9 and rope["amount"] == n0 - 1,
          f"{start} -> {landed}, ropes {n0} -> {rope['amount']}")
    check("...the following pets beside us", all(sim_cheb(p.pos, w.player.pos) <= 1 for p in w.pets()),
          str([p.pos for p in w.pets()]))
    check("...and no second jump within the cooldown", again is False)


def test_ssc_rope():
    print("== --rope on Shadowspire level 1: the landing named as the flat floor static over the land 0x244 at -75; the "
          "jump goes ==")
    # live 2026-11-09 12:23:33-53 (hunt-20261109-120117-0eb1, the red leave from Lord Crafty Pants): four ropes at
    # graphic 0, each "no jump (cliloc 500237)": the server's land point at -75 is out of sight under the floor. Here a
    # run of the flat floor 0x4B91/0x4B92 at 40 (the corridors' block 0x65BE names no landing: tamer.ground_target)
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = ssc_world((5131, 2532), z=40)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    rope = next(it for it in w.items.values() if it.get("kind") == "rope")
    n0, start = rope["amount"], w.player.pos
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            first = loop.rope_jump((5131, 2544))
    finally:
        store.close()
        simclock.uninstall(patched)
    d = sim_cheb(start, w.player.pos)
    check("a jump of 4-10 tiles toward the goal, one rope used (before: 500237, no jump)",
          first and 4 <= d <= 10 and rope["amount"] == n0 - 1, f"{start} -> {w.player.pos}, ropes {n0} -> {rope['amount']}")


def test_ssc_red_race():
    print("== a red 8 from the crimson gate, Logan 6 from it (Shadowspire level 1): he can't cut that way off, he can the "
          "167 steps to a golden gate: through the crimson one ==")
    # live 2026-11-09 12:57:11.8 (hunt-20261109-124026-c8e9): the rope landed Logan at (5163, 2646), 6 steps from the
    # crimson gate (5157, 2647); Lord Crafty Pants at (5149, 2651), running east along y 2651 after him, 8 from it. "the
    # way to (5157, 2647) passes them; to the one at (5176, 2489) instead": 167 steps north, dead at (5164, 2560) 21 s
    # later (the capture's replay)
    from agent_link import Abort
    from sim import pets
    sc = load("ssc")
    pets.select(sc, "phoenix_incubus")
    sc["spawns"] = []
    sc["reds"] = {**(load().get("reds") or {}), "enabled": False}       # the Mausoleum's kits; no arrivals
    sc["player"]["start"] = [5163, 2646, 40]
    w = World(sc, seed=1)
    for p, d in zip(w.pets(), ((1, 0), (1, 1))):
        p.x, p.y = 5163 + d[0], 2646 + d[1]
    loop, clock, store, patched = red_loop(w)
    w.add_red(5149, 2651, name="Lord Crafty Pants", route=[(x, 2651, 0.2) for x in range(5150, 5159)])
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            try:
                res = loop.leave_by_gate("urgent")
            except Abort as e:
                res = {"ok": False, "error": str(e)}
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln for ln in out.getvalue().splitlines() if "moongate" in ln]
    check("out by the crimson gate 6 steps off, first there; no turn to a far gate (before: 'passes them; to the one at "
          "(5176, 2489) instead')", res.get("ok") and tuple(res.get("gate") or ()) == (5157, 2647)
          and not any("instead" in ln for ln in lines),
          f"{res.get('ok')} {res.get('error')} gate {res.get('gate')} deaths {w.metrics['deaths']} | " + " | ".join(lines[:4]))


def test_tidal_red_unseen():
    print("== Tidal Tomb level 2, two reds out of view by a blue they killed: the flight far from them goes on by a way "
          "clear of where they were last seen, no stand among the monsters; alive and through a gate, seeds 1-3 ==")
    # live 2026-11-10 22:33:09-22 (hunt-20261110-222345-a69a): "the way passes Vowxin Retp at (6850, 1982); 22+ tiles
    # from them here, looking again" 13 s at (6852, 2012), a scourgeon on him 100 -> 46 and its Pressure; Silent Assassin
    # back on him at 22:33:21.8, the rest of the flight through level 2's monsters, dead at 22:33:39 (docs/NOTES.md "Tidal
    # Tomb level 2: dead fleeing reds"). sim/fight2233.py, the live layout and the reds' live steps: seeds 1-3 dead before,
    # each after a 14-16 s stand (10 of 24 dead). Since the observed json's regeneration with capture 20261212_135714
    # (2026-12-12, docs/SIM.md "Tidal Tomb level 3: the first live run") fight2233 1-24 has 1 of 24 dead (0 of 24 before;
    # damage on Logan 1019 against 1055, no stand in either): seed 2 dies to the level's monsters on the flight. One
    # death of the 3 is allowed when it isn't the flight's: no 'looking again' stand and no red damage in that run
    from sim import fight2233
    rows = []
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        for seed in (1, 2, 3):
            rows.append(fight2233.one(seed))
    stood = [sum("looking again" in ln for ln in r["log"]) for r in rows]
    on = [any("out of view; " in ln and "clear of where they were last seen" in ln for ln in r["log"]) for r in rows]
    dead = [r for r in rows if r["dead"] or not r["gate"]]
    check("each by a way clear of their last tiles, no 'looking again' stand; through a gate alive but at most one, "
          "that one dead to monsters alone (no red damage) (before: dead in all 3 after 'looking again')",
          not any(stood) and all(on) and len(dead) <= 1 and all(r["by_reds"] == 0 for r in dead),
          " | ".join(f"seed {r['seed']}: dead {r['dead']} gate {r['gate']} low {r['low']} looks {n} by {r['by']} "
                     f"reds {r['by_reds']}" for r, n in zip(rows, stood)))


def test_tidal_blocked_flight():
    print("== Tidal Tomb level 2, a field across the only way out with TAZZY on us: the pets on him, away from him and "
          "healing, through the gate once the field and the heat of battle are over; seeds 1-3 ==")
    # live 2026-11-30 16:49:55-16:50:11 (hunt-20261130-151317-af02): "no route ...: a field of energy at (6932, 2060)
    # cuts the way; looking again till it goes" 12 s with the pets on 'All Follow Me' until the user took over (docs/NOTES.md
    # "Tidal Tomb level 2: TAZZY's field across the way out"). sim/fight1649.py: no 'All Kill' at him before (62d56e2)
    from sim import fight1649
    rows = []
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        for seed in (1, 2, 3):
            rows.append(fight1649.one(seed))
    check("blocked said, the pets sent at him, alive through a gate (a gate refused in the heat of battle retried), no "
          "'All Kill' at an innocent", all(r["blocked"] and r["kills_on_red"] >= 1 and r["gate"] and not r["dead"]
                                           and not r["violations"] for r in rows),
          " | ".join(f"seed {r['seed']}: blocked {r['blocked']} kills {r['kills_on_red']} gate {r['gate']} dead "
                     f"{r['dead']} hob refused {r['hob_refused']} low {r['low']} stood {r['stood_in_sight_s']}"
                     for r in rows))


def test_ledge_attacker():
    print("== on the walk in, a monster on a ledge 25 above hitting a pet: no target, the walk goes on ==")
    # live 2026-10-19 19:34:43-35:50 (hunt-20261019-192245-e3d7): an insane reanimator at (5507, 660, 30) over
    # GraveRobber at (5507, 661, 5); "target an insane reanimator ... dropping ... skipping it for 60 s" four times,
    # the walk-in fight standing its whole 90 s (user: "we're just standing around rather than continuing")
    import loop_hunt
    w = world_with([{"key": "insane reanimator", "at": [5507, 660, 30]}], seed=7, start=(5510, 664))
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        p.x, p.y, p.z = 5507, 661, w.stand_z(5507, 661, 5)
    gr = next(p for p in w.pets() if p.name == "GraveRobber")
    m.target, m.threat = gr.serial, {gr.serial: 50}                # on GraveRobber, as live
    w._warm(m, True)
    world_tick, last = clock.on_advance, [None]

    def casts(now):
        world_tick(now)
        if m.alive and (last[0] is None or now - last[0] >= 3.5):    # live: -3 or -4 % on GraveRobber every 3.5-4 s
            last[0] = now
            w.hurt(gr, 3, m, kind="spell")
    clock.on_advance = casts
    picked = []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            real = loop.pick_target
            loop.pick_target = lambda st, pull=True: picked.append(real(st, pull)) or picked[-1]
            loop.walk_hits, loop.walk_hurt_t = None, -1e9                # as walk_in sets them
            for _ in range(10):                                         # its first hits on GraveRobber seen
                clock.advance(0.5)
                loop.state()
            pet_on = m.serial in loop.team.pet_attackers(loop.state())
            t0 = loop_hunt.time.monotonic()
            loop.walk_in_fight("to the teleporter at 5522,637")
            took = loop_hunt.time.monotonic() - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    check("on GraveRobber from the ledge (as live), yet never picked; the walk-in fight over in seconds, not 90",
          pet_on and m.serial not in picked and took < 20,
          f"z {m.z} vs pets {gr.z}; on a pet {pet_on}; picked {set(picked)}; took {took:.1f} s")


def test_caster_at_12():
    print("== a caster in war mode 12 tiles off with sight of us, mid-vet-channel, a fight on: out of its sight ==")
    # live 2026-10-19 19:54:39-57 (hunt-20261019-192245-e3d7): a blightmare at (5243, 684) cast at Logan standing at
    # (5243, 672) for 18 s (-21..-28, four "spell blights you with a foul disease!"), 100 -> 4, dead at 19:55:01;
    # CASTER_R was 10, and one caster's sight never paid for a step (REPOSITION_GAIN)
    import aggro
    import loop_hunt
    w = world_with([{"key": "shadowguard", "at": [5243, 684, 0]}, {"key": "tormented soul", "at": [5241, 675, 0]}],
                   seed=7, start=(5243, 672))
    caster, soul = (next(m for m in w.mobs.values() if m.key == k) for k in ("shadowguard", "tormented soul"))
    loop, clock, store, patched = hurt_loop(w, 60)
    for p, xy in zip(w.pets(), ((5242, 675), (5244, 674))):
        p.x, p.y = xy
    caster.target, caster.threat = w.player.serial, {w.player.serial: 50}
    soul.target, soul.threat = w.pets()[0].serial, {w.pets()[0].serial: 50}
    w._warm(caster, True)
    caster.next_step = 1e9                     # it stood and cast, live (19:54:40-57 at (5243, 684)/(5243, 685))
    w._warm(soul, True)

    def seen(st):
        v = aggro.View(loop, st)
        return sum(1 for x in v.mobs if x["war"] and x["caster"] and v.sees(x, v.pos, 12))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.5)
            st = loop.state()
            loop.team.vet_busy_until = loop_hunt.time.monotonic() + 5.0    # a channel running, as live
            before = seen(st)
            moved = loop.team.reposition(st)
            after = seen(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("in its sight at 12, then a step out of it (mid-channel)", before == 1 and moved and after == 0,
          f"before {before} moved {moved} after {after} at {w.player.pos}")


def test_blightmare_reach():
    print("== the live 18:20:49 tiles: a blightmare awake 12 off casting at us mid-channel: a step out of its reach ==")
    # live 2026-10-21 18:20:49-18:21:05 (hunt-20261021-175514-caa5): Logan at (5242, 673), the blightmare at (5242, 685)
    # cast at him for 16 s (-27 -24 -26 -27 -23, two "spell blights you with a foul disease!" and their -21 ticks) while
    # the pets at (5246, 675) killed a tormented soul at (5245, 674). The reposition refused (5242, 672), 13 off: out of
    # its reach, but still in its sight there, which stand_score counts (to 18) and the no-more-idle-eyes test took as an
    # eye more
    import aggro
    import loop_hunt
    w = world_with([{"key": "blightmare", "at": [5242, 685, 0]}, {"key": "tormented soul", "at": [5245, 674, 0]}],
                   seed=7, start=(5242, 673))
    bm, soul = (next(m for m in w.mobs.values() if m.key == k) for k in ("blightmare", "tormented soul"))
    loop, clock, store, patched = hurt_loop(w, 60)
    for p in w.pets():
        p.x, p.y = 5246, 675
    bm.target, bm.threat = w.player.serial, {w.player.serial: 50}
    soul.target, soul.threat = w.pets()[0].serial, {w.pets()[0].serial: 50}
    w._warm(bm, True)
    bm.next_step = 1e9                         # it stood at (5242, 685) the whole fight, live
    w._warm(soul, True)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            st = loop.state()
            loop.team.vet_busy_until = loop_hunt.time.monotonic() + 5.0    # a channel on us (live 53.1: us at 61/100)
            before = tamer.Team.casting_at(aggro.View(loop, st), loop.pos(st))
            moved = loop.team.reposition(st)
            st = loop.state()
            after = tamer.Team.casting_at(aggro.View(loop, st), loop.pos(st))
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [line for line in out.getvalue().splitlines() if "can cast at us" in line]
    check("in its reach at 12, then a step out of it, logged", before == 1 and moved and after == 0 and said,
          f"before {before} moved {moved} after {after} at {w.player.pos} ({sim_cheb(w.player.pos, bm.pos)} off) {said}")


def test_cover():
    print("== an awake corpse purger 8 off shooting us, the pets 3 off: care walks out of its shot first ==")
    # simulator 2026-10-21 (seed 1003, the goal batch): in the north-east room an awake purger 8 off shot Logan 100 -> 13
    # in 13 s while care stepped off the tank and vetted, the reposition finding no tile within 4 steps that kept the
    # pets in vet range and woke no more eyes; dead on the walk out (user 2026-10-21: "stay out of their aggro range ...
    # or keep the pets between us and the mob"). Here the room's second purger spawn, Logan 8 off in its sight
    import aggro
    w = world_with([{"key": "corpse purger", "at": [5274, 652, 0]}], seed=7, start=(5266, 651))
    pg = next(m for m in w.mobs.values() if m.key == "corpse purger")
    loop, clock, store, patched = hurt_loop(w, 90)
    for p, xy in zip(w.pets(), ((5263, 651), (5266, 654))):
        p.x, p.y = xy
    pg.target, pg.threat = w.player.serial, {w.player.serial: 50}
    w._warm(pg, True)
    pg.next_step = 1e9                         # it shoots from where it stands
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            st = loop.state()
            v = aggro.View(loop, st)
            before = tamer.Team.shot_at(v, tamer.Team.shy_awake(v), loop.pos(st))
            moved = loop.team.care(st)
            st = loop.state()
            v = aggro.View(loop, st)
            after = tamer.Team.shot_at(v, tamer.Team.shy_awake(v), loop.pos(st))
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [line for line in out.getvalue().splitlines() if "cover:" in line]
    check("in its shot, then out of it, logged", before == 1 and moved and after == 0 and said,
          f"before {before} moved {moved} after {after} at {w.player.pos} ({sim_cheb(w.player.pos, pg.pos)} off) {said}")


def test_cover_route_clear():
    print("== the live 14:32:36 tiles: a combustive zoa shooting us, the pets 4 off on an astral zoa: no cover walk past "
          "the pets through its spell's reach ==")
    # live 2026-11-01 14:32:36-40 (hunt-20261101-141745-051e): "cover: the combustive zoa shoots us here; to (6911, 2041),
    # 7 steps" from (6914, 2034) walked 1-2 off the pets at (6915, 2038), "Astral backlash" -43 on the way, then the
    # combustive zoa's shot: dead. Before the fix the same walk here (1 off the pets)
    import aggro
    logan, pets, z = (6914, 2034), (6915, 2038), -100
    w = tidal_world(logan, [{"key": "astral zoa", "at": [6924, 2041, z]}, {"key": "combustive zoa", "at": [6919, 2024, z]}],
                    z=z, team="phoenix_incubus")
    az = next(m for m in w.mobs.values() if m.key == "astral zoa")
    cz = next(m for m in w.mobs.values() if m.key == "combustive zoa")
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",))
    for m in (az, cz):
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "step_s": 999.0}
        m.next_step = 1e9                      # they stood there live
    for p in w.pets():
        w._place(p, (*pets, z), d=0)
        p.hits = p.hits_max = 10 ** 6
        p.mode, p.next_step = "stay", 1e9
    w.player.hits = w.player.hits_max = 10 ** 6
    az.target, az.threat = w.pets()[0].serial, {w.pets()[0].serial: 1e9}
    cz.target, cz.threat = w.player.serial, {w.player.serial: 1e9}
    w._warm(az, True)
    w._warm(cz, True)
    trail, world_tick = [], clock.on_advance

    def watch(now):
        world_tick(now)
        if not trail or trail[-1] != w.player.pos[:2]:
            trail.append(tuple(w.player.pos[:2]))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            st = loop.state()
            shot = tamer.Team.shot_at(aggro.View(loop, st), tamer.Team.shy_awake(aggro.View(loop, st)), loop.pos(st))
            zone = loop.team.area_zone(st)
            loop.team.cover(st)
            clock.advance(0.5)
    finally:
        store.close()
        simclock.uninstall(patched)
    near = min(sim_cheb(t, pets) for t in trail)
    check("in the combustive zoa's shot, the pets an area zone of 4; every tile walked 4+ off the pets",
          shot >= 1 and zone.get(pets) == 4 and near >= 4,
          f"shot {shot} zone {zone} trail {trail} {[ln for ln in out.getvalue().splitlines() if 'cover' in ln]}")


def test_cover_not_onto_monster():
    print("== the live 23:20:59 tiles: an insane reanimator on its ledge shooting us, a Discorded abomination 2 off on the "
          "pets: no cover onto or through its tile ==")
    # live 2026-11-03 23:20:59-21:06 (hunt-20261103-224044-73bd, capture session_20261103_101743): "cover: the insane
    # reanimator shoots us here; to (5511, 652), 2 steps" from (5513, 651) chose the tile the abomination 0x004A0D93 stood
    # on (23:20:47.8 until its death 23:21:04.2); the shove into it refused at 24/25 (a hit takes a stamina point), Logan
    # stood at (5512, 652) in the reanimator's shot 47 -> 8. Before the fix the same choice here (the simulator lets the
    # shove through at full stamina: he ends on the abomination's tile)
    spawns = [{"key": "insane reanimator", "at": [5507, 657, 30]}, {"key": "abomination", "at": [5511, 652, -8]},
              {"key": "calamity", "at": [5518, 662, -10]}, {"key": "abomination", "at": [5517, 642, -10]}]
    w = world_with(spawns, seed=7, start=(5513, 651))
    ir, ab, cal, ab2 = [next(m for m in w.mobs.values() if m.kind == "monster" and tuple(m.pos[:2]) == tuple(s["at"][:2]))
                        for s in spawns]
    loop, clock, store, patched = hurt_loop(w, 47, pets_at=((5513, 651), (5511, 653)))   # Bussin and AlaFlambe live
    for m in (ir, ab, cal, ab2):
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "step_s": 999.0}
        m.next_step = 1e9                      # they stood there live
    pets = w.pets()
    for m, on in ((ir, w.player), (ab, pets[0]), (cal, pets[1]), (ab2, pets[0])):
        m.target, m.threat = on.serial, {on.serial: 1e9}
        w._warm(m, True)
    trail, world_tick = [], clock.on_advance

    def watch(now):
        world_tick(now)
        if not trail or trail[-1] != w.player.pos[:2]:
            trail.append(tuple(w.player.pos[:2]))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            moved = loop.team.cover(loop.state())
            clock.advance(0.5)
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [ln for ln in out.getvalue().splitlines() if "cover:" in ln]
    check("a cover walk, never onto the abomination's tile nor through it (before: 'to (5511, 652)', onto it)",
          moved and said and "(5511, 652)" not in said[0] and tuple(ab.pos[:2]) not in trail,
          f"trail {trail} {said}")


def test_cover_by_pets():
    print("== the live 23:37:10 tiles: two calamities in war mode on us, the pets a tile behind: unhurt, no cover walk "
          "beyond --vet-range - 1 of them; under fire (below --heal-at, their shots landing), out of the shot however far ==")
    # live 2026-11-05 23:37:10 (hunt-20261105-223546-b3bd): "cover: the calamity shoots us here; to (5506, 663), 5 steps"
    # from (5507, 668), 6 off the pets guarding at (5507, 669); two more covers took Logan 12 and 20 off, dead there
    # (docs/NOTES.md "Dead on Maus 2's walk in (2026-11-05 23:37)"; sim/fight2337.py). Since 2026-12-14 the bound holds
    # only while their shot isn't taking our hits (tamer.COVER_HURT_FREE: sim/fight2337.py 96 seeds, under 20 hits 25 -> 1
    # runs; Maus 3's batch deaths on this walk in)
    from agent_link import cheb
    spawns = [{"key": "calamity", "at": [5497, 675, -10]}, {"key": "calamity", "at": [5511, 667, -8]}]

    def scene(hits, shots):
        w = world_with(spawns, seed=7, start=(5507, 668))
        cals = [m for m in w.mobs.values() if m.kind == "monster"]
        loop, clock, store, patched = hurt_loop(w, hits, pets_at=((5507, 669), (5507, 670)))   # Bussin and AlaFlambe live
        for m in cals:
            m.hits = m.hits_max = 10 ** 6
            m.spec = {**m.spec, "step_s": 999.0}
            m.next_step = 1e9                      # they stood there live
            m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
            w._warm(m, True)
            if not shots:
                m.next_swing = 1e9                 # awake on us, no shot in the scene
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
        trail, world_tick = [], clock.on_advance

        def watch(now):
            world_tick(now)
            if not trail or trail[-1] != w.player.pos[:2]:
                trail.append(tuple(w.player.pos[:2]))
        clock.on_advance = watch
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.5)
                loop.team.cover(loop.state())
                clock.advance(0.5)
        finally:
            store.close()
            simclock.uninstall(patched)
        said = [ln for ln in out.getvalue().splitlines() if "cover:" in ln]
        return said, max(max(cheb(t, p.pos) for p in w.pets()) for t in trail), trail, int(w.player.hits)
    said, far, trail, hits = scene(100, False)
    check("unhurt in their shot: no tile walked more than 4 off a pet, and the stay said",
          said and hits == 100 and far <= 4 and ("staying by them" in said[0] or "steps, out of its shot" in said[0]),
          f"hits {hits} farthest {far} trail {trail} {said}")
    said, far, trail, hits = scene(83, True)
    check("their shots landing, below --heal-at: the cover walks out of the shot past 4 of the pets, 'under fire' said "
          "(the live walk to (5506, 663), 6 off)",
          said and hits < 80 and far > 4 and "(under fire at" in said[0] and "not held by the pets)" in said[0],
          f"hits {hits} farthest {far} trail {trail} {said}")


def test_cover_disease_not_held():
    print("== the 23:37:10 tiles with corpse purgers for the calamities: the cover walks out of their shot however far "
          "from the pets ==")
    # user 2026-11-06: "Everything but purger/blightmare" (docs/NOTES.md "The cover by the pets, tried for the whole
    # hunt": held by the pets in a purger's or blightmare's shot, Maus 3 runs dead with one in the last 15 s 2 -> 12).
    # Before the exemption: no walk beyond 4 of the pets ("staying by them", or a tile within 4)
    from agent_link import cheb
    spawns = [{"key": "corpse purger", "at": [5497, 675, -10]}, {"key": "corpse purger", "at": [5511, 667, -8]}]
    w = world_with(spawns, seed=7, start=(5507, 668))
    purgers = [m for m in w.mobs.values() if m.kind == "monster"]
    loop, clock, store, patched = hurt_loop(w, 83, pets_at=((5507, 669), (5507, 670)))
    for m in purgers:
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "step_s": 999.0}
        m.next_step = 1e9
        m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
        w._warm(m, True)
    for p in w.pets():
        p.mode, p.next_step = "stay", 1e9
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            moved = loop.team.cover(loop.state())
            clock.advance(0.5)
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [ln for ln in out.getvalue().splitlines() if "cover:" in ln]
    far = max(cheb(w.player.pos, p.pos) for p in w.pets())
    check("a cover walk past 4 of the pets, the exemption said",
          moved and said and "(a disease shooter: not held by the pets)" in said[0] and far > 4,
          f"moved {moved} at {w.player.pos} ({far} off a pet) {said}")


def test_to_pet_not_into_shot():
    print("== a pet fighting an awake corpse purger, hurt beyond vet range: no walk into its shot to vet it ==")
    # live 2026-10-22 19:39:36-53 (hunt-20261022-191304-536b): GraveRobber on a patrolled purger at (5228, 737); "to a
    # hurt pet: (5232, 733)" four times, each into its shot, and cover walked Logan out to (5229, 729) each time
    import aggro
    w = world_with([{"key": "corpse purger", "at": [5228, 737, 0]}], seed=7, start=(5229, 729))
    pg = next(m for m in w.mobs.values() if m.key == "corpse purger")
    loop, clock, store, patched = hurt_loop(w, 100)
    gr = next(p for p in w.pets() if p.name == "GraveRobber")
    for p, xy in zip(w.pets(), ((5230, 736), (5226, 729))):
        p.x, p.y = xy
    gr.hits = int(gr.hits_max * 0.7)
    pg.target, pg.threat = gr.serial, {gr.serial: 50}
    w._warm(pg, True)
    pg.next_step = 1e9                         # it shoots from where it stands
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(2.5)                 # its first shot landed (cast_s up to 2.16 s): GR's bar sent hurt
            st = loop.state()
            v = aggro.View(loop, st)
            before = tamer.Team.shot_at(v, tamer.Team.shy_awake(v), loop.pos(st))
            walked = loop.team.to_pet(st)
            st = loop.state()
            v = aggro.View(loop, st)
            after = tamer.Team.shot_at(v, tamer.Team.shy_awake(v), loop.pos(st))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("out of its shot before and after: no walk into it, the reason logged",
          before == 0 and after == 0 and not walked and "staying out of it" in out.getvalue(),
          f"before {before} walked {walked} after {after} at {w.player.pos}")


def test_to_pet_into_caster_shot():
    print("== the same layout with an awake master reanimator, not a disease shooter: the walk in to vet the pet; from 13 "
          "off and out of its reach at 90 %, held by TO_PET_CASTER_AT and no 'going in' said ==")
    # live 2026-11-06 22:37:05-21 (hunt-20261106-221743-9644): "LayMore (44%) is only in reach from the lich magus's
    # shot; staying out of it" held Logan at 100/100 off it 44 -> 20 %, vetted at 8 %, dead (user 2026-11-06: the hold
    # only for the corpse purger and the blightmare). Live 2026-11-07 23:32:31 (hunt-20261107-224027-f81b): "Borealish
    # (93%) in reach from the lich magus's shot, not a disease shooter: going in", then on the same tick "... is only in
    # reach 5 from the awake lich magus, out of its sight 13 off here (80% or more); staying out of it"
    res = {}
    for start, frac in (((5229, 729), 0.7), ((5228, 724), 0.9)):
        w = world_with([{"key": "master reanimator", "at": [5228, 737, 0]}], seed=7, start=start)
        mr = next(m for m in w.mobs.values() if m.key == "master reanimator")
        loop, clock, store, patched = hurt_loop(w, 100)
        gr = next(p for p in w.pets() if p.name == "GraveRobber")
        for p, xy in zip(w.pets(), ((5230, 736), (5226, 729) if frac < 0.8 else (5229, 735))):
            p.x, p.y = xy
        gr.hits = int(gr.hits_max * frac)
        mr.target, mr.threat = gr.serial, {gr.serial: 50}
        w._warm(mr, True)
        mr.next_step = 1e9                         # it casts from where it stands
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(2.5)
                walked = loop.team.to_pet(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
        res[frac] = (walked, w.player.pos[:2] != start,
                     [ln for ln in out.getvalue().splitlines() if "to a hurt pet" in ln])
    walked, moved, said = res[0.7]
    check("walked toward GraveRobber, 'not a disease shooter: going in', no 'staying out of it'",
          walked and moved and any("not a disease shooter: going in" in ln for ln in said)
          and not any("staying out of it" in ln for ln in said), f"{res[0.7]}")
    walked, moved, said = res[0.9]
    check("at 90 % from 13 off: no walk, 'out of its sight ... staying out of it', no 'going in'",
          not walked and not moved and any("out of its sight" in ln and "staying out of it" in ln for ln in said)
          and not any("going in" in ln for ln in said), f"{res[0.9]}")


def test_to_pet_not_into_caster_reach():
    print("== the live 00:38:30 tiles: the tank at 92 % on an awake master reanimator 12 off: no walk to 4 of it; at "
          "70 % the walk; a potion refused at full health starts no cooldown ==")
    # live 2026-10-25 00:38:27-45 (hunt-20261024-230728-d7cf): the reposition out of its sight to (5243, 733), then "to a
    # hurt pet: (5243, 722), 4 from GirthyEarthy", its and a shadowguard's spells on all of us, 100 -> 0 in 6 s; a vet
    # finish (72 -> 100) just before a potion's click ("You are already at full health.") counted as a drink, and no
    # potion was tried at 65 and 45 hits
    import aggro
    import healing
    from agent_link import serial_of
    out, res = io.StringIO(), {}
    # 70 %: live 2026-10-25 21:48:55-49:06 GraveRobber held at 56-64 % (user: "didn't vet"); 77 %: live 2026-12-16
    # 05:12:34 (hunt-20261216-050641-e6a7) Bussin at 77 % walked Logan out of cover to 7 off an awake burning ash tree
    for frac in (0.92, 0.77, 0.70):
        w = world_with([{"key": "master reanimator", "at": [5239, 721, 0]}], seed=7, start=(5243, 733))
        mr = next(m for m in w.mobs.values() if m.key == "master reanimator")
        loop, clock, store, patched = hurt_loop(w, 100)
        gr = next(p for p in w.pets() if p.name == "GraveRobber")
        for p, xy in zip(w.pets(), ((5239, 722), (5241, 725))):
            p.x, p.y = xy
        target = round(gr.hits_max * frac)
        while gr.hits > target:                    # its bar sent hurt, to `frac` through the pet's mitigation
            was = gr.hits
            w.hurt(gr, gr.hits - target, mr, "spell")
            if gr.hits >= was:
                break
        mr.target, mr.threat = gr.serial, {gr.serial: 50}
        w._warm(mr, True)
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.5)
                st = loop.state()
                v = aggro.View(loop, st)
                awake = [m for m in v.mobs if m["war"] and m["caster"]]
                walked = loop.team.to_pet(st)
                res[frac] = (bool(awake), walked, sim_cheb(w.player.pos, mr.pos))
                if frac == 0.92:
                    last = loop.potions.last
                    w.player.hits = w.player.hits_max
                    potion = serial_of(healing.heal_potions(loop.state()["world"], loop.me(loop.state()))[0][0])
                    drunk = loop.drink(loop.state(), potion)
                    res["potion"] = (drunk, loop.potions.last == last)
        finally:
            store.close()
            simclock.uninstall(patched)
    check("at 92 %: no walk nearer the awake reanimator, the reason logged",
          res[0.92][0] and not res[0.92][1] and res[0.92][2] == 12 and "awake master reanimator" in out.getvalue(),
          f"(awake, walked, from it) {res[0.92]}")
    check("at 77 % (P3: only round 75 % or lower; before 2026-12-16 the walk): no walk nearer it",
          res[0.77][0] and not res[0.77][1] and res[0.77][2] == 12, f"(awake, walked, from it) {res[0.77]}")
    check(f"at 70 % (below tamer.TO_PET_CASTER_AT {tamer.TO_PET_CASTER_AT:.0%}): the walk to the pet",
          res[0.70][1] and res[0.70][2] < 12,
          f"(awake, walked, from it) {res[0.70]}")
    check("at full health the potion isn't drunk and its clock stays", res["potion"] == (False, True),
          f"(drunk, clock unchanged) {res['potion']}")


def test_blightmare_first_sight():
    print("== the live 18:20:44 scene: the runner never takes an idle blightmare's first sight (it doesn't come on) ==")
    # live 2026-10-21 18:20:44-48: "crawl: blightmare ... in view at 13 tiles: patrolling toward it", an approach and a
    # patrol step into its sight at 10 with the pets behind, and it woke on Logan (war mode 18:20:48.5); it never
    # stepped, cast at him from 10-12 and he died at 18:21:15. Simulator (sim/fight1820.py), seeds 1-48: 22 deaths before
    import crawl
    from agent_link import Abort
    from sim import world as simworld
    out = []
    # its shots at the pets don't stray to Logan here (world.SHOT_AT_PLAYER_P): the runner closes to 11-12 tiles of it
    # while it fights them, before and after 2026-10-25, and whether a 20 % stray lands is the seed's luck, not the rule
    # under test (seed 3 drew one once the pets' rules changed the draws)
    stray, simworld.SHOT_AT_PLAYER_P = simworld.SHOT_AT_PLAYER_P, 0.0
    for seed in (3, 5, 7):
        w = world_with([{"key": "blightmare", "at": [5242, 685, 0]}, {"key": "tormented soul", "at": [5248, 674, 0]},
                        {"key": "tormented soul", "at": [5251, 681, 0]}, {"key": "tormented soul", "at": [5239, 688, 0]}],
                       seed=seed, start=(5244, 672))
        bm = next(m for m in w.mobs.values() if m.key == "blightmare")
        loop, clock, store, patched = hurt_loop(w, 100)
        on_us = [0.0]
        world_tick = clock.on_advance

        def watch(now):
            world_tick(now)
            if bm.alive and bm.target == w.player.serial:
                on_us[0] += 0.1
        clock.on_advance = watch
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
                loop.crawl.setup(loop.state())
                t0 = crawl.time.monotonic()
                while crawl.time.monotonic() - t0 < 60 and w.player.alive and not w.player.ghost:
                    loop.tick()
        except Abort:
            pass                                        # a leave's recall (dead before it, live and here before the fix)
        finally:
            store.close()
            simclock.uninstall(patched)
        out.append((seed, round(on_us[0]), w.metrics.get("player_damage_by", {}).get("blightmare", 0),
                    w.metrics["deaths"]))
    simworld.SHOT_AT_PLAYER_P = stray
    check("3 seeds: the blightmare never on Logan, none of its spells on him",
          all(s == 0 and d == 0 and not dead for _, s, d, dead in out),
          f"(seed, seconds it was on him, its damage, deaths) {out}")


def test_seek_by_kill_value():
    print("== the live 22:02:08 scene: an idle reanimated daemon 13 off and a tormented soul 12 off: the seek goes to "
          "the daemon ==")
    # live 2026-10-25 22:02:08 (hunt-20261025-214237-36a7): "crawl: tormented soul ... in view at 12 tiles: patrolling
    # toward it", passed over there ("it can't see us"), the patrol on north; the daemon, spawned 22:01:42 at (5237, 701),
    # never sought (user: "walked away from a freshly spawned reanimated demon"). The store's estimates then: the daemon
    # 1,491 gp in 34.7 s, the soul 857 gp in 13.1 s; by gold a fighting minute the soul won
    import crawl
    w = world_with([{"key": "reanimated daemon", "at": [5237, 701, 0]}, {"key": "tormented soul", "at": [5247, 676, 0]}],
                   seed=7, start=(5238, 688))
    for m in w.mobs.values():
        m.calm_until = 1e9
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            model = crawl.Model()
            for name, fight_s, gold in (("a reanimated daemon", 34.7, 1491), ("tormented soul", 13.1, 857)):
                for _ in range(200):
                    model.add_fight(name, fight_s, 5, "kill")
                    model.add_value(name, gold)
            c = loop.crawl = crawl.Crawl(loop, model)
            c.setup(loop.state())
            st = loop.state()
            found = c.seek(st, loop.pos(st))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the daemon (more gold a kill over the time it costs)", found is not None and found[1] == "reanimated daemon",
          str(found))


def test_blightmare_awake_patrol():
    print("== the live 18:21:09 tiles: a blightmare awake on us 12 off, the patrol toward it: none into its reach ==")
    # live 2026-10-21 18:21:09-12: after the loot at (5244, 673), 61/100 and two infections, "patrol to (5243, 682)"
    # (the waypoint its seek chose at 18:20:44) went on toward it, 12 -> 10 tiles; "stopped (under attack)", "waiting
    # for a blightmare to come on", -21 -28 -21 in 0.3 s: 6/100, dead on the way out
    import crawl
    w = world_with([{"key": "blightmare", "at": [5242, 685, 0]}], seed=7, start=(5244, 673))
    bm = next(m for m in w.mobs.values() if m.key == "blightmare")
    loop, clock, store, patched = hurt_loop(w, 61)
    for p in w.pets():
        p.x, p.y = 5243, 672
    bm.target, bm.threat = w.player.serial, {w.player.serial: 50}
    w._warm(bm, True)
    bm.next_step = 1e9
    near = [sim_cheb(w.player.pos, bm.pos)]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        near[0] = min(near[0], sim_cheb(w.player.pos, bm.pos))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            c = loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5243, 682)))
            c.seek_for, c.leg_t = bm.serial, crawl.time.monotonic()
            wp = c.wps[c.wp]
            st = loop.state()
            c.account(st, 0)
            c.idle(st)
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [line for line in out.getvalue().splitlines() if "awake blightmare" in line or "avoid now" in line]
    now = c.wps[c.wp] if c.wp is not None else None
    check("the waypoint by it dropped, never nearer it than 12", near[0] >= 12 and now != wp,
          f"nearest {near[0]}, waypoint {wp} -> {now}; {said}")


def test_guard_after_dropped_kill():
    print("== 'All Kill' at a target later dropped: 'All Guard Me' again (the kill order ended the guarding) ==")
    # live 2026-10-23 (hunt-20261023-220741-f118): 'All Kill' at a reanimated daemon 23:29:07-32, dropped 23:29:34, no
    # 'All Guard Me' after; a blightmare woke on Logan at 23:30:22.5 and cast at him with both pets beside him out of
    # war mode until 2.4 s after the next 'All Kill' (30.6); dead at 36.96 (sim/fight2330.py: 3 deaths in 96 before)
    import loop_hunt
    w = world_with([{"key": "tormented soul", "at": [5272, 652, 0]}], seed=7, start=(5266, 651))
    soul = next(m for m in w.mobs.values() if m.key == "tormented soul")
    loop, clock, store, patched = hurt_loop(w, 100)
    team = loop.team
    team.guard_needed, team.guard_t = False, loop_hunt.time.monotonic() - 90.0   # guarding, said long ago
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            g0 = w.metrics["guard_commands"]
            team.all_kill(soul.serial)
            for _ in range(4):                 # the kill on: no 'All Guard Me' calling them off it
                clock.advance(0.5)
                team.care(loop.state())
            during = w.metrics["guard_commands"] - g0
            loop.skip[soul.serial] = loop_hunt.time.monotonic() + 60.0   # dropped (fight's PIN_S rule)
            for _ in range(6):
                clock.advance(0.5)
                team.care(loop.state())
                if w.metrics["guard_commands"] > g0:
                    break
            after = w.metrics["guard_commands"] - g0
    finally:
        store.close()
        simclock.uninstall(patched)
    modes = sorted({p.mode for p in w.pets()})
    check("none while it is the target, then 'All Guard Me' once dropped, the pets guarding",
          during == 0 and after == 1 and modes == ["guard"],
          f"during {during} after {after} modes {modes} {[ln for ln in out.getvalue().splitlines() if 'guard' in ln.lower()]}")


def test_rope_sight():
    print("== --rope from (5207, 689) toward the gate: no landing out of our sight as a ground target ==")
    # live 2026-10-19 10:29:20.1-21.3 fleeing the red Malito: "[Rope" at (5208, 698) from (5207, 689), "Target cannot be
    # seen." (500237), a denied step and ~1 s hindered with him 2 tiles off; eye to eye it looked clear
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([], start=(5207, 689))
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            mark = len(loop.link.events)
            jumped = loop.rope_jump((5203, 703))
            refused = [e.get("cliloc") for e in loop.link.events[mark:] if e.get("ev") == "cliloc"
                       and e.get("cliloc") in loop_hunt.ROPE_REFUSED]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("a jump to a tile we see, or none tried: never 'Target cannot be seen.'", not refused,
          f"jumped {jumped} refused {refused} at {w.player.pos} misses {loop.totals.get('rope_misses', 0)}")


def red_world(seed=1, start=(5243, 726)):
    """The live 10:35 death's ground (2026-10-21): Logan with both pets beside him in Maus 3's east wing, whose only way
    to the leave gate runs north up the corridor (5240-5246, 696-719)."""
    w = world_with([], seed=seed, start=start)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        p.x, p.y = start[0] + d[0], start[1] + d[1]
    return w


def red_loop(w, seed=1):
    """A --pets runner on `w` (the scenario's --leave-gate and --rope): (loop, clock, store, patched)."""
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    with contextlib.redirect_stdout(io.StringIO()):
        loop = loop_hunt.HuntLoop(link, store, args)
        loop.team.setup(loop.state())
    return loop, clock, store, patched


def test_red_flight():
    print("== two reds down the only way to the gate (a dead end): past them at once; ropes as from casters ==")
    # live 2026-10-21 10:35:05-13 (hunt-20261021-102636-fdda, Maus 3): 'Ticket Tongje' in view at (5243, 708), 17 tiles
    # north of Logan at (5243, 726), running south, 'Di ve nha' behind him; the gate's route ran north up their corridor,
    # the rope landed Logan at (5244, 716) beside Tongje and the walk went on north past both: dead at (5244, 710). Then
    # "away from them first" (2026-10-21) ran ahead of three reds into the wing's south-west end, dead 2026-10-22
    # 20:01:02; user 2026-10-22: "Away first only outside dead ends" (sim/fight2001.py)
    from agent_link import Abort
    w = red_world()
    loop, clock, store, patched = red_loop(w)
    reds = [w.add_red(5243, 708)]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        if len(reds) == 1 and w.t >= 1.2:                     # the second one 1.2 s later, a tile behind (live)
            reds.append(w.add_red(5243, 707, name="Di ve nha"))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            try:
                res = loop.leave_by_gate("urgent")
            except Abort as e:
                res = {"ok": False, "error": str(e)}
    finally:
        store.close()
        simclock.uninstall(patched)
    first = next((ln for ln in out.getvalue().splitlines() if "to the moongate: the way passes" in ln), "")
    check("the first decision: a dead end, past them at once, not away into the wing", "(a dead end)" in first, first)
    ropes = [ln for ln in out.getvalue().splitlines() if "rope to" in ln]
    check("...every rope chosen as from ranged reds (the simulator's cast), not only farther off", all(
        "(ranged)" in ln for ln in ropes), str(ropes[:2]))
    print(f"  ({'through the gate' if res.get('ok') else res.get('error')} at {w.t:.1f} s, deaths {w.metrics['deaths']})")


def test_red_out_of_view():
    print("== the leave's red out of view before the flight, back along the gate's way: the wing is a dead end ==")
    # live 2026-10-21 17:37:09.9-22 (hunt-20261021-172808-cc2f, Maus 3): I Make Bodies came into view at (5219, 661, 25),
    # 18 tiles from Logan at (5237, 676), and walked down the ramp out of view by 10.9 (0x1D); the flight's first look
    # came at 11.4 and found no one: the rope to (5242, 674) and "route 82 steps" north up x 5243 to y 654, the gate's
    # way, where he came back along y 654 at 13.3 with Botan behind him (y 653): beside them at (5243, 658), dead at
    # (5233, 655) at 21.9. Their tiles and step times are the capture's.
    from agent_link import Abort
    w = red_world(start=(5237, 676))
    loop, clock, store, patched = red_loop(w)
    imb = [(5220, 660, 0.4), (5221, 659, 0.2), (5222, 658, 0.2)] \
        + [(5222 + i, 658 - min(i, 4), 0.36) for i in range(1, 8)] + [(x, 654, 0.2) for x in range(5230, 5242)] \
        + [(5242, 655, 0.3), (5243, 656, 0.2), (5244, 657, 0.2)]
    bot = [(5220 + i, 660 - i, 0.2) for i in range(7)] + [(x, 653, 0.2) for x in range(5227, 5240)] \
        + [(5240, 654, 0.3), (5241, 655, 0.2)]
    reds = [w.add_red(5219, 661, name="I Make Bodies", route=imb)]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        if len(reds) == 1 and w.t >= 2.1:                     # Botan 2.1 s after him, on his tile (live)
            reds.append(w.add_red(5219, 661, name="Botan", route=bot))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            why = loop.leave_reason(loop.state())             # the leave's check, him in view
            clock.advance(1.5)                                 # live 1.5 s to the flight's first look; him out of view
            gone = sim_cheb(w.player.pos, reds[0].pos) > 18
            try:
                loop.leave_by_gate("urgent")
            except Abort:
                pass
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln for ln in out.getvalue().splitlines() if "rope to" in ln or "moongate" in ln or "away from" in ln]
    check("the leave from him, then him out of view before the flight", bool(why) and "I Make Bodies" in why[0] and gone,
          str(why))
    # a rope never lands back in the wing (south of the flight's start: the wing's only way out runs north): from
    # casters along the way (ranged), from melee ones only out of their spell range along a clear way (2026-11-02,
    # with the turn-aware planner the way round them keeps 12 off; until then such a rope went 17 -> 26 tiles off,
    # to (5241, 680), back into the wing)
    start = (5237, 676)
    landings = [tuple(int(v) for v in re.search(r"rope to \((\d+), (\d+)\)", ln).groups()) for ln in lines if "rope to" in ln]
    check("...the flight's first decision from where he was: a dead end, past them at once; no rope back into the wing",
          bool(lines) and "(a dead end)" in lines[0] and all(t[1] < start[1] for t in landings),
          f"{lines[:2]} ropes {landings}")


def test_red_walled():
    print("== a red's Wall of Stone across the only way to the gate: out of their sight meanwhile, not standing ==")
    # live 2026-10-30 23:43:31.19-36.23 (hunt-20261030-230618-058b, Maus 3's east wing): Silent Assassin's Wall of Stone
    # at (5254, 652-654) cut the corridor west; "no route from (5258, 654); looking again (1 of 6)" ... "(6 of 6)" in
    # 4.7 s standing 1-3 tiles from three casters, dead (sim/fight2343.py). Here they stand (only the flight is under test)
    import los
    from agent_link import Abort
    w = red_world(start=(5258, 654))
    loop, clock, store, patched = red_loop(w)
    w.add_wall([(5254, 652), (5254, 653), (5254, 654)], life_s=6.0)
    reds = [w.add_red(*xy, name=n, spec={"hands": [[0, 0, 1]]}) for n, xy in
            (("S p a c e B a r", (5257, 653)), ("Silent Assassin", (5256, 653)), ("Vowxin Retp", (5261, 653)))]
    for r in reds:
        r.next_step = 1e9
    world_tick, hidden = clock.on_advance, []

    def watch(now):
        world_tick(now)
        pl = w.player
        if not hidden and not pl.ghost and not any(
                w.sight.point_blocked((r.x, r.y, r.z + los.EYE), (pl.x, pl.y, pl.z + los.EYE)) is None for r in reds):
            hidden.append((w.t, pl.pos))
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            try:
                loop.leave_by_gate("urgent")
            except Abort:
                pass
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = out.getvalue().splitlines()
    cut = [ln for ln in lines if "no route from" in ln]
    check("no route: the wall named as what cuts the way, no count of looks against the flight",
          bool(cut) and "a wall of stone at (5254, " in cut[0] and not any(" of 6)" in ln for ln in cut), str(cut[:2]))
    check("...out of their sight meanwhile (5 steps, a potion on the way), there within 3.5 s, not standing in their "
          "spells", bool(hidden) and hidden[0][0] <= 3.5 and any("out of their sight meanwhile" in ln for ln in cut),
          f"hidden {hidden[:1]} deaths {w.metrics['deaths']}")


def test_rope_ranged():
    print("== a caster red on us at the east wing's mouth: the rope anyway, along the way to the gate ==")
    # live 2026-10-22 22:03: Flat Lander (nothing in his hands, Energy Bolts every ~2.2 s) on Logan at the wing's mouth;
    # no rope while a player hit us, dead in 10 s. User 2026-10-22: rope from casters and bows even while they hit us
    import nav
    w = red_world(start=(5239, 654))
    loop, clock, store, patched = red_loop(w)
    # 9 tiles west, in sight: his attack line, then bolts (his live empty hands; this test's caster casts from there)
    red = w.add_red(5230, 651, name="Flat Lander", spec={"open_r": 12, "cast_from_r": 12, "hands": [[0, 0, 1]]})
    red.next_step = 1e9
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(2.0)
            st = loop.state()
            calm, ranged = loop.player_calm(st), loop.ranged_fight(st)
            before = len(loop.mover.plan(st, nav.within((5204, 702), 0), mobiles=False)[0])
            loop.pk_flight = True
            jumped = loop.rope_jump((5204, 702), loop.hostile_spots(loop.state()))
            after = len(loop.mover.plan(loop.state(), nav.within((5204, 702), 0), mobiles=False)[0])
    finally:
        store.close()
        simclock.uninstall(patched)
    check("a player on us, but a caster: the rope went, landing nearer the gate along the way (past him)",
          not calm and ranged and jumped and after < before and "cursor cancelled" not in out.getvalue(),
          f"calm {calm} ranged {ranged} jumped {jumped} route {before} -> {after}")


def test_rope_cancel_attacked():
    print("== a player turns on us between the rope's cursor and our target: the cursor cancelled, no jump ==")
    # live 2026-10-21 10:35:05.99 "[Rope", 06.04 its cursor, 06.07 "Ticket Tongje is attacking you!", 06.54 our target
    # anyway; landed beside him (user: a rope only while no player is hitting us yet)
    w = red_world()
    loop, clock, store, patched = red_loop(w)
    red = w.add_red(5243, 704, spec={"open_r": 12})           # 22 tiles north, out of view, standing
    red.next_step = 1e9
    world_tick, moved = clock.on_advance, []

    def watch(now):
        world_tick(now)
        if w.pending and w.pending.get("kind") == "rope" and not moved:
            moved.append(w.t)
            w._teleport(red, (5243, 715, 0))                    # 11 tiles off in sight: its attack line next tick
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            loop.pk_flight = True
            start = w.player.pos
            jumped = loop.rope_jump((5247, 737))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("its attack line came while the cursor was up", bool(moved) and w.metrics.get("red_attacks") == 1)
    check("...no jump: the cursor cancelled, we stand to run on", not jumped and w.player.pos == start
          and not w.metrics.get("ropes") and "cursor cancelled" in out.getvalue(),
          f"jumped {jumped} {start} -> {w.player.pos}")


def test_rope_combat_cooldown():
    print("== a rope used while a player attacks us: its 2-minute combat cooldown known, a refusal read ==")
    # live 2026-10-22 20:00:48.0 a jump 6.2 s after "Druidx is attacking you!", then at 20:00:58.86 "[Rope" refused:
    # "You must wait another 1m 50s before you may use this again while in combat." (the flight stood for it)
    import loop_hunt
    w = red_world()
    loop, clock, store, patched = red_loop(w)
    red = w.add_red(5243, 715, spec={"open_r": 12})           # 11 tiles north in sight: its attack line, no spells
    red.next_step = 1e9
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        red.next_swing = 1e9
    clock.on_advance = watch
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(1.0)
            loop.state()
            first = loop.rope_jump((5247, 737))
            known = loop.rope_next - loop_hunt.time.monotonic()
            clock.advance(6.0)
            loop.rope_next = 0.0                               # as if it hadn't known: the server's refusal
            second = loop.rope_jump((5224, 737))
            read = loop.rope_next - loop_hunt.time.monotonic()
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the first jump landed and set the combat cooldown", first and known >= 110 and "in combat with a player"
          in out.getvalue(), f"landed {first} next in {known:.0f} s")
    check("...a second '[Rope' refused: its time left read from the server's line", not second and 100 <= read <= 115
          and "its combat cooldown" in out.getvalue(), f"second {second} next in {read:.0f} s")


def test_red_caster_sight():
    print("== a red's spell: range and sight checked when the cast ends; held out of sight, released in sight ==")
    # wiki Magery / ServUO Target.Invoke: the target is checked at targeting; a finished cast is held (precast)
    w = world_with([], start=SEEN_FROM)
    pl = w.player
    bolt = {"opener": {"eb": 1}, "mix": {"eb": 1}, "open_r": 12, "cast_from_r": 12, "summon_share": 0.0}
    red = w.add_red(*WALL_TO[:2], spec=bolt)
    red.next_step = 1e9                                    # it stands: only its casting is under test
    while not red.rs["cast"] and w.t < 5:
        w.run_until(w.t + 0.1)
    words_t = w.t
    w._teleport(pl, WALL_FROM)                             # behind the wall before its cast ends
    w.run_until(words_t + 4.0)
    held = red.rs["held"] is not None and pl.hits == pl.hits_max
    w._teleport(pl, SEEN_FROM)
    w.run_until(w.t + 0.5)
    check("cast out of sight: no damage, the spell held; back in sight: released and landed", held
          and pl.hits < pl.hits_max and red.rs["held"] is None, f"held {held} hits {pl.hits}")


def test_red_hamstring():
    print("== a red's Hamstring: stamina 0 and a walk's pace for 3 s, then the stamina back; immune 30 s after ==")
    w = world_with([], start=FLOOR)
    pl = w.player
    link, clock = link_for(w)
    hit = {"open_r": 2, "hands": [[5119, 1, 1]], "stealth_p": 0.0, "summon_share": 0.0,
           "melee": {"swing_s": [1.0, 1.0], "hit": 1.0, "damage": [1, 1],
                     "hamstring": {"s": 3.0, "immune_s": 30.0, "cd_s": [1, 1]}}}
    red = w.add_red(FLOOR[0] + 1, FLOOR[1], kit="melee", spec=hit)
    red.next_step = 1e9
    clock.advance(0.3)
    hs = (w.hamstrung_until > w.t, pl.stam)
    red.next_swing = 1e9                                   # no more hits: only our steps from here
    clock.advance(0.5)
    seq = iter(range(1, 50))
    link.send(actions.walk(4, run=True, seq=next(seq)))   # a turn south, a step, then one 0.2 s and one 0.4 s later
    link.send(actions.walk(4, run=True, seq=next(seq)))
    at1 = pl.pos[:2]
    clock.advance(0.2)
    link.send(actions.walk(4, run=True, seq=next(seq)))
    fast = pl.pos[:2]
    clock.advance(0.4)
    link.send(actions.walk(4, run=True, seq=next(seq)))
    slow = pl.pos[:2]
    clock.advance(3.0)
    check("hit and hamstrung: stamina 0; a step 0.2 s after the last refused, one 0.4+ s after taken",
          hs == (True, 0) and at1 != FLOOR and fast == at1 and slow != at1, f"{hs} {at1} {fast} {slow}")
    check("...3 s later the stamina it had, and immune: the next hit hamstrings no one",
          pl.stam == pl.stam_max and not w.hamstring_player(3.0, 30.0), f"stam {pl.stam}")


def test_red_breaks_recall():
    print("== a red's hit on us mid-recall: the cast disturbed (500641), the recast refused until it recovers ==")
    # docs/research/SPELL_INTERRUPTS.md: every player hit broke the cast (3 of 3, Bastet); recovery max(0.2, 1-sqrt(e/T))
    w = world_with([], start=FLOOR)
    link, clock = link_for(w)
    w.recall_at, w.recall_start_t = (w.t + 1.9, w.sc["recall"]["rows"][0]), w.t
    clock.advance(0.3)
    red = w.add_red(FLOOR[0] + 1, FLOOR[1], kit="melee",
                    spec={"open_r": 2, "stealth_p": 0.0, "melee": {"swing_s": [9, 9], "hit": 1.0, "damage": [5, 5]}})
    red.next_step = 1e9
    clock.advance(0.2)
    link.state()
    disturbed = w.recall_at is None and any(e.get("cliloc") == 500641 for e in link.events)
    check("the recall disturbed, no arrival, a recovery ahead", disturbed and w.cast_recover_until > w.t
          and w.player.pos[:2] == FLOOR, f"{disturbed} recover {w.cast_recover_until - w.t:.2f} s")


def test_red_follows_teleporter():
    print("== a red on us when we take a teleporter follows us through it; one arriving by a gold gate reaches Maus 3 ==")
    # live 2026-10-22 18:53:14 Botan 3 s behind Logan through (5554, 700); the crimson gate is exit-only, so reds walk in
    w = world_with([], start=(5554, 701))
    pl = w.player
    pl.z = w.stand_z(5554, 701, 20)                        # on the platform the teleporter stands on (the map's z)
    link, clock = link_for(w)
    red = w.add_red(5564, 702, kit="melee", spec={"stealth_p": 0.0, "open_r": 1, "jump": {}})
    clock.advance(0.5)
    seq = iter(range(1, 50))
    for d in (0, 0):                                       # north onto the teleporter tile (5554, 700), as Logan went
        link.send(actions.walk(d, run=True, seq=next(seq)))
        clock.advance(0.25)
    through = w.reds.level(pl.pos) == "l2"
    clock.advance(8.0)
    check("we through to the second level, the red after us", through and w.reds.level(red.pos) == "l2",
          f"us {pl.pos} red {red.pos}")
    sc = load()
    sc["reds"] = {**sc["reds"], "enabled": True, "arrive_per_h": 0.0}
    sc["player"]["start"] = sc["recall"]["rows"][0]["at"]          # home: no one to hunt
    w2 = World(sc, seed=1)
    for m in list(w2.reds.mobs()):
        w2.reds._gone(m)
    w2.reds._group((5626, 689, 0), stay=600.0)
    w2.run_until(240.0)
    on3 = [m for m in w2.reds.mobs() if w2.reds.level(m.pos) == "maus3"]
    check("a group recalled in by a gold gate runs the teleporters down to Maus 3", len(on3) == len(w2.reds.mobs()) > 0,
          str([(m.name, m.pos) for m in w2.reds.mobs()]))


OSS_L2 = (5648, 1340, -40)       # the Ossuary's level 2, live 2026-12-14 19:21:03: Logan's tile at the reds' first sight


def ossuary_l2_world(start=OSS_L2, seed=1, reds=False):
    from sim.scenario import select_level
    sc = load("ossuary")
    select_level(sc, "2")
    sc["spawns"] = []
    sc["reds"] = {**sc["reds"], "enabled": reds, "arrive_per_h": 0.0}
    sc["player"]["start"] = list(start)
    return World(sc, seed=seed)


def test_ossuary_reds():
    print("== the Ossuary's reds: its levels, level 2's fight level and landing, its mages (Paralyze openers, the dump); "
          "a red on level 2 tracks us; a group recalled in by level 1's gold gates runs down to level 2 ==")
    # docs/NOTES.md "The Ossuary: dead to three reds on level 2": Baltic Playboy came from (5642, 1322), 18 tiles N
    from sim.scenario import select_level
    w = ossuary_l2_world()
    cfg, mage = w.reds.cfg, w.reds.cfg.get("kits", {}).get("mage", {})
    red = w.add_red(5642, 1322, name="Baltic Playboy", spec={"summon_share": 0.0, "jump": {}})
    d0 = sim_cheb(red.pos, w.player.pos)
    w.run_until(w.t + 6.0)
    check("level 2: the reds' fight level l2, landing (5689, 1248); the mage kit with Paralyze openers and its dump; "
          "the red from 18 tiles closes in", cfg.get("hunt_level") == "l2" and cfg.get("entry") == [5689, 1248, 0]
          and mage.get("opener", {}).get("para") == 2 and mage["spells"]["para"].get("dump_s") == [3.9, 6.0]
          and mage["spells"]["para"].get("paralyze_s") == 10 and sim_cheb(red.pos, w.player.pos) <= d0 - 10,
          f"{cfg.get('hunt_level')} {cfg.get('entry')} {mage.get('opener')} d {d0} -> {sim_cheb(red.pos, w.player.pos)}")
    sc = load("ossuary")
    select_level(sc, "2")
    sc["reds"] = {**sc["reds"], "enabled": True, "arrive_per_h": 0.0}
    sc["player"]["start"] = sc["recall"]["rows"][0]["at"]          # home: no one to hunt
    w2 = World(sc, seed=1)
    for m in list(w2.reds.mobs()):
        w2.reds._gone(m)
    w2.reds._group((5926, 1326, 0), stay=600.0)
    w2.run_until(240.0)
    on2 = [m for m in w2.reds.mobs() if w2.reds.level(m.pos) == "l2"]
    check("a group recalled in by level 1's gold gate runs the teleporter down to level 2",
          len(on2) == len(w2.reds.mobs()) > 0, str([(m.name, m.pos) for m in w2.reds.mobs()]))


def test_red_paralyze_dump():
    print("== a red's Paralyze: the buff with its end (the runner's Mover.held waits it out, as live); the group's ready "
          "spells held and let go together at the dump, the Paralyze broken by the first ==")
    # live 2026-12-14 19:21:08.37 'You cannot move!' (Baltic Playboy's An Ex Por); Vas Ort Flam / Corp Por said 09.50-12.61,
    # all five landed 14.38-15.06 (docs/NOTES.md "The Ossuary: dead to three reds on level 2")
    w = ossuary_l2_world()
    pl = w.player
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():                                      # out of it: only the reds' casting is under test
        w._place(p, (5620, 1353, -40), d=0)
        p.mode, p.next_step = "stay", 1e9
    hits = []
    orig = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if victim is pl and by is not None:
            hits.append((round(w.t, 2), by.name))
        return orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    base = {"summon_share": 0.0, "jump": {}, "open_r": 12, "cast_from_r": 12, "mix": {"eb": 1}}
    a = w.add_red(OSS_L2[0] - 5, OSS_L2[1], name="Baltic Playboy", spec={**base, "opener": {"para": 1}})
    b = w.add_red(OSS_L2[0] + 5, OSS_L2[1], name="HawkerDaemon", spec={**base, "opener": {"eb": 1}})
    a.next_step = b.next_step = 1e9                         # they stand: only their casting is under test
    a.spec["spells"]["para"] = {**a.spec["spells"]["para"], "resist": 0.0}
    held, para_t = False, None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            while w.t < 20 and not hits:
                clock.advance(0.1)
                if para_t is None and w.paralyzed_until > w.t:
                    para_t = w.t
                    held = loop.mover.held(loop.link.state())
            clock.advance(1.0)
    finally:
        store.close()
        simclock.uninstall(patched)
    dump = w.reds.dump_t
    check("paralyzed: Mover.held reads the buff's end; no damage until the dump (3.9-6.0 s in), then both spells land "
          "within 0.5 s and the Paralyze is broken",
          para_t is not None and held and dump is not None and 3.9 <= dump - para_t <= 6.0 and len(hits) >= 2
          and hits[0][0] >= dump - 0.05 and hits[1][0] - hits[0][0] <= 0.5
          and {h[1] for h in hits[:2]} == {"Baltic Playboy", "HawkerDaemon"} and w.paralyzed_until == 0.0,
          f"para {para_t} held {held} dump {dump} hits {hits[:3]}")


def test_red_rope_quiet():
    print("== the Ossuary 3 flight of 2026-12-16 08:57 (sim/fight0857.py): no rope lands where an idle monster of the "
          "layout sees it within its aggro range; through the gate ==")
    # review hunt-20261216-084456-552f finding 3: the off-route rope landed 2 off an idle fiery leaper; before the rule,
    # seed 1's first rope landed at (5619, 1095), 9 off the idle ossuarian pyromancer at (5623, 1086), which woke on him
    import aggro
    import los
    from sim import fight0857 as f
    r = f.one(1)
    sc = load("ossuary")
    w = World(sc, seed=1)
    lands = [tuple(int(v) for v in s.split(")")[0].strip("(").split(", ")) for s in r["ropes"]]
    seen = []
    for x, y in lands:
        eye = (x, y, w.stand_z(x, y, 0) + los.EYE)
        for key, (mx, my, mz), _frac, on in f.LIVE:
            if not on and sim_cheb((mx, my), (x, y)) <= aggro.aggro_range(key) \
                    and w.sight.point_blocked((mx, my, mz + los.EYE), eye) is None:
                seen.append(((x, y), key))
    check("every landing out of the idle monsters' sight within their range; through the gate alive",
          lands and not seen and r["gate"] and not r["dead"], f"{lands} seen {seen} gate {r['gate']} dead {r['dead']}")


def test_pouch_breaks_paralyze():
    print("== a Paralyze on us with live trapped pouches in the pack: the runner sets one off a reaction later, its hit "
          "breaks the hold, the loot bag's last; without a pouch it waits the Paralyze out ==")
    # knowledge #1260: "Opening a trapped (red) pouch deals 1 HP damage, which interrupts and removes the Paralyze
    # effect"; live 2026-12-14 19:21:08.37-14.38 Logan held 6.0 s by Baltic Playboy's An Ex Por (fight1921.py)
    import loop_hunt
    from sim import world as simworld
    out = {}
    for n in (2, 0, -1):                                     # -1: no loot bag either
        old, simworld.POUCHES = simworld.POUCHES, max(n, 0)
        try:
            w = ossuary_l2_world()
        finally:
            simworld.POUCHES = old
        if n < 0:
            del w.items[simworld.LOOT_BAG]
        loop, clock, store, patched = hurt_loop(w, 100)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                w.paralyze_player(10.0)
                t0 = w.t
                while w.t - t0 < 3.0 and w.paralyzed_until > w.t:
                    clock.advance(0.1)
                    loop.state()
        finally:
            store.close()
            simclock.uninstall(patched)
        live = sum(1 for it in w.items.values() if it.get("kind") == "pouch" and it.get("hue") == 38)
        bag = (w.items.get(simworld.LOOT_BAG) or {}).get("hue")
        out[n] = (round(w.t - t0, 1), w.paralyzed_until > w.t, live, w.player.hits, bag,
                  [ln for ln in buf.getvalue().splitlines() if "paralyzed:" in ln])
    took, held, live, hits, bag, lines = out[2]
    check("two pouches and the loot bag: the Paralyze broken within 1.5 s by one of the two, 1 hit, the loot bag still "
          "live; 'set off the trapped pouch'", not held and took <= 1.5 and live == 2 and hits == 99 and bag == 38
          and any("set off the trapped pouch" in ln for ln in lines), str(out[2]))
    check("...the loot bag alone: it is set off, the Paralyze broken", not out[0][1] and out[0][4] == 0, str(out[0]))
    check("...none: still held 3 s in, 'no live trapped pouch' said once", out[-1][1] and len(out[-1][5]) == 1
          and "no live trapped pouch" in out[-1][5][0], str(out[-1]))


def test_gold_banked():
    print("== gold banked: what we carried at our last landing home; a death loses only what came after ==")
    w = world_with([], start=FLOOR)
    w.metrics["gold_looted"] = 5000
    w._land(w.sc["recall"]["rows"][0])
    w.metrics["gold_looted"] += 3000
    w._land(w.sc["recall"]["rows"][1])                     # back in: nothing banked by that
    check("5000 banked at home, the 3000 since not", w.metrics["gold_banked"] == 5000, str(w.metrics["gold_banked"]))



def test_loot_items():
    print("== loot items on the corpses: named as the client shows them, looted, learnt by the crawl's model at their "
          "price, banked at home ==")
    import json
    import crawl
    from sim import world as simworld
    w = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=7)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    w.sc["loot"] = {"levels": {"3": {"big": [{"name": "research materials", "graphic": 0x5F72, "hue": 0, "gp": 25000,
                                              "p": 1.0, "amount": 1}], "pool": [],
                                     "types": {"shade wolf": {"items": [
                                         {"name": "citrine", "graphic": 0x0F15, "hue": 0, "gp": 20, "p": 1.0,
                                          "amount": 5},
                                         {"name": None, "graphic": 0x0EF3, "hue": 1, "gp": 1149, "p": 1.0,
                                          "amount": 1}]}}}}}
    loop, clock, store, patched = hurt_loop(w, 100)
    loop.prices = {"loot:citrine": {"price_gp": 20}, "loot:research materials": {"price_gp": 25000},
                   "loot:arcane scroll": {"price_gp": 1149}}
    loop.crawl = crawl.Crawl(loop, crawl.Model())                  # no floor: the model alone
    off, value_items = {}, crawl.VALUE_ITEMS
    crawl.VALUE_ITEMS = True
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            w.die(m, None)
            corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == m.serial)
            gold = sum(it["amount"] for it in w.items.values() if it.get("container") == corpse
                       and it.get("kind") == "gold")
            clock.advance(0.5)
            c = {"mob": m.serial, "name": "a shade wolf", "x": m.x, "y": m.y, "t": tamer.time.monotonic(),
                 "corpse": corpse}
            loop.corpses.append(c)
            loop.loot(c)
            looted = w.metrics["items_looted_gp"]
            w._land(w.sc["recall"]["rows"][0])
        ev = [json.loads(d) for (d,) in store.con.execute("SELECT data FROM job_events WHERE kind='loot'")]
        old = simworld.LOOT_ITEMS
        simworld.LOOT_ITEMS = False
        try:
            w2 = world_with([{"key": "shade wolf", "at": [5266, 649, 0]}], seed=7)
            w2.sc["loot"] = w.sc["loot"]
            m2 = next(m for m in w2.mobs.values() if m.kind == "monster")
            w2.die(m2, None)
            off = [it for it in w2.items.values() if it.get("kind") == "loot"]
        finally:
            simworld.LOOT_ITEMS = old
    finally:
        crawl.VALUE_ITEMS = value_items
        store.close()
        simclock.uninstall(patched)
    check("the three items taken (an arcane scroll by its hue): 100 + 25,000 + 1,149 gp looted, then banked at home",
          looted == 26249 and w.metrics["items_banked_gp"] == 26249, (looted, w.metrics["items_banked_gp"]))
    check("the loot event names the items as the client showed them (the 0xFF 0x15 names)",
          ev and {it.get("name") for it in ev[-1]["items"]} >= {"citrine", "research materials"}, ev[-1:])
    check("VALUE_ITEMS: the model learns the kill's gold, its citrines and scroll, the research materials pooled",
          loop.crawl.model.value["shade wolf"] == [gold + 100 + 1149] and loop.crawl.model.big_gp == 25000,
          (loop.crawl.model.value["shade wolf"], gold, loop.crawl.model.big_gp))
    check("LOOT_ITEMS off: gold alone on the corpse", off == [], off)


def test_xp_farm():
    print("== --xp-farm: kills and corpses looted for items, no gold lifted; the heal potions' leave only with a top-up ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()):
        r = simrun.run_once(1, ["--xp-farm"], minutes=8)
    check("XP farming: killed and looted corpses, no gold taken (user 2026-12-12: 'skipped entirely')",
          r["outcome"] in ("done", "aborted") and r["kills"] >= 1 and r["gold_looted"] == 0,
          f"{r['outcome']} {r['error']} kills {r['kills']} gold {r['gold_looted']}")
    out = {}
    for extra in (("--xp-farm",), ()):
        w = world_with([], seed=3)
        loop, clock, store, patched = hurt_loop(w, 100, extra)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                pots = next(s for s, it in w.items.items() if it.get("kind") == "heal_potion")
                w._consume(pots, w.items[pots]["amount"] - 5)
                clock.advance(0.5)
                out[extra] = loop.leave_reason(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("5 heal potions left: XP farming leaves ('heal potions 5 left, under 8'), the gold run doesn't (no top-up)",
          out[("--xp-farm",)] is not None and "heal potions 5 left" in out[("--xp-farm",)][0]
          and out[("--xp-farm",)][1] == "return" and out[()] is None, str(out))


def test_until_amulet():
    print("== --until-amulet: the server's winter-amulet line over our head ends the run at home; a player's doesn't ==")
    import loop_hunt
    from sim import packets as P
    line = loop_hunt.AMULET_TEXT + "! It has been placed in your backpack."     # live 2026-12-12 17:54:29
    out = {}
    for extra, who in ((("--until-amulet",), "player"), (("--until-amulet",), "us"), ((), "us")):
        w = world_with([], seed=7)
        loop, clock, store, patched = hurt_loop(w, 100, extra)
        done, buf = None, io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                if who == "us":
                    w.send(P.says(w.player.serial, "Logan Wolf", line))
                else:
                    w.send(P.says(0x00012345, "Some Player", line))
                clock.advance(0.5)
                loop.scan_events(loop.state())
                start = clock.monotonic()
                while clock.monotonic() - start < 600:
                    clock.advance(0.5)
                    if loop.tick():
                        done = True
                        break
                    if not loop.finished() and clock.monotonic() - start > 5:
                        done = False
                        break
                kinds = [r[0] for r in store.con.execute("SELECT kind FROM junctures").fetchall()]
        finally:
            store.close()
            simclock.uninstall(patched)
        out[(extra, who)] = (done, "LEAVING by the moongate: done: a winter amulet dropped" in buf.getvalue(),
                             "amulet" in kinds)
    check("ours with the flag: out by the moongate ('done: a winter amulet dropped'), the run over, an amulet juncture",
          out[(("--until-amulet",), "us")] == (True, True, True), str(out))
    check("a player saying it: no wind-down; ours without the flag: the juncture, the hunt goes on",
          out[(("--until-amulet",), "player")] == (False, False, False) and out[((), "us")] == (False, False, True),
          str(out))
    # the proxy's backlog: the line of an earlier run, stamped before this run started (live 20:59:08 e960)
    w = world_with([], seed=7)
    loop, clock, store, patched = hurt_loop(w, 100, ("--until-amulet",))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop.link.events.append({"ev": "speech_heard", "serial": f"0x{w.player.serial:08X}", "text": line})
            loop.link.event_t.append(loop.run_t0 - 600)
            loop.ev_upto = 0
            loop.scan_events(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("an earlier run's amulet line in the proxy's backlog: no wind-down", not loop.finished()
          and "winding down" not in buf.getvalue(), buf.getvalue()[-300:])


def test_until_amulet_held():
    print("== --until-amulet with the dungeon's amulet held (one per dungeon, user 2026-12-13): not in from home, out "
          "and home from inside; another dungeon's amulet or an unclicked one doesn't count ==")
    import loop_hunt
    from sim import packets as P
    bag, amulet = 0x40ABCDE0, 0x40ABCDEF

    def holding(name, in_bag=False):
        """setup(world): an amulet named `name` in the pack (in a bag in it with `in_bag`); None: unclicked."""
        def setup(w):
            if in_bag:
                w.send(P.contained(bag, 0x0E76, 1, w.backpack))
            w.send(P.contained(amulet, 0x1891, 1, bag if in_bag else w.backpack))
            if name is not None:
                w.send(P.name(amulet, name))
        return setup

    found = {}
    for name, in_bag in (("mausoleum winter amulet", True), ("tidal tomb winter amulet", False), (None, False)):
        w = world_with([], seed=7)
        loop, clock, store, patched = hurt_loop(w, 100, ("--until-amulet",))
        try:
            holding(name, in_bag)(w)
            clock.advance(0.5)
            found[name] = loop.held_amulet(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("on Maus 3: the mausoleum's in a bag is held; Tidal Tomb's and an unclicked one aren't",
          found == {"mausoleum winter amulet": "mausoleum winter amulet", "tidal tomb winter amulet": None, None: None},
          str(found))
    code, out, w, js, evs = main_in_sim((*SIM_HOME, 0), extra=("--until-amulet",),
                                        setup=holding("mausoleum winter amulet"))
    check("from home with the mausoleum's: refused, not recalled in",
          code != 0 and "ABORTED: --until-amulet: the mausoleum winter amulet is ours already" in out
          and sim_cheb(w.player.pos, SIM_HOME) <= 5, f"exit {code} at {w.player.pos}: {out[-300:]}")
    code, out, w, js, evs = main_in_sim((5216, 669, 25), extra=("--until-amulet",),
                                        setup=holding("mausoleum winter amulet"))
    check("inside Maus 3 with it: out with the pets and home, exit 0",
          code in (0, None) and "--until-amulet: the mausoleum winter amulet is ours already: out with the pets" in out
          and "LEAVING by the moongate: done" in out and sim_cheb(w.player.pos, SIM_HOME) <= 5
          and all(not p.ghost for p in w.pets()), f"exit {code} at {w.player.pos}: {out[-400:]}")


def test_rest_hurt_pet():
    print("== out of vet supplies, the rest waits for a hurt pet instead of going back in ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    sc = load()
    sc["player"]["start"] = sc["recall"]["rows"][0]["at"]           # home
    sc["loadout"]["items"] = [it for it in sc["loadout"]["items"] if it.get("kind") != "vet"]
    w = World(sc, seed=1)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = int(gb.hits_max * 0.15)                                # below --pet-leave-at 0.20
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, ["--rest-timeout", "300"], 10)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            t0 = clock.elapsed
            rested = loop.rest()
            took = clock.elapsed - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no supplies, the gravebug at 15%: not rested until --rest-timeout (it regenerates meanwhile)",
          not rested and took >= 300 and gb.hits > gb.hits_max * 0.15, f"{rested} {took:.0f} s {gb.hits}/{gb.hits_max}")


def test_after_trip_stop_at_home_waits():
    print("== `ctl stop --after-trip` ends the pk wait and the rest at home at once ==")
    # live 2026-11-01 10:41 (hunt-20261101-103630-fadc, Cavernam 2): home after a red player, `stop --after-trip`
    # sat out the whole 596 s pk wait (wait_pk never looked at the request)
    import tempfile
    import time
    import loop_hunt
    import memory
    import task_wrap
    from sim import run as simrun
    sc = load()
    sc["player"]["start"] = sc["recall"]["rows"][0]["at"]           # home
    w = World(sc, seed=1)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, [], 10) + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    old = os.environ.get("UO_TASK_ID")
    os.environ["UO_TASK_ID"] = tid = "hunt-test-finish"
    took = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            task_wrap.meta_set(store, task_wrap.finish_key(tid), "{}")
            loop.pk_left_t = time.monotonic()
            t0 = clock.elapsed
            loop.wait_pk()
            took["wait_pk"] = clock.elapsed - t0
            w.hurt(w.player, w.player.hits_max // 2, None)            # below --rest-to: the rest would wait
            clock.advance(1.0)
            t0 = clock.elapsed
            rested = loop.rest()
            took["rest"] = clock.elapsed - t0
    finally:
        store.close()
        simclock.uninstall(patched)
        if old is None:
            os.environ.pop("UO_TASK_ID", None)
        else:
            os.environ["UO_TASK_ID"] = old
    check("the pk wait (--pk-wait) ends within FINISH_CHECK_S of the request", took["wait_pk"] <= 5, took)
    check("the rest at half hits ends at once too (the run is over)", rested and took["rest"] <= 5, took)


def _log_hurts(w):
    """Wrap w.hurt to record (time, victim, kind, hits lost)."""
    log, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", song_pets=True, **kw):
        before = victim.hits
        orig(victim, amount, by, kind, song_pets, **kw)
        log.append((round(w.t, 2), victim, kind, before - victim.hits))
    w.hurt = hurt
    return log


def _log_overhead(w):
    log, orig = [], w._overhead

    def overhead(m, text, kind=0):
        log.append((round(w.t, 2), m.serial, text))
        orig(m, text, kind)
    w._overhead = overhead
    return log


def _tile_at(w, d):
    """A floor tile whose nearest of us is exactly `d` tiles off, Logan in its sight."""
    pl = w.player
    for dy in range(-d - 2, d + 3):
        for dx in range(-d - 2, d + 3):
            x, y = pl.x + dx, pl.y + dy
            z = w.stand_z(x, y, pl.z)
            if abs(z - pl.z) > 5 or not any(w.walk.can_walk(x, y, z, k) for k in range(8)):
                continue
            near = min(max(abs(o.x - x), abs(o.y - y)) for o in w.team())
            probe = Mob(0, "monster", "probe", "probe", 400, x, y, z)
            if near == d and w.can_see(probe, pl):
                return (x, y, z)
    return None


def test_audit_mechanics():
    print("== the monster mechanics measured on 2026-10-15's captures (docs/SIM.md 'Monster mechanics audit') ==")
    # aggro range 10: one of us seen at 11 tiles for 6 s wakes nothing; at 9 it wakes 1.5-3 s later
    woke = {}
    for d in (11, 9):
        w = world_with([{"key": "shade wolf", "at": [5203, 717, 0]}], seed=11, start=(5207, 726))   # an open room
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        spot = _tile_at(w, d)
        if spot is None:
            woke[d] = "no tile"
            continue
        m.x, m.y, m.z = spot
        m.home = spot
        link, clock = link_for(w)
        when = None
        for _ in range(60):
            clock.advance(0.1)
            if when is None and m.target is not None:
                when = clock.elapsed
        woke[d] = when
    check("aggro 10: seen at 11 tiles, no wake in 6 s; at 9, war 1.5-3 s after (+ the 0.5 s think; live n=211)",
          woke.get(11) is None and isinstance(woke.get(9), float) and 1.4 <= woke[9] <= 4.1, str(woke))
    # the victims: a monster's spell, feed and melee numbers are the reference pet's (each pet's own share:
    # test_pet_builds); Logan x1.6 on spells, x1.2 on a feed tick (his melee: test_armor)
    w = world_with([])
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    check("a monster's hit: Logan x1.2 on a feed tick and x1.6 on spells; on a pet the measured number (its share in hurt)",
          (w._taken_x(w.player, "feed"), w._taken_x(w.player, "spell"), w._taken_x(gb, "melee"),
           w._taken_x(af, "melee"), w._taken_x(af, "spell")) == (1.2, 1.6, 1.0, 1.0, 1.0))
    # apparition: a blink every ~8 s though its target stands beside it, onto the target's tile, the area hit
    # only at the landing; the song cuts Logan's share, not the pets'. The 10-15 loadout: the live 37 against 37 was
    # measured with it, and its gravebug is the reference pet (the current scan's tabs move its share)
    w = world_with([{"key": "apparition", "at": [5268, 649, 0]}], seed=12, bestiary="Phoenix/Gravebug 2026-10-15")
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    m.hits = m.hits_max = 10 ** 7
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    w.songs["discord"] = 1e9
    hurts, said = _log_hurts(w), _log_overhead(w)
    link, clock = link_for(w)
    phases, landings = [], []
    hidden = False
    for _ in range(200):
        clock.advance(0.1)
        if m.hidden_until and not hidden:
            phases.append(round(w.t, 2))
        if hidden and not m.hidden_until:
            landings.append((round(w.t, 2), (m.x, m.y) == (gb.x, gb.y)))
        hidden = bool(m.hidden_until)
    bursts = [h for h in hurts if h[2] == "burst"]
    gaps = [round(b - a, 2) for a, b in zip(phases, phases[1:])]
    on_landing = all(any(abs(b[0] - t) < 0.05 for t, _ in landings) for b in bursts)
    pet_burst = {p.name: [h[3] for h in bursts if h[1] is p] for p in w.pets()}
    pl_burst = [h[3] for h in bursts if h[1].kind == "player"]
    check("apparition: '*phases*' 0.6-2.5 s in, then every 7.8-8.7 s beside its target, back on its tile 1.1-1.7 s "
          "later with the area hit there only (live n=48/56)",
          phases and 0.6 <= phases[0] <= 2.7 and len(gaps) >= 1 and all(7.8 <= g <= 8.7 for g in gaps)
          and landings and all(ok for _, ok in landings) and bursts and on_landing
          and sum(1 for t, _, x in said if x == "*phases*") == len(phases),
          f"phases {phases} landings {landings} bursts {[(b[0], b[1].name, b[3]) for b in bursts]}")
    from sim import pets
    ctx = w._pet_ctx(gb, m)
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    more = (1 - pets.dr(af.spec, w._pet_ctx(af, m))) / (1 - pets.dr(gb.spec, ctx, True))
    check("...the gravebug's share 36-38 (the reference pet's numbers) under the Song of Discordance too, the phoenix's x "
          "its resistance over the gravebug's (live 37 against 37: docs/SIM.md 'Pets, teams and perks'), Logan's 55-60 "
          "cut by it", pet_burst["GraveRobber"] and all(36 <= n <= 38 for n in pet_burst["GraveRobber"])
          and pet_burst["AlaFlambe"] and all(36 * more - 1 <= n <= 38 * more + 1 for n in pet_burst["AlaFlambe"])
          and pl_burst and all(44 <= n <= 50 for n in pl_burst), f"pets {pet_burst} x{more:.3f} Logan {pl_burst}")
    # banshee: a hit with the ability ready dematerializes it, back 3-12 tiles off 1.4-1.6 s later; 7.5 s cooldown
    w = world_with([{"key": "banshee", "at": [5266, 652, 0]}], seed=13)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    m.hits = m.hits_max = 10 ** 7
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    said = _log_overhead(w)
    link, clock = link_for(w)
    clock.advance(0.2)
    at = m.pos
    w.hurt(m, 50, gb)
    gone = bool(m.hidden_until) and f"0x{m.serial:08X}" not in link.state()["world"]["mobiles"]
    back = None
    for _ in range(25):
        clock.advance(0.1)
        if back is None and not m.hidden_until:
            back = round(clock.elapsed - 0.2, 2)
    moved = max(abs(m.x - at[0]), abs(m.y - at[1]))
    w.hurt(m, 50, gb)
    again_soon = bool(m.hidden_until)
    clock.advance(6.5)
    w.hurt(m, 50, gb)
    again_later = bool(m.hidden_until)
    check("banshee: hit, '*dematerializes*' and gone; back 3-12 tiles off 1.4-1.6 s later; not again within 7.5 s "
          "(live n=63/61)",
          gone and back is not None and 1.3 <= back <= 1.7 and 3 <= moved <= 12 and not again_soon and again_later
          and any(x == "*dematerializes*" for _, _, x in said), f"gone {gone} back {back} moved {moved} "
          f"again soon {again_soon} later {again_later}")
    # vampire: '*attempts to feed*', 5.0-5.9 s later '*feeds*', then 4-5 ticks 0.5 s apart on its target
    w = world_with([{"key": "vampire", "at": [5268, 648, 0]}], seed=14)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.spec = {**m.spec, "specials": [{**sp, "chance": 1.0} for sp in m.spec["specials"]]}
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    m.hits = m.hits_max = 10 ** 7
    m.target, m.threat = gb.serial, {gb.serial: 1e9}
    hurts, said = _log_hurts(w), _log_overhead(w)
    link, clock = link_for(w)
    clock.advance(9.5)
    tried = next((t for t, s, x in said if x == "*attempts to feed*"), None)
    fed = next((t for t, s, x in said if x == "*feeds*"), None)
    ticks = [h for h in hurts if h[2] == "feed"]
    check("vampire: '*attempts to feed*', '*feeds*' 5.0-5.9 s later, 4-5 ticks 0.5 s apart on its target (live n=12)",
          tried is not None and fed is not None and 4.9 <= fed - tried <= 6.0 and 4 <= len(ticks) <= 5
          and all(h[1] is gb for h in ticks) and all(abs(b[0] - a[0] - 0.5) < 0.06 for a, b in zip(ticks, ticks[1:])),
          f"tried {tried} fed {fed} ticks {[(h[0], h[3]) for h in ticks]}")
    # a transfixed copy walks and swings at the monsters' pace; a second transfix takes the other pet
    w = world_with([{"key": "vampire countess", "at": [5266, 651, 0]}], seed=15)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    sp = next(s for s in m.spec["specials"] if s["kind"] == "transfix")
    w._transfix(w.pets()[0], sp, m)
    m.spec = {**m.spec, "specials": [{**sp, "chance": 1.0}]}
    m.target = w.pets()[0].serial
    link, clock = link_for(w)
    clock.advance(6.0)
    copies = [c for c in w.mobs.values() if c.key == "transfixed copy"]
    check("transfix: copies step every 0.4 s and swing every 3.38 s (live n=101/24); one up, the other pet is next",
          len(copies) == 2 and {c.spec["copy_of"] for c in copies} == {p.serial for p in w.pets()}
          and all(c.spec["step_s"] == 0.4 and c.spec["swing_s"] == 3.38 for c in copies),
          str([(c.name, c.spec["step_s"], c.spec["swing_s"]) for c in copies]))


def test_walk_in():
    print("== --enter-via: the pets on 'All Follow Me' the whole way in; a slow pet stops the walk until it comes ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 22:20:56: "All Guard Me" at the Maus Near 2 landing set the pets fighting there and Logan walked the
    # 75 steps to the first teleporter alone. A gravebug at a quarter of Logan's pace stands in for a pet held back.
    w = world_with([], start=(5626, 688))
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.spec = {**gb.spec, "step_s": 0.8}
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs"], 10)
                                             + ["--memory", db, "--seed", "1"])
    first = tuple(w.sc["runner"]["enter_via"][0])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    lag, err = [], None
    run_until = clock.on_advance

    def advance(now):
        run_until(now)
        lag.append(sim_cheb(gb.pos, w.player.pos))
    clock.on_advance = advance
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            g0 = w.metrics["guard_commands"]
            try:
                loop.walk_in([first])
            except Exception as e:  # noqa: BLE001
                err = e
    finally:
        clock.on_advance = run_until
        store.close()
        simclock.uninstall(patched)
    check("through the first teleporter, no abort", err is None and sim_cheb(w.player.pos, first) > 3,
          f"{err} at {w.player.pos}")
    check("...no 'All Guard Me' on the way", w.metrics["guard_commands"] == g0, str(w.metrics["guard_commands"] - g0))
    check("...both pets came through with us", all(sim_cheb(p.pos, w.player.pos) <= tamer.FOLLOW_R + 1 for p in w.pets()),
          str([(p.name, p.pos) for p in w.pets()]))
    check("...the slow one never more than a few tiles past the lag limit, the walk waiting for it",
          lag and max(lag) <= loop_hunt.WALK_IN_LAG_R + 3 and "waiting for the pets" in buf.getvalue(),
          f"max {max(lag) if lag else None}")


def test_walk_in_fetch_pet():
    print("== a pet fighting beyond a command's reach on the walk in: go within reach, 'All Follow Me', on through ==")
    # live 2026-10-24 18:26:46-18:27:50 (hunt-20261024-173530-0ca1): 'All Guard Me' on the first level sent GraveRobber
    # 17 tiles off to (5582, 684) after a reanimator apprentice, then a corpse eater; three 'All Follow Me' from
    # (5570, 701) didn't reach him, the walk aborted ("the pets aren't within 3 tiles of us after 20 s") and the escape
    # home left him there
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    from sim import world as simworld
    start, fight_at, first = (5570, 701), (5582, 684), (5554, 700)
    w = world_with([{"key": "corpse eater", "at": [fight_at[0], fight_at[1] - 1, 0]}], seed=7, start=start)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.spec = {**gb.spec, "leash": 30}        # live he fought on 18 from us; the simulator's leash (14) calls him back
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs"], 10)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    err, buf = None, io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())                 # both pets beside us: the roster
            gb.x, gb.y, gb.z = fight_at[0], fight_at[1], w.stand_z(*fight_at, 0)
            m.target, m.threat = gb.serial, {gb.serial: 1e9}
            gb.mode, gb.target = "guard", m.serial
            w._warm(m, True)
            w._warm(gb, True)
            clock.advance(1.0)
            try:
                loop.walk_in([first])
            except Exception as e:  # noqa: BLE001
                err = e
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("the setup: GraveRobber beyond a command's reach", sim_cheb(fight_at, start) > simworld.COMMAND_R, "")
    check("through the first teleporter with both pets, no abort", err is None and sim_cheb(w.player.pos, first) > 3
          and all(sim_cheb(p.pos, w.player.pos) <= tamer.FOLLOW_R + 1 for p in w.pets()),
          f"{err} at {w.player.pos}, pets {[(p.name, p.pos) for p in w.pets()]}")
    check("...after going back within reach of him", "beyond a command's reach" in out,
          " | ".join(ln for ln in out.splitlines() if "GraveRobber" in ln or "pets" in ln)[-600:])


def test_wait_pets_attacked():
    print("== waiting for lagging pets on the walk out: attacked meanwhile, the walk's fight, not standing in it ==")
    # simulator 2026-10-26 (tidal_tomb seed 3, the leave at time up): 'to the moongate: waiting for the pets' with both
    # 9 tiles off, an oozing noughtilus on Logan from 100 to dead in 18 s, no potion, until 'the pets aren't within 3
    # tiles after 20 s; going on'
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    x, y = TIDAL_L1
    w = tidal_world(TIDAL_L1, [{"key": "oozing noughtilus", "at": [x + 1, y - 1, -16]}])
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs"], 10)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    lowest, buf = [w.player.hits], io.StringIO()
    run_until = clock.on_advance

    def advance(now):
        run_until(now)
        lowest[0] = min(lowest[0], w.player.hits)
    try:
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())                 # both pets beside us: the roster
            for p in w.pets():                            # then 9 tiles off (up the corridor) and stuck there
                w._teleport(p, (x + 2, y - 9, -16))
                w._moved(p)
                p.spec = {**p.spec, "step_s": 1e9}
            m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
            w._warm(m, True)
            clock.advance(1.0)                            # the client sees the pets' new tiles
            apart = [sim_cheb(p.pos, w.player.pos) for p in w.pets()]
            clock.on_advance = advance
            loop.wait_pets("to the moongate", None, required=False)
    finally:
        clock.on_advance = run_until
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("the setup: both pets out of reach at the wait's start", all(d > tamer.FOLLOW_R for d in apart), str(apart))
    check("the wait ends in the walk's fight ('attacked on the way out'), Logan alive above 40",
          "attacked on the way out" in out and w.player.alive and not w.player.ghost and lowest[0] > 40,
          f"lowest {lowest[0]}; " + " | ".join(out.splitlines()[-8:])[-700:])


def test_tele_dash():
    print("== attacked on the walk-in within TELE_DASH_R of the teleporter: on and through it, no stand ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    # live 2026-10-20 22:57:15-31 (hunt-20261020-223926-1d18): attacked 13 steps from 5522,637 (route 12 from
    # (5513, 647)), the pets guarded and Logan stood dying until the user walked him through to Maus 3. Here
    # something unseen takes a hit point every 0.5 s down to 60, so a stand lasts ~20 s
    w = world_with([], seed=7, start=(5513, 647))
    tele, arrival = (5522, 637), (5199, 737)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs"], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    world_tick, last, err = clock.on_advance, [None], None

    def bleed(now):
        world_tick(now)
        if (last[0] is None or now - last[0] >= 0.5) and sim_cheb(w.player.pos, arrival) > 20:
            last[0] = now
            if w.player.hits > 60:
                w.hurt(w.player, 1, None, kind="bleed")
    clock.on_advance = bleed
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            g0 = w.metrics["guard_commands"]
            t0 = loop_hunt.time.monotonic()
            try:
                loop.walk_in([tele])
            except Exception as e:  # noqa: BLE001
                err = e
            took = loop_hunt.time.monotonic() - t0
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("through within seconds, on Maus 3 (not a stand while the pets guard)",
          err is None and took < 10 and sim_cheb(w.player.pos, arrival) <= 3, f"{err} in {took:.1f} s at {w.player.pos}")
    check("...no 'All Guard Me', 'through it now' logged, not 'attacked on the way in'",
          w.metrics["guard_commands"] == g0 and "steps from it; through it now" in out
          and "attacked on the way in" not in out, f"guards {w.metrics['guard_commands'] - g0}")
    check("...both pets came through with us", all(sim_cheb(p.pos, w.player.pos) <= tamer.FOLLOW_R + 1 for p in w.pets()),
          str([(p.name, p.pos) for p in w.pets()]))


def test_tele_dash_blocked():
    print("== the live 16:27 layout: attacked 13 steps from level 1's teleporter with a lowtide scavenger and a "
          "bottomfeeder in war mode by the way ahead: no dash, the pets guard ==")
    # live 2026-11-02 16:27:58-28:07 (hunt-20261102-142649-1bdb): "attacked 11 steps from it; through it now", into the
    # monsters by the teleporter, the bottomfeeder's grip, 74 -> 0 (docs/NOTES.md "Tidal Tomb: dead dashing for the
    # teleporter"). sim/fight1627.py replays it over seeds (the grip on: deaths 22 -> 5 of 24)
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    spawns = [("dungeon-nest crab", (6709, 1983, 14)), ("lowtide scavenger", (6709, 1979, 0)),
              ("bottomfeeder", (6714, 1980, 0)), ("pincer crab", (6710, 1980, 0))]
    w = tidal_world((6705, 1995), [{"key": k, "at": list(at)} for k, at in spawns], z=22, team="phoenix_incubus")
    pl = w.player
    for p in w.pets():
        p.x, p.y = 6705, 1996
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--vet-range", "5"], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    mobs, world_tick = [m for m in w.mobs.values() if m.kind == "monster"], clock.on_advance

    def wake(now):
        world_tick(now)
        for m in mobs:                          # live they woke on him 4-6 tiles off
            if m.alive and not m.warmode and sim_cheb(m.pos, pl.pos) <= 6:
                m.target, m.threat = pl.serial, {pl.serial: 50}
                w._warm(m, True)
    clock.on_advance = wake
    buf = io.StringIO()
    # the dash's own decision: since 2026-12-18 the pets lead first at the idle lowtide scavenger by the way within
    # TELE_DASH_R (loop_hunt.LEAD_TELE), and the attack comes 16 steps off, a guard with no dash decision to read
    was, loop_hunt.LEAD_TELE = loop_hunt.LEAD_TELE, False
    try:
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            try:
                loop.walk_in_legs([(6718, 1984)])
            except Exception:  # noqa: BLE001
                pass
    finally:
        loop_hunt.LEAD_TELE = was
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    first = next((ln for ln in out.splitlines() if "steps from it;" in ln), "")
    check("the first decision: 'no dash: the way there passes the ...', then 'attacked on the way in; the pets guard' "
          "(before: 'through it now')",
          "no dash: the way there passes the" in first and "attacked on the way in; the pets guard" in out, first)


def test_tele_occupied():
    print("== a bottomfeeder idle on level 1's teleporter (6718, 1984), Logan beside it below full stamina: the shove at "
          "full (a stamina potion), else the pets at it and the step again; never 'no teleport after 3 steps' ==")
    # live 2026-11-10 23:01:08.83 (hunt-20261110-224149-29c6): the step refused at 24/25 with a bottomfeeder on the tile,
    # "no teleport after 3 steps", the escape's two more tries of it while it gripped and fed on him, dead 23:01:23.6
    # (docs/NOTES.md "Tidal Tomb: dead at the teleporter down, gripped"); sim/fight2301.py replays it over seeds
    import tempfile
    import loop_hunt
    import memory
    from sim import pets as simpets
    from sim import run as simrun

    def run(potions):
        sc = load("tidal_tomb")
        simpets.select(sc, "phoenix_incubus", None)
        sc["spawns"] = [{"key": "bottomfeeder", "at": [6718, 1984, -24], "respawn_s": [9999, 9999]}]
        sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
        sc["player"]["start"] = [6719, 1983, -19]
        if not potions:
            sc["loadout"]["items"] = [it for it in sc["loadout"]["items"] if it.get("kind") != "refresh_potion"]
        w = World(sc, seed=1)
        pl = w.player
        pl.stam = pl.stam_max - 1
        w.stam_next = 1e18 if not potions else None     # no regen: only a fight frees the step
        for p in w.pets():
            p.x, p.y, p.z = 6718, 1983, -18
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--vet-range", "5"], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        buf, err = io.StringIO(), None
        try:
            with contextlib.redirect_stdout(buf):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                try:
                    loop.walk_in_legs([(6718, 1984)])
                except Exception as e:  # noqa: BLE001
                    err = e
        finally:
            store.close()
            simclock.uninstall(patched)
        return err, buf.getvalue(), pl.x > 6738, w

    err, out, through, w = run(True)
    check("a stamina potion and the step again: through it, a shove (before: 'no teleport after 3 steps')",
          err is None and through and "again at full (a shove)" in out and w.metrics["refresh_potions"] >= 1,
          f"{err} {[ln for ln in out.splitlines() if 'teleport' in ln][-3:]}")
    err, out, through, w = run(False)
    check("no potion, no regen: the pets at what's on it, then the step again, through it",
          err is None and through and "the pets at it, then the step again" in out
          and "the teleporter's tile (6718, 1984) is free" in out,
          f"{err} {[ln for ln in out.splitlines() if 'teleport' in ln][-3:]}")


def walk_in_red(start, place, tiles):
    """A --pets runner from `start` on the walk in, a red placed by `place(w)` (None until it places one) as the world
    ticks; walk_in(tiles). -> (exception or None, the runner's log, world, loop)."""
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = world_with([], seed=3, start=start)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        p.x, p.y = start[0] + d[0], start[1] + d[1]
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs"], 10)
                                             + ["--memory", db, "--seed", "1"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    world_tick, red, err = clock.on_advance, [], None

    def tick(now):
        world_tick(now)
        if not red and (r := place(w)) is not None:
            red.append(r)
    clock.on_advance = tick
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            try:
                loop.walk_in(tiles)
            except Exception as e:  # noqa: BLE001
                err = e
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    return err, buf.getvalue(), w, loop


def test_walk_in_red_first_level():
    print("== a red on the walk in's first level: the flight through a gold moongate, the recall home from Totem ==")
    # live 2026-10-22 18:52:33 (hunt-20261022-185159-c0c5): Botan in view at (5610, 677), 18 tiles from Logan at about
    # (5592, 688) on the first level; no check on the walk in, so it walked on (sim/fight1853.py, docs/NOTES.md)
    import loop_hunt
    err, out, w, _ = walk_in_red((5600, 689), lambda w: w.add_red(5610, 677, name="Botan") if w.t >= 1.0 else None,
                                 [tuple(t) for t in w_enter_via()])
    check("WalkInFled: through a gold moongate, home and alive",
          isinstance(err, loop_hunt.WalkInFled) and not w.player.ghost and w.player.pos[0] < 5000
          and "LEAVING the walk in by the gold moongate" in out, f"{err!r} at {w.player.pos}")
    # user 2026-12-15: a recall cast beside the gate gives the red 2.5 s to hit and interrupt it; the gate is instant
    gate_at = out.find("moongate to Totem: arrived")
    check("...through the gate to Totem, the recall only after it (no 2.5 s cast beside the gate)",
          gate_at >= 0 and "recall beside it instead" not in out and "recall try 1" in out[gate_at:]
          and "recall try" not in out[:gate_at],
          [ln for ln in out.splitlines() if "moongate" in ln or "recall" in ln][-6:])
    check("...no fight, guard or bard skill against him", "attacked on the way in" not in out
          and "area peace" not in out, "")


def test_walk_in_red_second_level():
    print("== a red through the first teleporter after us: on through the rest at flight pace, the leave gate next ==")
    # live 2026-10-22 18:53:14-48: Botan came through 5554,700 3 s after Logan, "Botan is attacking you!" at 18:53:17;
    # the pets guarded, Logan vetted and played Area Peace, dead at (5535, 713). Simulator before the fix: 12 of 12
    # dead (sim/fight1853.py level2)
    start = (5547, 696)
    err, out, w, loop = walk_in_red(start, lambda w: w.add_red(*start, name="Botan") if w.t >= 3.0 else None,
                                    [tuple(t) for t in w_enter_via()[1:]])
    check("through to Maus 3 alive, the leave gate's flight next (walk_in_red)",
          err is None and not w.player.ghost and sim_cheb(w.player.pos, (5199, 737)) <= 3
          and loop.walk_in_red is not None and "on through the teleporters at flight pace" in out,
          f"{err!r} at {w.player.pos}, walk_in_red {loop.walk_in_red!r}")
    check("...no stand: no 'attacked on the way in', no area peace", "attacked on the way in" not in out
          and "area peace" not in out, "")


MAUS2_STUCK = (5507, 691, -8)    # live 2026-10-24 00:40:32 (hunt-20261024-000844-30b5): Logan left alive here on Maus 2
SIM_HOME = (4134, 1429)         # the scenario tome's first row, the default rune: home


def main_in_sim(start, extra=(), walk_to=None, seed=7, scenario="mausoleum", level=None, at_hunt=False, setup=None,
                job="escape", db=None, epoch=1_800_000_000.0):
    """loop_hunt.main() as `ctl run hunt` starts it, with the scenario's arguments (run.runner_args: --pets --crawl
    --leave-recall --leave-gate --gate-dest --enter-recall --enter-rune --enter-via, as docs/OVERSEER.md §5's) and
    `extra`, on the simulator: Logan at `start` (x, y, z), both pets beside him, the store knowing the scenario's
    teleporters (as the live one does from the walks in). `walk_to(orig, mover, *a, **k)` stands in for
    Mover.walk_to (a failure injected). `level`: the scenario's level (scenario.select_level: its ways in and out),
    `at_hunt`: run.py's --at-hunt arguments (no way in), `setup(world)`: before the run (World.doom); `db`: the store
    to use (an earlier run's: its meta), else a new one; `epoch`: the clock's time() at the start. -> (exit code,
    the runner's log, world, the store's `job` junctures, its `job` job events)."""
    import tempfile
    import agent_link
    import loop_hunt
    import memory
    from sim import run as simrun
    from sim.scenario import select_level
    sc = load(scenario)
    select_level(sc, level)
    sc["spawns"] = []
    sc["player"]["start"] = list(start)
    w = World(sc, seed=seed)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        w._teleport(p, (start[0] + d[0], start[1] + d[1], start[2]))
    if setup is not None:
        setup(w)
    link, clock = link_for(w, epoch)
    db = db or os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    store = memory.Memory(db)
    for tp in sc["teleporters"]:
        store.teleporter_record(0, tp["from"][0], tp["from"][1], 0, *tp["to"])
    store.close()
    argv = simrun.runner_args(sc, ["--no-songs", *extra], 10, at_hunt) + ["--memory", db, "--seed", "1", "--human",
                                                                          "off"]
    saved = loop_hunt.Link, sys.argv, agent_link.Mover.walk_to
    orig = saved[2]
    loop_hunt.Link = lambda *a, **k: link
    sys.argv = ["loop_hunt.py", *argv]
    if walk_to is not None:
        agent_link.Mover.walk_to = lambda mover, *a, **k: walk_to(orig, mover, *a, **k)
    patched = simclock.install(clock)
    buf, code = io.StringIO(), None
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                loop_hunt.main()
            except SystemExit as e:
                code = e.code
    finally:
        loop_hunt.Link, sys.argv, agent_link.Mover.walk_to = saved
        simclock.uninstall(patched)
    store = memory.Memory(db)
    js = [j for j in store.junctures(limit=1000) if j["kind"] == job]
    evs = store.job_events("hunt")
    store.close()
    return code, buf.getvalue(), w, js, [e for e in evs if e["kind"] == job]


def no_route(label, times=None, failed=None):
    """A Mover.walk_to stand-in whose first `times` walks labelled `label` (None: every one) fail as the live walk in
    did at 00:40:32 (its door walled: "<label>: no route from (5507, 691)"); every other walk goes on. `failed`: a list
    that gets a (x, y) per failure."""
    from agent_link import WalkFailed
    failed = [] if failed is None else failed

    def walk_to(orig, mover, *a, **k):
        if (a[2] if len(a) > 2 else k.get("label")) == label and (times is None or len(failed) < times):
            here = mover.link.pos(mover.link.state())
            failed.append(tuple(here[:2]))
            raise WalkFailed(f"{label}: no route from {tuple(here[:2])}")
        return orig(mover, *a, **k)
    return walk_to


def test_escape_after_walk_in_error():
    print("== the walk in fails on Maus 2 (live 00:40:32, 'no route'): on through the teleporters, the leave gate, "
          "home; not left inside ==")
    # live 2026-10-24 (hunt-20261024-000844-30b5): "ABORTED: to the teleporter at 5522,637: no route from (5507, 691)",
    # Logan alive at (5507, 691, -8), nobody moved him; a calamity attacked at 01:10:32 and killed him at 01:10:48
    # since 2026-12-16 a no route while safe is planned again first (test_walk_in_shut): one that stays through them
    # (the escape's own walk there then goes)
    import loop_hunt
    code, out, w, js, evs = main_in_sim(MAUS2_STUCK, walk_to=no_route("to the teleporter at 5522,637",
                                                                      1 + loop_hunt.WALK_IN_NO_ROUTE_TRIES))
    err = "to the teleporter at 5522,637: no route from (5507, 691)"
    check("home and alive, the run's exit non-zero", code == 1 and not w.player.ghost
          and sim_cheb(w.player.pos, SIM_HOME) <= 5, f"exit {code} at {w.player.pos} ghost {w.player.ghost}")
    check("...the log: the error inside, the escape, the ending naming both",
          f"ERROR inside the dungeon at (5507, 691, -8): {err}; escaping home" in out
          and f"escaped home after: {err}" in out
          and f"ABORTED: {err} (escaped home by the teleporters from 5522,637 and the leave gate)" in out,
          "\n".join(ln for ln in out.splitlines() if "ERROR" in ln or "escape" in ln or "ABORTED" in ln)[-600:])
    check("...an `escape` juncture (attention) and job event", len(js) == 1 and js[0]["severity"] == "attention"
          and len(evs) == 1 and evs[0]["data"]["ok"], f"{[(j['severity'], j['summary']) for j in js]}")
    check("...both pets came home with him", all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          str([(p.name, p.pos) for p in w.pets()]))


def test_walk_in_shut():
    print("== the walk in finds no route while safe (Inferno level 1's portcullis, live 2026-12-16): planned again in "
          "place; a way that opens goes on, a shut one is left by the gold moongate, never the error's escape ==")
    # live 02:18:11, 02:24:29, 02:29:41 (hunt-20261216-014104-377b, -022057-429d, -022636-a9fa): at 100/100 with
    # nothing on him, "to the teleporter at 7588,2100: no route from (7579, 2121)" (a portcullis down across
    # (7585-7591, 2103)), then "ERROR inside the dungeon ...; escaping home" and "ABORTED", exit 1: three runs ended on
    # level 1 in a row
    label = "to the teleporter at 5554,700"
    failed = []
    code, out, w, js, evs = main_in_sim((*SIM_HOME, 0), ["--timeout", "120"], walk_to=no_route(label, 2, failed),
                                        job="leave")
    check("cut twice, then open: planned again 5 s apart, on through it, no escape, the run's own end (exit 0)",
          code == 0 and len(failed) == 2 and out.count("safe here: planning again in 5 s") == 2
          and "put us at" in out and "ERROR inside" not in out and "LEAVING the walk in" not in out,
          f"exit {code} failed {failed} | " + " | ".join(ln for ln in out.splitlines() if "no route" in ln
                                                           or "ERROR" in ln or "ABORTED" in ln
                                                           or "LEAVING" in ln)[-700:])
    code, out, w, js, evs = main_in_sim((*SIM_HOME, 0), walk_to=no_route(label), job="leave")
    lines = [ln for ln in out.splitlines() if "no route" in ln or "ERROR" in ln or "ABORTED" in ln or "LEAVING" in ln
             or "escap" in ln]
    check("shut: 3 plans again, then back by the gold moongate and home, twice; the run ends at home (exit 1), never "
          "'ERROR inside'", code == 1 and not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5
          and out.count("safe here: planning again in 5 s") == 6 and out.count("LEAVING the walk in by the gold "
                                                                              "moongate") == 2
          and "ERROR inside" not in out and "escaping home" not in out
          and "not going back in: the way in was shut 2 visits in a row" in out,
          f"exit {code} at {w.player.pos} | " + " | ".join(lines)[-900:])
    check("...two walk-in `leave` events, both pets home with him",
          sum(1 for e in evs if e["data"].get("walk_in")) == 2
          and all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          f"{[e['data'].get('why') for e in evs]} {[(p.name, p.pos) for p in w.pets()]}")


def test_go_home():
    print("== --go-home: from the first level, Maus 2 where Logan was left, Maus 3 and its mini-boss room: home, exit 0, "
          "no hunting ==")
    # the mini-boss room: live 2026-11-04 21:36:27-49 (hunt-20261104-213625-eb1f) "--go-home: at (5242, 587): the recall
    # home", four tome tries refused ('Magical travel from inside a dungeon is only possible near golden moongates.'),
    # ABORTED, dead under the custodian by 21:37:10
    for where, start, way in (("the first level", (5600, 689, 0), "the gold moongate at"),
                              ("Maus 2", MAUS2_STUCK, "the teleporters from 5522,637"),
                              ("Maus 3", (5243, 726, 0), "the leave gate at 5203,703"),
                              ("Maus 3's mini-boss room", (5242, 587, 0), "the leave gate at 5203,703")):
        code, out, w, js, evs = main_in_sim(start, ["--go-home"])
        check(f"from {where} {start[:2]}: home, exit 0, by {way}", code == 0 and not w.player.ghost
              and sim_cheb(w.player.pos, SIM_HOME) <= 5 and "--go-home: home at" in out
              and bool(evs) and evs[-1]["data"]["way"].startswith(way),
              f"exit {code} at {w.player.pos} way {evs[-1]['data']['way'] if evs else None}: "
              + " | ".join(ln for ln in out.splitlines() if "go-home" in ln or "escape" in ln or "ABORTED" in ln)[-500:])
        check(f"...no kill, no `escape` juncture (the Seer asked for it)", w.metrics.get("kills", 0) == 0 and not js,
              f"kills {w.metrics.get('kills')} junctures {len(js)}")


def test_walk_in_stop_turns_back():
    print("== `ctl stop --after-trip` on Tidal Tomb level 2's walk in across level 1: back to a gold moongate, home, "
          "done ==")
    # live 2026-12-06 19:47:55-19:51:48 (hunt-20261206-165604-605f, a break due at 19:57): the stop came on level 1's
    # fought leg to (6718, 1984), which never read it; it was taken only on level 2, the wind-down from its arrival
    import loop_hunt
    import task_wrap
    worlds, asked = [], []

    def requested(mem, task_id):
        if not asked and worlds:
            p = worlds[0].player.pos
            if 6600 <= p[0] <= 6740 and sim_cheb(p, TIDAL_L1) >= 30:      # well into level 1's walk
                asked.append(tuple(p[:2]))
        return bool(asked)
    # UO_TASK_ID turns on finished()'s read; watch_stop's thread would sleep on the simulator's clock from a second thread
    saved = task_wrap.finish_requested, loop_hunt.watch_stop, os.environ.get("UO_TASK_ID")
    task_wrap.finish_requested, loop_hunt.watch_stop = requested, lambda db: None
    os.environ["UO_TASK_ID"] = "hunt-test-walk-in-stop"
    try:
        code, out, w, js, evs = main_in_sim((*SIM_HOME, 0), scenario="tidal_tomb", level="2", setup=worlds.append,
                                            job="leave")
    finally:
        task_wrap.finish_requested, loop_hunt.watch_stop = saved[:2]
        if saved[2] is None:
            os.environ.pop("UO_TASK_ID", None)
        else:
            os.environ["UO_TASK_ID"] = saved[2]
    check("asked on level 1's walk: back by a gold moongate, home, exit 0, never on level 2",
          code == 0 and bool(asked) and not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5
          and "LEAVING the walk in by the gold moongate" in out and "put us at (6943, 2004" not in out
          and any(e["data"].get("walk_in") for e in evs),
          f"exit {code} asked at {asked} now {w.player.pos} | "
          + " | ".join(ln for ln in out.splitlines() if "LEAVING" in ln or "teleport" in ln or "walk in" in ln
                       or "ABORTED" in ln or "over" in ln)[-700:])
    check("...both pets came home with him", all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          str([(p.name, p.pos) for p in w.pets()]))


def test_go_home_tidal_level3():
    print("== --go-home from Tidal Tomb's level 3: up the arrival strip (--leave-via), the crimson gate on level 2, "
          "home ==")
    # user 2026-10-25: "We can leave lvl 3 by going back to the crimson gate on lvl 2, as I did" (11:35:19 a step S onto
    # (7161, 2221), 11:36:55 the crimson gate at (6897, 1992)); before --leave-via: "no way out from (7170, 2200)"
    code, out, w, js, evs = main_in_sim((7170, 2200, -50), ["--go-home", "--leave-gate", "6897", "1992",
                                                             "--leave-via", "7161", "2221"], scenario="tidal_tomb")
    way = evs[-1]["data"]["way"] if evs else None
    check("home, exit 0, by the --leave-via teleporter and the gate a level up", code == 0 and not w.player.ghost
          and sim_cheb(w.player.pos, SIM_HOME) <= 5 and bool(way) and way.startswith("the --leave-via teleporters from "
                                                                                     "7161,2221"),
          f"exit {code} at {w.player.pos} way {way}: "
          + " | ".join(ln for ln in out.splitlines() if "go-home" in ln or "escape" in ln or "ABORTED" in ln)[-500:])
    check("...both pets came home with him", all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          str([(p.name, p.pos) for p in w.pets()]))


MAUS2_WEST = (5360, 640, -10)   # Maus 2's west complex: 143 route steps from its crimson gate (5371, 748), 168 from (5522, 637)


def test_maus2_steps_out():
    print("== Maus 2 (--level 2: its own crimson gate in the west complex, Maus 3's on down through (5522, 637)): the "
          "crawl's steps out count to the nearer, the teleporter's with the steps beyond it on Maus 3 ==")
    import crawl
    from sim.scenario import select_level
    sc = load()
    select_level(sc, "2")
    sc["spawns"] = []
    sc["player"]["start"] = [5507, 693, -5]
    w = World(sc, seed=1)
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        for tp in sc["teleporters"]:                 # the store knows them, as the live one does from the walks in
            store.teleporter_record(0, tp["from"][0], tp["from"][1], 0, *tp["to"])
        loop.mover._teleporters.clear()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
        by_tele, at_arrival, west = (c.route_steps(t) for t in ((5521, 638), (5507, 692), MAUS2_WEST))
    finally:
        store.close()
        simclock.uninstall(patched)
    # before: ValueError "the leave gates [(5371, 748)] are on this floor and [(5203, 703)] not"; with Maus 3's gate
    # alone, steps to the arrival (5507, 693): 58 beside the teleporter, 1 at the arrival
    check("beside (5522, 637) 1 + 37 on Maus 3, the arrival 57 + 37, the west complex 143 to its own gate",
          30 <= by_tele <= 45 and 85 <= at_arrival <= 105 and 130 <= west <= 160,
          f"{by_tele}, {at_arrival}, {west}: " + " | ".join(ln for ln in out.getvalue().splitlines() if "way out" in ln))


def test_go_home_maus2():
    print("== --go-home with Maus 2's command: the easier gate, Maus 3's from the east room (on down through "
          "(5522, 637)), its own from the west complex; home with both pets ==")
    for where, start, way in (("the east room", MAUS2_STUCK, "the --leave-via teleporters from 5522,637 and the leave "
                                                              "gate at 5203,703"),
                              ("the west complex", MAUS2_WEST, "the leave gate at 5371,748")):
        code, out, w, js, evs = main_in_sim(start, ["--go-home"], level="2")
        got = evs[-1]["data"]["way"] if evs else None
        check(f"from {where} {start[:2]}: home, exit 0, by {way}", code == 0 and not w.player.ghost
              and sim_cheb(w.player.pos, SIM_HOME) <= 5 and got == way,
              f"exit {code} at {w.player.pos} way {got}: "
              + " | ".join(ln for ln in out.splitlines() if "go-home" in ln or "escape" in ln or "ABORTED" in ln)[-500:])
        check("...both pets came home with him", all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
              str([(p.name, p.pos) for p in w.pets()]))


def test_maus2_gate_from_below():
    print("== Maus 2's west gate from the lower hall: 'That is too far away.' beside it a floor below, up beside it at "
          "its height, the menu, home ==")
    # live 2026-12-05 17:32:59-17:33:03 (hunt-20261205-163346-de01): the walk along y 746 at z -15 ended at
    # (5372, 748, -15), the double-click on the gate (its item at z 15) got 500446, "no 'Moongate Destinations' menu",
    # the run failed there; the escape went up the ramp to (5372, 749, 15) and through
    # from where that walk ended (before: the same refusal on all three escape tries, ABORTED)
    code, out, w, js, evs = main_in_sim((5372, 748, -15), ["--go-home"], level="2")
    got = evs[-1]["data"]["way"] if evs else None
    check("home, exit 0, by the leave gate at 5371,748 on the first way, up beside it after the refusal",
          code == 0 and not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5
          and got == "the leave gate at 5371,748" and len(evs[-1]["data"]["ways"]) == 1 and "up beside it" in out,
          f"exit {code} at {w.player.pos} way {got} ways {evs[-1]['data']['ways'] if evs else None}: "
          + " | ".join(ln for ln in out.splitlines() if "moongate" in ln or "escape" in ln or "ABORTED" in ln)[-600:])


TT2_DEATH = (6855, 1992, -56)   # Tidal Tomb level 2: 15 route steps from the death gate (live Logan died 15 tiles from
TT2_DEATH_GATE = (6863, 1982)   # it, 2026-11-29), 49 from the nearest crimson gate (6897, 1992)
TOTEM_HEALER = (3862, 2883)     # Jacinda the healer (the scenario's `healers`)


def _route(w, goal, r=0):
    """The directions of a shortest walk of our player to within `r` of `goal` on the sim's map (BFS)."""
    start = w.player.pos
    prev, q = {start[:2]: None}, collections.deque([start])
    while q:
        t = q.popleft()
        if sim_cheb(t, goal) <= r:
            out = []
            while prev[t[:2]] is not None:
                d, t = prev[t[:2]]
                out.append(d)
            return out[::-1]
        for d in range(8):
            u = w.walk.can_walk(t[0], t[1], t[2], d)
            if u and u[:2] not in prev:
                prev[u[:2]] = (d, t)
                q.append(tuple(u))
    return None


def test_ghost_sim_tidal():
    print("== the ghost run home's server side (docs/SIM.md 'The ghost run home'): the death gate only for the ghost, its "
          "walk and menu, the healer's two offers, the mana for the recall ==")
    import escape
    import healer
    import moongate
    from sim import world as sw
    sc = load("tidal_tomb")
    sc["spawns"] = []
    sc["player"]["start"] = list(TT2_DEATH)
    w = World(sc, seed=1)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        w._teleport(p, (TT2_DEATH[0] + d[0], TT2_DEATH[1] + d[1], TT2_DEATH[2]))
    link, clock = link_for(w)
    gate_key = f"0x{next(s for s in w.death_gates if (w.items[s]['x'], w.items[s]['y']) == TT2_DEATH_GATE):08X}"

    def walk(goal, r=0, stop=None):
        for d in _route(w, goal, r) or []:
            if w.player.d != d:
                link.send(actions.walk(d, run=True))
            link.send(actions.walk(d, run=True))
            clock.advance(0.2)
            if stop is not None and stop():
                return True
        return False

    def gumps(gid):
        return [g for g in link.state()["world"].get("gumps") or [] if g.get("open") and int(str(g["gump_id"]), 0) == gid]

    def reply(g, button):
        link.send(actions.gump_reply(int(str(g["serial"]), 0), int(str(g["gump_id"]), 0), button, g.get("layout") or "",
                                     g.get("lines") or []))
        clock.advance(0.1)

    def heard(since):
        return [e.get("text") for e in link.events[since:] if e.get("ev") == "speech_heard"]

    alive_view = gate_key in link.state()["world"]["items"]
    w.doom(t=w.t + 0.3, pets=True)
    clock.advance(0.5)
    st = link.state()
    it = st["world"]["items"].get(gate_key) or {}
    check("the death gate: not sent to the living; at the death, graphic 0x0F6C hue 2825, the body a ghost's, mana 0",
          not alive_view and it.get("graphic") == 0x0F6C and it.get("hue") == 2825 and st["world"]["self"].get("dead")
          and st["world"]["self"].get("mana") == 0 and all(p.ghost for p in w.pets()),
          f"alive view {alive_view} item {it} self {st['world']['self'].get('dead'), st['world']['self'].get('mana')}")
    walk(TT2_DEATH_GATE)
    clock.advance(3.0)
    menu = gumps(sw.GATE_GUMP)
    check("the ghost walks onto it (15 steps), its 'Moongate Destinations' menu with Totem; the ghost pets beside",
          w.player.pos[:2] == TT2_DEATH_GATE and bool(menu) and "Totem" in (menu[-1].get("lines") or [])
          and all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()),
          f"at {w.player.pos} menu {bool(menu)} pets {[(p.name, p.pos) for p in w.pets()]}")
    from room import labelled_button
    reply(menu[-1], labelled_button(menu[-1], "Totem"))
    reply(gumps(sw.GATE_GUMP)[-1], 2)
    clock.advance(0.5)
    check("...through it to Totem, still a ghost, the ghost pets with it",
          sim_cheb(w.player.pos, TOTEM_HEALER) < 20 and w.player.ghost and all(p.ghost and sim_cheb(p.pos, w.player.pos)
                                                                              <= 3 for p in w.pets()),
          f"at {w.player.pos} pets {[(p.name, p.ghost, p.pos) for p in w.pets()]}")
    labels = link.state()["world"].get("labels") or {}
    hm = w.healers[0]
    check("Jacinda the healer at Totem: body 0x190, notoriety 7, her label",
          labels.get(f"0x{hm.serial:08X}") == "Jacinda the healer" and hm.body == 0x190 and hm.noto == 7, str(labels))
    walk(TOTEM_HEALER, 1, lambda: bool(gumps(sw.RES_GUMP)))
    offer = gumps(sw.RES_GUMP)
    at = w.player.pos
    check("the resurrection gump on the step into her range (4)", bool(offer) and sim_cheb(at, TOTEM_HEALER) == 4
          and offer[-1].get("lines") == sw.RES_LINES, f"at {at} gump {bool(offer)}")
    n_offers = w.healer_n
    walk((at[0], at[1] + 1))
    walk(at[:2])
    check("...a step out of her range and straight back in, within 2 s of her offer: none (live 2026-10-03 20:43:36, "
          "0.85 s after ours)", sim_cheb((at[0], at[1] + 1), TOTEM_HEALER) == 5 and w.player.pos[:2] == at[:2]
          and w.healer_n == n_offers, f"at {w.player.pos} offers {w.healer_n - n_offers}")
    walk(TOTEM_HEALER, 3)
    n = len(link.events)
    reply(offer[-1], healer.RESURRECT_ACCEPT)
    check("...a step, then Accept: 'moved too far', still a ghost", w.player.ghost
          and heard(n) == [healer.TEXT_MOVED_TOO_FAR], str(heard(n)))
    walk(TOTEM_HEALER, 3)
    check("...no new offer while it stays in range", not gumps(sw.RES_GUMP))
    walk((TOTEM_HEALER[0] + 4, TOTEM_HEALER[1] + 10))
    walk(TOTEM_HEALER, 1, lambda: bool(gumps(sw.RES_GUMP)))
    reply(gumps(sw.RES_GUMP)[-1], 2)
    check("...back into range: offered again; Decline: nothing", w.player.ghost)
    walk((TOTEM_HEALER[0] + 4, TOTEM_HEALER[1] + 10))
    walk(TOTEM_HEALER, 1, lambda: bool(gumps(sw.RES_GUMP)))
    reply(gumps(sw.RES_GUMP)[-1], healer.RESURRECT_ACCEPT)
    me = link.state()["world"]["self"]
    check("...Accept where it opened: alive, body 0x190, full hits, mana 10, the pets still ghosts",
          not w.player.ghost and not me.get("dead") and me.get("body") == 0x190 and me.get("hits") == me.get("hits_max")
          and me.get("mana") == 10 and all(p.ghost for p in w.pets()),
          f"{me.get('body'), me.get('hits'), me.get('mana')} pets {[p.ghost for p in w.pets()]}")
    n = len(link.events)
    walk(TOTEM_HEALER, 1)
    check("no pets' offer standing beside her after the resurrection",
          not any(e.get("ev") == "gump_open" for e in link.events[n:]))
    walk((TOTEM_HEALER[0] + 4, TOTEM_HEALER[1] + 10))
    walk(TOTEM_HEALER, 1, lambda: bool(gumps(sw.PET_RES_GUMP)))
    pg = gumps(sw.PET_RES_GUMP)
    check("alive with dead pets, back into her range: 'Resurrect Followers', a toggle per dead pet (10, 11)",
          bool(pg) and pg[-1].get("lines") == sw.PET_RES_LINES and healer.pet_toggles(pg[-1]) == [10, 11],
          str(pg[-1].get("layout") if pg else None))
    reply(pg[-1], healer.PET_RES_ACCEPT)
    check("...Accept with none selected: nothing", all(p.ghost for p in w.pets()))
    walk((TOTEM_HEALER[0] + 4, TOTEM_HEALER[1] + 10))
    walk(TOTEM_HEALER, 1, lambda: bool(gumps(sw.PET_RES_GUMP)))
    reply(gumps(sw.PET_RES_GUMP)[-1], 10)
    g = gumps(sw.PET_RES_GUMP)[-1]
    sel = (moongate.selected(g, 10), moongate.selected(g, 11))
    reply(g, 11)
    g = gumps(sw.PET_RES_GUMP)[-1]
    check("...each toggle re-sends it with that toggle selected (9724 9721)",
          sel == (True, False) and moongate.selected(g, 10) and moongate.selected(g, 11), str(sel))
    n = len(link.events)
    reply(g, healer.PET_RES_ACCEPT)
    mobs = link.state()["world"]["mobiles"]
    check("...Accept: 'I shall tend to thy creatures.', both pets alive at 10 %",
          sw.TEXT_PETS_TENDED in heard(n) and all(not p.ghost and p.pct() == 10 for p in w.pets())
          and all(not mobs[f"0x{p.serial:08X}"].get("dead") and mobs[f"0x{p.serial:08X}"].get("hits") == 10
                  for p in w.pets()), f"{heard(n)} {[(p.name, p.ghost, p.pct()) for p in w.pets()]}")
    tome = w.sc["recall"]["tome"]

    def recall_home():
        link.send(actions.dclick(tome))
        clock.advance(0.3)
        g = [g for g in link.state()["world"]["gumps"] if g.get("open")
             and int(str(g["gump_id"]), 0) == escape.RUNETOME_GUMP][-1]
        n = len(link.events)
        reply(g, 100)
        clock.advance(2.4)
        return [e.get("cliloc") for e in link.events[n:] if e.get("ev") == "cliloc"]
    w.player.mana, w.mana_next = sw.RECALL_MANA - 1, None
    refused = recall_home()
    check("a tome recall below 11 mana: 'Insufficient mana for this spell.' (502625), no recall",
          refused == [sw.NO_MANA_CLILOC] and sim_cheb(w.player.pos, TOTEM_HEALER) <= 4, f"{refused} at {w.player.pos}")
    clock.advance(sw.MANA_REGEN_S)
    mana = w.player.mana
    recall_home()
    check("...~0.4 mana a second back; at 11 the recall lands home and spends it", mana >= sw.RECALL_MANA
          and sim_cheb(w.player.pos, SIM_HOME) <= 5 and w.player.mana < mana, f"mana {mana} -> {w.player.mana} at "
                                                                               f"{w.player.pos}")
    w2 = World(sc, seed=1)
    link2, clock2 = link_for(w2)
    w2.doom(t=w2.t + 0.2)
    clock2.advance(0.5)
    seen = gate_key in link2.state()["world"]["items"]
    w2._resurrect(None)
    clock2.advance(0.1)
    check("the death gate in view goes (0x1D) at the resurrection", seen
          and gate_key not in link2.state()["world"]["items"])


def test_ghost_home_tidal():
    print("== Tidal Tomb level 2, dead with both pets: the ghost out by the nearest moongate (the death gate) to Totem, "
          "resurrected by Jacinda, the pets too, the recall home once mana allows ==")
    # user 2026-11-29: "when we die on a run, the runner should extract our ghost from the dungeon (either via ghost
    # gate, crimson gate, yellow gate) and resurrect at Totem. Then when it has enough mana it should recall home. Oh
    # and it should resurrect the pets at Totem too if they're dead."
    code, out, w, js, evs = main_in_sim(TT2_DEATH, scenario="tidal_tomb", level="2", at_hunt=True, job="ghost_home",
                                        setup=lambda w: w.doom(t=3.0, pets=True))
    ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
    tail = " | ".join(ghost)[-900:] or "\n".join(out.splitlines()[-15:])
    deaths = w.metrics.get("death_causes") or []
    check("dead on level 2 near the chosen spot (the runner's first 3 s of crawl), its 'ghost: ...' lines",
          w.metrics["deaths"] == 1 and bool(deaths) and sim_cheb(deaths[0]["at"], TT2_DEATH) <= 10 and bool(ghost),
          f"deaths {w.metrics['deaths']} at {[d['at'] for d in deaths]}: {tail}")
    gl = w.metrics.get("gate_log") or []
    check("...the ghost through the nearest moongate, the death gate, to Totem, the ghost pets with it",
          bool(gl) and gl[0]["ghost"] and gl[0]["death_gate"] and gl[0]["dest"] == "Totem"
          and gl[0]["pets"] == {p.name: "dead" for p in w.pets()}, str(gl))
    res = w.metrics.get("resurrections") or []
    check("...resurrected once, by Jacinda at Totem", len(res) == 1 and res[0]["healer"] == "Jacinda"
          and sim_cheb(res[0]["at"], TOTEM_HEALER) <= 4, str(res))
    check("...both pets resurrected by her", sorted((w.metrics.get("healer_pet_res") or {})) == sorted(
        p.name for p in w.pets()) and all(not p.ghost for p in w.pets()), str(w.metrics.get("healer_pet_res")))
    casts = w.metrics.get("recall_casts") or []
    home = [c for c in casts if c["dest"] == "Home"]
    check("...the recall home cast only at mana >= 11, after the resurrection, never refused for mana",
          bool(home) and bool(res) and all(c["mana"] >= 11 and c["t"] > res[0]["t"] for c in home)
          and not w.metrics.get("recall_no_mana"), f"casts {casts} refused {w.metrics.get('recall_no_mana')}")
    end = next((ln for ln in out.splitlines() if "ABORTED: died" in ln), "")
    check("...the run ends at home, alive, both pets alive beside him; a `ghost_home` job event, the ending says so",
          not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5
          and all(not p.ghost and sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets()) and bool(evs)
          and "resurrected at Totem" in end and end.endswith("home)"),
          f"exit {code} at {w.player.pos} pets {[(p.name, p.ghost, p.pos) for p in w.pets()]} events {len(evs)}: "
          f"{end}: {tail}")


def test_ghost_walled():
    print("== Maus 3, dead inside a red's Wall of Stone (live 2026-12-13 02:19:42, SoulHak): the ghost waits for it to "
          "fall, then out by the crimson gate to Totem and home ==")
    # live: "ghost: stopped at the gate: no moongate in reach of (5216, 669)", 2 s after the death, the wall across the
    # way to (5203, 703) still standing; the ghost was left there
    start = (5216, 669)

    def setup(w):
        z = w.stand_z(*start, w.player.z)
        w._teleport(w.player, (start[0], start[1], z))
        for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
            w._teleport(p, (start[0] + d[0], start[1] + d[1], z))
        w.add_wall([(start[0] + dx, start[1] + dy) for dx in range(-2, 3) for dy in range(-2, 3)
                    if max(abs(dx), abs(dy)) == 2], life_s=8.0)
        w.doom(t=1.0)

    code, out, w, js, evs = main_in_sim((5199, 737, 0), at_hunt=True, job="ghost_home", setup=setup)
    ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
    tail = " | ".join(ghost)[-900:] or "\n".join(out.splitlines()[-15:])
    deaths = w.metrics.get("death_causes") or []
    check("dead inside the ring of wall", w.metrics["deaths"] == 1 and bool(deaths)
          and sim_cheb(deaths[0]["at"], start) <= 1, f"{[d['at'] for d in deaths]}: {tail}")
    check("...the ghost waited for the wall ('spell field(s) in view'), then out by a moongate to Totem, resurrected, "
          "home", any("spell field(s) in view" in ln for ln in ghost) and not w.player.ghost
          and sim_cheb(w.player.pos, SIM_HOME) <= 5 and bool(w.metrics.get("resurrections")),
          f"exit {code} at {w.player.pos} ghost {w.player.ghost}: {tail}")


def test_ghost_start_pets():
    print("== the go-home run started as a ghost, both pets dead beside him (live 2026-12-13 02:21): the roster claimed "
          "before the death is seen, so Jacinda resurrects the pets too ==")
    # live: "ghost: no dead pet with us" at Totem (setup's first guarded read died before Team.setup), both pets home
    # dead with him. Here they die at the run's first tick, at the live death tile; the walk back to Jacinda for their
    # offer from the landing's side (ghost_away)
    start = (5216, 669)

    def setup(w):
        z = w.stand_z(*start, w.player.z)
        w._teleport(w.player, (start[0], start[1], z))
        for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
            w._teleport(p, (start[0] + d[0], start[1] + d[1], z))
        w.doom(t=0.0, pets=True)

    code, out, w, js, evs = main_in_sim((5199, 737, 0), extra=("--go-home",), job="ghost_home", setup=setup)
    ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
    tail = " | ".join(ghost)[-900:] or "\n".join(out.splitlines()[-15:])
    check("started dead: out, resurrected, both pets resurrected by the healer, all home alive",
          not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5 and "no dead pet with us" not in out
          and sorted(w.metrics.get("healer_pet_res") or {}) == sorted(p.name for p in w.pets())
          and all(not p.ghost for p in w.pets()),
          f"exit {code} at {w.player.pos} pets {[(p.name, p.ghost) for p in w.pets()]}: {tail}")


PETRAM_POCKET = (5570, 2866, 50)  # Mount Petram level 2's arrival pocket (the north strip's landing)
PETRAM_L2_GATE = (5639, 2888)     # level 2's crimson moongate, 69 tiles off: out of view
TT2_DATA_START = (6880, 2064, -89)   # Tidal Tomb level 2: 21 route steps from the death gate (6859, 2062) (21 tiles off:
TT2_DATA_GATE = (6859, 2062)         # out of view), 33 from the crimson gate (6913, 2071)


def test_ghost_petram_pocket():
    print("== Mount Petram level 2's arrival pocket, dead with the level 3 command (live 2026-12-14 21:34:00): the ghost "
          "out by level 2's crimson gate, known only from the data, to Totem's north-west landing, Jacinda, home ==")
    # live (hunt-20261214-212535-2d8f): "ghost: stopped at the gate: no moongate in reach of (5570, 2866)": the ghost
    # knew only the gates in view, level 1's gold ones and --leave-gate (5690, 2885) on level 3; the user rescued him.
    # User 2026-12-14: "The runner should just take the nearest gate out when dead, including ghost gates."
    code, out, w, js, evs = main_in_sim(PETRAM_POCKET, scenario="petram", at_hunt=True, job="ghost_home",
                                        setup=lambda w: w.doom(t=0.0, pets=True))
    ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
    tail = " | ".join(ghost)[-900:] or "\n".join(out.splitlines()[-15:])
    deaths = w.metrics.get("death_causes") or []
    check("dead in the pocket", w.metrics["deaths"] == 1 and bool(deaths)
          and sim_cheb(deaths[0]["at"], PETRAM_POCKET) == 0 and sim_cheb(deaths[0]["at"], PETRAM_L2_GATE) > 18,
          f"{[d['at'] for d in deaths]}: {tail}")
    gl = w.metrics.get("gate_log") or []
    check("...the ghost to the nearest moongate by route, level 2's crimson (5639, 2888) out of view, and through it to "
          "Totem", any(f"ghost: to the moongate at {PETRAM_L2_GATE}:" in ln for ln in ghost) and bool(gl)
          and gl[0]["gate"] == list(PETRAM_L2_GATE) and gl[0]["ghost"] and gl[0]["dest"] == "Totem", f"{gl}: {tail}")
    # live: four ghosts from this landing (3848, 2867), north-west of Jacinda's hut, each got her offer on the first
    # step into her range, at (3858, 2885) or (3858, 2887), out of her sight by our map (docs/NOTES.md "Jacinda's offer,
    # measured"); the simulator's trial before held her sight and gave none in 3 walks
    res = w.metrics.get("resurrections") or []
    check("...landed at (3848, 2867), resurrected by Jacinda on the first walk to her, the pets too, home alive",
          any("arrived at (3848, 2867" in ln for ln in out.splitlines()) and len(res) == 1
          and res[0]["healer"] == "Jacinda" and sim_cheb(res[0]["at"], TOTEM_HEALER) == 4
          and not any("no resurrection offer" in ln for ln in ghost)
          and sorted(w.metrics.get("healer_pet_res") or {}) == sorted(p.name for p in w.pets())
          and not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5,
          f"exit {code} res {res} pets {w.metrics.get('healer_pet_res')} at {w.player.pos} ghost {w.player.ghost}: "
          f"{tail}")


# Every tile a moongate's Totem row put a ghost on live: 69 arrivals in the captures 2026-10-03 .. 2026-12-14 (docs/
# NOTES.md "Jacinda's offer, measured") through the dungeons' gates; one gate gives several of them (Tidal Tomb's crimson
# (6897, 1992): (3839, 2901), (3880, 2884), (3857, 2878), (3847, 2891)) [INFERENCE: any gate any of them, at random]
TOTEM_LANDINGS = ((3839, 2901, -19), (3846, 2876, -40), (3847, 2891, -40), (3848, 2867, -19), (3855, 2901, -40),
                  (3857, 2878, -40), (3859, 2890, -40), (3867, 2900, -40), (3870, 2891, -40), (3875, 2906, -40),
                  (3880, 2884, -40), (3882, 2893, -40), (3884, 2901, -40))
MAUS3_GATE_NEAR = (5204, 706)     # Maus 3: 3 steps from its crimson gate (5203, 703)


def test_ghost_totem_landings():
    print("== every Totem landing a moongate gave live: the ghost gets Jacinda's offer on its first walk to her, the "
          "pets theirs on the first walk back, home ==")
    for landing in TOTEM_LANDINGS:
        def setup(w, landing=landing):
            for g in w.gates.values():
                for row in g["destinations"]:
                    if row["name"] == "Totem":
                        row["at"] = list(landing)
            z = w.stand_z(*MAUS3_GATE_NEAR, w.player.z)
            w._teleport(w.player, (*MAUS3_GATE_NEAR, z))
            for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
                w._teleport(p, (MAUS3_GATE_NEAR[0] + d[0], MAUS3_GATE_NEAR[1] + d[1], z))
            w.doom(t=0.0, pets=True)

        code, out, w, js, evs = main_in_sim((5199, 737, 0), at_hunt=True, job="ghost_home", setup=setup)
        ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
        tail = " | ".join(ghost)[-700:] or "\n".join(out.splitlines()[-15:])
        res = w.metrics.get("resurrections") or []
        check(f"landed at {landing[:2]}: resurrected by Jacinda on the step into her range on the first walk, both pets "
              f"on the first walk back, home alive",
              any(f"moongate to Totem: arrived at ({landing[0]}, {landing[1]}" in ln for ln in out.splitlines())
              and len(res) == 1 and res[0]["healer"] == "Jacinda" and sim_cheb(res[0]["at"], TOTEM_HEALER) == 4
              and not any("no resurrection offer" in ln or "no offer for the pets" in ln for ln in ghost)
              and sorted(w.metrics.get("healer_pet_res") or {}) == sorted(p.name for p in w.pets())
              and not w.player.ghost and sim_cheb(w.player.pos, SIM_HOME) <= 5,
              f"exit {code} res {res} pets {w.metrics.get('healer_pet_res')} at {w.player.pos}: {tail}")


def test_ghost_data_gate():
    print("== Tidal Tomb level 2, dead 21 steps from a death gate out of view (hue 2825, known only from the captures): "
          "the ghost through it, not the crimson gate 33 steps off ==")
    code, out, w, js, evs = main_in_sim(TT2_DATA_START, scenario="tidal_tomb", level="2", at_hunt=True,
                                        job="ghost_home", setup=lambda w: w.doom(t=0.3, pets=True))
    ghost = [ln for ln in out.splitlines() if "ghost: " in ln]
    tail = " | ".join(ghost)[-900:] or "\n".join(out.splitlines()[-15:])
    deaths = w.metrics.get("death_causes") or []
    check("dead out of view of the death gate (more than 18 tiles off)", w.metrics["deaths"] == 1 and bool(deaths)
          and sim_cheb(deaths[0]["at"], TT2_DATA_GATE) > 18, f"{[d['at'] for d in deaths]}: {tail}")
    gl = w.metrics.get("gate_log") or []
    check("...the ghost to it first (the nearest by route) and through it to Totem, the crimson gate left",
          bool(ghost) and f"ghost: to the moongate at {TT2_DATA_GATE}:" in next(
              (ln for ln in ghost if "ghost: to the moongate at" in ln), "") and bool(gl)
          and gl[0]["gate"] == list(TT2_DATA_GATE) and gl[0]["death_gate"] and gl[0]["dest"] == "Totem",
          f"{gl}: {tail}")


MAUS3_CORPSE = (5216, 669)        # Maus 3: the live death tile of 2026-12-13 02:19 (test_ghost_walled), 70 tiles from
#                                   the level's arrival (5199, 737)
CROOK, SPELLBOOK, LAP_HARP, PLATEMAIL = 0x0E81, 0x0EFA, 0x0EB2, 0x1415   # tiledata 4, 3, 10 and 10 stones
CORPSE_KIT = [{"graphic": 0x0F0E, "amount": 3}, {"graphic": PLATEMAIL}, {"graphic": 0x0EED, "amount": 300},
              {"graphic": LAP_HARP}, {"graphic": SPELLBOOK}, {"graphic": CROOK}]   # put in in the wrong order


def corpse_meta(db, rec=None):
    """The store's corpse-run record (loop_hunt.CORPSE_RUN_KEY, the scenario player's): `rec` written (a dict), else
    read (None when there is none)."""
    import charsel
    import json
    import loop_hunt
    import memory
    import task_wrap
    store = memory.Memory(db)
    key = charsel.meta_key(loop_hunt.CORPSE_RUN_KEY, load()["player"]["serial"])
    try:
        if rec is not None:
            task_wrap.meta_set(store, key, json.dumps(rec))
            return rec
        raw = task_wrap.meta_get(store, key)
        return json.loads(raw) if raw else None
    finally:
        store.close()


def corpse_run_sim(age_s, kit=CORPSE_KIT, setup=None, extra=(), tile=MAUS3_CORPSE, corpse_age_s=None,
                   scenario="mausoleum", level=None, start=(5199, 737, 17), at_hunt=True, timeout=150, z=0):
    """The run after a death to monsters at `tile` (`z`; Maus 3 by default), `age_s` ago: a store holding its record,
    Logan started at `start` (the level's arrival; `at_hunt` False: the walk in from there, scenario.select_level's
    `level`) with the pets, our corpse there holding `kit` (`corpse_age_s` old, else `age_s`; None kit: no corpse),
    `setup(world)` after. -> (exit code, log, world, the `corpse_run` job events, the record after)."""
    import escape
    import tempfile
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    epoch = 1_800_000_000.0
    corpse_meta(db, {"x": tile[0], "y": tile[1], "z": z, "facet": 0, "t": epoch - age_s, "corpse": None,
                     "dungeon": escape.dungeon_at(tile, 0)["name"], "spot": list(start[:2]), "cause": "mob"})

    def put(w):
        if kit is not None:
            w.player_corpse(tile, kit, age_s=age_s if corpse_age_s is None else corpse_age_s, z=z)
        if setup is not None:
            setup(w)
    code, out, w, _, evs = main_in_sim(start, extra=("--timeout", str(timeout), *extra), at_hunt=at_hunt,
                                       job="corpse_run", setup=put, db=db, epoch=epoch, scenario=scenario, level=level)
    return code, out, w, evs, corpse_meta(db)


def test_corpse_run_record():
    print("== a death to monsters on Maus 3 leaves the corpse run's record (the tile, the time, our corpse, the "
          "dungeon) and our corpse with the kit but the tome; one with a red in view leaves none ==")
    import escape
    import tempfile
    for case in ("monster", "red"):
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        if case == "red":
            corpse_meta(db, {"x": 1, "y": 1, "t": 0, "cause": "mob"})     # an older death's: the new one clears it

        def setup(w):
            z = w.stand_z(*MAUS3_CORPSE, w.player.z)
            w._teleport(w.player, (*MAUS3_CORPSE, z))
            for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
                w._teleport(p, (MAUS3_CORPSE[0] + d[0], MAUS3_CORPSE[1] + d[1], z))
            for g in (CROOK, SPELLBOOK):
                w.items[w._item_serial()] = {"graphic": g, "amount": 1, "container": w.backpack}
            w.spawns.append({"key": "corpse eater", "at": [MAUS3_CORPSE[0] + 1, MAUS3_CORPSE[1] - 1, z], "spread": 0,
                             "respawn_s": [9999, 9999], "mob": None})
            w._spawn(len(w.spawns) - 1)
            m = w.mobs[w.spawns[-1]["mob"]]
            m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
            w._warm(m, True)
            if case == "red":
                w.add_red(MAUS3_CORPSE[0] + 6, MAUS3_CORPSE[1], z)
            w.doom(t=4.0)

        code, out, w, js, _ = main_in_sim((5199, 737, 0), extra=("--no-ghost-home",), at_hunt=True, job="death",
                                          setup=setup, db=db)
        rec = corpse_meta(db)
        lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
        corpse = next((s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == w.player.serial),
                      None)
        inside = {it["graphic"] for it in w.items.values() if it.get("container") == corpse}
        tome = next(s for s, it in w.items.items() if it.get("kind") == "tome")
        if case == "monster":
            check("the death to the corpse eater: cause 'mob', a record of the tile, the time, our corpse, Maus 3",
                  bool(js) and js[0]["data"]["cause"] == "mob" and rec is not None and rec["cause"] == "mob"
                  and sim_cheb((rec["x"], rec["y"]), MAUS3_CORPSE) <= 1 and 1_800_000_000 < rec["t"] < 1_800_000_030
                  and rec["corpse"] == f"0x{corpse:08X}"
                  and rec["dungeon"] == escape.dungeon_at(MAUS3_CORPSE, 0)["name"]
                  and any("corpse run: recorded the death" in ln for ln in lines),
                  f"juncture {js and js[0]['data']['cause']} record {rec} corpse {corpse and hex(corpse)}: {lines}")
            check("...our corpse ('the remains of Logan Wolf') holds the crook, the spellbook, the gold; the tome "
                  "stays in the pack", corpse is not None and w.items[corpse]["name"] == "the remains of Logan Wolf"
                  and {CROOK, SPELLBOOK, 0x0EED} <= inside and w.items[tome]["container"] == w.backpack,
                  f"inside {sorted(hex(g) for g in inside)}")
        else:
            check("with a red in view: cause 'pk', the record cleared, 'corpse run: none (a red at the death)'",
                  bool(js) and js[0]["data"]["cause"] == "pk" and rec is None
                  and any("corpse run: none (a red at the death)" in ln for ln in lines),
                  f"juncture {js and js[0]['data']['cause']} record {rec}: {lines}")


def test_corpse_run():
    print("== the next run on Maus 3, 5 min after the death: fights to our corpse first, takes the crook and the "
          "spellbook first, everything, then hunts on; the record cleared ==")
    mid = {}

    def setup(w):
        route, t = _route(w, MAUS3_CORPSE, 1), w.player.pos
        for d in route[: len(route) // 2]:
            t = w.walk.can_walk(t[0], t[1], t[2], d)
        mid["at"] = t
        w.spawns.append({"key": "corpse eater", "at": list(t), "spread": 0, "respawn_s": [9999, 9999], "mob": None})
        w._spawn(len(w.spawns) - 1)
        mid["mob"] = w.spawns[-1]["mob"]
    code, out, w, evs, rec = corpse_run_sim(300.0, setup=setup)
    lines = [ln for ln in out.splitlines() if "corpse run: " in ln or "to our corpse" in ln]
    tail = " | ".join(lines)[-1200:]
    took = next((ln for ln in lines if "corpse run: took " in ln), "")
    check("'corpse run: to our corpse at (5216, 669) first, 5.0 min since the death'",
          any("corpse run: to our corpse at (5216, 669) first, 5.0 min" in ln for ln in lines), tail)
    check("...the corpse eater on the way killed before the corpse", mid["mob"] not in w.mobs
          or not w.mobs[mid["mob"]].alive, f"at {mid['at']}")
    check("...all six items taken, the crook and the spellbook first, the harp, the platemail, then the rest",
          w.metrics.get("own_corpse_items") == 6 and "shepherd's crook, spellbook, lap harp, platemail" in took,
          took or tail)
    pile = w._pack_gold() - load()["loadout"]["gold"] - w.metrics["gold_looted"]   # the loot's gold: in the loot bag
    check("...a `corpse_run` job event 'looted', the record cleared; our 300 gold in the pack, not counted as loot",
          [e["data"]["outcome"] for e in evs] == ["looted"] and rec is None and pile == 300,
          f"{[e['data'] for e in evs]} record {rec} gold {pile}")
    after = out.split(took, 1)[1] if took else ""
    check("...then the hunt goes on (the crawl's patrol)", "patrol to" in after or "Patrolling" in after
          or "crawl: " in after, after[:300])


def test_corpse_run_expired():
    print("== a record over 15 min old: no corpse leg, cleared; one at 14.9 min: given up on the way ==")
    code, out, w, evs, rec = corpse_run_sim(16 * 60.0, corpse_age_s=0.0)
    lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
    check("16 min: 'corpse run: given up: 16 min since the death', no walk to it, nothing taken, cleared",
          any("corpse run: given up: 16 min since the death" in ln for ln in lines)
          and "to our corpse" not in out and not w.metrics.get("own_corpse_items") and rec is None
          and [e["data"]["outcome"] for e in evs] == ["expired"], " | ".join(lines))
    code, out, w, evs, rec = corpse_run_sim(895.0)
    lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
    check("14.9 min: on the way, then 'given up: 15 min since the death' short of it, nothing taken, cleared",
          any("corpse run: to our corpse" in ln for ln in lines)
          and any("corpse run: given up: 15 min since the death" in ln for ln in lines)
          and not w.metrics.get("own_corpse_items") and rec is None, " | ".join(lines))


def test_corpse_run_from_outside():
    print("== the corpse run's record read at the walk in's start, outside at the recall's landing: taken up for the "
          "run's own dungeon (live 2026-12-16 14:35:47: 'isn't in this dungeon' at the Ossuary's landing) ==")
    code, out, w, evs, rec = corpse_run_sim(70.0, kit=None, scenario="ossuary", level="3", tile=(5671, 1067),
                                            start=(4134, 1429, 0), at_hunt=False, timeout=60)   # home: the recall lands outside
    lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
    check("'corpse run: to our corpse at (5671, 1067) first', not 'isn't in this dungeon'",
          any("corpse run: to our corpse at (5671, 1067) first" in ln for ln in lines)
          and not any("isn't in this dungeon" in ln for ln in lines), " | ".join(lines) or out[-600:])


def test_corpse_run_weight():
    print("== the corpse run at the weight limit: the crook and the spellbook first, the harp and the platemail left "
          "for the weight, never over the limit less LOOT_WEIGHT_MARGIN ==")
    import loop_hunt
    from sim import world as sw
    keep = sw.PACK_WEIGHT
    sw.PACK_WEIGHT = (427, 450)               # room for 13 stones under 440: the crook, the book, the gold, the bottles
    try:
        code, out, w, evs, rec = corpse_run_sim(120.0)
    finally:
        sw.PACK_WEIGHT = keep
    lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
    took = next((ln for ln in lines if "corpse run: took " in ln), "")
    left = next((ln for ln in lines if "corpse run: left " in ln), "")
    weight = 427 + int(w.pack_stones)
    check("the crook and the spellbook taken first; the harp and the platemail left for the weight; the gold and "
          "the bottles after", "shepherd's crook, spellbook" in took and "lap harp (weight" in left
          and "platemail (weight" in left and w.metrics.get("own_corpse_items") == 4, f"{took} | {left}")
    check("...the pack never past 450 - LOOT_WEIGHT_MARGIN", weight <= 450 - loop_hunt.LOOT_WEIGHT_MARGIN,
          f"weight {weight}")


def test_corpse_run_not_theirs():
    print("== another player's corpse on our corpse's tile is never opened: ours gone -> 'the corpse is gone'; ours "
          "beside it -> ours looted only ==")
    for case in ("gone", "both"):
        def setup(w):
            w.player_corpse(MAUS3_CORPSE, [{"graphic": CROOK}], z=0, owner=0x00377777, name="Lord Phaze")
        code, out, w, evs, rec = corpse_run_sim(200.0, kit=None if case == "gone" else CORPSE_KIT[-2:],
                                                setup=setup,
                                                tile=MAUS3_CORPSE if case == "gone" else (MAUS3_CORPSE[0] + 1,
                                                                                          MAUS3_CORPSE[1]))
        lines = [ln for ln in out.splitlines() if "corpse run: " in ln]
        opens = w.metrics.get("human_corpse_opens", 0)
        if case == "gone":
            check("ours gone: 'corpse run: the corpse is gone', Lord Phaze's never opened, cleared",
                  any("corpse run: the corpse is gone" in ln for ln in lines) and opens == 0 and rec is None
                  and not w.metrics.get("own_corpse_items"), f"opens {opens}: {' | '.join(lines)}")
        else:
            check("both there: ours looted (2 items), Lord Phaze's never opened",
                  w.metrics.get("own_corpse_items") == 2 and opens == 0, f"opens {opens}: {' | '.join(lines)}")


def test_tidal_gate_no_dest():
    print("== Tidal Tomb level 1, three --leave-gate: the easiest one's menu without Totem -> the next easiest, through "
          "it ==")
    # user 2026-10-31: "if its time to leave it could leave by the easiest gate to get to"; the golden gate 0x4003D7B7's
    # menu was never opened live [INFERENCE: Totem on it], so the leave must cope with a menu that lacks it
    from agent_link import Abort
    sc = load("tidal_tomb")
    sc["spawns"] = []
    start = (6680, 2064, -18)
    sc["player"]["start"] = list(start)
    for g in sc["gates"]:
        if tuple(g["at"][:2]) == (6685, 2064):
            g["destinations"] = [r for r in g["destinations"] if r["name"] != "Totem"]
    w = World(sc, seed=1)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        w._teleport(p, (start[0] + d[0], start[1] + d[1], start[2]))
    loop, clock, store, patched = red_loop(w)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            try:
                res = loop.leave_by_gate("info")
            except Abort as e:
                res = {"ok": False, "error": str(e)}
    finally:
        store.close()
        simclock.uninstall(patched)
    log_ = out.getvalue()
    first = next((ln for ln in log_.splitlines() if "to the moongate at" in ln and "the easiest of 3" in ln), "")
    check("first the nearest gate, (6685, 2064)", "to the moongate at (6685, 2064): the easiest of 3" in first, first)
    check("...its menu without Totem: the next easiest of the other two",
          "the moongate at (6685, 2064): no 'Totem' on its menu; to the next easiest of 2" in log_,
          " | ".join(ln for ln in log_.splitlines() if "moongate" in ln)[-600:])
    check("...through that one to Totem", res.get("ok") and res.get("gate") in ([6652, 2095], [6642, 2062])
          and sim_cheb(w.player.pos, (6652, 2095)) > 100, f"{res} at {w.player.pos}")


def test_tidal_gate_oxygen_gump():
    print("== beside a Tidal Tomb gate, the Oxygen gump just before the gate's 500119: clicked again, through ==")
    # live 2026-12-07 22:32:15.56 (hunt-20261207-203111-7d4e, level 2): the heal potion; 15.95 the server's Oxygen gump
    # (every 6 s under water); 15.98 the gate's double-click, 16.04 "You must wait to perform another action.". The
    # click's wait took the Oxygen gump for the gate's answer, no second click: "recall home failed (moongate: no
    # 'Moongate Destinations' menu at (6896, 1993))", the run aborted (its escape took the gate 1 s later)
    from agent_link import Abort
    sc = load("tidal_tomb")
    sc["spawns"] = []
    start = (6684, 2064, -18)
    sc["player"]["start"] = list(start)
    w = World(sc, seed=1)
    for p, d in zip(w.pets(), ((-1, 1), (1, 1))):
        w._teleport(p, (start[0] + d[0], start[1] + d[1], start[2]))
    loop, clock, store, patched = red_loop(w)
    real, tick, late = w._dclick, clock.on_advance, []

    def dclick(s):
        it = w.items.get(s)
        if it and it.get("kind") == "gate" and not late:
            w.last_use_t = w.t                                       # the potion just before
            w.oxygen_gump_due = None
            w._oxygen_gump(w.sc["oxygen"])                           # the Oxygen gump now...
            late.append((w.t + 0.2, s))     # ...the gate's answer after the next read (live 0.06 s, a read between)
            return
        real(s)

    def advance(now):
        tick(now)
        if late and late[0] is not None and now >= late[0][0]:
            s, late[0] = late[0][1], None
            real(s)
    w._dclick, clock.on_advance = dclick, advance
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            try:
                res = loop.leave_by_gate("info")
            except Abort as e:
                res = {"ok": False, "error": str(e)}
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the gate's 500119 read, clicked again, through to Totem (before: 'no Moongate Destinations menu')",
          late and res.get("ok") and "'You must wait to perform another action.'; clicking it again" in out.getvalue()
          and sim_cheb(w.player.pos, (6685, 2064)) > 100,
          f"{res} at {w.player.pos}: " + " | ".join(ln for ln in out.getvalue().splitlines() if "moongate" in ln)[-400:])


def test_no_escape_on_death_or_stop():
    print("== no escape after a death or a `ctl stop`: the run ends where it stands ==")
    from agent_link import WalkFailed

    def dies(orig, mover, *a, **k):
        w = mover.link.world
        w.hurt(w.player, 1000, None, kind="bleed")
        raise WalkFailed("no route")

    def stopped(orig, mover, *a, **k):
        raise KeyboardInterrupt
    for name, fake in (("a death", dies), ("ctl stop", stopped)):
        code, out, w, js, evs = main_in_sim(MAUS2_STUCK, walk_to=fake)
        check(f"{name}: exit 1, no escape, no recall", code == 1 and "escaping home" not in out
              and w.metrics["recalls"] == 0 and not js and not evs,
              f"exit {code} recalls {w.metrics['recalls']}: "
              + " | ".join(ln for ln in out.splitlines() if "ABORTED" in ln or "stopped" in ln)[-300:])


def w_enter_via():
    from sim.scenario import load
    return load()["runner"]["enter_via"]


def test_soul_jar():
    print("== Field of Souls: with an empty soul jar, walk to an eerie corpse and fill it there; no jar, no walk ==")
    import json
    import soul_jar
    from sim.scenario import load as load_sc
    corpse_at = (5266, 654)                                   # 6 route steps south of FLOOR
    out = {}
    for jar in (True, False):
        sc = load_sc()
        sc["spawns"] = []
        sc["player"]["start"] = [FLOOR[0], FLOOR[1], 0]
        if jar:
            sc["loadout"]["items"].append({"serial": 0x6FFF0001, "graphic": soul_jar.EMPTY_JAR_GRAPHIC, "amount": 2,
                                           "kind": "soul_jar"})
        w = World(sc, seed=1)
        corpse = w.eerie_corpse(*corpse_at)
        loop, clock, store, patched = hurt_loop(w, w.player.hits_max)
        filled_at = None
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                for _ in range(12):
                    loop.tick()
                    clock.advance(0.5)
                    if w.metrics.get("soul_jars") and filled_at is None:
                        filled_at = sim_cheb(w.player.pos, corpse_at)
                st = loop.state()
                me = loop.me(st)
                out[jar] = {"filled": [s for s, _ in soul_jar.filled_jars(st["world"], me)],
                            "empty": sum(it.get("amount") or 1 for _, it in soul_jar.empty_jars(st["world"], me)),
                            "corpse_seen": f"0x{corpse:08X}" in st["world"]["items"], "at": filled_at,
                            "dist": sim_cheb(w.player.pos, corpse_at),
                            "events": [json.loads(r[0]) for r in store.con.execute(
                                "SELECT data FROM job_events WHERE kind='soul_jar'")]}
                if jar:                                                         # a fight on (the pets engaged),
                    loop.engaged = 0x00300099                                   # back at the fight spot:
                    w.eerie_corpse(*corpse_at)                                  # one 6 tiles off...
                    far = loop.soul_corpse(loop.state(), walk=False)
                    near = w.eerie_corpse(*w.player.pos[:2])                    # ...and one on our tile
                    pick = loop.soul_corpse(loop.state(), walk=False)
                    out["fight"] = (far, pick[0] if pick else None, near, sim_cheb(w.player.pos, corpse_at))
        finally:
            store.close()
            simclock.uninstall(patched)
    got = out[True]
    ev = got["events"][0] if got["events"] else {}
    check("with a jar: one filled jar in the pack, one empty left, the corpse gone, filled within the fill range",
          len(got["filled"]) == 1 and got["empty"] == 1 and not got["corpse_seen"]
          and got["at"] is not None and got["at"] <= soul_jar.FILL_RANGE, str({k: got[k] for k in got if k != "events"}))
    check("...a soul_jar job event: filled, the spirit's name, the corpse's tile",
          len(got["events"]) == 1 and ev.get("filled") is True and ev.get("spirit") == "Karin Winckel"
          and ev.get("at", [])[:2] == list(corpse_at), str(got["events"]))
    check("no jar: no walk to the corpse, it stays", out[False]["dist"] >= 6 and out[False]["corpse_seen"]
          and not out[False]["events"], str(out[False]["dist"]))
    f = out["fight"]
    check("a fight on: only an eerie corpse within reach without a step", f[0] is None and f[1] == f[2] and f[3] > 2,
          str(f))


def test_soul_jar_guards():
    print("== an eerie corpse: no walk while the pets fight; the walk stops short of the idle monsters around it ==")
    # live 2026-10-20 18:22:07-27 (hunt-20261020-181726-433a): the pets fighting a shadowguard beside him, Logan walked
    # 16 steps alone to an eerie corpse at (5179, 680) with an idle vampire countess, a corpsebride and a vampire bat
    # by it: the jar filled at 74/100, then 100 -> 0 in 13 s with the pets 15 tiles behind
    import soul_jar
    from sim.scenario import load as load_sc
    corpse_at = (5179, 680)
    out = {}
    for case in ("pets fighting", "monsters by the corpse"):
        sc = load_sc()
        group = [{"key": "vampire countess", "at": [5177, 682, 25]}, {"key": "corpsebride", "at": [5176, 678, 25]},
                 {"key": "vampire bat", "at": [5175, 682, 25]}]
        wolf = [{"key": "shade wolf", "at": [5199, 683, 25]}]
        sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in (wolf if case == "pets fighting" else group)]
        sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
        sc["player"]["start"] = [5197, 682, 0]
        sc["loadout"]["items"].append({"serial": 0x6FFF0001, "graphic": soul_jar.EMPTY_JAR_GRAPHIC, "amount": 1,
                                       "kind": "soul_jar"})
        w = World(sc, seed=7)
        corpse = w.eerie_corpse(*corpse_at)
        loop, clock, store, patched = hurt_loop(w, w.player.hits_max)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                if case == "pets fighting":
                    m = next(m for m in w.mobs.values() if m.kind == "monster")
                    gr = next(p for p in w.pets() if p.name == "GraveRobber")
                    m.x, m.y = gr.x + 1, gr.y
                    m.target, m.threat = gr.serial, {gr.serial: 50}
                    w._warm(m, True)
                    w.hurt(gr, 5, m)
                    clock.advance(0.5)
                    st = loop.state()
                    out[case] = (loop.patrol_hold(st), loop.soul_corpse(st))
                else:
                    st = loop.state()
                    pick = loop.soul_corpse(st)
                    loop.fill_soul_jar(*pick)
                    st = loop.state()
                    out[case] = (pick[0] == corpse, sim_cheb(w.player.pos, corpse_at), w.metrics.get("soul_jars", 0),
                                 corpse in loop.jar_later, loop.soul_corpse(st))
        finally:
            store.close()
            simclock.uninstall(patched)
    hold, pick = out["pets fighting"]
    check("the pets fighting beside us: no walk to a corpse 18 tiles off", hold is not None and pick is None,
          f"hold {hold!r} pick {pick}")
    picked, dist, filled, later, again = out["monsters by the corpse"]
    check("monsters by the corpse: the walk stops short, no jar filled there, the corpse waits",
          picked and dist > soul_jar.FILL_RANGE + 2 and not filled and later and again is None,
          f"picked {picked} dist {dist} filled {filled} deferred {later} picked again {again}")


def test_soul_jar_defer():
    print("== an eerie corpse whose walk waited for a monster to come: tried after a kill, and at once within reach ==")
    # live 2026-10-20 23:02:03-23:04:10 (hunt-20261020-225836-002b): the walk stopped "vampire bat in sight at 10 tiles:
    # letting it come; the corpse waits 120 s"; the bat died at 23:02:15, and at 23:03:21 Logan looted a corpsebride one
    # tile from the eerie corpse, still not tried; the user filled the jar by hand
    import soul_jar
    from sim.scenario import load as load_sc
    corpse_at = (5266, 654)                                   # 6 route steps south of FLOOR
    sc = load_sc()
    sc["spawns"] = []
    sc["player"]["start"] = [FLOOR[0], FLOOR[1], 0]
    sc["loadout"]["items"].append({"serial": 0x6FFF0001, "graphic": soul_jar.EMPTY_JAR_GRAPHIC, "amount": 1,
                                   "kind": "soul_jar"})
    w = World(sc, seed=1)
    corpse = w.eerie_corpse(*corpse_at)
    loop, clock, store, patched = hurt_loop(w, w.player.hits_max)
    pull_check = loop.team.pull_check
    out = {}

    def defer():
        loop.team.pull_check = lambda s: "vampire bat in sight at 10 tiles: letting it come"
        try:
            if (pick := loop.soul_corpse(loop.state())) is not None:      # still deferred: nothing to walk to
                loop.fill_soul_jar(*pick)
        finally:
            loop.team.pull_check = pull_check
        return loop.soul_corpse(loop.state())
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out["deferred"] = defer()
            loop.on_kill(loop.state(), 0x003331F4, {"name": "a vampire bat"})
            pick = loop.soul_corpse(loop.state())
            out["after a kill"] = pick[0] if pick else None
            out["deferred again"] = defer()
            w._teleport(w.player, (corpse_at[0] + 1, corpse_at[1], w.player.z))
            clock.advance(0.3)
            pick = loop.soul_corpse(loop.state(), walk=False)
            out["within reach"] = pick[0] if pick else None
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the walk's hold defers the corpse", out["deferred"] is None and out["deferred again"] is None, str(out))
    check("...a kill since: the corpse is tried again", out["after a kill"] == corpse
          and "a kill since: trying it again" in buf.getvalue(), str(out))
    check("...deferred but within FILL_WALK_R (a fight on): tried at once", out["within reach"] == corpse, str(out))



def test_transfixed_walk():
    print("== transfixed on a retreat: the walk waits the hold out, then goes; no 'too many blocked moves' ==")
    # live 2026-10-20 19:23:23.04-34.15 (hunt-20261020-183232-1def): "The creature overpowers your will and transfixes
    # you!" as a retreat began at (5180, 680); 21 denied steps in 7 s, "ABORTED: too many blocked moves (21)", Logan
    # left on Maus 3 (alive). The hold ended 11.1 s after it began ("You are no longer hindered.")
    import loop_hunt
    from agent_link import Abort
    w = world_with([], seed=7, start=(5197, 682))
    loop, clock, store, patched = hurt_loop(w, 100)
    err, took, blocked = None, None, None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            w.transfix_player(11.1)
            clock.advance(0.2)
            loop.state()
            t0 = loop_hunt.time.monotonic()
            b0 = loop.mover.blocked_count
            try:
                loop.mover.walk_to(lambda: (5190, 682), 0, "retreat", urgent=True, max_moves=21, max_route=21)
            except Abort as e:
                err = str(e)
            took = loop_hunt.time.monotonic() - t0
            blocked = loop.mover.blocked_count - b0
    finally:
        store.close()
        simclock.uninstall(patched)
    check("arrived after the hold (>= 10 s), no Abort, no blocked move counted",
          err is None and took >= 10 and blocked == 0 and sim_cheb(w.player.pos, (5190, 682)) == 0,
          f"err {err!r} took {took:.1f} s blocked {blocked} at {w.player.pos} denied {w.metrics['denied_steps']}")


def test_career_junctures():
    print("== a career's run reports its own junctures, not its earlier runs' (pets left behind counted once) ==")
    import tempfile
    import memory
    from sim import run as simrun
    # batch 252bed2 (144 x 20 min, seed 17): "runs with a pet left behind" 4 = 2 events; seed 70's (career 22, run 1)
    # counted again in seeds 101 and 132 (runs 2 and 3), whose own runs left none
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    m = memory.Memory(db)
    m.juncture("hunt", "pet_left_behind", "Pets not with us after the recall (gate): GraveRobber", "urgent", {})
    m.close()
    with contextlib.redirect_stdout(io.StringIO()):
        r = simrun.run_once(1, ["--vet-range", "5"], minutes=0.2, at_hunt=True, db=db)
    left = [j for j in r["junctures"] if j["kind"] == "pet_left_behind"]
    check("the earlier run's pet_left_behind not in this run's junctures", not left and r["outcome"] != "crashed",
          f"{left} {r['outcome']} {r.get('error')}")


def test_walk_failed_carries_on():
    print("== a walk in the hunt fails: carry on from there; after WALK_FAIL_MAX more, the leave home ==")
    # live 2026-10-20 19:23:30 (hunt-20261020-183232-1def): a retreat's "too many blocked moves" ended the run on
    # Maus 3; Logan and both pets died standing there by 19:30 with no runner
    import loop_hunt
    w = world_with([], seed=7, start=(5197, 682))
    loop, clock, store, patched = hurt_loop(w, 100)
    res, buf = None, io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop.args.crawl, loop.crawl = False, None
            loop.to_spot = lambda: None
            loop.fight_spot = (5197, 600)              # no route there: every "back to the spot" fails
            try:
                loop.hunt()
                res = "returned"
            except Exception as e:
                res = f"raised {type(e).__name__}: {e}"
    finally:
        store.close()
        simclock.uninstall(patched)
    fails = buf.getvalue().count("a walk failed:")
    check("each failed walk carried on, then the planned leave home: the run ends there, not in the dungeon",
          res == "returned" and fails == loop_hunt.WALK_FAIL_MAX + 1 and "LEAVING by the moongate" in buf.getvalue()
          and sim_cheb(w.player.pos, (5197, 682)) > 100, f"{res}; {fails} failed walks; at {w.player.pos}")

def _banshee_on_us(seed=3):
    """A banshee 6 tiles south of FLOOR in war mode on the player, standing where it is; the pets on Follow."""
    w = world_with([{"key": "banshee", "at": [FLOOR[0], FLOOR[1] + 6, 0]}], seed=seed)
    b = next(m for m in w.mobs.values() if m.key == "banshee")
    pl = w.player
    b.target, b.threat, b.next_step = pl.serial, {pl.serial: 50}, 1e9
    w._warm(b, True)
    casts = []
    orig = w._cast

    def cast(m, tgt, ranged):
        casts.append((round(w.t, 2), m.serial))
        orig(m, tgt, ranged)
    w._cast = cast
    return w, b, pl, casts


def _run_to_cast(w, b, limit=10.0):
    while b.cast is None and w.t < limit:
        w.run_until(w.t + 0.1)
    return b.cast is not None


def _trace_to_tmp(w, label="test"):
    import tempfile
    from sim import trace
    p = os.path.join(tempfile.mkdtemp(prefix="sim_trace_"), f"{label}.trace.jsonl.gz")
    return trace.Tracer(w, p, label=label, seed=0), p


def test_armor():
    print("== Logan's armor (docs/SIM.md 'Player armor'): a melee hit loses AR/300-AR/150 of the wiki melee x k; the suit's AR "
          "and the Command tier ==")
    from sim import armor
    from sim.scenario import player_armor
    s = {"base": "platemail", "quality": "exceptional", "material": "verite", "aspect": "command"}
    check("Logan's live suits: no aspect 88, Command tier 13 130, tier 14 133, with the +15 buff 148 (0x11 status)",
          [armor.suit_ar({**s, "aspect_tier": t}) for t in (None, 13, 14)] == [88, 130, 133]
          and armor.suit_ar({**s, "aspect_tier": 14, "extra": 15}) == 148)
    w = world_with([{"key": "shade wolf", "at": [FLOOR[0] + 1, FLOOR[1], 0]}])
    spec, k = w.sc["creatures"]["shade wolf"], w.sc["defaults"]["player_melee_k"]
    lo, hi = 40 * k, 50 * k                          # the wiki's shade wolf: 40-50
    check("the scenario's suit: AR 133", w.player.ar == 133, str(w.player.ar))
    hits = {}
    for ar in (0, 86, 133):
        w.player.ar = ar
        hits[ar] = [w._melee_on(w.player, spec) for _ in range(4000)]
    check("no armor: the wiki melee x k as it is", all(lo <= h <= hi for h in hits[0]),
          f"{min(hits[0]):.1f}-{max(hits[0]):.1f}")
    check("AR 133: between x(1 - 133/150) of the least and x(1 - 133/300) of the most",
          all(lo * (1 - 133 / 150) - 1e-9 <= h <= hi * (1 - 133 / 300) + 1e-9 for h in hits[133]),
          f"{min(hits[133]):.1f}-{max(hits[133]):.1f}")
    ratio = (sum(hits[133]) / len(hits[133])) / (sum(hits[86]) / len(hits[86]))
    check("the mean hit at AR 133 over AR 86 is the rule's (1 - 133/200) / (1 - 86/200) = 0.59",
          abs(ratio - 0.588) < 0.03, f"{ratio:.3f}")
    w.player.ar = 133
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    check("a pet's melee doesn't meet Logan's armor: the gravebug-referenced numbers",
          all(spec["melee"][0] <= w._melee_on(gb, spec) <= spec["melee"][1] for _ in range(200)))
    sc = load()
    sc["player"]["armor"]["suit"]["aspect_tier"] = 10
    a10 = player_armor(sc)
    sc["player"]["armor"]["ar"] = 60
    check("Command tier 10 instead of 14: AR 50 x 2.45 = 123; an explicit `ar` (run.py --armor) wins over the suit's",
          a10["ar"] == 123 and player_armor(sc)["ar"] == 60, str(a10))
    from sim import pets
    pets.select(sc)                                  # the pets at the suit's tier 10 (run.py --aspect-tier)
    sc["spawns"] = []
    sc["player"]["start"] = [FLOOR[0], FLOOR[1], 0]
    w10 = World(sc, seed=1)
    gb10 = next(p for p in w10.pets() if p.name == "GraveRobber")
    d14 = {p.name: p.spec["dr_static"] for p in w.pets()}
    check("the pets' follower resistance at tier 10: 6 % less (the Command aspect's 5 % + 1.5 % a tier)",
          all(abs(d14[p.name] - p.spec["dr_static"] - 0.06) < 1e-9 for p in w10.pets()),
          str({p.name: round(d14[p.name] - p.spec["dr_static"], 4) for p in w10.pets()}))
    taken = []
    for ww, g in ((w, gb), (w10, gb10)):
        g.hits = before = g.hits_max
        ww.hurt(g, 100, None, "wail")
        taken.append(before - g.hits)
    check("a 100 wail (no armor) on the gravebug: more at tier 10 than at tier 14", taken[1] > taken[0], str(taken))
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r = simrun.run_once(1, [], minutes=0.2, at_hunt=True, armor={"aspect_tier": "off", "ar": None})
    sc = load()
    sc["player"]["armor"]["suit"]["aspect_tier"] = None          # what --aspect-tier off sets
    pets.select(sc)
    off = {p["name"]: p for p in sc["pets"]}
    cmd = 0.05 + 0.015 * 14                                      # the Command aspect's damage and resistance at 14
    check("--aspect-tier off (out of arcane essence, live 2026-10-25 21:16-23:17): the suit's AR without its bonus, 88; "
          "the pets lose the tier-14 Command damage and resistance (0.26 each) and attack slower",
          r["outcome"] == "done" and r["player_ar"] == 88
          and all(abs(p.spec["dmg_static"] - off[p.name]["dmg_static"] - cmd) < 1e-9
                  and abs(p.spec["dr_static"] - off[p.name]["dr_static"] - cmd) < 1e-9
                  and off[p.name]["period"] > p.spec["period"] for p in w.pets()),
          f"{r['outcome']} {r.get('error')} AR {r.get('player_ar')} "
          + str({n: (round(o['dmg_static'], 3), round(o['dr_static'], 3), o['period']) for n, o in off.items()}))


def test_tamer_scan_rows():
    print("== sim/tamer_scan.py reads the codex's and the bestiary's perk rows: gems = rank, points 0/1/3/5 ==")
    from sim import tamer_scan as ts
    # Healer's Codex page 1, session 150 seq 4485 (2026-10-17 22:06:15), its first three rows verbatim
    layout = ("{ text 70 59 2655 0 18 0 1 0 0 0 }{ text 130 40 2655 1 18 0 1 0 0 0 }{ text 130 62 2550 2 18 0 1 0 0 0 }"
              "{ button 160 64 2118 2117 1 0 100 }{ tooltip 0 3 }{ text 130 84 149 4 18 0 1 0 0 0 }"
              "{ button 300 86 2118 2117 1 0 200 }{ text 70 159 2655 0 18 0 1 0 0 0 }{ text 130 140 2655 5 18 0 1 0 0 0 }"
              "{ text 130 162 2550 2 18 0 1 0 0 0 }{ button 160 164 2118 2117 1 0 101 }{ tooltip 0 6 }"
              "{ text 130 184 149 4 18 0 1 0 0 0 }{ button 300 186 2118 2117 1 0 201 }{ tilepic 43 251 3617 }"
              "{ tilepic 65 251 3617 }{ tilepic 87 251 3617 }{ text 70 276 63 7 18 0 1 0 0 0 }"
              "{ text 130 250 63 8 18 0 1 0 0 0 }{ text 130 272 2550 2 18 0 1 0 0 0 }{ button 160 272 2118 2117 1 0 102 }"
              "{ tooltip 0 9 }")
    lines = ["0 Pts", "Combat Medic", "Info", "Patients receive a (2% / 6% / 10%) bonus to damage resistance over the "
             "next 15 seconds (cannot stack).", "Spend 1 Pts to Raise Tier", "Immunize", "Patients for the next 15 seconds "
             "have a (20% / 60%/  100%) chance for new poisons to apply at 1 level lower. New bleed and disease effects "
             "will be applied at (8% / 24% / 40%) reduced damage (cannot stack).", "5 Pts", "Overheal", "An additional "
             "(8% / 24% / 40%) of healing amounts are applied to patient divided over the next 3 seconds."]
    rows = ts.codex_rows(layout, lines)
    check("codex: Combat Medic tier 0 (0 points), Immunize 0, Overheal tier 3 (3 gems, 5 points)",
          rows == [{"perk": "Combat Medic", "points": 0, "tier": 0}, {"perk": "Immunize", "points": 0, "tier": 0},
                   {"perk": "Overheal", "points": 5, "tier": 3}], str(rows))
    # Taming Bestiary, Nightmare/Fire Attack page 3/11, session 194 seq 360634 (2026-10-25 11:49:24), rows 1-3
    layout = ("{ tilepic 53 38 55046 }{ tilepic 73 38 55046 }{ text 70 71 63 0 18 0 1 0 0 0 }"
              "{ text 130 35 63 1 18 0 1 0 0 0 }{ text 130 57 2550 2 18 0 1 0 0 0 }{ button 160 59 2118 2117 1 0 100 }"
              "{ tooltip 0 3 }{ text 130 79 149 4 18 0 1 0 0 0 }{ button 300 81 2118 2117 1 0 200 }"
              "{ tilepic 63 113 55046 }{ text 70 146 63 5 18 0 1 0 0 0 }{ text 130 110 63 6 18 0 1 0 0 0 }"
              "{ text 130 132 2550 2 18 0 1 0 0 0 }{ button 160 134 2118 2117 1 0 101 }{ tooltip 0 7 }"
              "{ text 130 154 149 4 18 0 1 0 0 0 }{ button 300 156 2118 2117 1 0 201 }{ text 70 204 2655 8 18 0 1 0 0 0 }"
              "{ text 130 185 2655 9 18 0 1 0 0 0 }{ text 130 207 2550 2 18 0 1 0 0 0 }"
              "{ button 160 209 2118 2117 1 0 102 }{ tooltip 0 10 }{ text 130 229 149 11 18 0 1 0 0 0 }"
              "{ button 300 231 2118 2117 1 0 202 }")
    lines = ["3 Pts", "Lethality", "Info", "Follower Damage have a (6% / 18% / 30%) chance to inflict +100% Damage, "
             "otherwise will inflict (4% / 12% / 20%) additional Damage.", "Spend 2 Pts to Raise Tier", "1 Pts",
             "Menagerie", "Follower Damage increased by ((1.5% / 4.5% / 7.5%) * Different Types of Followers Controlled "
             "By Player). Healing Amounts increased by ((1% / 3% / 5%) * Different Types of Followers Controlled By "
             "Player).", "0 Pts", "Mutation", "Reduces cooldown length of Cooldown Abilities by (1.5 / 4.5 / 7.5) "
             "seconds. Follower Damage increased by (5% / 15% / 25%) if follower does not have a Cooldown Ability.",
             "Spend 1 Pts to Raise Tier"]
    rows = ts.bestiary_rows(layout, lines)
    check("bestiary: Lethality rank 2 (2 gems, 3 points), Menagerie 1, Mutation 0",
          [(r["perk"], r["cross"], r["points"], r["rank"]) for r in rows]
          == [("Lethality", False, 3, 2), ("Menagerie", False, 1, 1), ("Mutation", False, 0, 0)], str(rows))
    # Phoenix/Gravebug Tank, session 124 seq 9014: its fourth row, a cross perk
    layout = ("{ tilepic 63 263 55046 }{ text 70 296 1256 0 18 0 1 0 0 0 }{ text 130 260 1256 11 18 0 1 0 0 0 }"
              "{ text 130 282 2550 2 18 0 1 0 0 0 }{ button 160 284 2118 2117 1 0 103 }{ tooltip 0 12 }"
              "{ text 130 304 149 4 18 0 1 0 0 0 }")
    lines = ["1 Pts", "Tolerance", "Info", "", "Spend 2 Pts to Raise Tier", "0 Pts", "Trample", "",
             "Spend 1 Pts to Raise Tier", "[Cross] Ambush", "", "[Cross] Beast Sting", ""]
    rows = ts.bestiary_rows(layout, lines)
    check("bestiary: '[Cross] Beast Sting' rank 1 is the cross perk Beast Sting",
          rows == [{"perk": "Beast Sting", "cross": True, "points": 1, "rank": 1}], str(rows))
    try:
        ts.bestiary_rows(layout.replace("{ tilepic 63 263 55046 }", "{ tilepic 63 263 55046 }{ tilepic 83 263 55046 }"),
                         lines, "test")
        refused = False
    except ValueError:
        refused = True
    check("a row whose gems and points disagree (2 gems, 1 point) is a ValueError", refused)


def test_pet_aggro_setting():
    print("== a pet's Aggro setting (the Guide's Abilities page) decides its draw; a preset pins the one it played with ==")
    from sim import pets
    from sim import tamer_scan as ts
    # AlaFlambe's Abilities page, 2026-10-28 18:25:23 (seq 2385) and after the toggle 18:25:27, top row verbatim
    head = ("{ text 10 0 149 0 18 0 1 0 0 0 }{ text 69 28 149 1 18 0 1 0 0 0 }{ button 47 61 2223 2223 1 0 3 }"
            "{ tilepichue 64 45 39892 HUE }{ button 105 61 2224 2224 1 0 4 }{ text 140 28 149 2 18 0 1 0 0 0 }"
            "{ button 144 61 2223 2223 1 0 5 }{ tilepic 165 57 TILE }{ button 216 61 2224 2224 1 0 6 }")
    lines = ["Guide", "Aggro", "Combat Distance"]
    got = [ts.settings_view(head.replace("HUE", h).replace("TILE", tl), lines)
           for h, tl in (("2104", "3643"), ("2117", "45320"))]
    check("Abilities page: grey 2104 off and 3643 ranged, red 2117 on and 45320 melee",
          got == [{"aggro": False, "combat_distance": "ranged"}, {"aggro": True, "combat_distance": "melee"}], str(got))
    check("a Values page isn't an Abilities page", ts.settings_view("{ text 75 150 149 1 18 0 1 0 0 0 }",
                                                                    ["Guide", "Min Taming"]) is None)
    t = pets.load_tamer()
    none = {tab: {} for tab in pets.TABS}
    on = pets.build_pet("AlaFlambe", t, none, "command", 14, ["AlaFlambe"],
                        settings={"aggro": True, "combat_distance": "melee"})
    off = pets.build_pet("AlaFlambe", t, none, "command", 14, ["AlaFlambe"],
                         settings={"aggro": False, "combat_distance": "ranged"})
    # Combat Distance moves no cast: live she cast from where she stood on 'All Kill' on either (docs/SIM.md "Pets:
    # where they fight from")
    check("the phoenix with aggro on draws as the gravebug (4.0), off 0.1; on melee or ranged she casts from 12",
          (on["threat_x"], on["ranged"]["range"], off["threat_x"], off["ranged"]["range"]) == (4.0, 12, 0.1, 12),
          str((on["threat_x"], on["ranged"]["range"], off["threat_x"], off["ranged"]["range"])))
    sc = load()
    pets.select(sc, "phoenix_gravebug")
    check("phoenix_gravebug plays AlaFlambe as it was 10-12..10-25 (aggro off, ranged) whatever its Guide says now",
          [(p["name"], p["threat_x"]) for p in sc["pets"]] == [("GraveRobber", 4.0), ("AlaFlambe", 0.1)],
          str([(p["name"], p["threat_x"]) for p in sc["pets"]]))


def test_party_validation():
    print("== a team and a bestiary loadout are refused with the reason: slots, points, unknown names ==")
    import json
    import tempfile
    from sim import pets
    t = pets.load_tamer()

    def err(fn):
        try:
            fn()
        except ValueError as e:
            return str(e)
        return None

    def tab_file(data):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(data, f)
        f.close()
        return f.name
    got = {"slots": err(lambda: pets.parse_team("AlaFlambe, NightmareA", t)),
           "pet": err(lambda: pets.parse_team("GraveRobber,Fluffy", t)),
           "twice": err(lambda: pets.parse_team("graverobber,GraveRobber", t)),
           "points": err(lambda: pets.parse_bestiary(tab_file(
               {"attack": {"Lethality": 3, "Immolate": 3, "Primal": 3, "Pelt": 3, "Cornered": 1}}), t)),
           "perk": err(lambda: pets.parse_bestiary(tab_file({"tank": {"Bogus": 1}}), t)),
           "own_cross": err(lambda: pets.parse_bestiary(tab_file({"tank": {"[Cross] Hearty": 1}}), t)),
           "cross": err(lambda: pets.parse_bestiary(tab_file({"tank": {"[Cross] Lethality": 3, "[Cross] Pelt": 1}}), t)),
           "loadout": err(lambda: pets.parse_bestiary("Fortres", t))}
    want = {"slots": "team takes 6 control slots, max 5", "pet": "unknown pet 'Fluffy' (pets: GraveRobber, ",
            "twice": "pet 'GraveRobber' twice", "points": "bestiary attack: 21 points, max 20",
            "perk": "bestiary tank: unknown perk 'Bogus'", "own_cross": "bestiary tank: [Cross] 'Hearty' is a tank perk",
            "cross": "bestiary tank: 6 cross points, max 5", "loadout": "unknown loadout 'Fortres' (loadouts: "}
    check("each refusal names its reason", all((got[k] or "").startswith(v) for k, v in want.items()),
          str({k: v for k, v in got.items() if not (v or "").startswith(want[k])}))
    names, preset = pets.parse_team("nightmare_fire", t)
    check("a preset gives its pets, tank first", names == ["NightmareA", "NightmareB", "a searing imp"]
          and preset == "nightmare_fire", str(names))
    sc = load()
    pets.select(sc, "GirthyEarthy, a tidal mantis")
    check("pets named without a preset take the scenario team's loadout; Phoenix/Gravebug's Utility tab empty (the user: "
          "no utility pet in that team): the mantis without perks, no warning",
          sc["party"]["bestiary"] == "Phoenix/Gravebug" and sc["party"]["warnings"] == []
          and next(p for p in sc["pets"] if p["name"] == "a tidal mantis")["perks"] == {}, str(sc["party"]["warnings"]))
    t = pets.load_tamer(sc["tamer"]["character"])            # the cached copy select reads
    tabs = t["bestiary"]["loadouts"]["Phoenix/Gravebug"]
    known, tabs["utility"] = tabs["utility"], None          # as if never captured and not known
    try:
        sc = load()
        pets.select(sc, "GirthyEarthy, a tidal mantis")
    finally:
        tabs["utility"] = known
    check("a tab never captured and not known: no perks for that class and a warning",
          sc["party"]["warnings"] == ["Phoenix/Gravebug utility tab not captured: no perks for a tidal mantis"]
          and next(p for p in sc["pets"] if p["name"] == "a tidal mantis")["perks"] == {}, str(sc["party"]["warnings"]))
    sc = load()
    pets.select(sc, "nightmare_fire", None, ["nightmareb=14"])
    nb = next(p for p in sc["pets"] if p["name"] == "NightmareB")
    lv = {p["name"]: p["level"] for p in sc["pets"]}
    check("--pet-level: NightmareB at 14 (502 hits), the others at their Guide's", nb["hits"] == 502
          and sc["party"]["levels"] == lv and lv["NightmareB"] == 14
          and lv["NightmareA"] == t["guide"]["NightmareA"]["level"], str(sc["party"]["levels"]))
    got = [err(lambda a=a: pets.parse_levels([a], t)) for a in ("Bogus=3", "GraveRobber=16", "GraveRobber=x")]
    check("--pet-level refused: an unknown pet, a level past 15 or not a number",
          got[0].startswith("unknown pet 'Bogus'") and all("a level 1-15" in g for g in got[1:]), str(got))


def test_pet_builds():
    print("== the pets' hits by the wiki level table at the levels of the live hit bars; the phoenix takes the "
          "gravebug-measured numbers through its own armor and resist ==")
    import random
    import statistics
    from sim import pets
    t = pets.load_tamer()
    none = {tab: {} for tab in pets.TABS}
    want = {"GraveRobber": (15, 542), "AlaFlambe": (15, 742), "NightmareA": (14, 499), "NightmareB": (14, 502),
            "a searing imp": (14, 341), "fireminion": (15, 367), "GirthyEarthy": (14, 986), "a tidal mantis": (11, 652)}
    hits = {n: pets.build_pet(n, t, none, "command", 14, [n], level=lv)["hits"] for n, (lv, _) in want.items()}
    check("hits: the Guide's x (1 + 10 % a level to 10, 5 % past it); live bars ~1000, ~480, 331-343, 352-363",
          hits == {n: h for n, (_, h) in want.items()}, str(hits))
    sc = load()
    pets.select(sc, "phoenix_gravebug", "Phoenix/Gravebug 2026-10-15")    # the loadout of the live ratios
    gb, ph = sc["pets"]
    ref, rng = sc["pet_ref"]["default"], random.Random(1)

    def mean(spec, dt):
        return statistics.fmean(pets.taken_factor(spec, pets.REF_TANK, dt, rng, ref, True) for _ in range(20000))
    phys, spell = mean(ph, "physical") / mean(gb, "physical"), mean(ph, "spell") / mean(gb, "spell")
    check("phoenix : gravebug on a monster's melee 1.6-1.85 (live 1.7), on its spells 0.72-0.88 (live 0.79; the "
          "gravebug's Tank-tab resistance puts the model near 0.86)", 1.6 <= phys <= 1.85 and 0.72 <= spell <= 0.88,
          f"{phys:.3f} {spell:.3f}")
    check("the supplies reach 5 (2 + Without Borders tier 3)", sc["vet"]["range"] == 5, str(sc["vet"]["range"]))


def test_anchors_pinned():
    print("== a rescan after a loadout or level change moves the pets, not the live anchors (k_dmg, the phoenix's own "
          "factor, k_speed, the reference pets) ==")
    import copy
    from sim import pets
    from sim.scenario import load as load_sc
    caches = (pets.load_tamer, pets.k_dmg, pets.k_speeds)
    real_load = pets.load_tamer
    before = (pets.k_dmg(), pets.k_override("AlaFlambe"), dict(pets.k_speeds()), load_sc()["pet_ref"]["default"])
    t2 = copy.deepcopy(real_load())
    pg = t2["bestiary"]["loadouts"]["Phoenix/Gravebug"]
    # live 2026-10-25 21:01-21:03: the Attack tab reset and refilled without its cross perks; the Tank tab redone too
    pg["attack"] = {**pg["attack"], "perks": {"Immolate": 2, "Lethality": 1, "Mutation": 2, "Pelt": 2, "Primal": 3}}
    pg["tank"] = {**pg["tank"], "perks": {"Survival": 3, "Hearty": 3, "Guardians": 3}}
    for n in t2["guide"]:
        t2["guide"][n]["level"] = 15                         # every pet at the top level
    for c in caches:
        c.cache_clear()
    pets.load_tamer = lambda character="logan_wolf": t2
    try:
        after = (pets.k_dmg(), pets.k_override("AlaFlambe"), dict(pets.k_speeds()), load_sc()["pet_ref"]["default"])
        sc = load_sc()
        af = next(p for p in sc["pets"] if p["name"] == "AlaFlambe")
        nb = pets.build_pet("NightmareB", t2, {tab: {} for tab in pets.TABS}, "command", 14, ["NightmareB"])
    finally:
        pets.load_tamer = real_load
        for c in caches:
            c.cache_clear()
    check("the anchors and the default reference pet unchanged", after == before, f"{before[:2]} -> {after[:2]}")
    check("...while the phoenix carries tonight's perks (no Swarm, Hunting Party, Breaker) and NightmareB, measured at "
          "1.60 s at level 14, is faster at 15",
          set(af["perks"]) == {"Immolate", "Lethality", "Mutation", "Pelt", "Primal"} and nb["period"] < 1.60 - 0.01,
          f"{sorted(af['perks'])} {nb['period']:.3f}")


def test_pet_mitigation():
    print("== a plain cast meets the target's magic resist; Spellburn and Epic Barrage are physical against half its armor "
          "(#4271, #4259) ==")
    import random
    import statistics
    from sim import pets
    sc = load()
    pets.select(sc, "phoenix_gravebug", "Phoenix/Gravebug 2026-10-15")
    af = sc["pets"][1]
    eb = next(a for a in af["abilities"] if a["name"] == "Epic Barrage")

    def barrage(tgt):
        rng = random.Random(5)
        return statistics.fmean(n for _ in range(3000) for n, _ in pets.ability_numbers(af, eb, tgt, pets.REF_CASTER, rng))

    def cast(tgt):
        rng = random.Random(5)
        return statistics.fmean(pets.spell_numbers(af, tgt, pets.REF_CASTER, rng)[0][0][0] for _ in range(6000))
    bare, resistant, armored = barrage({"armor": 0, "magic_resist": 0}), barrage({"armor": 0, "magic_resist": 200}), \
        barrage({"armor": 120, "magic_resist": 0})
    want = (1 - 60 / 200) / 1.15         # half of 120 at the rule's mean; nothing left to ignore: +15 % (#11687)
    check("Epic Barrage: magic resist 200 changes nothing; armor 120 keeps the share of half of it (0.61 of the bare)",
          abs(resistant / bare - 1) < 1e-9 and abs(armored / bare - want) < 0.02, f"{resistant / bare:.3f} {armored / bare:.3f}")
    r = cast({"armor": 0, "magic_resist": 100}) / cast({"armor": 0, "magic_resist": 200})
    check("a plain cast: magic resist 100 against 200 (Breaker's 10 off) keeps 0.775 / 0.525 of it",
          abs(r - 0.775 / 0.525) < 0.03, f"{r:.3f}")


def test_pet_cast_reach():
    print("== a caster on 'All Kill' casts from where it stands within 12 whatever its Combat Distance; on 'All Patrol' "
          "it takes the monster by the spot 6 off on its way ==")
    # live (docs/SIM.md "Pets: where they fight from"): on 'All Kill' AlaFlambe on Combat Distance "melee" cast from
    # where she stood (115 of 116 within 12), from 13-17 off once 11-12 off (19 of 22); after the runner's 'All Patrol'
    # her first cast came 6 from the monster (median, n=80), 4 from the spot: 16:24:35-39 to (7156, 2144) by the giant
    # combustive zoa, from (7156, 2140), 5 off it. Before, the simulator's AlaFlambe on "melee" cast from beside it.
    def first_cast(w, af, zoa, secs=12.0):
        link, clock = link_for(w)
        for _ in range(int(secs / 0.2)):
            if af.cast is not None or af.serial in zoa.damage_by:
                return sim_cheb(af.pos, zoa.pos), af.pos[:2]
            clock.advance(0.2)
        return None, af.pos[:2]
    zoa_at = [7153, 2144, -50]
    w = tidal_world((7164, 2146), [{"key": "giant combustive zoa", "at": zoa_at}], z=-50, team="phoenix_incubus")
    zoa = next(o for o in w.mobs.values() if o.kind == "monster")
    zoa.hits = zoa.hits_max = 10 ** 6
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    for p in w.pets():
        p.x, p.y, p.mode = 7165, 2146, "stay"
    af.mode, af.kill = "kill", zoa.serial
    d_kill, at_kill = first_cast(w, af, zoa)
    check("'All Kill' at the zoa 12 off: the phoenix (Combat Distance melee) casts from where she stands",
          d_kill == 12 and at_kill == (7165, 2146), f"first cast {d_kill} off from {at_kill}")
    w = tidal_world((7164, 2146), [{"key": "giant combustive zoa", "at": zoa_at}], z=-50, team="phoenix_incubus")
    zoa = next(o for o in w.mobs.values() if o.kind == "monster")
    zoa.hits = zoa.hits_max = 10 ** 6
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    for p in w.pets():
        p.x, p.y, p.mode = 7165, 2146, "stay"
    af.mode, af.patrol = "patrol", (7156, 2144)
    d_pat, at_pat = first_cast(w, af, zoa)
    check("'All Patrol' to 3 off the idle zoa: she takes it 6 off on her way and casts from there, short of the spot",
          d_pat == 6 and sim_cheb(at_pat, (7156, 2144)) > 1, f"first cast {d_pat} off from {at_pat}")


def test_kdmg_barding():
    print("== k_dmg compares the live median with model hits under the barding live had (Provocation song, discord) ==")
    import copy
    from sim import pets
    real = pets.load_tamer
    t2 = copy.deepcopy(real())
    t2["anchors"]["damage"]["barding"] = {"multipliers": {"1": 1}}
    k = pets.k_dmg()
    for c in (pets.load_tamer, pets.k_dmg):
        c.cache_clear()
    pets.load_tamer = lambda character="logan_wolf": t2
    try:
        k_plain = pets.k_dmg()
    finally:
        pets.load_tamer = real
        for c in (pets.load_tamer, pets.k_dmg):
            c.cache_clear()
    check("without the barding the factor would be 1.2-1.3x higher (107 hits x 1.169, 91 x 1.364)",
          1.2 <= k_plain / k <= 1.3, f"{k:.4f} {k_plain:.4f}")


def test_parity_team():
    print("== parity.py: one team's live visits only, up to --until; another team's death stays with its visit; the kill "
          "time ratio weighs each type by its live kills ==")
    import json
    import random
    import tempfile
    import memory
    from sim import parity
    db = os.path.join(tempfile.mkdtemp(prefix="parity_"), "harness.db")
    store = memory.Memory(db)
    ours, theirs = {"0x000DDEFE": "GraveRobber", "0x0026EF56": "AlaFlambe"}, {"0x000DDEF7": "NightmareB"}
    rows = [(1000, 2000, ours), (2100, 3000, theirs), (3100, 4000, ours)]
    with store.con:
        for a, b, p in rows:
            store.con.execute("INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES('hunt',?,?,?,1)",
                              (a, b, json.dumps({"style": "pets", "t_start": a, "t_end": b, "pets": p,
                                                 "spot": [5230, 700]})))
        for t, kind, d in ((1500, "fight", {"name": "a shade wolf", "fight_s": 5, "outcome": "kill"}),
                           (2500, "death", {"cause": "shade wolf"}),
                           (2600, "fight", {"name": "a bound soul", "fight_s": 9, "outcome": "kill"})):
            store.con.execute("INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) "
                              "VALUES(?, 'hunt', ?, 0, 5230, 700, ?, 1)", (t, kind, json.dumps(d)))
    store.close()
    visits, fights = parity.live_visits(db, 0, 1, [0, 0, 0, 0], until=3050, pets={0x000DDEFE, 0x0026EF56},
                                        dungeon=[[5150, 600, 5760, 760]])
    check("ours up to --until: one visit, its fight, no death (the other team's death 500 s after its end)",
          [v["t_start"] for v in visits] == [1000] and not visits[0]["_deaths"]
          and [f["name"] for f in fights] == ["a shade wolf"], f"{[(v['t_start'], v['_deaths']) for v in visits]} {fights}")
    kr = parity.kill_ratio({"a": [10] * 6, "b": [20] * 12}, {"a": [5] * 6, "b": [20] * 12}, random.Random(1))
    check("kill ratio: (0.5^6 x 1^12)^(1/18) = 0.794", abs(kr[0] - 0.5 ** (1 / 3)) < 1e-9 and kr[3] == 2, str(kr))


def test_perk_conditions():
    print("== the bestiary's conditions as the World sees them: Cornered, Pelt, Aggression; the codex's Triage ==")
    from sim import pets
    w = world_with([{"key": "shade wolf", "at": [FLOOR[0] + 3, FLOOR[1], 0]}], team="earth_fire",
                   bestiary="Random 2026-10-24")             # pinned: a later change to Random doesn't move the ranks
    w.t = 100.0
    mon = next(m for m in w.mobs.values() if m.kind == "monster")
    fm = next(p for p in w.pets() if p.name == "fireminion")
    corn, pelt = fm.spec["pv"]["Cornered"], fm.spec["pv"]["Pelt"]
    fm.x, fm.y = mon.x - 2, mon.y
    fm.hurt_by = {mon.serial: w.t - 5}
    hot = pets.damage_bonus(fm.spec, w._pet_ctx(fm, mon))
    fm.hurt_by = {mon.serial: w.t - 15}
    cold = pets.damage_bonus(fm.spec, w._pet_ctx(fm, mon))
    check("Cornered (Random, rank 1): hurt by a creature 5 s ago +7 %, 15 s ago +4 %",
          abs(hot - cold - (corn["dmg_cond"] - corn["dmg"])) < 1e-9 and (corn["dmg_cond"], corn["dmg"]) == (0.07, 0.04),
          f"{hot:.3f} {cold:.3f}")
    fm.x = mon.x - 5
    far = pets.damage_bonus(fm.spec, w._pet_ctx(fm, mon))
    check("Pelt (rank 2): its target 5 tiles off +21 %, 2 tiles off +12 %",
          abs(far - cold - (pelt["dmg_cond"] - pelt["dmg"])) < 1e-9 and (pelt["dmg_cond"], pelt["dmg"]) == (0.21, 0.12),
          f"{far:.3f} {cold:.3f}")
    w = world_with([{"key": "shade wolf", "at": [FLOOR[0] + 3, FLOOR[1], 0]}], bestiary="Phoenix/Gravebug 2026-10-15")
    w.t = 100.0
    mon = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    agg = gb.spec["pv"]["Aggression"]
    none = (pets.damage_bonus(gb.spec, w._pet_ctx(gb, mon)), pets.dr(gb.spec, w._pet_ctx(gb, mon)))
    gb.hurt_by = {mon.serial: w.t - 2, mon.serial + 1: w.t - 8}
    two = (pets.damage_bonus(gb.spec, w._pet_ctx(gb, mon)), pets.dr(gb.spec, w._pet_ctx(gb, mon)))
    check("Aggression (rank 2): two creatures on it in 10 s: +9 % damage and +3 % resistance each; none: +12 % damage",
          abs(two[0] - none[0] - (2 * agg["dmg_per"] - agg["dmg"])) < 1e-9 and abs(two[1] - none[1] - 2 * agg["dr_per"]) < 1e-9
          and (agg["dmg_per"], agg["dr_per"], agg["dmg"]) == (0.09, 0.03, 0.12), f"{none} {two}")
    gb.hurt_by = {}
    gb.x, gb.y = w.player.x + 1, w.player.y
    base = pets.dr(gb.spec, w._pet_ctx(gb))
    w.vet_end = w.t + 3.0
    ch = pets.dr(gb.spec, w._pet_ctx(gb))
    gb.hits = gb.hits_max * 0.30
    low = pets.dr(gb.spec, w._pet_ctx(gb))
    check("Triage (tier 3): +15 % resistance during a channel within the supplies' reach, +30 % below 33 % hits",
          abs(ch - base - 0.15) < 1e-9 and abs(low - base - 0.30) < 1e-9, f"{base:.3f} {ch:.3f} {low:.3f}")


def test_dreamlull():
    print("== the incubus' Dreamlull: 15 % x Primal of its landed casts hex the target (25 a slot x Scour, its magic resist "
          "off for every caster) and hinder it 1 s a slot (no step, swing or cast); less on a creature of difficulty 100+ ==")
    import random
    from sim import pets
    sc = load()
    pets.select(sc, "phoenix_incubus")
    ph, bus = sc["pets"]
    pv = bus["pv"]
    rng, low = random.Random(3), {"armor": 25, "magic_resist": 25, "difficulty": 50}
    effs = [e for _ in range(20000) for e in pets.spell_numbers(bus, low, pets.REF_CASTER, rng)[1] if e[0] == "dreamlull"]
    want = 0.15 * (1 + pv["Primal"]["passive"])
    p = effs[0][1] if effs else {}
    check(f"a proc on {want:.0%} of the casts (15 % x (1 + Primal's {pv['Primal']['passive']:.0%}))",
          abs(len(effs) / 20000 - want) < 0.012, f"{len(effs)} of 20000")
    check("...each a hex of 25 x (1 + Scour's amount) for 15 s and a 1 s hinder (1 slot)",
          p.get("hex") == 25 * (1 + pv["Scour"]["amount"]) and p.get("seconds") == 15 and p.get("hinder_s") == 1, str(p))
    hard = next((e[1] for _ in range(200) for e in pets.spell_numbers(bus, {**low, "difficulty": 190}, pets.REF_CASTER,
                                                                       rng)[1] if e[0] == "dreamlull"), {})
    check("on difficulty 190 both x (1 - 70 % x 90 / 900) = 0.93 (#5947)",
          abs(hard.get("hinder_s", 0) - 0.93) < 1e-9 and abs(hard.get("hex", 0) - p.get("hex", 0) * 0.93) < 1e-9, str(hard))
    r = random.Random(1)
    keep = (pets.spell_mitigation(ph, {"magic_resist": 50}, r, 50.0), pets.spell_mitigation(ph, {"magic_resist": 250}, r, 200.0),
            pets.spell_mitigation(bus, {"magic_resist": 200}, random.Random(2), 150.0),
            pets.spell_mitigation(bus, {"magic_resist": 200}, random.Random(2)))
    check("a hex takes the resist off every caster's spell: 50 hexed 50 keeps all; at most 150 off with Breaker's (#4223)",
          keep[0] == 1.0 and keep[1] < 1.0 and abs(keep[2] - keep[3]) > 1e-9
          and abs(keep[2] - pets.spell_mitigation(bus, {"magic_resist": 200}, random.Random(2), 100.0)) < 1e-12, str(keep))
    w = world_with([{"key": "shade wolf", "at": [FLOOR[0] + 1, FLOOR[1], 0]}], team="phoenix_incubus")
    mon = next(m for m in w.mobs.values() if m.kind == "monster")
    b = next(m for m in w.pets() if m.name == "Bussin")
    for m in w.pets():
        m.mode, m.target = "stay", None
        m.x, m.y = w.player.x - 15, w.player.y          # out of the fight
    w.run_until(1.0)
    mon.target, mon.next_think, mon.next_swing = w.player.serial, 1e9, w.t
    w._pet_effects(b, mon, [("dreamlull", {"hex": 50.0, "seconds": 15, "hinder_s": 1.0})])
    t0, due, at = w.t, mon.next_swing, mon.pos
    w.run_until(t0 + 0.9)
    held = (mon.next_swing == due, mon.pos == at)
    w.run_until(t0 + 1.2)
    check("hindered 1 s beside Logan with its swing due: no swing in 0.9 s, the swing at its end",
          held == (True, True) and mon.next_swing > due, f"{held} next swing {due:.2f} -> {mon.next_swing:.2f}")
    mon.x, mon.y, mon.path = w.player.x + 4, w.player.y, []
    mon.next_step = w.t
    w._pet_effects(b, mon, [("dreamlull", {"hex": 50.0, "seconds": 15, "hinder_s": 1.0})])
    t0, at = w.t, mon.pos
    w.run_until(t0 + 0.9)
    still = mon.pos == at
    w.run_until(t0 + 1.5)
    check("...4 tiles off on Logan: rooted 1 s, then it closes in", still and mon.pos != at, f"{at} -> {mon.pos}")
    ctx = w._pet_ctx(w.pets()[0], mon)
    check("the hex (50) is on it for the phoenix's casts too", ctx.target_hex == 50.0, str(ctx.target_hex))


def test_opportunity_punishment():
    print("== Opportunity and Punishment by the gump's text: for the incubus (hinder, hex) their conditions, for a "
          "species without them the flat damage ==")
    from sim import pets
    t = pets.load_tamer()
    perks = {"Opportunity": 3, "Punishment": 2}
    ph = pets.build_pet("AlaFlambe", t, {"attack": perks}, "command", 14, ["AlaFlambe"])
    bus = pets.build_pet("Bussin", t, {"utility": perks}, "command", 14, ["Bussin"])
    hot, cold = pets.HitCtx(hinder_10s=True), pets.HitCtx()
    check("the phoenix (no hinder, no hex): +25 % and +15 % flat, hindered or not; no number at a hex's end",
          abs(pets.damage_bonus(ph, cold) - 0.40) < 1e-9 and abs(pets.damage_bonus(ph, hot) - 0.40) < 1e-9
          and pets.punishment(ph) == 0.0, f"{pets.damage_bonus(ph, cold):.3f} {pets.damage_bonus(ph, hot):.3f}")
    check("the incubus: Opportunity +100 % only within 10 s of its hinder on the target, else 0; Punishment no bonus",
          abs(pets.damage_bonus(bus, hot) - 1.00) < 1e-9 and abs(pets.damage_bonus(bus, cold)) < 1e-9,
          f"{pets.damage_bonus(bus, hot):.3f} {pets.damage_bonus(bus, cold):.3f}")
    check("...Punishment: DamageMax x 1.5 when its hex ends", abs(pets.punishment(bus) - bus["damage_max"] * 1.5) < 1e-9,
          f"{pets.punishment(bus):.1f} of max {bus['damage_max']:.1f}")
    w = world_with([{"key": "shade wolf", "at": [FLOOR[0] + 3, FLOOR[1], 0]}], team="phoenix_incubus")
    w.run_until(1.0)
    mon = next(m for m in w.mobs.values() if m.kind == "monster")
    b = next(m for m in w.pets() if m.name == "Bussin")
    for m in w.pets():
        m.mode, m.target = "stay", None
        m.x, m.y = w.player.x - 15, w.player.y          # out of the fight: no cast of its own refreshes the hex
    b.hindered = {mon.serial: w.t - 5}
    near = w._pet_ctx(b, mon).hinder_10s
    b.hindered = {mon.serial: w.t - 11}
    check("the World: a hinder 5 s ago counts, 11 s ago not", near and not w._pet_ctx(b, mon).hinder_10s)
    b.spec = {**b.spec, "pv": {**b.spec["pv"], "Punishment": {"punish": 1.5, "dmg": 0.15}}}
    mon.hits = mon.hits_max = 1e6
    hurts = _log_hurts(w)
    w._pet_effects(b, mon, [("dreamlull", {"hex": 50.0, "seconds": 15, "hinder_s": 1.0})])
    t0 = w.t
    w.run_until(t0 + 15.3)
    pun = [h for h in hurts if h[1] is mon and h[2] == "punishment"]
    check("...its hex ends 15 s on: one Punishment number on the monster", len(pun) == 1 and abs(pun[0][0] - t0 - 15) < 0.2
          and mon.hex == 0.0, f"{[(h[0], h[3]) for h in pun]} hex from {t0:.1f}")


def test_vet_codex():
    print("== the supplies' heal: the wiki's formula x Specialist and Without Borders x the pet's healing perks; "
          "Overheal 40 % more in 3 ticks ==")
    from sim import pets
    w = world_with([], team="nightmare_fire")
    link, clock = link_for(w)
    nb = next(p for p in w.pets() if p.name == "NightmareB")
    for p in w.pets():
        p.mode = "stay"
        p.x, p.y = (w.player.x + 1, w.player.y) if p is nb else (w.player.x + 9, w.player.y)
    nb.hits = round(nb.hits_max * 0.3)                  # room for the heal and its Overheal
    over = _log_overhead(w)
    vet = next(s for s, it in w.items.items() if it.get("kind") == "vet")
    link.send(actions.dclick(vet))
    clock.advance(10.0)
    link._pump()
    plus = [(t, int(x[1:])) for t, s, x in over if s == nb.serial and x.startswith("+")]
    sk = w.sc["vet"]["skill"]
    f = sk["veterinary"] / 100 * (1 + 0.2 * sk["lore"] / 100) * 0.75 * (1 + 0.40 + 0.10) * pets.heal_mult(nb.spec)
    ok = len(plus) >= 4
    first, ticks = (plus[0], plus[1:4]) if ok else ((0, 0), [])
    check("one patient: Vet/100 x U(80, 120) x (1 + 0.2 x Lore/100) x 75 % x (1 + 40 % + 10 %) x its perks "
          f"({80 * f:.0f}-{120 * f:.0f})", ok and 80 * f - 1 <= first[1] <= 120 * f + 1, str(plus))
    check("then Overheal: 3 ticks 1, 2 and 3 s after, 40 % of the heal in all (± 2 %)",
          ok and [round(t - first[0]) for t, _ in ticks] == [1, 2, 3]
          and 0.38 <= sum(n for _, n in ticks) / first[1] <= 0.42, str(plus))


def test_team_run():
    print("== run.py --team: another team hunts (the runner with three pets) ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r = simrun.run_once(1, [], minutes=0.2, at_hunt=True, team="nightmare_fire")
    check("the team, its loadout and its three pets in the summary",
          r["outcome"] == "done" and r["team"] == ["NightmareA", "NightmareB", "a searing imp"]
          and r["bestiary"] == "Nightmare/Fire" and set(r["pets_end"]) == {"NightmareA", "NightmareB", "a searing imp"},
          f"{r['outcome']} {r['error']} {r.get('team')} {r.get('bestiary')} {r.get('pets_end')}")


def test_cast_then_flight():
    print("== a monster's spell: its cast animation, cast_s standing, the 0xC0 effect, the hit flight_s later ==")
    w, b, pl, casts = _banshee_on_us()
    hurts = _log_hurts(w)
    link, clock = link_for(w)
    clock.advance(8.0)
    link._pump()
    r = b.spec["ranged"]
    first = next((h[0] for h in hurts if h[1] is pl and h[2] == "spell"), None)
    start = casts[0][0] if casts else None
    anim = [e for e in link.events if e["ev"] == "animation" and e["serial"] == b.serial]
    eff = [e for e in link.events if e["ev"] == "effect" and e["source"] == b.serial and e["target"] == pl.serial]
    check("the first spell hit comes cast_s + flight_s after the cast began",
          first is not None and start is not None and first - start >= r["cast_s"][0] + r["flight_s"][0] - 1e-9,
          f"cast {start} hit {first} (cast_s {r['cast_s']}, flight_s {r['flight_s']})")
    check("...its cast animation and (with an effect) the moving effect from it to us reached the client",
          anim and anim[0]["action"] == r["cast_action"] and (bool(eff) if r.get("effect") else not eff),
          f"{len(anim)} animations, {len(eff)} effects, effect {r.get('effect')}")


def test_cast_lost_out_of_range():
    print("== a cast whose target is out of range at its release is lost; the next one every_s later ==")
    from sim import trace
    w, b, pl, casts = _banshee_on_us()
    hurts = _log_hurts(w)
    tracer, p = _trace_to_tmp(w)
    ok = _run_to_cast(w, b)
    t0 = w.t
    w._teleport(pl, w.sc["recall"]["rows"][0]["at"])
    w.run_until(w.t + 6.0)
    tracer.close({})
    lost = [e for e in trace.read(p) if e["k"] == "e" and e["e"] == "cast_lost" and e["by"] == b.serial]
    spells = [h for h in hurts if h[1] is pl and h[2] == "spell" and h[0] >= t0]
    every = b.spec["ranged"]["every_s"]
    check("no spell hit after the teleport, the cast lost as out of range, the next one >= 0.85 every_s later",
          ok and not spells and lost and lost[0]["why"] == "range"
          and b.next_swing >= lost[0]["t"] + 0.85 * every - 0.01,
          f"cast {ok} at {t0}, hits after {spells}, lost {lost[:1]}, next swing {b.next_swing:.2f}")


def test_cast_not_interrupted():
    print("== damage on a caster doesn't break its cast: the spell still lands ==")
    w, b, pl, casts = _banshee_on_us()
    b.cd["dematerialize"] = 1e9                # its own reply to a hit is another matter (a cancel as 'hidden')
    hurts = _log_hurts(w)
    ok = _run_to_cast(w, b)
    end = b.cast[0] if ok else None
    w.hurt(b, 1, pl)
    still = b.cast is not None
    w.run_until(w.t + 4.0)
    spells = [h for h in hurts if h[1] is pl and h[2] == "spell"]
    check("the cast runs on through the hit and its spell lands on us", ok and still and spells and spells[0][0] >= end,
          f"cast until {end}, still casting after the hit {still}, spell hits {[(h[0], h[3]) for h in spells]}")


def test_trace_roundtrip():
    print("== a trace rebuilds the world's records at its end; a key every 10 s; its hurt events are the world's ==")
    from sim import trace
    w, b, pl, casts = _banshee_on_us()
    b.spec = {**b.spec, "ranged": {**b.spec["ranged"], "damage": [1, 2]}}   # no death in 30 s
    hurts = _log_hurts(w)
    tracer, p = _trace_to_tmp(w)
    w.run_until(30.0)
    last = (tracer.mobs, tracer.w, tracer.items)
    tracer.close({})
    lines = trace.read(p)
    st = trace.state_at(lines, w.t)
    keys = [ln["t"] for ln in lines if ln["k"] == "key"]
    gaps = [round(b2 - a, 2) for a, b2 in zip(keys, keys[1:])]
    evs = [(e["t"], e["v"], e["kind"], e["n"]) for e in lines if e["k"] == "e" and e["e"] == "hurt"]
    world = [(t, v.serial, kind, n) for t, v, kind, n in hurts if n > 0]
    check("state_at(end) is the tracer's last records", (st["mobs"], st["w"], st["items"]) == last,
          f"{len(st['mobs'])} mobiles, {len(st['items'])} items")
    check("...a key line every 10 s", len(keys) >= 4 and all(abs(g - 10.0) <= 0.11 for g in gaps), f"keys at {keys}")
    check("...its hurt events are the world's hurts", evs == world and len(evs) > 0, f"{len(evs)} vs {len(world)}")


def test_trace_no_side_effects():
    print("== a traced run is the untraced one (the tracer draws nothing, sees nothing, sends nothing) ==")
    import tempfile
    from sim import run as simrun
    p = os.path.join(tempfile.mkdtemp(prefix="sim_trace_"), "t.trace.jsonl.gz")
    keys = ("kills", "player_damage_taken", "deaths", "sim_s")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        a = simrun.run_once(3, [], minutes=3, at_hunt=True)
        b = simrun.run_once(3, [], minutes=3, at_hunt=True, trace=p)
    check("same kills, damage on us, deaths and game time with and without the trace",
          {k: a[k] for k in keys} == {k: b[k] for k in keys} and os.path.getsize(p) > 0,
          f"{ {k: a[k] for k in keys} } vs { {k: b[k] for k in keys} }")


TIDAL_L1 = (6653, 2097)       # Tidal Tomb: the recall arrival on level 1, 2 tiles from the golden moongate
TIDAL_L2 = (6943, 2004)       # ...level 2's arrival (under water: the scenario's `oxygen`)
TIDAL_L3 = (7162, 2221)       # ...level 3's arrival, 11 tiles from its Recovery Dolphin (7164, 2210)


def tidal_world(start, spawns=(), seed=1, z=None, team=None):
    sc = load("tidal_tomb")
    if team:
        from sim import pets
        pets.select(sc, team, None)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z if z is not None else {TIDAL_L1: -16, TIDAL_L3: -50}.get(start, -38)]
    return World(sc, seed=seed)


def test_scenario_inherit():
    print("== a scenario's `inherit`: the base's blocks it lacks, a dict it has updated by its own, a missing key refused; "
          "the instrument quality played: the child's over the base's, an unknown one refused ==")
    import json
    import tempfile
    d = tempfile.mkdtemp(prefix="sim_inherit_")
    kb = {"creatures": {"rat": {"name": "a rat", "hits": 10, "melee_damage": [1, 2], "ai": "melee"}}}
    base = {"evidence": {"kb": "kb.json", "observed": "none.json"}, "player": {"name": "Logan", "start": [1, 1, 0]},
            "pets": [{"name": "Rex"}], "defaults": {"a": 1, "b": 2}, "spawns": [],
            "bard": {"skill": 149, "instrument": "fine", "instrument_bonus": {"fine": 20, "plain": 0},
                     "difficulty": "bard.json"}}
    child = {"evidence": {"kb": "kb.json", "observed": "none.json"}, "player": {"start": [9, 9, 0]},
             "defaults": {"b": 3}, "spawns": [],
             "inherit": {"from": "base", "keys": ["player", "pets", "defaults", "bard"]}}
    bad = {**child, "inherit": {"from": "base", "keys": ["vet"]}}
    played = {**child, "bard": {"instrument": "plain"}}
    unknown = {**child, "bard": {"instrument": "golden"}}
    fit = {"kinds": {"discord": {"types": {}, "median_d": 50.0}}}
    for name, data in (("kb", kb), ("base", base), ("child", child), ("bad", bad), ("played", played),
                       ("unknown", unknown), ("bard", fit)):
        with open(os.path.join(d, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
    sc = load("child", d)
    check("the base's player name with the child's start; the base's pets; defaults merged child over base",
          sc["player"] == {"name": "Logan", "start": [9, 9, 0]} and sc["pets"] == [{"name": "Rex"}]
          and sc["defaults"] == {"a": 1, "b": 3} and sc["bard"]["skill"] == 149, str(sc["player"]))
    try:
        load("bad", d)
        refused = False
    except ValueError:
        refused = True
    check("a key the base doesn't have is refused", refused)
    b = load("played", d)["bard"]
    check("the child's instrument over the base's, the base's qualities and skill kept",
          b["instrument"] == "plain" and b["instrument_bonus"] == {"fine": 20, "plain": 0} and b["skill"] == 149, str(b))
    try:
        load("unknown", d)
        refused = False
    except ValueError:
        refused = True
    check("an instrument quality not in instrument_bonus is refused", refused)


def test_chain_links():
    print("== Mastery Chain links as an input (--links): the spec and the game's limits; the effective barding skill "
          "sets the chance, the durations and the songs by the live rules ==")
    import copy
    from sim import chain

    def err(spec):
        try:
            chain.parse(spec)
            return ""
        except ValueError as e:
            return str(e)
    cur = chain.parse("current, effective_barding=10:silver")
    check("'current' keeps Logan's other links; a type named replaces his (10 silver Effective Barding: +37.5)",
          cur["follower_damage"] == chain.current()["follower_damage"]
          and cur["effective_barding"] == {"n": 10, "total": 37.5}, str(cur))
    mixed = chain.parse("Follower Damage=2+4:gold")
    check("a wiki name; materials add per link (2 bronze + 4 gold Follower Damage: +16 %, as Logan's six)",
          abs(mixed["follower_damage"]["total"] - 0.16) < 1e-9 and mixed["follower_damage"]["n"] == 6, str(mixed))
    got = {s: err(s) for s in ("effective_barding=11", "effective_barding=10, follower_damage=10, gold_drop=10, "
                               "healing_received=1", "bogus=1", "damage dealt by player=1", "follower_damage=1:platinum",
                               "follower_damage")}
    check("refused: 11 of a type, 31 links, an unknown type, an unmodelled one (with why), a bad material, no count",
          "allows 10" in got["effective_barding=11"] and "holds 30" in got[next(k for k in got if "gold_drop" in k)]
          and "unknown link type" in got["bogus=1"] and "doesn't fight" in got["damage dealt by player=1"]
          and "material" in got["follower_damage=1:platinum"] and "TYPE=N" in got["follower_damage"], str(got))
    sc = load()
    check("Logan's effective barding: 80 skill + supremely melodious 25 + his six links' 19.5 (the gump 2026-12-12)",
          bard_eff(sc) == 124.5, str(bard_eff(sc)))
    # the live answers (bard_observed durations): discord 71 s at E 118, 86 s on a provoked one; peace 43 s on a
    # discorded one, 36 s on another; at E 123 discord 74 s, peace on a discorded one 45 s
    want = {("discord", 118): 71, ("discord", 143): 86, ("peace", 143): 43, ("peace", 118): 36, ("provoke", 118): 36,
            ("discord", 123): 74, ("peace", 148): 45, ("discord", 108): 65, ("peace", 133): 40}
    secs = {k: bard_secs(sc, *k) for k in want}
    check("durations as live: ceil(60 or 30 x E / 100)", secs == want, str(secs))
    long = copy.deepcopy(sc)
    chain.apply(long, "current, barding_durations=10:gold")
    check("10 gold Barding Effect Durations links: +45 %", bard_secs(long, "discord", 123) == 108,
          str(bard_secs(long, "discord", 123)))
    more = copy.deepcopy(sc)
    chain.apply(more, "current, effective_barding=10")
    gain = bard_chance(more, "discord", "shade wolf", bard_eff(more)) - bard_chance(sc, "discord", "shade wolf",
                                                                                   bard_eff(sc))
    check("10 bronze Effective Barding links (+30) for his six (+19.5): +10.5 points of chance at a shade wolf",
          abs(gain - 0.105) < 1e-9 and bard_eff(more) == 135, f"{gain:.4f} at E {bard_eff(more)}")
    texts = []
    for quality, shown in (("eminently melodious", "16.9%"), ("supremely melodious", "18.4%")):
        s2 = copy.deepcopy(sc)
        chain.apply(s2, "effective_barding=6")       # the six bronze (+18) of the live prints (2026-10-15..26)
        play(s2, quality)
        w = World(s2, seed=1)
        w._sys = texts.append
        w._song("discord")
        texts.append(shown)
    check("the song prints 15 % x E / 100 cut to a tenth: 16.9 % at E 113, 18.4 % at E 123 (live)",
          f"({texts[1]}" in texts[0] and f"({texts[3]}" in texts[2], str(texts))


def test_tidal_oxygen():
    print("== Tidal Tomb: 732 s under water, then -5 every 6 s down to 66 % and no lower (pets 5 %); level 1 refills ==")
    w = tidal_world(TIDAL_L2)
    hurts = _log_hurts(w)
    pl = w.player
    w.run_until(731.0)
    check("no oxygen damage in the first 732 s (live 2026-10-24: 19:52:11 under, 20:04:23 the first)",
          not any(k == "oxygen" for _, _, k, _ in hurts))
    w.run_until(800.0)
    on_us = [(t, n) for t, v, k, n in hurts if k == "oxygen" and v is pl]
    gaps = [round(b[0] - a[0], 2) for a, b in zip(on_us[:7], on_us[1:7])]
    floor = 0.66 * pl.hits_max
    check("from 732 s, 5 every 6 s (no song cuts it) to 66 %, the 7th only down to it; then only what regenerated",
          len(on_us) >= 7 and 731.9 <= on_us[0][0] <= 732.2 and all(n == 5 for _, n in on_us[:6])
          and 1 <= on_us[6][1] <= 5 and all(g == 6.0 for g in gaps) and all(n <= 2 for _, n in on_us[7:])
          and pl.hits >= floor - 1, f"{on_us} hits {pl.hits} of {pl.hits_max}")
    first = {}
    for t, v, k, n in hurts:
        if k == "oxygen" and v.kind == "pet":
            first.setdefault(v.name, (n, v.hits_max))
    check("each pet's first is 5 % of its hits", set(first) == {p.name for p in w.pets()}
          and all(abs(n - 0.05 * mx) <= 1 for n, mx in first.values()), str(first))
    pl.x, pl.y, pl.z = TIDAL_L1[0], TIDAL_L1[1], -16
    w.run_until(805.0)
    n = len(hurts)
    w.run_until(860.0)
    check("on level 1 the oxygen is refilled: no more deprivation hits", w.under_s == 0.0
          and not any(k == "oxygen" for _, _, k, _ in hurts[n:]), f"under_s {w.under_s}")


def test_tidal_dolphin():
    print("== Tidal Tomb level 3: the Recovery Dolphin refills our oxygen within 12 tiles every ~5.25 s, not from 14 ==")
    # live 2026-10-26 22:47:51-22:48:11: refills every ~5.2 s at 10-12 tiles from it; none at 13+ (all three captures)
    for where, d, near in (((7164, 2214), 4, True), ((7172, 2198), 12, True), ((7178, 2196), 14, False)):
        w = tidal_world(TIDAL_L3)
        hurts = _log_hurts(w)
        said, orig = [], w._sys
        w._sys = lambda text: (said.append((round(w.t, 2), text)), orig(text))
        pl = w.player
        pl.x, pl.y, pl.z = where[0], where[1], -50
        w.under_s = 725.0                                   # 7 s from the deprivation
        w.run_until(40.0)
        refills = [t for t, text in said if text == "Your oxygen is refilled."]
        deprived = [t for t, v, k, n in hurts if k == "oxygen"]
        if near:
            check(f"{d} tiles from it: 'Your oxygen is refilled.' within 5.3 s, then every ~5.25 s; no deprivation",
                  bool(refills) and refills[0] <= 5.3 and all(5.1 <= b - a <= 5.4 for a, b in zip(refills, refills[1:]))
                  and not deprived and w.under_s < 5.3, f"refills {refills} deprived {deprived[:3]}")
        else:
            check(f"{d} tiles off: no refill, the deprivation from 7 s on",
                  not refills and bool(deprived) and 6.9 <= deprived[0] <= 7.2, f"refills {refills} deprived {deprived[:3]}")


def test_tidal_ooze_and_brood():
    print("== Tidal Tomb specials: a noughtilus' ooze aura (4 bursts 0.3 s apart within 2), a nest crab's broodlings ==")
    x, y = TIDAL_L1
    w = tidal_world(TIDAL_L1, [{"key": "oozing noughtilus", "at": [x + 2, y, -16]}])
    hurts = _log_hurts(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "melee": None}
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    w.run_until(30.0)
    ooze = [(t, v, n) for t, v, k, n in hurts if k == "ooze"]
    groups = []
    for t in sorted({t for t, _, _ in ooze}):
        if groups and t - groups[-1][-1] <= 0.35:
            groups[-1].append(t)
        else:
            groups.append([t])
    check("in 30 s: 2+ auras of 4 bursts 0.3 s apart, every hit on one of us within 2 tiles",
          len(groups) >= 2 and all(len(g) == 4 for g in groups[:-1])
          and all(abs(b - a - 0.3) < 0.051 for g in groups for a, b in zip(g, g[1:]))
          and all(sim_cheb(v.pos, m.pos) <= 2 for _, v, _ in ooze), f"{[[round(t, 1) for t in g] for g in groups]}")
    gaps = [round(b[0] - a[0], 1) for a, b in zip(groups, groups[1:])]
    check("...7-12 s apart", bool(gaps) and all(6.9 <= g <= 12.2 for g in gaps), str(gaps))
    w = tidal_world(TIDAL_L1, [{"key": "dungeon-nest crab", "at": [x + 2, y, -16]}])
    said = _log_overhead(w)
    crab = next(m for m in w.mobs.values() if m.kind == "monster")
    crab.hits = crab.hits_max = 100000
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    crab.target, crab.threat = gb.serial, {gb.serial: 1e6}
    most, first = 0, None
    for _ in range(900):                                    # 90 s
        w.run_until(w.t + 0.1)
        brood = [o for o in w.mobs.values() if o.alive and o.spec.get("summoner") == crab.serial]
        most = max(most, len(brood))
        if brood and first is None:
            first, first_d, first_tgt = brood[0], sim_cheb(brood[0].pos, crab.pos), brood[0].target
    digs = [t for t, s, text in said if s == crab.serial and text == "*digs*"]
    emerge = [t for t, s, text in said if first is not None and s == first.serial and text == "*emerges*"]
    check("a pincer crab '*emerges*' beside the nest crab 0.5 s (a tick) after its '*digs*', on its target",
          first is not None and first.key == "pincer crab" and first_d <= 1 and first_tgt == gb.serial
          and bool(digs) and bool(emerge) and 0.45 < emerge[0] - digs[0] < 0.65,
          f"{first and first.pos} digs {digs[:2]} emerges {emerge}")
    check("...at most 2 of its own up at once", 1 <= most <= 2, str(most))


def test_tidal_dig():
    print("== Tidal Tomb: a nest crab's Dig: '*digs*', gone at its broodling's 0.5 s, up on its target's tile 1.52-2.06 s "
          "after the dig with a number on each of us within 1 there ==")
    # live (docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out", six captures): 230 digs, back 1.52-2.06 s later
    # (median 1.76) on its target's tile 0-16 tiles off; 316 of 317 of us within 1 of it hit, 4 of 48 at 2, 0 of 99 at
    # 3-4. Live 2026-10-28 22:53:18.84 '*digs*' beside Logan, 19.35 gone, 20.38 up on his tile: -23, -22, -24
    x, y = TIDAL_L1
    w = tidal_world(TIDAL_L1, [{"key": "dungeon-nest crab", "at": [x + 6, y, -16]}])
    hurts, said = _log_hurts(w), _log_overhead(w)
    crab = next(m for m in w.mobs.values() if m.kind == "monster")
    crab.hits = crab.hits_max = 100000
    crab.spec = {**crab.spec, "melee": None, "step_s": 999.0}     # only the Dig hurts; it stays where it stands
    gb, ala = (next(p for p in w.pets() if p.name == n) for n in ("GraveRobber", "AlaFlambe"))
    w._place(gb, (x + 1, y, w.player.z), d=0)
    w._place(ala, (x - 3, y, w.player.z), d=0)
    for o in w.team():
        o.hits = o.hits_max = 100000
        if o is not w.player:
            o.mode = "stay"
    crab.target, crab.threat = w.player.serial, {w.player.serial: 1e9}
    w._warm(crab, True)
    crab.cd["brood"] = w.t + 0.2
    seen = []
    for _ in range(50):                                     # 5 s
        w.run_until(w.t + 0.1)
        seen.append((round(w.t, 2), crab.serial in w.viewing, crab.pos[:2]))
    dig = next((t for t, s, text in said if s == crab.serial and text == "*digs*"), None)
    gone = next((t for t, vis, _ in seen if dig is not None and t > dig and not vis), None)
    back = next((t for t, vis, _ in seen if gone is not None and t > gone and vis), None)
    up_at = next((p for t, _, p in seen if t == back), None)
    hits = [(round(t, 2), v.name, round(n)) for t, v, k, n in hurts if k == "burst"]
    check("'*digs*', gone (0x1D) 0.5 s later, back 1.52-2.06 s after the dig on Logan's tile 6 off",
          dig is not None and gone is not None and 0.45 <= gone - dig <= 0.6 and back is not None
          and 1.5 <= back - dig <= 2.1 and up_at == w.player.pos[:2], f"dig {dig} gone {gone} back {back} at {up_at}")
    check("...at that instant a number on Logan (18-34) and GraveRobber beside him, none on AlaFlambe 3 off; counted",
          sorted(n for _, n, _ in hits) == ["GraveRobber", "Logan Wolf"] and len({t for t, _, _ in hits}) == 1
          and all(18 <= d for _, n, d in hits if n == "Logan Wolf")
          and w.metrics.get("dig", {}).get("hits_us") == 1 and w.metrics["dig"].get("digs") == 1, f"{hits} "
          f"{w.metrics.get('dig')}")


LEAVE_L1 = (6670, 2039, 19)    # Tidal Tomb level 1: Logan's tile at the stop (live 2026-10-28 22:53:01)
SCAV_L1 = (6679, 2029, 19)     # ...the lowtide scavenger in war mode from 22:53:04.5, up the leave route's first steps


def test_tidal_leave_coming():
    print("== Tidal Tomb level 1 (live 22:53 death): a planned walk out with a lowtide scavenger coming in war mode up "
          "its route stops and the pets guard; beside it at 30 hits: the potion, then out of its large swing's reach "
          "before any vet supplies, no area peace from the walk's guard ==")
    # live 2026-10-28 22:53:01-21.9 (capture 20261028_182147; docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out"):
    # the route ran 3 steps north-east into the scavenger with the pets on follow; beside it the guard's area peace
    # (6 s), then its potion and the vet supplies on Bussin (89 %) before walk_in_fight's order; dead at 21.93
    # Since 2026-11-03 a planned leave fights the whole way (leave_fought); the coming stop is the plain walk's, after the
    # fought leg's GATE_FOUGHT_S (0: the plain walk from the start). Both: Logan 2+ from it until the pets hurt it (since
    # 2026-11-27 the guarding pets wait for it to close in, sim/world.py GUARD_ENGAGE_R: live they met monsters 2-3 from
    # Logan; before, they ran out to it and the check was 5+)
    import loop_hunt
    from agent_link import cheb
    for fought_s, line in ((0.0, r"to the moongate: lowtide scavenger in war mode \d+ tiles off coming on the way out; "
                                 r"the pets guard"),
                           (loop_hunt.GATE_FOUGHT_S, r"to the moongate: fought through")):
        w = tidal_world(LEAVE_L1[:2], [{"key": "lowtide scavenger", "at": list(SCAV_L1)}], z=LEAVE_L1[2])
        sc = next(m for m in w.mobs.values() if m.key == "lowtide scavenger")
        loop, clock, store, patched = hurt_loop(w, 100)
        loop.link.send(tamer.command("all follow me"))           # live: on follow from 22:53:01.7
        w.speech_t = -1e9                                       # ...said before the scene (no throttle on the next)
        sc.target, sc.threat = w.player.serial, {w.player.serial: 1.0}
        w._warm(sc, True)
        hurts, near, tick0 = _log_hurts(w), [], clock.on_advance

        def tick(now, tick0=tick0, sc=sc, hurts=hurts, near=near, w=w):
            tick0(now)
            if sc.alive and not any(v is sc for _, v, _, _ in hurts):
                near.append(cheb(w.player.pos, sc.pos))          # Logan to it until a pet first hurts it
        clock.on_advance = tick
        buf = io.StringIO()
        saved, loop_hunt.GATE_FOUGHT_S = loop_hunt.GATE_FOUGHT_S, fought_s
        try:
            with contextlib.redirect_stdout(buf):
                res = loop.leave_by_gate("info")
        finally:
            loop_hunt.GATE_FOUGHT_S = saved
            store.close()
            simclock.uninstall(patched)
        out = buf.getvalue()
        check(f"GATE_FOUGHT_S {fought_s:.0f}: '{line}'; Logan 2+ from it until the pets hurt it (live: 1, beside it); "
              f"through the gate alive",
              bool(re.search(line, out)) and near and min(near) >= 2 and res.get("ok") and w.player.alive,
              f"nearest {min(near) if near else None} ok {res.get('ok')} "
              f"{[ln for ln in out.splitlines() if 'moongate' in ln][:2]}")
    x, y, z = LEAVE_L1[0] + 3, LEAVE_L1[1] - 3, LEAVE_L1[2]  # live 22:53:17.5: Logan at (6673, 2036), it north of him
    w = tidal_world((x, y), [{"key": "lowtide scavenger", "at": [x, y - 1, z]}], z=z)
    sc = next(m for m in w.mobs.values() if m.key == "lowtide scavenger")
    sc.hits = sc.hits_max = 10 ** 6
    sc.spec = {**sc.spec, "step_s": 999.0}
    loop, clock, store, patched = hurt_loop(w, 31)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    w._place(gb, (x, y + 1, z), d=0)
    gb.hits = int(gb.hits_max * 0.89)
    sc.target, sc.threat = w.player.serial, {w.player.serial: 1.0}
    w._warm(sc, True)
    w._face(sc, w.player)
    w.hurt(w.player, 1, sc)
    loop.walking_out = loop.walk_out_fought = True            # as leave_by_gate's planned walk sets them
    loop.walk_hits, loop.walk_hurt_t = None, -1e9
    saved, loop_hunt.WALK_IN_FIGHT_S = loop_hunt.WALK_IN_FIGHT_S, 4.0
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            clock.advance(0.2)
            loop.walk_in_fight("to the moongate", "out")
    finally:
        loop_hunt.WALK_IN_FIGHT_S = saved
        store.close()
        simclock.uninstall(patched)
    lines = [ln.split(" ", 1)[-1] for ln in buf.getvalue().splitlines()
             if any(k in ln for k in ("heal potion", "stand-off to", "vet supplies (", "area peace", "retreating"))]
    first = [next((i for i, ln in enumerate(lines) if ln.startswith(k)), 99) for k in ("heal potion", "stand-off to",
                                                                                         "vet supplies (")]
    check("beside it at 31: 'heal potion' first, then 'stand-off to' out of its reach (AREA_R 2), the vet supplies after; "
          "no 'area peace (walking out past ...)' (before: the guard's area peace, potion and vet supplies first)",
          tamer.AREA_R.get("lowtide scavenger") == 2 and tamer.AREA_R.get("dungeon-nest crab") == 2
          and first[0] < first[1] < first[2] and not any("walking out past" in ln for ln in lines), str(lines[:5]))


TT2_CRAB = (6911, 2060, -100)    # Tidal Tomb level 2, live 2026-10-30 18:29: the giant pincer crab that pinched Logan


def test_tidal_pinch():
    print("== Tidal Tomb level 2: a giant pincer crab's pinch from 2 tiles: its number after the swing's, 'Claws pinch "
          "you in place...', Entangle 6 s (buff 20 with its end: the runner's Mover.held), no step meanwhile: the walk "
          "waits it out ==")
    # live 2026-10-30 18:29:29.14-15 (capture 20261030_175703): from (6911, 2060) on Logan at (6910, 2058), -16 then -20
    # with the text, buff 20 'Unable to Move' 6.0 s; the walk's step at 29.18 denied (docs/NOTES.md "Tidal Tomb: level 2
    # death 2026-10-30 18:29")
    import loop_hunt
    from agent_link import Abort
    w = tidal_world((6910, 2058), [{"key": "giant pincer crab", "at": list(TT2_CRAB)}], z=-100)
    crab = next(m for m in w.mobs.values() if m.kind == "monster")
    crab.hits = crab.hits_max = 10 ** 6
    sure = [{**sp, "chance": 1.0} for sp in crab.spec["specials"]]
    crab.spec = {**crab.spec, "hit_chance": 1.0, "specials": sure, "step_s": 999.0, "melee_player": [5, 5]}
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        w._place(p, (6900, 2050, -100), d=0)
        p.mode, p.next_step = "stay", 1e9
    hurts = _log_hurts(w)
    crab.target, crab.threat = w.player.serial, {w.player.serial: 1.0}
    w._warm(crab, True)
    err, took, held, ends, blocked = None, None, None, None, None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.3)
            st = loop.state()
            held = loop.mover.held(st)
            buff = (st["world"]["buffs"].get(f"0x{w.player.serial:08X}") or {}).get("20") or {}
            ends = (buff.get("ends_t") or 0) - loop_hunt.time.time()
            crab.spec = {**crab.spec, "specials": [{**sp, "chance": 0.0} for sp in sure]}   # one pinch only
            t0, b0, d0 = loop_hunt.time.monotonic(), loop.mover.blocked_count, w.metrics["denied_steps"]
            try:
                loop.mover.walk_to(lambda: (6906, 2058), 0, "retreat", urgent=True, max_moves=21, max_route=21)
            except Abort as e:
                err = str(e)
            took = loop_hunt.time.monotonic() - t0
            blocked = (loop.mover.blocked_count - b0, w.metrics["denied_steps"] - d0)
    finally:
        store.close()
        simclock.uninstall(patched)
    on_me = [(k, round(n)) for _, v, k, n in hurts if v is w.player]
    check("the crab's swing from 2 tiles, then the pinch's own number; Logan held (Mover.held) with the buff's end "
          "~6 s off; the walk waited the hold out (>= 5.5 s), no step sent or blocked, then arrived",
          [k for k, _ in on_me[:2]] == ["melee", "pinch"] and held and 5.4 <= ends <= 6.0 and err is None
          and took >= 5.5 and blocked == (0, 0) and sim_cheb(w.player.pos, (6906, 2058)) == 0,
          f"hurts {on_me[:3]} held {held} ends in {ends:.2f} s err {err!r} took {took:.1f} s blocked {blocked} at "
          f"{w.player.pos}")


TT2_LEAVE = (6901, 2050, -100)   # Tidal Tomb level 2, live 2026-10-30 18:29:25.9: Logan's tile as the walk to the gate began
TT2_PETS = (6902, 2047, -100)    # ...both pets' tile then (on guard after a biolumen shellpod)
TT2_SPAWNS = ({"key": "giant pincer crab", "at": list(TT2_CRAB)}, {"key": "voidfin", "at": [6904, 2061, -100]},
              {"key": "drowned mariner", "at": [6902, 2068, -100]}, {"key": "soulcatcher", "at": [6913, 2045, -100]})
TT2_GATE = ("--leave-gate", "6913", "2071")   # level 2's crimson gate (the live run's --leave-gate)


def test_tidal_leave_crab():
    print("== Tidal Tomb level 2 (live 2026-10-30 18:29 death): the planned walk to the gate stops short of the idle giant "
          "pincer crab by its route and steps back so a pet is the nearest of us; it wakes on the pet, Logan never "
          "pinched, seeds 1-24 ==")
    # live 18:29:25.9-34.9: "to the moongate: route 23 steps from (6901, 2050)", the pets 1-3 behind on follow; at
    # (6910, 2058) the crab 2 off struck and pinched (6 s held), the drowned mariner (-33, -25) and a voidfin (-43) woke
    # on him, dead 5.8 s into the hold. Before (loop_hunt.LEAD False, today's walk): the crab woke on Logan 22 of 24 times
    # 1-3 tiles off, Logan pinched 7 times, 1,241 on him; after: on AlaFlambe 24 of 24 with Logan 8 off, no pinch, 591
    # Since 2026-11-03 a planned leave fights the whole way (leave_fought); the lead rule is the plain walk's, after the
    # fought leg's GATE_FOUGHT_S: 0 here, the plain walk from the start
    import loop_hunt
    wakes, pinched, fails, led, dmg = [], [], [], 0, 0
    saved, loop_hunt.GATE_FOUGHT_S = loop_hunt.GATE_FOUGHT_S, 0.0
    for seed in range(1, 25):
        w = tidal_world(TT2_LEAVE[:2], TT2_SPAWNS, seed=seed, z=TT2_LEAVE[2], team="phoenix_incubus")
        crab = next(m for m in w.mobs.values() if m.key == "giant pincer crab")
        loop, clock, store, patched = hurt_loop(w, 100, TT2_GATE)
        for p in w.pets():
            w._place(p, TT2_PETS, d=0)
        hurts = _log_hurts(w)
        seen, tick0 = [], clock.on_advance

        def tick(now, crab=crab, w=w, seen=seen, tick0=tick0):
            tick0(now)
            if crab.target is not None and not seen:
                seen.append((crab.target == w.player.serial, sim_cheb(w.player.pos, crab.pos)))
        clock.on_advance = tick
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                res = loop.leave_by_gate("info")
        finally:
            store.close()
            simclock.uninstall(patched)
        wakes.append(seen[0] if seen else None)
        pinched += [seed for _, v, k, _ in hurts if v is w.player and k == "pinch"]
        dmg += sum(n for _, v, _, n in hurts if v is w.player)
        led += "for the pets to lead" in buf.getvalue()
        if not (res.get("ok") and w.player.alive and not w.player.ghost):
            fails.append((seed, res.get("error"), round(w.player.hits)))
    loop_hunt.GATE_FOUGHT_S = saved
    on_pet = sum(1 for s in wakes if s is not None and not s[0])
    check(f"'... with us in front; stopping at ... for the pets to lead' in every seed; the crab woke on a pet in each "
          f"(LEAD {loop_hunt.LEAD}); Logan never pinched, alive and through the gate (before: on Logan 22 of 24, "
          f"pinched 7 times, 1,241 on him)",
          led == 24 and on_pet == 24 and not pinched and not fails,
          f"led {led} on a pet {on_pet} wakes {wakes} pinched in seeds {pinched} on Logan {round(dmg)} fails {fails}")


def test_tidal_leave_pocket():
    print("== Tidal Tomb level 2 (live 2026-10-31 15:06:53, the gate pocket): the planned walk out fights its way to "
          "the gate; Logan under 50 hits in at most 1 of seeds 1-6 (the plain walk: 3), alive and through the gate ==")
    # live 15:06:53-15:07:17 (hunt-20261031-144244-9e62, capture 20261031_132152): "to the moongate: route 73 steps from
    # (6855, 2046)", east along y 2064 past an idle combustive zoa (4-6 off), drowned mariner (6) and voidfin (3-6), Logan
    # ahead of the pets: the zoa -29, the mariner -30, the voidfin -22, -32, -32, down to 17 (docs/NOTES.md "Tidal Tomb
    # level 2: the gate pocket's crossfire"; sim/fight1136.py 1507). The plain walk: lowest hits under 50 in 3 of these 6
    # seeds (15, 29, 45). The last 30 route steps fought (2026-11-01): 62-100 over seeds 1-24; the whole walk fought
    # (2026-11-03): 66-100 but 43 in seed 5 (one of 24 under 50, median 82 against 79; docs/SIM.md "Fought to the gate")
    import loop_hunt
    spawns = ({"key": "frenzyfin", "at": [6851, 2080, -100]}, {"key": "combustive zoa", "at": [6885, 2070, -100]},
              {"key": "drowned mariner", "at": [6901, 2067, -100]}, {"key": "voidfin", "at": [6902, 2061, -100]},
              {"key": "soulcatcher", "at": [6912, 2044, -100]})
    lows, fought, fails = [], 0, []
    for seed in range(1, 7):
        w = tidal_world((6855, 2046), spawns, seed=seed, z=-71, team="phoenix_incubus")
        loop, clock, store, patched = hurt_loop(w, 100, TT2_GATE, pets_at=((6856, 2046), (6857, 2045)))
        for p in w.pets():
            p.hits = p.hits_max * {"Bussin": 0.70, "AlaFlambe": 0.86}.get(p.name, 1.0)
        low, tick0 = [w.player.hits], clock.on_advance

        def tick(now, w=w, low=low, tick0=tick0):
            tick0(now)
            low[0] = min(low[0], w.player.hits)
        clock.on_advance = tick
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                res = loop.leave_by_gate("return")
        finally:
            store.close()
            simclock.uninstall(patched)
        lows.append(round(low[0]))
        fought += "to the moongate: fought through" in buf.getvalue()
        if not (res.get("ok") and w.player.alive and not w.player.ghost):
            fails.append((seed, res.get("error") or res.get("called_off"), round(w.player.hits)))
    check(f"'to the moongate: fought through' in every seed (GATE_FOUGHT_S {loop_hunt.GATE_FOUGHT_S:.0f}); Logan's "
          f"lowest hits under 50 in at most 1 of 6, alive and through the gate in each (the plain walk: under 50 in 3)",
          fought == 6 and sum(x < 50 for x in lows) <= 1 and not fails, f"fought {fought} lows {lows} fails {fails}")


def test_leave_fought_shadowguard():
    print("== Maus 3 (live 2026-11-03 23:32:37-33:05, the walk out past an idle shadowguard): a planned leave fights its "
          "way to the gate; the shadowguard's first spell on a pet, Logan never ensnared, alive and through, seeds 1-4 ==")
    # live (hunt-20261103-232205-58c6, docs/NOTES.md "Ensnared on the walk out"; sim/fight2333.py): "to the moongate: route
    # 117 steps from (5242, 709)" north up x 5243 with the pets on follow 1-2 behind; the idle shadowguard at (5244, 652)
    # woke on Logan 4 off (51.84), ensnared and diseased him at 8 (53.78) and 13 (00.66), dead at 23:33:05.80. Before (the
    # plain walk with its stops): its first spell on Logan in seeds 1 and 2, ensnaring him in each; on a pet in 3 and 4
    import loop_hunt
    spawns = ({"key": "shadowguard", "at": [5244, 652, 0]}, {"key": "elder vampire countess", "at": [5215, 639, 15]},
              {"key": "elder vampire", "at": [5212, 641, 22]}, {"key": "master reanimator", "at": [5241, 724, 0]})
    rows, fails = [], []
    for seed in range(1, 5):
        w = world_with(spawns, seed=seed, start=(5242, 709), team="phoenix_incubus")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5242, 710), (5242, 710)))
        first, ensnared = [], [0]
        hurt0, sys0 = w.hurt, w._sys

        def hurt(victim, amount, by, kind="melee", *a, first=first, hurt0=hurt0, **kw):
            if by is not None and by.key == "shadowguard" and not first and victim.kind in ("player", "pet"):
                first.append(victim.kind)
            return hurt0(victim, amount, by, kind, *a, **kw)

        def sys_text(text, *a, ensnared=ensnared, sys0=sys0, **kw):
            ensnared[0] += text == "You have been ensnared and diseased!"
            return sys0(text, *a, **kw)
        w.hurt, w._sys = hurt, sys_text
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                res = loop.leave_by_gate("return")
        finally:
            store.close()
            simclock.uninstall(patched)
        fought = buf.getvalue().splitlines()[0].endswith("to the moongate: fought through")
        rows.append((seed, fought, first[0] if first else None, ensnared[0]))
        if not (res.get("ok") and w.player.alive and not w.player.ghost):
            fails.append((seed, res.get("error") or res.get("called_off"), round(w.player.hits)))
    check(f"the leave's first line 'to the moongate: fought through' (GATE_FOUGHT_S {loop_hunt.GATE_FOUGHT_S:.0f}); its "
          f"first spell on a pet, Logan never ensnared, alive and through the gate in each",
          all(f and t == "pet" and n == 0 for _, f, t, n in rows) and not fails, f"(seed, fought, first, ensnares) {rows} "
                                                                                f"fails {fails}")


def test_leave_fought_red_ahead():
    print("== Petram level 3 (live 2026-12-05 23:51:42): a red comes into view ahead on a planned leave's fought leg: the "
          "flight from his first sight, not 8 steps on toward him, seeds 1-3 ==")
    # live (hunt-20261205-233808-7375; docs/NOTES.md "Mount Petram: dead to four reds on the walk out"): "to the moongate:
    # route 55 steps from (5736, 2911)" west to the gate (5690, 2885); Maleficcarum and Pacificador, mounted reds, in view
    # 16 tiles west at (5715-5717, 2906); the leg went on 8 steps west, "a leave rule fired (hostile player Maleficcarum
    # (red) at 1 tiles)", dead 6 s later. The rule was read only between the fought leave's legs
    from agent_link import Abort
    from sim import pets
    rows = []
    for seed in range(1, 9):
        sc = load("petram")
        pets.select(sc, "phoenix_incubus")
        sc["spawns"] = []
        sc["reds"] = {**(load().get("reds") or {}), "enabled": False}       # the Mausoleum's kits; no arrivals
        sc["player"]["start"] = [5736, 2911, -15]
        w = World(sc, seed=seed)
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5737, 2911), (5736, 2912)))
        w.add_red(5698, 2906, name="Maleficcarum", route=[(x, 2906, 0.25) for x in range(5699, 5716)])
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                try:
                    loop.fleeing = True                  # as leave() does: the threat checks off (look), the leave's own
                    res = loop.leave_by_gate("return")
                except Abort as e:
                    res = {"ok": False, "error": str(e)}
        finally:
            store.close()
            simclock.uninstall(patched)
        fired = [ln for ln in buf.getvalue().splitlines() if "to the moongate: a leave rule" in ln]
        m = re.search(r"at (\d+) tiles", fired[0]) if fired else None
        rows.append((seed, int(m.group(1)) if m else None, bool(res.get("ok")) and w.player.alive and not w.player.ghost))
    check("the fought leg stops on the red's first sight (12+ tiles off), not when he is near (before: 1-11 tiles in "
          "seeds 1-8, 1 live)", all(d is not None and d >= 12 for _, d, _ in rows),
          f"(seed, tiles at the rule, through alive) {rows}")


def test_leave_short_of_air():
    print("== Tidal Tomb level 2 (live 2026-11-10 10:44:06-10:49:48): a planned leave 650 s under water, 62 steps from the "
          "crimson gate past a combustive zoa, a drowned mariner and a giant pincer crab: the fought leg ends at once, "
          "short of oxygen; through the gate with no deprivation and no corpse looted, seeds 1-4 ==")
    # live: "LEAVING by the moongate at (6913, 2071)" at ~531 s under water, then 2.5 min of fighting and 148-step detours
    # (the fought leg stopped only when deprived), the go-home run's walk out deprived and still looting. Before: each seed
    # fought and looted 3 corpses, 98-108 s, the deprivation's hits 15-25 on Logan
    spawns = ({"key": "combustive zoa", "at": [6887, 2067, -100]}, {"key": "drowned mariner", "at": [6900, 2068, -100]},
              {"key": "giant pincer crab", "at": [6905, 2062, -100]})
    rows = []
    for seed in range(1, 5):
        w = tidal_world((6850, 2071), spawns, seed=seed, z=-10)
        w.under_s = 650.0
        hurts = _log_hurts(w)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                loop, link, clock, store, patched = _oxygen_loop(
                    w, ["--leave-gate", "6913", "2071", "--leave-gate", "6897", "1992"])
                clock.sleep(7.0)                    # one 'Oxygen' gump at least: the clock read off it
                res = loop.leave_by_gate("return")
                store.close()
        finally:
            simclock.uninstall(patched)
        oxy = sum(n for _, v, k, n in hurts if k == "oxygen" and v is w.player)
        loots = sum(1 for ln in buf.getvalue().splitlines() if " looted " in ln)
        rows.append((seed, bool(res.get("ok")), oxy, loots, w.player.alive))
    # since 2026-11-24 a reach-2 swinger (the crab here) stands at 2 as live (258 of 282 swings from 2 unmoved, docs/SIM.md
    # "Tidal Tomb: a frenzyfin's swings from 2"): seed 1's walk past it got slower, 5 deprivation hits on Logan (the
    # same on aec0db7's runner with this world; 0 with the old world). Still through alive and looting nothing in each
    check("through the gate alive in each, no corpse looted; deprivation's hits on Logan in at most one seed, 5 at most",
          all(ok and loots == 0 and alive for _, ok, oxy, loots, alive in rows)
          and sum(1 for r in rows if r[2]) <= 1 and max(r[2] for r in rows) <= 5,
          f"(seed, through, oxygen hits, loots, alive) {rows}")


def test_tidal_voidfin_dive():
    print("== Tidal Tomb: a voidfin's dive: 0.5 s after its spin under (0x1D) ~2.9 s, the pets holding; up 1-2 from its "
          "target with one strike on it at once; the next spin 2.7-4.9 s later; no plain swing ==")
    # live (docs/NOTES.md "Tidal Tomb: the voidfin's dive", 13 captures, 107 voidfins): spin -> dive 0.50 s (p10-p90
    # 0.47-0.52), under 2.92 s (p10 2.85, p90 4.61), up 2 from the nearest of ours, the strike at 0.0 s (33-67 on the
    # pets), return -> spin 4.3 s (p10 2.74, p90 4.89); no 0x2F from a voidfin in 506 stretches
    x, y = 6900, 2040
    w = tidal_world((x - 6, y), [{"key": "voidfin", "at": [x + 2, y, -100]}], z=-100)
    vf = next(m for m in w.mobs.values() if m.key == "voidfin")
    vf.hits = vf.hits_max = 10 ** 6
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for p in w.pets():
        w._place(p, (x, y + (p is not gb), -100), d=0)
        p.mode, p.kill, p.target = "kill", vf.serial, vf.serial
    vf.target, vf.threat = gb.serial, {gb.serial: 1e6}
    w._warm(vf, True)
    evs, ev0 = [], w._ev

    def ev(name, /, **f):
        evs.append((round(w.t, 2), name, f, sim_cheb(vf.pos, gb.pos)))
        ev0(name, **f)
    w._ev = ev
    hurts = _log_hurts(w)
    held, ups = [], []
    was, pets_at = 0.0, None
    for _ in range(600):                                    # 60 s
        w.run_until(w.t + 0.1)
        if vf.hidden_until and not was:
            pets_at = {p.serial: p.pos for p in w.pets()}
        if vf.hidden_until:
            held.append(all(p.pos == pets_at[p.serial] for p in w.pets()) and vf.serial not in w.viewing)
        if was and not vf.hidden_until:
            ups.append((round(w.t, 2), sim_cheb(vf.pos, gb.pos)))
        was = vf.hidden_until
    mine = [(t, f.get("kind"), d) for t, n, f, d in evs if n == "ability" and f.get("by") == vf.serial]
    spins = [t for t, k, _ in mine if k == "burst"]
    dives = [t for t, k, _ in mine if k == "dive"]
    surfaces = [(t, d) for t, k, d in mine if k == "surface"]
    gaps = [round(d - max(s for s in spins if s <= d), 2) for d in dives]
    hidden = [round(u - d, 2) for (u, _), d in zip(ups, dives)]
    strikes = [(t, v, n) for t, v, k, n in hurts
               if k == "melee" and v.kind != "monster" and any(abs(t - s) < 0.01 for s, _ in surfaces)]
    to_spin = [round(min(s for s in spins if s > u) - u, 2) for u, _ in ups if any(s > u for s in spins)]
    check("in 60 s: 6+ dives, each 0.47-0.52 s after a spin (the 0.1 s tick: up to 0.6); under 2.8-5 s, the pets "
          "holding and it out of the client's view meanwhile",
          len(dives) >= 6 and all(0.45 <= g <= 0.65 for g in gaps) and all(2.75 <= h <= 5.1 for h in hidden)
          and all(held), f"dives {len(dives)} gaps {gaps} hidden {hidden} held {sum(held)}/{len(held)}")
    check("...up 1-2 tiles from its target, one strike on it at that instant",
          surfaces and all(1 <= d <= 2 for _, d in surfaces) and any(d == 2 for _, d in surfaces)
          and len(strikes) == len(surfaces) >= len(dives) - 1 and all(v is gb for _, v, _ in strikes),
          f"surfaces {surfaces} strikes {[(t, v.name, round(n)) for t, v, n in strikes]}")
    check("...the next spin 2.7-4.9 s after it comes up; no plain swing from it",
          to_spin and all(2.7 <= s <= 4.95 for s in to_spin)
          and not any(n == "swing" and f.get("by") == vf.serial for _, n, f, _ in evs), f"to the spin {to_spin}")


def test_tidal_large_swing():
    print("== Tidal Tomb: a lowtide scavenger's large swing every ~7.8 s, its hit 0.5 s later on each of us within 1 of "
          "its target, its pincer crabs ==")
    # live 2026-10-26 20:41:52-20:42:28 (capture 20261026_183552): '*takes large swing*' every 7.6-8.0 s, 14-21 on
    # GraveRobber 0.5 s later, a pincer crab '*emerges*' at that instant while fewer than 2 of its own were up. Its reach
    # (docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out", six captures): everyone within 1 of the tile it faces
    # (its target's), 306 of 314 there, 0 of 137 elsewhere within 3; Logan 20-33
    from agent_link import cheb
    x, y = TIDAL_L1
    w = tidal_world(TIDAL_L1, [{"key": "lowtide scavenger", "at": [x + 2, y, -16]}])
    said, rolled, orig = _log_overhead(w), [], w.hurt
    gb = next(p for p in w.pets() if p.name == "GraveRobber")

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if by is not None and by.key == "lowtide scavenger":
            # its number before GraveRobber's mitigation, and who of us stood within 1 of the gravebug then
            rolled.append((round(w.t, 2), victim, amount,
                           frozenset(o.serial for o in w.team() if cheb(o.pos, gb.pos) <= 1)))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    sc = next(m for m in w.mobs.values() if m.kind == "monster")
    sc.hits = sc.hits_max = 100000
    sc.spec = {**sc.spec, "melee": None}                      # only the large swing hurts
    for o in w.team():
        o.hits = o.hits_max = 100000
    sc.target, sc.threat = gb.serial, {gb.serial: 1e6}
    most = 0
    for _ in range(600):                                    # 60 s
        w.run_until(w.t + 0.1)
        most = max(most, sum(1 for o in w.mobs.values() if o.alive and o.spec.get("summoner") == sc.serial))
    swings = [t for t, s, text in said if s == sc.serial and text == "*takes large swing*"]
    gaps = [round(b - a, 2) for a, b in zip(swings, swings[1:])]
    check("in 60 s: 6+ large swings, 7.6-8.0 s apart", len(swings) >= 6 and all(7.55 <= g <= 8.05 for g in gaps),
          f"{len(swings)} swings, gaps {gaps}")
    check("...each lands 0.5 s later on GraveRobber, a 14-21 (the gravebug's live numbers) before its mitigation",
          all(any(0.45 < t - s < 0.65 and v is gb and 14 <= n <= 21 for t, v, n, _ in rolled) for s in swings[:-1]),
          f"{[(t, v.name, round(n)) for t, v, n, _ in rolled[:6]]}")
    lands = sorted({t for t, *_ in rolled})
    hit = {t: {v.serial for u, v, _, _ in rolled if u == t} for t in lands}
    near = {t: next(b for u, _, _, b in rolled if u == t) for t in lands}
    logan = [n for _, v, n, _ in rolled if v is w.player]
    check("...and at that instant on each of us within 1 of it, none farther (Logan's own 20-33)",
          all(hit[t] == near[t] for t in lands) and logan and all(20 <= n <= 33 for n in logan),
          f"{[(t, sorted(hit[t]) == sorted(near[t])) for t in lands[:4]]} Logan {[round(n) for n in logan]}")
    crabs = [t for t, s, text in said if text == "*emerges*"]
    check("...pincer crabs '*emerge*' at a swing's hit, at most 2 of its own up at once",
          bool(crabs) and all(any(0.45 < c - s < 0.65 for s in swings) for c in crabs) and 1 <= most <= 2,
          f"emerges {[round(c, 1) for c in crabs]} swings {[round(s, 1) for s in swings]} most {most}")


ZOA_L2 = (6885, 2068, -100)     # Tidal Tomb level 2, live 2026-10-29 12:36:38-55: the combustive zoa Logan died to...
PETS_L2 = (6895, 2062)          # ...the pets it fought, 10 off...
LOGAN_L2 = (6893, 2065)         # ...and Logan, 3 from them, 8 from it and out of its sight (los.Sight)


def _zoa_case(logan, loop_hits=None, extra=(), hold=("volley", "lightning")):
    """The live 12:36 layout: a combustive zoa at ZOA_L2 in war mode on the first pet and held in place, the live team
    (AlaFlambe and Bussin) held at PETS_L2, 10 off, as live, Logan at `logan`, everyone but Logan tough; with `loop_hits`
    a HuntLoop there at those hits (hurt_loop, runner arguments `extra`); its specials in `hold` held off (the scorch's
    tests: its lightning every ~43 s since 2026-11-01 lands within their 40 s).
    -> (world, zoa, the scorch's hits [(t, victim, amount)], the loop's (loop, clock, store, patched) or None)."""
    w = tidal_world(logan, [{"key": "combustive zoa", "at": list(ZOA_L2)}], z=ZOA_L2[2], team="phoenix_incubus")
    z = next(m for m in w.mobs.values() if m.kind == "monster")
    z.hits = z.hits_max = 10 ** 6
    z.spec = {**z.spec, "step_s": 999.0}                    # it stays where the live one stood
    for k in hold:
        z.cd[k] = 1e9                                       # held off (the volley: test_zoa_volley's)
    run = hurt_loop(w, loop_hits, extra) if loop_hits is not None else None
    for p in w.pets():
        w._place(p, (PETS_L2[0], PETS_L2[1], ZOA_L2[2]), d=0)
        p.hits = p.hits_max = 10 ** 6
        p.mode = "stay"
        p.next_step = 1e9                                   # they stood there live (12:36:42-55), casting
    tgt = w.pets()[0]
    z.target, z.threat = tgt.serial, {tgt.serial: 1e9}
    w._warm(z, True)
    rolled, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if kind == "burst" and by is z:
            rolled.append((round(w.t, 2), victim, amount))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    return w, z, rolled, run


def test_tidal_scorch():
    print("== Tidal Tomb: a combustive zoa's scorch every ~7.4 s on the pet it targets 10 off and on each of us within 3 "
          "of that pet, its sight of us not needed; none at 4+ ==")
    # live 2026-10-29 12:36:47.02 and 55.14 (docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-29 12:36"): Logan 3 from the
    # pets, 8 from it and out of its sight, -44 and -45; six captures: 86 of 97 of us within 3 of its target hit, 0 of 97
    # at 4+, Logan 30-48
    from agent_link import cheb
    w, z, rolled, _ = _zoa_case(LOGAN_L2)
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    w.run_until(w.t + 40.0)
    lands = sorted({t for t, _, _ in rolled})
    gaps = [round(b - a, 2) for a, b in zip(lands, lands[1:])]
    logan = [n for _, v, n in rolled if v is w.player]
    # gaps: its 7.4 s +-10 % and each landing's own 3-4 s after its wind-up (live landing gaps p10-p90 7.1-11.9)
    check("in 40 s: 4+ scorches 5.6-9.2 s apart, each on both pets and on Logan 3 from them (30-48), 8 from the zoa "
          "and out of its sight",
          len(lands) >= 4 and all(5.6 <= g <= 9.2 for g in gaps) and len(rolled) == 3 * len(lands)
          and len(logan) == len(lands) and all(30 <= n <= 48 for n in logan)
          and cheb(w.player.pos, z.pos) == 8 and not w.sight.can_see(z.pos, w.player.pos),
          f"lands {lands} gaps {gaps} hits {len(rolled)} Logan {[round(n) for n in logan]}")
    w, z, rolled, _ = _zoa_case((LOGAN_L2[0], LOGAN_L2[1] + 1))
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    w.run_until(w.t + 40.0)
    check("...Logan 4 from the pets (8 from the zoa, out of its sight): the pets scorched, Logan never",
          len(rolled) >= 8 and not any(v is w.player for _, v, _ in rolled)
          and cheb(w.player.pos, (PETS_L2[0], PETS_L2[1])) == 4,
          str([(t, v.name, round(n)) for t, v, n in rolled][:6]))


def test_scorch_telegraph():
    print("== Tidal Tomb: the combustive zoa's scorch on a pet even while it fights Logan, never on him; its wind-up names "
          "the tile 3-4 s ahead: off it by 4+ by then, no number ==")
    # live 2026-11-01 over 15 captures (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells"): 0 of 174 scorches on
    # Logan, also while its single spells were on him; of ours 4+ off the named tile at the landing 0 of 35 struck, within
    # 3 248 of 281. Before: on its target, Logan too, at once
    w, z, rolled, _ = _zoa_case((PETS_L2[0] - 6, PETS_L2[1] + 2))
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    z.target, z.threat = w.player.serial, {w.player.serial: 1e9}
    w.run_until(w.t + 30.0)
    on_us = [n for _, v, n in rolled if v is w.player]
    on_pets = [n for _, v, n in rolled if v.kind == "pet"]
    check("the zoa on Logan 6 from the pets: its scorches on the pets, none on him",
          len(on_pets) >= 6 and not on_us, f"pets {len(on_pets)} Logan {on_us}")
    sp = next(s for s in z.spec["specials"] if s.get("id") == "scorch")
    z.cd["scorch"], w.delayed, rolled[:] = 1e9, [], []
    on = w._burst_target(z, sp, w.player)
    w.delayed.append((w.t + 3.5, z.serial, sp, ((on.x, on.y),)))
    for p in w.pets():
        w._place(p, (PETS_L2[0], PETS_L2[1] - 4, ZOA_L2[2]), d=0)     # 4 off the named tile
    w.run_until(w.t + 4.0)
    dodged = list(rolled)
    w.delayed.append((w.t + 3.5, z.serial, sp, ((on.x, on.y),)))
    for p in w.pets():
        w._place(p, (PETS_L2[0], PETS_L2[1] - 3, ZOA_L2[2]), d=0)     # 3 off it
    w.run_until(w.t + 4.0)
    check("...the pets 4 off the named tile at the landing: no number; 3 off: both struck",
          on.kind == "pet" and not dodged and {v.name for _, v, _ in rolled} == {p.name for p in w.pets()},
          f"target {on.name} dodged {dodged} then {[(v.name, round(n)) for _, v, n in rolled]}")


def test_scorch_stand_off():
    print("== the live 12:36 layout: a combustive zoa fighting the pets 10 off, Logan 3 from them and out of its sight: "
          "the stand-off takes him 4+ off the pets, no scorch on him ==")
    # live 2026-10-29 12:36:42-55 (hunt-20261029-122604-bc07): "keeping out of the reach of the awake combustive zoa"
    # (its sight of our tile: none), "waiting out of it" 3 from the pets; scorched -44 and -45 (and its lightning), dead.
    # Before tamer.TARGET_AREA no rule kept us off the pets of a hit centred on its target: he stood there and was
    # scorched every ~7.4 s. No Peacemaking here: a peace on it stops the scorch for 45 s and the test with it
    from agent_link import cheb
    w, z, rolled, (loop, clock, store, patched) = _zoa_case(LOGAN_L2, loop_hits=100, extra=("--no-peace",))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 40 and w.player.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    on_us = [(t, round(n)) for t, v, n in rolled if v is w.player]
    lands = {t for t, _, _ in rolled}
    check("in 40 s the pets were scorched 4+ times, Logan at most twice (on the bard step's walks through the reach to "
          "see the zoa and the cover's back out); he ends 4+ from the pets; 'area hit on its target: the awake combustive "
          "zoa ... keeping 4+ off the pets within 12 of it' (before: he stood 2-3 off, scorched every time, 5 of 5)",
          len(lands) >= 4 and len(on_us) <= 2 and w.player.alive
          and cheb(w.player.pos, (PETS_L2[0], PETS_L2[1])) >= 4
          and "area hit on its target: the awake combustive zoa" in out and "keeping 4+ off the pets within 12" in out,
          f"Logan scorched {on_us}, ends {w.player.pos} ({cheb(w.player.pos, (PETS_L2[0], PETS_L2[1]))} from the pets) "
          f"{[ln for ln in out.splitlines() if 'stand-off' in ln or 'area hit' in ln][:3]}")


def _zoa_1654(logan, pets, zoa, mode):
    """Live 2026-11-01 16:54:50-52 (hunt-20261101-165054-62a8): a combustive zoa in war mode on a pet, held at `zoa`; the
    pets at `pets` in `mode`, everyone but Logan tough. -> (world, loop, clock, store, patched)."""
    z = -100
    w = tidal_world(logan, [{"key": "combustive zoa", "at": [*zoa, z]}], z=z, team="phoenix_incubus")
    cz = next(m for m in w.mobs.values() if m.kind == "monster")
    cz.hits = cz.hits_max = 10 ** 6
    cz.spec = {**cz.spec, "step_s": 999.0}
    cz.next_step = 1e9
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",))
    for p in w.pets():
        w._place(p, (*pets, z), d=0)
        p.hits = p.hits_max = 10 ** 6
        p.mode = mode
    w.player.hits = w.player.hits_max = 10 ** 6
    cz.target, cz.threat = w.pets()[0].serial, {w.pets()[0].serial: 1e9}
    w._warm(cz, True)
    return w, loop, clock, store, patched


def test_standoff_war_sight():
    print("== the live 16:54:52 tiles: 1 from the pets a combustive zoa scorches, 2 from it behind an Invisible Wall: "
          "the stand-off walks 4+ off the pets, its sight of the clear tiles no reason to stay ==")
    # live 2026-11-01 16:54:52-55:11: "stand-off: every clear tile is nearer an idle monster that would see us before a pet
    # (0.1 by weight at 99 tiles; here 0 at 99); staying": the 0.1 was the zoa's own sight (stand_score's war casters), a
    # static Invisible Wall at (6891, 2065) hiding ours; scorched -39, -32, -39, -44, -36 there, 100 -> 21. Before: staying
    from agent_link import cheb
    pets = (6893, 2066)
    w, loop, clock, store, patched = _zoa_1654((6892, 2066), pets, (6891, 2064), "stay")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.3)
            walked = loop.team.stand_off(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("a stand-off walk, Logan 4+ off the pets, no 'staying'",
          walked and cheb(w.player.pos, pets) >= 4 and "staying" not in out.getvalue(),
          f"walked {walked} at {w.player.pos} {[ln for ln in out.getvalue().splitlines() if 'stand-off' in ln]}")


SHUTTLE_L2 = (6849, 2014)     # live 2026-12-12 13:42:04 (hunt-20261212-124900-4632, capture 20261212_124143): Logan's cover
#                               tile out of the astral zoa's shot, 4 off LayMore (6845, 2018), 5 off AlaFlambe (6852, 2019)


def _shuttle_1342(rounds: int, unshot: bool = True):
    """The live 13:42 layout: an awake astral zoa at (6840, 2006) and a toxic zoa at (6843, 2021) on LayMore, both held
    and tough, the pets held at their tiles, Logan at SHUTTLE_L2. `rounds` times: past both repeat gaps, the stand-off,
    then the cover, Logan's hits refilled. -> ([(stand-off walked, cover walked, where the stand-off took him)], log)."""
    import copy
    from sim import world as simworld
    lost, saved = simworld.LOST_S, getattr(tamer, "STANDOFF_UNSHOT", None)
    simworld.LOST_S = 1e9
    z = -56
    w = tidal_world(SHUTTLE_L2, [{"key": "astral zoa", "at": [6840, 2006, z]}, {"key": "toxic zoa", "at": [6843, 2021, z]}],
                    z=z, team="phoenix_incubus")
    for o in w.mobs.values():
        if o.kind == "monster":
            o.spec = copy.deepcopy(o.spec)
            o.spec.setdefault("specials", []).append({"kind": "hold"})
            o.hits = o.hits_max = 10 ** 6
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",))
    for p, xy in zip(w.pets(), ((6852, 2019), (6845, 2018))):
        w._place(p, (*xy, z), d=0)
        p.mode, p.hits, p.hits_max, p.next_step = "stay", 10 ** 6, 10 ** 6, 1e9
    lay = w.pets()[1]
    for o in w.mobs.values():
        if o.kind == "monster":
            o.target, o.threat = lay.serial, {lay.serial: 1e9}
            w._warm(o, True)
    seen = []
    tamer.STANDOFF_UNSHOT = unshot
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            for _ in range(rounds):
                clock.advance(max(tamer.STANDOFF_REPEAT_S, tamer.COVER_S) + 0.1)
                s = loop.team.stand_off(loop.state())
                at = w.player.pos[:2]
                c = loop.team.cover(loop.state())
                seen.append((s, c, at))
                w.player.hits = w.player.hits_max
    finally:
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
        tamer.STANDOFF_UNSHOT = saved
    return seen, buf.getvalue()


def test_standoff_cover_shuttle():
    print("== the live 13:42 layout (Tidal Tomb level 2): the stand-off out of the zoas' volley reach to a tile in the awake "
          "astral zoa's shot, the cover back out of it, four round trips in 8 s; now the stand-off takes no tile the cover "
          "leaves (none out of it: it stays), and with that rule off the rounds stop at STANDOFF_COVER_REPEAT ==")
    seen, log = _shuttle_1342(6)
    check("6 rounds: no stand-off walk and no cover walk; 'every clear tile is in the awake ...'s shot, here out of it; "
          "staying' (before: (6848, 2011) and back every round)",
          not any(s or c for s, c, _ in seen) and "here out of it; staying" in log, f"{seen} {log[-600:]}")
    seen, log = _shuttle_1342(6, unshot=False)
    n = tamer.STANDOFF_COVER_REPEAT
    # the tile in the shot, 7+ off both pets (out of the zoas' volley reach round them): (6848, 2011) live; (6852, 2011)
    # since aggro.AWAKE_FIRST (the zoas, no pet within 1 of them, count as awake with no target: (6848, 2011) is 8 off
    # the astral zoa, the pets 12 and 13)
    check("the tile rule off: a tile in the shot and the cover back STANDOFF_COVER_REPEAT times, then 'holding here' "
          "once and no walk (before: every round)",
          len({t for _s, _c, t in seen[:n]}) == 1 and seen[0][2] != SHUTTLE_L2
          and seen == [(True, True, seen[0][2])] * n + [(False, False, SHUTTLE_L2)] * (6 - n)
          and log.count("holding here out of it") == 1, f"{seen} {log[-600:]}")


def _hops_1834(secs: float, follow_called: bool, hops: int | None = None):
    """The live 18:34:51 layout (Tidal Tomb level 2, capture 20261212_135714): Logan at (6845, 1996), both pets beside him
    on 'All Follow Me', an awake astral zoa at (6841, 2000) on AlaFlambe, held and tough. `follow_called`: the runner
    still waits for them to close up (no 'All Guard Me' due); `hops`: STANDOFF_HOPS for the run. The stand-off every
    tick for `secs` (live it took every tick: its walks outlasted its repeat gap). -> (walks, Logan's nearest to the
    zoa, log)."""
    import copy
    from sim import world as simworld
    lost, saved = simworld.LOST_S, getattr(tamer, "STANDOFF_HOPS", None)
    simworld.LOST_S = 1e9
    z = -56
    w = tidal_world((6845, 1996), [{"key": "astral zoa", "at": [6841, 2000, z]}], z=z, team="phoenix_incubus")
    az = next(o for o in w.mobs.values() if o.kind == "monster")
    az.spec = copy.deepcopy(az.spec)
    az.spec.setdefault("specials", []).append({"kind": "hold"})
    az.hits = az.hits_max = 10 ** 6
    w.player.hits_max = 60000
    loop, clock, store, patched = hurt_loop(w, 60000, ("--no-peace",))
    for p in w.pets():
        w._place(p, (6846, 1996, z), d=0)
        p.hits = p.hits_max = 10 ** 6
    path, tick = [], clock.on_advance

    def watch(now):
        tick(now)
        path.append(w.player.pos[:2])
    clock.on_advance = watch
    if hops is not None:
        tamer.STANDOFF_HOPS = hops
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop.team.say("all follow me")
            if follow_called:
                loop.team.follow_called, loop.team.follow_until = True, 1e12
            clock.advance(1.0)
            ala = w.pets()[0]
            az.target, az.threat = ala.serial, {ala.serial: 1e9}
            w._warm(az, True)
            end = clock.monotonic() + secs
            while clock.monotonic() < end:
                if not loop.team.stand_off(loop.state()):
                    clock.advance(0.2)
    finally:
        clock.on_advance = tick
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
        tamer.STANDOFF_HOPS = saved
    log = buf.getvalue()
    return log.count("out of charge reach: route") + log.count("shallower in an area hit's reach: route"), \
        min(sim_cheb(t, az.pos) for t in path), log


def test_standoff_follow_hops():
    print("== the live 18:34:51 layout (Tidal Tomb level 2): the pets on 'All Follow Me' beside Logan, an awake astral zoa "
          "keeping 7+ off them; their zone came along with every stand-off walk, 14 hops in 26 s round the zoa, 1 off it "
          "twice, 100 -> 12. Now 'All Guard Me' first, and a run of STANDOFF_HOPS walks still in the zone holds ==")
    walks, near, log = _hops_1834(26.0, False)
    check("'All Guard Me' due: \"'All Guard Me' first\", one walk, Logan never beside the zoa (before: 5 walks, 1 off it)",
          "'All Guard Me' first" in log and walks <= 1 and near >= 2, f"walks {walks} nearest {near}")
    # the shallower walks' own rule (STANDOFF_SHALLOW_STEPS) ends the run after the first walk here: the hold at 1
    walks, near, log = _hops_1834(tamer.STANDOFF_HOP_S, True, hops=1)
    check("still on follow (closing up), STANDOFF_HOPS 1: one walk, then 'holding here' through STANDOFF_HOP_S "
          "(before: 5 walks)",
          walks == 1 and "walks in a row and the area hit's reach round the pets beside us still on us" in log,
          f"walks {walks} nearest {near} {[ln for ln in log.splitlines() if 'stand-off' in ln]}")


def _shallow_1946(start):
    """The live 19:46:06 layout (Tidal Tomb level 2, hunt-20261212-192913-259c, capture 20261212_135714): an awake astral
    zoa at (6841, 2006) on Bussin at (6840, 2006), AlaFlambe at (6840, 2011), all held and tough; Logan at `start`. One
    stand-off. -> (walked, Logan's tiles, the zone's depth at each, the zoa's tile, log)."""
    import copy
    from sim import world as simworld
    lost = simworld.LOST_S
    simworld.LOST_S = 1e9
    z = -56
    w = tidal_world(start, [{"key": "astral zoa", "at": [6841, 2006, z]}], z=z, team="phoenix_incubus")
    az = next(o for o in w.mobs.values() if o.kind == "monster")
    az.spec = copy.deepcopy(az.spec)
    az.spec.setdefault("specials", []).append({"kind": "hold"})
    az.hits = az.hits_max = 10 ** 6
    w.player.hits_max = 60000
    loop, clock, store, patched = hurt_loop(w, 60000, ("--no-peace",))
    bus = next(p for p in w.pets() if p.name == "Bussin")
    w._place(bus, (6840, 2006, z), d=0)
    w._place(next(p for p in w.pets() if p.name == "AlaFlambe"), (6840, 2011, z), d=0)
    for p in w.pets():
        p.mode, p.hits, p.hits_max, p.next_step = "stay", 10 ** 6, 10 ** 6, 1e9
    az.target, az.threat = bus.serial, {bus.serial: 1e9}
    w._warm(az, True)
    path, tick = [], clock.on_advance

    def watch(now):
        tick(now)
        if path[-1] != w.player.pos[:2]:
            path.append(w.player.pos[:2])
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            clock.advance(0.5)
            zone = loop.team.area_zone(loop.state(), far=tamer.DIP)
            path.append(w.player.pos[:2])
            clock.on_advance = watch
            walked = loop.team.stand_off(loop.state())
    finally:
        clock.on_advance = tick
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
    return walked, path, [loop.team.zone_depth(zone, t) for t in path], az.pos[:2], buf.getvalue()


def test_standoff_shallow_gain():
    print("== the live 19:46:06 layout (Tidal Tomb level 2): Logan 5 deep in the volley's reach round Bussin, the astral "
          "zoa's target, no clear tile in reach; the shallower walk went 6 steps for 1 by tiles beside Bussin, 2 off the zoa "
          "(-42). Now at most STANDOFF_SHALLOW_STEPS steps a tile gained, never deeper or nearer the zoa on the way ==")
    walked, path, depth, zoa, log = _shallow_1946((6840, 2009))
    check("5 deep at (6840, 2009): no walk (before: 6 steps to (6842, 2015), 5 -> 3, by (6841, 2011) beside AlaFlambe)",
          not walked and len(path) == 1, f"{walked} {path} {depth}")
    walked, path, depth, zoa, log = _shallow_1946((6840, 2010))
    k = len(path) - 1
    check("6 deep at (6840, 2010): a walk gaining a tile for every STANDOFF_SHALLOW_STEPS steps, never deeper than 6 nor "
          "nearer the zoa than 4 on the way",
          walked and k >= 1 and k <= tamer.STANDOFF_SHALLOW_STEPS * (depth[0] - depth[-1])
          and max(depth) <= depth[0] and min(sim_cheb(t, zoa) for t in path) >= sim_cheb(path[0], zoa),
          f"{walked} {path} {depth}")


def _fin_1625(frac: float, retreat: bool = False):
    """The live 16:25:15 layout (Tidal Tomb level 3): a greater frenzyfin awake on Logan from (7155, 2143), 2 off him at
    (7157, 2142), the giant combustive zoa at (7151, 2144) awake on AlaFlambe beside him at (7158, 2143), Bussin at (7162,
    2147) (live LayMore's ghost); the monsters held, everyone tough, Logan at `frac` of his hits. 2.5 s of its swings,
    then the stand-off (`retreat`: the retreat instead). -> (walked, Logan's tiles, its tile, log)."""
    import copy
    from sim import world as simworld
    lost = simworld.LOST_S
    simworld.LOST_S = 1e9
    z = -50
    w = tidal_world((7157, 2142), [{"key": "greater frenzyfin", "at": [7155, 2143, z]},
                                   {"key": "giant combustive zoa", "at": [7151, 2144, z]}], z=z, team="phoenix_incubus")
    for o in w.mobs.values():
        if o.kind == "monster":
            o.spec = copy.deepcopy(o.spec)
            o.spec.setdefault("specials", []).append({"kind": "hold"})
            o.hits = o.hits_max = 10 ** 6
    fin = next(o for o in w.mobs.values() if o.key == "greater frenzyfin")
    zoa = next(o for o in w.mobs.values() if o.key == "giant combustive zoa")
    w.player.hits_max = 60000                 # the status packet's 16 bits
    loop, clock, store, patched = hurt_loop(w, int(60000 * frac), ("--no-peace",))
    ala, bus = w.pets()
    w._place(ala, (7158, 2143, z), d=0)
    w._place(bus, (7162, 2147, z), d=0)
    for p in w.pets():
        p.mode, p.hits, p.hits_max, p.next_step = "stay", 10 ** 6, 10 ** 6, 1e9
    zoa.target, zoa.threat = ala.serial, {ala.serial: 1e9}
    w._warm(zoa, True)
    fin.target, fin.threat = w.player.serial, {w.player.serial: 1e9}
    w._warm(fin, True)
    path, tick = [], clock.on_advance

    def watch(now):
        tick(now)
        if not path or path[-1] != w.player.pos[:2]:
            path.append(w.player.pos[:2])
    clock.on_advance = watch
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            clock.advance(2.5)
            path.clear()
            path.append(w.player.pos[:2])
            walked = (loop.team.retreat if retreat else loop.team.stand_off)(loop.state())
    finally:
        clock.on_advance = tick
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
    return walked, path, fin.pos[:2], buf.getvalue()


def test_standoff_melee_on_us():
    print("== the live 16:25:15 layout (Tidal Tomb level 3): a greater frenzyfin on Logan from 2, the zoa's reach round "
          "AlaFlambe beside him; the stand-off went 6 steps past it ('stand-off to (7151, 2136)'), it followed, dead; now "
          "the walk keeps out of its reach after the first step and ends farther from it, and below --retreat-at the "
          "retreat backs off from it (its reach 2, not only beside us) ==")
    walked, path, fin, log = _fin_1625(1.0)
    check("at full hits: a stand-off walk, every tile after the start out of its reach (2), the last farther than the start "
          "(before: (7156, 2141) 2 off it on the way)",
          walked and len(path) > 1 and all(sim_cheb(t, fin) > 2 for t in path[1:])
          and sim_cheb(path[-1], fin) > sim_cheb(path[0], fin),
          f"{path} {[ln for ln in log.splitlines() if 'stand-off' in ln]}")
    walked, path, fin, log = _fin_1625(0.35, retreat=True)
    check(f"at 35 %: 'retreating 7 tiles from a greater frenzyfin', {tamer.RETREAT_R}+ off it (before: no retreat, it "
          f"swings from 2)", walked and "retreating" in log and sim_cheb(path[-1], fin) >= tamer.RETREAT_R,
          f"{walked} {path} {[ln for ln in log.splitlines() if 'retreat' in ln]}")


def test_scorch_windup_step():
    print("== a scorch's wind-up onto the pets' tile 2 from Logan, no other zone: the stand-off steps him 4+ off it at "
          "once (inside its repeat gap), its tile out of the routes; it lands on the pets only ==")
    # live 2026-11-01 16:54:53.82 (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells"): the wind-up 0x7B7F hue 1590
    # from (6892, 2065) to (6894, 2067), the scorch on (6893, 2066) 3.2 s later, Logan 1 from it: -39. Before: nothing
    # read it (world/runtime passed no location-to-location effect), so only the zones round the pets moved him
    from agent_link import cheb
    from sim import packets as P
    tile, z = (6893, 2066), -100
    w = tidal_world((6895, 2066), [], z=z, team="phoenix_incubus")
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",))
    for p in w.pets():
        w._place(p, (*tile, z), d=0)
        p.mode, p.next_step = "stay", 1e9
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.3)
            loop.team.update(loop.state())
            loop.team.standoff_t = tamer.time.monotonic()        # a stand-off just now: the repeat gap holds others
            w.send(P.effect(0, 0, 0, tamer.SCORCH_WINDUP_GRAPHIC, 6892, 2065, z + 15, tile[0] + 1, tile[1] + 1, z + 15,
                            speed=2, hue=tamer.SCORCH_HUE))
            clock.advance(0.2)
            st = loop.state()
            loop.team.spray_watch(st)
            avoid = loop.mover.avoid.get("marks") or set()
            walked = loop.team.stand_off(st)
    finally:
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue()
    check("'scorch wind-up on (6893, 2066)', 'scorch on (6893, 2066): stepping off it', Logan 4+ off it; its reach "
          "among the Mover's avoid tiles",
          walked and cheb(w.player.pos, tile) >= 4 and f"scorch wind-up on {tile}" in log
          and f"scorch on {tile}: stepping off it" in log and tile in avoid and (tile[0] + 3, tile[1]) in avoid,
          f"walked {walked} at {w.player.pos} {[ln for ln in log.splitlines() if 'scorch' in ln]}")


def test_potion_after_vet():
    print("== a heal potion right after another item use (the vet supplies' click): refused with 500119, clicked again "
          "and drunk; a refusal is no drink for the potion clock ==")
    # live 2026-10-29 12:36:47.30 the vet supplies' click, 47.56 the potion's, "You must wait to perform another action."
    # at 47.61; the runner logged "heal potion: 56 -> 56 hits", its clock counted a drink and no potion went out again
    # before the death at 55.1 (23 hits at 51.8)
    import healing
    import loop_hunt
    from agent_link import serial_of
    w = world_with([], seed=7, start=(5209, 697))
    loop, clock, store, patched = hurt_loop(w, 56)
    buf = io.StringIO()
    out = {}
    try:
        with contextlib.redirect_stdout(buf):
            clock.advance(1.0)
            st = loop.state()
            potion = serial_of(healing.heal_potions(st["world"], loop.me(st))[0][0])
            w.last_use_t = w.t                           # an item use just now
            out["drunk"] = loop.drink(st, potion)
            out["hits"] = w.player.hits
            clock.advance(1.0)
            w.last_use_t = w.t
            saved, loop_hunt.DRINK_TRIES = loop_hunt.DRINK_TRIES, 1
            try:
                loop.potions.last = None
                out["once"] = loop.drink(loop.state(), potion)
                out["ready"] = loop.potions.ready(tamer.time.monotonic())
            finally:
                loop_hunt.DRINK_TRIES = saved
    finally:
        store.close()
        simclock.uninstall(patched)
    log = buf.getvalue()
    check("refused, 'clicking it again in 0.6 s', drunk: 56 -> 80+ (before: 'heal potion: 56 -> 56 hits', nothing drunk)",
          out["drunk"] and out["hits"] >= 80 and "clicking it again in 0.6 s" in log, f"{out} {log.splitlines()[-4:]}")
    check("...refused on its only try: 'heal potion not drunk', the clock still ready (before: counted as drunk, no "
          "potion for its cooldown)",
          out["once"] is False and out["ready"] and "heal potion not drunk: 'You must wait" in log, str(out))


def test_drink_on_the_move():
    print("== a heal potion due mid-walk: its double-click between two steps, the step cadence kept (no gap beyond one "
          "step interval), the walk not broken off or replanned, the potion clock and 'heal potion: A -> B hits' as "
          "drink()'s ==")
    # user 2026-12-14: "'Potion stop'? You don't have to stop to drink potions." Live: the user's own double-clicks
    # between his running steps (316, 2026-11-01..12-14), his steps round them 0.201 s apart (median); the runner's
    # potion stop held Logan 1.52 s beside an amber elemental on Mount Petram (21:33:55.58-57.01), dead on the strip
    import healing
    import humanize
    import nav
    from agent_link import serial_of

    def walk(used: bool):
        w = world_with([], seed=7, start=(5513, 647))
        loop, clock, store, patched = hurt_loop(w, 56)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                st = loop.state()
                potion = serial_of(healing.heal_potions(st["world"], loop.me(st))[0][0])
                path, _ = loop.mover.plan(st, nav.within((5522, 637), 0), mobiles=False)
                goal = tuple(path[-3])
                mark = len(loop.link.sent)
                if used:
                    w.last_use_t = w.t                  # an item use just now: the first click gets 500119
                why = loop.mover.walk_to(lambda: goal, 0, "the test walk", urgent=True)
                ready = loop.potions.ready(tamer.time.monotonic())
        finally:
            store.close()
            simclock.uninstall(patched)
        sent = loop.link.sent[mark:]
        steps = [t for t, p in sent if p[0] == 0x02]
        clicks = [t for t, p in sent if p[0] == 0x06 and int.from_bytes(p[1:5], "big") == potion]
        gaps = [b - a for a, b in zip(steps, steps[1:])]
        return {"why": why, "arrived": tuple(w.player.pos[:2]) == goal, "hits": w.player.hits, "clicks": len(clicks),
                "between": sum(1 for a, b in zip(steps, steps[1:]) for c in clicks if a < c < b),
                "around": [round(b - a, 3) for a, b in zip(steps, steps[1:]) for c in clicks if a < c < b],
                "gap_max": max(gaps), "log": buf.getvalue(), "potions": loop.totals["potions"], "ready": ready}
    r = walk(False)
    log = r["log"]
    check("arrived, one potion double-click between two steps of the walk, drunk: 56 -> 80+",
          r["why"] is None and r["arrived"] and r["clicks"] == 1 and r["between"] == 1 and r["hits"] >= 80,
          f"{ {k: v for k, v in r.items() if k != 'log'} }")
    check("...no step gap of the walk, the one round the click included, reaches two step intervals (the cadence kept)",
          r["gap_max"] < 2 * humanize.STEP_CADENCE_RUN, f"round it {r['around']} gaps max {r['gap_max']:.3f}")
    check("...one route planned, no stop: the walk not broken off or replanned",
          log.count("the test walk: route ") == 1 and "replanning" not in log, log[-400:])
    check("...'heal potion: 56 -> N hits' logged, counted, the potion clock running",
          "heal potion: 56 -> " in log and r["potions"] == 1 and not r["ready"], f"{r['potions']} {r['ready']}")
    r = walk(True)
    log = r["log"]
    check("an item use just before: 'You must wait to perform another action.', clicked again USE_RETRY_S later on "
          "the move, drunk; both clicks between steps, the cadence kept, one route",
          r["why"] is None and r["arrived"] and r["clicks"] == 2 and r["between"] == 2 and r["hits"] >= 80
          and "clicking it again in 0.6 s" in log and "heal potion: 56 -> " in log and r["potions"] == 1
          and r["gap_max"] < 2 * humanize.STEP_CADENCE_RUN and log.count("the test walk: route ") == 1,
          f"{ {k: v for k, v in r.items() if k != 'log'} } {log[-500:]}")


def test_patrol_refused_hold():
    print("== a patrol walk refused before its first step for the same reason again: one 'stopped' line and a hold, "
          "not the walk again at once ==")
    # live 2026-10-29 12:36:42-43 (hunt-20261029-122604-bc07): "patrol to (6861, 2054): stopped (would wake 0.4 more onto
    # 3.0 (budget 3))" 100 times in a second, 329 at 12:35:39-42: no other rule takes that refusal up, so the tick
    # walked again at once
    import crawl
    w = world_with([], seed=7, start=(5253, 653))
    loop, clock, store, patched = hurt_loop(w, 100)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            loop.patrol_stop = lambda st: "would wake 0.4 more onto 3.0 (budget 3)"
            start = tuple(w.player.pos[:2])
            t0 = tamer.time.monotonic()
            for _ in range(20):
                c.idle(loop.state())
            spent = tamer.time.monotonic() - t0
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln for ln in buf.getvalue().splitlines() if ": stopped (would wake 0.4 more" in ln]
    check("20 refused walks: one 'stopped' line, a 0.4 s hold on each repeat, Logan where he stood (before: 20 lines, "
          "no time spent)",
          len(lines) == 1 and spent >= 0.4 * 18 and tuple(w.player.pos[:2]) == start,
          f"{len(lines)} lines, {spent:.1f} s, at {w.player.pos}")


def test_lag_guard():
    print("== lag (the round trips the proxy times, a slowed step here: SimLink.lag_s): the patrol stops and Logan holds "
          "with the pets on guard, no leave with nothing near; cleared, the patrol goes on; held lag.LEAVE_S with a "
          "monster near: the leave ==")
    # live 2026-12-16 20:08-20:09:35 (hunt-20261216-195014-f613, lag.py): 0.6-1 s round trips, steps 2 s apart, a
    # patrol toward a radiant burrowbug and a step in to it, dead on Ossuary 3; user: "I'm sure the lag got him killed"
    import crawl
    import lag

    def ticks(loop, clock, until, most):
        t0 = clock.monotonic()
        while not until() and clock.monotonic() - t0 < most:
            loop.tick()
        return clock.monotonic() - t0

    w = world_with([], seed=7, start=(5253, 653))
    loop, clock, store, patched = hurt_loop(w, 100)
    left, buf = [], io.StringIO()
    loop.leave = lambda st, why, severity: left.append(why) or "called off"
    try:
        with contextlib.redirect_stdout(buf):
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            loop.link.lag_s = 1.2
            on_s = ticks(loop, clock, lambda: loop.lag.on, 30)
            held_at = tuple(w.player.pos[:2])
            ticks(loop, clock, lambda: False, lag.LEAVE_S + 5)
            still, guard = tuple(w.player.pos[:2]) == held_at, sorted({p.mode for p in w.pets()})
            loop.link.lag_s = 0.0
            off_s = ticks(loop, clock, lambda: not loop.lag.on, 60)
            ticks(loop, clock, lambda: tuple(w.player.pos[:2]) != held_at, 120)
            moved = tuple(w.player.pos[:2]) != held_at
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check(f"1.2 s round trips: 'lag: step acks and pings 1200 ms' within {lag.ON_HOLD_S + lag.MIN_SAMPLES * 1.05:.0f} "
          f"s; then {lag.LEAVE_S + 5:.0f} s where it stood, the pets on guard, no leave (nothing near)",
          on_s <= lag.ON_HOLD_S + lag.MIN_SAMPLES * 1.05 + 1 and re.search(r"lag: step acks and pings 120\d ms", out)
          and still and guard == ["guard"] and not left and loop.visit is not None,
          f"on after {on_s:.1f} s, still {still}, pets {guard}, left {left}")
    check("cleared: 'lag: cleared ... going on' within the window and lag.OFF_HOLD_S, and the patrol walks again",
          off_s <= lag.WINDOW_S + lag.OFF_HOLD_S + 2 and "lag: cleared" in out and "going on" in out and moved,
          f"off after {off_s:.1f} s, moved {moved}")

    w = world_with([{"key": "corpse purger", "at": [5265, 657, 0]}])   # 9 off, behind the wall at (5265, 656)
    loop, clock, store, patched = hurt_loop(w, 100)
    left, buf = [], io.StringIO()
    loop.leave = lambda st, why, severity: left.append((clock.monotonic(), why, severity)) or "called off"
    try:
        with contextlib.redirect_stdout(buf):
            loop.link.lag_s = 1.2                  # lagged before the first tick: no pull of it (the first part's)
            while not loop.lag_watch(loop.state()):
                clock.advance(0.5)
            on_t = clock.monotonic()
            ticks(loop, clock, lambda: left, lag.LEAVE_S + 15)
    finally:
        store.close()
        simclock.uninstall(patched)
    after, out = left[0][0] - on_t if left else None, buf.getvalue()
    check(f"a corpse purger 9 off: no pull of it ('All Patrol', a target; unlagged the pets woke and killed it), the "
          f"leave (the existing leave path) {lag.LEAVE_S:.0f} s into the lag, 'lag: ... with corpse purger 9 off near', "
          "severity attention",
          left and lag.LEAVE_S <= after <= lag.LEAVE_S + 2 and left[0][1].startswith("lag: step acks and pings")
          and "corpse purger 9 off near" in left[0][1] and left[0][2] == "attention"
          and "All Patrol" not in out and "target a corpse purger" not in out,
          f"{left[:1]} after {after}")


def test_zoa_lightning():
    print("== Tidal Tomb: a zoa's lightning on its target and on everyone of us within 4 of it at once, its sight of them "
          "not needed; none at 5; its own cooldown (~43 s for the combustive zoa) ==")
    # live (docs/NOTES.md "Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the shooters' hits"): 45 casts,
    # Logan struck 22 of 22 times within 4 of its target, 0 of 23 at 5+; 2026-10-29 12:36:51.56 and 54.90 -34 and -18, 8
    # from the combustive zoa and out of its sight, 3 from the pets. Before: not modelled (the giant astral zoa's
    # 'volley' on 3 of us at random within 12 of it)
    import collections
    struck = {}
    for d in (3, 4, 5):
        w, z, rolled, _ = _zoa_case((PETS_L2[0] - 2, PETS_L2[1] + d))
        sp = next(s for s in z.spec["specials"] if s.get("id") == "lightning")
        w._burst(z, sp, w.mobs[z.target])
        struck[d] = {(v.name, round(n)) for _, v, n in rolled}
    names = {d: {n for n, _ in v} for d, v in struck.items()}
    pets = {p.name for p in w.pets()}
    logan = [n for d in (3, 4) for name, n in struck[d] if name == w.player.name]
    check("Logan 3 and 4 from the pets it targets (8-9 from it, out of its sight) struck with both pets (21-34); 5 off, "
          "the pets only",
          names[3] == names[4] == pets | {w.player.name} and names[5] == pets and len(logan) == 2
          and all(21 <= n <= 34 for n in logan), f"{struck}")
    w, z, rolled, _ = _zoa_case(LOGAN_L2, hold=("volley",))
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    fired, orig_burst = collections.defaultdict(list), w._burst
    w._burst = lambda mob, sp, tgt=None, at=None: (fired[sp.get("id")].append(round(w.t, 1)),
                                                   orig_burst(mob, sp, tgt, at))
    w.run_until(w.t + 200.0)
    gaps = [round(b - a, 1) for a, b in zip(fired["lightning"], fired["lightning"][1:])]
    # 2026-11-01 over 15 captures: one per ~38-48 s of casting (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells")
    check("...in 200 s of the fight its lightning 4-5 times, 38-48 s apart, beside its scorch every ~7.4 s",
          4 <= len(fired["lightning"]) <= 5 and all(38 <= g <= 48 for g in gaps) and len(fired["scorch"]) >= 24,
          f"lightning {fired['lightning']} scorches {len(fired['scorch'])}")


def test_scorch_susceptible():
    print("== Tidal Tomb: each scorch makes its victims 8 % more susceptible to the combustive zoas a stack, each "
          "stack's time refreshed by the next, all gone 17 s after the last; a drowned mariner's hits unchanged ==")
    # live (the scorch's note): a pet's scorches in a row x1.10, 1.17, 1.24-1.31, 1.37-1.45, 1.41-1.48, 1.52 the first
    # after 1-6 before; back to the first after a gap of 27-35 s; the mariners' and soulcatchers' numbers on scorched pets
    # 24.4 against 22.4-25.0, 27.0 against 27-28. Before: not modelled (every scorch at the same range)
    import dataclasses
    w, z, rolled, _ = _zoa_case(LOGAN_L2)
    for o in w.team():
        o.hits = o.hits_max = 10 ** 6
    mariner = dataclasses.replace(z, key="drowned mariner", serial=z.serial + 1)

    def taken(by):
        before = w.player.hits
        w.hurt(w.player, 1000, by, "spell")
        return before - w.player.hits
    w.run_until(w.t + 38.0)                                # 4+ scorches: the first within 8.5 s, each 3-4 s after its wind-up
    k = len([s for s in w.player.susceptible if s[0] > w.t])
    on_us = len([1 for _, v, _ in rolled if v is w.player])
    ratio = taken(z) / taken(mariner)
    z.cd["scorch"], w.delayed = 1e9, []                    # no more scorches, none under way
    w.run_until(w.t + 18.0)
    after = taken(z) / taken(mariner)
    check("after 4+ scorches on Logan (3 from the pets) as many stacks: the zoa's hits x1 + 0.08 a stack, the mariner's "
          "x1; 18 s after the last none, x1",
          on_us >= 4 and k == on_us and abs(ratio - (1 + 0.08 * k)) <= 0.01 and abs(after - 1.0) <= 0.01,
          f"scorches on us {on_us}, stacks {k}, ratio {ratio:.3f}, after {after:.3f}")


def test_loot_tile_zoa_per_tile():
    print("== the live 19:14:46 layout: a soulcatcher's corpse 1 from an awake combustive zoa on the pets 12 off it, "
          "Logan 13 off it: no loot tile in its shot (each tile judged from itself) ==")
    # live 2026-10-31 19:14:42 "not looting ... in the shot of the awake combustive zoa"; 19:14:46, Logan one tile
    # farther from it than the pets, "looting from (6877, 2018)" 3 from it: 16 steps there, 156 back, the pets dead
    # while he was away (docs/NOTES.md "Tidal Tomb level 2: dead after a loot walk"). Before: the tile, judged from
    # where he stood (the pets nearer the zoa than he was), counted out of its shot
    w = tidal_world((6893, 2012), [{"key": "combustive zoa", "at": [6880, 2018, -90]}], z=-90, team="phoenix_incubus")
    z = next(m for m in w.mobs.values() if m.kind == "monster")
    z.hits = z.hits_max = 10 ** 6
    z.spec = {**z.spec, "step_s": 999.0}
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        p.x, p.y = 6892, 2018
        p.mode, p.kill, p.target, p.next_step = "kill", z.serial, z.serial, 1e9
        w._warm(p, True)
    bus = next(p for p in w.pets() if p.name == "Bussin")
    z.target, z.threat = bus.serial, {bus.serial: 1e9}
    w._warm(z, True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(1.0)
            tile, why = loop.team.loot_tile(loop.state(), (6879, 2019))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no loot tile; 'lies in the shot of the awake combustive zoa' (before: a tile 3 from it)",
          tile is None and why and "shot of the awake combustive zoa" in why, f"tile {tile} why {why}")


def test_zoa_volley():
    print("== Tidal Tomb: a zoa's volley on its target and on everyone of us within 6 of it, none at 7; the shellpod's "
          "barrage two numbers on Logan at range ==")
    # live (docs/NOTES.md "Tidal Tomb level 2: dead between two zoas"): 93 volleys, of us within 6 of another victim 159 of
    # 175 struck, at 7+ 0 of 31; 2026-10-31 18:05:10.1 -36 on Logan 6 from the pets, 8 from the astral zoa. The biolumen
    # shellpod's barrage: 24 of 24 on Logan two numbers (14-25), 2-9 tiles off; 18:05:06 -17/-21 from 4. Before: neither
    # modelled (the barrage's numbers no number at all)
    struck = {}
    for d in (6, 7):
        w, z, rolled, _ = _zoa_case((PETS_L2[0] - 2, PETS_L2[1] + d))
        sp = next(s for s in z.spec["specials"] if s.get("id") == "volley")
        w._burst(z, sp, w.mobs[z.target])
        struck[d] = {v.name for _, v, _ in rolled}
    logan = [round(n) for _, v, n in rolled if v is w.player]
    pets = {p.name for p in w.pets()}
    check("Logan 6 from the pets it targets struck with both; 7 off, the pets only",
          struck[6] == pets | {w.player.name} and struck[7] == pets and not logan, str(struck))
    w = tidal_world((6897, 2018), [{"key": "biolumen shellpod", "at": [6893, 2014, -90]}], z=-90,
                    team="phoenix_incubus")
    pod = next(m for m in w.mobs.values() if m.kind == "monster")
    nums, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if victim is w.player and kind == "burst":
            nums.append(round(amount))
        return orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    w._burst(pod, next(s for s in pod.spec["specials"] if s.get("id") == "barrage"), w.player)
    check("...the shellpod's barrage on Logan 4 off: two numbers of 14-25 and a festering stack",
          len(nums) == 2 and all(14 <= n <= 25 for n in nums) and len(w.player.festering) == 1,
          f"{nums} festering {w.player.festering}")


def test_zoa_on_pets_vet():
    print("== the live 18:04:36 layout: an astral zoa fighting the pets, AlaFlambe hurt 11 off Logan: the walk into vet "
          "range (its spells go at the pets), no cover back out ==")
    # live 2026-10-31 18:04:36-18:05:01 (hunt-20261031-171847-d9b0): "to a hurt pet: AlaFlambe (90 %) is only in reach
    # from the astral zoa, combustive zoa's shot; staying out of it" every 5 s while she went 90 -> 25 %; the walk at 13 %,
    # cover back to 11 off beside a biolumen shellpod on him; dead. Before: no walk ("staying out of it")
    from agent_link import cheb
    zoa_at = (6909, 2024, -90)
    w = tidal_world((6899, 2019), [{"key": "astral zoa", "at": list(zoa_at)}], z=-90, team="phoenix_incubus")
    z = next(m for m in w.mobs.values() if m.kind == "monster")
    z.hits = z.hits_max = 10 ** 6
    z.spec = {**z.spec, "step_s": 999.0}
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    ala.hits = int(ala.hits_max * 0.5)          # in the runner's first view (not left to the zoa's first shot landing)
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        p.x, p.y = 6910, 2022
        p.mode, p.kill, p.target, p.next_step = "kill", z.serial, z.serial, 1e9
        w._warm(p, True)
    z.target, z.threat = ala.serial, {ala.serial: 1e9}
    w._warm(z, True)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(2.5)
            walked = loop.team.to_pet(loop.state())
            at = tuple(w.player.pos[:2])
            loop.team.cover_t = -1e9
            covered = loop.team.cover(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue()
    check("walked to within 5 of AlaFlambe, 4+ off the pets (the zone), 'which goes at the pets ... going in'; no cover "
          "after (before: 'staying out of it', 11 off)",
          walked and cheb(at, (ala.x, ala.y)) <= 5 and cheb(at, (ala.x, ala.y)) >= 4 and not covered
          and "which goes at the pets" in log and "staying out of it" not in log,
          f"walked {walked} to {at} ({cheb(at, (ala.x, ala.y))} from her) cover {covered} "
          f"{[ln for ln in log.splitlines() if 'hurt pet' in ln or 'cover' in ln][:3]}")


def test_zoa_dip():
    print("== the same layout for 40 s: out of the zoa's volley (7 off its target) between a vet channel's begin and its "
          "finish, in --vet-range for the finish (Team.dip); every channel heals, seeds 1-3 ==")
    # user (docs/NOTES.md "Vet channels and steps"): the channel begins in reach, the steps between are free, the
    # finish needs its reach. Simulator, Tidal Tomb level 2, 288 runs: 343 an hour on Logan from the zoas' bursts on
    # their target with him 4-6 off it the whole fight (the stand-off's 4, in --vet-range)
    from agent_link import cheb

    def run(channel=None):
        rows = []
        for seed in (1, 2, 3):
            w = tidal_world((6899, 2019), [{"key": "astral zoa", "at": [6909, 2024, -90]}], seed=seed, z=-90,
                            team="phoenix_incubus")
            if channel is not None:
                w.sc["vet"] = {**w.sc["vet"], "channel_s": [channel, channel]}
            z = next(m for m in w.mobs.values() if m.kind == "monster")
            z.hits = z.hits_max = 10 ** 6
            z.spec = {**z.spec, "step_s": 999.0}
            loop, clock, store, patched = hurt_loop(w, 100)
            ala = next(p for p in w.pets() if p.name == "AlaFlambe")
            for p in w.pets():
                p.x, p.y = 6910, 2022
                p.mode, p.kill, p.target, p.next_step = "kill", z.serial, z.serial, 1e9
                w._warm(p, True)
            ala.hits = int(ala.hits_max * 0.5)
            z.target, z.threat = ala.serial, {ala.serial: 1e9}
            w._warm(z, True)
            out = io.StringIO()
            t0 = last = w.t
            far = 0.0
            try:
                with contextlib.redirect_stdout(out):
                    while w.t - t0 < 40.0 and w.player.alive:
                        loop.tick()
                        if cheb(w.player.pos, ala.pos) > 6:
                            far += w.t - last
                        last = w.t
            finally:
                store.close()
                simclock.uninstall(patched)
            log = out.getvalue().splitlines()
            rows.append({"seed": seed, "far": round(far, 1), "channels": w.metrics["vet_uses"],
                         "dips": sum(" dip: " in ln for ln in log),
                         "lost": sum("too far from every pet" in ln for ln in log),
                         "ala": round(ala.hits / ala.hits_max, 2)})
        return rows
    rows = run()
    check("3+ channels, a step in for each finish ('dip: ...'), none 'too far from every pet at the finish'; she ends "
          "above 60 % (from 50); Logan beyond its volley for 25+ of the 40 s",
          all(r["channels"] >= 3 and r["dips"] >= r["channels"] - 1 and not r["lost"] and r["ala"] > 0.6
              and r["far"] >= 25 for r in rows), str(rows))
    # live 2026-11-12 (hunt-20261112-102724-f592; docs/NOTES.md "Tidal Tomb level 2: the pets-first rules' first live
    # run"): 5 of the 8 dips of 3+ steps came 0.2-0.5 s after the finish, their tiles counted at 0.2 s each with no
    # turn and the channel at 5.0 s (live 4.88-5.28). Here the dip is 6 steps with two turns; before, at 4.88 s, 21 of
    # the 24 channels found no pet in reach and she ended under 5 %
    short = run(4.88)
    check("...and with every channel the shortest seen live (4.88 s): none lost (the walk timed by its requests, turns "
          "too: Team.walk_requests)", all(r["channels"] >= 3 and not r["lost"] for r in short), str(short))


def test_to_pet_detour():
    print("== the walk to a hurt pet refuses a detour: a route longer than twice her distance + TO_PET_DETOUR_STEPS "
          "isn't walked ==")
    # live 2026-10-31 19:14:53 (hunt-20261031-184304-5745): "to a hurt pet: route 156 steps" for AlaFlambe ~16 off round
    # a combustive zoa's reach; its 18 moves took Logan west to (6861, 2025), farther from the pets (docs/NOTES.md "Tidal
    # Tomb level 2: dead after a loot walk away from the pets"). The 18:04:36 layout (test_zoa_on_pets_vet), the planner
    # made to see only a 60-step way. Before: its first moves walked
    import agent_link
    zoa_at = (6909, 2024, -90)
    w = tidal_world((6899, 2019), [{"key": "astral zoa", "at": list(zoa_at)}], z=-90, team="phoenix_incubus")
    z = next(m for m in w.mobs.values() if m.kind == "monster")
    z.hits = z.hits_max = 10 ** 6
    z.spec = {**z.spec, "step_s": 999.0}
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    ala.hits = int(ala.hits_max * 0.5)          # in the runner's first view (not left to the zoa's first shot landing)
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        p.x, p.y = 6910, 2022
        p.mode, p.kill, p.target, p.next_step = "kill", z.serial, z.serial, 1e9
        w._warm(p, True)
    z.target, z.threat = ala.serial, {ala.serial: 1e9}
    w._warm(z, True)
    orig = agent_link.Mover.plan
    start = tuple(w.player.pos[:2])
    way = [start] + [(start[0] - i, start[1]) for i in range(1, 31)] + [(start[0] - i, start[1]) for i in range(29, -1, -1)]

    def plan(mover, st, goal, mobiles=True, max_steps=None, through_fields=False, refused=True, items=True):
        _, walk = orig(mover, st, goal, mobiles, None, through_fields, refused, items)
        return (None if max_steps is not None and len(way) - 1 > max_steps else way), walk
    agent_link.Mover.plan = plan
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(2.5)
            loop.team.to_pet(loop.state())
            at = tuple(w.player.pos[:2])
    finally:
        agent_link.Mover.plan = orig
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue()
    check("not a step of the 60-step way; 'no route within ... steps' (before: walked west along it)",
          at == start and "to a hurt pet: no route within" in log,
          f"at {at} from {start} {[ln for ln in log.splitlines() if 'hurt pet' in ln][-2:]}")



def test_rejoin_detour():
    print("== the walk back to the pets refuses a detour: 'All Follow Me' instead of a route longer than twice their "
          "distance + TO_PET_DETOUR_STEPS ==")
    # live 2026-10-31 19:14:53 (hunt-20261031-184304-5745): a 156-step route round a zoa's reach led away from the pets;
    # rejoin's walk had no route bound (docs/NOTES.md "Tidal Tomb level 2: the leave without the pets"). The planner made
    # to see only a 60-step way to pets 11 off. Before: its first moves walked
    import agent_link
    w = tidal_world((6899, 2019), [], z=-90, team="phoenix_incubus")
    loop, clock, store, patched = hurt_loop(w, 100)
    for p, y in zip(w.pets(), (2022, 2023)):
        w._teleport(p, (6910, y, -90))
        w._moved(p)
        p.next_step = 1e9
    orig = agent_link.Mover.plan
    start = tuple(w.player.pos[:2])
    way = [start] + [(start[0] - i, start[1]) for i in range(1, 31)] + [(start[0] - i, start[1]) for i in range(29, -1, -1)]

    def plan(mover, st, goal, mobiles=True, max_steps=None, through_fields=False, refused=True, items=True):
        _, walk = orig(mover, st, goal, mobiles, None, through_fields, refused, items)
        return (None if max_steps is not None and len(way) - 1 > max_steps else way), walk
    agent_link.Mover.plan = plan
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(1.0)
            f0 = w.metrics["follow_commands"]
            loop.team.rejoin(loop.state())
            at, follows = tuple(w.player.pos[:2]), w.metrics["follow_commands"] - f0
    finally:
        agent_link.Mover.plan = orig
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue()
    check("not a step of the 60-step way; 'no walk round to it; All Follow Me instead' (before: walked west along it)",
          at == start and follows == 1 and "no walk round to it" in log and loop.team.rejoin_why,
          f"at {at} from {start}, follows {follows} {[ln for ln in log.splitlines() if 'back to' in ln][-2:]}")


def _shooter_case(key, logan, loop_hits=None, extra=()):
    """The 12:36 layout (_zoa_case) with a Tidal Tomb shooter at ZOA_L2 in war mode on the first pet, held in place, its
    shots not diverted to Logan (at_player_p 0) -> (world, shooter, [(t, victim, number rolled)] of its, the loop or
    None)."""
    w = tidal_world(logan, [{"key": key, "at": list(ZOA_L2)}], z=ZOA_L2[2], team="phoenix_incubus")
    m = next(x for x in w.mobs.values() if x.kind == "monster")
    m.hits = m.hits_max = 10 ** 6
    m.spec = {**m.spec, "step_s": 999.0, "ranged": {**m.spec["ranged"], "at_player_p": 0.0}}
    run = hurt_loop(w, loop_hits, extra) if loop_hits is not None else None
    for p in w.pets():
        w._place(p, (PETS_L2[0], PETS_L2[1], ZOA_L2[2]), d=0)
        p.hits = p.hits_max = 10 ** 6
        p.mode = "stay"
        p.next_step = 1e9
    tgt = w.pets()[0]
    m.target, m.threat = tgt.serial, {tgt.serial: 1e9}
    w._warm(m, True)
    hits, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if by is m:
            hits.append((round(w.t, 2), victim, amount))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    return w, m, hits, run


def test_shooter_hits():
    print("== Tidal Tomb: a drowned mariner's shot every 4.0 s, 55 % of them hitting, and a soulcatcher's spell every "
          "~5.7 s, on their target and on everyone of us within 1 of it; Logan at 2 never; Logan's own numbers ==")
    # live (docs/NOTES.md "Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the shooters' hits"): the mariner
    # 202 shots 4.0 s apart, 112 hitting, 159 of 161 of us within 1 of its target hit, 0 of 132 at 2+, Logan 15-39; the
    # soulcatcher 98 of 106 within 1, 0 of 242 at 2+, Logan 28-37. Before: one target, the mariner every 1.57 s (38-42
    # on Logan), the soulcatcher every 2.73 s (37-48)
    for key, every, lo, hi, share in (("drowned mariner", 4.0, 15, 39, (0.35, 0.75)),
                                       ("soulcatcher", 5.7, 28, 37, (0.75, 1.0))):
        out = {}
        for d in (1, 2):
            w, m, hits, _ = _shooter_case(key, (PETS_L2[0] - d, PETS_L2[1] + d))
            for o in w.team():
                o.hits = o.hits_max = 10 ** 6
            casts = []
            orig_cast = w._cast
            # the shooter's own: since 2026-12-12 AlaFlambe on its target casts back from where she stands, 9 off
            # (live: from where she stood within 12 on 'All Kill', docs/SIM.md "Pets: where they fight from")
            w._cast = lambda mob, tgt, ranged, m=m: (casts.append(round(w.t, 2)) if mob is m else None,
                                                    orig_cast(mob, tgt, ranged))
            w.run_until(w.t + 120.0)
            out[d] = (casts, hits)
        casts, hits = out[1]
        gaps = [b - a for a, b in zip(casts, casts[1:])]
        lands = sorted({t for t, _, _ in hits})
        logan = [n for _, v, n in hits if v.kind == "player"]
        pet_t = [t for t, v, _ in hits if v.kind == "pet"]
        check(f"{key}: casts every ~{every} s; {share[0]:.0%}-{share[1]:.0%} of them land, each on both pets and on "
              f"Logan 1 from them ({lo}-{hi}); Logan 2 off never",
              len(casts) >= 120 / every * 0.8 and all(every * 0.8 <= g <= every * 1.2 for g in gaps)
              and share[0] <= len(lands) / len(casts) <= share[1] and len(pet_t) == 2 * len(lands)
              and len(logan) == len(lands) and all(lo - 1 <= n <= hi + 1 for n in logan)
              and not any(v.kind == "player" for _, v, _ in out[2][1]) and out[2][1],
              f"casts {len(casts)} lands {len(lands)} Logan {logan[:6]} at 2: "
              f"{sum(1 for _, v, _ in out[2][1] if v.kind == 'player')} of {len(out[2][1])}")


def test_shooter_stand_off():
    print("== a drowned mariner fighting the pets 10 off, Logan 1 from them: the stand-off takes him 2+ off the pets "
          "(tamer.TARGET_AREA from its ranged_observed area_r), out of its hits on them ==")
    # live: 13 of 14 of Logan's mariner hits came with him within 1 of its target, a pet (docs/NOTES.md "Tidal Tomb: the
    # zoas' lightning, the scorch's susceptibility, the shooters' hits"). Before: TARGET_AREA had the zoas only, and the
    # cover out of its sight took him to (6895, 2063), 1 from the pets, for 12 s of its shots
    from agent_link import cheb
    w, m, hits, (loop, clock, store, patched) = _shooter_case("drowned mariner", (PETS_L2[0] - 1, PETS_L2[1] + 1),
                                                              loop_hits=100, extra=("--no-peace",))
    buf, near = io.StringIO(), 0.0
    try:
        with contextlib.redirect_stdout(buf):
            t0 = last = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 30 and w.player.alive:
                loop.tick()
                now = tamer.time.monotonic()
                if cheb(w.player.pos, PETS_L2) <= 1:
                    near += now - last
                last = now
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    on_us = [(t, round(n)) for t, v, n in hits if v.kind == "player"]
    check("in 30 s Logan stands within 1 of the pets under 2 s (the first tick's step out) and ends 2+ off; 'area hit on "
          "its target: the awake drowned mariner ... keeping 2+ off the pets within 11 of it' (before: 12 s at 1 from "
          "them, the cover's tile)",
          tamer.TARGET_AREA.get("drowned mariner") == (11, 2) and tamer.TARGET_AREA.get("soulcatcher") == (11, 2)
          and near < 2.0 and cheb(w.player.pos, PETS_L2) >= 2
          and "area hit on its target: the awake drowned mariner" in out and "keeping 2+ off the pets within 11" in out,
          f"within 1 for {near:.1f} s, Logan hit {on_us}, ends {w.player.pos} ({cheb(w.player.pos, PETS_L2)} from the "
          f"pets) {[ln for ln in out.splitlines() if 'stand-off' in ln or 'area hit' in ln or 'cover:' in ln][:3]}")
    check("...the zoas' lightning (one every 22-87 s) widens no zone: the zoas keep their 4 (TARGET_AREA_EVERY_S)",
          tamer.TARGET_AREA.get("combustive zoa") == (12, 4) and tamer.TARGET_AREA.get("astral zoa") == (11, 4)
          and "toxic zoa" not in tamer.TARGET_AREA, str(tamer.TARGET_AREA))


def test_loose_on_us():
    print("== a razorfin beside us attacking us while the pets fight a zoa beside them: it becomes the target and gets "
          "'All Kill' at once ==")
    # simulator level 2 (docs/SIM.md "Tidal Tomb: the zoas' lightning, ..."): 7 of 24 deaths a fin alone on Logan, the
    # pets at full hits 5-10 off on a zoa they fought: the target stayed the zoa (it fought the pets) and nobody went at
    # the fin. Before: pick_target kept the zoa
    import loop_hunt
    w = tidal_world(LOGAN_L2, [{"key": "astral zoa", "at": [PETS_L2[0] + 1, PETS_L2[1], ZOA_L2[2]]},
                               {"key": "razorfin", "at": [LOGAN_L2[0] - 1, LOGAN_L2[1], ZOA_L2[2]]}],
                    z=ZOA_L2[2], team="phoenix_incubus")
    zoa = next(x for x in w.mobs.values() if x.key == "astral zoa")
    fin = next(x for x in w.mobs.values() if x.key == "razorfin")
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            for p in w.pets():
                w._place(p, (PETS_L2[0], PETS_L2[1], ZOA_L2[2]), d=0)
                p.mode, p.next_step = "stay", 1e9
            for x in (zoa, fin):
                x.hits = x.hits_max = 10 ** 6
                x.spec = {**x.spec, "step_s": 999.0}
                w._warm(x, True)
            zoa.target, fin.target = w.pets()[0].serial, w.player.serial
            clock.advance(0.5)
            now = tamer.time.monotonic()
            loop.hurt_t.update({zoa.serial: now, w.pets()[0].serial: now, w.player.serial: now})
            loop.engaged = zoa.serial
            st = loop.state()
            picked = loop.pick_target(st)
            loop.fight(picked)
            said = [p.kill for p in w.pets()]
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the razorfin on us is the target (not the zoa the pets fight) and the pets are sent at it at once: "
          "'... on us and the pets on ...: it is the target now' (before: the zoa kept)",
          picked == fin.serial and fin.serial in said and "it is the target now" in buf.getvalue()
          and loop_hunt.LOOSE_R == 1,
          f"picked {picked:#x} (fin {fin.serial:#x}, zoa {zoa.serial:#x}), the pets' kill {said}, "
          f"{buf.getvalue().splitlines()[-3:]}")


FZ_L2 = (6823, 1942, -121)      # Tidal Tomb level 2, live 2026-11-24 14:22:47 (hunt-20261124-135129-ffbb): the frenzyfin
LOGAN_FZ = (6823, 1944)          # ...hitting Logan from 2 tiles...
BUSSIN_FZ = (6824, 1940)         # ...Bussin on a giant pincer crab beside him, AlaFlambe dead at (6824, 1942)...
ZOA_FZ = (6823, 1930, -103)      # ...and the awake toxic zoa on Bussin, 14 from Logan, the target since 14:22:32


def test_frenzyfin_reach():
    print("== level 2, the live 14:22:47 layout: a frenzyfin passed over 15 s before hits Logan from 2 tiles (its reach), "
          "the target a toxic zoa 14 off on Bussin, AlaFlambe dead: the frenzyfin is on us, the target, 'All Kill' at "
          "it; no step off toward the zoa ==")
    # docs/NOTES.md "Tidal Tomb level 2: dead to a frenzyfin from 2 tiles": live attackers() read only a monster beside
    # us, Logan's own swings at the zoa 8 s before kept it "on us" 14 off, 'All Kill' at it, then "toxic zoa ... out of
    # our sight: stepping to (6820, 1940)" with the frenzyfin hitting him; dead 2.5 s later
    import loop_hunt
    from world.runtime import S2C
    w = tidal_world(LOGAN_FZ, [{"key": "frenzyfin", "at": list(FZ_L2)}, {"key": "toxic zoa", "at": list(ZOA_FZ)},
                               {"key": "giant pincer crab", "at": [6826, 1939, -121]}], z=-121, team="phoenix_incubus")
    mobs = {o.key: o for o in w.mobs.values() if o.kind == "monster"}
    fz, zoa, crab = mobs["frenzyfin"], mobs["toxic zoa"], mobs["giant pincer crab"]
    bussin = next(p for p in w.pets() if p.name == "Bussin")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=[(6824, 1943) if p is bussin else (6824, 1942) for p in w.pets()])
    loop.team.guard_needed = False                      # hurt_loop said 'All Guard Me'
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            w.die(ala, None)
            w._place(bussin, (*BUSSIN_FZ, FZ_L2[2]), d=0)     # rostered beside Logan (team.setup), then on the crab
            flags = w._flags                            # the zoa's war flag read off between its casts, as live
            w._flags = lambda m, on: flags(m, on and m is not zoa)     # (14:22:44-47.46): no area zone round Bussin
            for m, on in ((crab, bussin), (zoa, bussin), (fz, w.player)):
                m.hits = m.hits_max = 10 ** 6
                m.target = on.serial
                w._warm(m, True)
            bussin.target = crab.serial
            clock.advance(0.5)
            now = tamer.time.monotonic()
            loop.hurt_t.update({w.player.serial: now, bussin.serial: now, crab.serial: now})   # its hit on him
            loop.skip[fz.serial] = now + loop_hunt.SKIP_S - 15.0    # "dropping a frenzyfin ...", 14:22:32
            loop.engaged = zoa.serial                   # "target a toxic zoa", 14:22:32
            # Logan's swing (0x2F) at the zoa when beside it, 14:22:37.19
            loop.link.rt.feed_packet(S2C, bytes([0x2F, 0]) + w.player.serial.to_bytes(4, "big")
                                     + zoa.serial.to_bytes(4, "big"))
            st = loop.state()
            atts = loop.attackers(st)
            picked = loop.pick_target(st)
            loop.fight(picked)
            stepped = loop.team.bard_step(loop.state(), zoa.serial, peek=True)
            why = loop.team.step_why
            start, sent = clock.monotonic(), None
            while clock.monotonic() - start < tamer.KILL_AFTER_S + 2.0 and sent is None and picked == fz.serial:
                clock.advance(0.5)
                loop.hurt_t[w.player.serial] = tamer.time.monotonic()     # its swings on him
                loop.fight(picked)
                if bussin.kill == fz.serial:
                    sent = round(clock.monotonic() - start, 1)
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("the frenzyfin 2 off is on us ('in its melee reach'), the zoa 14 off not; it is the target and the pets are "
          "sent at it within KILL_AFTER_S + 2 s (before: passed over, the zoa kept, 'All Kill' at the zoa)",
          [(int(a["serial"], 16), a["dist"]) for a in atts] == [(fz.serial, 2)] and picked == fz.serial
          and sent is not None and "it is the target now" in out,
          f"attackers {[(a['name'], a['dist'], a['how']) for a in atts]}, picked {picked and hex(picked)} (fz "
          f"{fz.serial:#x}, zoa {zoa.serial:#x}), 'All Kill' at it after {sent} s | {out.splitlines()[-4:]}")
    check("...and no step off to see the zoa while it is on us (before: 'toxic zoa ... out of our sight: stepping to')",
          not stepped and why is not None and why[0] == "on us" and "to see the bard target" not in out,
          f"stepped {stepped} why {why}")


def test_frenzyfin_on_pet():
    print("== level 2, the live 14:22:17-32 layout: the target a frenzyfin hitting AlaFlambe from 1 tile, the pets on a "
          "kelpdweller, never on it: 'All Kill' at it after KILL_AFTER_S, not dropped at PIN_S as 'neither fighting the "
          "pets nor us' ==")
    # docs/NOTES.md "Tidal Tomb level 2: dead to a frenzyfin from 2 tiles": 15 s of waiting for it to come on while it
    # hit her 80 -> 27 %, then "dropping a frenzyfin ...: neither fighting the pets nor us for 15 s"
    import loop_hunt
    w = tidal_world((6825, 1934), [{"key": "frenzyfin", "at": [6826, 1937, -121]},
                                   {"key": "kelpdweller", "at": [6826, 1939, -121]}], z=-121, team="phoenix_incubus")
    mobs = {o.key: o for o in w.mobs.values() if o.kind == "monster"}
    fz, kelp = mobs["frenzyfin"], mobs["kelpdweller"]
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace", "--no-discord", "--no-provoke"),
                                            pets_at=[(6825, 1936) if p is ala else (6827, 1936) for p in w.pets()])
    loop.team.guard_needed = False                      # hurt_loop said 'All Guard Me'
    buf, sent = io.StringIO(), None
    try:
        with contextlib.redirect_stdout(buf):
            for m, on in ((fz, ala), (kelp, ala)):
                m.hits = m.hits_max = 10 ** 6
                m.target, m.spec = on.serial, {**m.spec, "step_s": 999.0}
                w._warm(m, True)
            for p in w.pets():
                p.hits = p.hits_max = 10 ** 6
                p.target, p.mode, p.next_step = kelp.serial, "stay", 1e9    # on the kelpdweller, as live
            start = clock.monotonic()
            while clock.monotonic() - start < loop_hunt.PIN_S + 2.0 and sent is None:
                clock.advance(0.5)
                now = tamer.time.monotonic()
                loop.hurt_t.update({ala.serial: now, kelp.serial: now})    # its swings on her; theirs on the kelp
                loop.fight(fz.serial)
                if ala.kill == fz.serial:
                    sent = clock.monotonic() - start
    finally:
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    check("'All Kill' at the frenzyfin within KILL_AFTER_S + 2 s ('hits a pet the pets leave alone'), never dropped "
          "(before: dropped after PIN_S, no 'All Kill')",
          sent is not None and sent <= tamer.KILL_AFTER_S + 2.0 and "dropping a frenzyfin" not in out
          and "hits a pet the pets leave alone" in out,
          f"sent after {sent} s | {out.splitlines()[-3:]}")


FIN_L3, ZOA_L3 = (7147, 2131, -50), (7153, 2144, -50)    # level 3's live 16:24:33 frenzyfin and combustive zoa


def test_patrol_spot_ranged_pet():
    print("== level 3, the live 16:24:35 layout: an idle giant combustive zoa 14 off, an idle greater frenzyfin 13 off "
          "the zoa: no 'All Patrol' at the zoa while a tile within PATROL_FIGHT_R of it is in the frenzyfin's range and "
          "sight (a pet fights from range, from any side), the reason logged; with PATROL_FIGHT_R 0 the spot as live ==")
    # docs/NOTES.md "Tidal Tomb level 3: first live run": 'All Patrol' to (7156, 2144), 3 from the zoa; AlaFlambe fought
    # it from (7156, 2140), 9 off the frenzyfin (range 10), which woke on her and killed both pets, then Logan
    import aggro

    def run(r):
        was, tamer.PATROL_FIGHT_R = tamer.PATROL_FIGHT_R, r
        w = tidal_world((7164, 2146), [{"key": "giant combustive zoa", "at": list(ZOA_L3)},
                                       {"key": "greater frenzyfin", "at": list(FIN_L3)}], z=-50, team="phoenix_incubus")
        loop, clock, store, patched = hurt_loop(w, 100, ("--patrol-pull",))
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                st = loop.state()
                v = aggro.View(loop, st)
                zoa = next(m for m in v.mobs if m["kind"] == "giant combustive zoa")
                fin = next(m for m in v.mobs if m["kind"] == "greater frenzyfin")
                spot = loop.team.patrol_spot(v, zoa)
                sent = loop.team.patrol_pull(st, zoa["serial"], any_kind=True)
                # live AlaFlambe's tile, 4 off the zoa: in the frenzyfin's range (10) and sight
                seen = v.sees(fin, (7156, 2140, -50), fin["r"])
        finally:
            tamer.PATROL_FIGHT_R = was
            store.close()
            simclock.uninstall(patched)
        return spot and spot[:2], seen, sent, out.getvalue()
    spot, seen, sent, out = run(tamer.PATROL_FIGHT_R)
    check("live AlaFlambe's tile (7156, 2140) in the frenzyfin's range and sight; no spot, no 'All Patrol', 'the pets "
          "would fight it within 5 of it in the range and sight of the idle greater frenzyfin' logged",
          seen and spot is None and not sent and "in the range and sight of the idle greater frenzyfin" in out,
          f"seen {seen} spot {spot} sent {sent} | {out.splitlines()[-2:]}")
    spot0, _, sent0, _ = run(0)
    check("...with PATROL_FIGHT_R 0 (before) a spot beside the zoa and 'All Patrol'", spot0 is not None and sent0,
          f"spot {spot0} sent {sent0}")


MAUS_CLUSTER = [("corpse purger", (5266, 650)), ("corpse purger", (5273, 655)), ("bound soul", (5265, 661)),
                ("bound soul", (5265, 648)), ("bound soul", (5273, 657)), ("bound soul", (5274, 646))]


def test_patrol_purger_cluster():
    print("== Maus 3, the live 00:03:37 layout: two idle corpse purgers and four idle bound souls 8-17 off; 'All Patrol' "
          "at the near purger with the other purger and the souls in its fight's sight (the user: the pets can take two "
          "purgers and a bound soul), the cluster fought, no patrol leg away from it ==")
    # live 2026-12-13 00:03:37-00:04:16 (hunt-20261212-235847-e6e2): every way in refused (back off; "no 'All Patrol' ...
    # in the range and sight of the idle corpse purger / bound soul ... (an area hitter)"; the souls passed over for a
    # purger seeing the way), then "patrol to (5258, 628): route 119 steps". sim/fight0337.py; before the fix 0 of 6 killed
    # in 24 seeds and the crawl gone within 3 s
    import crawl
    from agent_link import Abort
    middle = (5269, 653)
    out = []
    for seed in (1, 2):
        w = world_with([{"key": k, "at": [x, y, 0]} for k, (x, y) in MAUS_CLUSTER], seed=seed, start=(5257, 653),
                       team="phoenix_incubus")
        cluster = [m for m in w.mobs.values() if m.kind == "monster"]
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5255, 653), (5255, 653)))
        far = [0]
        world_tick = clock.on_advance

        def watch(now):
            world_tick(now)
            if any(m.alive for m in cluster):
                far[0] = max(far[0], sim_cheb(w.player.pos, middle))
        clock.on_advance = watch
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
                loop.crawl.setup(loop.state())
                t0 = crawl.time.monotonic()
                while crawl.time.monotonic() - t0 < 90 and w.player.alive and not w.player.ghost:
                    loop.tick()
        except Abort:
            pass
        finally:
            store.close()
            simclock.uninstall(patched)
        out.append((seed, sum(1 for m in cluster if not m.alive), far[0], w.metrics["deaths"],
                    "'All Patrol' to (" in log.getvalue()))
    check("2 seeds: 'All Patrol' at a purger, 2+ of the cluster killed in 90 s, Logan never 16+ off its middle while "
          "one lives, no death", all(sent and k >= 2 and f < 16 and not d for _, k, f, d, sent in out),
          f"(seed, killed of 6, farthest off the middle, deaths, patrol sent) {out}")


def test_pets_fight_from_range():
    print("== Maus 3, the live 00:08:48 layout: a master reanimator passed over 6 s before wakes on the pets, which cast "
          "at it from 4 off: they are fighting (no 'All Follow Me' off it, no patrol), the pass-over ends and it is "
          "fought ==")
    # live 2026-12-13 00:08:42-00:08:59 (hunt-20261212-235847-e6e2, capture 20261212_135714): "passing over a master
    # reanimator ...: it can't see us from 8 tiles"; its war flag 00:08:47.97, the pets' casts at it from (5243, 720), its
    # hits 100 -> 73; "Bussin at (5243, 720) (9 tiles) stands where it stood at our walk back 3 s ago, no fight of ours
    # there: 'All Follow Me'", then "patrol to (5258, 661): route 73 steps". sim/fight0337.py 0848
    import crawl
    from agent_link import Abort
    w = world_with([{"key": "master reanimator", "at": [5239, 724, 0]}, {"key": "shadowguard", "at": [5227, 720, 0]}],
                   seed=1, start=(5244, 717), team="phoenix_incubus")
    rean = next(m for m in w.mobs.values() if m.key == "master reanimator")
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5243, 720), (5243, 720)))
    bussin = next(p for p in w.pets() if p.name == "Bussin")
    rean.target, rean.threat = bussin.serial, {bussin.serial: 50}
    w._warm(rean, True)
    loop.skip[rean.serial] = crawl.time.monotonic() + 54.0
    loop.team.kept_off[rean.serial] = crawl.time.monotonic() + 56.0
    far = [0]
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        if rean.alive:
            far[0] = max(far[0], sim_cheb(w.player.pos, rean.pos))
    clock.on_advance = watch
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            loop.crawl.setup(loop.state())
            t0 = crawl.time.monotonic()
            while crawl.time.monotonic() - t0 < 30 and w.player.alive and not w.player.ghost and rean.alive:
                loop.tick()
    except Abort:
        pass
    finally:
        store.close()
        simclock.uninstall(patched)
    text = log.getvalue()
    check("no 'All Follow Me', it dead within 30 s, Logan never 12+ off it while it lived, 'its pass-over ends' logged",
          "all follow me" not in text.lower() and not rean.alive and far[0] < 12 and "its pass-over ends" in text,
          f"alive {rean.alive} farthest {far[0]} | {[ln for ln in text.splitlines() if 'Follow' in ln or 'pass-over' in ln][:3]}")


def test_patrol_far_back():
    print("== level 2, the live 19:46:00 layout: an idle astral zoa 4 off, the pets beside Logan; 'All Patrol' went out "
          "from there (its volley's 7 round the pets reached him wherever they fought). With PATROL_BACK_IN_RANGE: first "
          "back to 12+ off it (keep 7 + PATROL_FIGHT_R) by a route never nearer it, then the patrol; with the idle "
          "voidfin and toxic zoa south of him (live) no such tile: 'sending them from here' and the patrol as before ==")
    # docs/NOTES.md "Tidal Tomb level 2: stand-off hops with the pets on follow" (19:46): 'All Patrol' to (6840, 2006), 1
    # from the zoa, Logan 4 off; AlaFlambe fought from 2 behind him and no tile in 6 steps was clear of the volley's reach
    def run(south):
        z = -56
        spawns = [{"key": "astral zoa", "at": [6841, 2006, z]}] + ([{"key": "voidfin", "at": [6850, 2022, z]},
                                                                     {"key": "toxic zoa", "at": [6841, 2023, z]}]
                                                                    if south else [])
        w = tidal_world((6839, 2010), spawns, z=z, team="phoenix_incubus")
        loop, clock, store, patched = hurt_loop(w, 100, ("--patrol-pull",), pets_at=((6839, 2009), (6839, 2009)))
        az = next(o for o in w.mobs.values() if o.key == "astral zoa")
        was = (tamer.PATROL_FAR_BACK, tamer.PATROL_BACK_IN_RANGE)
        tamer.PATROL_FAR_BACK = tamer.PATROL_BACK_IN_RANGE = True    # both off by default (no gain in the batches)
        path, tick, sent_from = [w.player.pos[:2]], clock.on_advance, None

        def watch(now):
            tick(now)
            if path[-1] != w.player.pos[:2]:
                path.append(w.player.pos[:2])
        clock.on_advance = watch
        try:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                clock.advance(0.3)
                for _ in range(3):
                    loop.team.patrol_pull(loop.state(), az.serial, any_kind=True)
                    if loop.team.patrol is not None:
                        sent_from = w.player.pos[:2]
                        break
                    clock.advance(0.5)
        finally:
            tamer.PATROL_FAR_BACK, tamer.PATROL_BACK_IN_RANGE = was
            clock.on_advance = tick
            store.close()
            simclock.uninstall(patched)
        return sent_from, path, az.pos[:2], buf.getvalue()
    sent_from, path, zoa, log = run(False)
    check("open south: 'first back to', the walk never nearer the zoa, 'All Patrol' from 12+ off it (before: from 4 off)",
          "first back to" in log and sent_from is not None and sim_cheb(sent_from, zoa) >= 12
          and all(sim_cheb(t, zoa) >= sim_cheb(path[0], zoa) for t in path), f"from {sent_from} {path}")
    sent_from, path, zoa, log = run(True)
    check("the voidfin and toxic zoa south (live): 'no tile that far off ...; sending them from here' and 'All Patrol' "
          "from 4 off as before", "sending them from here" in log and sent_from == (6839, 2010), f"from {sent_from}")


def test_vet_walk_off_melee():
    print("== level 3, the live 16:25:12 layout: an awake greater frenzyfin (reach 2) on AlaFlambe from 2, her at 40 %, "
          "Logan 7 off her: the walk to vet her stops 4+ off the frenzyfin (MELEE_KEEP), 3 with it off ==")
    # docs/NOTES.md "Tidal Tomb level 3: first live run": "to a hurt pet: (7157, 2142), 5 from LayMore ..., 0 into an
    # area hit's reach", 3 off the frenzyfin fighting her from 2; she died and it killed Logan from there in 2.7 s
    def run(keep):
        was, tamer.MELEE_KEEP = tamer.MELEE_KEEP, keep
        w = tidal_world((7159, 2140), [{"key": "greater frenzyfin", "at": [7154, 2144, -50]}], z=-50,
                        team="phoenix_incubus")
        fin = next(m for m in w.mobs.values() if m.kind == "monster")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        loop, clock, store, patched = hurt_loop(w, 100)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                w._place(ala, (7152, 2144, -50), d=0)    # rostered beside Logan (team.setup), then on the frenzyfin
                for o in (fin, *w.pets()):
                    o.hits = o.hits_max = 10 ** 6
                w.hurt(ala, ala.hits_max * 0.6, fin, "melee")
                fin.target, fin.threat, fin.spec = ala.serial, {ala.serial: 1e6}, {**fin.spec, "step_s": 999.0,
                                                                                     "melee": None, "specials": []}
                w._warm(fin, True)
                for p in w.pets():
                    p.mode, p.next_step = "stay", 1e9
                clock.advance(0.5)
                walked = loop.team.to_pet(loop.state())
        finally:
            tamer.MELEE_KEEP = was
            store.close()
            simclock.uninstall(patched)
        return walked, sim_cheb(w.player.pos, fin.pos), sim_cheb(w.player.pos, ala.pos), out.getvalue()
    walked, d_fin, d_ala, out = run(True)
    check("walked into the vet supplies' reach of her, 4+ off the frenzyfin ('4+ off it' logged)",
          walked and d_fin >= 4 and d_ala <= 5 and "keeping 4+ off it" in out,
          f"walked {walked} off the frenzyfin {d_fin} off her {d_ala} | {out.splitlines()[-3:]}")
    walked0, d_fin0, d_ala0, _ = run(False)
    check("...with MELEE_KEEP off (before) 3 off it", walked0 and d_fin0 <= 3 and d_ala0 <= 5,
          f"walked {walked0} off the frenzyfin {d_fin0} off her {d_ala0}")


def test_war_flicker_awake():
    print("== level 3, the live 16:25:13 instant: the greater frenzyfin's war flag drops 0.6 s as the pet it fought dies, "
          "Logan 3 off: still awake (aggro.WAR_HOLD_S), no 'duck: the idle greater frenzyfin'; idle once the hold is "
          "over; with WAR_HOLD_S 0 the live duck ==")
    # docs/NOTES.md "Tidal Tomb level 3: first live run": its flag off 16:25:13.146-13.768 at LayMore's death, "duck: the
    # idle greater frenzyfin 0x000520B4 at (7154, 2144) has us in its range and sight, 3 off, no pet nearer"
    import aggro

    def run(hold):
        was, aggro.WAR_HOLD_S = aggro.WAR_HOLD_S, hold
        w = tidal_world((7157, 2142), [{"key": "greater frenzyfin", "at": [7154, 2144, -50]}], z=-50,
                        team="phoenix_incubus")
        fin = next(m for m in w.mobs.values() if m.kind == "monster")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=[(7156, 2142) if p is ala else (7160, 2140)
                                                                for p in w.pets()])
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                w._place(ala, (7152, 2144, -50), d=0)    # rostered beside Logan (team.setup), then on the frenzyfin
                fin.hits = fin.hits_max = 10 ** 6
                fin.spec = {**fin.spec, "step_s": 999.0, "melee": None, "specials": []}
                fin.target, fin.threat = ala.serial, {ala.serial: 1e6}
                w._warm(fin, True)
                clock.advance(0.2)
                aggro.View(loop, loop.state())          # seen in war mode
                w.die(ala, fin)
                fin.target, fin.threat = None, {}
                w._warm(fin, False)                     # the flag's drop
                clock.advance(0.6)
                st = loop.state()
                war = next(m["war"] for m in aggro.View(loop, st).mobs if m["serial"] == fin.serial)
                loop.team.duck_t = -1e9
                loop.team.duck(st)
                loop.team.war_seen[fin.serial] = tamer.time.monotonic() - aggro.WAR_HOLD_S - 0.1
                later = next(m["war"] for m in aggro.View(loop, loop.state()).mobs if m["serial"] == fin.serial)
        finally:
            aggro.WAR_HOLD_S = was
            store.close()
            simclock.uninstall(patched)
        return war, later, "the idle greater frenzyfin" in out.getvalue(), out.getvalue()
    war, later, idle, out = run(aggro.WAR_HOLD_S)
    check("0.6 s into the drop it counts as awake, no duck from 'the idle greater frenzyfin'; idle after the hold",
          war and not idle and not later, f"awake {war} idle duck {idle} after the hold awake {later} | "
                                          f"{out.splitlines()[-2:]}")
    war0, _, idle0, _ = run(0.0)
    check("...with WAR_HOLD_S 0 (before) idle, and the duck from it", not war0 and idle0, f"awake {war0} duck {idle0}")


def test_loot_off_melee():
    print("== level 2: a voidfin's corpse by an awake giant pincer crab (reach 2) fighting AlaFlambe: no loot tile within "
          "its keep (MELEE_KEEP, 4); a wait while every tile in reach is in it; with it off, looted from 3 off it ==")
    # simulator 2026-12-12, test_tidal_leave_crab seed 8 (pet casts at their measured reach): "to the corpse: looting from
    # (6906, 2051)" walked beside the crab fighting the pets, "stopped (hit on the way, 100 -> 65 hits)", pinched again
    # 6 s later
    import combat

    def run(keep, corpse_at):
        was, tamer.MELEE_KEEP = tamer.MELEE_KEEP, keep
        w = tidal_world((6913, 2055), [{"key": "giant pincer crab", "at": [6906, 2049, -100]},
                                       {"key": "voidfin", "at": [*corpse_at, -100]}], z=-100, team="phoenix_incubus")
        crab = next(m for m in w.mobs.values() if m.key == "giant pincer crab")
        fin = next(m for m in w.mobs.values() if m.key == "voidfin")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        loop, clock, store, patched = hurt_loop(w, 100)
        world_tick, near = clock.on_advance, [99]

        def watch(now):
            world_tick(now)
            near[0] = min(near[0], sim_cheb(w.player.pos, crab.pos))
        clock.on_advance = watch
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                w._place(ala, (6905, 2048, -100), d=0)
                for o in (crab, *w.pets()):
                    o.hits = o.hits_max = 10 ** 6
                crab.spec = {**crab.spec, "melee": None, "specials": [], "step_s": 999.0}
                crab.target, crab.threat = ala.serial, {ala.serial: 1e9}
                w._warm(crab, True)
                for p in w.pets():
                    p.mode, p.target, p.next_step = "stay", None, 1e9
                w.die(fin, None)
                corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == fin.serial)
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 500, "container": corpse,
                                             "kind": "gold"}
                clock.advance(1.0)
                c = {"mob": fin.serial, "name": "a voidfin", "x": corpse_at[0], "y": corpse_at[1],
                     "t": tamer.time.monotonic(), "corpse": corpse}
                loop.corpses.append(c)
                loop.loot(c)
        finally:
            tamer.MELEE_KEEP = was
            store.close()
            simclock.uninstall(patched)
        left = sum(1 for it in w.items.values() if it.get("container") == corpse)
        return near[0], left, c in loop.corpses, out.getvalue()
    d, left, queued, out = run(True, (6907, 2050))
    check("a corpse 1 off the crab, every tile in reach within 3 of it: not looted yet, kept queued ('not looting a "
          "voidfin yet'), never within 3", d >= 4 and queued and left > 0 and "not looting a voidfin yet" in out,
          f"nearest {d} left {left} queued {queued} | {out.splitlines()[-2:]}")
    d0, left0, _, _ = run(False, (6907, 2050))
    check("...with MELEE_KEEP off (before) looted from 3 off it", d0 <= 3 and left0 == 0, f"nearest {d0} left {left0}")
    d, left, queued, out = run(True, (6906, 2051))
    check("a corpse 2 off it with a tile in reach 4+ off: looted from there, never within 3",
          d >= 4 and left == 0 and not queued, f"nearest {d} left {left} queued {queued} | {out.splitlines()[-2:]}")


L1948_PETS = (6848, 2033, -69)  # level 2, live 2026-12-12 19:48:13-34 (capture 20261212_135714): both pets' tile
L1948_SPAWNS = [{"key": "astral zoa", "at": [6850, 2038, -71]}, {"key": "biolumen shellpod", "at": [6848, 2035, -70]},
                {"key": "lighthouse shellpod", "at": [6867, 2024, -70]},
                {"key": "combustive zoa", "at": [6866, 2018, -70]}]


def test_pets_fighting_hold():
    print("== level 2, the live 19:48:15 layout: the pets on a biolumen shellpod 5 off the awake astral zoa we target, "
          "Logan 7 off them: no 'toward a target' walk away from them while they fight; the walk back to them from 12 "
          "off ends out of the zoa's reach round them and the least deep in its volley's ==")
    # live 2026-12-12 19:48:16-34 (hunt-20261212-192913-259c): "toward a target: route 57 steps" took Logan 12 off the
    # pets past an idle lighthouse shellpod and combustive zoa; "back to Bussin at (6848, 2033) (12 tiles)" ended at
    # (6850, 2029), Bussin coming to 1 off it; 87 -> 27. On 88f6167 this layout walks 15 off them in 4 s (HEAD 829ad9c: 8
    # approach walks, 9 off) and the walk back ends at the live (6850, 2029), 3 into the volley's reach
    def setup(start):
        w = tidal_world(start, L1948_SPAWNS, z=-70, team="phoenix_incubus")
        mobs = {m.key: m for m in w.mobs.values() if m.kind == "monster"}
        loop, clock, store, patched = hurt_loop(w, 100)
        zoa, bio = mobs["astral zoa"], mobs["biolumen shellpod"]
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        with contextlib.redirect_stdout(io.StringIO()):
            for p in w.pets():
                w._place(p, L1948_PETS, d=0)
                p.hits = p.hits_max = 10 ** 6
                p.mode, p.target, p.next_step = "stay", bio.serial, 1e9
            for m in (zoa, bio):
                m.hits = m.hits_max = 10 ** 6
                m.spec = {**m.spec, "melee": None, "ranged": None, "specials": [], "step_s": 999.0}
                m.target, m.threat = ala.serial, {ala.serial: 1e9}
                w._warm(m, True)
            clock.advance(0.5)
        return w, loop, clock, store, patched, zoa
    w, loop, clock, store, patched, zoa = setup((6848, 2026))
    out, far = io.StringIO(), 0
    try:
        with contextlib.redirect_stdout(out):
            for _ in range(8):
                loop.fight(zoa.serial)
                clock.advance(0.5)
                far = max(far, sim_cheb(w.player.pos, L1948_PETS))
    finally:
        store.close()
        simclock.uninstall(patched)
    walks = sum("toward a target" in ln for ln in out.getvalue().splitlines())
    check("no approach walk while the pets fight; never farther from them than the 7 we start at",
          walks == 0 and far <= 7, f"walks {walks} farthest {far} | {out.getvalue().splitlines()[-2:]}")
    # tamer.REJOIN_CLEAR is off by default (the 16-run level 2 batch: damage on Logan 419 -> 572 an hour with it); on here
    # to keep the mechanism checked, as test_walk_in_fought does with tamer.PASS
    w, loop, clock, store, patched, zoa = setup((6860, 2025))
    out = io.StringIO()
    rejoin_clear, tamer.REJOIN_CLEAR = tamer.REJOIN_CLEAR, True
    try:
        with contextlib.redirect_stdout(out):
            loop.team.rejoin(loop.state())
            st = loop.state()
            pos = w.player.pos
            near = tamer.Team.zone_depth(loop.team.area_zone(st), pos)
            wide = tamer.Team.zone_depth(loop.team.area_zone(st, far=True), pos)
    finally:
        tamer.REJOIN_CLEAR = rejoin_clear
        store.close()
        simclock.uninstall(patched)
    check("(tamer.REJOIN_CLEAR on) the walk back: within --vet-range of them, out of the zoa's reach round them, less "
          "than the live tile's 3 into its volley's ('to (x, y), out of the area hits' reach')",
          sim_cheb(pos, L1948_PETS) <= 5 and near == 0 and wide < 3 and "out of the area hits' reach" in out.getvalue(),
          f"at {pos[:2]} off them {sim_cheb(pos, L1948_PETS)} depth {near} / far {wide} | "
          f"{[ln for ln in out.getvalue().splitlines() if 'back to' in ln][:1]}")


BEDROCK = (6886, 1957, -126)    # Tidal Tomb level 2's north strip, a live bedrock spawn (20261024_102346 20:53:13)


def test_tidal_bedrock_spray():
    print("== Tidal Tomb: an ocean bedrock's spray down its frontal cone at what it fights every ~7.8 s; beside it no "
          "hit; provoked, only on its provoke target ==")
    # live (docs/NOTES.md "The ocean bedrock's spray"): Logan hit 6 of 6 times in the cone (29-48), 0 of 20 outside;
    # provoked, its waves hit only the grouper it was set on (11 of ours in them untouched)
    def setup(logan, grouper=False):
        spawns = [{"key": "ocean bedrock", "at": list(BEDROCK)}]
        if grouper:
            spawns.append({"key": "ironscale grouper", "at": [BEDROCK[0], BEDROCK[1] - 1, BEDROCK[2]]})
        w = tidal_world(logan, spawns, z=BEDROCK[2])
        rolled, orig = [], w.hurt

        def hurt(victim, amount, by, kind="melee", *a, **kw):
            if kind == "spray":
                rolled.append((round(w.t, 2), victim, amount))
            orig(victim, amount, by, kind, *a, **kw)
        w.hurt = hurt
        mobs = {o.key: o for o in w.mobs.values() if o.kind == "monster"}
        b = mobs["ocean bedrock"]
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        w._place(gb, (BEDROCK[0], BEDROCK[1] + 1, BEDROCK[2]), d=0)
        for o in [b, w.player, *w.pets(), *mobs.values()]:
            o.hits = o.hits_max = 10 ** 6
        for p in w.pets():
            p.mode = "stay"
        if grouper:
            g = mobs["ironscale grouper"]
            # no Barding Break (a random (difficulty / 100) % a second, World._effects): the test is about the spray's
            # target, and the observed json's regeneration (2026-12-12, capture 20261212_135714) moved the break timing
            # (one landed at ~28 s of the 40 and the bedrock turned on GraveRobber)
            w.sc["bard"]["break_x"] = {**(w.sc["bard"].get("break_x") or {}), "provoke": 0.0}
            b.provoke, g.provoke = (g.serial, 1e9), (b.serial, 1e9)
            b.target, g.target = g.serial, b.serial
            w._warm(g, True)
        else:
            b.target, b.threat = gb.serial, {gb.serial: 1e9}
        w._warm(b, True)
        w.run_until(w.t + 40.0)
        return w, b, rolled
    w, b, rolled = setup((BEDROCK[0], BEDROCK[1] + 4))
    on_us = [(t, n) for t, v, n in rolled if v is w.player]
    on_gb = [t for t, v, n in rolled if v.name == "GraveRobber"]
    gaps = [round(b_ - a, 2) for a, b_ in zip(on_gb, on_gb[1:])]
    check("in the cone 4 tiles in front: 4+ sprays in 40 s 7.5-8.0 s apart, each on Logan 29-48 0.3 s after the tank",
          len(on_gb) >= 4 and all(7.45 <= g <= 8.05 for g in gaps) and len(on_us) == len(on_gb)
          and all(29 <= n <= 48 for _, n in on_us) and all(abs(t - g - 0.3) < 0.06 for (t, _), g in zip(on_us, on_gb)),
          f"tank {on_gb} gaps {gaps} us {on_us}")
    w, b, rolled = setup((BEDROCK[0] + 2, BEDROCK[1]))
    check("...beside it (2 east, the tank south): the tank sprayed, Logan never",
          any(v.name == "GraveRobber" for _, v, _ in rolled) and not any(v is w.player for _, v, _ in rolled),
          str([(t, v.name, round(n)) for t, v, n in rolled][:6]))
    w, b, rolled = setup((BEDROCK[0], BEDROCK[1] - 4), grouper=True)
    check("...provoked onto the grouper north of it, Logan 4 north in its waves: only the grouper hit",
          len(rolled) >= 4 and all(v.key == "ironscale grouper" for _, v, _ in rolled),
          str([(t, v.name, round(n)) for t, v, n in rolled][:6]))


def test_spray_stand_off():
    print("== the runner keeps out of an awake ocean bedrock's frontal cone (its spray) while the pets fight it ==")
    # user 2026-10-26: "I stand behind the ocean bedrock so it doesn't do its spray attack on me"
    w = tidal_world((BEDROCK[0], BEDROCK[1] + 3), [{"key": "ocean bedrock", "at": list(BEDROCK)}], z=BEDROCK[2])
    b = next(o for o in w.mobs.values() if o.kind == "monster")
    b.hits = b.hits_max = 10 ** 6
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    w._place(gb, (BEDROCK[0], BEDROCK[1] + 1, BEDROCK[2]), d=0)
    b.target, b.threat = gb.serial, {gb.serial: 1e9}
    w._warm(b, True)
    for p in w.pets():
        p.hits = p.hits_max = 10 ** 6
    sprayed, rolled, orig = [], [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if kind == "spray":
            (rolled if victim is w.player else sprayed).append(round(w.t, 1))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 40 and w.player.alive:
                loop.tick()
            st = loop.state()
            cone = loop.team.spray_cone(st, b.serial, st["world"]["mobiles"][f"0x{b.serial:08X}"], "ocean bedrock",
                                        loop.team.pets(st))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("in 40 s the pets were sprayed, Logan never; he ends out of its cone",
          sprayed and not rolled and tuple(w.player.pos[:2]) not in cone,
          f"pets sprayed at {sprayed[:5]}, Logan at {rolled}, ends {w.player.pos} facing {b.d}")


def _bedrock_case(logan, bedrock, pets, target, spawns=()):
    """Level 2 as live 2026-10-28 (capture 20261028_182147): Logan at `logan`, an ocean bedrock at `bedrock` in war mode
    on `target` ("pet": the first pet, "us": Logan) and held in place, no wave until a test sets its cd, the pets at
    `pets` on stay, everyone tough; `spawns` more monsters (idle)."""
    w = tidal_world(logan[:2], [{"key": "ocean bedrock", "at": list(bedrock)}, *spawns], z=logan[2])
    b = next(o for o in w.mobs.values() if o.key == "ocean bedrock")
    b.hits = b.hits_max = 10 ** 6
    b.spec = {**b.spec, "step_s": 999.0}                    # it stays where the live one stood
    b.cd["spray"] = 1e9
    loop, clock, store, patched = hurt_loop(w, 100)
    for p, xy in zip(w.pets(), pets):
        w._place(p, (xy[0], xy[1], logan[2]), d=0)
        p.hits = p.hits_max = 10 ** 6
        p.mode = "stay"
    tgt = w.pets()[0] if target == "pet" else w.player
    b.target, b.threat = tgt.serial, {tgt.serial: 1e9}
    w._warm(b, True)
    w._face(b, tgt)
    return w, b, loop, clock, store, patched


def _cone_of(loop, b):
    st = loop.state()
    return loop.team.spray_cone(st, b.serial, st["world"]["mobiles"][f"0x{b.serial:08X}"], "ocean bedrock",
                                loop.team.pets(st))


def test_spray_windup_fewest_steps():
    print("== an ocean bedrock winds up with Logan 7 down its cone: out by the fewest steps before the wave, not the "
          "5-step tile by the pets ==")
    # live 2026-10-28 22:18:03-05 (capture 20261028_182147, hunt-20261028-215803-e48f): the bedrock at (6949, 2059) facing
    # west at the pets 3 in front of it, Logan at (6942, 2060) 7 down its cone; "stand-off to (6947, 2056): 5 step(s)",
    # its action 18 at 22:18:04.08 came mid-walk, -42 at 04.97
    w, b, loop, clock, store, patched = _bedrock_case((6942, 2060, -100), (6949, 2059, -126),
                                                      ((6946, 2060), (6946, 2060)), "pet")
    hurts = _log_hurts(w)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            start, cone0 = tuple(w.player.pos[:2]), _cone_of(loop, b)
            b.cd["spray"] = w.t                                # its wind-up now
            while b.spray is None:
                clock.advance(0.05)
            walked = loop.team.stand_off(loop.state())
            clock.advance(2.0)                                 # past the wave's last ring
            cone = _cone_of(loop, b)
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = [ln for ln in buf.getvalue().splitlines() if "spray" in ln or "stand-off" in ln]
    out = next((ln for ln in lines if "ocean bedrock's spray: stepping out of its cone to" in ln), "")
    steps = int(re.search(r", (\d+) step\(s\)", out).group(1)) if out else None
    sprayed = [n for _, v, k, n in hurts if k == "spray" and v is w.player]
    check("from 7 down its cone at the wind-up: 'ocean bedrock's spray: stepping out of its cone to (x, y), N step(s)', "
          "N at most 3, not the live 5; the wave misses Logan; he ends out of the cone",
          start in cone0 and walked and steps is not None and steps <= 3 and not sprayed
          and tuple(w.player.pos[:2]) not in cone, f"{lines[:3]} sprayed {sprayed} at {w.player.pos}")


def test_spray_loot_wait():
    print("== a corpse whose every reachable tile within 2 lies in an awake ocean bedrock's cone: no walk in, kept "
          "queued ==")
    # live 2026-10-28 22:18:08-13 (capture 20261028_182147): the shellpod's corpse at (6944, 2060), the bedrock at
    # (6948, 2060) facing the pets at (6946, 2059-2060); Logan at (6949, 2056), out of the cone, walked "to the corpse" 4
    # steps to (6945, 2059), 3 down it (the tiles south of the corpse are wall), and its wave took -34
    w, b, loop, clock, store, patched = _bedrock_case(
        (6949, 2056, -126), (6948, 2060, -126), ((6946, 2060), (6946, 2059)), "pet",
        [{"key": "biolumen shellpod", "at": [6944, 2060, -107]}])
    pod = next(o for o in w.mobs.values() if o.key == "biolumen shellpod")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            w.die(pod, w.pets()[0])
            corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == pod.serial)
            clock.advance(0.5)
            start = tuple(w.player.pos[:2])
            spot, why = loop.team.loot_tile(loop.state(), (6944, 2060))
            c = {"mob": pod.serial, "name": "a biolumen shellpod", "x": 6944, "y": 2060, "t": tamer.time.monotonic(),
                 "corpse": corpse}
            loop.corpses.append(c)
            loop.loot(c)
            cone = _cone_of(loop, b)
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [ln for ln in buf.getvalue().splitlines() if "looting" in ln or "corpse" in ln]
    check("loot_tile: a wait, 'the corpse at (6944, 2060) lies in the ocean bedrock's spray cone, ...'",
          spot is None and bool(why) and why.startswith("the corpse at (6944, 2060) lies in the ocean bedrock's spray "
                                                        "cone"), f"{spot} {why}")
    check("the loot: 'not looting ... yet: the corpse at (6944, 2060) lies in the ocean bedrock's spray cone'; kept "
          "queued, Logan where he stood, out of the cone",
          any("not looting" in ln and "spray cone" in ln for ln in said) and c in loop.corpses
          and tuple(w.player.pos[:2]) == start and start not in cone, f"{said[:2]} at {w.player.pos}")


def test_spray_hold_awake():
    print("== an ocean bedrock wakes 10 tiles off coming at Logan: the hold goes on ('letting it come'), no patrol into "
          "its cone; a walk's route bends round an awake bedrock's cone ==")
    # live 2026-10-28 22:04:44-48 (capture 20261028_182147): "holding here: ocean bedrock in sight at 10 tiles: letting it
    # come"; it woke at 22:04:46 facing Logan, the hold ended, "patrol to (6955, 2055): route 7 steps" into its cone,
    # stopped at the pull range, the stand-off out, the patrol back in; its wave at 46.92, -42 at 48.36
    import nav
    w, b, loop, clock, store, patched = _bedrock_case((6958, 2047, -126), (6953, 2057, -126),
                                                      ((6957, 2047), (6958, 2046)), "us")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.2)
            st = loop.state()
            loop.team.update(st)
            hold = loop.team.hold_reason(st)
            stop = loop.team.pull_check(st)                    # the patrol's and an advance's stop
    finally:
        store.close()
        simclock.uninstall(patched)
    check("hold_reason: 'an awake ocean bedrock at N tiles, out of its spray cone: letting it come'; an advance (the "
          "patrol, an approach) stops on it",
          bool(re.fullmatch(r"an awake ocean bedrock at (9|10) tiles, out of its spray cone: letting it come", hold or ""))
          and stop == hold, f"hold {hold!r} stop {stop!r}")
    # the north strip (test_spray_stand_off's spawn): the bedrock facing the tank south of it, its cone wall to wall from 5
    # south; Logan 5 west and 4 south of it beside the cone, bound for 5 east: the straight way, 10 steps, crosses the cone
    x, y, z = BEDROCK
    w, b, loop, clock, store, patched = _bedrock_case((x - 5, y + 4, z), BEDROCK, ((x, y + 1), (x, y + 1)), "pet")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            clock.advance(0.2)
            st = loop.state()
            loop.team.update(st)
            cone = set(loop.team.spray_tiles(st))
            avoid = set(loop.mover.avoid.get("spray", ()))
            goal = (x + 5, y + 4)
            path, _ = loop.mover.plan(st, nav.within(goal, 0))
            loop.mover.avoid.clear()
            straight, _ = loop.mover.plan(st, nav.within(goal, 0))
    finally:
        store.close()
        simclock.uninstall(patched)
    inside = [tuple(t[:2]) for t in (path or []) if tuple(t[:2]) in cone]
    crossed = [tuple(t[:2]) for t in (straight or []) if tuple(t[:2]) in cone]
    check("the cone among the Mover's avoid tiles; the route to the far side goes round it, at most its edge tile by the "
          "wall (without them: through it)",
          bool(cone) and avoid == cone and (x - 5, y + 4) not in cone and goal not in cone and path is not None
          and len(inside) <= 1 and len(crossed) >= 4,
          f"{len(cone)} cone tiles, path {path and len(path)} steps, in the cone {inside}; without "
          f"{straight and len(straight)} steps, {len(crossed)} in it")


BUBBLES_AT = (6950, 2010)      # Tidal Tomb level 2: Logan's loot tile when the bubbles hit him (live 2026-10-28 21:13:48-58)


def test_tidal_bubbles():
    print("== Tidal Tomb: a clearwater grouper's volleys of 8 bubbles 7.5-9 s apart; each pops ~1.9 s after it lands, on "
          "each of us within 1 of it, once a volley ==")
    # live (docs/NOTES.md "Tidal Tomb: the clearwater grouper's bubbles"): 282 pops, 1.88-2.04 s after the landing; the
    # 52 hits all within 1 of the bubble, none on one of us hit by a bubble in the 2.5 s before
    x, y = BUBBLES_AT
    w = tidal_world(BUBBLES_AT, [{"key": "clearwater grouper", "at": [x - 1, y + 3, -126]}], z=-126)
    g = next(o for o in w.mobs.values() if o.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    w._place(gb, (x - 1, y + 2, -126), d=0)
    for o in [g, w.player, *w.pets()]:
        o.hits = o.hits_max = 10 ** 6
    for p in w.pets():
        p.mode = "stay"
    g.target, g.threat = gb.serial, {gb.serial: 1e9}
    w._warm(g, True)
    lands, pops, hits = [], [], []
    land0, pop0, hurt0 = w._bubble_land, w._bubble_pop, w.hurt

    def land(ms, tile, sp):
        lands.append((w.t, tile[:2]))
        land0(ms, tile, sp)

    def pop(it):
        pops.append((w.t, (it["x"], it["y"])))
        pop0(it)

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if kind == "bubble":
            hits.append((w.t, victim, victim.pos[:2], amount))
        hurt0(victim, amount, by, kind, *a, **kw)
    w._bubble_land, w._bubble_pop, w.hurt = land, pop, hurt
    w.run_until(w.t + 40.0)
    volleys = []
    for t, _ in lands:
        if volleys and t - volleys[-1][-1] < 3.0:
            volleys[-1].append(t)
        else:
            volleys.append([t])
    gaps = [round(b[0] - a[0], 2) for a, b in zip(volleys, volleys[1:])]
    check("4+ volleys in 40 s of 6-8 bubbles over under 0.8 s, 7.5-9.0 s apart",
          len(volleys) >= 4 and all(6 <= len(v) <= 8 and v[-1] - v[0] < 0.8 for v in volleys)
          and all(7.4 <= gp <= 9.1 for gp in gaps), f"sizes {[len(v) for v in volleys]} gaps {gaps}")
    life = [round(pt - lt, 2) for (lt, lt_tile), (pt, pt_tile) in zip(lands, pops)]
    check("each bubble pops 1.88-2.04 s after it lands", len(pops) >= len(lands) - 8
          and all(1.85 <= s <= 2.1 for s in life), f"{len(lands)} landed, {len(pops)} popped, lives {sorted(life)[:3]}"
          f"..{sorted(life)[-3:]}")
    near = all(any(abs(pt - t) < 1e-6 and max(abs(pos[0] - b[0]), abs(pos[1] - b[1])) <= 1 for pt, b in pops)
               for t, v, pos, n in hits)
    again = [(v.name, round(b - a, 2)) for i, (a, v, _, _) in enumerate(hits) for b, u, _, _ in hits[i + 1:]
             if u is v and b - a < 2.5]
    check("hits on us, each within 1 of a popping bubble, none on one of us twice within 2.5 s",
          hits and near and not again and w.metrics["bubbles"]["thrown"] == len(lands),
          f"{len(hits)} hits ({sorted({v.name for _, v, _, _ in hits})}), near {near}, again {again[:3]}")


MARINER_ROOM = (7418, 1958)   # Tidal Tomb: Marinerbane's room, beside its dolphin (7418, 1957); the boss spawns at (7373, 1957)


def test_tidal_marinerbane():
    print("== Tidal Tomb: Marinerbane, the mini boss: +40,000 hits a damaging player; one move every 12-18.5 s from "
          "5.4-11.5 s in (no cannon crew before 85 s); deep dwellers 1.25-1.31 s after the emote, 4-8 within 12, dying "
          "with it; barrels bursting on each of us within 4; back 300 s after its death ==")
    # live (docs/NOTES.md "Tidal Tomb: Marinerbane's room", capture 20261030_175703): 24 moves 10.3-22.7 s apart, waves of
    # 4-8 at 1-12 tiles 1.25-1.31 s after '*stirs deep dwellers*', 43 of 51 summons alive in the room died in its death
    # tick, barrels 75-91 on the pets at 0-4 tiles and none at 5+, respawn 300.1-300.4 s after each death
    w = tidal_world(MARINER_ROOM, [{"key": "marinerbane", "at": [7373, 1957, 3]}], z=0)
    w.spawns[0]["respawn_s"] = [300, 300]
    boss = next(o for o in w.mobs.values() if o.key == "marinerbane")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    w._place(gb, (7376, 1957, 2), d=6)
    for o in [w.player, *w.pets()]:
        o.hits = o.hits_max = 10 ** 6
    for p in w.pets():
        p.mode = "stay"
    base = boss.hits_max
    w.hurt(boss, 10, w.player)
    w.hurt(boss, 10, gb)
    other = Mob(0x7FFF0001, "other", "other", "Someone", 400, 7380, 1957, 0)
    w.hurt(boss, 10, other)
    check("100,000 hits; Logan and his pet one player (+40,000), another player +40,000 more",
          base == 100000 and boss.hits_max == 180000 and list(w.metrics["boss_size"].values()) == [2],
          f"{base} -> {boss.hits_max}")
    boss.hits = boss.hits_max = 10 ** 7
    boss.target, boss.threat = gb.serial, {gb.serial: 1e9}
    w._warm(boss, True)
    moves, add0 = [], w._add_summon
    summons = []
    t0 = w.t

    def overhead(m, text, ov0=w._overhead):
        if m is boss and text.startswith("*") and text != "*Increases in Size*":
            moves.append((round(w.t - t0, 2), text))
        ov0(m, text)

    def add(m, sp, tile, with_summoner=False):
        if m is boss:
            summons.append((w.t, sp["key"], max(abs(tile[0] - boss.x), abs(tile[1] - boss.y)), with_summoner))
        add0(m, sp, tile, with_summoner)
    w._overhead, w._add_summon = overhead, add
    w.run_until(w.t + 300.0)
    gaps = [round(b[0] - a[0], 2) for a, b in zip(moves, moves[1:])]
    crews = [t for t, x in moves if x == "*raises a mighty cannon crew*"]
    check("the first move 5.4-11.5 s in, then one every 12-18.5 s; no cannon crew before 85 s",
          moves and 5.3 <= moves[0][0] <= 11.6 and all(11.9 <= g <= 18.6 for g in gaps) and all(t >= 85 for t in crews),
          f"{len(moves)} moves, first {moves[:1]}, gaps {min(gaps, default=None)}-{max(gaps, default=None)}, crews {crews}")
    pool = set(next(mv for sp in boss.spec["specials"] if sp["kind"] == "rotation" for mv in sp["moves"]
                    if mv.get("summon"))["summon"]["pool"])
    waves = [t for t, x in moves if x == "*stirs deep dwellers*"]
    sizes = [[s for s in summons if 1.24 <= s[0] - (t0 + t) <= 1.31 + 0.11] for t in waves]   # due on the next 0.1 s tick
    check("each wave 1.25-1.31 s after '*stirs deep dwellers*': 4-8 of the pool, 1-12 tiles from it, with it",
          waves and all(4 <= len(v) <= 8 for v in sizes) and sum(map(len, sizes)) == len(summons)
          and all(s[1] in pool and 1 <= s[2] <= 12 and s[3] for s in summons),
          f"{len(waves)} waves, sizes {[len(v) for v in sizes]}, keys {sorted({s[1] for s in summons})[:4]}..")
    up = [o for o in w.mobs.values() if o.kind == "monster" and o.spec.get("summoner") == boss.serial]
    boss.hits = 1
    w.hurt(boss, 10, w.player)
    left = [o for o in w.mobs.values() if o.kind == "monster" and o.spec.get("summoner") == boss.serial]
    t_dead = w.t
    w.run_until(w.t + 299.0)
    early = any(o.key == "marinerbane" for o in w.mobs.values())
    w.run_until(w.t + 1.5)
    back = [o for o in w.mobs.values() if o.key == "marinerbane"]
    check("its summons up when it dies die with it; it is back 300 s later",
          up and not left and not early and back and back[0].pos == (7373, 1957, 3),
          f"{len(up)} up, {len(left)} left; back {[o.pos for o in back]} after {round(w.t - t_dead, 1)} s")
    # the barrels, alone: one throw at a time onto one of us, its burst on each of us within 4 of that tile
    w2 = tidal_world(MARINER_ROOM, [{"key": "marinerbane", "at": [7373, 1957, 3]}], z=0, seed=3)
    b2 = next(o for o in w2.mobs.values() if o.key == "marinerbane")
    for o in [w2.player, *w2.pets()]:
        o.hits = o.hits_max = 10 ** 6
    for p in w2.pets():
        p.mode = "stay"
    b2.calm_until = 1e9                  # pacified: no rotation of its own, only the throws below
    for o, (x, y) in ((w2.player, (7381, 1957)), (next(p for p in w2.pets() if p.name == "GraveRobber"), (7383, 1957)),
                      (next(p for p in w2.pets() if p.name != "GraveRobber"), (7387, 1959))):
        w2._place(o, (x, y, w2.stand_z(x, y, 0)), d=6)
    sp = next(mv for s in b2.spec["specials"] if s["kind"] == "rotation" for mv in s["moves"] if mv.get("barrels"))["barrels"]
    hurts = _log_hurts(w2)
    booms, boom0 = [], w2._barrel_boom

    def boom(m, s, tile):
        booms.append((w2.t, tile, {o.serial: max(abs(o.x - tile[0]), abs(o.y - tile[1])) for o in w2.team()}))
        boom0(m, s, tile)
    w2._barrel_boom = boom
    throws = []
    for _ in range(12):
        throws.append(w2.t)
        w2._barrel_throw(b2, sp)
        w2.run_until(w2.t + 1.0)
    flights = [round(t - th, 2) for (t, _, _), th in zip(booms, throws)]
    hit = [(v.serial, n) for _, v, k, n in hurts if k == "barrel"]
    expect = [s for _, _, d in booms for s, dd in d.items() if dd <= 4]
    check("12 barrels, each bursting 0.36-0.61 s after its throw on one of our tiles, a number on each of us within 4 "
          "and on nobody farther", len(booms) == 12 and all(0.35 <= f <= 0.65 for f in flights)
          and sorted(s for s, _ in hit) == sorted(expect) and all(0 in d.values() for _, _, d in booms),
          f"flights {min(flights, default=None)}-{max(flights, default=None)}, {len(hit)} hits, {len(expect)} expected")


def test_bubbles_step_off():
    print("== a clearwater grouper's bubble lands beside us mid-fight, mid-channel: out of its reach before it pops "
          "(stand_off), the pets kept in vet reach; a corpse in its reach looted from a tile out of it ==")
    # live 2026-10-28 21:13:48-58 (capture 20261028_182147, hunt-20261028-211014-9150): Logan looted from (6950, 2010)
    # with bubbles landing at (6950, 2011) and (6949, 2010); -40 and -42 as they popped 1.9 s later. User: "Standing in
    # the clearwater group's exploding bubbles is no good"
    x, y = BUBBLES_AT
    w = tidal_world(BUBBLES_AT, [{"key": "clearwater grouper", "at": [x - 1, y + 3, -126]}], z=-126)
    g = next(o for o in w.mobs.values() if o.kind == "monster")
    g.hits = g.hits_max = 10 ** 6
    g.cd["bubbles"] = 1e9                    # no volley of its own: the one bubble below
    loop, clock, store, patched = hurt_loop(w, 100)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    for p in w.pets():
        p.hits = p.hits_max = 10 ** 6
    sp = next(s for s in g.spec["specials"] if s["kind"] == "bubbles")
    hurts = _log_hurts(w)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            here = tuple(w.player.pos)
            bubble = (here[0], here[1] + 1)
            reach = {(bubble[0] + dx, bubble[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}   # a pop's: 1 tile
            w._bubble_land(g.serial, (*bubble, here[2]), sp)
            clock.advance(0.1)
            st = loop.state()
            shown = [it for it in st["world"]["items"].values() if (it.get("x"), it.get("y")) == bubble
                     and it.get("hue") == 0x0B40]
            loot_at, why = loop.team.loot_tile(st, here[:2])   # a corpse on our tile, the grouper idle: only the bubble
            g.target, g.threat = gb.serial, {gb.serial: 1e9}
            w._warm(g, True)                                     # then the fight on the tank
            loop.team.vet_busy_until = tamer.time.monotonic() + 5.0    # mid-channel: out all the same
            walked = loop.team.stand_off(loop.state())
            pos = tuple(w.player.pos[:2])
            clock.advance(2.5)                   # the pop
    finally:
        store.close()
        simclock.uninstall(patched)
    popped = [n for _, v, k, n in hurts if k == "bubble" and v is w.player]
    pets = [p for p in w.pets() if p.alive]
    check("the bubble in our world model, its reach on us; a step out of it before the pop, no hit on us",
          shown and walked and pos not in reach and not popped and all(cheb_(w.player, p) <= 5 for p in pets),
          f"shown {len(shown)} walked {walked} at {pos} popped {popped}")
    check("the log: 'bubbles at (x, y): stepping to (x, y)'",
          f"bubbles at {bubble}: stepping to {pos}" in buf.getvalue(),
          [ln for ln in buf.getvalue().splitlines() if "bubble" in ln][:2])
    check("looting a corpse on our tile in the bubble's reach: from a tile out of it",
          why is None and loot_at is not None and loot_at[:2] not in reach, f"loot_at {loot_at} why {why}")


def test_tidal_backlash():
    print("== Tidal Tomb: a giant astral zoa's spell on its target and those within 3, each a Backlash stack; a caster pet "
          "under n stacks fizzles 1 - 0.7^n of its casts, none without ==")
    x, y = TIDAL_L3[0], TIDAL_L3[1] - 6
    w = tidal_world(TIDAL_L3, [{"key": "giant astral zoa", "at": [x, y, -50]}])
    z = next(o for o in w.mobs.values() if o.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    af = next(p for p in w.pets() if p.name == "AlaFlambe")
    w._place(gb, (x, y + 1, -50), d=0)
    w._place(af, (x + 6, y + 1, -50), d=0)
    for o in [z, w.player, *w.pets()]:
        o.hits = o.hits_max = 10 ** 6
    sp = next(s for s in z.spec["specials"] if s.get("id") == "astral")
    w._burst(z, sp, gb)
    stacks = {o.name: len(o.backlash) for o in w.team()}
    check("on the tank and whoever is within 3 of it, not the phoenix 6 off; a 0.3 stack each",
          stacks["GraveRobber"] == 1 and stacks["AlaFlambe"] == 0 and gb.backlash[0][1] == 0.3, str(stacks))
    rates = {}
    for n in (0, 1, 2):
        af.backlash = [[w.t + 30, 0.3]] * n
        rates[n] = sum(w._fizzles(af) for _ in range(4000)) / 4000
    check("fizzles: none without, ~0.30 under one stack, ~0.51 under two",
          rates[0] == 0 and abs(rates[1] - 0.30) < 0.03 and abs(rates[2] - 0.51) < 0.03, str(rates))


def test_tidal_specials5():
    print("== Tidal Tomb: a razorfin's spin stacks a bleed on each of us within 2 (side by side); Festering Wound cuts "
          "heals 5 % a stack, not the gravebug's devour; a swashbuckler ropes from 6 tiles, not from beside its target; "
          "a buccaneer bleeds the pets beside it with no number ==")
    x, y = TIDAL_L1
    # the spin's bleed: two spins on GraveRobber beside it, two stacks of 5 ticks of 9, 3 s apart, side by side
    w = tidal_world(TIDAL_L1, [{"key": "razorfin", "at": [x + 3, y, -16]}])
    fin = next(o for o in w.mobs.values() if o.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 10 ** 6
    spin = next(s for s in fin.spec["specials"] if s.get("id") == "spin")
    w._place(gb, (x + 2, y, -16), d=0)
    ticks, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if kind == "bleed" and victim is gb:
            ticks.append((round(w.t, 1), amount))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    t0 = w.t
    w._burst(fin, spin)
    w.t += 1.0
    w._burst(fin, spin)
    for _ in range(170):
        w._effects(gb)
        w.t += 0.1
    check("two spins, two stacks side by side: 10 ticks of 9, each stack's 3.0 s apart, done by 16 s",
          len(ticks) == 10 and {n for _, n in ticks} == {9} and len(gb.bleed_stacks) == 0
          and abs(ticks[0][0] - t0 - 3.0) < 0.15, str(ticks))
    # Festering Wound: 4 stacks cut a heal to 0.80 of itself, not the devour's
    w = tidal_world(TIDAL_L1)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits_max, gb.hits = 10 ** 6, 10
    gb.festering = [[w.t + 60, 0.05]] * 4
    h0 = gb.hits
    w.heal(gb, 100)
    cut = gb.hits - h0
    w.heal(gb, 100, "devour")
    whole = gb.hits - h0 - cut
    base = 100 * (1 + w.song("peace")) * pet_rules_heal_mult(gb)
    check("4 stacks: a heal at 0.80, the devour whole", abs(cut - round(base * 0.8)) <= 1 and abs(whole - round(base)) <= 1,
          f"cut {cut} whole {whole} base {base:.1f}")
    # the swashbuckler's rope: from 6 tiles it lands beside its target; from beside it, no rope
    out = {}
    for d in (6, 1):
        w = tidal_world(TIDAL_L1, [{"key": "drowned swashbuckler", "at": [x + d + 1, y, -16]}])
        sw = next(o for o in w.mobs.values() if o.kind == "monster")
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        w._place(gb, (x + 1, y, -16), d=0)
        for o in [sw, *w.pets(), w.player]:
            o.hits = o.hits_max = 10 ** 6
        sw.spec = {**sw.spec, "step_s": 99.0}                    # it doesn't walk in: only a rope closes the gap
        for p in w.pets():
            p.mode = "stay"
        sw.target, sw.threat = gb.serial, {gb.serial: 1e9}
        w._warm(sw, True)
        said = _log_overhead(w)
        w.run_until(w.t + 3.0)
        out[d] = (sum(1 for _, s, txt in said if s == sw.serial and txt == "*adventurers rope*"), sim_cheb(sw.pos, gb.pos))
    check("from 6 tiles: one rope, then beside its target; from beside it: none", out[6] == (1, 1) and out[1][0] == 0,
          str(out))
    # the buccaneer: the pets beside it bleed (18 a tick), no number with it; Logan 6 off doesn't
    w = tidal_world(TIDAL_L1, [{"key": "drowned buccaneer", "at": [x + 2, y, -16]}])
    bc = next(o for o in w.mobs.values() if o.kind == "monster")
    bleed = next(s for s in bc.spec["specials"] if s.get("id") == "bleed")
    pets = w.pets()
    for p, xy in zip(pets, ((x + 1, y), (x + 3, y))):
        w._place(p, (xy[0], xy[1], -16), d=0)
    w._place(w.player, (x + 8, y, -16), d=0)
    nums, orig = [], w.hurt

    def hurt2(victim, amount, by, kind="melee", *a, **kw):
        nums.append((victim.name, kind))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt2
    w._burst(bc, bleed)
    check("both pets a bleed stack of 18, Logan none, no number at the cast",
          all(len(p.bleed_stacks) == 1 and p.bleed_stacks[0][2] == 18 for p in pets) and not w.player.bleed_stacks
          and not nums, f"{[(p.name, p.bleed_stacks) for p in pets]} {nums}")


def pet_rules_heal_mult(p):
    from sim import pets as pet_rules
    return pet_rules.heal_mult(p.spec)


def test_tidal_pressure():
    print("== Pressure: each stack lands 30 s after the first, all at once, one number each ==")
    w = tidal_world(TIDAL_L1)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 10 ** 6
    got, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if kind == "pressure":
            got.append((round(w.t, 1), victim.name, amount))
        orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    sp = {"damage_pet": [35, 35], "damage_player": [10, 10], "seconds": 30.0}
    t0 = w.t
    w._pressure(gb, sp)
    w.run_until(t0 + 5.0)
    w._pressure(gb, sp)
    w.run_until(t0 + 29.8)
    before = list(got)
    w.run_until(t0 + 30.3)
    check("nothing before 30 s; then 2 x 35 at once", not before and [n for _, _, n in got] == [35, 35]
          and len({t for t, _, _ in got}) == 1, str(got))


def test_avoid_backlash():
    print("== with every attack pet a caster (the phoenix team) an idle giant astral zoa in pull range isn't pulled; "
          "with --no-avoid-backlash it is ==")
    x, y = TIDAL_L3[0], TIDAL_L3[1] - 6
    picked = {}
    for extra in ((), ("--no-avoid-backlash",)):
        w = tidal_world(TIDAL_L3, [{"key": "giant astral zoa", "at": [x, y, -50]}])
        z = next(o for o in w.mobs.values() if o.kind == "monster")
        z.calm_until = 1e9                               # stays idle
        loop, clock, store, patched = hurt_loop(w, 100, extra)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop.setup()
                picked[bool(extra)] = loop.pick_target(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
    check("not picked by default; picked with --no-avoid-backlash", picked[False] is None and picked[True] is not None,
          str(picked))


def test_tidal_level3_bursts():
    print("== Tidal Tomb level 3: a sea serpent's area hit on us within 3 only; a giant astral zoa's two bursts both fire ==")
    import collections
    x, y = TIDAL_L3[0], TIDAL_L3[1] - 6

    def setup(key):
        w = tidal_world(TIDAL_L3, [{"key": key, "at": [x, y, -50]}])
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        m.hits = m.hits_max = 10 ** 6
        m.next_step = 1e9                                    # it stands where placed
        for o in w.team():
            o.hits = o.hits_max = 10 ** 6
        for p in w.pets():
            p.mode = "stay"
        gb = next(p for p in w.pets() if p.name == "GraveRobber")
        gb.x, gb.y = x + 1, y                                # the tank beside it; Logan and the phoenix 6 off
        m.target, m.threat = gb.serial, {gb.serial: 1e6}
        return w, m

    w, m = setup("tidal sea serpent")
    m.spec = {**m.spec, "melee": None}
    hits, orig_hurt = [], w.hurt

    def hurt(victim, amount, by, kind="melee", song_pets=True, **kw):
        if kind == "burst":
            hits.append((round(w.t, 2), victim.name, sim_cheb(victim.pos, by.pos)))
        orig_hurt(victim, amount, by, kind, song_pets, **kw)
    w.hurt = hurt
    w.run_until(40.0)
    times = sorted({t for t, _, _ in hits})
    check("the serpent's area hit lands on the tank beside it every ~7.7 s, on none of us 6 off",
          len(times) >= 3 and all(6.8 <= b - a <= 8.6 for a, b in zip(times, times[1:]))
          and {n for _, n, _ in hits} == {"GraveRobber"} and all(d <= 3 for _, _, d in hits), f"{times} {hits[:4]}")
    w, m = setup("giant astral zoa")
    fired, struck, cur, orig_burst = collections.Counter(), collections.defaultdict(set), [None], w._burst

    def burst(mob, sp, tgt=None):
        fired.update([sp.get("id")])
        cur[0] = sp.get("id")
        orig_burst(mob, sp, tgt)
        cur[0] = None
    w._burst, orig_hurt = burst, w.hurt

    def hurt_burst(victim, amount, by, kind="melee", song_pets=True, **kw):
        if kind == "burst" and cur[0]:
            struck[cur[0]].add(victim.name)
        orig_hurt(victim, amount, by, kind, song_pets, **kw)
    w.hurt = hurt_burst
    w.run_until(70.0)
    check("...its 'astral' (every ~5.6 s) and 'lightning' (~29 s) bursts each on their own cooldown, the lightning on "
          "its target and everyone within 4 of it (Logan and the pets 6 off spared)",
          fired["astral"] >= 10 and fired["lightning"] >= 2 and struck["lightning"] == {"GraveRobber"},
          f"{dict(fired)} {dict(struck)}")


def test_tidal_recall_rule():
    print("== the recall rule knows both dungeons: Tidal Tomb's gold gates, the Mausoleum's still ==")
    import escape
    check("a recall at the Tidal Tomb arrival, 2 tiles from the golden moongate, is allowed",
          escape.recall_forbidden((*TIDAL_L1, -16), 0) is None)
    why = escape.recall_forbidden((6650, 1990, 39), 0)
    check("...deep in level 1 it is refused", why is not None and "Tidal Tomb" in why, str(why))
    check("...on level 2 too", escape.recall_forbidden((*TIDAL_L2, -38), 0) is not None)
    check("...and on level 3 (the dungeon's box takes it in)", escape.recall_forbidden((*TIDAL_L3, -50), 0) is not None)
    check("...and on the Mausoleum's fight level as before", escape.recall_forbidden((5261, 652, 0), 0) is not None)


def test_area_hitters():
    print("== every area hitter alike: a self-centred area hit of radius r up to 5 keeps us r + 1 off; one centred on its "
          "target or reaching 12 isn't a stand-off from it; one centred on its target with a radius keeps us radius + 1 "
          "off each pet in its reach (TARGET_AREA) ==")
    got = {k: tamer.AREA_R.get(k) for k in ("razorfin", "voidfin", "greater razorfin", "tidal sea serpent",
                                             "drowned buccaneer", "corpsebride", "oozing noughtilus", "reanimated daemon",
                                             "giant astral zoa", "giant combustive zoa", "combustive zoa",
                                             "biolumen shellpod", "ossuarian deathbringer", "phantasm", "hierarch",
                                             "mummy", "horned devil", "gargan stoneshaper", "gargan scorcher")}
    want = {"razorfin": 3, "voidfin": 3, "greater razorfin": 3, "tidal sea serpent": 4, "drowned buccaneer": 2,
            "corpsebride": 3, "oozing noughtilus": 3, "reanimated daemon": 6, "giant astral zoa": None,
            "giant combustive zoa": None, "combustive zoa": None, "biolumen shellpod": None,
            "ossuarian deathbringer": None, "phantasm": None, "hierarch": None, "mummy": 2, "horned devil": 2,
            "gargan stoneshaper": None, "gargan scorcher": None}
    check("as the rule says", got == want, str({k: v for k, v in got.items() if v != want[k]}))
    want = {"astral zoa": (11, 4), "giant astral zoa": (11, 4), "combustive zoa": (12, 4), "giant combustive zoa": (12, 4),
            "drowned mariner": (11, 2), "soulcatcher": (11, 2), "gargan stoneshaper": (12, 2), "silicite": (12, 3),
            "fungaloid": (10, 3), "raw fire": (12, 2), "boiler": (12, 3), "infernal giant": (10, 2), "anubite": (12, 2),
            "hierarch": (12, 3), "ossuarian deathbringer": (12, 3)}
    check("...the zoas' spell and scorch round the pet they target, the shooters' hits on everyone within 1 of theirs, "
          "Shadowspire's stoneshaper's ticks round its pet (every "
          "7.8 s), Petram's fungaloid's spores round its pet (every 7.8 s), Inferno's raw fire's fire rain within 1 of its "
          "target (every 7.9 s), its boiler's cast within 2 of its target (every 7.9 s), its infernal giant's within 1 of "
          "its target from 10 (every 2.05 s), the Ossuary's anubite's blight within 1 of its target (every 7.6 s), the "
          "hierarch's channel and the deathbringer's rain of death within 2 of theirs (every 8.0 and 8.4 s); Cavernam's "
          "silicite's shards within 2 of its target (every 15.9 s, `area_keep`); nothing else (not "
          "the firebrand's bomb, every 15.5 s; not a shellpod's barrage, radius "
          "0; not the zoas' lightning, one every 22-87 s; not the frigid archfiend's hit, every "
          "15.3 s; not the gargan scorcher's detonation, every 21.2 s; not the stoneshaper's far ticks, radius 11; "
          "not the lichenid's vines, radius 0; not the white wyrmling's chill breath, a cone: SPRAY_R)",
          tamer.TARGET_AREA == want, str(tamer.TARGET_AREA))


def test_shy_by_ai():
    print("== shy (keep out of its first sight, the pets into it): a mage or ranged AI from difficulty 60, the shadowguard; "
          "not a weak caster, not a melee one ==")
    import aggro
    got = {k: aggro.shy(k) for k in ("corpse purger", "blightmare", "shadowguard", "calamity", "drowned mariner",
                                     "soulcatcher", "astral zoa", "familiar", "reanimator zealot", "ocean bedrock",
                                     "vampire countess")}
    want = {"corpse purger": True, "blightmare": True, "shadowguard": True, "calamity": True, "drowned mariner": True,
            "soulcatcher": True, "astral zoa": True, "familiar": False, "reanimator zealot": False,
            "ocean bedrock": False, "vampire countess": False}
    check("as the rule says for both dungeons' types", got == want, str({k: v for k, v in got.items() if v != want[k]}))


def test_backspawn_on_arrival():
    print("== the stealthers' and shy monsters' spawn spots: seeded as we come near them, not only at the setup (a run "
          "sets up at home and recalls in) ==")
    # live from the --enter-recall runs (2026-10-21) no "backspawn:" line: the setup at home was 380+ tiles from the fight
    # level's spots; 2026-10-31 11:57:17 Logan was bitten beside the vampiric consort's spot (5243, 633), 3 ahead of the
    # pets (docs/NOTES.md "Maus 3 near-deaths")
    w = world_with([], seed=7, start=(5626, 688))             # Maus Near 2's arrival on the first level
    loop, clock, store, patched = hurt_loop(w, 100)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            before = dict(loop.team.backspawn)
            w._teleport(w.player, (5243, 640, 0))
            clock.advance(0.5)
            loop.team.update(loop.state())
    finally:
        store.close()
        simclock.uninstall(patched)
    check("none of the fight level's spots at the setup on the first level; the consort's (5243, 633) once there, logged",
          not any(s[0] < 5300 for s in before) and loop.team.backspawn.get((5243, 633)) == "vampiric consort"
          and "backspawn:" in out.getvalue(),
          f"at the setup {len(before)} ({sum(s[0] < 5300 for s in before)} on level 3), there "
          f"{loop.team.backspawn.get((5243, 633))!r}, {out.getvalue().strip()[:120]!r}")


def test_retreat_by_the_pets():
    print("== a retreat from a monster beside us at low hits: 7 off it, the fewest idle eyes, then within --vet-range - 1 "
          "of a pet before the fewest steps ==")
    # live 2026-10-31 11:49:34 (hunt-20261031-111828-a80c): "retreating 7 tiles from a shade wolf at 46/100 hits; the pets
    # hold it; to (5237, 625)", 10 from the pets at (5243, 635); a hidden second wolf on that way and the forgotten soul
    # that had him as its target took him to 3/100 there (sim/fight1031.py 1149: that tile in 7 of 24 seeds, 2 deaths)
    w = world_with([{"key": "shade wolf", "at": [5244, 631, 0]}, {"key": "forgotten soul", "at": [5245, 628, 0]}],
                   seed=2, start=(5243, 631), team="phoenix_incubus")
    wolf, soul = (next(m for m in w.mobs.values() if m.key == k) for k in ("shade wolf", "forgotten soul"))
    for m in (wolf, soul):
        m.target, m.threat = w.player.serial, {w.player.serial: 50}
        w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 46)
    for p in w.pets():                                        # the setup takes them within 3; live they stood 4 off
        w._place(p, (5243, 635, w.stand_z(5243, 635, w.player.z)), d=0)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            to = loop.team.retreat_tile(loop.state(), [(5244, 631)])
    finally:
        store.close()
        simclock.uninstall(patched)
    d = sim_cheb(to, (5243, 635)) if to is not None else None
    check("7+ off the wolf and 4 or fewer from the pets (before: the live (5237, 625), 10 from them)",
          to is not None and sim_cheb(to, (5244, 631)) >= 7 and d <= 4, f"to {to and to[:2]}, {d} from the pets")


def test_wail_far_reach():
    print("== a corpsebride fighting: its wail's far ring (4 tiles, 75 %) kept 5 off round it, its pets' tiles 3 off ==")
    # live 2026-10-31 11:23:30.74 and :39.05 (hunt-20261031-111828-a80c): its wail hit Logan from 4 tiles both times, -21
    # and -21, where the spacing and the reposition had put him 3+ off it (AREA_R 3); 11:23:33.40 the layout here
    check("AREA_FAR: the corpsebride 5, AREA_R kept 3", getattr(tamer, "AREA_FAR", {}) == {"corpsebride": 5}
          and tamer.AREA_R["corpsebride"] == 3, str(getattr(tamer, "AREA_FAR", None)))
    w = world_with([{"key": "corpsebride", "at": [5176, 685, 0]}], seed=3, start=(5176, 687), team="phoenix_incubus")
    bride = next(m for m in w.mobs.values() if m.key == "corpsebride")
    bride.hits = bride.hits_max = 10 ** 6
    bride.target, bride.threat = w.player.serial, {w.player.serial: 50}
    w._warm(bride, True)
    bride.cd["wail"] = w.t + 5.2                              # live: wails at 30.35 and 38.65
    loop, clock, store, patched = hurt_loop(w, 89, extra=("--no-peace", "--no-songs"),
                                            pets_at=((5176, 688), (5176, 688)))
    wailed, orig = [], w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        if victim is w.player and kind == "wail":
            wailed.append(sim_cheb(by.pos, victim.pos))
        return orig(victim, amount, by, kind, *a, **kw)
    w.hurt = hurt
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t_end = w.t + 25.0
            while w.t < t_end and not w.player.ghost:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    check("no wail on Logan in 25 s of its fight with 3 wails (before: 3 of 3, from 3 tiles)", not wailed,
          f"wail hits from {wailed}, Logan at {w.player.pos[:2]}, the bride at {bride.pos[:2]}")


def consort_layout(seed=1):
    """The live 11:57:15.86 layout (sim/fight1031.py 1157): Logan at (5246, 637), the pets at (5245, 638), a forgotten soul
    idle at (5245, 629), a shade wolf fighting Scruffy Growler at (5242, 642-643) (so the hold doesn't stop the approach),
    a vampiric consort hidden at her spawn spot (5243, 633) as a fresh respawn."""
    w = world_with([{"key": "forgotten soul", "at": [5245, 629, 0]}, {"key": "shade wolf", "at": [5242, 642, 0]},
                    {"key": "vampiric consort", "at": [5243, 633, 0]}], seed=seed, start=(5246, 637), others=True,
                   team="phoenix_incubus")
    mob = {m.key: m for m in w.mobs.values()}
    wolf = mob["shade wolf"]
    other = w.add_other(5242, 643, w.stand_z(5242, 643, w.player.z), name="Scruffy Growler", stay=1e6, dps=1.0)
    wolf.hits = wolf.hits_max * 0.16
    wolf.target, wolf.threat, other.target = other.serial, {other.serial: 1e9}, wolf.serial
    w._warm(wolf, True)
    w.lurk_now(mob["vampiric consort"])
    return w, mob


def test_consort_lurk():
    print("== a respawned vampiric consort lurks hidden at her spawn: unseen at 4 tiles, out beside the one who comes "
          "within 3 with her bite and bleed ==")
    # live 2026-10-31 11:57:15.43-17.31: unseen while Logan stood 4 off her spot for 1.3 s; 3 at 16.75, 2 at 16.99, her
    # bite -46 at 17.31 from (5245, 634) with "The creature bleeds you!", -29 3.03 s later (sim/stealth_scan.py: ticks
    # 27-32 every 3 s)
    w = world_with([{"key": "vampiric consort", "at": [5243, 633, 0]}], seed=4, start=(5246, 637))
    con = next(m for m in w.mobs.values() if m.key == "vampiric consort")
    w.lurk_now(con)
    for p in w.pets():                                         # out of her reach: Logan the one she sees
        w._place(p, (5250, 645, w.stand_z(5250, 645, w.player.z)), d=0)
    link, clock = link_for(w)
    hits = []
    orig = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig(victim, amount, by, kind, *a, **kw)
        if victim is w.player and victim.hits < before:
            hits.append((round(w.t, 2), kind, by.key if by is not None else None))
        return r
    w.hurt = hurt
    t0 = w.t
    w.run_until(t0 + 5.0)
    seen_far = con.serial in w.viewing or bool(hits)
    w._teleport(w.player, (5245, 636, w.player.z))             # 3 off her spot
    w.run_until(w.t + 6.0)
    melee = [h for h in hits if h[2] == "vampiric consort"]
    bleed = [h for h in hits if h[1] == "bleed"]
    check("hidden and quiet 5 s at 4 tiles; out beside him within 2 s at 3 with a bite, a bleed tick 3 s after",
          not seen_far and melee and melee[0][0] - (t0 + 5.0) <= 2.0 and sim_cheb(con.pos, w.player.pos) <= 1
          and bleed and abs(bleed[0][0] - melee[0][0] - 3.0) <= 0.2 and con.lurk is None,
          f"seen at 4 {seen_far}, hits {hits[:4]}, her tile {con.pos[:2]}")


def test_approach_short_of_consort():
    print("== the approach stops short of a tile within 5 of a live vampiric consort's spawn spot with no pet beside it "
          "(the 11:57 death's layout) ==")
    # live 2026-10-31 11:57:15.94-16.99 "toward a target" (a forgotten soul at 8) walked Logan to (5245, 635), 2 from the
    # consort's spot (5243, 633), 3 ahead of the pets; the hidden consort came out and bit -46 with a bleed, then -39:
    # dead. Before: the approach to 6 of the soul, the spot passed within 1-2, bitten (sim/fight1031.py 1157 19 of 24)
    # Since 2026-11-11 the pets go first at the soul (Team.front: the walk in and back, never into the closed area), so
    # the approach's own stop is its fallback: checked with FRONT off, then the layout as the runner plays it now
    def run(front):
        w, mob = consort_layout(seed=1)
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5245, 638), (5245, 638)))
        bites, near, out = [], [99], io.StringIO()
        orig, world_tick = w.hurt, clock.on_advance

        def hurt(victim, amount, by, kind="melee", *a, **kw):
            if victim is w.player and by is not None and by.key == "vampiric consort":
                bites.append(round(w.t, 2))
            return orig(victim, amount, by, kind, *a, **kw)
        w.hurt = hurt

        def watch(now):
            world_tick(now)
            near[0] = min(near[0], sim_cheb(w.player.pos, (5243, 633)))
        clock.on_advance = watch
        was, tamer.FRONT = tamer.FRONT, front
        try:
            with contextlib.redirect_stdout(out):
                t_end = w.t + 10.0
                while w.t < t_end and not w.player.ghost:
                    loop.tick()
        finally:
            tamer.FRONT = was
            clock.on_advance = world_tick
            store.close()
            simclock.uninstall(patched)
        return bites, near[0], out.getvalue().splitlines()
    bites, near, log_ = run(False)
    stop = [ln for ln in log_ if "toward a target: stopping at" in ln]
    check("'toward a target: stopping at ...' the consort's spot; never within 3 of it, no bite in 10 s (before: within "
          "2, bitten 1.5 s in)", stop and "is 3 from the vampiric consort's spawn spot (5243, 633) with no pet beside us"
          in stop[0] and near >= 4 and not bites, f"stops {stop[:1]}, nearest {near}, bites {bites}")
    bites, near, log_ = run(True)
    took = [ln for ln in log_ if "step-in: the forgotten soul" in ln and " took " in ln]
    check("...with the pets in front (Team.front): the soul takes a pet, Logan never within 3 of the spot, no bite",
          bool(took) and near >= 4 and not bites,
          f"took {took[:1]}, nearest {near}, bites {bites}, {[ln for ln in log_ if 'front' in ln][:2]}")


def test_consort_spot_open_after_death():
    print("== a vampiric consort seen dying by her spot: the spot open for STEALTH_RESPAWN_MIN_S (no stop, no zone), "
          "closed again after ==")
    w, mob = consort_layout(seed=2)
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((5245, 638), (5245, 638)))
    team, out = loop.team, io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            team.update(loop.state())
            with team.around_stealth():                                  # the patrol's zone, out again after
                zoned = "stealth:5243,633" in loop.mover.danger
            zoned = zoned and "stealth:5243,633" not in loop.mover.danger
            v = team.view(loop.state())
            closed = v.stealth_closed((5245, 635))
            guarded = v.stealth_closed((5245, 637))                  # a pet beside it
            team.stealth_at[0x7FFF0001] = ("vampiric consort", (5254, 630))   # live 11:51:09, 11 from her spot
            loop.link.events.append({"ev": "mobile_death", "serial": 0x7FFF0001})
            loop.link.event_t.append(loop.link.event_t[-1] if loop.link.event_t else 0.0)
            team.update(loop.state())
            with team.around_stealth() as any_zone:
                open_ = team.view(loop.state()).stealth_closed((5245, 635)) is None and not any_zone
            left = team.spot_dead.get((5243, 633), 0.0) - tamer.time.monotonic()
            team.spot_dead[(5243, 633)] -= left + 0.1                    # its respawn time over (the world not run)
            team.update(loop.state())
            with team.around_stealth() as any_zone:
                again = team.view(loop.state()).stealth_closed((5245, 635)) is not None and any_zone
    finally:
        store.close()
        simclock.uninstall(patched)
    check("closed 2 off unguarded, open beside a pet, a soft zone; open after a death 11 off, logged; closed again later",
          zoned and closed is not None and closed[2] == 2 and guarded is None and open_ and again
          and "backspawn: the vampiric consort died at (5254, 630)" in out.getvalue(),
          f"zone {zoned}, closed {closed}, guarded {guarded}, open {open_} ({left:.0f} s), again {again}")


def test_walk_in_fought():
    print("== --fight-via: the level 2 leg to level 3 fought through; a drowned mariner by the way woken on the pets, "
          "killed, then on through the teleporter ==")
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    from sim import world as simworld
    # user 2026-10-26: "in TT we'll always have to fight in 2 in order to get to 3"; simulator the same day: 15 of 16
    # level 3 runs died, most on the walk across level 2 among its drowned mariners and soulcatchers
    # On the shy monsters' measured wake (2026-10-29) it failed: 3 back-offs, then on past the mariner with the pets 2
    # tiles behind, and it woke with Logan 1.0 off it, the pets 1.4 (a near tie, 2:1 Logan). Since then the pass
    # (tamer.Team.pass_by): the walk planned so it wakes on a pet; seeds 1-12 of this layout 12 of 12, before 5 of 12
    w = tidal_world((6834, 2079), [{"key": "drowned mariner", "at": [6852, 2072, -86]}], z=-10)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    tele = ["6884", "1929"]
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs", "--enter-via", *tele,
                                                                       "--fight-via", *tele], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    pets = {p.serial for p in w.pets()}
    targets = set()
    stray, simworld.SHOT_AT_PLAYER_P = simworld.SHOT_AT_PLAYER_P, 0.0
    import tamer
    passing, tamer.PASS = tamer.PASS, True    # off by default since 2026-10-30; this test is the pass's
    run_until = clock.on_advance

    def watch(now):
        run_until(now)
        if m.alive and m.target is not None:
            targets.add(m.target)
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    err = None
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            try:
                loop.walk_in([(6884, 1929)])
            except loop_hunt.Abort as e:
                err = str(e)
    finally:
        clock.on_advance = run_until
        simworld.SHOT_AT_PLAYER_P = stray
        tamer.PASS = passing
        store.close()
        simclock.uninstall(patched)
    check("through to level 3 alive, the mariner dead, its aggro only ever on the pets",
          err is None and w.player.alive and not w.player.ghost and sim_cheb(w.player.pos, TIDAL_L3) <= 3
          and not m.alive and targets and targets <= pets,
          f"err {err!r} at {w.player.pos} mariner alive {m.alive} targets {targets} pets {pets} | "
          + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])


def _oxygen_loop(w, extra=()):
    """A HuntLoop on world `w` (Tidal Tomb) with its own store, for the oxygen tests: (loop, link, clock, store, patched)."""
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs", *extra], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    loop = loop_hunt.HuntLoop(link, store, args)
    loop.team.setup(loop.state())
    return loop, link, clock, store, patched


def test_oxygen_hop():
    print("== oxygen on level 2: the clock read off the 'Oxygen' gump; the west strip's hop skipped as the scenario says; "
          "with its skip gone, past the deprivation less the leg, the fought leg there, up to level 1 with the pets and "
          "back down, no deprivation; not before ==")
    import json
    w = tidal_world((6850, 2071), z=-10)    # 38 route steps from the west strip's teleporter up
    w.under_s = 250.0                       # 250 s under: the gump says so; no leg before OXY_MIN_S (300 s)
    hurts = _log_hurts(w)
    dry = []
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop, link, clock, store, patched = _oxygen_loop(w)
            run_until = clock.on_advance

            def watch(now):
                run_until(now)
                if w.player.x < 6800:
                    dry.append(w.t)
            clock.on_advance = watch
            clock.sleep(7.0)                # one gump at least
            st = loop.state()
            early_el, early_due = loop.oxy.elapsed(clock.monotonic()), loop.oxygen_due(st)
            w.under_s = 640.0
            clock.sleep(7.0)
            st = loop.state()
            el = loop.oxy.elapsed(clock.monotonic())
            skipped = [s["tile"] for s in oxygen.sites(loop.oxy.ox)]   # the arrival stairs are out of reach from here
            for h in loop.oxy.ox["hops"]:
                h.pop("skip", None)
            loop.oxy_plan_t = -1e9
            site = loop.oxygen_due(st)
            if site is not None:
                loop.oxygen_leg(st, site)
            ev = store.con.execute("SELECT data FROM job_events WHERE kind='oxygen'").fetchall()
            store.close()
    finally:
        simclock.uninstall(patched)
    check("the clock follows the gump to within a bar's step (30.1 s) of the world's time under; no leg at 257 s",
          early_el is not None and abs(early_el - 257) <= 33 and early_due is None and el is not None
          and abs(el - 647) <= 33, f"clock {early_el} at 257, {el} at 647; due early {early_due}")
    check("the west strip's hop, marked `skip` in the scenario, is no refill", (6834, 2079) not in skipped, str(skipped))
    outcome = json.loads(ev[-1][0])["outcome"] if ev else None
    pets_near = all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets())
    check("at 640 s: the hop's leg, up on level 1 and back down on level 2 with both pets, refilled, no deprivation",
          site is not None and site["kind"] == "hop" and outcome == "refilled" and dry and w.under_s < 30
          and w._underwater(w.player) and pets_near and not any(k == "oxygen" for _, _, k, _ in hurts),
          f"site {site and site['kind']} outcome {outcome} dry {len(dry)} under {w.under_s:.0f} at {w.player.pos} "
          f"pets {[p.pos for p in w.pets()]} | " + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])


def test_oxygen_stairs():
    print("== oxygen on level 2 as the scenario has it: the fought leg to the arrival stairs (the west strip skipped), up "
          "to level 1 with the pets and back down, refilled, no deprivation ==")
    import json
    w = tidal_world((6942, 2026), z=-117)   # 21 route steps from the stairs up (6943, 2004): N from (x, 2005)
    w.under_s = 640.0
    hurts = _log_hurts(w)
    dry = []
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop, link, clock, store, patched = _oxygen_loop(w)
            run_until = clock.on_advance

            def watch(now):
                run_until(now)
                if w.player.x < 6800:
                    dry.append(w.player.pos)
            clock.on_advance = watch
            clock.sleep(7.0)
            st = loop.state()
            site = loop.oxygen_due(st)
            if site is not None:
                loop.oxygen_leg(st, site)
            ev = store.con.execute("SELECT data FROM job_events WHERE kind='oxygen'").fetchall()
            store.close()
    finally:
        simclock.uninstall(patched)
    outcome = json.loads(ev[-1][0])["outcome"] if ev else None
    pets_near = all(sim_cheb(p.pos, w.player.pos) <= 3 for p in w.pets())
    check("the stairs' leg: up to level 1's row y 1984 and back down to level 2, both pets along, refilled, no deprivation",
          site is not None and site["tile"] == (6943, 2004) and outcome == "refilled" and dry
          and all(p[1] == 1984 or p[1] == 1983 for p in dry) and w.under_s < 30 and w._underwater(w.player)
          and pets_near and not any(k == "oxygen" for _, _, k, _ in hurts),
          f"site {site and site['tile']} outcome {outcome} dry {sorted(set(dry))[:4]} under {w.under_s:.0f} at "
          f"{w.player.pos} pets {[p.pos for p in w.pets()]} | " + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])


SOUL_L2 = (6942, 2023, -110)  # live 2026-10-29 18:13:23 (hunt-20261029-180419-d505): the idle soulcatcher 0x000B2A2F...
BACKED_L2 = (6951, 2037)      # ...and the tile Logan backed off to from its sight 17 of 18 times, the pets beside him


def test_oxygen_far():
    print("== oxygen on level 2 in the crawl's NW corner (live 2026-11-12 hunt-20261112-102724-f592: no leg, deprived; "
          "user: 'Logan was right next to a transition to level 3 where there's a recovery dolphin'): the north strip "
          "down to level 3's arrival dolphin, refilled, back up with the pets; without it, the stairs ~170 route steps "
          "off, more than a leg walks before the deprivation, are due from 300 s all the same ==")
    import json
    w = tidal_world((6836, 1915), z=-121)
    w.under_s = 640.0
    hurts = _log_hurts(w)
    lv3 = []
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop, link, clock, store, patched = _oxygen_loop(w)
            run_until = clock.on_advance

            def watch(now):
                run_until(now)
                if w.player.x > 7000:
                    lv3.append(w.player.pos)
            clock.on_advance = watch
            clock.sleep(7.0)
            st = loop.state()
            site = loop.oxygen_due(st)
            if site is not None:
                loop.oxygen_leg(st, site)
            ev = store.con.execute("SELECT data FROM job_events WHERE kind='oxygen'").fetchall()
            store.close()
    finally:
        simclock.uninstall(patched)
    w2 = tidal_world((6836, 1915), z=-121)
    w2.under_s = 320.0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop2, _, clock2, store2, patched = _oxygen_loop(w2)
            loop2.oxy.ox["hops"] = [h for h in loop2.oxy.ox["hops"] if not h.get("dolphin")]
            clock2.sleep(7.0)
            far = loop2.oxygen_due(loop2.state())
            store2.close()
    finally:
        simclock.uninstall(patched)
    outcome = json.loads(ev[-1][0])["outcome"] if ev else None
    pets_near = all(sim_cheb(p.pos, (6884, 1929)) <= 12 for p in w.pets())
    check("the north strip's leg: down to level 3, the dolphin's refill, back up on level 2 with both pets, no deprivation",
          site is not None and site["tile"] == (6884, 1929) and outcome == "refilled" and lv3
          and not any(k == "oxygen" for _, _, k, _ in hurts) and pets_near,
          f"site {site and site['tile']} outcome {outcome} lv3 {len(lv3)} pets {[p.pos for p in w.pets()]} | "
          + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])
    check("without the strip: the stairs' leg is due at ~334 s though it is longer than a leg walks in time",
          far is not None and far["tile"] == (6943, 2004) and far["steps"] > 104,
          f"site {far and (far['tile'], far['steps'])}")


def test_oxygen_return():
    print("== oxygen on level 2 with the pack nearly full (live 2026-12-08 23:14:33, hunt-20261208-222850-7335: the leg "
          "to the stairs at 31.6k gold, 127 s fought, then the leave on a full pack 32 s after the refill; user: 'should "
          "have been taking the moongate home'): the leg due, the leave instead; early in the visit, the leg ==")
    import loop_hunt
    from sim import world as simworld

    def decide(gold, minutes, under_s=330.0):
        w = tidal_world((6906, 2019), z=-90)
        w.under_s = under_s                 # live 306 s with the leg 120 steps off; here ~101, due from ~309 s
        w.items[w.gold_pile]["amount"] = w.metrics["gold_looted"] = gold
        saved, simworld.PACK_WEIGHT = simworld.PACK_WEIGHT, (100, 450)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop, link, clock, store, patched = _oxygen_loop(w)
                try:
                    clock.sleep(7.0)
                    st = loop.state()
                    # the visit's start as start_visit leaves it: the live model (2020 gold/min, a 3.7 min trip)
                    loop.return_model = {"r": 2020.0, "trip_min": 3.7, "v_star": 76140}
                    loop.return_floor, loop.visit_w0 = 0, 100
                    loop.leave_gates = [(6913, 2071), (6897, 1992)]     # level 2's crimson gates (the live command)
                    loop.oxy_leg_pace = 1.3                              # the store's live legs (start_visit)
                    loop.visit_t0 = loop_hunt.time.monotonic() - minutes * 60.0    # the simulated clock
                    return loop.oxygen_due(st), loop.oxygen_return(st), st["world"]["self"].get("weight")
                finally:
                    store.close()
                    simclock.uninstall(patched)
        finally:
            simworld.PACK_WEIGHT = saved

    due, why, wt = decide(31643, 16.0)
    check("31.6k gold 16 min in, 416/450 stones: the leg is due and the leave goes instead ('taking the loot home for "
          "air ... the pack full')", due is not None and why is not None and why[1] == "return"
          and "for air" in why[0] and "the pack full" in why[0], f"weight {wt} due {due and due['steps']} why {why}")
    due, why, wt = decide(8000, 4.0)
    check("8k gold 4 min in, 180/450 stones: the leg (no leave: the pack full ~13 min off)",
          due is not None and why is None, f"weight {wt} due {due and due['steps']} why {why}")
    # live 2026-12-11/12, 18 leaves for air at 255-421 stones, 0.7-8.9 min before the pack was full; user: "There's no
    # reason to go all the way home for air in Tidal Tomb". Before: the leave (left 4.0 < the 7.7 min the leg was worth)
    due, why, wt = decide(26000, 13.0)
    check("26k gold 13 min in, 360/450 stones: the pack full ~4 min off, after the ~2 min leg ends: the leg (before: "
          "home for air)", due is not None and why is None, f"weight {wt} due {due and due['steps']} why {why}")
    due, why, wt = decide(31643, 16.0, under_s=640.0)
    check("31.6k gold at 640 s under water: the leg, not the leave (the gate's walk would end past the air's margin)",
          due is not None and why is None, f"weight {wt} due {due and due['steps']} why {why}")


def test_oxygen_leg_past_shooter():
    print("== oxygen on level 2, the live 18:13 layout: the stairs' leg from where Logan backed off, an idle soulcatcher "
          "on its route, 'All Patrol' at a floor over the land refused: three back-offs, then on past it with the pets "
          "on guard, up the stairs well before 732 s ==")
    # live 2026-10-29 18:13:00-18:14:28: "oxygen: to the teleporter up at 6943,2004: 470 s under water", "fought through",
    # then "holding here: a soulcatcher would see us" / "... would see us before the pets at 11 tiles ...; back to (6951,
    # 2037) out of its sight" / the route again, 18 times in 63 s; "'All Patrol' to (6942, 2026): cannot be seen" twice
    # (graphic 0: the land 0x244 at -128 under the stone stairs, out of our eye's sight; the stairs' top in it)
    import json
    import agent_link
    import loop_hunt
    w = tidal_world(BACKED_L2, [{"key": "soulcatcher", "at": list(SOUL_L2)}], z=-126, team="phoenix_incubus")
    pets = w.pets()
    pl = w.player
    answers = {}
    for spot, origin in (((6942, 2026, -117), BACKED_L2), ((6947, 2019, -126), (6956, 2030))):   # live: refused, taken
        w.player.x, w.player.y = origin
        w._cursor({"kind": "patrol"}, cursor_type=0, target_type=1)
        w._target(actions.target_xyz(w.cid, *spot, 0, 0))
        answers[spot[:2]] = pets[0].mode == "patrol"
        for p in pets:
            p.mode, p.patrol = "follow", None
    w.player.x, w.player.y = BACKED_L2
    check("the simulator's ground answer as the server's: 'All Patrol' at graphic 0 on (6942, 2026) from (6951, 2037) "
          "refused (live 18:13:25), at (6947, 2019) from (6956, 2030) taken (live 2026-10-28 22:16:52)",
          answers == {(6942, 2026): False, (6947, 2019): True}, str(answers))
    for p in pets:
        w._place(p, (BACKED_L2[0] - 1, BACKED_L2[1], -126), d=0)
    w.under_s = 470.0
    hurts = _log_hurts(w)
    seen = {"under": 0.0, "up": None}
    walk_to = agent_link.Mover.walk_to

    def planned(self, *a, **k):
        # the live walk's start: 0.35-0.74 s from the intent to its first step (capture 20261029_100942 18:13:26-34,
        # the planning on the real clock); without it the simulator's rounds come under BACK_OFF_S and creep through
        loop_hunt.time.sleep(0.4)
        return walk_to(self, *a, **k)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop, link, clock, store, patched = _oxygen_loop(w, ("--vet-range", "5"))
            agent_link.Mover.walk_to = planned
            run_until = clock.on_advance

            def watch(now):
                run_until(now)
                seen["under"] = max(seen["under"], w.under_s)
                if w.player.x < 6800 and seen["up"] is None:
                    seen["up"] = seen["under"]
                if w.under_s > loop.oxy.limit_s + 30:
                    raise loop_hunt.Abort("test: deprived")
            clock.on_advance = watch
            clock.sleep(7.0)
            st = loop.state()
            site = loop.oxygen_site(st)     # live the leg began at 470 s, 96 route steps off; from here 33: not due yet
            err = None
            try:
                if site is not None:
                    loop.oxygen_leg(st, site)
            except loop_hunt.Abort as e:
                err = str(e)
            ev = store.con.execute("SELECT data FROM job_events WHERE kind='oxygen'").fetchall()
            store.close()
    finally:
        agent_link.Mover.walk_to = walk_to
        simclock.uninstall(patched)
    outcome = json.loads(ev[-1][0])["outcome"] if ev else None
    counts = loop.team.counts
    # the step-in's hold ends on the soulcatcher's first hit on a pet or, its first shot lost (a Dreamlull hinder), on
    # STEP_IN_WAIT_S: since 2026-12-12 the pets cast from where they stand (docs/SIM.md "Pets: where they fight from")
    check("the leg: no patrol click refused (since 2026-11-09 the stairs' stone 0x71F names no flat floor, so no spot; "
          "before, graphic 0 refused), then (since 2026-10-29) one step-in that never puts the soulcatcher on Logan, or "
          "BACK_OFF_REPEAT back-offs and on past it (tamer.STEP_IN False); up the stairs before the deprivation, "
          "refilled, no oxygen damage, Logan alive",
          err is None and site is not None and site["tile"] == (6943, 2004) and not counts.get("patrol_refused")
          and counts.get("back_offs", 0) <= tamer.BACK_OFF_REPEAT
          and (counts.get("step_ins", 0) == 1 and not counts.get("step_in_logan") if tamer.STEP_IN
               else counts.get("faced", 0) == 1)
          and outcome == "refilled" and seen["up"] is not None and seen["up"] < loop.oxy.limit_s
          and not any(k == "oxygen" for _, _, k, _ in hurts) and pl.alive and not pl.ghost,
          f"err {err!r} site {site and site['tile']} outcome {outcome} back-offs {counts.get('back_offs')} faced "
          f"{counts.get('faced')} step-ins {counts.get('step_ins')} on a pet {counts.get('step_in_pet')} refused "
          f"{counts.get('patrol_refused')} up at {seen['up']} max under {seen['under']:.0f} "
          f"| " + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])


COVERED_L2 = (6950, 2038)     # live 2026-12-12 15:07:44 (hunt-20261212-145744-25cc): Logan's cover tile from the awake...
COVERED_SOUL = (6943, 2024, -110)  # ...soulcatcher 0x00031135 on the stairs, on the oxygen leg's route to (6943, 2004)...
COVERED_IN = (6947, 2035)     # ...and the tile in its shot the walk stopped on before the cover's walk back


def test_cover_leg_shuttle():
    print("== a fought leg (the oxygen leg to level 2's stairs up, live 15:06:58-15:07:54): the walk's stop in an awake "
          "soulcatcher's shot and the cover out of it took turns, 12 rounds in 56 s; now COVER_LEG_REPEAT covers, then on "
          "past it with the pets on guard; outside a leg the cover every round as before ==")
    import copy
    from sim import world as simworld
    lost = simworld.LOST_S
    simworld.LOST_S = 1e9
    rounds = {}
    try:
        for leg in ("oxygen: to the teleporter up at 6943,2004", None):
            w = tidal_world(COVERED_L2, [{"key": "soulcatcher", "at": list(COVERED_SOUL)}], z=-126,
                            team="phoenix_incubus")
            sc = next(o for o in w.mobs.values() if o.key == "soulcatcher")
            sc.spec = copy.deepcopy(sc.spec)
            sc.spec.setdefault("specials", []).append({"kind": "hold"})     # it shoots from the stairs, as live
            # the pets held south of it (live by their fight with a grouper and a crab), Logan its target, passed over
            # (live "passing over a soulcatcher 0x00031135: an ancient mummy has it at 65%, its loot is theirs")
            loop, clock, store, patched = hurt_loop(w, 100, pets_at=((6950, 2039), (6951, 2038)))
            try:
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    for p in w.pets():
                        p.mode = "stay"
                    sc.target, sc.seen_target_t = w.player.serial, w.t
                    w._warm(sc, True)
                    loop.skip[sc.serial] = clock.monotonic() + 1e9
                    team = loop.team
                    team.leg = leg
                    seen = []
                    for _ in range(6):
                        team.pull_check(loop.state())                    # out of its shot: the stop's memory clear
                        w._teleport(w.player, (*COVERED_IN, -126))
                        clock.advance(tamer.COVER_S + 0.1)
                        why = team.pull_check(loop.state())
                        covered = team.cover(loop.state())
                        seen.append((bool(why and "awake soulcatcher" in why), covered))
                        w.player.hits = w.player.hits_max
            finally:
                store.close()
                simclock.uninstall(patched)
            rounds[leg is not None] = (seen, buf.getvalue().count("going on past it with the pets on guard"))
    finally:
        simworld.LOST_S = lost
    n = tamer.COVER_LEG_REPEAT
    check("in the leg: stopped and covered COVER_LEG_REPEAT times, then 'going on past it' once and neither again; "
          "outside a leg: stopped and covered every round (before: the leg too)",
          rounds[True] == ([(True, True)] * n + [(True, False)] + [(False, False)] * (5 - n), 1)
          and rounds[False] == ([(True, True)] * 6, 0), str(rounds))


NOOK_L2 = (6942, 2007)        # live 2026-11-22 20:11:23 (hunt-20261122-190724-5bf4): Logan in level 2's arrival nook...
NOOK_SOUL = (6944, 2022, -110)  # ...the soulcatcher 0x0023AA24 on the stairs south of it, awake from 20:07:41, 14 off


def _nook_loop(spawns):
    """The live nook layout: Logan at NOOK_L2 (z -45), the pets beside him on guard, the crawl set up, the soulcatcher at
    NOOK_SOUL awake on a pet and holding it out of its sight as live (a `hold` special: it never steps after it; the
    world's LOST_S lifted: live it stayed in war mode 9 min, Logan 14 off out of its sight, no 0x20 peace).
    -> (world, soulcatcher, loop, clock, store, patched, saved LOST_S)."""
    import copy
    import crawl
    from sim import world as simworld
    lost = simworld.LOST_S
    simworld.LOST_S = 1e9
    w = tidal_world(NOOK_L2, [{"key": "soulcatcher", "at": list(NOOK_SOUL)}, *spawns], z=-45, team="phoenix_incubus")
    sc = next(o for o in w.mobs.values() if o.key == "soulcatcher")
    sc.spec = copy.deepcopy(sc.spec)
    sc.spec.setdefault("specials", []).append({"kind": "hold"})
    loop, clock, store, patched = hurt_loop(w, 100)
    sc.target, sc.seen_target_t = w.pets()[0].serial, w.t
    w._warm(sc, True)
    with contextlib.redirect_stdout(io.StringIO()):
        loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
        c.setup(loop.state())
    return w, sc, loop, clock, store, patched, lost


def test_shot_wait_nook():
    print("== level 2's arrival nook, the live 20:07-20:17 layout: an awake soulcatcher on the stairs covers every way on "
          "and stays awake; the crawl waits out of its shot SHOT_WAIT_S, then on past it with the pets on guard, who "
          "kill it ==")
    from sim import world as simworld
    w, sc, loop, clock, store, patched, lost = _nook_loop([])
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            end = clock.monotonic() + 120.0     # SHOT_WAIT_S (60) and a minute for the fight
            while clock.monotonic() < end and sc.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
    out = buf.getvalue()
    check("one wait, then 'going on past it' once; the soulcatcher dead within a minute of it, Logan unhurt",
          out.count("every way on runs through the awake soulcatcher's shot") >= 1
          and out.count("going on past it with the pets on guard") == 1 and not sc.alive and w.player.hits == 100,
          f"soulcatcher alive {sc.alive} Logan {w.player.pos} {w.player.hits} | " + " | ".join(out.splitlines()[-6:])[-600:])


def test_back_off_hold_nook():
    print("== level 2's arrival nook (live 2026-11-25 00:07-00:21): an idle soulcatcher on the stairs sees the nook's way "
          "out before the pets; the crawl backs off from it, then after BACK_OFF_HOLD_S on past it with the pets on guard ==")
    import crawl
    import agent_link
    import loop_hunt
    w = tidal_world(NOOK_L2, [{"key": "soulcatcher", "at": list(NOOK_SOUL)}], z=-45, team="phoenix_incubus")
    sc = next(o for o in w.mobs.values() if o.key == "soulcatcher")
    loop, clock, store, patched = hurt_loop(w, 100)
    walk_to = agent_link.Mover.walk_to

    def planned(self, *a, **k):
        # the live walk's start: 0.35-0.74 s from the intent to its first step (test_oxygen_leg_past_shooter); without
        # it the simulator's rounds come under BACK_OFF_S and creep through
        loop_hunt.time.sleep(0.4)
        return walk_to(self, *a, **k)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            agent_link.Mover.walk_to = planned
            end = clock.monotonic() + tamer.BACK_OFF_HOLD_S + 60.0     # the hold and a minute for the fight
            while clock.monotonic() < end and sc.alive:
                loop.tick()
    finally:
        agent_link.Mover.walk_to = walk_to
        store.close()
        simclock.uninstall(patched)
    out = buf.getvalue()
    backs = out.count("would see us before the pets")
    check("backed off from it, then 'held N s on the hunt level ... going on past it' once; it dies or wakes on a pet, "
          "Logan alive",
          backs >= 3 and out.count("on the hunt level); going on past it with the pets on guard") == 1
          and (not sc.alive or sc.warmode) and w.player.alive,
          f"back-offs {backs} soulcatcher alive {sc.alive} war {sc.warmode} Logan {w.player.pos} {w.player.hits} | "
          + " | ".join(out.splitlines()[-5:])[-600:])


def test_loot_held_left():
    print("== a wind-down with our drowned mariner's corpse in the awake soulcatcher's shot (live 20:15:29, `ctl stop "
          "--after-trip` never left): the corpse left after LOOT_HELD_MAX_S, then out by the moongate ==")
    import crawl
    import loop_hunt
    from sim import world as simworld
    w, sc, loop, clock, store, patched, lost = _nook_loop([{"key": "drowned mariner", "at": [6944, 2019, -110]}])
    mar = next(o for o in w.mobs.values() if o.key == "drowned mariner")
    wait_s, done = crawl.SHOT_WAIT_S, None
    crawl.SHOT_WAIT_S = 1e9                    # the crawl's own way past it off: the queue alone held the run
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            w.die(mar, w.pets()[0])
            clock.advance(0.5)
            loop.on_kill(loop.state(), mar.serial, {"name": "a drowned mariner", "x": 6944, "y": 2019})
            loop.finish_requested = True
            start = clock.monotonic()
            while clock.monotonic() - start < loop_hunt.LOOT_HELD_MAX_S + 60:
                if loop.tick():
                    done = clock.monotonic() - start
                    break
    finally:
        crawl.SHOT_WAIT_S = wait_s
        store.close()
        simclock.uninstall(patched)
        simworld.LOST_S = lost
    out = buf.getvalue()
    check("the corpse left once held LOOT_HELD_MAX_S, the run out by the moongate and done, Logan unhurt",
          "leaving it" in out and "LEAVING by the moongate: done" in out and done is not None
          and done < loop_hunt.LOOT_HELD_MAX_S + 60 and w.player.hits == 100,
          f"done {done} at {w.player.pos} {w.player.hits} | " + " | ".join(out.splitlines()[-4:])[-500:])


def _step_in_layout(start, reactive: bool):
    """Level 2's idle soulcatcher at SOUL_L2, Logan at `start` with the pets beside him on guard: the step-in at it
    (Team.step_in, fight's walk up; `reactive`: Logan already in its first sight, the tick's back_off), then 30 s of
    the tick's fighting (combat_step). -> (world, its first target, the team's counts, the log)."""
    w = tidal_world(start, [{"key": "soulcatcher", "at": list(SOUL_L2)}], z=-126, team="phoenix_incubus")
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    loop.team.guard_needed = False                      # hurt_loop said 'All Guard Me'
    first = {}
    run_until = clock.on_advance

    def watch(now):
        run_until(now)
        if m.target is not None and "who" not in first:
            first["who"] = m.target
    clock.on_advance = watch
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            st = loop.state()
            if reactive or not loop.team.step_in(st, m.serial):
                loop.team.back_off(st)
            for _ in range(150):
                st = loop.state()
                if not loop.combat_step(st, loop.attackers(st), False):
                    clock.advance(0.2)
    finally:
        clock.on_advance = run_until
        store.close()
        simclock.uninstall(patched)
    return w, first.get("who"), loop.team.counts, buf.getvalue()


def test_step_in():
    print("== the step-in (user 2026-10-29: 'All Guard', walk up, then walk away slightly so the pets end up between): "
          "Logan steps into an idle soulcatcher's sight and back, it takes a pet ==")
    w, who, counts, out = _step_in_layout((6945, 2035), reactive=False)
    pets = {p.serial: p.name for p in w.pets()}
    # the hold ends on its first hit on a pet, or on STEP_IN_WAIT_S when that first shot is lost: since 2026-12-12 the
    # pets cast at it from where they stand, 11-12 off (live: within 12, docs/SIM.md "Pets: where they fight from"),
    # and Bussin's Dreamlull hinder can stop its first cast; its target is still a pet and Logan untouched
    check("12 tiles off, out of reach of 'All Patrol' (refused, live 18:13:25): up into its sight and back behind the "
          "pets; its first target a pet, Logan untouched (before, tamer.STEP_IN False: it stays idle)",
          who in pets and counts.get("step_ins") == 1 and not counts.get("step_in_logan")
          and counts.get("step_in_pet", 0) + counts.get("step_in_timeouts", 0) == 1 and w.player.hits == 100
          and "step-in on the soulcatcher" in out,
          f"first target {pets.get(who, who)} counts {dict((k, v) for k, v in counts.items() if 'step' in k or 'back' in k)}"
          f" Logan {w.player.hits} at {w.player.pos} | "
          + " | ".join(x for x in out.splitlines() if "step-in" in x)[-400:])


def test_step_in_fallback():
    print("== the step-in's fallback: in an idle soulcatcher's first sight at its range's edge, the pets a tile behind "
          "out of its range, no step-back tile: the back-off as before ==")
    w, who, counts, out = _step_in_layout((6944, 2033), reactive=True)
    check("no step-back tile ('no step-in ... no step-back tile'), then back behind the pets out of its sight; no "
          "step-in, Logan untouched", "no step-in at the soulcatcher" in out and "no step-back tile" in out
          and counts.get("back_offs", 0) >= 1 and not counts.get("step_ins") and w.player.hits == 100
          and who != w.player.serial,
          f"counts {dict((k, v) for k, v in counts.items() if 'step' in k or 'back' in k)} Logan {w.player.hits} | "
          + " | ".join(x for x in out.splitlines() if "step" in x or "back" in x)[-400:])


def test_front_gate_crab():
    print("== the pets in front (Team.front): the giant pincer crab by level 2's south gate, out of sight from the east "
          "until 3 tiles off with the pets a tile behind: in and back, it takes a pet, Logan untouched; seeds 1-3 ==")
    # user 2026-11-11: Logan "has some bad positioning near the giant pincer crab near the gate, where he stands right
    # where it will aggro on him"; simulator, level 2 seed 1002 at 10:13 and 22:40: "Holding: giant pincer crab in
    # sight at 3 tiles: letting it come" at (6920, 2064), the pets at (6921, 2063) out of its sight, and it woke on
    # him (sim/fightcrab.py: 24 of 24 seeds before, 546 on him, 6 pinches)
    from sim import fightcrab

    def run(front):
        was, tamer.FRONT = tamer.FRONT, front
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return [fightcrab.one(seed) for seed in (1, 2, 3)]
        finally:
            tamer.FRONT = was
    rows = run(True)
    said = [any("front at the giant pincer crab" in ln for ln in r["log"]) for r in rows]
    check("'front at the giant pincer crab ...'; it takes a pet each time, none of its hits or pinches on Logan, dead",
          all(said) and all(r["first"] not in (None, "Logan") and not r["crab"] and not r["pinches"] and r["crab_dead"]
                            for r in rows),
          " | ".join(f"seed {r['seed']}: first {r['first']} at {r['logan_d']} crab {r['crab']} dead {r['crab_dead']}"
                     for r in rows))
    before = run(False)
    check("...with tamer.FRONT off the hold as before: it takes Logan 2-3 tiles off",
          all(r["first"] == "Logan" and r["logan_d"] <= 3 for r in before),
          " | ".join(f"seed {r['seed']}: first {r['first']} at {r['logan_d']} crab {r['crab']}" for r in before))


def test_duck():
    print("== a fight on, an idle ironscale grouper 8 off with us in its range and sight, the pets 15 off it: out of its "
          "eyes (Team.duck); it stays idle, seeds 1, 3, 4 ==")
    # simulator, Tidal Tomb level 2, 144 runs: 93 an hour on Logan from monsters that woke on him while "The pets are
    # fighting ...": the hold and the back-off act only with nothing fighting
    def run(duck):
        rows = []
        was, tamer.DUCK = tamer.DUCK, duck
        try:
            for seed in (1, 3, 4):
                w = tidal_world((6899, 2019), [{"key": "ocean bedrock", "at": [6909, 2019, -90]},
                                               {"key": "ironscale grouper", "at": [6891, 2019, -90]}],
                                seed=seed, z=-90, team="phoenix_incubus")
                a = next(m for m in w.mobs.values() if m.kind == "monster" and m.key == "ocean bedrock")
                b = next(m for m in w.mobs.values() if m.kind == "monster" and m.key == "ironscale grouper")
                a.hits = a.hits_max = 10 ** 6
                a.spec = {**a.spec, "specials": [], "step_s": 999.0}
                loop, clock, store, patched = hurt_loop(w, 100)
                for p, xy in zip(w.pets(), ((6906, 2019), (6906, 2020))):
                    p.x, p.y = xy
                    p.target = a.serial
                    w._warm(p, True)
                a.target, a.threat = w.pets()[0].serial, {w.pets()[0].serial: 1e6}
                w._warm(a, True)
                out = io.StringIO()
                t0, first = w.t, None
                try:
                    with contextlib.redirect_stdout(out):
                        while w.t - t0 < 12.0 and w.player.alive:
                            loop.tick()
                            if first is None and b.target is not None:
                                first = "Logan" if b.target == w.player.serial else "a pet"
                finally:
                    store.close()
                    simclock.uninstall(patched)
                rows.append({"seed": seed, "first": first, "ducks": sum(" duck: " in ln for ln in out.getvalue().splitlines())})
        finally:
            tamer.DUCK = was
        return rows
    rows = run(True)
    check("'duck: the idle ironscale grouper ... has us in its range and sight, 8 off, no pet nearer'; it takes no one "
          "in 12 s", all(r["ducks"] >= 1 and r["first"] is None for r in rows), str(rows))
    before = run(False)
    check("...with tamer.DUCK off it wakes on Logan", all(r["first"] == "Logan" for r in before), str(before))


def test_oxygen_dolphin():
    print("== oxygen on level 3: the fought leg to within reach of the Recovery Dolphin, its refill, no deprivation ==")
    import json
    w = tidal_world((7173, 2175), z=-50)    # 26 route steps from within 9 of the arrival's dolphin (7164, 2210)
    w.under_s = 650.0
    hurts = _log_hurts(w)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            loop, link, clock, store, patched = _oxygen_loop(w)
            clock.sleep(7.0)
            st = loop.state()
            site = loop.oxygen_due(st)
            if site is not None:
                loop.oxygen_leg(st, site)
            ev = store.con.execute("SELECT data FROM job_events WHERE kind='oxygen'").fetchall()
            store.close()
    finally:
        simclock.uninstall(patched)
    outcome = json.loads(ev[-1][0])["outcome"] if ev else None
    check("the dolphin's leg, its refill line, no deprivation",
          site is not None and site["kind"] == "dolphin" and outcome == "refilled"
          and w.metrics.get("dolphin_refills", 0) >= 1 and not any(k == "oxygen" for _, _, k, _ in hurts),
          f"site {site and (site['kind'], site['tile'])} outcome {outcome} refills {w.metrics.get('dolphin_refills')} "
          f"at {w.player.pos} | " + " | ".join(buf.getvalue().splitlines()[-6:])[-600:])


def test_tidal_hunt():
    print("== a Tidal Tomb hunt from home: recall in, kills on level 1, out by the golden moongate to Totem, home ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r = simrun.run_once(3, [], scenario="tidal_tomb", minutes=5)
    check("done, kills, the gold banked at home", r["outcome"] == "done" and r["kills"] > 0 and r["gold_banked"] > 0
          and r["hunt_s"] > 200, f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']}")


OSS_L3 = (5622, 1085)         # the Ossuary: an open room on level 3 (the hunting level)


def ossuary_world(start, spawns=(), seed=1, z=0):
    sc = load("ossuary")
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z]
    return World(sc, seed=seed)


def _hold_on(w, m, victim):
    """`m` fights `victim` for good: unkillable, no melee or spells of its own, so its specials are all it does."""
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "melee": None, "ranged": None}
    victim.hits = victim.hits_max = 100000
    m.target, m.threat = victim.serial, {victim.serial: 1e6}


def test_ossuary_recall_rule():
    print("== the recall rule over a dungeon of two boxes: the Ossuary's levels 1-3 and its level 4 far off, its golden "
          "gates; outside, the tome's 'Ossuary' row ==")
    import escape
    check("a recall at the tome's 'Ossuary' landing outside is allowed", escape.recall_forbidden((1213, 2816, 31), 0) is None)
    check("...beside level 1's golden gates too", escape.recall_forbidden((5926, 1324, 0), 0) is None
          and escape.recall_forbidden((5871, 1311, 5), 0) is None)
    why = escape.recall_forbidden((*OSS_L3, 0), 0)
    check("...on level 3 it is refused", why is not None and "Ossuary" in why, str(why))
    check("...and on level 4 (the second box)", escape.recall_forbidden((4900, 2000, 0), 0) is not None)
    check("...but not between the boxes (Darkmire's 5216, 1953)", escape.recall_forbidden((5216, 1953, 0), 0) is None)


def test_ossuary_delayed_bursts():
    print("== the Ossuary's emote-then-hit specials: a phantasm's lament on each of us within 12 tiles 1.5 s after "
          "'*laments*', none beyond; a hierarch's channelled fire, 6 ticks 0.5 s apart on its target and each of us "
          "within 2 of it from 1.0 s ==")
    x, y = OSS_L3
    # Logan and the phoenix (following him) 14 tiles east of the phantasm, GraveRobber on it by "All Kill"
    w = ossuary_world((x + 17, y), [{"key": "phantasm", "at": [x + 3, y, 0]}])
    hurts, said = _log_hurts(w), _log_overhead(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    _hold_on(w, m, gb)
    gb.mode, gb.kill = "kill", m.serial
    m.spec = {**m.spec, "specials": [{**m.spec["specials"][0], "chance": 1.0}], "step_s": 1e9}   # it stays put
    ph = next(p for p in w.pets() if p.name == "AlaFlambe")
    w.run_until(40.0)
    cues = [t for t, s, text in said if s == m.serial and text == "*laments*"]
    hits = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    check("2+ laments ~15 s apart, each followed 1.5 s later by a hit on GraveRobber beside it, none on Logan and the "
          "phoenix 13+ off, none sooner", len(cues) >= 2 and sim_cheb(w.player.pos, m.pos) > 12
          and sim_cheb(ph.pos, m.pos) > 12 and all({v.serial for t, v in hits if abs(t - c - 1.5) < 0.06} == {gb.serial}
                                                   for c in cues)
          and all(any(abs(t - c - 1.5) < 0.06 for c in cues) for t, _ in hits),
          f"cues {cues} hits {[(t, v.name) for t, v in hits]} us {sim_cheb(w.player.pos, m.pos)} "
          f"phoenix {sim_cheb(ph.pos, m.pos)}")
    w = ossuary_world(OSS_L3, [{"key": "hierarch", "at": [x + 3, y, 0]}])
    hurts, said = _log_hurts(w), _log_overhead(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    _hold_on(w, m, gb)
    w.run_until(12.0)
    cue = next((t for t, s, text in said if s == m.serial and text == "*channels ancient fire*"), None)
    ticks = [t for t, v, k, _ in hurts if k == "burst" and cue is not None and cue < t <= cue + 4.0]
    near = {o.serial for o in w.team() if sim_cheb(o.pos, gb.pos) <= 2}
    check("its channel: 6 hits on GraveRobber and each of us within 2 of it, 1.0 s after the emote and 0.5 s apart",
          cue is not None and len(ticks) == 6 * len(near)
          and all(v.serial in near for t, v, k, _ in hurts if k == "burst")
          and all(abs(t - (cue + 1.0 + 0.5 * i)) < 0.06 for i, t in enumerate(sorted(set(ticks)))),
          f"cue {cue} ticks {ticks} near {len(near)}")


def test_target_tile():
    print("== an awake hierarch's channelled fire at a pet on ours lands on the pet and within 2 of it (radius 2 since "
          "2026-12-16, tamer.TARGET_AREA: 3+ off the pets); a hit with no radius (tamer.TARGET_TILE) keeps us off "
          "its target's own tile; a death's readout names the hits aimed at another of ours ==")
    # live 2026-12-15 20:28:04.44 and 04.94 (hunt-20261215-201614-e095): its ticks on the pets and on Logan 1 off them,
    # in his last 2 s; before, radius 0 kept him only off the pet's own tile
    # simulator, Ossuary level 3 (seed 3109 of block 3101, 00:10:36.7-38.9): two hierarchs 10 and 11 off channelled at
    # AlaFlambe on Logan's tile, 12 ticks on him in 2.2 s, 100 -> 0. Before: no rule kept us off a pet's own tile (the
    # spacing needs a pet beside a monster; TARGET_AREA a radius of 1+)
    from agent_link import cheb
    x, y = OSS_L3
    check("the table: the idols' volley, the earth dragon's breath; not the hierarch's channel (radius 2: TARGET_AREA's, "
          "reach 12, 3+ off), not a melee one (the jackal spirit's ritual strike, the executioner's execution: reach 1), "
          "not one with no number on Logan (the lighthouse shellpod's barrage, the lichenid's vines), none of "
          "TARGET_AREA's",
          "hierarch" not in tamer.TARGET_TILE and tamer.TARGET_AREA.get("hierarch") == (12, 3)
          and tamer.TARGET_TILE.get("watcher idol") == 12
          and tamer.TARGET_TILE.get("earth dragon") == 12
          and not {"jackal spirit", "ossuarian executioner", "lighthouse shellpod", "lichenid"} & set(tamer.TARGET_TILE)
          and not set(tamer.TARGET_TILE) & set(tamer.TARGET_AREA), str(tamer.TARGET_TILE))

    def scene(on, hits):
        w = ossuary_world(OSS_L3, [{"key": "hierarch", "at": [x + 6, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x, y), (x, y)))
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        w.player.hits = hits
        if hits > 100:
            w.player.hits_max = hits
        hurts = _log_hurts(w)
        was, was_emote = tamer.TARGET_AREA, tamer.TARGET_EMOTE
        if not on:
            tamer.TARGET_AREA = {k: v for k, v in was.items() if k != "hierarch"}
            tamer.TARGET_EMOTE = False            # nor its emote's step (since 2026-12-16)
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(60):                       # 12 s: its first channel 1-6 s in, 1 s to the first tick
                    clock.advance(0.2)
                    if not w.player.ghost:
                        moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.TARGET_AREA, tamer.TARGET_EMOTE = was, was_emote
            store.close()
            simclock.uninstall(patched)
        on_us = [h for h in hurts if h[1] is w.player and h[2] == "burst"]
        on_pet = [h for h in hurts if h[1] is pet and h[2] == "burst"]
        return moved, len(on_us), len(on_pet), cheb(w.player.pos, pet.pos), out.getvalue(), w
    moved, on_us, on_pet, d, said, _ = scene(True, 100000)
    check("on the pet's tile with the hierarch awake 6 off: a stand-off walk 3+ off it, 'keeping 3+ off the pets within "
          "12' said, its channel's ticks on the pet alone",
          moved >= 1 and d >= 3 and on_us == 0 and on_pet >= 6 and "keeping 3+ off the pets within 12 of it" in said,
          f"moved {moved} dist {d} ticks on us {on_us} on the pet {on_pet} {said.splitlines()[:3]}")
    moved, on_us, on_pet, d, said, _ = scene(False, 100000)
    check("...without the hierarch in tamer.TARGET_AREA or TARGET_EMOTES (before): no walk, every tick of the channel on "
          "Logan too",
          moved == 0 and d == 0 and on_us >= 6 and on_us == on_pet, f"moved {moved} dist {d} ticks {on_us} / {on_pet}")
    *_, w = scene(False, 30)
    dc = (w.metrics.get("death_causes") or [{}])[0]
    check("...and at 30 hits he dies to them: the death's readout has them as hits aimed at another of ours "
          "(bystander_15s the hierarch's whole damage, each hit's last field False)",
          w.player.ghost and dc.get("bystander_15s", {}).get("hierarch", 0) == dc.get("last_15s", {}).get("hierarch", -1)
          and all(h[6] is False for h in dc.get("hits", []) if h[1] == "hierarch"), str({k: dc.get(k) for k in
                                                                                         ("last_15s", "bystander_15s")}))


def test_hierarch_sight_ahead():
    print("== a walk north up the corridor into the hall of an idle hierarch and lich magus: it stops a step before the "
          "hierarch's first sight (tamer.AHEAD_STOP), not on the tile in it, and keeps it off (kept_off); before, "
          "the stop came only after the step into its sight ==")
    # live 2026-12-16 17:38:22-28 (hunt-20261216-173348-4685): the hierarch on (5657, 1086), the lich magus on (5657,
    # 1085), the patrol from (5656, 1103) north: "holding here: a hierarch would see us" on (5656, 1097) 11 off, three
    # times, then it woke on him; 17:46:44-51 (hunt-20261216-173934-4085) the corpse walk from (5658, 1103) to (5653,
    # 1100), the hierarch on (5660, 1089), the lich magus on (5654, 1085): on (5655, 1100) four times, then it woke
    def scene(on: bool, me, goal, hx, lx):
        w = ossuary_world(me, [{"key": "hierarch", "at": [hx[0], hx[1], 0]},
                               {"key": "lich magus", "at": [lx[0], lx[1], 0]}], seed=7)
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((me[0], me[1] + 1), (me[0] + 1, me[1] + 1)))
        hier = next(m for m in w.mobs.values() if m.key == "hierarch")
        was = tamer.AHEAD_STOP
        tamer.AHEAD_STOP = on
        seen, out = [], io.StringIO()

        def stop(st):
            why = loop.team.pull_check(st)
            v = loop.team.view(st)
            seen.extend(m["kind"] for m in loop.team.shy_first(v, v.pos))
            return why
        try:
            with contextlib.redirect_stdout(out):
                why = loop.mover.walk_to(lambda: goal, 0, "the test walk", stop=stop, max_moves=40)
                st = loop.state()
                v = loop.team.view(st)
                first = [m["kind"] for m in loop.team.shy_first(v, v.pos)]
                kept = loop.team.kept_off.get(hier.serial, 0) > tamer.time.monotonic()
        finally:
            tamer.AHEAD_STOP = was
            store.close()
            simclock.uninstall(patched)
        return why, first, sorted(set(seen)), kept, tuple(w.player.pos[:2])
    for when, me, goal, hx, lx in (("17:38", (5656, 1103), (5656, 1080), (5657, 1086), (5657, 1085)),
                                   ("17:47", (5658, 1103), (5653, 1100), (5660, 1089), (5654, 1085))):
        why, first, seen, kept, at = scene(True, me, goal, hx, lx)
        check(f"{when}: stopped a step before its sight ('a hierarch ahead would see us'), on no tile its first sight "
              "takes, the hierarch kept off", why is not None and "hierarch ahead would see us" in why and not first
              and "hierarch" not in seen and kept, f"why {why!r} first {first} seen {seen} kept {kept} at {at}")
        why, first, seen, kept, at = scene(False, me, goal, hx, lx)
        check(f"...{when} without it (before): the stop on a tile in the hierarch's first sight",
              why is not None and "hierarch" in first, f"why {why!r} first {first} at {at}")


def test_hierarch_channel_two_off():
    print("== the 2026-12-16 14:31 death: a hierarch 9 off channels its ancient fire at the pets with Logan 2 off them; its "
          "ticks land on each of us within 2 of the pet it takes, so he keeps 3+ off them while it is awake "
          "(tamer.TARGET_AREA) and steps there at its '*channels ancient fire*' (tamer.TARGET_EMOTES) ==")
    # live hunt-20261216-134533-0090: the hierarch on (5662, 1063), the pets on (5670, 1065), Logan on (5671, 1067)
    # (TARGET_AREA's 2+ from radius 1); 14:31:20.51 the emote, ticks 21.40-23.92 on both pets and on him, 15-19 each,
    # 100 -> 0 (docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)")
    from agent_link import cheb
    hx, hy, me, pets_at = 5662, 1063, (5671, 1067), (5670, 1065)

    def scene(area: bool, emote: bool):
        w = ossuary_world(me, [{"key": "hierarch", "at": [hx, hy, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100000, pets_at=(pets_at, pets_at))
        w.player.hits_max = 100000
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        hurts, said = _log_hurts(w), _log_overhead(w)
        was_area, was_emote = tamer.TARGET_AREA, tamer.TARGET_EMOTE
        if not area:
            tamer.TARGET_AREA = {k: v for k, v in was_area.items() if k != "hierarch"}
        tamer.TARGET_EMOTE = emote
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(60):                       # 12 s: its first channel 1-6 s in, 1 s to the first tick
                    clock.advance(0.2)
                    loop.team.stand_off(loop.state())
        finally:
            tamer.TARGET_AREA, tamer.TARGET_EMOTE = was_area, was_emote
            store.close()
            simclock.uninstall(patched)
        cue = next((t for t, s, text in said if s == m.serial and text == "*channels ancient fire*"), None)
        first = (lambda t: cue is not None and cue < t <= cue + 4.0)      # its first channel's ticks
        on_us = [t for t, v, k, _ in hurts if v is w.player and k == "burst" and first(t)]
        on_pet = [t for t, v, k, _ in hurts if v is pet and k == "burst" and first(t)]
        return cue, on_us, on_pet, cheb(w.player.pos, pet.pos), out.getvalue()
    cue, on_us, on_pet, d, said = scene(False, False)
    check("with neither rule he stays 2 off the pets and takes the channel's six ticks with the pet",
          cue is not None and d == 2 and len(on_us) == 6 and len(on_pet) == 6,
          f"cue {cue} dist {d} on us {on_us} on the pet {len(on_pet)}")
    cue, on_us, on_pet, d, said = scene(False, True)
    check("...with the emote's step alone he is 3+ off the pets before its first tick, none on him",
          cue is not None and d >= 3 and not on_us and len(on_pet) == 6
          and "says *channels ancient fire*" in said and "3+ off the pets within 12 of it till then" in said,
          f"cue {cue} dist {d} on us {on_us} {[s for s in said.splitlines() if 'hierarch' in s][:2]}")
    cue, on_us, on_pet, d, said = scene(True, True)
    check("...as shipped (TARGET_AREA's 3+ while it is awake, the emote's step) none on him",
          cue is not None and d >= 3 and not on_us and len(on_pet) == 6 and "keeping 3+ off the pets within 12 of it" in said,
          f"cue {cue} dist {d} on us {on_us}")


def test_bard_step_channel():
    print("== a hierarch channelling its fire at the pets, Logan out of its sight: no bard step into its sight to see it "
          "(tamer.BARD_STEP_CHANNEL); without the rule he steps in ==")
    # live 2026-12-16 14:47:06 and 14:47:12 (hunt-20261216-144044-ce82, run review finding 4): "hierarch 0x001589FD out
    # of our sight: stepping to (5637, 1080)", then "(5638, 1080)" for a Peacemaking while it channelled; -15 x3, 47/100
    me, hx = (5636, 1079), (5644, 1080)

    def scene(on):
        w = ossuary_world(me, [{"key": "hierarch", "at": [hx[0], hx[1], 0]}], seed=7)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        for p, xy in zip(w.pets(), ((5643, 1080), (5640, 1080))):     # live: Bussin on it, AlaFlambe 4 off Logan
            w._place(p, (xy[0], xy[1], 0), d=0)
            p.mode, p.next_step = "stay", 1e9
        _hold_on(w, m, w.pets()[0])
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}
        m.next_step = 1e9
        w._warm(m, True)
        was = tamer.BARD_STEP_CHANNEL
        tamer.BARD_STEP_CHANNEL = on
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                st = loop.state()
                loop.team.target_emotes[m.serial] = (tamer.time.monotonic(), "*channels ancient fire*", "hierarch")
                stepped = loop.team.bard_step(st, m.serial, peek=True)    # it is on the pets: a peek
                why = loop.team.step_why
        finally:
            tamer.BARD_STEP_CHANNEL = was
            store.close()
            simclock.uninstall(patched)
        return stepped, why, w.player.pos[:2]
    stepped, why, at = scene(True)
    check("no step: the tiles that see it are in a channelling hierarch's sight", not stepped and why is not None
          and "channel" in why[0] and at == me, f"stepped {stepped} why {why} at {at}")
    stepped, why, at = scene(False)
    check("...without the rule (before) the step into its sight", stepped and at != me, f"stepped {stepped} why {why}")


def test_beetle_charge_keep():
    print("== a colossal blazing beetle 10 off in war mode charging the pets: its Fiery Charge hits each of us within 3 of "
          "the pet it takes, so Logan keeps 4+ off the pets in its jump (tamer.CHARGE_R) and is not hit; with the old "
          "keep of 2 he stands 3 off and is ==")
    # live hunt-20261216-134533-0090 14:20:27.34: Logan on (5711, 1046) 'keeping off the tank: 3+ from the pets', the
    # beetle's charge onto AlaFlambe 3 off him, -47 (run review finding 4; 7 charges on him that run, 213)
    from agent_link import cheb
    me, pets_at, beetle = (5711, 1046), (5708, 1047), (5706, 1057)

    def scene(known):
        was = tamer.CHARGE_R
        tamer.CHARGE_R = was if known else {}
        try:
            w = ossuary_world(me, [{"key": "colossal blazing beetle", "at": [beetle[0], beetle[1], 0]}], seed=7)
            m = next(o for o in w.mobs.values() if o.kind == "monster")
            sp = next(s for s in m.spec["specials"] if s["kind"] == "charge")
            loop, clock, store, patched = hurt_loop(w, 100, pets_at=(pets_at, pets_at))
            if not known:
                loop.team.chargers.add("colossal blazing beetle")    # learnt at its first '*charges*' before
            pet = w.pets()[0]
            for p in w.pets():
                p.mode, p.next_step = "stay", 1e9
                p.hits = p.hits_max = 100000
            _hold_on(w, m, pet)
            m.spec = {**m.spec, "step_s": 1e9, "specials": []}
            m.next_step = 1e9
            w._warm(m, True)
            w.player.hits = w.player.hits_max = 100000
            hurts = _log_hurts(w)
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    for i in range(40):
                        clock.advance(0.1)
                        if i == 25:
                            w._overhead(m, "*charges*")
                            m.charge_at = (w.t + 1.01, pet.serial, sp)
                        st = loop.state()
                        loop.team.windup_step(st) or loop.team.stand_off(st)
            finally:
                store.close()
                simclock.uninstall(patched)
        finally:
            tamer.CHARGE_R = was
        return cheb(w.player.pos, pet.pos), [h for h in hurts if h[1] is w.player and h[2] == "charge"], \
            [h for h in hurts if h[1] is pet and h[2] == "charge"]
    d, on_us, on_pet = scene(True)
    check("4+ off the pets at the landing, the charge on the pets alone", d >= 4 and not on_us and on_pet,
          f"dist {d} on Logan {on_us} on the pet {len(on_pet)}")
    d, on_us, on_pet = scene(False)
    check("...without its radius in tamer.CHARGE_R (before): 3 off them, the charge on him too", d == 3 and len(on_us) == 1,
          f"dist {d} on Logan {on_us}")


def test_blightwalker_blight_step():
    print("== a blightwalker's gore thrown onto the pets on Logan's tile: he steps 2+ off every piece before it bursts "
          "and is not blighted; the pets are ==")
    # live 2026-12-15 11:39:34.09 (hunt-20261215-113523-b1c8, Ossuary level 3): five pieces onto (5642-5644, 1082-1084)
    # with Logan held on (5643, 1082) beside the pets; 2.84 s later 'You have been blighted!' on him and both pets, 77 in
    # 4 ticks (docs/NOTES.md "The Ossuary: the blightwalker's disease (2026-12-15)"). Before: nothing read the gore
    from agent_link import cheb
    x, y = OSS_L3
    blind = {k: v for k, v in tamer.GROUND_MARKS.items() if k != "blight"}

    def scene(marks):
        w = ossuary_world(OSS_L3, [{"key": "blightwalker", "at": [x + 6, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x, y), (x, y)))
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        thrown = []
        orig = w._burst

        def burst(mob, sp, tgt=None, at=None):
            if at is not None:
                thrown.append((at, w.player.pos[:2]))
            orig(mob, sp, tgt, at)
        w._burst = burst
        was, tamer.GROUND_MARKS = tamer.GROUND_MARKS, marks
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(50):                       # 10 s: its first volley 1-6 s in, the burst 2.1-3.0 s later
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.GROUND_MARKS = was
            store.close()
            simclock.uninstall(patched)
        sick = [len(o.diseases) for o in (w.player, *w.pets())]
        near = [min(cheb(me, t) for t in at) for at, me in thrown]
        return moved, sick, near, out.getvalue()
    moved, sick, near, said = scene(tamer.GROUND_MARKS)
    check("a volley burst with Logan 2+ off every piece, a step off logged ('blight wind-up on', 'blight on ...: "
          "stepping off it'), Logan not blighted, a pet blighted",
          moved >= 1 and near and min(near) >= 2 and sick[0] == 0 and max(sick[1:]) >= 1
          and "blight wind-up on (" in said and re.search(r"blight on \(\d+, \d+\): stepping off it", said),
          f"moved {moved} diseases {sick} Logan from the pieces {near} "
          f"{[ln for ln in said.splitlines() if 'blight' in ln][:4]}")
    moved, sick, near, said = scene(blind)
    check("...without the blight among tamer.GROUND_MARKS (before): he stays within 1 of a piece and is blighted",
          near and min(near) <= 1 and sick[0] >= 1, f"moved {moved} diseases {sick} Logan from the pieces {near}")


def _held_scene(key, at, pets_at, hits=100000):
    """A HuntLoop on Ossuary level 3 with a `key` monster at `at`, awake and held on the first pet (unkillable, no
    melee or spells: its specials only), the pets staying on `pets_at`, every one of ours at `hits`."""
    x, y = OSS_L3
    w = ossuary_world(OSS_L3, [{"key": key, "at": [at[0], at[1], 0]}], seed=7)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=pets_at)
    pet = w.pets()[0]
    _hold_on(w, m, pet)
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = 1e9
    w._warm(m, True)
    for p in w.pets():
        p.mode, p.next_step = "stay", 1e9
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = hits
    return w, m, pet, loop, clock, store, patched


def test_anubite_blight_spread():
    print("== an anubite exhaling at the pet on Logan's tile from 8 off: he keeps 2+ off the pets near an awake anubite "
          "(tamer.TARGET_AREA), steps off the spray (GROUND_MARKS 'anubite') and is not blighted; the pet is ==")
    # live 2026-12-15 17:22:39.81 (hunt-20261215-171318-3fd4, run review finding 1): '*exhales*' from 8 off at the pets
    # 1 from Logan, the spray onto the tiles round them, all three blighted 1.12 s later, 24 a tick. Before: the sim had
    # the blight round the anubite (radius 12, one of us at random) and the runner no rule for it
    from agent_link import cheb
    x, y = OSS_L3
    blind_marks = {k: v for k, v in tamer.GROUND_MARKS.items() if k != "anubite"}
    blind_area = {k: v for k, v in tamer.TARGET_AREA.items() if k != "anubite"}

    def scene(on):
        w, m, pet, loop, clock, store, patched = _held_scene("anubite", (x + 8, y), ((x, y), (x, y)))
        landed = []
        orig = w._burst

        def burst(mob, sp, tgt=None, at=None):
            if at is not None:
                landed.append((w.t, at, w.player.pos[:2], pet.pos[:2]))
            orig(mob, sp, tgt, at)
        w._burst = burst
        saved = tamer.GROUND_MARKS, tamer.TARGET_AREA, tamer.TARGET_EMOTE
        if not on:
            tamer.GROUND_MARKS, tamer.TARGET_AREA, tamer.TARGET_EMOTE = blind_marks, blind_area, False
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(60):                       # 12 s: its first exhale 1-6 s in, the next ~7.6 s later
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.GROUND_MARKS, tamer.TARGET_AREA, tamer.TARGET_EMOTE = saved
            store.close()
            simclock.uninstall(patched)
        return moved, len(w.player.diseases), len(pet.diseases), landed, out.getvalue()
    moved, us, on_pet, landed, said = scene(True)
    check("with the rules: a step off the pets, 'keeping 2+ off the pets within 12 of it' said, every blight on the pet "
          "with Logan 2+ off it, Logan not blighted, the pet blighted",
          moved >= 1 and landed and all(at == (p,) and cheb(me, p) >= 2 for _t, at, me, p in landed)
          and us == 0 and on_pet >= 1 and "keeping 2+ off the pets within 12 of it" in said,
          f"moved {moved} Logan's diseases {us} the pet's {on_pet} landings {landed} "
          f"{[ln for ln in said.splitlines() if 'anubite' in ln][:3]}")
    moved, us, on_pet, landed, said = scene(False)
    check("...without them (before): he stays on the pet's tile and is blighted with it",
          landed and us >= 1 and on_pet >= 1, f"moved {moved} Logan's diseases {us} the pet's {on_pet}")


def test_firebrand_bomb_step():
    print("== a firebrand's '*ignites*' at the pet on Logan's tile from 8 off: the bomb bursts on the pet and each of us "
          "within 2 of it 0.5 s + 0.08 s a tile later; the emote rule (tamer.TARGET_EMOTES) steps Logan 3+ off the pets "
          "for such a hit, but leaves the firebrand's out (its `emote_step` false) ==")
    # live 2026-12-15 17:21:34.37 (hunt-20261215-171318-3fd4, run review finding 2): '*ignites*' 5 off, 1.02 s later
    # 'An explosion knocks you off your feet!' on Logan (0 off where it burst) and the pets 1 off: -40, -31, -28
    from agent_link import cheb
    x, y = OSS_L3
    check("the table: the anubite's '*exhales*', the deathbringer's rain and the hierarch's channel (`emote_step` true; "
          "the anubite reach 12, 2+ off; the hierarch 3+ off till its sixth tick, 1.0 + 5 x 0.5 s): not the firebrand's, "
          "not Petram's or Shadowspire's, not the nets",
          sorted(k for k in tamer.TARGET_EMOTES if isinstance(k, str))
          == ["*begins rain of death*", "*channels ancient fire*", "*exhales*"]
          and list(tamer.TARGET_EMOTES["*exhales*"]) == ["anubite"]
          and tamer.TARGET_EMOTES["*exhales*"]["anubite"][:2] == (12, 2)
          and tamer.TARGET_EMOTES["*channels ancient fire*"]
          == {"hierarch": (12, 3, 1.0 + 5 * 0.5 + tamer.TARGET_EMOTE_MARGIN_S)},
          str(tamer.TARGET_EMOTES))
    rule = {**tamer.TARGET_EMOTES, "*ignites*": {"ossuarian firebrand": (12, 3, 0.5 + 0.08 * 12 + tamer.TARGET_EMOTE_MARGIN_S)}}

    def scene(on):
        w, m, pet, loop, clock, store, patched = _held_scene("ossuarian firebrand", (x + 8, y), ((x, y), (x, y)))
        hurts, said_w = _log_hurts(w), _log_overhead(w)
        was = tamer.TARGET_EMOTES
        tamer.TARGET_EMOTES = rule if on else was
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(30):                       # 6 s: its first bomb 0.5-3 s in, 1.14 s to land from 8
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.TARGET_EMOTES = was
            store.close()
            simclock.uninstall(patched)
        cue = next((t for t, s, text in said_w if s == m.serial and text == "*ignites*"), None)
        bursts = [(t, v) for t, v, k, _ in hurts if k == "burst"]
        return moved, cue, bursts, cheb(w.player.pos, pet.pos), out.getvalue(), pet, w
    moved, cue, bursts, d, said, pet, w = scene(True)
    check("with the rule for it: the bomb on the pets (both on its target's tile) 1.14 s after the emote, none on Logan "
          "3+ off them by then, the emote logged",
          cue is not None and bursts and all(v is not w.player and abs(t - cue - 1.14) < 0.11 for t, v in bursts)
          and d >= 3
          and "says *ignites*" in said, f"cue {cue} bursts {[(t, v.name) for t, v in bursts]} dist {d} moved {moved}")
    moved, cue, bursts, d, said, pet, w = scene(False)
    check("...as shipped (the firebrand left out): on the pet's tile, the bomb on both",
          cue is not None and {pet.serial, w.player.serial} <= {v.serial for _t, v in bursts},
          f"cue {cue} bursts {[(t, v.name) for t, v in bursts]} dist {d}")


def test_deathbringer_rain_step():
    print("== a deathbringer 6 off raining death on the pet it fights, Logan 1 off that pet (live 2026-12-16 08:52:42): "
          "the rain lands 2.25 s after '*begins rain of death*' on the pet and each of us within 2 of it; Logan steps 3+ "
          "off the pets before it lands (tamer.TARGET_EMOTES), ahead of the potion he is due (Team.potion_first) ==")
    # live (hunt-20261216-084456-552f): the deathbringer at (5553, 1101), Logan (5552, 1095) and the pets (5551, 1095)
    # 6 off it, held there 7.4 s in a step-in hold; -36 and the bleed on him, the potion 0.34 s after the landing
    from agent_link import cheb
    from sim import packets as P
    x, y = OSS_L3
    rain = "*begins rain of death*"
    check("the table: its rain round its target (reach 12, 3+ off each pet in it for 2.25 s + the margin), 3+ off the "
          "pets near an awake one (TARGET_AREA), no keep round itself (AREA_R) nor a reach it widens (DEFAULT_REACH)",
          tamer.TARGET_EMOTES[rain] == {"ossuarian deathbringer": (12, 3, 2.25 + tamer.TARGET_EMOTE_MARGIN_S)}
          and tamer.TARGET_AREA["ossuarian deathbringer"] == (12, 3) and "ossuarian deathbringer" not in tamer.AREA_R
          and tamer.SPECIAL_EMOTES[rain]["ossuarian deathbringer"] == (None, None),
          f"{tamer.TARGET_EMOTES.get(rain)} {tamer.TARGET_AREA.get('ossuarian deathbringer')}")
    blind_area = {k: v for k, v in tamer.TARGET_AREA.items() if k != "ossuarian deathbringer"}
    blind_emotes = {k: v for k, v in tamer.TARGET_EMOTES.items() if k != rain}

    def scene(on):
        # the emote step alone: the standing keep off the pets (TARGET_AREA) blinded both ways, so he stands 1 off them
        # till the emote as live
        w, m, pet, loop, clock, store, patched = _held_scene("ossuarian deathbringer", (x + 1, y + 6),
                                                             ((x - 1, y), (x - 1, y)))
        w.player.hits_max, w.player.hits = 1000, 500       # below --heal-at, a potion ready
        w.send(P.hits(w.player.serial, 500, 1000))
        hurts, said_w = _log_hurts(w), _log_overhead(w)
        was = tamer.TARGET_AREA, tamer.TARGET_EMOTES
        tamer.TARGET_AREA, tamer.TARGET_EMOTES = blind_area, (tamer.TARGET_EMOTES if on else blind_emotes)
        ticks, out = [], io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(45):                       # 9 s: its first rain 1-6 s in, 2.25 s to land
                    clock.advance(0.2)
                    st = loop.state()
                    first = loop.team.potion_first(st)
                    ticks.append((round(w.t, 2), first, bool(loop.team.stand_off(st)), cheb(w.player.pos, pet.pos)))
        finally:
            tamer.TARGET_AREA, tamer.TARGET_EMOTES = was
            store.close()
            simclock.uninstall(patched)
        cue = next((t for t, s, text in said_w if s == m.serial and text == rain), None)
        rains = [(t, v) for t, v, k, _ in hurts if k == "burst"]
        return cue, rains, ticks, out.getvalue(), pet, w
    cue, rains, ticks, said, pet, w = scene(True)
    step = next(((t, first, d) for t, first, moved, d in ticks if cue is not None and t >= cue and moved), None)
    check("the rule on: the rain on the pets 2.25 s after the emote, none on Logan; he stepped 3+ off them after the "
          "emote and before the landing, the potion held for that step (potion_first true the tick before the emote, "
          "false at the step), the emote logged",
          cue is not None and rains and all(v is not w.player and abs(t - cue - 2.25) < 0.21 for t, v in rains)
          and step is not None and step[0] < cue + 2.25 and not step[1] and ticks[-1][3] >= 3
          and [first for t, first, _m, _d in ticks if t < cue][-1:] == [True] and f"says {rain}" in said,
          f"cue {cue} rains {[(t, v.name) for t, v in rains]} step {step} ticks {[k for k in ticks if cue and k[0] >= cue - 0.4][:8]}")
    cue, rains, ticks, said, pet, w = scene(False)
    check("...without it (before): 1 off the pet, the rain on him too",
          cue is not None and w.player.serial in {v.serial for _t, v in rains} and ticks[-1][3] <= 2,
          f"cue {cue} rains {[(t, v.name) for t, v in rains]} dist {ticks[-1][3]}")


def test_burrowbug_dig_step():
    print("== a radiant burrowbug 8 off digs at the pet on Logan's tile: under 0.5 s later, up on that tile 1.75-2.03 s "
          "after the emote with its hit on each of us within 2; Logan steps 3+ off every tile of ours it named "
          "(tamer.DIG_MARKS, the ground marks) before it lands ==")
    # live 2026-12-16 14:43:10.80 and 14:43:13.23 (hunt-20261216-144044-ce82, run review finding 1): '*digs*' from 10 and
    # 6 off, up 2.01 and 1.88 s later on the tile Logan stood on at the emote, 1 and 2 off him: -40, -34
    from agent_link import cheb
    x, y = OSS_L3
    check("the table: the burrowbug's '*digs*', reach 12, radius 2, its lead 2.03 s + the margin; a ground mark of it",
          tamer.DIG_MARKS == {"*digs*": {"radiant burrowbug": (12, 2, 2.03 + tamer.DIG_MARGIN_S)}}
          and tamer.GROUND_MARKS["radiant burrowbug's dig"][3] == 2, str(tamer.DIG_MARKS))

    def scene(on):
        w, m, pet, loop, clock, store, patched = _held_scene("radiant burrowbug", (x + 8, y), ((x, y), (x, y)))
        hurts, said_w = _log_hurts(w), _log_overhead(w)
        gone = []
        orig = w.send

        def send(*pkts):
            gone.extend(w.t for p in pkts if p[:1] == b"\x1d" and p[1:5] == m.serial.to_bytes(4, "big"))
            return orig(*pkts)
        w.send = send
        was, tamer.DIG_MARK = tamer.DIG_MARK, on
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(20):                       # 4 s: its first dig 0.7-0.8 s in, up ~2 s later
                    clock.advance(0.2)
                    loop.team.stand_off(loop.state())
        finally:
            tamer.DIG_MARK = was
            w.send = orig
            store.close()
            simclock.uninstall(patched)
        cue = next((t for t, s, text in said_w if s == m.serial and text == "*digs*"), None)
        digs = [(t, v) for t, v, k, _ in hurts if k == "burst"]
        return cue, digs, gone, m.pos[:2], cheb(w.player.pos, (x, y)), out.getvalue(), w
    cue, digs, gone, up, d, said, w = scene(True)
    check("with the marks: '*digs*', gone 0.5 s later, up on the pets' tile with its hit on the pets 1.75-2.03 s after "
          "the emote, none on Logan 3+ off that tile by then, the dig logged",
          cue is not None and gone and 0.45 <= gone[0] - cue <= 0.65 and up == (x, y) and digs
          and all(v is not w.player and 1.7 <= t - cue <= 2.1 for t, v in digs) and d >= 3
          and "digs: it comes up on the tile" in said,
          f"cue {cue} gone {gone[:1]} up {up} digs {[(round(t - cue, 2), v.name) for t, v in digs] if cue else digs} "
          f"dist {d}")
    cue, digs, gone, up, d, said, w = scene(False)
    check("...without them (before): on the pets' tile, the dig on him too",
          cue is not None and w.player.serial in {v.serial for _t, v in digs} and d == 0,
          f"cue {cue} digs {[(t, v.name) for t, v in digs]} dist {d}")


def test_retreat_dry():
    print("== Logan at half his hits, his potion drunk a moment ago, an awake radiant burrowbug 2 off him (melee reach 1): "
          "the retreat backs off from it (tamer.RETREAT_DRY) ==")
    # live 2026-12-16 14:43:15-25 (hunt-20261216-144044-ce82, run review finding 2): 55 then 30 hits, the potion 2 s
    # before, two bugs 2-3 off; "Provocation ... failed" twice, -34 and -25, no retreat (retreat_from counted reach 1)
    import time
    from agent_link import cheb
    x, y = OSS_L3

    def scene(on):
        w = ossuary_world(OSS_L3, [{"key": "radiant burrowbug", "at": [x + 2, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        m.hits = m.hits_max = 100000
        m.spec = {**m.spec, "specials": [], "melee": None, "step_s": 1e9}
        m.next_step = 1e9
        m.target, m.threat = w.player.serial, {w.player.serial: 1e6}
        w._warm(m, True)
        was, tamer.RETREAT_DRY = tamer.RETREAT_DRY, on
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.4)
                w.player.hits_max = w.player.hits = 1000
                w.hurt(w.player, 500, m)                            # a hit on him: below --retreat-at
                loop.potions.last = time.monotonic()                # the potion just drunk: on its cooldown
                clock.advance(0.2)
                st = loop.state()
                near = loop.team.retreat_from(st)
                walked = loop.team.retreat(st)
        finally:
            tamer.RETREAT_DRY = was
            store.close()
            simclock.uninstall(patched)
        return [a["name"] for a in near], walked, cheb(w.player.pos, m.pos), out.getvalue()
    near, walked, d, said = scene(True)
    check("dry (below --retreat-at, the potion not ready, hit just now): the bug 2 off counts, the retreat walks 5+ off it",
          near == ["radiant burrowbug"] and walked and d >= 5 and "retreating 7 tiles from radiant burrowbug" in said,
          f"near {near} walked {walked} dist {d}")
    near, walked, d, said = scene(False)
    check("...without the rule (before): nothing within its melee reach, no retreat", not near and not walked and d == 2,
          f"near {near} walked {walked} dist {d}")


def test_hunter_net_apart():
    print("== the front at an idle ossuarian hunter (live 2026-12-16 14:37:24-31, level 2): Logan held 1 off the pets out of "
          "its sight; its first net at the pet took him too. The step-in's apart ('All Stay', 2+ off the pets) for a hit "
          "only TARGET_AREA_FAR has (tamer.APART_FAR), the pets kept on stay past its first net ==")
    # live (hunt-20261216-143248-b5b5, run review finding 3): "front at the ossuarian hunter 0x00157816 at (5640, 1302)
    # ...: 4 steps to (5636, 1293), out of its sight, Bussin in it", the pets on (5637, 1293); war 14:37:28.88,
    # '*readies net*' 29.19, "You have been entangled in a net!" 30.88 on Logan and both pets
    import time
    x, y, z = 5636, 1293, -40
    check("the table: the net (radius 1, every 15.3 s) only in TARGET_AREA_FAR, its first landed 1.5 + 1.3 s after the "
          "wake at the latest", "ossuarian hunter" not in tamer.TARGET_AREA
          and tamer.TARGET_AREA_FAR["ossuarian hunter"] == (12, 2)
          and abs(tamer.FIRST_HIT_S["ossuarian hunter"] - (1.5 + 1.3 + tamer.TARGET_EMOTE_MARGIN_S)) < 1e-9,
          f"{tamer.TARGET_AREA_FAR.get('ossuarian hunter')} {tamer.FIRST_HIT_S.get('ossuarian hunter')}")

    def scene(on):
        w = ossuary_world((x, y), [{"key": "ossuarian hunter", "at": [5640, 1302, z]}], seed=7, z=z)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x + 1, y), (x + 1, y)))
        pet = w.pets()[0]
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        nets = []
        orig = w._root

        def root(o, *a, **k):
            nets.append(o.serial)
            orig(o, *a, **k)
        w._root = root
        was, tamer.APART_FAR = tamer.APART_FAR, on
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.2)
                loop.team.stepin = {"serial": m.serial, "kind": "ossuarian hunter", "tile": (x, y),
                                    "t": time.monotonic(), "pet": pet.name}
                for _ in range(15):                       # the hold: the pets closed up, 'All Stay', the step apart
                    clock.advance(0.2)
                    loop.team.step_in_watch(loop.state())
                _hold_on(w, m, pet)                       # it wakes on the pet: its first net 0.3-1.5 s + 1.3 s on
                w._warm(m, True)
                for _ in range(20):
                    clock.advance(0.2)
                    loop.team.step_in_watch(loop.state())
        finally:
            tamer.APART_FAR = was
            store.close()
            simclock.uninstall(patched)
        return nets, w, pet, out.getvalue()
    nets, w, pet, said = scene(True)
    check("with it: 'All Stay', a step 2+ off the pets, the net on the pet, none on Logan",
          pet.serial in nets and w.player.serial not in nets and 'said "All Stay"' in said
          and "2+ from the pets for the ossuarian hunter's hit" in said,
          f"nets {nets} Logan {w.player.pos[:2]} pets {[p.pos[:2] for p in w.pets()]}")
    nets, w, pet, said = scene(False)
    check("...without it (before): held 1 off the pets, the net on him too", w.player.serial in nets,
          f"nets {nets} Logan {w.player.pos[:2]} pets {[p.pos[:2] for p in w.pets()]}")


def test_embalmer_unseen_steps():
    print("== an awake embalmer casting at Logan on level 2 (live 2026-12-16 14:38:27-31): the step off its puddle and the "
          "reposition out of its spell's reach go to a tile its spell reaches neither now nor from 2 steps nearer (a "
          "meleemage walks at us: tamer.CASTER_CLOSE, POPS_UNSHOT) ==")
    # live (hunt-20261216-143248-b5b5, run review finding 1): its mixture under Logan on (5640, 1339), "stepping to
    # (5639, 1340)" into its sight 8 off; "reposition: ... can cast at us here; to (5640, 1336)", 4 steps while it closed
    # 8 -> 6; its spell at the arrival, -20
    x, y, z = 5640, 1339, -40

    def world_at(epos):
        w = ossuary_world((x, y), [{"key": "ossuarian embalmer", "at": [epos[0], epos[1], z]}], seed=7, z=z)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x - 1, y), (x - 1, y)))
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
        _hold_on(w, m, w.pets()[0])
        m.spec, m.next_step = {**m.spec, "step_s": 1e9}, 1e9
        w._warm(m, True)
        return w, m, loop, clock, store, patched

    def pops(on):
        w, m, loop, clock, store, patched = world_at((5649, 1342))
        sp = next(s for s in w.sc["specials"]["ossuarian embalmer"] if s["kind"] == "mixture")
        # its puddles on his tile and the three rows out of its sight north of it: the nearest free tiles are in it
        tiles = tuple((tx, ty, w.stand_z(tx, ty, z)) for tx, ty in
                      [(x, y), (x + 1, y)] + [(x + dx, y - dy) for dx in (-1, 0, 1) for dy in (1, 2)])
        was = tamer.POPS_UNSHOT, tamer.CASTER_CLOSE
        tamer.POPS_UNSHOT, tamer.CASTER_CLOSE = on, (2 if on else 0)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.3)
                w._mixture_land(m.serial, tiles, sp)
                clock.advance(0.2)
                moved = loop.team.out_of_pops(loop.state())
                v = loop.team.view(loop.state())
                seen = loop.team.casting_at(v, v.pos, 2)
        finally:
            tamer.POPS_UNSHOT, tamer.CASTER_CLOSE = was
            store.close()
            simclock.uninstall(patched)
        return moved, w.player.pos[:2], seen

    def repos(close):
        w, m, loop, clock, store, patched = world_at((5646, 1346))
        was, tamer.CASTER_CLOSE = tamer.CASTER_CLOSE, close
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.5)
                moved = loop.team.reposition(loop.state())
                v = loop.team.view(loop.state())
                seen = loop.team.casting_at(v, v.pos), loop.team.casting_at(v, v.pos, 2)
        finally:
            tamer.CASTER_CLOSE = was
            store.close()
            simclock.uninstall(patched)
        return moved, w.player.pos[:2], seen
    moved, at, seen = pops(True)
    check("off the puddles: to a tile out of its spell's reach (3 steps north)", moved and seen == 0, f"to {at} seen {seen}")
    moved, at, seen = pops(False)
    check("...without it (before): the nearest free tile, in its spell's reach", moved and seen == 1,
          f"to {at} seen {seen}")
    moved, at, seen = repos(2)
    check("the reposition: out of its reach now and from 2 steps nearer", moved and seen == (0, 0), f"to {at} seen {seen}")
    moved, at, seen = repos(0)
    check("...counting it where it stands only (before): (5640, 1336), in its reach from 2 steps nearer",
          moved and at == (5640, 1336) and seen == (0, 1), f"to {at} seen {seen}")


def test_fire_field_mid_channel():
    print("== a pyromancer's fire field (0x398C hue 0x0B17) under Logan mid vet channel: he steps off it at once "
          "(tamer.FIRE_MID_CHANNEL; playbook P3); the same art in hue 0 (a burning ash tree's) is fire too ==")
    # live 2026-12-15 17:23:55.33-24:01.65 (hunt-20261215-171318-3fd4, run review finding 3): the fireball's field on
    # his tile, a vet channel begun 1 s later, six burns of 2-6 standing on it
    import time
    x, y = OSS_L3

    def scene(mid, hue):
        w = ossuary_world(OSS_L3, seed=7)
        loop, clock, store, patched = hurt_loop(w, 100)
        s = w._item_serial()
        w.items[s] = {"kind": "fire", "graphic": 0x398C, "hue": hue, "x": x, "y": y, "z": w.player.z,
                      "until": w.t + 30.0}
        w._view()                                        # sent to the client, as when it lands
        was, tamer.FIRE_MID_CHANNEL = tamer.FIRE_MID_CHANNEL, mid
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.2)                       # the field sent (in view)
                loop.team.vet_busy_until = time.monotonic() + 4.0
                st = loop.state()
                fire = tamer.Team.fire_tiles(st)
                walked = loop.team.out_of_fire(st)
        finally:
            tamer.FIRE_MID_CHANNEL = was
            store.close()
            simclock.uninstall(patched)
        return (x, y) in fire, walked, w.player.pos[:2] != (x, y)
    check("in hue 0x0B17: fire, and a step off it mid-channel", scene(True, 0x0B17) == (True, True, True),
          str(scene(True, 0x0B17)))
    check("...without tamer.FIRE_MID_CHANNEL (before): no step while the channel runs",
          scene(False, 0x0B17)[1:] == (False, False), str(scene(False, 0x0B17)))
    check("in hue 0 (the ash tree's, Logan burnt on it 48 times live): fire, a step off it",
          scene(True, 0) == (True, True, True), str(scene(True, 0)))


def test_pyromancer_fire_field():
    print("== an ossuarian pyromancer's fireball on Logan: a fire field (0x398C hue 0x0B17) on his tile for 5.3-5.9 s at "
          "its `pool` chance; standing on it he burns every 1.1 s; the runner reads it as fire ==")
    # live (nightly 2026-12-17, 12 Ossuary captures 20261028_165135 .. 20261216_203857): 37 of 51 of its fireballs
    # (0x36D4) at one of ours left a field on that one's tile 0.49-0.54 s later, lasting 5.33-5.93 s (median 5.56);
    # Logan on one 2-6 every 1.07-1.15 s
    x, y = OSS_L3
    w = ossuary_world(OSS_L3, [{"key": "ossuarian pyromancer", "at": [x - 6, y, 0]}], seed=7)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    pd = (m.spec.get("ranged") or {}).get("pool") or {}
    check("the scenario's pyromancer has a `pool` rider on its fireball: hue 0x0B17 field art, 5.3-5.9 s",
          pd.get("at") == "victim" and pd.get("graphic") in tamer.FIRE_FIELD_GRAPHICS and pd.get("hue") == 0x0B17
          and pd.get("lifetime_s") == [5.33, 5.93], str(pd))
    if not pd:
        return
    m.spec = {**m.spec, "ranged": {**m.spec["ranged"], "pool": {**pd, "chance": 1.0}}}
    m.next_swing = m.next_step = 1e9                     # its one fireball the test's own
    w.player.hits = w.player.hits_max = 100000
    hurts = _log_hurts(w)
    w._impact((w.t, m, w.player.serial))
    fields = [it for it in w.items.values() if it.get("kind") == "pool" and (it["x"], it["y"]) == (x, y)]
    t0 = w.t
    w.run_until(t0 + 3.0)
    ticks = [t for t, v, k, _ in hurts if k == "pool" and v is w.player]
    check("a field on his tile at the hit, in the runner's FIRE_FIELD_GRAPHICS and FIRE_FIELD_HUES; 2-3 ticks on him "
          "in the 3 s he stands on it",
          len(fields) == 1 and fields[0]["graphic"] in tamer.FIRE_FIELD_GRAPHICS
          and fields[0]["hue"] in tamer.FIRE_FIELD_HUES and 2 <= len(ticks) <= 3,
          f"fields {fields} ticks {ticks}")


def test_spike_trap_world():
    print("== the Ossuary's spike trap (ossuary.json `traps`): Logan's step onto one puts the spikes 1 east and 1 south "
          "of it for 1 s, the line, then 5 every 3 s, 5 ticks, from 3 s after ==")
    # live 2026-12-15 20:27:52-55 and 2026-12-16 08:51:37-08:52:02: 17 trap lines, the art 0x119B / 0x11A4 at +1, +1
    x, y = 5535, 1099                                        # the lane above the field; (5534, 1100) a trap SW of it
    w = ossuary_world((x, y))
    hits0 = w.player.hits
    w.c2s(bytes([0x02, 5, 0, 0, 0, 0, 0]))                  # face SW
    w.c2s(bytes([0x02, 5, 1, 0, 0, 0, 0]))                  # onto (5534, 1100)
    spikes = [(it["graphic"], it["x"], it["y"]) for it in w.items.values() if it.get("kind") == "spikes"]
    stepped = w.player.pos[:2]
    w.run_until(w.t + 2.9)
    early = hits0 - w.player.hits
    w.run_until(w.t + 0.2)
    first = hits0 - w.player.hits
    w.run_until(w.t + 13.0)
    total = hits0 - w.player.hits
    gone = not any(it.get("kind") == "spikes" for it in w.items.values())
    check("on (5534, 1100): the spikes at (5535, 1101), nothing for 3 s, then 5; 25 in all; the spikes gone",
          stepped == (5534, 1100) and sorted(spikes) == [(0x119B, 5535, 1101), (0x11A4, 5535, 1101)]
          and early == 0 and first == 5 and total == 25 and gone and w.metrics.get("spike_traps") == {"set off": 1},
          f"at {stepped} spikes {spikes} early {early} first {first} total {total} gone {gone}")


def test_spike_trap_field():
    print("== spike traps: each remembered at its own tile (the spikes' art, 1 west and 1 north of it), in the store "
          "for the next run; the traps a wall to the routes, their field never a tile to stand on, left at once ==")
    # live 2026-12-16 08:51:37-38 (hunt-20261216-084456-552f): four traps at (5532, 1100-1103) on one walk remembered as
    # (5532, 1101) and (5531, 1099), then "keeping off the tank" chose (5534, 1102) in the field, 5 traps on its way
    x, y = OSS_L3
    traps = {(x, y + 2), (x, y + 3), (x, y + 4)}
    was = tamer.TRAPS_KNOWN
    tamer.TRAPS_KNOWN = set()
    w = ossuary_world(OSS_L3, seed=7)
    w.traps = {t: w.sc["traps"] for t in traps}
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            w.player.d = 4
            for seq in range(6):                            # straight south over the three, as the patrol did
                w.c2s(bytes([0x02, 4, seq, 0, 0, 0, 0]))
                clock.advance(0.3)
                loop.team.spray_watch(loop.state())         # the Mover's guard, each step
            loop.team.update(loop.state())
            rows = {(e["x"], e["y"]) for e in store.job_events("hunt") if e["kind"] == "trap"}
            field = set(loop.mover.avoid.get("traps") or ())
            v = loop.team.view(loop.state())
            stand = {t[:2] for t, k in loop.team.tiles_within(v, 4).items() if k}
            w._teleport(w.player, (x + 1, y + 3, w.player.z))  # off the traps, inside their field
            clock.advance(0.3)
            set_off = sum((w.metrics.get("spike_traps") or {}).values())
            left = loop.team.out_of_fire(loop.state())
            clock.advance(0.5)
            out_at = w.player.pos[:2]
            again_off = sum((w.metrics.get("spike_traps") or {}).values()) - set_off
            loop.team.traps, loop.mover.avoid, loop.mover.traps = set(), {}, set()
            loop.team.traps_load(loop.state())              # the next run's setup
            again = set(loop.mover.avoid.get("traps") or ())
    finally:
        tamer.TRAPS_KNOWN = was
        store.close()
        simclock.uninstall(patched)
    box = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in range(1, 6)}
    check("three traps set off, three rows at their own tiles, logged", set_off == 3 and rows == traps
          and out.getvalue().count("spike trap at") == 3, f"set off {set_off} rows {sorted(rows)}")
    check("...their field: the box round them and 1 more", field == box, f"{sorted(field)}")
    check("...no tile within 4 steps to stand on in it", stand and not stand & field, f"{sorted(stand & field)}")
    check("...standing in it: out of it at once, onto no trap", left and out_at not in field and again_off == 0,
          f"left {left} at {out_at} set off {again_off}")
    check("...the same after a reload (the next run's setup)", again == field and loop.mover.traps == traps,
          f"{sorted(again)}")


def test_shot_seen_cover():
    print("== a pyromancer's fireball on Logan on a tile our sight model has out of its shot: that tile counts as in "
          "its shot from then on (Team.shot_watch), and the cover walks off it ==")
    # live 2026-12-15 17:23:49-24:08 (hunt-20261215-171318-3fd4, run review finding 3): "cover: ... to (5668, 1071),
    # out of its shot", the pyromancer 6 off sent its fireball there (-23 and its field's burns), 'All Kill' at it got
    # "cannot be seen", 18 s on that tile. Here the model's miss is its reach: the pyromancer 14 off (shot_r 12)
    import time
    import aggro
    x, y = OSS_L3

    def scene(learn):
        w, m, pet, loop, clock, store, patched = _held_scene("ossuarian pyromancer", (x + 14, y),
                                                             ((x - 1, y), (x, y + 1)))
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                clock.advance(0.2)
                st = loop.state()
                before = tamer.Team.shot_at(loop.team.view(st), [mm for mm in loop.team.view(st).mobs
                                                                  if mm["serial"] == m.serial], (x, y))
                if learn:
                    loop.team.shot_watch(st, m.serial, time.time())
                st = loop.state()
                v = aggro.View(loop, st)
                after = tamer.Team.shot_at(v, [mm for mm in v.mobs if mm["serial"] == m.serial], (x, y))
                loop.team.cover_t = -1e9
                covered = loop.team.cover(st)
        finally:
            store.close()
            simclock.uninstall(patched)
        return before, after, covered, w.player.pos[:2] != (x, y), out.getvalue()
    before, after, covered, moved, said = scene(True)
    check("learned: out of its shot before, in it after, 'shot at here' logged, the cover off the tile",
          (before, after, covered, moved) == (0, 1, True, True) and "a tile our sight model had out of its shot" in said,
          f"before {before} after {after} covered {covered} moved {moved}")
    before, after, covered, moved = scene(False)[:4]
    check("...not learned (before): no cover, he stays", (after, covered, moved) == (0, False, False),
          f"after {after} covered {covered} moved {moved}")


def test_embalmer_puddle_step():
    print("== an embalmer's puddles under Logan and round him: he steps off them at once (out_of_pops), so their fire "
          "doesn't reach him; standing on one it does ==")
    # live 2026-12-15 11:38:32.27 '*prepares mixture*', 20 puddles round Logan and the pets from 11:38:34.24, the fire on
    # every one at 11:38:38.43: Logan on (5641, 1344) -33 (docs/NOTES.md "The Ossuary: the embalmer's mixture catches
    # fire (2026-12-15)"). Before: nothing read the puddles (the embalmer's mixture "nothing on us" since 2026-10-28)
    from agent_link import cheb
    x, y = OSS_L3
    blind = {k: v for k, v in tamer.GROUND_POPS.items() if k != "mixture"}

    def scene(pops):
        w = ossuary_world(OSS_L3, [{"key": "ossuarian embalmer", "at": [x + 9, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        sp = next(s for s in w.sc["specials"]["ossuarian embalmer"] if s["kind"] == "mixture")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x, y), (x, y)))
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
        hurts = _log_hurts(w)
        tiles = tuple((x + dx, y + dy, w.stand_z(x + dx, y + dy, 0)) for dx in range(-2, 3) for dy in range(-2, 3))
        was, tamer.GROUND_POPS = tamer.GROUND_POPS, pops
        out, moved = io.StringIO(), 0
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.3)
                w._mixture_land(m.serial, tiles, sp)
                for _ in range(10):
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
                w._mixture_ignite(m.serial, tiles, sp)
        finally:
            tamer.GROUND_POPS = was
            store.close()
            simclock.uninstall(patched)
        on = [h for h in hurts if h[1] is w.player and h[2] == "mixture"]
        return moved, min(cheb(w.player.pos, t) for t in tiles), on, out.getvalue()
    moved, d, on, said = scene(tamer.GROUND_POPS)
    check("a step off the puddles ('the embalmer's mixture at (x, y): stepping to'), Logan on none when they catch fire, "
          "no hit on him",
          moved >= 1 and d >= 1 and not on and "the embalmer's mixture at (" in said,
          f"moved {moved} off the puddles by {d} hits {on} {[ln for ln in said.splitlines() if 'mixture' in ln][:2]}")
    moved, d, on, said = scene(blind)
    check("...without the mixture among tamer.GROUND_POPS (before): he stays on a puddle and the fire hits him",
          d == 0 and len(on) == 1, f"moved {moved} off the puddles by {d} hits {on}")


def _unseen_hue():
    """A hue no capture has shown on ground art or a moving effect (tamer.SEEN) and no rule's table names."""
    taken = tamer.SEEN["art"] | tamer.SEEN["fx"] | {row[1] for row in tamer.GROUND_MARKS.values()} \
        | {row[1] for row in tamer.GROUND_POPS.values()}
    return next(h for h in range(2999, 1, -1) if h not in taken)


def test_default_unknown_ground():
    print("== the default for ground that changes under him (playbook P1; tamer.DEFAULT_GROUND): a volley of art in a "
          "hue no capture has shown and no rule names lands round Logan and bursts 2 s later; he steps 2+ off every piece "
          "first. The same for pieces thrown as moving effects. Known art fires nothing ==")
    from agent_link import cheb
    x, y = OSS_L3
    hue = _unseen_hue()

    def puddles(on, known=False):
        # an embalmer's mixture in another art and hue: no row of tamer.GROUND_POPS, no hue of the seen list
        w = ossuary_world(OSS_L3, [{"key": "ossuarian embalmer", "at": [x + 6, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        sp = {**next(s for s in w.sc["specials"]["ossuarian embalmer"] if s["kind"] == "mixture")}
        if not known:
            sp.update(graphic=0x0F00, hue=hue)
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x, y), (x, y)))
        _hold_on(w, m, w.pets()[0])
        m.spec = {**m.spec, "specials": [], "step_s": 1e9}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
        hurts = _log_hurts(w)
        tiles = tuple((x + dx, y + dy, w.stand_z(x + dx, y + dy, 0)) for dx in range(-1, 2) for dy in range(-1, 2))
        was, tamer.DEFAULT_GROUND = tamer.DEFAULT_GROUND, on
        pops, tamer.GROUND_POPS = tamer.GROUND_POPS, tamer.GROUND_POPS if not known else {}
        out, moved = io.StringIO(), 0
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(20):                       # past the look after the arrival (DEFAULT_JUMP_S)
                    clock.advance(0.2)
                    loop.team.stand_off(loop.state())
                w._mixture_land(m.serial, tiles, sp)
                for _ in range(10):
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
                w._mixture_ignite(m.serial, tiles, sp)
        finally:
            tamer.DEFAULT_GROUND, tamer.GROUND_POPS = was, pops
            events = [e for e in store.job_events("hunt") if e["kind"] == "default"]
            store.close()
            simclock.uninstall(patched)
        on_us = [h for h in hurts if h[1] is w.player and h[2] == "mixture"]
        return moved, min(cheb(w.player.pos, t) for t in tiles), on_us, out.getvalue(), loop.totals, events
    moved, d, on_us, said, totals, events = puddles(True)
    check("art 0x0F00+ in an unseen hue on the 9 tiles round him, an awake monster 6 off: 'default (P1): unknown ground "
          "art ...', a step off ('unknown on (x, y): stepping off it'), 2+ from every piece when they burst, no hit, "
          "counted once (default_ground) and in the run's events",
          moved >= 1 and d >= 2 and not on_us and "default (P1): unknown ground art 0x0F0" in said
          and re.search(r"unknown on \(\d+, \d+\): stepping off it", said) and totals.get("default_ground") == 1
          and totals.get("unknown_steps", 0) >= 1 and len(events) == 1 and events[0]["data"].get("hue") == hue,
          f"moved {moved} off the pieces by {d} hits {on_us} totals "
          f"{ {k: v for k, v in totals.items() if 'default' in k or 'unknown' in k} } events {events} "
          f"{[ln for ln in said.splitlines() if 'default' in ln or 'unknown' in ln][:3]}")
    moved, d, on_us, said, totals, _ = puddles(False)
    check("...with tamer.DEFAULT_GROUND off (before): he stays on a piece and its burst hits him",
          d == 0 and len(on_us) == 1 and not totals.get("default_ground"), f"moved {moved} dist {d} hits {on_us}")
    moved, d, on_us, said, totals, _ = puddles(True, known=True)
    check("...the embalmer's own puddles (a hue the captures have shown) with no row in tamer.GROUND_POPS: no default, "
          "he stays (a known mechanic is its rule's, not the default's)",
          d == 0 and not totals.get("default_ground") and "default (P1)" not in said,
          f"moved {moved} dist {d} totals {totals.get('default_ground')}")

    def gore(on):
        # a blightwalker's gore in another hue, 8 pieces: no row of tamer.GROUND_MARKS names it
        w = ossuary_world(OSS_L3, [{"key": "blightwalker", "at": [x + 6, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=((x, y), (x, y)))
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        sp = m.spec["specials"][0]
        m.spec = {**m.spec, "step_s": 1e9, "specials": [{**sp, "first_s": [4.5, 5.0], "telegraph_effect": {
            **sp["telegraph_effect"], "hue": hue, "pieces": 8}}]}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        was, tamer.DEFAULT_GROUND = tamer.DEFAULT_GROUND, on
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(50):                       # 10 s: its volley 4.5-5 s in, the burst 2.1-3.0 s later
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.DEFAULT_GROUND = was
            store.close()
            simclock.uninstall(patched)
        return moved, [len(o.diseases) for o in (w.player, *w.pets())], out.getvalue(), loop.totals
    moved, sick, said, totals = gore(True)
    check("8 pieces of gore thrown in an unseen hue onto the tiles round the pets on his tile: 'default (P1): unknown "
          "moving effects ...', a step off, Logan not blighted, a pet blighted",
          moved >= 1 and sick[0] == 0 and max(sick[1:]) >= 1 and "default (P1): unknown moving effects" in said
          and totals.get("default_ground") == 1,
          f"moved {moved} diseases {sick} {[ln for ln in said.splitlines() if 'default' in ln][:2]}")
    moved, sick, said, totals = gore(False)
    check("...with tamer.DEFAULT_GROUND off (before): he stays and is blighted", sick[0] >= 1,
          f"moved {moved} diseases {sick}")


def test_default_unknown_emote():
    print("== the default for a monster announcing something (playbook P1, P23; tamer.DEFAULT_EMOTE): a wind-up emote "
          "no capture has shown, a burst of radius 3 two seconds later; Logan 2 off it steps out of its reach first. An "
          "emote the captures know, a state and a bare verb fire nothing ==")
    from agent_link import cheb
    x, y = OSS_L3
    text = "*gathers the dark*"
    check("the test's emote is unknown; a special's, a rule's, a seen one, a state, a past participle, a bare verb and "
          "one naming its victim are not",
          tamer.unknown_emote(text) and not any(tamer.unknown_emote(t) for t in (
              "*begins rain of death*", "*prepares execution*", "*takes large swing*", "*looks calmed*", "*gathered*",
              "*shrieks*", "*draws 12s*")) and tamer.unknown_emote("*readies Bob*") == ("*readies <name>*" not in
                                                                                       tamer.SEEN["emotes"]),
          str(sorted(tamer.DEFAULT_EMOTE_WORDS)))

    def scene(on, say=text):
        w = ossuary_world(OSS_L3, [{"key": "ossuarian executioner", "at": [x + 2, y, 0]}], seed=7)
        m = next(m for m in w.mobs.values() if m.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        for p, (px, py) in zip(w.pets(), ((x + 3, y), (x + 3, y + 1))):
            w._place(p, (px, py, w.stand_z(px, py, 0)), d=0)
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        m.spec = {**m.spec, "step_s": 1e9, "specials": [
            {"kind": "burst", "id": "dark", "text": say, "first_s": [1.0, 1.2], "every_s": 30.0, "delay_s": 2.0,
             "radius": 3, "damage_pet": [20, 25], "damage_player": [35, 40]}]}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        hurts = _log_hurts(w)
        was, tamer.DEFAULT_EMOTE = tamer.DEFAULT_EMOTE, on
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(25):                       # 5 s: the emote 1.0-1.2 s in, the burst 2 s later
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.DEFAULT_EMOTE = was
            events = [e for e in store.job_events("hunt") if e["kind"] == "default"]
            store.close()
            simclock.uninstall(patched)
        on_us = [h for h in hurts if h[1] is w.player and h[2] == "burst"]
        on_pet = [h for h in hurts if h[1] is pet and h[2] == "burst"]
        return moved, cheb(w.player.pos, m.pos), on_us, on_pet, out.getvalue(), loop.totals, events
    moved, d, on_us, on_pet, said, totals, events = scene(True)
    check("2 off it at the emote: 'default (P1, P23): the ossuarian executioner ... says *gathers the dark*', a "
          "stand-off out to 4+, the burst on the pet beside it alone, counted (default_emote) and in the run's events",
          moved >= 1 and d >= 4 and not on_us and len(on_pet) == 1
          and "default (P1, P23): the ossuarian executioner" in said and totals.get("default_emote") == 1
          and len(events) == 1 and events[0]["data"].get("emote") == text,
          f"moved {moved} dist {d} on Logan {on_us} on the pet {len(on_pet)} events {events} "
          f"{[ln for ln in said.splitlines() if 'default' in ln][:2]}")
    moved, d, on_us, on_pet, said, totals, _ = scene(False)
    check("...with tamer.DEFAULT_EMOTE off (before): he stands 2 off and the burst hits him",
          moved == 0 and d == 2 and len(on_us) == 1, f"moved {moved} dist {d} on Logan {on_us}")
    moved, d, on_us, on_pet, said, totals, _ = scene(True, say="*shrieks*")
    check("...a bare verb ('*shrieks*') is no wind-up: no default, the burst hits him",
          moved == 0 and len(on_us) == 1 and not totals.get("default_emote"), f"moved {moved} on Logan {on_us}")
    # nothing the simulator's worlds say over a monster is unknown: the default never fires on a modelled mechanic
    import inspect
    from sim import world as simworld
    src = inspect.getsource(simworld)
    said = set(re.findall(r"_overhead\([^,]+, \"(\*[^\"]+\*)\"", src))
    for sc in tamer.aggro.scenarios():
        for sps in (sc.get("specials") or {}).values():
            for sp in sps if isinstance(sps, list) else ():
                for k in ("text", "emote", "cue"):
                    if isinstance(sp, dict) and isinstance(sp.get(k), str) and sp[k].startswith("*"):
                        said.add(sp[k])
                for rider in (sp.values() if isinstance(sp, dict) else ()):
                    if isinstance(rider, dict):
                        said.update(v for v in rider.values() if isinstance(v, str) and v.startswith("*"))
    check("none of the emotes the simulator's worlds make (sim/world.py's own and every scenario special's) is unknown",
          len(said) >= 20 and not [t for t in said if tamer.unknown_emote(t)],
          str(sorted(t for t in said if tamer.unknown_emote(t))))


def test_default_reach():
    print("== the default for a reach that failed (playbook P2; tamer.DEFAULT_REACH): a horned devil's strike reaching 2 "
          "where the scenario and the runner believe 1; the first one hits Logan 2 off, the runner keeps 3 off it from "
          "then on, says so once and writes it to the run's events ==")
    # (made for the deathbringer's rain of death, believed round itself until 2026-12-16; it lands round its target)
    from agent_link import cheb
    x, y = SSC_L1
    strike = "*devil strike*"
    check("the belief: tamer.AREA_R keeps 2 off a horned devil (radius 1), its emote among the specials with a delay",
          tamer.AREA_R.get("horned devil") == 2 and tamer.SPECIAL_EMOTES[strike]["horned devil"] == (0.64, 1),
          str(tamer.SPECIAL_EMOTES.get(strike)))

    def devil_world():
        w = ssc_world(SSC_L1, [{"key": "horned devil", "at": [x + 2, y, 39]}], seed=7)
        return w, next(m for m in w.mobs.values() if m.kind == "monster")

    def scene(on):
        w, m = devil_world()
        loop, clock, store, patched = hurt_loop(w, 100)
        for p, (px, py) in zip(w.pets(), ((x + 3, y), (x + 3, y + 1))):
            w._place(p, (px, py, w.stand_z(px, py, w.player.z)), d=0)
        pet = w.pets()[0]
        _hold_on(w, m, pet)
        sp = m.spec["specials"][0]
        m.spec = {**m.spec, "step_s": 1e9, "specials": [{**sp, "radius": 2, "first_s": [1.0, 1.2], "every_s": 5.0}]}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        w.player.hits = w.player.hits_max = 100000
        hurts = _log_hurts(w)
        was, tamer.DEFAULT_REACH = tamer.DEFAULT_REACH, on
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(100):                      # 20 s: strikes at ~1.8, 6.8, 11.8 and 16.8 s
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.DEFAULT_REACH = was
            events = [e for e in store.job_events("hunt") if e["kind"] == "reach"]
            store.close()
            simclock.uninstall(patched)
        on_us = [h for h in hurts if h[1] is w.player and h[2] == "burst"]
        return moved, cheb(w.player.pos, m.pos), on_us, out.getvalue(), loop, events
    moved, d, on_us, said, loop, events = scene(True)
    lines = [ln for ln in said.splitlines() if "default (P2)" in ln]
    check("2 off it (the keep believed): the first strike hits him, 'default (P2): the horned devil's *devil strike* hit "
          "us 2 off, past its radius 1: radius 2, keeping 3 off it for this run' once, a stand-off out to 3, no later "
          "strike on him, the event in the store, tamer.AREA_R itself untouched",
          len(on_us) == 1 and d >= 3 and moved >= 1 and len(lines) == 1
          and "hit us 2 off, past its radius 1: radius 2, keeping 3 off it for this run" in lines[0]
          and loop.team.area_r["horned devil"] == 3 and tamer.AREA_R["horned devil"] == 2
          and loop.totals.get("default_reach") == 1 and len(events) == 1
          and events[0]["data"].get("type") == "horned devil" and events[0]["data"].get("dist") == 2,
          f"strikes on him {len(on_us)} dist {d} moved {moved} lines {lines} events {events}")
    moved, d, on_us, said, loop, events = scene(False)
    check("...with tamer.DEFAULT_REACH off (before): he stays 2 off and every strike hits him",
          len(on_us) >= 3 and d == 2 and not events, f"strikes on him {len(on_us)} dist {d} moved {moved}")

    # walking away after a hit inside the believed radius must not measure the farther tile he reached later
    w, m = devil_world()
    loop, clock, store, patched = hurt_loop(w, 100)
    w._teleport(w.player, (x + 1, y, w.stand_z(x + 1, y, w.player.z)))    # 1 off (inside radius 1)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.team.update(loop.state())
            t0 = clock.time()
            loop.team.emote_watch(loop.state(), m.serial, strike, clock.monotonic(), t0)
            clock.advance(0.64)
            loop.team.update(loop.state())                             # pos_hist records 1 off at the hit's time
            clock.advance(0.6)
            w._teleport(w.player, (x, y, w.stand_z(x, y, w.player.z)))  # walked a step to 2 off before next update
            loop.team.reach_watch(loop.state(), t0 + 0.64)
        loop.team.reach_watch(loop.state(), t0 + 0.64, 10)   # a 10 bleed tick at 2 off doesn't widen it either
        events = [e for e in store.job_events("hunt") if e["kind"] == "reach"]
        check("walking away after a hit inside radius 1 (or a bleed tick) doesn't widen it to 2",
              not events and loop.team.area_r["horned devil"] == 2,
              f"events {events} area_r {loop.team.area_r['horned devil']}")
    finally:
        store.close()
        simclock.uninstall(patched)


def test_ossuary_execution_step():
    print("== the 18:00 death on the Ossuary's level 2 (sim/fight1800.py): an executioner on Logan beside him winds up "
          "'*prepares execution*'; he steps out of its reach before the hit, every time; seeds 1-3 ==")
    # live 2026-12-13 17:59:50-18:00:05 he stood beside it through two executions (-46, -50) and died to their bleeds
    # (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2"); the replay before: 29 executions on
    # him in 24 seeds
    from sim import fight1800

    def run(step):
        was, tamer.WINDUP_STEP = tamer.WINDUP_STEP, step
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return [fight1800.one(seed) for seed in (1, 2, 3)]
        finally:
            tamer.WINDUP_STEP = was
    rows = run(True)
    check("a wind-up with Logan within 1 in each seed, a step out of its reach for each, no execution on him",
          all(r["windups_beside"] and r["steps_out"] >= r["windups_beside"] and not r["executions"] for r in rows),
          " | ".join(f"seed {r['seed']}: wind-ups beside {r['windups_beside']} steps out {r['steps_out']} "
                     f"executions {r['executions']} low {r['low']}" for r in rows))
    before = run(False)
    check("...with tamer.WINDUP_STEP off he stands beside it and an execution lands on him in each seed",
          all(r["executions"] for r in before),
          " | ".join(f"seed {r['seed']}: executions {r['executions']} low {r['low']}" for r in before))


def test_ossuary_death_brood():
    print("== an apophite spirit's death: 5 spirit asps beside it on its target, gone 5-10 s later; one kill, no asp's ==")
    x, y = OSS_L3
    w = ossuary_world(OSS_L3, [{"key": "apophite spirit", "at": [x + 3, y, 0]}])
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    gb.hits = gb.hits_max = 100000
    m.target, m.threat = gb.serial, {gb.serial: 1e6}
    w.run_until(1.0)
    kills = w.metrics["kills"]
    w.hurt(m, m.hits + 1, gb)
    asps = [o for o in w.mobs.values() if o.alive and o.key == "spirit asp"]
    check("5 spirit asps within a tile of its corpse, on GraveRobber",
          len(asps) == 5 and all(sim_cheb(o.pos, m.pos) <= 1 and o.target == gb.serial for o in asps),
          f"{[(o.pos, o.target) for o in asps]}")
    w.run_until(w.t + 4.9)
    early = sum(1 for o in asps if o.serial in w.mobs)
    w.run_until(w.t + 5.3)
    check("...all still up at 4.9 s, all gone by 10.2 s, the spirit the only kill",
          early == 5 and not any(o.serial in w.mobs for o in asps) and w.metrics["kills"] == kills + 1,
          f"up at 4.9 s {early}, kills {w.metrics['kills'] - kills}")


def test_ossuary_net_and_blight():
    print("== the Ossuary's riders: a huntress's net roots its target and the one beside it 5.1 s from 1.3 s after "
          "'*readies net*', no number; an anubite's exhale blights one of us: 4 disease ticks 5 s apart ==")
    x, y = OSS_L3
    w = ossuary_world(OSS_L3, [{"key": "ossuarian huntress", "at": [x + 3, y, 0]}])
    said = _log_overhead(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    _hold_on(w, m, gb)
    w.run_until(9.0)
    cue = next((t for t, s, text in said if s == m.serial and text == "*readies net*"), None)
    caught = [s for t, s, text in said if text == "*entangled*" and cue is not None and abs(t - cue - 1.3) < 0.06]
    check("its net 1.3 s after the emote: '*entangled*' over GraveRobber (and only who stood within 1 of it), rooted "
          "5.1 s, its hits untouched", cue is not None and gb.serial in caught
          and all(sim_cheb(w.mobs[s].pos, gb.pos) <= 1 for s in caught)
          and abs(gb.rooted_until - (cue + 1.3 + 5.1)) < 0.06 and gb.hits == gb.hits_max,
          f"cue {cue} caught {caught} rooted to {gb.rooted_until}")
    w = ossuary_world(OSS_L3, [{"key": "anubite", "at": [x + 3, y, 0]}])
    hurts, said = _log_hurts(w), _log_overhead(w)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    _hold_on(w, m, gb)
    for o in w.team():
        o.hits = o.hits_max = 100000
    landed, orig = [], w._burst

    def burst(mob, sp, tgt=None, at=None):
        if at is not None:
            landed.append((w.t, at, {o.serial: sim_cheb(o.pos, gb.pos) for o in w.team()}, sim_cheb(m.pos, gb.pos),
                           gb.pos[:2]))
        orig(mob, sp, tgt, at)
    w._burst = burst
    cue = None
    while cue is None and w.t < 12.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, s, text in said if s == m.serial and text == "*exhales*"), None)
    m.spec = {**m.spec, "specials": []}                  # one exhale: its blight's ticks alone
    w.run_until((cue or 0.0) + 23.0)
    ticks = [(t, v) for t, v, k, _ in hurts if k == "disease"]
    land = landed[0] if landed else None
    near = {s for s, d in land[2].items() if d <= 1} if land else set()
    check("its exhale blights GraveRobber, its target, and each of us within 1 of it, 0.05-0.12 s + 0.133 s a tile "
          "after the emote: 4 disease ticks 5 s apart on each, no other number",
          cue is not None and land is not None and land[1] == (land[4],)
          and 0.05 - 0.11 <= land[0] - cue - 0.133 * land[3] <= 0.12 + 0.11 and gb.serial in near
          and {v.serial for _, v in ticks} == near and len(ticks) == 4 * len(near)
          and not [k for _, _, k, _ in hurts if k == "burst"],
          f"cue {cue} landed {land} ticks {[(t, v.name) for t, v in ticks]}")


def test_pets_pass_through():
    print("== our pets walk through each other and us, as live: the phoenix down the Ossuary's one-wide ramp past the "
          "gravebug behind Logan ==")
    w = ossuary_world((5889, 1327), z=-13)
    gb = next(p for p in w.pets() if p.name == "GraveRobber")
    ph = next(p for p in w.pets() if p.name == "AlaFlambe")
    w._teleport(gb, (5889, 1326, -10))
    w._teleport(ph, (5890, 1318, 0))
    for p in (gb, ph):
        p.mode = "follow"
    w.run_until(8.0)
    check("the phoenix within 2 of Logan in 8 s (before 2026-10-28 it waited at the top, 9 off)",
          sim_cheb(ph.pos, w.player.pos) <= 2, f"phoenix {ph.pos} gravebug {gb.pos} us {w.player.pos}")


def test_ossuary_hunt():
    print("== an Ossuary hunt from home: recall outside, in by the entrance and levels 1-2, kills on level 3, out by its "
          "crimson moongate to Totem, home ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        # seed 3 died on level 3 since 2026-10-31's spawns; seed 4 timed out on the leave since 2026-11-02's turn-aware
        # routes and flat step cadence, not a regression: over seeds 1-40 the old code finished 15 (11 deaths, 14 leave
        # timeouts), the new 13 (11 deaths, 16 timeouts). Seed 5 dies since 2026-11-24's 'All Kill' at a monster on a
        # pet (tamer.PET_HIT_KILL): over seeds 1-80 runs with a death 14 off -> 16 on (noise at this size), banked/h
        # 81.0k -> 71.9k (a cost kept for Tidal Tomb level 2, 144 runs phoenix_incubus: 5 -> 3, pet deaths 72 -> 36;
        # docs/SIM.md). Seed 2 finished either way until 2026-11-27's guard (sim/world.py GUARD_ENGAGE_R: the guarding
        # pets wait for a monster to close in): it dies now; seeds 1, 3, 4 and 5 finish. Since 2026-12-13's spaced pet
        # commands (tamer.SAY_GAP_S, the server's speech throttle in the world) seed 1 times out on the leave's fought
        # leg; seeds 1-16 finish 13 (2 deaths, 1 timeout) against main's 11 (3 deaths, 2 timeouts): seed 2 now. Seed 2
        # dies since 2026-12-14's heal potions on the move (main 69780ea: seeds 1-16 finish 12, 2 deaths, 2 timeouts)
        # and with that day's zone work merged in (level 2 fought through, the boxes, every zone open: 15 finish, seed 2
        # the one death, no timeout): seed 3
        r = simrun.run_once(3, [], scenario="ossuary", minutes=10)
    check("done, kills on level 3, the gold banked at home", r["outcome"] == "done" and r["kills"] > 0
          and r["gold_banked"] > 0 and r["hunt_s"] > 120,
          f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']}")


CAV_L3 = (6006, 1140)         # Cavernam: level 3 near its arrival (the hunting level), open to the east


def cavernam_world(start, spawns=(), seed=1, z=20, team="phoenix_incubus", others=False):
    from sim import pets
    sc = load("cavernam")
    pets.select(sc, team)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z]
    if others:
        # Cavernam has no `others` block of its own: the Mausoleum's players, only the test's own (add_other)
        sc["others"] = {**load()["others"], "enabled": True, "arrive_per_h": 0.0, "unseen": {}}
    return World(sc, seed=seed)


def test_cavernam_upscale():
    print("== Cavernam's upscaled creatures (the week's Challenger Dungeon): 1.5 x the wiki's hits, 1.6 x its gold, 1.7 x "
          "its melee where the capture has none; a capture's melee and another dungeon's creatures untouched ==")
    import json
    from sim.scenario import DATA as SIM_DATA
    sc, kb = load("cavernam"), json.load(open(os.path.join(SIM_DATA, "cavernam_kb.json"), encoding="utf-8"))["creatures"]
    d, lem = sc["creatures"]["icy dracolisk"], sc["creatures"]["lemura"]
    lo, hi = kb["icy dracolisk"]["melee_damage"]
    check("an icy dracolisk: 12,000 hits of the wiki's 8,000, gold 1.6 x 0.9-1.15 of its value, melee 0.5 x 1.7 of the "
          "wiki's", d["hits"] == 12000 and d["gold"] == [round(kb["icy dracolisk"]["gold_value"] * 1.6 * 0.9),
                                                          round(kb["icy dracolisk"]["gold_value"] * 1.6 * 1.15)]
          and abs(d["melee"][0] - lo * 0.85) < 1e-9 and abs(d["melee"][1] - hi * 0.85) < 1e-9,
          f"hits {d['hits']} gold {d['gold']} melee {d['melee']}")
    obs = json.load(open(os.path.join(SIM_DATA, "cavernam_observed.json"), encoding="utf-8"))["creatures"]["lemura"]
    check("a lemura's melee is its swings on the pets in the capture, not scaled again",
          lem["source"]["melee"] == "capture" and lem["melee"][2] == obs["swing"]["damage_per_swing"]["median"],
          f"{lem['melee']} {lem['source']}")
    oss = load("ossuary")["creatures"]["anubite"]
    okb = json.load(open(os.path.join(SIM_DATA, "ossuary_kb.json"), encoding="utf-8"))["creatures"]["anubite"]
    check("the Ossuary's anubite keeps the wiki's hits", oss["hits"] == okb["hits"], f"{oss['hits']} vs {okb['hits']}")


def test_week_status():
    print("== load(week=): the week's Challenger dungeon upscales a normal week's scenario, a normal week takes "
          "Cavernam's Challenger upscale off (its capture melee rescaled), a Sanctuary week cuts the gold ==")
    import json
    from sim.scenario import DATA as SIM_DATA, WEEKS
    kb = json.load(open(os.path.join(SIM_DATA, "ossuary_kb.json"), encoding="utf-8"))["creatures"]["anubite"]
    ch = load("ossuary", week="challenger")["creatures"]["anubite"]
    check("an Ossuary anubite in a Challenger week: 1.5 x its wiki hits, 1.6 x its gold",
          ch["hits"] == round(kb["hits"] * 1.5)
          and ch["gold"] == [round(kb["gold_value"] * 1.6 * 0.9), round(kb["gold_value"] * 1.6 * 1.15)],
          f"hits {ch['hits']} gold {ch['gold']}")
    sa = load("ossuary", week="sanctuary")["creatures"]["anubite"]
    check("...in a Sanctuary week: its wiki hits, 0.65 x its gold",
          sa["hits"] == kb["hits"] and sa["gold"] == [round(kb["gold_value"] * 0.65 * 0.9),
                                                      round(kb["gold_value"] * 0.65 * 1.15)],
          f"hits {sa['hits']} gold {sa['gold']}")
    own, normal = load("cavernam"), load("cavernam", week="normal")
    ckb = json.load(open(os.path.join(SIM_DATA, "cavernam_kb.json"), encoding="utf-8"))["creatures"]
    lem0, lem1 = own["creatures"]["lemura"], normal["creatures"]["lemura"]
    check("Cavernam in a normal week: the wiki's hits, its captured (Challenger) melee over 1.7",
          normal["creatures"]["icy dracolisk"]["hits"] == ckb["icy dracolisk"]["hits"]
          and abs(lem1["melee"][2] - lem0["melee"][2] / own["upscale"]["melee_x"]) < 1e-9,
          f"{normal['creatures']['icy dracolisk']['hits']} {lem0['melee']} -> {lem1['melee']}")
    sed0, sed1 = own["creatures"]["icy sedimental"], normal["creatures"]["icy sedimental"]
    sobs = json.load(open(os.path.join(SIM_DATA, "cavernam_observed.json"), encoding="utf-8"))["creatures"]["icy sedimental"]
    check("Cavernam level 4's icy sedimental, measured in a normal week (calibration.weeks): its captured melee as taken "
          "in a normal week, 1.7 x it in the scenario's own Challenger week",
          sobs.get("week") == "normal" and sed1["melee"][2] == sobs["swing"]["damage_per_swing"]["median"]
          and abs(sed0["melee"][2] - sed1["melee"][2] * own["upscale"]["melee_x"]) < 1e-9,
          f"{sed1['melee']} -> {sed0['melee']}")
    h0, h1 = (load("petram", week=wk)["creatures"]["witch harpy"]["ranged"]["damage"] for wk in ("normal", "challenger"))
    check("a Mount Petram witch harpy's spell in a Challenger week: 1.3 x a normal week's (spell_x, its numbers "
          "2026-12-14)", all(abs(b - a * 1.3) < 1e-9 for a, b in zip(h0, h1)), f"{h0} -> {h1}")
    check("Cavernam in a Challenger week is its own scenario",
          load("cavernam", week="challenger")["creatures"]["lemura"]["melee"] == lem0["melee"]
          and load("cavernam", week="challenger")["creatures"]["icy dracolisk"]["hits"] == 12000)
    try:
        load("ossuary", week="paragon")
        check("an unknown week is refused", False)
    except ValueError as e:
        check("an unknown week is refused", "paragon" in str(e) and all(w in str(e) for w in WEEKS), str(e))


def test_calibrate_tag_boxes():
    print("== calibrate's region per capture (calibration.tag_boxes): Cavernam's normal-week capture counts on level 4 "
          "only, the Challenger-week one on every level ==")
    from sim import calibrate
    calibrate.configure("cavernam")
    check("level 3 (6000, 1000): in the region for 20261031_170158, not for 20261216_203857",
          calibrate.in_region(6000, 1000, 0, "20261031_170158")
          and not calibrate.in_region(6000, 1000, 0, "20261216_203857"))
    check("level 4 (5350, 3177): in the region for 20261216_203857",
          calibrate.in_region(5350, 3177, 0, "20261216_203857"))


def test_cavernam_silica_shards():
    print("== a silicite's Silica Shards: its cast (action 12), then 3 crashes 1.0 s apart from 1.52 s, each on whoever "
          "stands within 2 of its target, a 5-tick bleed stack on each victim per crash; one 3 off spared ==")
    x, y = CAV_L3
    w = cavernam_world(CAV_L3, [{"key": "silicite", "at": [x + 4, y, 20]}])
    hurts = _log_hurts(w)
    sent, orig = [], w.send

    def send(*pkts):
        sent.extend((w.t, p) for p in pkts)
        orig(*pkts)
    w.send = send
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}                   # it stood still live while it cast
    for p, at in ((ala, (x + 3, y)), (bus, (x + 3, y + 3))):
        p.mode = "stay"
        w._teleport(p, (*at, 20))
        p.hits = p.hits_max = 100000
    w._teleport(w.player, (x + 1, y, 20))               # Logan 2 from AlaFlambe, Bussin 3
    w.player.hits = w.player.hits_max = 100000
    cue = None
    while cue is None and w.t < 6.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                    and int.from_bytes(p[5:7], "big") == 12), None)
    m.spec = {**m.spec, "specials": []}                  # one cast: its crashes and their bleeds alone
    w.run_until((cue or 0.0) + 20.0)
    crashes = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    times = sorted({round(t, 1) for t, _ in crashes})
    check("3 crashes 1.0 s apart from 1.52 s after the cast, each on AlaFlambe and Logan, none on Bussin 3 off",
          cue is not None and len(times) == 3 and all(abs(t - (cue + 1.52 + i)) < 0.11 for i, t in enumerate(times))
          and all({v.serial for t, v in crashes if round(t, 1) == c} == {ala.serial, w.player.serial} for c in times),
          f"cue {cue} crashes {[(round(t, 2), v.name) for t, v in crashes]}")
    bleeds = collections.Counter(v.name for _, v, k, _ in hurts if k == "bleed")
    check("...and 5 bleed ticks per crash on each of them (15), none on Bussin",
          bleeds == {"AlaFlambe": 15, w.player.name: 15}, str(dict(bleeds)))


def test_cavernam_winter_seeds():
    print("== Cavernam: a winterweed's '*plants winter seeds*' on the pets' tile: a 5-tick bleed (1.04 s, then every 3 s) "
          "on each of ours on that tile, following them off it, none 1 off; the runner keeps Logan off the pets' tile "
          "while an awake winterweed has them in reach (tamer.TARGET_TILE), spared ==")
    # live 2026-12-17 16:30:58-16:31:15 (hunt-20261217-140603-d0ce, capture 20261217_130323): the winterweed on (5976,
    # 1103) fought the pets on (5972, 1106); Logan stepped onto their tile ("to see the bard target", 16:30:58.38), the
    # emote at 16:30:59.21, five ticks on him from 16:31:03.38 (-11, -13, -13, -13, -13) while he walked 14 off, 9 on
    # each pet. Over two captures 114 of 116 of ours on the tile bled, Logan 0 of 46 1 off it (docs/SIM.md "Cavernam:
    # the winterweed's winter seeds (nightly 2026-12-18)")
    from agent_link import cheb
    from sim import link as simlink
    pets, weed = (5972, 1106), (5976, 1103)
    sp = next(s for s in load("cavernam")["specials"]["winterweed"] if s["id"] == "winter seeds")
    lag = (0.05, 0.09, 0.19, 0.33, 0.37, 0.45, 0.73, 0.81, 0.86, 0.98, 1.09, 1.14, 1.2, 1.26, 1.31, 1.34, 1.37, 1.37,
           1.37, 1.41, 1.47, 1.52, 1.56, 1.61, 1.62, 1.62, 1.74, 1.76, 1.78, 1.91, 1.93, 1.94)   # the runner's live lag
    emote_lag = (0.45, 0.47, 0.48, 0.5, 0.6, 0.62, 0.64, 0.66, 0.72, 0.82)

    w = cavernam_world(pets, [{"key": "winterweed", "at": [*weed, 20]}])
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}
    for p, at in ((ala, pets), (bus, (pets[0] + 1, pets[1]))):
        p.mode, p.next_step, p.rooted_until = "stay", 1e9, 1e9
        w._teleport(p, (*at, w.player.z))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    w._warm(m, True)
    m.cd[sp["id"]] = w.t + 1.0
    for _ in range(50):                                  # till it sows (its next one every_s on)
        if m.cd[sp["id"]] > w.t + 5.0:
            break
        w.run_until(w.t + 0.1)
    cue = w.t
    m.spec = {**m.spec, "specials": []}                  # its one sowing alone
    w.run_until(cue + 1.2)
    w._teleport(w.player, (pets[0] - 3, pets[1], w.player.z))   # Logan walks 3 off after the bleed: it follows him
    w.run_until(cue + 20.0)
    ticks = collections.defaultdict(list)
    for t, v, k, _ in hurts:
        if k == "bleed":
            ticks[v.name].append(round(t, 2))
    lg = ticks.get(w.player.name, [])
    check("5 ticks 3.0 s apart on AlaFlambe (the tile) and on Logan (on it at the emote, 3 off after), the first ~4 s "
          "after the emote; none on Bussin 1 off",
          len(lg) == 5 and len(ticks.get("AlaFlambe", [])) == 5 and not ticks.get("Bussin")
          and 3.9 <= lg[0] - cue <= 4.35 and all(abs(b - a - 3.0) < 0.06 for a, b in zip(lg, lg[1:])),
          f"cue {cue:.2f} {dict(ticks)}")

    def scene(on):
        w = cavernam_world(pets, [{"key": "winterweed", "at": [*weed, 20]}], seed=7)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100000, pets_at=(pets, pets))
        _hold_on(w, m, w.pets()[0])
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        w._warm(m, True)
        for p in w.pets():
            p.mode, p.next_step = "stay", 1e9
            p.hits = p.hits_max = 100000
        w.player.hits = w.player.hits_max = 100000
        hurts = _log_hurts(w)
        was = tamer.TARGET_TILE, simlink.ANIM_LAG_S, simlink.WAR_LAG_S, simlink.EMOTE_LAG_S
        simlink.ANIM_LAG_S = simlink.WAR_LAG_S = lag
        simlink.EMOTE_LAG_S = emote_lag
        if not on:
            tamer.TARGET_TILE = {k: v for k, v in was[0].items() if k != "winterweed"}
        moved, out = 0, io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(60):                       # 12 s: its first sowing 0-3 s after its war flag
                    clock.advance(0.2)
                    moved += bool(loop.team.stand_off(loop.state()))
        finally:
            tamer.TARGET_TILE, simlink.ANIM_LAG_S, simlink.WAR_LAG_S, simlink.EMOTE_LAG_S = was
            store.close()
            simclock.uninstall(patched)
        bled = [h for h in hurts if h[1] is w.player and h[2] == "bleed"]
        return moved, len(bled), cheb(w.player.pos, pets), out.getvalue()
    moved, bled, d, said = scene(True)
    check("on the pets' tile with the winterweed awake 4 off: 'area hit on its target' said, a stand-off walk off "
          "their tile, no tick on Logan",
          tamer.TARGET_TILE.get("winterweed") == 10 and moved >= 1 and d >= 1 and bled == 0
          and "the awake winterweed" in said, f"moved {moved} dist {d} ticks {bled} {said.splitlines()[:3]}")
    moved, bled, d, _ = scene(False)
    check("...without the winterweed in tamer.TARGET_TILE (before): he stays on their tile and bleeds",
          moved == 0 and d == 0 and bled >= 1, f"moved {moved} dist {d} ticks {bled}")


def test_cavernam_crag_spells():
    print("== Cavernam: a crag daemon's spells: its animation 12, 2.7 s later a bolt on the pet it fights 12 off and on "
          "each of ours within 4 of that pet (Logan 2 off it, 14 off the daemon), none on one 6 off; the runner takes "
          "its shot's reach for 15 ==")
    # live 2026-12-17 17:21:52.36 (hunt-20261217-170930-113f finding 3, capture 20261217_130323): the daemon on (6005,
    # 915) after two animations 12 (49.63, 51.21), lightning on AlaFlambe (6006, 928), Bussin (6007, 926) and Logan
    # (6006, 928) 13 off it, -15, -23, -25 0.26 s later; 23 shots at us in two captures, Logan hit 12-15 off it, the
    # victims those within ~4 of its target (docs/SIM.md "Cavernam: the crag daemon's spells (nightly 2026-12-18)")
    import aggro
    x, y = CAV_L3
    w = cavernam_world(CAV_L3, [{"key": "crag daemon", "at": [x, y - 14, 20]}])     # a flat run north of it
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    for p, at in ((ala, (x, y - 2)), (bus, (x, y - 8))):
        p.mode, p.next_step, p.rooted_until = "stay", 1e9, 1e9
        w._teleport(p, (*at, w.player.z))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "melee": None, "specials": [], "step_s": 1e9,
              "ranged": {**m.spec["ranged"], "land_p": 1.0, "at_player_p": 0.0}}   # every cast at us, at its target
    m.next_step = 1e9
    w._warm(m, True)
    m.target, m.threat = ala.serial, {ala.serial: 1e6}
    w.run_until(w.t + 12.0)
    on = collections.Counter(v.name for _, v, k, _ in hurts if k == "spell")
    check("its range 15 and its area 4 round its target: casts on AlaFlambe 12 off it and on Logan 2 off her (14 off "
          "it), none on Bussin 6 off her; aggro.shot_reach 15",
          on.get("AlaFlambe", 0) >= 2 and on.get(w.player.name, 0) == on.get("AlaFlambe") and not on.get("Bussin")
          and aggro.shot_reach("crag daemon", tamer.CASTER_R) == 15, f"{dict(on)} reach "
          f"{aggro.shot_reach('crag daemon', tamer.CASTER_R)}")


def test_cavernam_hornbeast_blast():
    print("== Cavernam: a frigid hornbeast's frost blast: '*growls*' and its animation 6, the throw onto its target's tile "
          "0.51 s later, the landing 0.063 s a tile after on each of ours within 1 of that tile; a target walking off "
          "after the throw spared ==")
    # live 2026-12-17 13:26:08.11 (capture 20261217_130323, hunt-20261217-131528-d3a1): the hornbeast at (5983, 766) on
    # Logan at (5984, 766), the pets on (5985, 766): '*growls*', the throw onto Logan's tile at 0.51 s, at 0.58 s -19 on
    # him and -16 on each pet. Of ours within 1 of the tile 12 of 12 hit, at 2-5 0 of 22 (cavernam.json's note)

    def growl(logan, ala, bus, walk_to=None):
        w = cavernam_world(logan, [{"key": "frigid hornbeast", "at": [5983, 766, 1]}], z=0)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        hurts, says = _log_hurts(w), _log_overhead(w)
        _hold_on(w, m, w.player)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        for p, at in zip(sorted(w.pets(), key=lambda p: p.name), (ala, bus)):
            p.mode = "stay"
            w._teleport(p, (*at, 0))
            p.hits = p.hits_max = 100000
            p.rooted_until = 1e9
        w.player.rooted_until = 1e9
        m.cd["frost blast"] = w.t + 0.5
        cue = None
        while cue is None and w.t < 4.0:
            w.run_until(w.t + 0.1)
            cue = next((t for t, s, text in says if s == m.serial and text == "*growls*"), None)
        m.spec = {**m.spec, "specials": []}               # one blast
        if walk_to is not None:
            w.run_until(cue + 0.6)                        # after its throw (0.51 s), before the landing
            w._teleport(w.player, (*walk_to, 0))
        w.run_until(cue + 3.0)
        return cue, [(round(t - cue, 2), v.name) for t, v, k, _ in hurts if k == "burst"], w

    cue, hits, w = growl((5984, 766), (5985, 766), (5986, 766))
    check("the live layout: one landing ~0.57 s after the growl on Logan and AlaFlambe (1 off him), not Bussin 2 off",
          cue is not None and sorted(n for _, n in hits) == sorted([w.player.name, "AlaFlambe"])
          and all(0.5 <= t <= 0.65 for t, _ in hits), f"cue {cue} hits {hits}")
    cue, hits, w = growl((5988, 766), (5990, 768), (5991, 768))
    check("Logan its target 5 off, standing: hit ~0.83 s after the growl", cue is not None
          and [n for _, n in hits] == [w.player.name] and 0.75 <= hits[0][0] <= 0.9, f"cue {cue} hits {hits}")
    cue, hits, w = growl((5988, 766), (5990, 768), (5991, 768), walk_to=(5990, 766))
    check("...walked 2 off his tile after the throw: spared (the tile stays where it was thrown)",
          cue is not None and not hits, f"cue {cue} hits {hits}")


def test_cavernam_hornbeast_lead():
    print("== Cavernam level 2 (live 2026-12-17 13:26:05-08): the walk to the teleporter (5979, 765) by an idle frigid "
          "hornbeast 4 tiles from it: the pets lead, Logan 2+ off them till its first blast is past; it wakes on a pet, "
          "neither its blast nor a swing on Logan, through, seeds 1-8 ==")
    # live (hunt-20261217-131528-d3a1, capture 20261217_130323, run review finding 3): Logan at (5993, 766), the pets 1
    # behind on (5994, 766), the hornbeast idle at (5983, 766) 10 off, in view; the walk went on in front of the pets,
    # "shove into (5983, 766) denied (stamina 24/25)", a potion; it woke on him at 13:26:07.54 (-19), '*growls*' at
    # 08.11 and its frost blast on his tile at 08.69 (-19, the pets -16 each). Before (loop_hunt.LEAD_TELE off, the
    # walk in's legs without the pets first): it woke on Logan in 9 of 12 seeds, its blast on him in 3
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun

    def walk(seed, lead):
        w = cavernam_world((5993, 766), [{"key": "frigid hornbeast", "at": [5983, 766, 1]}], seed=seed, z=0)
        for p in w.pets():
            w._teleport(p, (5994, 766, 0))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        link, clock = link_for(w)
        db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
        args = loop_hunt.arg_parser().parse_args(
            simrun.runner_args(w.sc, ["--vet-range", "5", "--heal-in-place"], 10, at_hunt=True)
            + ["--memory", db, "--seed", str(seed), "--human", "off"])
        patched = simclock.install(clock)
        store = memory.Memory(db)
        hurts, first, tick0 = _log_hurts(w), [], clock.on_advance

        def tick(now):
            tick0(now)
            if m.target is not None and not first:
                first.append(m.target == w.player.serial)
        clock.on_advance = tick
        was, loop_hunt.LEAD_TELE = loop_hunt.LEAD_TELE, lead
        err = None
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                loop.team.setup(loop.state())
                try:
                    loop.walk_in_legs([(5979, 765)])
                except Exception as e:  # noqa: BLE001
                    err = e
        finally:
            loop_hunt.LEAD_TELE = was
            store.close()
            simclock.uninstall(patched)
        on_us = [k for _, v, k, _ in hurts if v is w.player]
        return bool(first and first[0]), "burst" in on_us, len(on_us), err is None and w.player.y > 1000

    before = [walk(s, False) for s in range(1, 9)]
    check("before (LEAD_TELE off): it woke on Logan in most seeds, its blast on him in some",
          sum(r[0] for r in before) >= 5 and sum(r[1] for r in before) >= 2, str(before))
    after = [walk(s, True) for s in range(1, 9)]
    check("now: it woke on a pet in each, no blast and no hit on Logan, through in each",
          not any(r[0] or r[1] or r[2] for r in after) and all(r[3] for r in after), str(after))


def test_cavernam_shards_keep():
    print("== Cavernam: a silicite casting its Silica Shards at the pets 12 off: the runner keeps Logan 3+ off them, "
          "its three crashes and bleeds on the pets alone ==")
    # live 2026-12-16 22:47:15.87 (capture 20261216_203857): the silicite at (6000, 1062), the pets on (6007, 1071), Logan
    # 1 off them on (6008, 1072): three crashes on each of the three (-16, -11, -17 on him); at 3-4 off them 12 of 12
    # crashes spared him. Every simulator death on level 3 (2026-12-16, 6 and 3 of 96) was these shards
    pets = (6007, 1071)
    w = cavernam_world((6008, 1072), [{"key": "silicite", "at": [6000, 1062, 3]}], z=5)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = 1e9
    for p in w.pets():
        p.mode = "stay"
        p.hits = p.hits_max = 100000
        p.rooted_until = 1e9                              # they fight from their tile, as live
    w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=(pets, pets))
    hurts = _log_hurts(w)
    m.cd["shards"] = w.t + 3.0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 25 and w.player.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    on_pets = [t for t, v, k, _ in hurts if k == "burst" and v is not w.player]
    on_us = [(t, k) for t, v, k, _ in hurts if k in ("burst", "bleed") and v is w.player]
    check("in 25 s its shards crashed on the pets, neither a crash nor a bleed on Logan; he ends 3+ off them",
          len(on_pets) >= 6 and not on_us and min(sim_cheb(w.player.pos, p.pos) for p in w.pets()) >= 3,
          f"pets {on_pets[:6]} Logan {on_us[:6]} ends {w.player.pos}, "
          f"{min(sim_cheb(w.player.pos, p.pos) for p in w.pets())} off the pets")


def test_cavernam_shards_on_logan():
    print("== Cavernam: a silicite casting its Silica Shards at Logan himself, 6 off it and 3 off the pets: its crashes "
          "land round the tile he stood on at its first frame; the runner steps him 3+ off that tile, spared ==")
    # live 2026-12-17 14:11:51.22 (hunt-20261217-140603-d0ce, capture 20261217_130323): the silicite at (6013, 1024) on
    # Logan at (6007, 1029), the pets on (6004, 1031) 3 off him; he stood still, three crashes (-19, -20, -16) and the
    # bleed. Its target was Logan 8 times in three captures; its crashes stay on the tile its target stood on at the cue
    # (573 of 576 of ours hit at a crash if and only if within 2 of it)

    def cast(cue_tile):
        pets = (6004, 1031)
        w = cavernam_world((6007, 1029), [{"key": "silicite", "at": [6013, 1024, 10]}], z=21)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        _hold_on(w, m, w.player)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        for p in w.pets():
            p.mode = "stay"
            p.hits = p.hits_max = 100000
            p.rooted_until = 1e9
        w._warm(m, True)
        loop, clock, store, patched = hurt_loop(w, w.player.hits_max, pets_at=(pets, pets))   # _hold_on's 100000
        hurts = _log_hurts(w)
        m.cd["shards"] = w.t + 3.0
        was = tamer.CUE_TILE, tamer.DEFAULT_P24
        tamer.CUE_TILE = tamer.DEFAULT_P24 = cue_tile      # before: neither the cue's step nor the default's after a crash
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                t0 = tamer.time.monotonic()
                while tamer.time.monotonic() - t0 < 8 and w.player.alive:
                    loop.tick()
        finally:
            tamer.CUE_TILE, tamer.DEFAULT_P24 = was
            store.close()
            simclock.uninstall(patched)
        return [round(t, 1) for t, v, k, _ in hurts if k == "burst" and v is w.player], w.player.pos

    before, at = cast(False)
    check("before (the pets' tiles kept as they stand, tamer.CUE_TILE and DEFAULT_P24 off): he stands 3 off them, three "
          "crashes on him",
          len(before) == 3, f"crashes on Logan at {before}, ends {at}")
    after, at = cast(True)
    check("now: off the tile he stood on at its first frame, no crash on him",
          not after and sim_cheb(at, (6007, 1029)) >= 3, f"crashes on Logan at {after}, ends {at}")


def test_cavernam_shards_p24():
    print("== Cavernam: the silicite's first crash on Logan's own tile with its art there, its cue unread: the default "
          "(P24) steps him off that tile before anything else, the third crash spared ==")
    # live 2026-12-17 17:12:47.60 (hunt-20261217-170930-113f, run review finding 1 (b)): the first crash on (6005, 1030)
    # with its art 0x6DFF there, -17; he stood on it 8.6 s through a potion, a Discordance and the vet supplies, two more
    # crashes and 14 bleed ticks. Here tamer.CUE_TILE off: the cue's own step (17feea3) doesn't come. The second crash
    # comes 1.0 s after the first, mid-walk (the first step ~0.5 s after the number, 2 off at the second): only the third
    # is out of reach of a step taken at the first

    def cast(p24):
        pets = (6004, 1031)
        w = cavernam_world((6007, 1029), [{"key": "silicite", "at": [6013, 1024, 10]}], z=21)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        _hold_on(w, m, w.player)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        for p in w.pets():
            p.mode = "stay"
            p.hits = p.hits_max = 100000
            p.rooted_until = 1e9
        w._warm(m, True)
        loop, clock, store, patched = hurt_loop(w, w.player.hits_max, pets_at=(pets, pets))
        hurts = _log_hurts(w)
        m.cd["shards"] = w.t + 3.0
        was = tamer.CUE_TILE, tamer.DEFAULT_P24
        tamer.CUE_TILE, tamer.DEFAULT_P24 = False, p24
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                t0 = tamer.time.monotonic()
                while tamer.time.monotonic() - t0 < 8 and w.player.alive:
                    loop.tick()
        finally:
            tamer.CUE_TILE, tamer.DEFAULT_P24 = was
            store.close()
            simclock.uninstall(patched)
        said = [ln for ln in out.getvalue().splitlines() if "default (P24)" in ln]
        return [round(t, 1) for t, v, k, _ in hurts if k == "burst" and v is w.player], w.player.pos, said, \
            loop.totals.get("default_p24")

    before, at, said, n = cast(False)
    check("before (tamer.DEFAULT_P24 off): three crashes on him where he stands", len(before) == 3 and not said,
          f"crashes on Logan at {before}, ends {at}")
    after, at, said, n = cast(True)
    check("now: 'default (P24)' at the first crash (counted once), 3+ off that tile before the third, spared",
          len(after) == 2 and len(said) == 1 and n == 1 and sim_cheb(at, (6007, 1029)) >= 3,
          f"crashes on Logan at {after}, ends {at}, {n} counted: {said}")


def _cav_shards_on_logan(logan, caster, pets, awake_s, lag, off=(), bard_gaps=None):
    """A live cast of the silicite's shards on Logan rebuilt from capture 20261217_130323 (the nightly 2026-12-18
    replay): Logan, the pets (rooted) and the silicite (held on Logan, still) on their (x, y, z), its war flag
    `awake_s` before its first frame as live, the --crawl runner from the war flag, one live lag draw `lag` for its
    animations and war flag (sim.link.ANIM_LAG_S, WAR_LAG_S), the tamer switches in `off` off. `bard_gaps`: the live
    hotkey waits {kind: s} and a Discordance at it sent 0.02 s after its first frame (its cue unread then), as live
    19:13:39.72. -> (seconds after its first frame of each crash on Logan, his tile at the end)."""
    import crawl
    from sim import link as simlink
    w = cavernam_world(logan[:2], [{"key": "silicite", "at": list(caster)}], z=logan[2])
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    hits = w.player.hits_max
    _hold_on(w, m, w.player)
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = 1e9
    for p in w.pets():
        p.mode = "stay"
        p.hits = p.hits_max = 100000
        p.rooted_until = 1e9
    w.player.hits = w.player.hits_max = hits
    was = {k: getattr(tamer, k) for k in off}, simlink.ANIM_LAG_S, simlink.WAR_LAG_S
    for k in off:
        setattr(tamer, k, False)
    simlink.ANIM_LAG_S = simlink.WAR_LAG_S = (lag,)
    try:
        loop, clock, store, patched = hurt_loop(w, hits)          # the team's setup wants the pets within 3
        for p in w.pets():
            w._teleport(p, pets)
        hurts = _log_hurts(w)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
                c.setup(loop.state())
                c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], caster[:2]))
                w._warm(m, True)
                cue = w.t + awake_s
                m.cd["shards"] = cue
                if bard_gaps is not None:
                    loop.human.wait = lambda kind: tamer.time.sleep(bard_gaps.get(kind, 0.0))
                    tamer.time.sleep(cue + 0.02 - bard_gaps.get("hotkey", 0.0) - w.t)    # the clock drives the world
                    loop.team.use(tamer.SKILL_DISCORD, m.serial)
                t0 = tamer.time.monotonic()
                while w.t < cue + 4.0 and tamer.time.monotonic() - t0 < 10 and w.player.alive:
                    loop.tick()
        finally:
            store.close()
            simclock.uninstall(patched)
    finally:
        for k, v in was[0].items():
            setattr(tamer, k, v)
        simlink.ANIM_LAG_S, simlink.WAR_LAG_S = was[1], was[2]
    return [round(t - cue, 1) for t, v, k, _ in hurts if k == "burst" and v is w.player], w.player.pos


def test_cavernam_shards_cue_then():
    print("== Cavernam: the silicite's shards cast at Logan mid-walk, its first frame read 0.86 s late: the tiles held "
          "are where he stood when it came (tamer.CUE_TILE_THEN), not where the walk has taken him; no crash on him ==")
    # live 2026-12-17 13:36:17.98 (hunt-20261217-131528-d3a1, capture 20261217_130323): the silicite at (5990, 1030),
    # its war flag 0.85 s before its first frame, Logan walking on (5982, 1036), the pets on (5984, 1037); the shards'
    # art on (5983, 1037), the tile he had just left, three crashes on him (-17, -19, -18). The runner reads an animation
    # 0.05-1.94 s late (sim.link.ANIM_LAG_S; here one draw, 0.86, and the same for its war flag): read late, the cue's
    # tiles were the ones its stand-off had walked him onto since, and the next stand-off took him 3 off those, 2 off
    # the tile the crashes fell round
    at = ((5982, 1036, 8), (5990, 1030, 5), (5984, 1037, 8), 0.85, 0.86)
    before, end = _cav_shards_on_logan(*at, off=("CUE_TILE_THEN",))
    check("before (tamer.CUE_TILE_THEN off): the tiles as read, three crashes on him", len(before) == 3,
          f"crashes on Logan at {before}, ends {end}")
    after, end = _cav_shards_on_logan(*at)
    check("now: the tiles of his walk up to its first frame held, no crash on him", not after,
          f"crashes on Logan at {after}, ends {end}")


def test_cavernam_shards_cue_wait():
    print("== Cavernam: the silicite's shards on Logan, the stand-off 3 off the tile he stood on: no patrol step back "
          "within 2 of it while its crashes fall (tamer.CUE_WAIT); the first crash only ==")
    # live 2026-12-17 15:30:46.07 (hunt-20261217-140603-d0ce, capture 20261217_130323): the silicite at (6025, 1039) on
    # Logan at (6019, 1039), the pets on (6016, 1041), its war flag 3.41 s before its first frame; three crashes on him
    # (-18, -19, -12). Rebuilt with a lag draw of 0.05: the stand-off took him 3 off his tile after the first crash
    # (a Song of Discordance in hand at the cue), then the crawl's patrol toward the silicite stepped back within 2 and
    # the stand-off out again, every 0.8 s: the second and third crashes on him at the patrol's end tile
    at = ((6019, 1039, 42), (6025, 1039, 19), (6016, 1041, 43), 3.41, 0.05)
    before, end = _cav_shards_on_logan(*at, off=("CUE_WAIT",))
    check("before (tamer.CUE_WAIT off): the patrol back in, three crashes on him", len(before) == 3,
          f"crashes on Logan at {before}, ends {end}")
    after, end = _cav_shards_on_logan(*at)
    check("now: no walk within 3 of the tiles it holds till its crashes are past; the first crash only",
          len(after) <= 1 and all(t < 2.0 for t in after), f"crashes on Logan at {after}, ends {end}")


def test_cavernam_shards_bard_cursor():
    print("== Cavernam: the silicite's shards on Logan with a Discordance's cursor up: the cursor not answered once its "
          "cue is read (tamer.BARD_LANDING), the stand-off's step at once; no crash on him ==")
    # live 2026-12-17 19:13:39.700 (hunt-20261217-184831-d91d, capture 20261217_130323): the silicite at (5991, 1031) on
    # Logan at (5997, 1037), the pets on (5999, 1040); its first frame at 39.700, his Discordance (0x12) at 39.721, its
    # cue read ("winds up ... ours among them" at :39), the cursor up at 39.805 and answered at 40.299 all the same, the
    # answer at 40.343, his first step at 41.109; the first crash at 41.246 on his tile (-14, the bleed). Here the cue
    # read 0.25 s late, the live gaps: 0.49 s from the cursor to its answer (hotkey_aim), 0.75 s each hotkey wait
    at = ((5997, 1037, 30), (5991, 1031, 7), (5999, 1040, 31), 2.14, 0.25)
    gaps = {"hotkey": 0.75, "hotkey_aim": 0.49}
    before, end = _cav_shards_on_logan(*at, off=("BARD_LANDING",), bard_gaps=gaps)
    check("before (tamer.BARD_LANDING off): the cursor answered, the step after the answer's wait, the first crash on "
          "him", len(before) >= 1 and before[0] < 2.0, f"crashes on Logan at {before}, ends {end}")
    after, end = _cav_shards_on_logan(*at, bard_gaps=gaps)
    check("now: the cursor cancelled at the cue, no crash on him", not after, f"crashes on Logan at {after}, ends {end}")


def test_cavernam_standoff_awake():
    print("== Cavernam: the stand-off off the pets from a silicite just gone to war mode, no pet on it: it ends no nearer "
          "it than the nearest pet ==")
    # live 2026-12-17 17:12:43 (hunt-20261217-170930-113f, run review finding 1 (c)): the silicite 0x000702BD at
    # (6015, 1022) in war mode with no pet near it, the pets on (6007, 1033), Logan 1 off them on (6007, 1032); "stand-off
    # to (6005, 1030): 2 step(s), seen by 0 idle before a pet" left him 10 off it, the pets 11. It cast at him: -168

    def standoff(awake):
        pets = (6007, 1033)
        w = cavernam_world((6007, 1032), [{"key": "silicite", "at": [6015, 1022, 10]}], z=21)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        _hold_on(w, m, ala)                  # in war mode on a pet 11 off, not coming: none of ours fights it yet
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        m.cd["shards"] = 1e9
        for p in w.pets():
            p.mode = "stay"
            p.hits = p.hits_max = 100000
            p.rooted_until = 1e9
        w._warm(m, True)
        loop, clock, store, patched = hurt_loop(w, 100, pets_at=(pets, pets))
        was = aggro.AWAKE_FIRST
        aggro.AWAKE_FIRST = awake
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                t0 = tamer.time.monotonic()
                while tamer.time.monotonic() - t0 < 4 and w.player.alive:
                    loop.tick()
        finally:
            aggro.AWAKE_FIRST = was
            store.close()
            simclock.uninstall(patched)
        said = next((ln for ln in out.getvalue().splitlines() if "stand-off to" in ln), None)
        return sim_cheb(w.player.pos, m.pos), min(sim_cheb(p.pos, m.pos) for p in w.pets()), w.player.pos, said

    import aggro
    us, pet, at, said = standoff(False)
    check("before (aggro.AWAKE_FIRST off): the stand-off ends nearer the awake silicite than the pets",
          said is not None and us < pet, f"Logan {us} off it at {at}, the nearest pet {pet}: {said}")
    us, pet, at, said = standoff(True)
    check("now: 3+ off the pets and no nearer it than the nearest pet, the log naming it",
          said is not None and us >= pet and "the pets nearer than us to the awake silicite" in said
          and sim_cheb(at, (6007, 1033)) >= 3, f"Logan {us} off it at {at}, the nearest pet {pet}: {said}")


WYRM_L3 = (5937, 1032)        # Cavernam level 3, live 2026-12-16 21:07:24: the white wyrm breathed SW from here
WYRM_PETS = (5932, 1037)      # ...at the pets 5 off it, Logan beside them on (5931, 1038), 6 down its cone: -38


def _wyrm_world(logan, wyrm=WYRM_L3, pets=WYRM_PETS):
    """Cavernam level 3 as live 21:07:24 (hunt-20261216-210157-0554): a white wyrm at `wyrm` in war mode on AlaFlambe
    for good (no melee, it stands still), both pets on `pets` on stay, Logan on `logan`, everyone tough; no breath until
    a test sets its cd; the pets fight from their tile (rooted, as live: both cast at it from 5 off)."""
    w = cavernam_world(logan, [{"key": "white wyrm", "at": [*wyrm, 20]}])
    m = next(o for o in w.mobs.values() if o.key == "white wyrm")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = m.cd["spray"] = 1e9
    for p in w.pets():
        p.mode = "stay"
        w._teleport(p, (*pets, 20))
        p.hits = p.hits_max = 100000
        p.rooted_until = 1e9
    w._teleport(w.player, (*logan, 20))
    w.player.hits = w.player.hits_max = 100000
    w._warm(m, True)
    w._face(m, ala)
    return w, m


def test_cavernam_wyrm_breath():
    print("== Cavernam: a white wyrm's chill breath (action 4, 1.33 s later rings 0.05 s apart down its 90-degree cone, "
          "6 tiles, at what it fights): live 21:07:24 the pets 5 and Logan 6 down it hit, one 7 off or behind it not ==")
    # live (capture 20261216_203857, cavernam.json `specials`): 11 breaths, ring 1 at 1.31-1.36 s, ring 6 at 1.57-1.62
    # s; of ours in the cone every one hit (Logan 6 of 6, the pets 14 of 14), outside none (Logan 0 of 4 at 7)
    x, y = WYRM_L3

    def breathe(logan):
        w, m = _wyrm_world(logan)
        hurts = _log_hurts(w)
        sent, orig = [], w.send

        def send(*pkts):
            sent.extend((w.t, p) for p in pkts)
            orig(*pkts)
        w.send = send
        m.cd["spray"] = w.t + 0.5
        cue = None
        while cue is None and w.t < 3.0:
            w.run_until(w.t + 0.1)
            cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                        and int.from_bytes(p[5:7], "big") == 4), None)
        m.cd["spray"] = 1e9                                  # one breath
        w.run_until(w.t + 3.0)
        return w, cue, [(round(t - cue, 2), v.name, n) for t, v, k, n in hurts if k == "spray"] if cue else []

    w, cue, hits = breathe((x - 6, y + 6))
    me = w.player.name
    at = {name: t for t, name, _ in hits}
    check("its action 4, then AlaFlambe and Bussin (5 down its cone) at ~1.53 s, Logan (6 down it) at ~1.58 s, "
          "33-48 on him", cue is not None and set(at) == {"AlaFlambe", "Bussin", me}
          and all(abs(at[n] - 1.53) <= 0.1 for n in ("AlaFlambe", "Bussin")) and abs(at[me] - 1.58) <= 0.1
          and all(33 <= n <= 48 for _, name, n in hits if name == me), f"cue {cue} {hits}")
    for logan, where in (((x - 7, y + 7), "7 down its cone"), ((x + 4, y), "4 behind it")):
        w, cue, hits = breathe(logan)
        names = {name for _, name, _ in hits}
        check(f"...Logan {where}: the pets hit, Logan not", cue is not None and {"AlaFlambe", "Bussin"} <= names
              and w.player.name not in names, f"cue {cue} {hits}")
    # the runner: Logan 1 off the pets in its cone, as live, the breath 3 s on and every 10-11 s after
    w, m = _wyrm_world((x - 6, y + 6))
    w.player.hits_max = 100
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=(WYRM_PETS, WYRM_PETS))
    hurts = _log_hurts(w)
    m.cd["spray"] = w.t + 3.0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 25 and w.player.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    import nav
    on_pets = [t for t, v, k, _ in hurts if k == "spray" and v is not w.player]
    on_us = [t for t, v, k, _ in hurts if k == "spray" and v is w.player]
    check("the runner: in 25 s the pets breathed on, Logan never; he ends out of its cone",
          on_pets and not on_us and not nav.in_cone(m.d, w.player.x - m.x, w.player.y - m.y, 6),
          f"pets {on_pets[:6]} Logan {on_us} ends {w.player.pos} ({sim_cheb(w.player.pos, m.pos)} off it)")


def test_cavernam_awake_held():
    print("== Cavernam: an idle white wyrm 10 off wakes in the hold and comes on: Logan stays behind the pets, no "
          "patrol or approach toward it ==")
    # live 2026-12-16 21:07:42-48 (hunt-20261216-210157-0554, run review finding 2): Logan on (5940, 1030), the pets 1
    # off on guard, "holding here: ... letting it come" for the idle wyrm 10 off; it woke at 45.40, the hold ended, the
    # patrol and "toward a target: route 3 steps" walked him to (5943, 1034), 5 off it and 9 ahead of the pets, -31
    me0, wyrm = (5940, 1030), (5949, 1040)
    w = cavernam_world(me0, [{"key": "white wyrm", "at": [*wyrm, 20]}])
    m = next(o for o in w.mobs.values() if o.key == "white wyrm")
    m.hits = m.hits_max = 10 ** 6
    m.cd["spray"] = 1e9                                       # its breath is test_cavernam_wyrm_breath's
    loop, clock, store, patched = hurt_loop(w, 100)
    for p in w.pets():
        p.hits = p.hits_max = 10 ** 6
    buf, ahead, first, woke = io.StringIO(), [], None, None
    try:
        with contextlib.redirect_stdout(buf):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 20 and first is None:
                if woke is None and tamer.time.monotonic() - t0 >= 2.0:
                    woke = w.t                                 # it wakes in the hold, on Logan
                    m.target, m.threat = w.player.serial, {w.player.serial: 1e6}
                    w._warm(m, True)
                loop.tick()
                if woke is not None:
                    pets = [sim_cheb(p.pos, m.pos) for p in w.pets() if p.alive]
                    ahead.append(min(pets) - sim_cheb(w.player.pos, m.pos))
                    if any(p.target == m.serial for p in w.pets()) or m.target in {p.serial for p in w.pets()} \
                            or sim_cheb(m.pos, w.player.pos) <= 1:
                        first = w.t
    finally:
        store.close()
        simclock.uninstall(patched)
    walked = [ln for ln in buf.getvalue().splitlines() if "toward a target" in ln or "patrol to" in ln]
    check("from its wake till it reaches us or the pets take it: no walk toward it, Logan never 2+ ahead of the "
          "nearest pet", woke is not None and first is not None and not walked and max(ahead) <= 1,
          f"woke {woke} met {first} ahead {max(ahead) if ahead else None} walks {walked[:3]} at {w.player.pos}")


CRAG_L3 = (5995, 970)         # Cavernam level 3, live 2026-12-16 22:54:33.97: the crag daemon's wave from here
CRAG_PETS = (5991, 971)       # ...at the pets 4 off it, Logan beside them on (5992, 971), 3 down its line: -40 (100 -> 34)


def _crag_world(logan, daemon=CRAG_L3, pets=CRAG_PETS, key="crag daemon", z=30):
    """Cavernam level 3 as live 22:54:34 (hunt-20261216-213850-725a): a crag daemon (or another sprayer `key`) at
    `daemon` in war mode on AlaFlambe for good (no melee or spells, it stands still), both pets on `pets` on stay, Logan
    on `logan`, everyone tough; no wave until a test sets its cd; the pets fight from their tile (rooted, as live: both
    cast at it from 4 off)."""
    w = cavernam_world(logan, [{"key": key, "at": [*daemon, z]}], z=z)
    m = next(o for o in w.mobs.values() if o.key == key)
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = m.cd["spray"] = 1e9
    for p in w.pets():
        p.mode = "stay"
        w._teleport(p, (*pets, z))
        p.hits = p.hits_max = 100000
        p.rooted_until = 1e9
    w._teleport(w.player, (*logan, z))
    w.player.hits = w.player.hits_max = 100000
    w._warm(m, True)
    w._face(m, ala)
    return w, m


def test_cavernam_crag_wave():
    print("== Cavernam: a crag daemon's wave (action 13, rings 0.1 s apart from 0.76 s down a band along the line to what "
          "it fights, 12 tiles): live 22:54:34 the pets 4 and Logan 3 down it hit; one off the line or behind it not; "
          "the runner keeps Logan off the line ==")
    # live (capture 20261216_203857, cavernam.json `specials`): 23 waves; Logan 12 of 16 in the band hit, 0 of 7 outside;
    # live 22:54:34 Logan on (5992, 971) 1 off the pets, -40 at 0.97 s
    x, y = CRAG_L3

    def wave(logan):
        w, m = _crag_world(logan)
        hurts = _log_hurts(w)
        sent, orig = [], w.send

        def send(*pkts):
            sent.extend((w.t, p) for p in pkts)
            orig(*pkts)
        w.send = send
        m.cd["spray"] = w.t + 0.5
        cue = None
        while cue is None and w.t < 3.0:
            w.run_until(w.t + 0.1)
            cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                        and int.from_bytes(p[5:7], "big") == 13), None)
        m.cd["spray"] = 1e9                                  # one wave
        w.run_until(w.t + 3.0)
        return w, cue, [(round(t - cue, 2), v.name, n) for t, v, k, n in hurts if k == "spray"] if cue else []

    w, cue, hits = wave((x - 3, y + 1))
    me = w.player.name
    at = {name: t for t, name, _ in hits}
    check("its action 13, then Logan (3 down its line) at ~0.96 s and the pets (4 down it) at ~1.06 s, 32-65 on him",
          cue is not None and set(at) == {"AlaFlambe", "Bussin", me} and abs(at[me] - 0.96) <= 0.1
          and all(abs(at[n] - 1.06) <= 0.1 for n in ("AlaFlambe", "Bussin"))
          and all(32 <= n <= 65 for _, name, n in hits if name == me), f"cue {cue} {hits}")
    for logan, where in (((x - 3, y + 4), "3 off the line 3 out"), ((x + 3, y), "3 behind it")):
        w, cue, hits = wave(logan)
        names = {name for _, name, _ in hits}
        check(f"...Logan {where}: the pets hit, Logan not", cue is not None and {"AlaFlambe", "Bussin"} <= names
              and w.player.name not in names, f"cue {cue} {hits}")
    # the runner: Logan 1 off the pets on its line, as live, the wave 3 s on and every 15-16 s after
    w, m = _crag_world((x - 3, y + 1))
    w.player.hits_max = 100
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=(CRAG_PETS, CRAG_PETS))
    hurts = _log_hurts(w)
    m.cd["spray"] = w.t + 3.0
    at_waves = []                                            # Logan's tile as each wave goes off
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 25 and w.player.alive:
                loop.tick()
                if m.spray is not None and m.spray["t0"] not in {t for t, _ in at_waves}:
                    at_waves.append((m.spray["t0"], w.player.pos[:2]))
    finally:
        store.close()
        simclock.uninstall(patched)
    import nav
    on_pets = [t for t, v, k, _ in hurts if k == "spray" and v is not w.player]
    on_us = [t for t, v, k, _ in hurts if k == "spray" and v is w.player]
    line = (CRAG_PETS[0] - x, CRAG_PETS[1] - y)
    # (the test's fixed hunting spot is his first tile, on its line: once the pets on stay leave it be, the runner drops
    # it and walks back there; the stand-off then steps him out again under each later wave)
    first = at_waves[0][1] if at_waves else None
    check("the runner: in 25 s the pets hit by its waves, Logan never; at its first he stands off its line to the pets, "
          "3+ off it", on_pets and not on_us and first is not None
          and not nav.in_band(line, first[0] - x, first[1] - y, 12, (1.0, 0.2)) and sim_cheb(first, m.pos) >= 3,
          f"pets {on_pets[:6]} Logan {on_us} at the waves {at_waves}")


def test_cavernam_crag_first_wave():
    print("== Cavernam: an idle crag daemon 11 off ahead: no front walk (its first wave, 0.6-2.5 s after it wakes on "
          "the pets beside him, runs on down its line through them), the pets sent alone, Logan off their line; with "
          "the live lag on its war flag and action the wave misses him ==")
    # live 2026-12-16 21:50:36.16 (capture 20261216_203857): the daemon on (5997, 915) woke on the pets 9 off on (6007,
    # 915), Logan beside them on (6006, 915), its first wave 0.68 s after its war flag, -42 at 1.56 s; 6 of the 9 first
    # waves hit him, every time 1 off the pets (docs/NOTES.md "Cavernam: the crag daemon's first wave")
    import aggro
    from sim import link as simlink
    daemon, me0 = (5997, 915), (6009, 915)

    def run(keep, seed=1):
        w = cavernam_world(me0, [{"key": "crag daemon", "at": [*daemon, 30]}], z=30, seed=seed)
        m = next(o for o in w.mobs.values() if o.key == "crag daemon")
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "ranged": None}                     # its bolts are not this test's
        # the counterfactual is the runner before both rules that keep him off its line: BAND_KEEP and the stand-off's
        # count of an awake monster with no target (aggro.AWAKE_FIRST; alone it keeps him off it here too)
        was = tamer.BAND_KEEP, simlink.WAR_LAG_S, simlink.ANIM_LAG_S, aggro.AWAKE_FIRST
        tamer.BAND_KEEP, simlink.WAR_LAG_S, simlink.ANIM_LAG_S = keep, (1.4,), (1.4,)   # the live step's median 1.37
        aggro.AWAKE_FIRST = keep
        try:
            loop, clock, store, patched = hurt_loop(w, 100)
            w.player.hits = w.player.hits_max = 10 ** 4
            for p in w.pets():
                p.hits = p.hits_max = 10 ** 6
            hurts, buf = _log_hurts(w), io.StringIO()
            # the patrol's walk toward it stopped here: "holding here: crag daemon ahead at 11 tiles: the pets first"
            # (Team.front_stop), so front() takes it next
            loop.team.front_for = (m.serial, tamer.time.monotonic())
            try:
                with contextlib.redirect_stdout(buf):
                    t0, waved = tamer.time.monotonic(), False
                    while tamer.time.monotonic() - t0 < 30 and not (waved and m.spray is None):
                        loop.tick()
                        waved = waved or m.spray is not None          # its first wave, till its last ring
            finally:
                store.close()
                simclock.uninstall(patched)
        finally:
            tamer.BAND_KEEP, simlink.WAR_LAG_S, simlink.ANIM_LAG_S, aggro.AWAKE_FIRST = was
        return waved, [n for _t, v, k, n in hurts if k == "spray" and v is w.player], \
            [n for _t, v, k, n in hurts if k == "spray" and v is not w.player], buf.getvalue()

    woke, on_us, on_pets, out = run(True)
    check("it wakes on the pets and its first wave hits them; Logan not in it, no front walk",
          woke and on_pets and not on_us and "'All Patrol'" in out
          and not any(ln[9:].startswith("front at the crag daemon") for ln in out.splitlines()),
          f"woke {woke} us {on_us} pets {on_pets} " + " | ".join(ln for ln in out.splitlines() if "crag" in ln)[:600])
    # whom it takes after the front walk is the world's draw (seed 1 took him till its spells' `ranged_observed`,
    # 2026-12-18, changed the draws): over five worlds
    runs = [run(False, seed) for seed in range(1, 6)]
    check("...without BAND_KEEP and aggro.AWAKE_FIRST the front walk leaves him beside the pets on its line: its first "
          "wave on him in some of five worlds",
          all(r[0] for r in runs) and any(r[1] for r in runs), str([(r[0], r[1]) for r in runs]))


def test_cavernam_crag_rejoin():
    print("== Cavernam: 'All Patrol' at an idle crag daemon 12 off, the stand-off off its line (live 19:38:32): the walk "
          "back to the pets once it wakes goes round its line or waits out its first wave; that wave not on Logan ==")
    # live 2026-12-17 19:38:30-35 (hunt-20261217-184831-d91d, run review finding 2; capture 20261217_130323): the daemon
    # idle on (6032, 933), Logan on (6035, 945) beside the pets; 'All Patrol' to (6031, 934), "stand-off to (6033, 947)",
    # its war flag 33.12, "patrol at the crag daemon: the pets are on it", "crawl: not patrolling yet: Bussin at 10",
    # "back to the pets: route 5 steps" up its line through the pets; action 13 at 33.79, the wave on him on (6033, 942)
    # at 35.33, -44. Know #17254: its first wave 0.63-2.47 s after its war flag, down the line to what it woke on
    from sim import link as simlink
    daemon, me0 = (6032, 933), (6033, 947)
    ala0, bus0 = (6032, 938), (6032, 937)

    def run(on):
        w = cavernam_world((6033, 939), [{"key": "crag daemon", "at": [*daemon, 0]}], z=0)
        m = next(o for o in w.mobs.values() if o.key == "crag daemon")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        _hold_on(w, m, ala)                                     # its wave alone, on the pet it woke on
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        was = tamer.REJOIN_SPRAY, simlink.WAR_LAG_S, simlink.ANIM_LAG_S
        tamer.REJOIN_SPRAY = on
        # the live runner saw its war flag within 0.3 s (the patrol's end, "the pets are on it", at 33) and its action 13
        # 1.55 s or more late (no step out of its cone till the walk's end with the wave, 35.33; the live lags 0.05-1.94 s)
        simlink.WAR_LAG_S, simlink.ANIM_LAG_S = (0.3,), (1.6,)
        try:
            loop, clock, store, patched = hurt_loop(w, 100, pets_at=(ala0, bus0))   # 'All Patrol' took them there
            w.player.hits = w.player.hits_max = 10 ** 4
            for p in w.pets():
                p.mode = "stay"
                p.hits = p.hits_max = 10 ** 6
                p.rooted_until = 1e9                            # they fight from their tiles, as live
            w._teleport(w.player, (*me0, 0))                   # the stand-off's tile ("out of charge reach", 33)
            loop.spot = loop.fight_spot = me0
            loop.link.lag_s = 0.2                               # live the 5 steps took 2 s (33.41 -> 35.33)
            w._warm(m, True)
            m.cd["spray"] = w.t + 0.67                          # live: its war flag 33.12, action 13 at 33.79
            loop.state()                                        # its flag reaches the runner WAR_LAG_S after this
            clock.advance(0.35)                                 # the runner's look at 33.4
            hurts, buf = _log_hurts(w), io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    st = loop.state()
                    loop.team.spray_watch(st)                  # its war flag seen
                    # live 19:38:33: "crawl: not patrolling yet: Bussin at 10" -> the walk back (Team.rejoin)
                    loop.team.rejoin(st)
                    t0, waved = tamer.time.monotonic(), False
                    while tamer.time.monotonic() - t0 < 8 and not (waved and m.spray is None):
                        loop.tick()
                        waved = waved or m.spray is not None          # its first wave, till its last ring
            finally:
                store.close()
                simclock.uninstall(patched)
        finally:
            tamer.REJOIN_SPRAY, simlink.WAR_LAG_S, simlink.ANIM_LAG_S = was
        return waved, [n for _t, v, k, n in hurts if k == "spray" and v is w.player], \
            [n for _t, v, k, n in hurts if k == "spray" and v is not w.player], buf.getvalue()

    woke, on_us, on_pets, out = run(False)
    lines = [ln for ln in out.splitlines() if "crag" in ln or "back to" in ln]
    check("before (tamer.REJOIN_SPRAY off): the walk back goes up its line through the pets, its first wave on Logan",
          on_pets and on_us, f"us {on_us} pets {on_pets} " + " | ".join(lines)[:900])
    woke, on_us, on_pets, out = run(True)
    lines = [ln for ln in out.splitlines() if "crag" in ln or "back to" in ln]
    check("now: the walk back holds off its line or goes round it ('runs into the crag daemon's line' / 'round the "
          "crag daemon's line'); its first wave on the pets, not on Logan",
          on_pets and not on_us and ("round the crag daemon's line" in out or "runs into the crag daemon's line" in out),
          f"us {on_us} pets {on_pets} " + " | ".join(lines)[:900])


AVALANCHE_L3 = (5963, 993)    # Cavernam level 3, live 2026-12-16 21:45:55.69: a walking avalanche's wave from here
AVALANCHE_PETS = (5965, 993)  # ...at the pets 2 off it (-55, -60 at 0.69 s), Logan on (5966, 992) 3 down its line (-47)


def test_cavernam_avalanche_wave():
    print("== Cavernam: a walking avalanche's wave (action 6, rings 0.05 s apart from 0.61 s down a band along the line "
          "to what it fights, 12 tiles): live 21:45:56 the pets 2 and Logan 3 down it hit; behind it or off the line not; "
          "the runner keeps Logan off the line ==")
    # live (capture 20261216_203857, cavernam.json `specials`, nightly 2026-12-17): 15 waves with art, ours on an art
    # tile hit 20 of 21; live 21:45:55.69 Logan on (5966, 992) 1 off the pets, -47 at 0.79 s; 22:10:36.61 Logan 3 behind
    # it on (5961, 994), the pets 1 down its line hit, he not
    x, y = AVALANCHE_L3

    def wave(logan):
        w, m = _crag_world(logan, AVALANCHE_L3, AVALANCHE_PETS, key="walking avalanche", z=0)
        hurts = _log_hurts(w)
        sent, orig = [], w.send

        def send(*pkts):
            sent.extend((w.t, p) for p in pkts)
            orig(*pkts)
        w.send = send
        m.cd["spray"] = w.t + 0.5
        cue = None
        while cue is None and w.t < 3.0:
            w.run_until(w.t + 0.1)
            cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                        and int.from_bytes(p[5:7], "big") == 6), None)
        m.cd["spray"] = 1e9                                  # one wave
        w.run_until(w.t + 2.0)
        return w, cue, [(round(t - cue, 2), v.name, n) for t, v, k, n in hurts if k == "spray"] if cue else []

    w, cue, hits = wave((x + 3, y - 1))
    me = w.player.name
    at = {name: t for t, name, _ in hits}
    check("its action 6, then the pets (2 down its line) at ~0.66 s and Logan (3 down it) at ~0.71 s, 35-57 on him",
          cue is not None and set(at) == {"AlaFlambe", "Bussin", me} and abs(at[me] - 0.71) <= 0.12
          and all(abs(at[n] - 0.66) <= 0.12 for n in ("AlaFlambe", "Bussin"))
          and all(35 <= n <= 57 for _, name, n in hits if name == me), f"cue {cue} {hits}")
    for logan, where in (((x - 2, y + 1), "3 behind it (live 22:10:36)"), ((x + 4, y + 5), "5 off the line 4 out")):
        w, cue, hits = wave(logan)
        names = {name for _, name, _ in hits}
        check(f"...Logan {where}: the pets hit, Logan not", cue is not None and {"AlaFlambe", "Bussin"} <= names
              and w.player.name not in names, f"cue {cue} {hits}")
    # the runner: Logan 1 off the pets on its line, as live, the wave 3 s on and every 15-16 s after
    w, m = _crag_world((x + 3, y - 1), AVALANCHE_L3, AVALANCHE_PETS, key="walking avalanche", z=0)
    w.player.hits_max = 100
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=(AVALANCHE_PETS, AVALANCHE_PETS))
    hurts = _log_hurts(w)
    m.cd["spray"] = w.t + 3.0
    at_waves = []                                            # Logan's tile as each wave goes off
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 25 and w.player.alive:
                loop.tick()
                if m.spray is not None and m.spray["t0"] not in {t for t, _ in at_waves}:
                    at_waves.append((m.spray["t0"], w.player.pos[:2]))
    finally:
        store.close()
        simclock.uninstall(patched)
    import nav
    on_pets = [t for t, v, k, _ in hurts if k == "spray" and v is not w.player]
    on_us = [t for t, v, k, _ in hurts if k == "spray" and v is w.player]
    line = (AVALANCHE_PETS[0] - x, AVALANCHE_PETS[1] - y)
    first = at_waves[0][1] if at_waves else None
    check("the runner: in 25 s the pets hit by its waves, Logan never; at its first he stands off its line to the pets",
          on_pets and not on_us and first is not None
          and not nav.in_band(line, first[0] - x, first[1] - y, 12, (1.0, 0.2)),
          f"pets {on_pets[:6]} Logan {on_us} at the waves {at_waves}")


def test_cavernam_theirs_silicite():
    print("== Cavernam: a silicite another player fights beside the patrol's way: Logan keeps 3+ off it and the one it "
          "targets, its shards never on him ==")
    # live 2026-12-16 22:38:50-53 (hunt-20261216-213850-725a, run review finding 3): "passing over a silicite
    # 0x001B2000: Beattleguise has it at 15%, its loot is theirs", the patrol to (5990, 1028) from (5984, 1039) and the
    # step off the tank to (5989, 1026) took Logan 2 off it at (5989, 1030), its shards -19 and the bleed
    import crawl
    import time
    me0, sil, them = (5984, 1039), (5989, 1030), (5988, 1031)
    w = cavernam_world(me0, [{"key": "silicite", "at": [*sil, 5]}], z=8, others=True)
    m = next(o for o in w.mobs.values() if o.key == "silicite")
    m.hits = m.hits_max = 10 ** 6
    m.spec = {**m.spec, "step_s": 1e9}
    m.next_step = 1e9
    other = w.add_other(*them, w.stand_z(*them, 5), name="Beattleguise", stay=1e6, dps=1.0)
    other.hits = other.hits_max = 10 ** 6
    m.target, m.threat, other.target = other.serial, {other.serial: 1e9}, m.serial
    w._warm(m, True)
    m.cd["shards"] = w.t + 1.0
    loop, clock, store, patched = hurt_loop(w, 100)
    w.player.hits = w.player.hits_max = 100000
    hurts = _log_hurts(w)
    casts, orig = [], w.send

    def send(*pkts):
        casts.extend(w.t for p in pkts if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                     and int.from_bytes(p[5:7], "big") == 12)
        orig(*pkts)
    w.send = send
    near = []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
            c.setup(loop.state())
            loop.skip[m.serial] = time.monotonic() + 1e6          # passed over, as live
            # the patrol's next waypoint (5999, 1027): its route from (5984, 1039) goes by the silicite's north side
            c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5999, 1027)))
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 30:
                loop.tick()
                near.append(min(sim_cheb(w.player.pos, m.pos), sim_cheb(w.player.pos, other.pos)))
    finally:
        store.close()
        simclock.uninstall(patched)
    shards = [(round(t, 1), v.name) for t, v, k, _ in hurts if k in ("burst", "bleed") and v.kind != "other"]
    on_us = [s for s in shards if s[1] == w.player.name]
    check("30 s: it cast its shards (on Beattleguise), never on Logan; he never within 2 of it or of them",
          casts and not on_us and min(near) >= 3,
          f"casts {len(casts)} on Logan {on_us[:6]} nearest {min(near)} shards on ours {shards[:6]}")


def test_cavernam_theirs_prowler():
    print("== Cavernam: a monster fighting another player, on neither us nor the pets: passed over, no 'All Kill' at it, "
          "the pets never on it ==")
    # live 2026-12-16 22:03:55 (hunt-20261216-213850-725a, the Seer's note): Logan on (5947, 1091), the pets beside him,
    # the prowler at full hits on WillowH at (5955, 1098), 8 off: "a barbed prowler 0x001ACB3B is fighting Lord WillowH:
    # 'All Kill' at it" (playbook P16: other players' fights are theirs). A wendigo, a melee monster of level 3 the
    # scenario has, stands in for the prowler (none in its spawns)
    me0, prowler, them = (5947, 1091), (5955, 1098), (5955, 1099)
    w = cavernam_world(me0, [{"key": "wendigo", "at": [*prowler, 0]}], z=0, others=True)
    m = next(o for o in w.mobs.values() if o.key == "wendigo")
    m.hits = m.hits_max = 10 ** 6
    other = w.add_other(*them, w.stand_z(*them, 0), name="Lord WillowH", stay=1e6, dps=1.0)
    other.hits = other.hits_max = 10 ** 6
    m.target, m.threat, other.target = other.serial, {other.serial: 1e9}, m.serial
    w._warm(m, True)
    loop, clock, store, patched = hurt_loop(w, 100)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 15:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    ours = sum(v for s, v in m.damage_by.items() if s in {p.serial for p in w.pets()} | {w.player.serial})
    check("15 s: no 'All Kill' at it, no damage of ours on it, passed over",
          w.metrics["kill_on_others"] == 0 and ours == 0 and m.serial in loop.skip,
          f"kill commands at it {w.metrics['kill_on_others']} ours {ours} skipped {m.serial in loop.skip} "
          f"log {[ln for ln in buf.getvalue().splitlines() if 'wendigo' in ln][:3]}")


def test_cavernam_barb_swarm():
    print("== a barbed prowler's Barb Swarm: its action 2 (6 frames), 2.0 s later a 5-tick bleed on each of us within 2 of "
          "its target's tile then (no number), the line to Logan; one 3 off spared; it follows its target till it lands ==")
    # live (captures 20261217_130323, 20261216_203857; cavernam.json `specials`): 18 casts, the landing 1.87-2.06 s after
    # the action, ours within 2 of the tile 31 of 31 bled, 3-6 off 0 of 7; the first tick 3.01-3.21 s after it, 5 ticks
    # ~3.0 s apart, Logan 17-24; 22:37:30 its target Logan walked 3-4 tiles between the cue and the landing: it followed
    x, y = CAV_L3

    def cast(logan, walk=None):
        w = cavernam_world(CAV_L3, [{"key": "barbed prowler", "at": [x + 4, y, 20]}])
        hurts, sent, orig, lines, sys0 = _log_hurts(w), [], w.send, [], w._sys

        def send(*pkts):
            sent.extend((w.t, p) for p in pkts)
            orig(*pkts)
        w.send = send

        def sys_text(text):
            lines.append((w.t, text))
            sys0(text)
        w._sys = sys_text
        m = next(o for o in w.mobs.values() if o.key == "barbed prowler")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        bus = next(p for p in w.pets() if p.name == "Bussin")
        _hold_on(w, m, w.player if walk else ala)
        m.spec = {**m.spec, "step_s": 1e9}
        m.next_step = 1e9
        for p, at in ((ala, (x, y)), (bus, (x, y + 3))):
            p.mode = "stay"
            w._teleport(p, (*at, 20))
            p.hits = p.hits_max = 100000
            p.rooted_until = 1e9
        w._teleport(w.player, (*logan, 20))
        w.player.hits = w.player.hits_max = 100000
        w._warm(m, True)
        m.cd["barb swarm"] = w.t + 0.5
        cue = None
        while cue is None and w.t < 4.0:
            w.run_until(w.t + 0.1)
            cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                        and int.from_bytes(p[5:7], "big") == 2), None)
        m.spec = {**m.spec, "specials": []}                  # one cast: its bleed alone
        if walk:
            w._teleport(w.player, (*walk, 20))               # its target walks off before the landing
        w.run_until((cue or 0.0) + 20.0)
        frames = next((int.from_bytes(p[7:9], "big") for t, p in sent if p[0] == 0x6E and t == cue
                       and int.from_bytes(p[1:5], "big") == m.serial), None)
        ticks = collections.defaultdict(list)
        for t, v, k, n in hurts:
            if v.kind in ("player", "pet"):
                ticks[v.name].append((round(t - cue, 1), k, n))
        return w, cue, frames, ticks, [round(t - cue, 1) for t, s in lines if s.startswith("Barbs rain down")]

    w, cue, frames, ticks, said = cast((x + 1, y + 1))
    me = w.player.name
    on = {name: [d for d, k, _ in v if k == "bleed"] for name, v in ticks.items()}
    check("its action 2 of 6 frames, then 5 bleed ticks 3.0 s apart from ~5.0 s (2.0 s to the landing, 3.0 to the "
          "first) on AlaFlambe (its target) and Logan 1 off her, none on Bussin 3 off; no number but the ticks",
          cue is not None and frames == 6
          and all(len(on.get(n, [])) == 5 and abs(on[n][0] - 5.0) <= 0.15 for n in ("AlaFlambe", me))
          and "Bussin" not in on and all(k == "bleed" for v in ticks.values() for _d, k, _n in v),
          f"cue {cue} frames {frames} {dict(ticks)}")
    check("...the line 'Barbs rain down, causing you to bleed!' at the landing; Logan's ticks 20-24",
          said == [2.0] and all(20 <= n <= 24 for _d, _k, n in ticks.get(me, [])), f"{said} {ticks.get(me)}")
    w, cue, frames, ticks, said = cast((x + 2, y + 1), walk=(x + 1, y - 3))
    check("on Logan himself, who walks 4 tiles off before the landing: it follows him, his ticks; AlaFlambe 4 off "
          "where he lands spared",
          cue is not None and len([1 for _d, k, _n in ticks.get(w.player.name, []) if k == "bleed"]) == 5
          and "AlaFlambe" not in ticks, f"cue {cue} {dict(ticks)}")


def test_cavernam_prowler_front():
    print("== Cavernam: an idle barbed prowler 14 off ahead (live 19:04:55): no front walk 1 off the pets (its Barb "
          "Swarm lands within 2 of the pet it takes); Logan kept 3+ off them, its bleed on the pets alone ==")
    # live 2026-12-17 19:04:54-19:05:17 (hunt-20261217-184831-d91d, run review finding 1; capture 20261217_130323): Logan
    # on (5958, 999), the pets on (5959, 999), the prowler idle on (5964, 1013); "front at the barbed prowler ... 5 steps
    # to (5959, 1003), Bussin nearer by 1.3"; it woke on the pets (5960, 1004) at 19:05:00.01, its action 2 at 00.42, the
    # barbs on their tile at 02.39 with Logan 1 off: 5 ticks on him, -112 (the same at 18:57:56 and 19:21:01)
    prowler, me0, pets0 = (5964, 1013), (5961, 1002), (5961, 1001)
    blind = ({k: v for k, v in tamer.TARGET_AREA.items() if k != "barbed prowler"},
             {k: v for k, v in tamer.TARGET_AREA_FAR.items() if k != "barbed prowler"})

    def run(keep):
        import crawl
        w = cavernam_world(me0, [{"key": "barbed prowler", "at": [*prowler, 0]}], z=0)
        m = next(o for o in w.mobs.values() if o.key == "barbed prowler")
        m.hits = m.hits_max = 10 ** 6
        m.spec = {**m.spec, "melee": None}                    # its swings are not this test's
        was = tamer.TARGET_AREA, tamer.TARGET_AREA_FAR
        if not keep:                                          # before: the runner had no special for it
            tamer.TARGET_AREA, tamer.TARGET_AREA_FAR = blind
        try:
            loop, clock, store, patched = hurt_loop(w, 100, pets_at=(pets0, pets0))
            w.player.hits = w.player.hits_max = 10 ** 4
            for p in w.pets():
                p.hits = p.hits_max = 10 ** 6
            hurts, buf = _log_hurts(w), io.StringIO()
            near = []
            try:
                with contextlib.redirect_stdout(buf):
                    # the crawl's patrol toward it ("patrolling toward it ((5965, 1014))"), stopped here: "holding here:
                    # barbed prowler ahead at 10 tiles: the pets first" (Team.front_stop), so front() takes it next
                    loop.crawl = c = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))
                    c.setup(loop.state())
                    c.wp = min(range(len(c.wps)), key=lambda i: sim_cheb(c.wps[i], (5965, 1014)))
                    loop.team.front_for = (m.serial, tamer.time.monotonic())
                    t0 = tamer.time.monotonic()
                    while tamer.time.monotonic() - t0 < 30:
                        loop.tick()
                        if m.target is not None:
                            near.append(min(sim_cheb(w.player.pos, p.pos) for p in w.pets()))
            finally:
                store.close()
                simclock.uninstall(patched)
        finally:
            tamer.TARGET_AREA, tamer.TARGET_AREA_FAR = was
        bled = collections.Counter(v.name for _t, v, k, _n in hurts if k == "bleed")
        return m, bled, near, buf.getvalue()

    m, bled, near, out = run(False)
    check("before (the runner without its special): the front walk, the swarm's bleed on Logan with the pets",
          any(ln[9:].startswith("front at the barbed prowler") for ln in out.splitlines())
          and bled.get(next(iter(bled), None)) and bled.get("Logan Wolf", 0) >= 5,
          f"bled {dict(bled)} " + " | ".join(ln for ln in out.splitlines() if "prowler" in ln)[:600])
    m, bled, near, out = run(True)
    check("now: no front walk ('its hit lands up to 2 round the pet it takes'), the pets bled, Logan never; 3+ off "
          "them from its wake on",
          not any(ln[9:].startswith("front at the barbed prowler") for ln in out.splitlines())
          and "its hit lands up to 2 round the pet it takes" in out
          and sum(bled.values()) >= 5 and bled.get("Logan Wolf", 0) == 0 and near and min(near) >= 3,
          f"bled {dict(bled)} nearest pet at the wake on {min(near) if near else None} "
          + " | ".join(ln for ln in out.splitlines() if "prowler" in ln)[:600])


def test_cavernam_recall_rule():
    print("== Cavernam's recall rule: beside level 1's golden gate only; the tome's landing 4 tiles from it, levels 2 "
          "and 3 refused; outside allowed ==")
    import escape
    check("a recall beside the golden gate (6049, 598) is allowed", escape.recall_forbidden((6049, 600, 0), 0) is None)
    why = escape.recall_forbidden((6049, 602, 0), 0)
    check("...at the tome's landing (6049, 602), 4 off, refused", why is not None and "Cavernam" in why, str(why))
    check("...on level 2 and level 3 refused", escape.recall_forbidden((6000, 790, 0), 0) is not None
          and escape.recall_forbidden((*CAV_L3, 20), 0) is not None)
    check("...outside the boxes allowed (Cavernam Outside, 2733, 373)", escape.recall_forbidden((2733, 373, 0), 0) is None)


def test_cavernam_hunt():
    print("== a Cavernam hunt from home: recall to level 1, its teleporter and level 2's strip, kills on level 3, out by "
          "a crimson moongate to Totem, home ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r = simrun.run_once(1, [], scenario="cavernam", minutes=10, team="phoenix_incubus")
    check("done, kills on level 3, the gold banked at home", r["outcome"] == "done" and r["kills"] > 0
          and r["gold_banked"] > 0 and r["hunt_s"] > 120,
          f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']}")


SSC_L1 = (5144, 2480)         # Shadowspire Cathedral: level 1's arrival by the tome's 'SSC Inside' row (the hunting level)


def ssc_world(start, spawns=(), seed=1, z=39, team="phoenix_incubus"):
    from sim import pets
    sc = load("ssc")
    pets.select(sc, team)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z]
    sc["others"]["enabled"] = False                     # the layouts' own monsters only (on by default here)
    return World(sc, seed=seed)


def _step(w, d):
    """Logan walks one step in direction d (a turn first when he faces elsewhere, as the client sends it)."""
    for _ in range(2):
        if w.player.d == d:
            break
        w.c2s(bytes([0x02, d, 0, 0, 0, 0, 0]))
    w.c2s(bytes([0x02, d, 1, 0, 0, 0, 0]))


def test_ssc_recall_rule():
    print("== Shadowspire Cathedral's recall rule: at the tome's 'SSC Inside' landing (a tile from level 1's golden gate) "
          "and beside its second golden gate; refused elsewhere on levels 1 and 2; allowed outside ==")
    import escape
    check("a recall at the landing (5144, 2480) is allowed", escape.recall_forbidden((*SSC_L1, 39), 0) is None)
    check("...beside the golden gate (5176, 2489) too", escape.recall_forbidden((5176, 2491, 39), 0) is None)
    why = escape.recall_forbidden((5130, 2600, 39), 0)
    check("...on level 1 away from them refused", why is not None and "Shadowspire" in why, str(why))
    check("...beside level 1's crimson gate (5157, 2647) refused", escape.recall_forbidden((5157, 2646, 39), 0) is not None)
    check("...on level 2 refused", escape.recall_forbidden((5300, 2600, -25), 0) is not None)
    check("...outside on the grounds allowed (3393, 816)", escape.recall_forbidden((3393, 816, -23), 0) is None)


def test_ssc_strips():
    print("== Shadowspire's strips fire on the move from their tile, one way: S from level 1's into level 2's landing, N "
          "from level 2's floor-level strip back up; the step onto one never fires, nor the move off it the other way ==")
    # live 2026-11-15 21:33:06 (hunt-20261115-212853-3c98): the runner stepped S onto (5132, 2653), stood 2 s, nothing;
    # every live crossing (17 in five captures) was the step onto it confirmed, then the next request from it denied
    # with the teleport
    w = ssc_world((5132, 2652))
    _step(w, 4)
    check("a step S onto (5132, 2653): on it, no teleport", w.player.pos[:2] == (5132, 2653), str(w.player.pos))
    _step(w, 4)
    check("...the move S from it puts Logan on level 2's landing (5276, 2640)", w.player.pos[:2] == (5276, 2640),
          str(w.player.pos))
    _step(w, 4)
    _step(w, 4)
    check("...S off the landing onto (5276, 2641), the stair down, and S again: still on level 2",
          w.player.pos[0] > 5200, str(w.player.pos))
    w = ssc_world((5277, 2642), z=-25)
    _step(w, 0)
    check("a step N from level 2's floor onto (5277, 2641): on it", w.player.pos[:2] == (5277, 2641), str(w.player.pos))
    _step(w, 0)
    check("...the move N from it puts him below level 1's strip (5133, 2654)", w.player.pos[:2] == (5133, 2654),
          str(w.player.pos))
    _step(w, 0)
    _step(w, 0)
    check("...N off that landing onto (5133, 2653) and N again: on level 1 north of it", w.player.pos[:2] == (5133, 2652),
          str(w.player.pos))


def test_ssc_strip_routes():
    print("== the runner's routes over Shadowspire's one-way strips (harness/data/teleporters.json `dirs` / `z`): off each "
          "landing across the other strip the way it doesn't fire, even with every strip tile in the store; onto one "
          "only by its firing step when aimed at it ==")
    import tempfile
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    w = ssc_world((5276, 2640), z=33)                              # level 2's landing: a 2-tile pocket on the stair top
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    store = memory.Memory(db)
    for (x, y), to in (((5132, 2653), (5276, 2640, 33)), ((5133, 2653), (5277, 2640, 33)),
                       ((5276, 2641), (5132, 2654, 36)), ((5277, 2641), (5133, 2654, 36))):
        store.teleporter_record(0, x, y, 0, *to)                    # every strip tile learnt by a stray step that fired
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)

    def fired(mv, st, path):
        """The route's steps onto a strip tile that would fire (its map z per tile from the plan)."""
        rules = mv.one_way(0)
        return [(a, b) for a, b in zip(path, path[1:])
                if b in rules and pathfind.fires(rules[b], nav.direction(a, b), mv.plan_z.get(b))]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            mv = loop.mover
            st = loop.state()
            off2, _ = mv.plan(st, nav.within((5290, 2600), 0), mobiles=False)
            off2_fired = fired(mv, st, off2) if off2 else None
            try:
                mv.walk_to(lambda: (5290, 2600), 0, "test", max_moves=120)
            except Exception:                                      # noqa: BLE001 - the end position is the check
                pass
            walked = w.player.pos
            w._teleport(w.player, (5277, 2643, -25))
            st = loop.state()
            up, _ = mv.plan(st, nav.within((5277, 2641), 0), mobiles=False)
            up_fires = bool(up) and fired(mv, st, up) == [(up[-2], up[-1])]
            w._teleport(w.player, (5133, 2654, 36))                # level 1's pocket below its strip
            st = loop.state()
            off1, _ = mv.plan(st, nav.within((5130, 2620), 0), mobiles=False)
            off1_fired = fired(mv, st, off1) if off1 else None
            w._teleport(w.player, (5133, 2640, 39))
            st = loop.state()
            gate, _ = mv.plan(st, nav.within((5157, 2647), 0), mobiles=False)
            gate_fired = fired(mv, st, gate) if gate else None
            down, _ = mv.plan(st, nav.within((5132, 2653), 0), mobiles=False)
            down_fires = bool(down) and fired(mv, st, down) == [(down[-2], down[-1])]
    finally:
        simclock.uninstall(patched)
    check("off level 2's landing: a route down the stair, no step onto the strip that fires",
          off2 is not None and off2_fired == [], f"{off2 and len(off2)} steps, firing {off2_fired}")
    check("...walked: on level 2's floor at (5290, 2600), not teleported", walked[:2] == (5290, 2600), str(walked))
    check("aimed at (5277, 2641) from level 2's floor: the last step fires, none before it", up_fires, str(up))
    check("off level 1's pocket (5133, 2654): north across the strip, no firing step", off1 is not None and off1_fired == [],
          f"{off1 and len(off1)} steps, firing {off1_fired}")
    check("level 1 to the crimson gate (5157, 2647) from the west corridor: never a step south onto the strip",
          gate is not None and gate_fired == [], f"firing {gate_fired}")
    check("aimed at (5132, 2653) from the north: the last step fires", down_fires, str(down))


def test_ssc_mud_spray():
    print("== a mud gargoyle's spray: '*mud spray*', then 10 numbers 0.137 s apart from 0.61 s on its target alone, a mud "
          "puddle within 2 of it each; Logan's step onto a puddle roots him (the next step refused) ==")
    x, y = SSC_L1
    w = ssc_world(SSC_L1, [{"key": "mud gargoyle", "at": [x + 5, y + 4, 39]}])
    hurts, said = _log_hurts(w), _log_overhead(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9}
    for p, at in ((ala, (x + 4, y + 4)), (bus, (x + 4, y + 3))):
        p.mode = "stay"
        w._teleport(p, (*at, 39))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    cue = None
    while cue is None and w.t < 6.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, s, text in said if s == m.serial and text == "*mud spray*"), None)
    m.spec = {**m.spec, "specials": []}                  # one spray alone
    w.run_until((cue or 0.0) + 3.0)
    ticks = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    check("10 numbers on AlaFlambe alone, 0.137 s apart from 0.61 s after the emote",
          cue is not None and len(ticks) == 10 and all(v is ala for _, v in ticks)
          and all(abs(t - (cue + 0.61 + 0.137 * i)) < 0.11 for i, (t, _) in enumerate(ticks)),
          f"cue {cue} ticks {[(t, v.name) for t, v in ticks]}")
    mud = [it for it in w.items.values() if it.get("kind") == "mud"]
    check("...10 puddles, each within 2 of her", len(mud) == 10 and all(sim_cheb((it["x"], it["y"]), ala.pos) <= 2
                                                                        for it in mud), str(len(mud)))
    import nav
    pud = mud[0]
    pud["sp"] = {**pud["sp"], "chance": 1.0}
    tile = (pud["x"], pud["y"])
    for d in range(8):                                   # a tile beside it whose step d lands on it
        nx, ny = nav.step(tile, (d + 4) % 8)
        nz = w.stand_z(nx, ny, pud["z"])
        to = w.walk.can_walk(nx, ny, nz, d)
        if to is not None and to[:2] == tile and not any(o.pos[:2] == tile for o in w.mobs.values() if o.alive):
            break
    w._teleport(w.player, (nx, ny, nz))
    _step(w, d)
    held = w.player.pos[:2] == tile and w.player.rooted_until > w.t
    _step(w, (d + 4) % 8)
    check("...Logan stepping onto one is rooted: his next step refused", held and w.player.pos[:2] == tile,
          f"held {held} at {tile} now {w.player.pos}")


def test_ssc_pontiff_orb():
    print("== a spectral pontiff's spell on a pet: 0.5 s later its orb, landing 0.072 s a tile of its throw later on each "
          "of us within 6 of that pet's tile, none farther; it holds its tile with its target out of reach (no chase) ==")
    # live 2026-11-15 22:05:32.263-33.315 (hunt-20261115-215726-37e5, Shadowspire level 2): its spell on the widow 7 off,
    # its throw 0.504 s later, the orb 0.548 s after that on the widow and noughtilus (0) and Logan (4); the mephit at 7
    # untouched (docs/NOTES.md "Shadowspire Cathedral: level 2 live, the user's visit and the runner's death")
    w = ssc_world((5267, 2600), [{"key": "spectral pontiff", "at": [5256, 2604, -23]}], seed=7, z=-22)
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    near, far = sorted(w.pets(), key=lambda p: p.name)
    for p, xy in ((near, (5263, 2602)), (far, (5270, 2598))):
        p.mode = "stay"
        w._teleport(p, (*xy, -22))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    m.hits = m.hits_max = 100000
    m.next_swing = 1e9                                   # its own next spells off: the one below alone
    t0 = w.t
    w._impact((t0, m, near.serial))
    w.run_until(t0 + 2.0)
    orb = [(t, v) for t, v, k, _ in hurts if k == "burst" and v is not m]
    land = t0 + 0.5 + 0.072 * 7
    check("one orb at 1.0 s on the pet it hit and Logan 4 off it, not the pet 7 off",
          {v.serial for _, v in orb} == {near.serial, w.player.serial} and len(orb) == 2
          and all(abs(t - land) < 0.11 for t, _ in orb),
          f"spell {t0} orb {[(t, v.name) for t, v in orb]}")
    w._teleport(far, (5276, 2610, -22))                 # 20 off it: beyond its spells' 12
    m.target, m.threat = far.serial, {far.serial: 1e6}
    w._warm(m, True)
    at = m.pos
    w.run_until(w.t + 5.0)
    check("...its target 20 off: it holds its tile (a `hold` special)", m.pos == at, f"from {at} to {m.pos}")


def test_ssc_stoneshaper():
    print("== a gargan stoneshaper takes a pet over Logan nearer it and never swings at him; its far ticks land 3-11 off "
          "it, none nearer ==")
    # live (all five captures, level 2, docs/NOTES.md "Shadowspire Cathedral: level 2 live, ..."): its 44 swings that
    # landed all on a pet; within 1 of Logan 3 of its 580 war seconds; its ticks on Logan at 3-11 tiles, never nearer
    w = ssc_world((5265, 2600), [{"key": "gargan stoneshaper", "at": [5261, 2600, -22]}], seed=7, z=-22)
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    pets = sorted(w.pets(), key=lambda p: p.name)
    for p, xy in zip(pets, ((5268, 2600), (5268, 2601))):
        p.mode = "stay"
        w._teleport(p, (*xy, -22))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "specials": []}                  # its swings and its pick alone
    seen = set()
    while w.t < 20.0:
        w.run_until(w.t + 0.5)
        if m.target is not None:
            seen.add(m.target)
    on_logan = [k for _, v, k, _ in hurts if v is w.player]
    check("4 off Logan, 7 off the pets: it took a pet, never Logan, and no swing on him",
          seen and seen <= {p.serial for p in pets} and not on_logan,
          f"targets {[hex(s) for s in seen]} pets {[hex(p.serial) for p in pets]} on Logan {on_logan}")
    far = next(s for s in load("ssc")["specials"]["gargan stoneshaper"] if s.get("id") == "shapes_stone_far")
    got = {}
    for d in (2, 3, 11, 12):
        w._teleport(w.player, (m.x + d, m.y, -22))
        n = len(hurts)
        w._burst(m, {**far, "chance": None})
        got[d] = any(v is w.player for _, v, _, _ in hurts[n:])
    check("...a far tick on Logan at 3 and 11 off it, not at 2 or 12 (min_r 3, radius 11)",
          got == {2: False, 3: True, 11: True, 12: False}, str(got))


def test_ssc_pontiff_volley():
    print("== a spectral pontiff's volley: its spell on the pet it casts at and on each of us within 4 of that pet, in "
          "its reach and sight, not the pet 7 off; one orb after it ==")
    # live 2026-11-15 22:05:38.505 (Shadowspire level 2): fireballs at the noughtilus, Logan 4 off it and the widow;
    # the mephit 7 off the pets spared; 22:05:39.514 one orb (docs/NOTES.md "Shadowspire Cathedral: level 2 live, ...")
    w = ssc_world((5267, 2600), [{"key": "spectral pontiff", "at": [5256, 2604, -23]}], seed=7, z=-22)
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    near, far = sorted(w.pets(), key=lambda p: p.name)
    for p, xy in ((near, (5263, 2602)), (far, (5270, 2598))):
        p.mode = "stay"
        w._teleport(p, (*xy, -22))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    m.hits = m.hits_max = 100000
    m.next_swing = 1e9
    r = m.spec["ranged"]
    m.spec = {**m.spec, "ranged": {**r, "volley": {**r["volley"], "chance": 1.0}}}
    t0 = w.t
    w._impact((t0, m, near.serial))
    spell = {v.serial for _, v, k, _ in hurts if k == "spell"}
    w.run_until(t0 + 2.0)
    orb = [v.serial for _, v, k, _ in hurts if k == "burst" and v is not m]
    check("the spell on the pet and Logan 4 off it, not the pet 7 off; then one orb on those two",
          spell == {near.serial, w.player.serial} and sorted(orb) == sorted([near.serial, w.player.serial]),
          f"spell {[hex(s) for s in spell]} orb {[hex(s) for s in orb]}")


def test_ssc_others():
    print("== Shadowspire's other players: on by default, level 1's crowd the scenario's, level 2's its own arrivals ==")
    from sim.scenario import select_level
    sc = load("ssc")
    l1 = dict(sc["others"])
    select_level(sc, "2")
    check("on by default; 35 an hour on level 1, 30 on level 2 with level 1's other numbers",
          l1["enabled"] and l1["arrive_per_h"] == 35.0 and sc["others"]["enabled"]
          and sc["others"]["arrive_per_h"] == 30.0 and sc["others"]["stay_s"] == l1["stay_s"],
          f"level 1 {l1['arrive_per_h']} level 2 {sc['others']['arrive_per_h']}")


def test_ssc_patrol_named():
    print("== 'All Patrol' on Shadowspire level 1: the click names the floor static over the land 0x244 at -75, so the "
          "server takes it; the pets wake the idle mephit, not us ==")
    # live 2026-11-09 12:02-12:10 (hunt-20261109-120117-0eb1): seven 'All Patrol' clicks at graphic 0, every one
    # "cannot be seen" (500237): graphic 0 is the land at its own height, -75, under the floor at 40 (tamer.ground_target)
    w = ssc_world((5122, 2535), [{"key": "frost mephit", "at": [5110, 2534, 40]}], seed=7, z=40)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    targets = set()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 90 and m.alive:
                loop.tick()
                if m.target is not None:
                    targets.add(m.target)
    finally:
        store.close()
        simclock.uninstall(patched)
    pets = {p.serial for p in w.pets()}
    c = loop.team.counts
    check("a patrol out, none refused; the mephit's targets the pets alone (before: refused, graphic 0)",
          c.get("patrols", 0) >= 1 and not c.get("patrol_refused") and targets and targets <= pets,
          f"patrols {c.get('patrols', 0)} refused {c.get('patrol_refused', 0)} mephit alive {m.alive} targets {targets} "
          f"pets {pets} Logan {w.player.hits} at {w.player.pos}")


def test_ssc_bard_beyond_range():
    print("== an iron gargoyle on the pets 14 tiles off, Logan held back out of its sight: a step into bard range and the "
          "skill (before: 'no bard at ...: 14 tiles off, beyond 10') ==")
    # live 2026-11-15 19:44:26 (hunt-20261115-193909-8e17, Shadowspire level 1): the pets patrolled onto an iron gargoyle
    # at (5116, 2536), Logan at (5130, 2530) out of its sight; no bard skill all fight long, nor at the flamekin, stonekin
    # and winged hulk before and after (user: "patrolled the pets up to some mobs and then stood back and never discorded
    # or provoked that mob")
    w = ssc_world((5130, 2530), [{"key": "iron gargoyle", "at": [5116, 2536, 40]}], seed=7, z=40)
    m = next(m for m in w.mobs.values() if m.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    pets = sorted(w.pets(), key=lambda p: p.name)
    for p, xy in zip(pets, ((5117, 2536), (5117, 2537))):
        w._teleport(p, (*xy, 40))
    m.target, m.threat = pets[0].serial, {pets[0].serial: 50}
    w._warm(m, True)
    m.next_step = 1e9
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop.link.send(tamer.command("all kill"))
            clock.advance(4.0)                      # the pets on it: hurt within ENGAGED_S
            st = loop.state()
            d0 = sim_cheb(w.player.pos, m.pos)
            went = loop.team.bard(st, m.serial, st["world"]["mobiles"][f"0x{m.serial:08X}"])
    finally:
        store.close()
        simclock.uninstall(patched)
    check("from 14 off: a step within 10 of it in its sight, and the skill", d0 > tamer.BARD_RANGE and went
          and loop.team.counts.get("bard", 0) == 1 and sim_cheb(w.player.pos, m.pos) <= tamer.BARD_RANGE,
          f"from {d0} went {went} counts {loop.team.counts} at {w.player.pos} gargoyle {m.pos}")


def test_ssc_pontiff_flee():
    print("== an awake spectral pontiff with Logan and the pets in its sight (the 22:05 death's layout): never targeted, "
          "'All Follow Me' and a walk out of its sight; the pets with us out of it ==")
    # live 2026-11-15 22:05:29-40 (hunt-20261115-215726-37e5, Shadowspire level 2): the pontiff at (5256, 2604) woke with
    # the pets at 7 on a hornbeast and Logan at 11; three orbs and a volley killed him in 11 s. User: "it should just
    # avoid them", "I also get away from pontiffs"
    w = ssc_world((5267, 2600), [{"key": "spectral pontiff", "at": [5256, 2604, -25]}], seed=7, z=-22)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 100)
    pets = sorted(w.pets(), key=lambda p: p.name)
    for p, xy in zip(pets, ((5263, 2602), (5263, 2601))):
        w._teleport(p, (*xy, -25))
    # no crawl here: the fixed fight spot is where the runner goes back to when idle; the crawl keeps out of a
    # never-aggro monster's sight by its zones, so the anchor stands out of it as the crawl's would
    loop.spot = loop.fight_spot = (5271, 2595)
    m.target, m.threat = pets[0].serial, {pets[0].serial: 50}
    w._warm(m, True)
    m.next_step = 1e9                       # live it stood still in war mode, no chase (22:05:29-40, 22:08:15-51)
    targeted, out = set(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 25 and not w.player.ghost:
                loop.tick()
                if loop.engaged is not None:
                    targeted.add(loop.engaged)
            st = loop.state()
            seen = loop.team.flee_seers(st)
    finally:
        store.close()
        simclock.uninstall(patched)
    lines = out.getvalue().splitlines()
    check("a flight out of its sight, the pontiff never the target, none of us in its sight 25 s on, Logan alive",
          loop.team.counts.get("flights", 0) >= 1 and m.serial not in targeted and not seen and not w.player.ghost,
          f"flights {loop.team.counts.get('flights', 0)} targeted {[hex(s) for s in targeted]} seen "
          f"{[o['serial'] for o in seen]} Logan {w.player.hits} at {w.player.pos} pets {[p.pos for p in pets]} "
          f"{[ln for ln in lines if 'flight' in ln][:2]}")


def test_ssc_hunt():
    print("== Shadowspire hunts from home: level 1 in by the 'SSC Inside' row, out by a moongate to Totem and home; level 2 "
          "down level 1's strip, out up level 2's from its floor and across level 1 to the crimson gate ==")
    from sim import run as simrun
    # level 2 is the deadliest in the simulator (34-36 of 48 runs with a death, 2026-11-09): a seed whose run lives to
    # the leave, so the route out (up level 2's strip, across level 1 to the crimson gate) is what the check covers;
    # seed 1 died there after the 2026-11-09 gargoyle change (36 -> 34 of 48 batch deaths: no worse); seed 2 died there
    # after the strips' firing move (2026-11-15: they fire on the move from their tile), seed 1 lived again; seed 1 died
    # there after the pontiff's orb and the flight from it (2026-11-15; level 2 runs with a death 22 -> 21 of 32), seed 4
    # lived; seed 4 died on the walk out with its loot after the players went on by default and level 2's spawns were
    # merged (2026-11-16; 5 of these 24 seeds die, 19 live), seed 1 lives; seed 1 died on the walk out with its loot
    # after 2026-12-14's zone work met main's heal potions on the move (of seeds 1-12 two die either way: 3 and 5 on
    # main 69780ea, 1 and 8 merged), seed 2 lives on both; seed 2 lost Bussin on level 2 (not going back in) after
    # 2026-12-16's charge steps (bc4793a), seed 1 lives again (of seeds 1, 3, 4, 6, 7, 9: 3 and 6 die on the walk out)
    for level, minutes, seed in ((None, 10, 1), ("2", 20, 1)):  # level 2's fought leg across level 1 takes 6-8 minutes
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            r = simrun.run_once(seed, [], scenario="ssc", minutes=minutes, team="phoenix_incubus", dungeon_level=level)
        gates = [e.get("gate") for e in r["leave_events"] if e.get("ok")]
        check(f"level {level or 1}: done, kills there, the gold banked at home, out by a moongate",
              r["outcome"] == "done" and r["kills"] > 0 and r["gold_banked"] > 0 and r["hunt_s"] > 120 and gates,
              f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']} gates {gates}")


PETRAM_L1 = (5600, 2764)      # Mount Petram: level 1's arrival by the tome's 'Mount Petram Cave' row
PETRAM_L3 = (5699, 2801)      # ...level 3's arrival ledge by level 2's teleporter (5571, 2879) (the hunting level)


def petram_world(start, spawns=(), seed=1, z=0, team="phoenix_incubus"):
    from sim import pets
    sc = load("petram")
    pets.select(sc, team)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["others"]["enabled"] = False                     # the layouts' own monsters only (on by default here)
    sc["player"]["start"] = [start[0], start[1], z]
    return World(sc, seed=seed)


def test_petram_week_spawns():
    print("== Mount Petram spawns the same every week (user #17212): its rock guar (level 1) and diamond elemental "
          "(level 3) in a normal week as in a Challenger one, the week's factors on their stats alone; level 3's three "
          "witch harpy spawns, two at (5699, 2813) (the captures' first sightings, #17214/#17215) ==")
    def at(sc, key):
        return sorted(tuple(s["at"][:2]) for s in sc["spawns"] if s["key"] == key)
    normal, chal = load("petram", week="normal"), load("petram", week="challenger")
    for week, sc in (("normal", normal), ("challenger", chal)):
        check(f"{week}: a rock guar at (5607, 2771) and a diamond elemental at (5727, 2794)",
              at(sc, "rock guar") == [(5607, 2771)] and at(sc, "diamond elemental") == [(5727, 2794)],
              f"{at(sc, 'rock guar')} {at(sc, 'diamond elemental')}")
        harpies = at(sc, "witch harpy")
        check(f"{week}: four witch harpies from three spots, two at (5699-5701, 2813-2814), one at (5691, 2834)",
              len(harpies) == 4 and sum(abs(x - 5700) <= 1 and abs(y - 2813) <= 1 for x, y in harpies) == 2
              and (5691, 2834) in harpies, str(harpies))
    wn, wc = World(normal, seed=1), World(chal, seed=1)
    kinds = {m.key for m in wn.mobs.values()}
    check("a normal week's world has both", {"rock guar", "diamond elemental"} <= kinds,
          str(sorted(k for k in kinds if "guar" in k or "diamond" in k)))
    hn, hc = (next(m.hits for m in w.mobs.values() if m.key == "diamond elemental") for w in (wn, wc))
    check("...the Challenger week's diamond elemental on the week's hits factor (1.5)", hc == 1.5 * hn, f"{hn} -> {hc}")


def test_petram_recall_rule():
    print("== Mount Petram's recall rule: beside level 1's four golden gates only; the tome's landing 4 tiles from the "
          "nearest refused, levels 2 and 3 refused; outside allowed ==")
    import escape
    check("a recall beside the golden gate (5629, 2786) is allowed", escape.recall_forbidden((5629, 2788, 40), 0) is None)
    why = escape.recall_forbidden((*PETRAM_L1, 0), 0)
    check("...at the tome's landing (5600, 2764), 4 off (5602, 2768), refused", why is not None and "Petram" in why,
          str(why))
    check("...on level 2 and level 3 refused", escape.recall_forbidden((5600, 2900, -40), 0) is not None
          and escape.recall_forbidden((5750, 2900, -15), 0) is not None)
    check("...outside allowed (Mt. Petram Outside, 733, 758)", escape.recall_forbidden((733, 758, 0), 0) is None)


def test_petram_strips():
    print("== Mount Petram's teleporters fire on the move from their tile: N from level 1's strip into level 2's pocket, "
          "S from level 2's strip back up, never the other way; level 2's marked tile (5571, 2879) on to level 3 ==")
    # live 2026-11-26 20:56:25-34 (capture 20261125_150950): three crossings each way, the step onto the strip confirmed
    # and the next request from it denied with the teleport; S from level 1's landing over its strip and N out of level
    # 2's pocket across its strip walked on
    w = petram_world((5517, 2781))
    _step(w, 0)
    check("a step N onto level 1's strip (5517, 2780): on it, no teleport", w.player.pos[:2] == (5517, 2780),
          str(w.player.pos))
    _step(w, 0)
    check("...the move N from it puts Logan in level 2's pocket (5570, 2866)", w.player.pos[:2] == (5570, 2866),
          str(w.player.pos))
    _step(w, 0)
    _step(w, 0)
    check("...N out of the pocket across level 2's strip: on level 2 at (5570, 2864)", w.player.pos[:2] == (5570, 2864),
          str(w.player.pos))
    _step(w, 4)
    _step(w, 4)
    check("...back S onto the strip and S from it: below level 1's strip (5517, 2779)", w.player.pos[:2] == (5517, 2779),
          str(w.player.pos))
    _step(w, 4)
    _step(w, 4)
    check("...S over level 1's strip from its landing: on level 1 at (5517, 2781)", w.player.pos[:2] == (5517, 2781),
          str(w.player.pos))
    w = petram_world((5571, 2880), z=-20)
    _step(w, 0)
    _step(w, 0)
    check("level 2: N onto (5571, 2879) and N from it: level 3's arrival ledge (5699, 2801)",
          w.player.pos[:2] == PETRAM_L3, str(w.player.pos))


def test_petram_routes():
    print("== the runner's routes over Mount Petram's teleporters (harness/data/teleporters.json `dirs`): out of level 2's "
          "pocket across its strip without firing it; level 2's marked tile (5571, 2879) only when aimed at; out of level "
          "1's landing pocket S across its strip, never by a move N off it ==")
    import tempfile
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    w = petram_world((5570, 2866), z=50)                           # level 2's pocket below its strip
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    store = memory.Memory(db)
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)

    def fired(mv, path):
        rules = mv.one_way(0)
        return [(a, b) for a, b in zip(path, path[1:])
                if a in rules and pathfind.fires(rules[a], nav.direction(a, b), mv.plan_z.get(a))]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            mv = loop.mover
            st = loop.state()
            gate, _ = mv.plan(st, nav.within((5639, 2888), 0), mobiles=False)
            gate_fired = fired(mv, gate) if gate else None
            w._teleport(w.player, (5573, 2880, -20))               # the marked tile's room (x 5571-5574)
            st = loop.state()
            down, _ = mv.plan(st, nav.within((5571, 2879), 0), mobiles=False)
            w._teleport(w.player, (5517, 2779, 0))                 # level 1's landing: walls N, W and E, its strip S
            st = loop.state()
            off1, _ = mv.plan(st, nav.within((5517, 2790), 0), mobiles=False)
            off1_fired = fired(mv, off1) if off1 else None
    finally:
        simclock.uninstall(patched)
    check("level 2's pocket to its crimson gate (5639, 2888): a route, no move that fires the strip",
          gate is not None and gate_fired == [], f"{gate and len(gate)} steps, firing {gate_fired}")
    check("...aimed at (5571, 2879): a route onto it", bool(down) and down[-1] == (5571, 2879), str(down))
    check("level 1's landing to the floor south: across the strip, no move that fires it",
          off1 is not None and any(t in mv.one_way(0) for t in off1) and off1_fired == [],
          f"{off1 and len(off1)} steps, firing {off1_fired}")


def test_petram_on_tile():
    print("== standing on Mount Petram's level 2 tile (5571, 2879) facing NW (live 2026-11-26 22:38:45: three moves NW "
          "fired nothing): the walk in's leg sends the move N that fires it; and a walk off it plans (not every move "
          "from it fires) ==")
    import tempfile
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    w = petram_world((5571, 2879), z=-20)
    w.player.d = 7
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    store = memory.Memory(db)
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, store, args)
            gate, _ = loop.mover.plan(loop.state(), nav.within((5639, 2888), 0), mobiles=False)
            loop.walk_in_legs([(5571, 2879)])
    finally:
        simclock.uninstall(patched)
    check("from the tile a route to level 2's crimson gate (5639, 2888)", gate is not None and len(gate) > 1,
          str(gate and len(gate)))
    check("...and the walk in's leg from on it: on level 3's ledge (5699, 2801)", w.player.pos[:2] == PETRAM_L3,
          str(w.player.pos))


def test_petram_patrol_creek():
    print("== 'All Patrol' only to a spot the pets can walk to: Mount Petram level 3's witch harpy across the creek "
          "(13 off, its spots in sight, 57 steps round) gets none; one on our side of it gets one ==")
    # live 2026-11-26 23:04:21 (hunt-20261126-224331-cc00): "'All Patrol' to (5716, 2817), 2 from the witch harpy at 13
    # tiles", AlaFlambe stuck at 9 tiles across the creek, the patrol timed out (user: "trying to patrol pets across a
    # creek it can't cross"); without the walk rule this layout patrols to (5715, 2817)
    out = {}
    for name, at in (("across", [5717, 2819, 30]), ("near", [5705, 2814, 35])):
        w = petram_world((5711, 2806), [{"key": "witch harpy", "at": at}], z=35)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                sent = loop.team.patrol_pull(loop.state(), m.serial, any_kind=True)
            out[name] = (sent, loop.team.patrol)
        finally:
            store.close()
            simclock.uninstall(patched)
    check("the harpy across the creek: no 'All Patrol' (before: to (5716, 2817))",
          not out["across"][0] and out["across"][1] is None, str(out["across"]))
    check("...one on our side of it: 'All Patrol' to a spot beside it", out["near"][0] and out["near"][1] is not None,
          str(out["near"]))


def test_petram_idols_strip():
    print("== the walk in past Mount Petram level 1's idols (sim/fight2017.py, the 20:17 and 00:32 passes, Challenger "
          "week): the commands past the speech throttle; at the idols' first shot 'All Guard Me' and on without a "
          "stop, 'All Follow Me' before the step, no pet left on level 1; seeds 1-3 ==")
    # live 2026-12-13 20:16:53-20:17:08 (hunt-20261213-201609-79f4): "All Follow Me" 0.27 s after "All Guard Me",
    # ignored; the pets fought the idols, "waiting for the pets (Bussin at 9)" at (5518, 2782) 5-11 tiles from four
    # awake idols, 100 -> 0 in 8 s (docs/NOTES.md "Mount Petram: dead to the idols at level 1's strip"). Live
    # 2026-12-14 00:32:25-37 (hunt-20261214-003132-87b9): on follow, three idols' volleys all on Logan, 100 -> 30
    # through the strip; user 2026-12-14: the pets guard at the first shot, Logan walks on (loop_hunt.walk_in_guarded)
    import aggro
    from sim import fight2017

    def run(lost, shy=True, gap=None, at="2017"):
        was, keep = aggro.SHY_EXTRA, tamer.SAY_GAP_S
        if not shy:
            aggro.SHY_EXTRA = frozenset(was - {"watcher idol", "broken idol"})
        if gap is not None:
            tamer.SAY_GAP_S = gap
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return [fight2017.one(seed, lost_follow=lost, at=at) for seed in (1, 2, 3)]
        finally:
            aggro.SHY_EXTRA, tamer.SAY_GAP_S = was, keep

    def guarded(r) -> str | None:
        """None when the pass went the guarded walk's way: an 'All Guard Me' by the idols' first number on Logan (none:
        any), 'All Follow Me' after it and before the step through, no stand (walk_in_fight) or wait for the pets, no
        pet left on level 1, through alive; else what broke."""
        g = next((t for t, c in r["cmds"] if c == "G"), None)
        f = next((t for t, c in r["cmds"] if c == "F" and g is not None and t > g), None)
        if not r["through"] or r["dead"]:
            return "not through alive"
        if g is None or not any("shooting at us on the way in; the pets guard, walking on" in ln for ln in r["log"]):
            return "no guard at the shot"
        if r["first_idol_s"] is not None and g > r["first_idol_s"] + 1.0:
            return f"the guard {g} s, the first idol number {r['first_idol_s']} s"
        if f is None or f > r["s"]:
            return "no follow before the step"
        if any("on the way in; the pets guard" in ln and "walking on" not in ln or "waiting for the pets" in ln
               for ln in r["log"]):
            return "a stand or a wait"
        return f"pets left {r['left']}" if r["left"] else None
    rows = run(False)
    check("20:17, the 'All Follow Me' taken (none throttled), no wait for the pets, through the strip alive in each seed",
          all(r["throttled"] == 0 and r["through"] and not r["dead"]
              and not any("waiting for the pets" in ln for ln in r["log"]) for r in rows),
          " | ".join(f"seed {r['seed']}: throttled {r['throttled']} through {r['through']} {r['s']} s" for r in rows))
    check("...the guarded walk: 'All Guard Me' at the idols' first shot, on without a stop, 'All Follow Me' before the "
          "step, no pet left", all(guarded(r) is None for r in rows),
          " | ".join(f"seed {r['seed']}: {guarded(r) or 'ok'} {r['said']}" for r in rows))
    before = run(False, gap=0.0)
    check("...with tamer.SAY_GAP_S 0 the walk's commands are throttled as live",
          all(r["throttled"] for r in before), " | ".join(f"seed {r['seed']}: throttled {r['throttled']}" for r in before))
    rows = run(False, at="0032")
    check("00:32 on follow: the guarded walk in each seed (the guard at the first shot, no stop, the follow before the "
          "step, no pet left)", all(guarded(r) is None for r in rows),
          " | ".join(f"seed {r['seed']}: {guarded(r) or 'ok'} {r['said']} low {r['low']}" for r in rows))
    rows = run(True)
    check("20:17, the follow lost (as live): the guarded walk, no death, under 6.5 s in an idol's shot each seed",
          all(any("the pets guard, walking on" in ln for ln in r["log"]) and not r["dead"] and r["shot_s"] < 6.5
              for r in rows),
          " | ".join(f"seed {r['seed']}: shot {r['shot_s']} s low {r['low']} {r['said']}" for r in rows))
    before = run(True, shy=False)
    check("...the idols not shy: no guarded walk, Logan longer in their shot",
          not any("the pets guard, walking on" in ln for r in before for ln in r["log"])
          and sum(r["shot_s"] for r in before) > sum(r["shot_s"] for r in rows) + 3,
          " | ".join(f"seed {r['seed']}: shot {r['shot_s']} s low {r['low']}" for r in before))


def test_petram_dash_melee():
    print("== Mount Petram level 1, attacked by an amber elemental 4 steps from the north strip (sim/fight2133.py, the "
          "21:33 layout, Challenger week, the idols woken as live): the dash's potion on the move, no stop beside it, "
          "the strip's firing move at once; seeds 31 and 35 ==")
    # live 2026-12-14 21:33:55-58 (hunt-20261214-212535-2d8f): its swing -23 beside Logan, the dash's potion stop at 77
    # there, 1.52 s beside it in its shards (-32) and a broken idol's volley, dead on the strip by 1 hit (docs/NOTES.md
    # "Mount Petram: dead dashing past an amber elemental (2026-12-14 21:33)"). Main 4b3523f's runner here: both seeds
    # dead (125 and 123 on him, the potion beside it, a second on the strip waiting for a teleport the step onto it
    # never fires). Main a8a78a9 held the potion while it stood within 2 (DASH_POTION_R); since drink_on_the_move the
    # potion goes out between the dash's steps
    from sim import fight2133
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rows = [fight2133.one(seed) for seed in (31, 35)]
    check("alive and through the strip on level 2, each seed", all(not r["dead"] and r["through"] for r in rows),
          " | ".join(f"seed {r['seed']}: dead {r['dead']} low {r['low']} by {r['by']}" for r in rows))

    def dash(r):
        i = next(i for i, ln in enumerate(r["log"]) if "through it now" in ln)
        j = next(j for j, ln in enumerate(r["log"]) if j > i and ": arrived at" in ln)
        return r["log"][i + 1:j]
    check("...the potion drunk on the dash, which planned its route once (no stop for it), each seed",
          all(any("heal potion: " in ln for ln in dash(r)) and sum(": route " in ln for ln in dash(r)) == 1
              for r in rows), " | ".join(f"seed {r['seed']}: {dash(r)}" for r in rows))


def test_petram_brood_alone():
    print("== Mount Petram level 3, a broodguard woken on Logan while the pets fight a volt wisp 5-10 off "
          "(sim/fight1318.py, the 13:18 layout, Challenger week): 'All Kill' at it, not left alone under its swings "
          "from 2, no vet channel on himself beside it; seeds 1-3 ==")
    # live 2026-12-14 13:18:20-31 (hunt-20261214-125733-04ed): it swung on Logan from 2 for 8 s, the pets on guard on
    # the wisp, no 'All Kill' (the runner's reach for it 1; Team.engaged took his own swings' numbers for the pets'), a
    # Discordance and the vet supplies on himself at 29/100 instead; 90 -> 12 (docs/NOTES.md "Mount Petram: alone with a
    # broodguard"). Main d7ac76e's runner here: seeds 1-3 alone 5.1, 12.5 and 8.0 s, no 'All Kill', a vet channel on
    # himself beside it in each; with the broodguard's reach 2 but no alone_kill 0.9, 6.7 and 3.8 s. Since the evening
    # of 2026-12-14 the cover takes him out of the wisp's reach first (tamer.COVER_HOLDERS: its shot holds us), alone
    # 0.0 s in each seed, and alone_kill is checked with that cover held by the pets as before
    import tamer
    from sim import fight1318
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rows = [fight1318.one(seed) for seed in (1, 2, 3)]
    check("alive, under 4 s with a melee monster swinging on him and no pet on it, no vet channel on himself beside "
          "it, each seed", all(not r["dead"] and r["alone_s"] < 4.0 and not r["vet_on_us"] for r in rows),
          " | ".join(f"seed {r['seed']}: alone {r['alone_s']} s vet {r['vet_on_us']} low {r['low']} {r['said']}"
                     for r in rows))
    held = (tamer.COVER_HOLDERS, tamer.TO_PET_HOLDERS)
    tamer.COVER_HOLDERS = tamer.TO_PET_HOLDERS = False
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rows = [fight1318.one(seed) for seed in (1, 2, 3)]
    finally:
        tamer.COVER_HOLDERS, tamer.TO_PET_HOLDERS = held
    check("...with the cover from the wisp held by the pets: 'All Kill' at it as it swings on him alone (alone_kill) in "
          "a seed at least", any(any(ln[9:].startswith("alone with a terathan broodguard") for ln in r["log"])
                                 for r in rows))


def test_petram_harpy_reach():
    print("== Mount Petram level 3, awake witch harpies cast from 14 (sim/fight1455.py, Challenger week): no cover walk "
          "'out of its shot' to a tile it reaches; at 13:58 out of both harpies' shot (not held by the pets), no vet "
          "channel on himself in it; seeds 1-3 ==")
    # live 2026-12-14 14:55:26-46 (hunt-20261214-145316-4913) four cover walks "out of its shot" ended 13 off a witch
    # harpy (the runner's caster reach 12, its bolts landing from 14), two harpies 100 -> 4 in 2.75 s; 13:58:52-13:59:07
    # (hunt-20261214-125733-04ed) the cover to 13 and 14 off two, two vet channels on himself there, 100 -> 4 (docs/NOTES.md
    # "Mount Petram: the witch harpy's burst (2026-12-14)"). Main 1fe28fe's runner here: 14:55 a cover into its reach 2
    # times in each seed, 226, 247 and 105 on Logan; 13:58 in a harpy's shot 39.7 s mean, 9 vet channels on himself in
    # it. This branch: 85, 40, 45; 2.1 s each, none
    from sim import fight1455
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rows = [fight1455.one(seed, at="1455") for seed in (1, 2, 3)]
        late = [fight1455.one(seed, at="1358") for seed in (1, 2, 3)]
    check("14:55: alive, no cover walk to a tile in an awake harpy's reach and sight, under 300 on Logan in all",
          all(not r["dead"] and not r["covers_in_reach"] for r in rows) and sum(r["taken"] for r in rows) < 300,
          " | ".join(f"seed {r['seed']}: covers {r['covers']} in reach {r['covers_in_reach']} taken {r['taken']} "
                     f"low {r['low']}" for r in rows))
    check("13:58: alive, under 6 s in an awake harpy's reach and sight, no vet channel on himself in it, each seed",
          all(not r["dead"] and r["shot_s"] < 6.0 and not r["vet_shot"] for r in late)
          and any("burst from 2: not held by the pets" in ln for r in late for ln in r["log"]),
          " | ".join(f"seed {r['seed']}: in its shot {r['shot_s']} s vet {r['vet_shot']} taken {r['taken']}" for r in late))


def test_petram_wisp_shot():
    print("== Mount Petram level 3, an awake volt wisp on the pets after 'All Patrol' 14 off it (sim/fight1848.py, the "
          "18:47:47 layout, Challenger week, its shot on every 3.4 s turn as live): no walk to a hurt pet into its "
          "shot, the cover out of it not held by the pets; seeds 1-3 ==")
    # live 2026-12-14 18:47:57-18:48:05 (hunt-20261214-174001-302b): "to a hurt pet: AlaFlambe (78%) in reach from the
    # volt wisp's shot, not a disease shooter: going in" from 14 off it to 11, then "no tile out of its shot within 4 of
    # the pets; staying by them"; its shock held him 3.1 s twice and its spell on all three of us, 100 -> 2 in 3.97 s
    # (docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan (2026-12-14)"). Main 1091e5e's
    # runner here: a walk in in each seed, 222, 149 and 253 on Logan, lowest 33, 32, 25
    from sim import fight1848
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rows = [fight1848.one(seed, land_p=1.0) for seed in (1, 2, 3)]
    check("alive, no 'going in' to a hurt pet in the wisp's shot, under 200 on Logan in all three",
          all(not r["dead"] and not r["going_in"] for r in rows) and sum(r["taken"] for r in rows) < 200,
          " | ".join(f"seed {r['seed']}: going in {r['going_in']} taken {r['taken']} low {r['low']} {r['said']}"
                     for r in rows))
    check("...the cover out of its shot not held by the pets ('its shot holds us') in every seed",
          all(r["covers_unheld"] for r in rows), " | ".join(f"seed {r['seed']}: covers {r['covers']} unheld "
                                                            f"{r['covers_unheld']}" for r in rows))


def test_corpse_run_floors():
    print("== the corpse run on any floor of the dungeon (Mount Petram): a level 3 run takes a level 1 corpse on its walk "
          "in, before the strip; a level 1 run fetches a level 2 corpse through the strip and comes back; a level 2 run "
          "fetches a level 3 corpse and, no way back up, leaves by level 3's moongate ==")
    # live 2026-12-13 20:17:08: "corpse run: recorded the death at (5518, 2782) in Mount Petram", a level 3 run's walk in
    # on level 1; the next run walked past it (the record read only on the crawl's floor) (user: "It should do a corpse
    # run no matter what floor the corpse is on")
    cases = {"l1 on the way": dict(tile=(5555, 2776), start=(*PETRAM_L1, 0), at_hunt=False, level=None, z=0),
             "l2 from l1": dict(tile=(5573, 2880), start=(*PETRAM_L1, 0), at_hunt=True, level="1", z=-20),
             "l3 from l2": dict(tile=(5705, 2808), start=(5570, 2866, 50), at_hunt=True, level="2", z=35)}
    out = {}
    for name, c in cases.items():
        code, log, w, evs, rec = corpse_run_sim(300.0, scenario="petram", timeout=240, **c)
        out[name] = (code, [ln for ln in log.splitlines()], w, evs, rec)
    code, lines, w, evs, rec = out["l1 on the way"]
    looted = next((i for i, ln in enumerate(lines) if "corpse run: looted (6 taken" in ln), None)
    tele = next((i for i, ln in enumerate(lines) if "teleported to [5570, 2866" in ln or "teleported to [5569, 2866"
                 in ln or "teleported to [5571, 2866" in ln), None)
    check("level 1's corpse on a level 3 run: 'lies on this floor, before the teleporter at 5517,2780: to it first', "
          "looted (6 items) before the strip, then on to level 3; the record cleared",
          any("lies on this floor, before the teleporter at 5517,2780" in ln for ln in lines) and looted is not None
          and tele is not None and looted < tele and any("teleported to [5699, 2801" in ln for ln in lines)
          and [e["data"]["outcome"] for e in evs] == ["looted"] and rec is None,
          " | ".join(ln for ln in lines if "corpse run" in ln or "teleported to" in ln)[-900:])
    code, lines, w, evs, rec = out["l2 from l1"]
    back = next((i for i, ln in enumerate(lines) if "corpse run: back on the hunt's floor" in ln), None)
    check("level 2's corpse on a level 1 run: through the strip to it, looted, back up level 2's strip onto level 1, "
          "hunting on", any("lies on another floor: through the teleporter(s) at 551" in ln for ln in lines)
          and w.metrics.get("own_corpse_items") == 6 and back is not None and rec is None
          and not any("no way back" in ln for ln in lines),
          " | ".join(ln for ln in lines if "corpse run" in ln)[-900:])
    code, lines, w, evs, rec = out["l3 from l2"]
    check("level 3's corpse on a level 2 run: through (5571, 2879), looted, no way back: out by level 3's moongate "
          "(5690, 2885) to Totem and home",
          any("lies on another floor: through the teleporter(s) at 5571,2879" in ln for ln in lines)
          and w.metrics.get("own_corpse_items") == 6
          and any("no way back to the hunt's floor" in ln and "(5690, 2885)" in ln for ln in lines)
          and any("LEAVING by the moongate at (5690, 2885)" in ln for ln in lines)
          and sim_cheb(w.player.pos, SIM_HOME) <= 5 and code == 0,
          f"exit {code} at {w.player.pos}: " + " | ".join(ln for ln in lines if "corpse run" in ln or "LEAVING" in ln)[-900:])


def test_petram_hunt():
    print("== Mount Petram hunts from home: level 3 (the default) through level 1's strip and level 2's teleporter, out by "
          "its crimson moongate; level 1 out by a golden one; both to Totem and home ==")
    from sim import run as simrun
    # level 3 for 30 minutes, the batches' length: at 12 the time-up leave's fought leg (600 s among level 3's minotaur
    # respawns by the gate) and a restart for a lagging pet outlast the simulator's --timeout + 180 s and the run aborts
    # (seed 1, 2026-11-26); live runs have no --timeout
    for level, minutes, seed in ((None, 30, 1), ("1", 8, 1)):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            r = simrun.run_once(seed, [], scenario="petram", minutes=minutes, team="phoenix_incubus",
                                dungeon_level=level)
        gates = [e.get("gate") for e in r["leave_events"] if e.get("ok")]
        check(f"level {level or 3}: done, kills there, the gold banked at home, out by a moongate",
              r["outcome"] == "done" and r["kills"] > 0 and r["gold_banked"] > 0 and r["hunt_s"] > 120 and gates,
              f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']} gates {gates}")


INF_OUT = (1997, 3230)        # Inferno: the tome's 'Inferno' landing outside, 12 tiles south of the entrance teleporter
INF_L1 = (7598, 2219)         # ...level 1's arrival by the entrance (its gateway (7587-7589, 2100) north)
INF_L2 = (7920, 2370)         # ...level 2's arrival by the gateway (the default hunting level)
INF_L3 = (8088, 2167)         # ...level 3's arrival by level 2's south teleporter (7993, 2193-2194)
INF_OPEN = (7944, 2331, -73)  # ...level 2: open floor 8 tiles every way round, 39 steps from the arrival
INF_TEAM = "AlaFlambe, Bussin"


def inferno_world(start, spawns=(), seed=1, z=-60):
    from sim import pets
    sc = load("inferno")
    pets.select(sc, INF_TEAM)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z]
    return World(sc, seed=seed)


def test_inferno_recall_rule():
    print("== Inferno's recall rule: beside level 1's golden gate only; its arrival 50 tiles south refused, levels 2 and 3 "
          "refused; the tome's landing outside allowed ==")
    import escape
    check("a recall beside the golden gate (7596, 2169) is allowed", escape.recall_forbidden((7596, 2171, 35), 0) is None)
    why = escape.recall_forbidden((*INF_L1, 35), 0)
    check("...at level 1's arrival (7598, 2219) refused", why is not None and "Inferno" in why, str(why))
    check("...on level 2, level 3 and level 4 refused", all(escape.recall_forbidden(p, 0) is not None for p in
                                                           ((*INF_L2, -60), (*INF_L3, 0), (8386, 2318, -44))))
    check("...at the tome's 'Inferno' landing outside allowed", escape.recall_forbidden((*INF_OUT, 25), 0) is None)
    check("its gates for a ghost: the two death gates with the five seen alive; alive only those five",
          {(7987, 2266), (8123, 2158)} <= set(escape.dungeon_gates((*INF_L2, -60), 0, ghost=True))
          and set(escape.dungeon_gates((*INF_L2, -60), 0)) >= {(7596, 2169), (7858, 2234), (7753, 2139), (8209, 2232),
                                                               (8203, 2112)}
          and not {(7987, 2266), (8123, 2158)} & set(escape.dungeon_gates((*INF_L2, -60), 0)))


def test_inferno_teleporters():
    print("== Inferno's teleporters fire on the step onto them: the entrance outside to level 1, its gateway to level 2, "
          "level 2's south one to level 3; the seeds (teleporters.json) are the scenario's; the runner's routes to each "
          "level's gates and on down never cross one unaimed ==")
    # live 2026-12-14 (captures 20261214_103906, _162905, _215529): 22 of 22 crossings, the step toward the tile denied
    # with the teleport; (1998, 3219) N at 12:36:17, (7588, 2101) N at 12:38:39, (7992, 2193) E at 12:48:04
    import tempfile
    import agent_link
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    w = inferno_world((1998, 3221), z=25)
    for want in ((1998, 3220), (1998, 3219), INF_L1):
        _step(w, 0)
        check(f"a step N: at {want}", w.player.pos[:2] == want, str(w.player.pos))
    w._teleport(w.player, (7588, 2102, -30))
    _step(w, 0)
    _step(w, 0)
    check("N onto level 1's gateway (7588, 2100): level 2's arrival (7920, 2370)", w.player.pos[:2] == INF_L2,
          str(w.player.pos))
    w._teleport(w.player, (7991, 2193, 17))
    _step(w, 2)
    _step(w, 2)
    check("E onto level 2's south teleporter (7993, 2193): level 3's arrival (8088, 2167)", w.player.pos[:2] == INF_L3,
          str(w.player.pos))
    sc = load("inferno")
    seeds = {tuple(t["from"]): tuple(t["to"][1:]) for t in agent_link.teleporter_seeds()
             if "Inferno" in t.get("note", "")}
    check("the 19 seeds are the scenario's teleporters, none one-way",
          len(seeds) == 19 and seeds == {tuple(t["from"]): tuple(t["to"]) for t in sc["teleporters"]}
          and not any("dirs" in t or "z" in t for t in sc["teleporters"]), str(len(seeds)))
    tele = set(seeds)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    store = memory.Memory(db)
    routes = {}
    for level, start, z, goals in (("1", INF_L1, 35, ((7596, 2169), (7588, 2100))),
                                   (None, INF_L2, -60, ((7858, 2234), (7753, 2139), (7993, 2193))),
                                   ("3", INF_L3, 0, ((8209, 2232), (8203, 2112)))):
        w = inferno_world(start, z=z)
        link, clock = link_for(w)
        args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                                 + ["--memory", db, "--seed", "1", "--human", "off"])
        patched = simclock.install(clock)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                loop = loop_hunt.HuntLoop(link, store, args)
                st = loop.state()
                for goal in goals:
                    path, _ = loop.mover.plan(st, nav.within(goal, 0 if goal in tele else 1), mobiles=False)
                    routes[(level or "2", goal)] = path
        finally:
            simclock.uninstall(patched)
    bad = {k: p and [t for t in p[:-1] if tuple(t) in tele and tuple(t) != tuple(p[0])] for k, p in routes.items()}
    check("a route from each level's arrival to its gates (and to the teleporter down), no teleporter tile on the way",
          all(routes.values()) and not any(bad.values()),
          str({k: (p and len(p), bad[k]) for k, p in routes.items()}))


def test_inferno_gateway_blockers():
    print("== Inferno level 1's gateway: the yellow-bar pack llama and the frozen oxen by the strip (and an infernal "
          "soldier idle beside them) never act; the walk in goes past them through the gateway within a minute, no "
          "hold, front, step-in or duck on them, no ERROR ==")
    # live 2026-12-16 (hunt-20261215-235554-940b .. -022636-a9fa; docs/NOTES.md "Inferno: the yellow-bar pack animals by
    # level 1's gateway"): 26 holds, 9 fronts, 9 step-ins with no act, 13 ducks, 9 targets on them over 4 runs; the
    # leg stood up to ~3 min before the gateway (visit 4 of hunt-20261215-235554-940b 6 min). 02:17:54-02:18:11
    # (hunt-20261216-014104-377b): a step-in at the llama, 'holding here: highly trained demolition ox ahead', 'no front',
    # 'no All Patrol', then the portcullis's "no route" (test_inferno_gateway_shut). Before threats.FLAG_YELLOW_BAR the
    # walk in past them took 83.6 s (nightly's layout from (7580, 2132)) and 110 s (this one), after it 7.9 s and 26 s
    llama, ox = "questionably trained explosive pack llama", "highly trained demolition ox"
    w, err, dt, lines = _gateway_walk_in([{"key": llama, "at": [7588, 2114, -30]}, {"key": ox, "at": [7588, 2110, -30]},
                                          {"key": ox, "at": [7587, 2110, -30]},
                                          {"key": "infernal soldier", "at": [7585, 2106, -30]}])
    blockers = [m for m in w.mobs.values() if m.kind == "monster" and m.key != "infernal soldier"]
    flags = sorted(w._flags(m, m.warmode) for m in blockers)
    check("the sim shows them as live: the llama 0x08, the oxen 0x09 (yellow bar, the oxen frozen)",
          flags == [0x08, 0x09, 0x09], str(flags))
    check("through the gateway onto level 2 within a minute, alive, no ERROR, the pack animals unharmed and never acting",
          err is None and w.player.alive and sim_cheb(w.player.pos, INF_L2) <= 3 and dt <= 60.0
          and all(m.alive and m.hits == m.hits_max and m.target is None and not m.warmode for m in blockers),
          f"err {err!r} at {w.player.pos} after {dt:.0f} s | " + " | ".join(lines[-8:])[-900:])
    check("no hold, front, patrol or duck for them", not any(
        k in ln for ln in lines for k in ("pack llama", "demolition ox")), " | ".join(
        ln for ln in lines if "pack llama" in ln or "demolition ox" in ln)[:600])
    # the corridor (x 7584-7591) filled wall to wall by them a tile before the strip (y 2102): Logan through one with a
    # shove (full stamina), the pets behind them within reach of the strip (they come through on 'All Follow Me')
    w, err, dt, lines = _gateway_walk_in([{"key": llama if x % 2 else ox, "at": [x, 2102, -30]}
                                          for x in range(7584, 7592)])
    check("idle ones filling the corridor wall to wall: through with a shove within a minute, no ERROR",
          err is None and sim_cheb(w.player.pos, INF_L2) <= 3 and dt <= 60.0 and w.metrics["shoves"] >= 1,
          f"err {err!r} at {w.player.pos} after {dt:.0f} s, {w.metrics['shoves']} shoves | "
          + " | ".join(lines[-6:])[-700:])


def _gateway_walk_in(spawns, wall_s: float | None = None, legs: bool = False):
    """Inferno level 1's walk in from (7578, 2123) to the gateway (7588, 2100), fought (--fight-via) as live, with
    `spawns`; `wall_s`: its portcullis down across (7585-7591, 2103) that long first (World.add_wall, tiledata
    'portcullis' 0x8DDD as live). `legs`: walk_in_legs, so a WalkInOver comes out. (world, the Abort's or
    WalkInOver's text or None, sim seconds, log lines)."""
    import tempfile
    import loop_hunt
    import memory
    from sim import run as simrun
    w = inferno_world((7578, 2123), spawns, z=-30)
    if wall_s is not None:
        w.add_wall([(x, 2103) for x in range(7585, 7592)], life_s=wall_s, graphic=0x8DDD)
    link, clock = link_for(w)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    tele = ["7588", "2100"]
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, ["--no-songs", "--enter-via", *tele,
                                                                       "--fight-via", *tele], 10, at_hunt=False)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    store = memory.Memory(db)
    err, t0 = None, w.t
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.walking_in = True
            try:
                if legs:
                    loop.walk_in_legs([(7588, 2100)])
                else:
                    loop.walk_in([(7588, 2100)])
            except (loop_hunt.Abort, loop_hunt.WalkInOver) as e:
                err = f"{type(e).__name__}: {e}"
    finally:
        store.close()
        simclock.uninstall(patched)
    return w, err, w.t - t0, buf.getvalue().splitlines()


def test_inferno_gateway_shut():
    print("== Inferno level 1's gateway portcullis down across the way: the walk in waits where it stands and goes "
          "through once it is up, no ERROR; still down after the wait: the leave by the gold moongate, not the error ==")
    # live 2026-12-16 02:18:11, 02:24:29, 02:29:41 (hunt-20261216-014104-377b, -022057-429d, -022636-a9fa): the
    # portcullis (0x8DDD, z -30) down on all of (7585-7591, 2103) from 02:17:55, "no route from (7578, 2121)" and the
    # escape home three runs in a row; at 01:43 two of its pieces were up and the walk in went through
    # (docs/NOTES.md "Inferno: the gateway's portcullis")
    w, err, dt, lines = _gateway_walk_in([], wall_s=40.0)
    shut = [ln for ln in lines if "the way is shut" in ln]
    check("down 40 s: waited out, then through onto level 2, no ERROR",
          err is None and sim_cheb(w.player.pos, INF_L2) <= 3 and shut and "portcullis" in shut[0]
          and any("the way is open again" in ln for ln in lines) and dt <= 90.0,
          f"err {err!r} at {w.player.pos} after {dt:.0f} s | " + " | ".join(lines[-6:])[-700:])
    w, err, dt, lines = _gateway_walk_in([], wall_s=3600.0, legs=True)
    check("down for good: the leave by the gold moongate after the wait (WalkInOver), not 'no route'",
          err is not None and err.startswith("WalkInOver") and "still shut" in err and "no route" not in err,
          f"err {err!r} at {w.player.pos} after {dt:.0f} s | " + " | ".join(lines[-4:])[-500:])


def test_inferno_lava_pool():
    print("== a lava elemental's death leaves a lava pool: 13-14 tiles within 3 of it for 30-31 s, each with its hued art "
          "and the glow the runner takes for a field; Logan on one: a first number 0.2 s in, then one every 1.02 s; a "
          "pet on one: none; off it and after it: none ==")
    # live 2026-12-14 12:41:42.7 (capture 20261214_103906): the pool at (8016-8021, 2282-2288); Logan stepped in at
    # 12:41:56.7: 6, then 10, 14, 13, 12 a tick 1.01-1.04 s apart, dead at 12:42:01.5 (docs/NOTES.md "Inferno: dead in
    # a lava pool"); the pets 17.7 s on pool tiles in all, no tick
    import agent_link
    x, y = INF_L2[0], INF_L2[1] - 12
    w = inferno_world(INF_L2, [{"key": "lava elemental", "at": [x, y, -60]}])
    link, _clock = link_for(w)
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    sp = next(s for s in m.spec["specials"] if s["kind"] == "death_pool")
    w.player.hits = w.player.hits_max = 100000
    w._teleport(w.player, (x + 6, y, w.stand_z(x + 6, y, -60)))
    w.run_until(w.t + 0.5)
    at = m.pos[:2]
    w.die(m, None)
    t0 = w.t
    tiles = sorted({(it["x"], it["y"]) for it in w.items.values() if it.get("kind") == "pool"})
    arts = collections.Counter((it["graphic"], it.get("hue", 0)) for it in w.items.values() if it.get("kind") == "pool")
    check("13-14 pool tiles within 3 of where it died, the art 0x122A hue 2839 and the glow 0x3735 on each",
          len(tiles) in (13, 14) and all(max(abs(tx - at[0]), abs(ty - at[1])) <= 3 for tx, ty in tiles)
          and arts == {(0x122A, 2839): len(tiles), (0x3735, 0): len(tiles)}, f"{len(tiles)} tiles, {dict(arts)}")
    w.run_until(w.t + 0.3)
    fields = agent_link.Mover.fields(link.state())
    check("...the runner's Mover reads every pool tile as a field (a wall for its plans)",
          {(it["x"], it["y"]) for it in fields.values()} == set(tiles), f"{len(fields)} fields")
    pet = w.pets()[0]
    pet.mode, pet.hits, pet.hits_max = "stay", 100000, 100000
    w._teleport(pet, (*tiles[0], w.stand_z(*tiles[0], -60)))
    free = next((tx, ty) for tx in range(at[0] - 5, at[0] + 6) for ty in range(at[1] - 5, at[1] + 6)
                if (tx, ty) not in tiles and max(abs(tx - at[0]), abs(ty - at[1])) == 5)
    w._teleport(w.player, (*free, w.stand_z(*free, -60)))
    w.run_until(w.t + 3.0)
    check("beside the pool: no number on Logan", not [h for h in hurts if h[2] == "pool"], str(hurts[-3:]))
    w._teleport(w.player, (*tiles[1], w.stand_z(*tiles[1], -60)))
    t_in = w.t
    w.run_until(t_in + 4.6)
    ticks = [(round(t - t_in, 2), n) for t, v, k, n in hurts if k == "pool" and v is w.player]
    check("on a pool tile: the first number 0.2 s in (6 live), then one every 1.02 s (10-14 live), 5 in 4.6 s",
          len(ticks) == 5 and abs(ticks[0][0] - sp["first_s"]) < 0.25
          and all(abs((b[0] - a[0]) - sp["every_s"]) < 0.15 for a, b in zip(ticks, ticks[1:]))
          and 4 <= ticks[0][1] <= 8 and all(8 <= n <= 17 for _, n in ticks[1:]), str(ticks))
    check("...the pet on a pool tile takes none", not [h for h in hurts if h[2] == "pool" and h[1] is pet])
    w._teleport(w.player, (*free, w.stand_z(*free, -60)))
    n = len(hurts)
    w.run_until(t0 + 31.5)
    check("off the pool no more; 31 s after the death the pool is gone",
          len(hurts) == n and not any(it.get("kind") == "pool" for it in w.items.values()) and not w.pool_tiles,
          f"{len(hurts) - n} more, {sum(1 for it in w.items.values() if it.get('kind') == 'pool')} items")


def test_inferno_pool_route():
    print("== the runner and a lava pool: its tiles are walls for a route with a way round; boxed in by one (every way "
          "off the spot a pool tile) the route goes through it; never to a goal in the pool itself ==")
    # simulated 2026-12-15 (level 2, seed 29 of 16): a lava elemental died 2 tiles from Logan on the time-up leave and
    # "recall home failed (moongate: to the moongate: no route from (7867, 2245))" ended the run inside
    import tempfile
    import loop_hunt
    import memory
    import nav
    from sim import run as simrun
    x, y, z = INF_OPEN                                             # open floor 8 tiles every way round
    w = inferno_world(INF_L2, [{"key": "lava elemental", "at": [x, y, z]}])
    link, clock = link_for(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    whole = {**next(s for s in m.spec["specials"] if s["kind"] == "death_pool"), "count": [49, 49]}
    m.spec = {**m.spec, "specials": [whole]}                       # every tile within 3 of it: Logan in the middle
    w._teleport(w.player, (x, y + 1, w.stand_z(x, y + 1, z)))
    w.run_until(w.t + 0.5)
    at = m.pos[:2]
    w.die(m, None)
    w.player.hits = w.player.hits_max = 100000
    w._teleport(w.player, (*at, w.stand_z(*at, z)))
    w.run_until(w.t + 0.3)
    pool = set(w.pool_tiles)
    db = os.path.join(tempfile.mkdtemp(prefix="sim_test_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, [], 10, at_hunt=True)
                                             + ["--memory", db, "--seed", "1", "--human", "off"])
    patched = simclock.install(clock)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            loop = loop_hunt.HuntLoop(link, memory.Memory(db), args)
            mv = loop.mover
            st = loop.state()
            far, _ = mv.plan(st, nav.within((at[0], at[1] + 9), 0), mobiles=False)
            crossed = set(mv.through_pool)
            inside, _ = mv.plan(st, nav.within((at[0] + 2, at[1]), 0), mobiles=False)
            w._teleport(w.player, (at[0], at[1] + 5, w.stand_z(at[0], at[1] + 5, z)))    # outside it, south
            st = loop.state()
            round_it, _ = mv.plan(st, nav.within((at[0], at[1] - 5), 0), mobiles=False)   # to its north side
            left = set(mv.through_pool)
    finally:
        simclock.uninstall(patched)
    check("boxed in (the whole 7 x 7 a pool): a route out through it, the pool tiles it may cross remembered",
          len(pool) >= 40 and far is not None and any(t in pool for t in far[1:]) and crossed == pool,
          f"{len(pool)} pool tiles, route {far and len(far)}")
    check("...none to a tile in the pool", inside is None, str(inside))
    check("from outside it to its far side: round it, no pool tile on the route",
          round_it is not None and not any(t in pool for t in round_it) and not left,
          f"{round_it and len(round_it)} steps, {round_it and [t for t in round_it if t in pool]}")


def test_inferno_fire_rain():
    print("== a raw fire's fire rain: its cast (action 12), then three landings 0.5 s apart from 2.2 s on who stands within "
          "1 of its target; one 2 off spared ==")
    # live 2026-12-14 12:41:51.45 (capture 20261214_103906): action 12, the volley 1.02 s later for 1.79 s, Logan 16, 23
    # and 22 at +2.41, +2.89 and +2.94 s, AlaFlambe 7; 16:35:10 (capture 20261214_162905): Logan 18 and 12
    x, y = INF_L2[0], INF_L2[1] - 12
    w = inferno_world(INF_L2, [{"key": "raw fire", "at": [x + 8, y, -60]}])
    hurts = _log_hurts(w)
    sent, orig = [], w.send

    def send(*pkts):
        sent.extend((w.t, p) for p in pkts)
        orig(*pkts)
    w.send = send
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    _hold_on(w, m, ala)
    rain = {**next(s for s in m.spec["specials"] if s["kind"] == "burst"), "chance": 1.0, "chance_player": 1.0}
    m.spec = {**m.spec, "step_s": 1e9, "specials": [rain]}        # every landing lands: the timing and the reach alone
    for p, at in ((ala, (x, y)), (bus, (x - 2, y))):
        p.mode = "stay"
        w._teleport(p, (*at, w.stand_z(*at, -60)))
        p.hits = p.hits_max = 100000
    w._teleport(w.player, (x, y + 1, w.stand_z(x, y + 1, -60)))    # Logan beside AlaFlambe (its target), Bussin 2 off
    w.player.hits = w.player.hits_max = 100000
    cue = None
    while cue is None and w.t < 12.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                    and int.from_bytes(p[5:7], "big") == 12), None)
    m.spec = {**m.spec, "specials": []}
    w.run_until((cue or 0.0) + 6.0)
    lands = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    times = sorted({round(t, 1) for t, _ in lands})
    check("3 landings 0.5 s apart from 2.2 s after the cast, each on AlaFlambe and Logan, none on Bussin 2 off",
          cue is not None and len(times) == 3 and all(abs(t - (cue + 2.2 + 0.5 * i)) < 0.11 for i, t in enumerate(times))
          and all({v.serial for t, v in lands if round(t, 1) == c} == {ala.serial, w.player.serial} for c in times),
          f"cue {cue} landings {[(round(t, 2), v.name) for t, v in lands]}")
    live = next(s for s in load("inferno")["specials"]["raw fire"] if s["kind"] == "burst")
    check("the scenario's own chances: Logan 0.8 a landing, a pet 0.33 (three numbers on him through a volley, one on a "
          "pet)", (live["chance_player"], live["chance"]) == (0.8, 0.33) and live["damage_player"][:2] == [6, 28])


def test_inferno_bonfire_wisp():
    print("== a bonfire wisp's spell: every 1.65 s, on every one of us within 7 of it at the same instant, with it at "
          "times a second number (its Spellburn) and no hold; one 9 off spared ==")
    # live 2026-12-14 23:19:28.7-31.97 (capture 20261214_215529, Logan's death): two casts 1.5 s apart, 26 + 9 and
    # 40 + 26 on Logan 5-6 tiles off it, the pets 27 and 18-25 at the same instants
    x, y = INF_L2[0], INF_L2[1] - 12
    w = inferno_world(INF_L2, [{"key": "bonfire wisp", "at": [x + 5, y, -60]}])
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    m.hits = m.hits_max = 100000
    m.spec = {**m.spec, "step_s": 1e9, "ranged": {**m.spec["ranged"], "land_p": 1.0}}    # every cast lands: who it hits
    for p, at in ((ala, (x + 3, y)), (bus, (x - 4, y))):
        p.mode = "stay"
        w._teleport(p, (*at, w.stand_z(*at, -60)))
        p.hits = p.hits_max = 100000
    w._teleport(w.player, (x, y + 1, w.stand_z(x, y + 1, -60)))    # Logan 5 off it, AlaFlambe 2, Bussin 9
    w.player.hits = w.player.hits_max = 100000
    m.target, m.threat = ala.serial, {ala.serial: 1e6}
    w.run_until(w.t + 40.0)
    spells = [(t, v) for t, v, k, _ in hurts if k == "spell" and v is not m]
    casts = sorted({t for t, _ in spells})
    on = collections.Counter(v.name for _, v in spells)
    both = sum(1 for c in casts if {v.serial for t, v in spells if t == c} >= {ala.serial, w.player.serial})
    gaps = [b - a for a, b in zip(casts, casts[1:])]
    check("casts 1.2-2.2 s apart, each on AlaFlambe and Logan at the same instant, none on Bussin 9 off",
          len(casts) >= 15 and both == len(casts) and not on[bus.name] and all(1.2 <= g <= 2.2 for g in gaps),
          f"{len(casts)} casts, both {both}, {dict(on)}, gaps {min(gaps, default=0):.2f}-{max(gaps, default=0):.2f}")
    seconds = on[w.player.name] - len(casts)
    check("...a second number on Logan with some casts (3 of 5 live; chance 0.28), and he is never held",
          0 < seconds < len(casts) and w.player.rooted_until == 0, f"{seconds} of {len(casts)}")


def test_inferno_wisp_wall():
    print("== a bonfire wisp's spell is taken to pass walls (assumed; user 2026-12-15): the nook 4 tiles off that our "
          "map hides from it is in its shot for the runner, a tile 13 off is not ==")
    # simulated 2026-12-15 (a level 3 run on level 2's leg, seed 41): "cover: the bonfire wisp shoots us here; to (7969,
    # 2209), 5 steps, out of its shot" from the wisp at (7966, 2206), Logan dead there 12 s later to 172 in 15 s: the
    # simulator lands the spell on every one of us within 7 sight or not. No capture has a cast with one of us out of
    # its sight (docs/NIGHTLY_TODO.md "bonfire-wisp-sight"; user: "let's assume for now that walls do not block it").
    # The wisp here on (7966, 2205), its tile at Logan's death by hand: no sight of the nook by our map
    import aggro
    wisp_at, nook = (7966, 2205), (7969, 2209)
    w = inferno_world(INF_L2, [{"key": "bonfire wisp", "at": [*wisp_at, -52]}])
    w._teleport(w.player, (*nook, w.stand_z(*nook, -61)))
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((nook[0] + 1, nook[1]), (nook[0], nook[1] + 1)))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            v = aggro.View(loop, loop.state())
            m = next(x for x in v.mobs if x["kind"] == "bonfire wisp")
            r = tamer.shot_r(m)
            hidden = not v.sees(m, v.pos, r)
            here = tamer.shot_sees(v, m, v.pos)
            far = tamer.shot_sees(v, m, (m["pos"][0] + r + 1, m["pos"][1], v.pos[2]))
    finally:
        store.close()
        simclock.uninstall(patched)
    check("the nook is out of the wisp's sight by our map, and in its shot all the same; a tile past its reach is not",
          hidden and here and not far and aggro.cheb(m["pos"], v.pos) <= 4,
          f"wisp {m['pos']} us {v.pos} reach {r} hidden {hidden} in its shot {here} far {far}")


def test_inferno_fragments():
    print("== a burn victim fragments: '*fragments*' and a charred flesh beside it, five in its life and no sixth ==")
    # live 2026-12-14 (captures 20261214_162905 16:57:13-28, 20261214_215529 23:23:22-37, 23:28:45-58, 23:29:00-20):
    # 20 of 20 '*fragments*' with a charred flesh 1-3 tiles off at the same instant, five a victim (n=4)
    x, y = INF_L3[0] + 8, INF_L3[1]
    w = inferno_world(INF_L3, [{"key": "burn victim", "at": [x, y, 0]}], z=0)
    said = _log_overhead(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    _hold_on(w, m, ala)
    for p in w.pets():
        p.mode = "stay"
    w._teleport(ala, (x + 1, y, w.stand_z(x + 1, y, 0)))
    for _ in range(120):
        w.run_until(w.t + 1.0)
        for o in [o for o in w.mobs.values() if o.kind == "monster" and o is not m]:
            o.spec = {**o.spec, "melee": None}               # the fragments harmless: the count alone
    flesh = [o for o in w.mobs.values() if o.kind == "monster" and o.key == "charred flesh"]
    cues = [s for s in said if s[-1] == "*fragments*"]
    check("five charred flesh in 120 s of fighting, five '*fragments*', each within 1 of it at its coming",
          len(flesh) == 5 and len(cues) == 5 and m.brood_n == 5, f"{len(flesh)} flesh, {len(cues)} cues")
    for o in flesh:
        w.die(o, None)
    w.run_until(w.t + 30.0)
    check("...none after the fifth, though all five are dead",
          not [o for o in w.mobs.values() if o.kind == "monster" and o.key == "charred flesh"])


def test_inferno_charge_step():
    print("== a charger 10 off says '*charges*' with the pets 1 off Logan: before its landing 1.03 s later he steps 2+ "
          "off both pets, the log names the charger; the landing hits the pets, not him; the pets following him, he goes "
          "behind them from the charger. With tamer.WINDUP_STEP off he stands and it hits him ==")
    # live 2026-12-15 20:47:44.76 (hunt-20261215-204214-a552, Inferno level 2): a firestorm 10 off said '*charges*',
    # 1.01 s later on the pets' tile, AlaFlambe -27, Bussin -21, Logan -28 one off them (docs/NOTES.md "Inferno: the
    # first live level 2 run (2026-12-15)")
    from agent_link import cheb
    x, y, z = INF_OPEN

    def scene(step, at=(x - 1, y + 10), follow=False):
        w = inferno_world(INF_L2, [{"key": "bullvore", "at": [*at, z]}])
        w._teleport(w.player, (x, y, w.stand_z(x, y, z)))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        sp = next(s for s in m.spec["specials"] if s["kind"] == "charge")
        if follow:
            sp = {**sp, "onto": False}         # a charger landing beside its target (the Mausoleum's), not onto it
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x - 1, y), (x, y + 1)))
        ala, bus = w.pets()
        for p in (ala, bus):
            w._place(p, (p.x, p.y, w.stand_z(p.x, p.y, z)), d=0)
            if not follow:
                p.mode, p.next_step = "stay", 1e9
        _hold_on(w, m, ala)                    # AlaFlambe its target: it lands beside her on its side
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}
        m.next_step = 1e9
        w._warm(m, True)
        w.player.hits = w.player.hits_max = 100000
        hurts = _log_hurts(w)
        landed, out = [], io.StringIO()
        land = w._charge

        def charge(mob, tgt, s):
            d = (cheb(w.player.pos, ala.pos), cheb(w.player.pos, bus.pos))
            land(mob, tgt, s)
            landed.append((*d, cheb(w.player.pos, mob.pos), mob.pos[:2] == tgt.pos[:2]))
        w._charge = charge
        was, tamer.WINDUP_STEP = tamer.WINDUP_STEP, step
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.3)
                loop.team.update(loop.state())
                w._overhead(m, "*charges*")
                m.charge_at = (w.t + 1.03, ala.serial, sp)
                for _ in range(15):
                    clock.advance(0.1)
                    loop.team.windup_step(loop.state())
        finally:
            tamer.WINDUP_STEP = was
            store.close()
            simclock.uninstall(patched)
        on_us = [h for h in hurts if h[1] is w.player and h[2] == "charge"]
        on_pets = [h for h in hurts if h[1] in (ala, bus) and h[2] == "charge"]
        return landed, on_us, on_pets, [ln for ln in out.getvalue().splitlines() if "charges" in ln]
    landed, on_us, on_pets, said = scene(True)
    check("'the bullvore 0x... charges (1.0 s to the landing, heard 0.0 s ago): off the pets to (x, y), N step(s)'; 2+ "
          "off both pets at the landing, it lands on its target's tile (live: 24 of 27); the charge on the pets alone",
          len(landed) == 1 and min(landed[0][:3]) >= 2 and landed[0][3] and not on_us and on_pets
          and any(re.search(r"the bullvore 0x[0-9A-F]{8} charges \(1\.\d s to the landing, heard 0\.\d s ago\): off "
                            r"the pets to \(\d+, \d+\), \d step\(s\)", ln) for ln in said),
          f"landed {landed} on Logan {on_us} on the pets {len(on_pets)} {said}")
    landed, on_us, _, said = scene(False)
    check("...with tamer.WINDUP_STEP off (before): he stands 1 off the pets and the charge hits him",
          len(landed) == 1 and min(landed[0][:2]) == 1 and len(on_us) == 1, f"landed {landed} on Logan {on_us} {said}")
    # a charger that lands beside its target (the Mausoleum's) with the pets on guard following him, the charger
    # north-east: the one step 2 off both pets is toward it, and it lands beside AlaFlambe on its own side (simulator
    # 2026-12-15, Inferno level 2 with the landing beside: 11 charges on Logan in 96 runs stepping so, 6 standing)
    landed, on_us, on_pets, said = scene(True, at=(x + 8, y - 8), follow=True)
    check("...landing beside its target, the pets following him, the charger north-east: away from it past the pets, "
          "the landing 2+ off him",
          len(landed) == 1 and landed[0][2] >= 2 and not on_us and on_pets and said,
          f"landed {landed} on Logan {on_us} on the pets {len(on_pets)} {said}")
    landed, on_us, _, said = scene(False, at=(x + 8, y - 8), follow=True)
    check("...standing (WINDUP_STEP off): it lands beside him", len(on_us) == 1, f"landed {landed} on Logan {on_us}")


def test_inferno_charge_keep():
    print("== a bullvore 10 off in war mode, the pets on guard 1 off Logan, its '*charges*' read 1.2 s late (live: the "
          "step went out 0.33-1.84 s after it): with tamer.CHARGE_KEEP he stands 2+ off the pets before the cue, and "
          "the landing 1.03 s after it hits the pets alone; without (before) it hits him too ==")
    # live 2026-12-16 01:10:32.92-34.19 (hunt-20261215-235554-940b, run review finding 4): "the bullvore ... charges
    # (1.2 s to the landing): off the pets to (7772, 2150), 1 step(s)", a tile 2 off them; the step went out 1.27 s
    # after the emote, the landing at 1.14 s: -29 on him 1 off the pets (6 more such of 12 steps that run)
    from agent_link import cheb
    from sim import link as simlink
    x, y, z = INF_OPEN

    def scene(keep):
        w = inferno_world(INF_L2, [{"key": "bullvore", "at": [x - 1, y + 10, z]}])
        w._teleport(w.player, (x, y, w.stand_z(x, y, z)))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        sp = next(s for s in m.spec["specials"] if s["kind"] == "charge")
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x - 1, y), (x, y + 1)))
        ala, bus = w.pets()
        for p in (ala, bus):
            w._place(p, (p.x, p.y, w.stand_z(p.x, p.y, z)), d=0)
            p.mode, p.next_step = "stay", 1e9      # live: the pets stood on their tile through the wind-up
        _hold_on(w, m, ala)
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}
        m.next_step = 1e9
        w._warm(m, True)
        w.player.hits = w.player.hits_max = 100000
        hurts, landed = _log_hurts(w), []
        land = w._charge

        def charge(mob, tgt, s):
            landed.append((cheb(w.player.pos, ala.pos), cheb(w.player.pos, bus.pos)))
            land(mob, tgt, s)
        w._charge = charge
        was = tamer.CHARGE_KEEP, simlink.EMOTE_LAG_S
        tamer.CHARGE_KEEP, simlink.EMOTE_LAG_S = keep, (1.2,)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for i in range(30):
                    clock.advance(0.1)
                    if i == 15:
                        w._overhead(m, "*charges*")
                        m.charge_at = (w.t + 1.03, ala.serial, sp)
                    st = loop.state()
                    loop.team.windup_step(st) or loop.team.stand_off(st)
        finally:
            tamer.CHARGE_KEEP, simlink.EMOTE_LAG_S = was
            store.close()
            simclock.uninstall(patched)
        return landed, [h for h in hurts if h[1] is w.player and h[2] == "charge"], \
            [h for h in hurts if h[1] in (ala, bus) and h[2] == "charge"], out.getvalue()
    landed, on_us, on_pets, said = scene(True)
    check("2+ off both pets at the landing (a stand-off before the cue), the charge on the pets alone",
          len(landed) == 1 and min(landed[0]) >= 2 and not on_us and on_pets,
          f"landed {landed} on Logan {on_us} {[ln for ln in said.splitlines() if 'stand-off' in ln or 'charges' in ln]}")
    landed, on_us, _, said = scene(False)
    check("...with tamer.CHARGE_KEEP off (before): 1 off the pets at the landing, the charge on him",
          len(landed) == 1 and min(landed[0]) <= 1 and len(on_us) == 1, f"landed {landed} on Logan {on_us}")


def test_inferno_ash_tree_volley():
    print("== a burning ash tree's volley: three numbers ~1 s apart from 1.5 s after its action 23 on each of us within "
          "15 in its sight; for the runner its shot reaches 15: 14 off it, the cover walks out ==")
    # live 2026-12-15 21:33:41-57 (hunt-20261215-204214-a552): Logan 12-14 off one, its reach believed CASTER_R 12, no
    # cover, its volleys and the fire under him 100 -> 11 (run review, finding 1; inferno.json specials)
    import aggro
    x, y, z = INF_OPEN
    w = inferno_world(INF_L2, [{"key": "burning ash tree", "at": [x - 8, y, z]}])
    hurts = _log_hurts(w)
    sent, orig = [], w.send

    def send(*pkts):
        sent.extend((w.t, p) for p in pkts)
        orig(*pkts)
    w.send = send
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala, bus = w.pets()
    _hold_on(w, m, ala)
    vol = {**next(s for s in m.spec["specials"] if s["kind"] == "burst"), "chance": 1.0, "chance_player": 1.0,
           "pool": None}
    m.spec = {**m.spec, "step_s": 1e9, "specials": [vol]}
    for p, at in ((ala, (x - 6, y)), (bus, (x + 5, y))):
        p.mode, p.next_step = "stay", 1e9
        w._teleport(p, (*at, w.stand_z(*at, z)))
        p.hits = p.hits_max = 100000
    w._teleport(w.player, (x + 6, y, w.stand_z(x + 6, y, z)))      # Logan 14 off, Bussin 13, AlaFlambe 2
    w.player.hits = w.player.hits_max = 100000
    cue = None
    while cue is None and w.t < 12.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                    and int.from_bytes(p[5:7], "big") == 23), None)
    m.spec = {**m.spec, "specials": []}
    w.run_until((cue or 0.0) + 5.0)
    lands = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    times = sorted({round(t, 1) for t, _ in lands})
    check("3 landings ~1.02 s apart from 1.5 s after its action 23, each on all three of us (2, 13 and 14 off)",
          cue is not None and len(times) == 3 and all(abs(t - (cue + 1.5 + 1.02 * i)) < 0.11 for i, t in enumerate(times))
          and all({v.serial for t, v in lands if round(t, 1) == c} == {ala.serial, bus.serial, w.player.serial}
                  for c in times),
          f"cue {cue} landings {[(round(t, 2), v.name) for t, v in lands]}")

    w = inferno_world(INF_L2, [{"key": "burning ash tree", "at": [x - 8, y, z]}])
    w._teleport(w.player, (x + 6, y, w.stand_z(x + 6, y, z)))
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    loop, clock, store, patched = hurt_loop(w, 90, ("--no-peace",), pets_at=((x + 5, y), (x + 6, y + 1)))
    _hold_on(w, m, w.player)
    m.spec = {**m.spec, "step_s": 1e9, "specials": []}
    m.next_step = 1e9
    w._warm(m, True)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            clock.advance(0.5)
            st = loop.state()
            v = aggro.View(loop, st)
            t = next(o for o in v.mobs if o["kind"] == "burning ash tree")
            here = tamer.shot_sees(v, t, v.pos)
            moved = loop.team.cover(st)
            st = loop.state()
            v = aggro.View(loop, st)
            after = tamer.shot_sees(v, t, v.pos)
    finally:
        store.close()
        simclock.uninstall(patched)
    said = [ln for ln in out.getvalue().splitlines() if "cover:" in ln]
    check("14 off it in its sight: in its shot (reach 15, aggro.shot_reach from its volley's radius), the cover walks "
          "out of it", here and moved and not after and any("burning ash tree (reach 15)" in ln for ln in said),
          f"in its shot {here} moved {moved} after {after} at {w.player.pos} ({sim_cheb(w.player.pos, m.pos)} off) {said}")


def test_inferno_ash_tree_cover():
    print("== by a burning ash tree (still, its volley on each of us in its sight), no tile out of its sight within 4 of "
          "the pets but one 6 off them: with the pets well cover walks there and rejoin leaves him; a pet below "
          "--pet-heal-at: by them as before. With tamer.COVER_STILL_X 0 (before): 'staying by them' ==")
    # (the pets of hurt_loop's team: only Bussin in Team.pets here, so both are hurt for the second case)
    # live 2026-12-16 01:26:52-01:27:03 (hunt-20261215-235554-940b, run review finding 3): "cover: the burning ash
    # tree, juvenile fireworm shoots us here; no tile out of its shot within 4 of the pets; staying by them", 11 s in
    # its volleys with the pets at 84 %+, 100 -> 44; the tree at (7904, 2336), (7906, 2346) out of its sight
    import aggro
    from sim import packets as P
    tree, me = (7904, 2336), (7906, 2344)

    def scene(still_x, hurt=False):
        w = inferno_world(INF_L2, [{"key": "burning ash tree", "at": [*tree, -61]}])
        z = w.stand_z(*me, -61)
        w._teleport(w.player, (*me, z))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((7904, 2340), (7905, 2341)))
        ala, bus = w.pets()
        for p in (ala, bus):
            p.mode, p.next_step = "stay", 1e9
        for p in (ala, bus) if hurt else ():
            p.hits = p.hits_max // 2
            w.send(P.hits(p.serial, p.pct(), 100))
        _hold_on(w, m, ala)
        m.next_step = 1e9
        m.spec = {**m.spec, "specials": []}
        w._warm(m, True)
        out, was = io.StringIO(), tamer.COVER_STILL_X
        tamer.COVER_STILL_X = still_x
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.5)
                st = loop.state()
                t = next(o for o in aggro.View(loop, st).mobs if o["kind"] == "burning ash tree")
                moved = loop.team.cover(st)
                st = loop.state()
                v = aggro.View(loop, st)
                seen = tamer.shot_sees(v, t, v.pos)
                back = loop.team.rejoin(st)
        finally:
            tamer.COVER_STILL_X = was
            store.close()
            simclock.uninstall(patched)
        far = max(sim_cheb(w.player.pos, p.pos) for p in (ala, bus))
        return moved, seen, back, far, [ln for ln in out.getvalue().splitlines() if "cover:" in ln or "back to" in ln]
    moved, seen, back, far, said = scene(3)
    check("'cover: the burning ash tree (reach 15) shoots us here; to (x, y), N steps, out of its shot (burning ash tree "
          "still: up to 8 off the pets while they are well)'; out of its sight 5-8 off the pets, no walk back",
          moved and not seen and not back and 5 <= far <= 8
          and any("(burning ash tree still: up to 8 off the pets while they are well)" in ln for ln in said),
          f"moved {moved} in its sight {seen} rejoined {back} {far} off the pets {said}")
    moved, seen, back, far, said = scene(3, hurt=True)
    check("...the pets at 50 %: by them, 'no tile out of its shot within 4 of the pets; staying by them'",
          not moved and far <= 4 and any("within 4 of the pets; staying by them" in ln for ln in said),
          f"moved {moved} {far} off the pets {said}")
    moved, seen, back, far, said = scene(0)
    check("...with tamer.COVER_STILL_X 0 (before): staying by them in its sight",
          not moved and seen and any("staying by them" in ln for ln in said), f"moved {moved} {said}")


def test_inferno_boiler_cast():
    print("== a boiler's cast: 1.31 s after its action 4 on the pet it fights and each of us within 2 of that pet, one 3 "
          "off spared, with boiling pools round the pet; the runner steps off a pool and walks no front at an idle one ==")
    # live 2026-12-15 (capture 20261215_170803; inferno.json specials): its cast 1.27-1.36 s after action 4 on the pet and
    # Logan within 2 of it (20 of 24), none at 3+ (0 of 18); 3 pools 0xCBC4 hue 1185, Logan on one 3-11 every 1.07 s.
    # 21:26:18 "front at the boiler ... 5 steps to (7917, 2243)": the pets beside him at its wake, -41 (finding 2)
    x, y, z = INF_OPEN
    w = inferno_world(INF_L2, [{"key": "boiler", "at": [x - 6, y, z]}])
    hurts = _log_hurts(w)
    sent, orig = [], w.send

    def send(*pkts):
        sent.extend((w.t, p) for p in pkts)
        orig(*pkts)
    w.send = send
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala, bus = w.pets()
    _hold_on(w, m, ala)
    cast = {**next(s for s in m.spec["specials"] if s["kind"] == "burst"), "chance_player": 1.0}
    m.spec = {**m.spec, "step_s": 1e9, "specials": [cast]}
    for p, at in ((ala, (x, y)), (bus, (x + 1, y + 2))):
        p.mode, p.next_step = "stay", 1e9
        w._teleport(p, (*at, w.stand_z(*at, z)))
        p.hits = p.hits_max = 100000
    w._teleport(w.player, (x + 3, y, w.stand_z(x + 3, y, z)))      # Logan 3 off AlaFlambe (its target), Bussin 2
    w.player.hits = w.player.hits_max = 100000
    cue = None
    while cue is None and w.t < 12.0:
        w.run_until(w.t + 0.1)
        cue = next((t for t, p in sent if p[0] == 0x6E and int.from_bytes(p[1:5], "big") == m.serial
                    and int.from_bytes(p[5:7], "big") == 4), None)
    m.spec = {**m.spec, "specials": []}
    w.run_until((cue or 0.0) + 2.0)
    lands = [(t, v) for t, v, k, _ in hurts if k == "burst"]
    pools = [it for it in w.items.values() if it.get("kind") == "pool" and it["graphic"] == tamer.BOILING_POOL]
    check("one landing 1.31 s after its action 4 on AlaFlambe and Bussin 2 off her, not on Logan 3 off; 3 boiling "
          "pools within 2 of her, one on her tile",
          cue is not None and lands and all(abs(t - (cue + 1.31)) < 0.11 for t, _ in lands)
          and {v.serial for _, v in lands} == {ala.serial, bus.serial} and len(pools) == 3
          and any((p["x"], p["y"]) == ala.pos[:2] for p in pools) and all(sim_cheb((p["x"], p["y"]), ala.pos) <= 2
                                                                         for p in pools),
          f"cue {cue} landings {[(round(t, 2), v.name) for t, v in lands]} pools {[(p['x'], p['y']) for p in pools]}")

    def pool_scene():
        w = inferno_world(INF_L2, [])
        w._teleport(w.player, (x, y, w.stand_z(x, y, z)))
        loop, clock, store, patched = hurt_loop(w, 100)
        s = w._item_serial()
        w.items[s] = {"kind": "pool", "graphic": tamer.BOILING_POOL, "hue": tamer.BOILING_POOL_HUE, "x": x, "y": y,
                      "z": w.player.z, "until": w.t + 30.0}
        w._view()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                clock.advance(0.2)
                loop.team.vet_busy_until = tamer.time.monotonic() + 4.0     # the runner's clock: the simulator's
                st = loop.state()
                walked = loop.team.out_of_fire(st)
        finally:
            store.close()
            simclock.uninstall(patched)
        return walked, w.player.pos[:2] != (x, y)
    check("a boiling pool under Logan mid vet channel: fire, a step off it", pool_scene() == (True, True),
          str(pool_scene()))

    def front_scene():
        w = inferno_world(INF_L2, [{"key": "boiler", "at": [x - 8, y, z]}])
        w._teleport(w.player, (x + 4, y, w.stand_z(x + 4, y, z)))                 # 12 off the idle boiler
        b = next(o for o in w.mobs.values() if o.kind == "monster")
        b.next_step = 1e9
        loop, clock, store, patched = hurt_loop(w, 100, (), pets_at=((x + 5, y), (x + 4, y + 1)))
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(2):                                 # 'All Guard Me' first, then the front
                    clock.advance(0.3)
                    loop.team.front_for = (b.serial, tamer.time.monotonic())
                    loop.team.front(loop.state())
        finally:
            store.close()
            simclock.uninstall(patched)
        return loop.team.stepin, out.getvalue()
    stepin, said = front_scene()
    check("at an idle boiler 12 off, the pets by us: no walk in and back (its first cast would land on the pets beside "
          "him), 'no front ... its hit lands up to 2 round the pet it takes', the pets sent ('All Patrol')",
          stepin is None and "its hit lands up to 2 round the pet it takes" in said and "'All Patrol' to" in said,
          f"stepin {stepin} {[ln for ln in said.splitlines() if 'front' in ln or 'Patrol' in ln]}")


def test_inferno_boiler_keep_off():
    print("== an awake boiler 8 off on the pets guarding beside Logan: 'All Kill' at it, the pets go and fight it "
          "and the stand-off keeps Logan 3+ off them; with tamer.AREA_KILL off they follow every stand-off walk ==")
    # live 2026-12-15 (capture 20261215_170803): Logan within 1 of the pet the boiler cast at hit 17 of 20, at 3+ 0 of
    # 18. Simulator (Inferno level 2, the seeds worst for it): 17 of its 35 casts on Logan with both pets on guard 1 off
    # him, out of war mode, after a stand-off walk 3 off them they had followed
    x, y, z = INF_OPEN

    def scene(on):
        w = inferno_world(INF_L2, [{"key": "boiler", "at": [x - 6, y, z]}])
        w._teleport(w.player, (x + 2, y, w.stand_z(x + 2, y, z)))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x + 1, y), (x + 2, y + 1)))
        ala, bus = w.pets()
        _hold_on(w, m, ala)
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}         # it stands 7 off AlaFlambe, its target, not closing
        m.next_step = 1e9
        w._warm(m, True)
        out = io.StringIO()
        was, tamer.AREA_KILL = tamer.AREA_KILL, on
        near = []
        try:
            with contextlib.redirect_stdout(out):
                for _ in range(30):
                    clock.advance(0.3)
                    loop.team.stand_off(loop.state())
                    near.append(min(sim_cheb(w.player.pos, p.pos) for p in (ala, bus)))
        finally:
            tamer.AREA_KILL = was
            store.close()
            simclock.uninstall(patched)
        return near, {p.name: (p.mode, p.target == m.serial) for p in (ala, bus)}, out.getvalue()
    near, modes, said = scene(True)
    check("on: 'All Kill' at the boiler ('area hit on its target ... 'All Kill' at it'), both pets on it, Logan 3+ off "
          "them for the last 3 s",
          "'All Kill' at it, the pets fight it there and we keep 3+ off them" in said
          and all(k == ("kill", True) for k in modes.values()) and min(near[-10:]) >= 3,
          f"near {near} modes {modes} {[ln for ln in said.splitlines() if 'area hit' in ln or 'Kill' in ln]}")
    near, modes, said = scene(False)
    check("off: no 'All Kill', the pets on guard come along: Logan within 2 of one at the end",
          "'All Kill'" not in said and all(k[0] == "guard" for k in modes.values()) and near[-1] <= 2,
          f"near {near} modes {modes}")

    # its cast cued (tamer.TARGET_ACTION, action 4): run review hunt-20261215-235554-940b finding 1, 12 opening casts on
    # the pets 0-1 off him. Logan 1 off AlaFlambe, its target, a stand-off walk just behind him (STANDOFF_REPEAT_S)
    def cue_scene(on):
        w = inferno_world(INF_L2, [{"key": "boiler", "at": [x - 5, y, z]}])
        b = next(o for o in w.mobs.values() if o.kind == "monster")
        w._teleport(w.player, (x + 1, y, w.stand_z(x + 1, y, z)))
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x, y), (x - 4, y)))
        ala, bus = w.pets()
        _hold_on(w, b, ala)
        cast = {**next(s for s in b.spec["specials"] if s["kind"] == "burst"), "chance_player": 1.0, "first_s": [0.6, 0.6]}
        b.spec = {**b.spec, "step_s": 1e9, "specials": [cast]}
        b.next_step = 1e9
        for p in (ala, bus):
            p.target, p.mode, p.next_step = b.serial, "stay", 1e9
            p.hits = p.hits_max = 100000
        w.player.hits = w.player.hits_max = 100000
        hurts = _log_hurts(w)
        out = io.StringIO()
        was, tamer.TARGET_ACTION = tamer.TARGET_ACTION, on
        try:
            with contextlib.redirect_stdout(out):
                w._warm(b, True)
                loop.team.standoff_t = tamer.time.monotonic()
                for _ in range(30):
                    clock.advance(0.1)
                    loop.team.stand_off(loop.state())
        finally:
            tamer.TARGET_ACTION = was
            store.close()
            simclock.uninstall(patched)
        return ["us" if v is w.player else v.name for _, v, k, _ in hurts if k == "burst"], out.getvalue()
    hit, said = cue_scene(True)
    check("its action 4 with Logan 1 off its target: 'winds up (action 4)', a step 3+ off the pets before the landing; "
          "the cast on AlaFlambe alone",
          hit == ["AlaFlambe"] and "winds up (action 4)" in said and "stand-off to" in said,
          f"{hit} {[ln for ln in said.splitlines() if 'boiler' in ln or 'stand-off' in ln][:4]}")
    hit, said = cue_scene(False)
    check("...with tamer.TARGET_ACTION off: no step in the stand-off's repeat gap, the cast on him too",
          sorted(hit) == ["AlaFlambe", "us"], str(hit))


def test_inferno_boiler_loot():
    print("== a corpse 2 off an awake boiler fighting the pets, Logan 7 off: looted from 3+ off the pets and the boiler "
          "(its target-area zone round them), never nearer ==")
    # run review hunt-20261215-235554-940b finding 2 (before 5340732): 01:36:45 the corpse walk went 2 off the awake
    # boiler, then 11 s 'not looting yet' beside the pets with its pools ticking, 100 -> 49
    import combat
    x, y, z = INF_OPEN
    w = inferno_world(INF_L2, [{"key": "boiler", "at": [x, y, z]}, {"key": "firebat", "at": [x - 2, y + 1, z]}])
    b = next(o for o in w.mobs.values() if o.key == "boiler")
    bat = next(o for o in w.mobs.values() if o.key == "firebat")
    w._teleport(w.player, (x + 7, y, w.stand_z(x + 7, y, z)))
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x + 6, y), (x + 7, y + 1)))
    ala, bus = w.pets()
    for p, at in ((ala, (x - 1, y)), (bus, (x - 1, y - 1))):
        w._teleport(p, (*at, w.stand_z(*at, z)))
        p.target = b.serial
    _hold_on(w, b, bus)
    b.spec = {**b.spec, "step_s": 1e9}
    b.next_step = 1e9
    w._warm(b, True)
    near, tick0 = [99, 99], clock.on_advance

    def watch(now):
        tick0(now)
        near[0] = min(near[0], *(sim_cheb(w.player.pos, p.pos) for p in (ala, bus)))
        near[1] = min(near[1], sim_cheb(w.player.pos, b.pos))
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            w.die(bat, None)
            corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == bat.serial)
            w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": 500, "container": corpse,
                                         "kind": "gold"}
            clock.advance(1.0)
            clock.on_advance = watch
            c = {"mob": bat.serial, "name": "a firebat", "x": bat.x, "y": bat.y, "t": tamer.time.monotonic(),
                 "corpse": corpse}
            loop.corpses.append(c)
            loop.loot(c)
    finally:
        store.close()
        simclock.uninstall(patched)
    left = sum(1 for it in w.items.values() if it.get("container") == corpse)
    check("looted ('looting from ..., out of the area hits' reach'), Logan never within 2 of a pet or the boiler",
          left == 0 and near[0] >= 3 and near[1] >= 3 and "out of the area hits' reach" in out.getvalue(),
          f"left {left} nearest pet {near[0]} boiler {near[1]} "
          f"{[ln for ln in out.getvalue().splitlines() if 'corpse' in ln][:3]}")


def test_far_shot():
    print("== a number on Logan with nothing within 9 and one awake caster 13 off, out of the shot our model gives it: "
          "our tile is in its shot from here on ('shot at here'); with tamer.FAR_SHOT off it isn't ==")
    # live 2026-12-15 21:33:45-57 (hunt-20261215-204214-a552): a burning ash tree's volley (no bolt from it) on Logan
    # 12-14 off it, its reach believed 12: no cover, no 'shot at here' (run review, finding 1)
    import aggro
    x, y, z = INF_OPEN

    def scene(on):
        w = inferno_world(INF_L2, [{"key": "infernal mage", "at": [x - 7, y, z]}])
        w._teleport(w.player, (x + 6, y, w.stand_z(x + 6, y, z)))
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x + 7, y), (x + 6, y + 1)))
        _hold_on(w, m, w.player)
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}
        m.next_step = 1e9
        w._warm(m, True)
        out = io.StringIO()
        was, tamer.FAR_SHOT = tamer.FAR_SHOT, on
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.3)
                loop.team.update(loop.state())
                v = aggro.View(loop, loop.state())
                mage = next(o for o in v.mobs if o["kind"] == "infernal mage")
                before = tamer.shot_sees(v, mage, v.pos)
                w.hurt(w.player, 20, m, "spell")
                clock.advance(0.2)
                loop.team.update(loop.state())
                v = aggro.View(loop, loop.state())
                after = tamer.shot_sees(v, mage, v.pos)
        finally:
            tamer.FAR_SHOT = was
            store.close()
            simclock.uninstall(patched)
        return before, after, [ln for ln in out.getvalue().splitlines() if "shot at here" in ln]
    before, after, said = scene(True)
    check("out of its shot by the model before the number (13 off, CASTER_R 12), in it after, logged once",
          not before and after and len(said) == 1 and "the infernal mage" in said[0], f"{before} {after} {said}")
    before, after, said = scene(False)
    check("...with tamer.FAR_SHOT off: still out of it", not before and not after and not said, f"{before} {after} {said}")


def test_loot_awake_stop():
    print("== looting a corpse of three gold piles, a lesser molten daemon 2 off wakes onto a pet after the first: the "
          "loot stops, the corpse back at the head of the queue; once the daemon is dead the rest is taken, one `loot` "
          "event with all of its gold ==")
    # run review hunt-20261216-014104-377b finding 2: 02:01:20-31 a lesser molten daemon came 2 off the corpse, war at
    # 02:01:21, Logan looted on till 02:01:27 beside it, its melee -26 and its shot -27 on the walk off (before
    # loop_hunt.LOOT_AWAKE_STOP the loop between items broke only on a leave rule and a heal)
    import combat
    import loop_hunt
    was = loop_hunt.LOOT_AWAKE_STOP
    loop_hunt.LOOT_AWAKE_STOP = True
    x, y, z = INF_OPEN
    w = inferno_world(INF_L2, [{"key": "lesser molten daemon", "at": [x + 2, y - 1, z]},
                               {"key": "firebat", "at": [x + 1, y, z]}])
    d = next(o for o in w.mobs.values() if o.key == "lesser molten daemon")
    bat = next(o for o in w.mobs.values() if o.key == "firebat")
    w._teleport(w.player, (x, y, w.stand_z(x, y, z)))
    loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((x - 2, y), (x - 2, y + 1)))
    ala = w.pets()[0]
    d.spec = {**d.spec, "step_s": 1e9, "specials": []}
    d.next_step = 1e9
    tick0, piles, n0 = clock.on_advance, (400, 300, 200), [0]

    def wake(now):
        tick0(now)
        if not d.warmode and sum(1 for it in w.items.values() if it.get("container") == corpse) < n0[0]:
            _hold_on(w, d, ala)                       # the first pile taken: it wakes 2 off us onto AlaFlambe
            w._warm(d, True)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            w.die(bat, None)
            corpse = next(s for s, it in w.items.items() if it.get("kind") == "corpse" and it["owner"] == bat.serial)
            for n in piles:
                w.items[w._item_serial()] = {"graphic": combat.GOLD_GRAPHIC, "amount": n, "container": corpse,
                                             "kind": "gold"}
            inside = [it for it in w.items.values() if it.get("container") == corpse]
            n0[0], gold = len(inside), sum(it["amount"] for it in inside if it.get("graphic") == combat.GOLD_GRAPHIC)
            clock.advance(1.0)
            clock.on_advance = wake
            c = {"mob": bat.serial, "name": "a firebat", "x": bat.x, "y": bat.y, "t": tamer.time.monotonic(),
                 "corpse": corpse}
            loop.corpses.append(c)
            loop.loot(c)
            first = (loop.corpses[:1] == [c], sum(1 for it in w.items.values() if it.get("container") == corpse))
            w.die(d, ala)
            clock.advance(loop_hunt.LOOT_DEFER_S + 0.5)
            if (nxt := loop.loot_next()) is not None:
                loop.loot(nxt)
            evs = [e["data"] for e in store.job_events("hunt") if e["kind"] == "loot"]
    finally:
        loop_hunt.LOOT_AWAKE_STOP = was
        store.close()
        simclock.uninstall(patched)
    left = sum(1 for it in w.items.values() if it.get("container") == corpse)
    lines = [ln for ln in out.getvalue().splitlines() if "loot" in ln]
    check("stopped after the first pile with the daemon awake 2 off (before: every pile taken beside it), the corpse "
          "first in the queue; looted after its death; one `loot` event of all its gold",
          first[0] and first[1] == n0[0] - 1 and left == 0 and c not in loop.corpses
          and any("looting a firebat stopped after 1 item(s)" in ln for ln in lines)
          and len(evs) == 1 and evs[0]["gold"] == gold and len(evs[0]["items"]) == n0[0],
          f"first {first} left {left} events {[(e['gold'], len(e['items'])) for e in evs]} | {lines[:4]}")


def test_bard_step_shot():
    print("== the live 01:55:56 layout: an infernal mage awake on AlaFlambe 9 off, out of Logan's sight, the pets on the "
          "tile that sees it: no step into its sight to bard (its shot), with tamer.BARD_STEP_UNSHOT off the step ==")
    # run review hunt-20261216-014104-377b finding 4: "infernal mage out of our sight: stepping to (7832, 2262)" for a
    # Discordance, its shot -28 before the skill failed, the cover out of it at 01:56:00 (and hunt-20261215-201614-e095
    # finding 3, a phantasm on the Ossuary's level 3, -33)
    def scene(on):
        w = inferno_world((7832, 2263), [{"key": "infernal mage", "at": [7835, 2254, 0]}], z=0)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        loop, clock, store, patched = hurt_loop(w, 100, ("--no-peace",), pets_at=((7832, 2262), (7832, 2262)))
        ala = w.pets()[0]
        _hold_on(w, m, ala)
        m.spec = {**m.spec, "step_s": 1e9, "specials": []}
        m.next_step = 1e9
        w._warm(m, True)
        out = io.StringIO()
        was, tamer.BARD_STEP_UNSHOT = tamer.BARD_STEP_UNSHOT, on
        try:
            with contextlib.redirect_stdout(out):
                clock.advance(0.3)
                st = loop.state()
                seen = loop.team.bard_sees(st, m.serial)
                stepped = loop.team.bard_step(st, m.serial, peek=True)
        finally:
            tamer.BARD_STEP_UNSHOT = was
            store.close()
            simclock.uninstall(patched)
        return seen, stepped, loop.team.step_why, tuple(w.player.pos[:2])
    after, before = scene(True), scene(False)
    check("out of its sight at (7832, 2263); no step (refused: 'in an awake shooter's shot'), Logan where he stood",
          not after[0] and not after[1] and after[2] is not None and "shot" in after[2][0]
          and after[3] == (7832, 2263), str(after))
    check("...with BARD_STEP_UNSHOT off: the step into its sight, as live", not before[0] and before[1]
          and before[3] != (7832, 2263), str(before))


def test_escape_gate_fight():
    print("== the escape home from beside Inferno level 1's gold moongate, a flamehound coming at Logan already angry "
          "(live 02:25:38): the pets take it before the recall; the walk ends in the recall's reach (2 off the gate) ==")
    # run review hunt-20261216-022057-429d finding 2: 02:25:41-02:26:08 Logan stood 27 s at (7598, 2167), in the
    # recall's reach, 'to the moongate: route 1 steps' three times with no step; the flamehound from 13 off swung on him
    # from 1 off, 47 (100 -> 63), the pets beside him on 'All Follow Me', no 'All Kill' (escape_by_gold_gate had no
    # aggro rule and walked on to the tile beside the gate)
    import loop_hunt
    start, gate = (7598, 2164), (7596, 2169)

    def scene(hound, on):
        info, recalls = {}, []

        def setup(w):
            z = w.stand_z(*start, w.player.z)
            w._teleport(w.player, (*start, z))
            for p, d in zip(w.pets(), ((0, -1), (-1, -1))):
                w._teleport(p, (start[0] + d[0], start[1] + d[1], z))
            if hound:
                at = (7606, 2177)
                w.spawns.append({"key": "flamehound", "at": [*at, w.stand_z(*at, z)], "spread": 0,
                                 "respawn_s": [9999, 9999], "mob": None})
                w._spawn(len(w.spawns) - 1)
                m = info["hound"] = w.mobs[w.spawns[-1]["mob"]]
                m.target, m.threat = w.player.serial, {w.player.serial: 1e9}
                w._warm(m, True)
            info["w"] = w
        orig = loop_hunt.HuntLoop.recall

        def recall(self, *a, **k):
            m = info.get("hound")
            recalls.append((tuple(info["w"].player.pos[:2]), m is not None and m.alive))
            return orig(self, *a, **k)
        saved = loop_hunt.ESCAPE_RECALL_REACH, loop_hunt.ESCAPE_GATE_FIGHTS, loop_hunt.HuntLoop.recall
        loop_hunt.ESCAPE_RECALL_REACH, loop_hunt.ESCAPE_GATE_FIGHTS = on, 2 if on else 0
        loop_hunt.HuntLoop.recall = recall
        try:
            code, out, w, js, evs = main_in_sim((*start, 35), ["--go-home"], scenario="inferno", level="1",
                                                setup=setup)
        finally:
            loop_hunt.ESCAPE_RECALL_REACH, loop_hunt.ESCAPE_GATE_FIGHTS, loop_hunt.HuntLoop.recall = saved
        lines = [ln.split(" ", 1)[-1] for ln in out.splitlines() if "escape" in ln or "recall" in ln or "moongate" in ln
                 or "All " in ln]
        return code, recalls, w.player.ghost, lines
    code, recalls, ghost, lines = scene(True, True)
    fought = next((i for i, ln in enumerate(lines) if ln.startswith("escape: flamehound")), None)
    cast = next((i for i, ln in enumerate(lines) if ln.startswith("recall try 1")), None)
    check("home (exit 0, alive); 'escape: flamehound ... the pets take it first' before the recall, the hound dead when "
          "the recall goes out, from within 2 of the gate (before: the recall cast with it alive)",
          code == 0 and not ghost and fought is not None and cast is not None and fought < cast
          and recalls and not recalls[0][1] and sim_cheb(recalls[0][0], gate) <= 2,
          f"exit {code} recalls {recalls} | {' | '.join(lines)[:700]}")
    code, recalls, ghost, lines = scene(False, True)
    code0, recalls0, _, _ = scene(False, False)
    check("no monster: the walk ends on the first tile of the recall's reach, 2 off the gate (before: beside it, 1 off)",
          code == 0 and recalls and sim_cheb(recalls[0][0], gate) == 2 and recalls0
          and sim_cheb(recalls0[0][0], gate) == 1, f"after {recalls} before {recalls0}")


def test_inferno_area_casts():
    print("== Inferno level 2's casts on the pets measured at parity (2026-12-16): the infernal giant's every ~2 s and the "
          "searing earth's once a fight land on their target pet and on each of us within 1 of it, none on Logan 2 off; "
          "the flame purger's barrage never on Logan ==")
    # capture 20261215_170803 (the runner's five level 2 runs): the giant's cast hit Logan in 37 of 40 casts he stood
    # within 1 of its target, 2 of 193 at 2+; the searing earth's in 15 of 15 within 1, 0 of 8 at 2+; the purger's 49
    # numbers on the pets, none on him (inferno.json ranged_observed, specials; docs/SIM.md "Inferno: level 2 parity")
    x, y, z = INF_OPEN

    def fight(key, logan_off, secs):
        w = inferno_world(INF_L2, [{"key": key, "at": [x - 6, y, z]}])
        hurts = _log_hurts(w)
        m = next(o for o in w.mobs.values() if o.kind == "monster")
        ala = next(p for p in w.pets() if p.name == "AlaFlambe")
        bus = next(p for p in w.pets() if p.name == "Bussin")
        m.hits = m.hits_max = 1e7
        m.spec = {**m.spec, "step_s": 1e9, "melee": None}
        m.next_step = 1e9
        m.target, m.threat = ala.serial, {ala.serial: 1e6}
        for p, at in ((ala, (x, y)), (bus, (x, y + 1))):
            p.mode, p.next_step = "stay", 1e9
            w._teleport(p, (*at, w.stand_z(*at, z)))
            p.hits = p.hits_max = 100000
        w._teleport(w.player, (x + logan_off, y, w.stand_z(x + logan_off, y, z)))
        w.player.hits = w.player.hits_max = 100000
        w.run_until(secs)
        return [(t, v) for t, v, k, n in hurts if k in ("spell", "burst") and n > 0], ala, bus, w.player

    lands, ala, bus, me = fight("infernal giant", 1, 40.0)
    on = collections.Counter(v.serial for _, v in lands)
    check("the giant, Logan 1 off its target: 15+ casts in 40 s (every ~2 s), each on AlaFlambe, Bussin beside her and him",
          on[ala.serial] >= 15 and on[bus.serial] == on[ala.serial] and on[me.serial] >= on[ala.serial] - 1,
          f"casts on AlaFlambe {on[ala.serial]}, Bussin {on[bus.serial]}, Logan {on[me.serial]}")
    lands, ala, bus, me = fight("infernal giant", 2, 40.0)
    on = collections.Counter(v.serial for _, v in lands)
    check("...Logan 2 off: at most one of them on him", on[ala.serial] >= 15 and on[me.serial] <= 1,
          f"casts on AlaFlambe {on[ala.serial]}, Logan {on[me.serial]}")
    for off, want in ((1, True), (2, False)):
        lands, ala, bus, me = fight("searing earth", off, 20.0)
        on = collections.Counter(v.serial for _, v in lands)
        check(f"the searing earth's cast, Logan {off} off its target: on AlaFlambe and Bussin"
              f"{' and him' if want else ', not him'}",
              on[ala.serial] >= 1 and on[bus.serial] == on[ala.serial] and (on[me.serial] == on[ala.serial]) == want
              and (on[me.serial] > 0) == want,
              f"on AlaFlambe {on[ala.serial]}, Bussin {on[bus.serial]}, Logan {on[me.serial]}")
    lands, ala, bus, me = fight("flame purger", 1, 60.0)
    on = collections.Counter(v.serial for _, v in lands)
    check("the flame purger's barrage on AlaFlambe for a minute, none on Logan beside her",
          on[ala.serial] >= 10 and on[me.serial] == 0, f"on AlaFlambe {on[ala.serial]}, Logan {on[me.serial]}")


def test_inferno_hunt():
    print("== Inferno hunts from home: level 2 (the default) by the entrance outside and level 1's gateway, out by a "
          "crimson moongate of its; level 1 out by its golden one; both to Totem and home ==")
    from sim import run as simrun
    for level, minutes, seed in ((None, 30, 1), ("1", 10, 1)):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            r = simrun.run_once(seed, [], scenario="inferno", minutes=minutes, team=INF_TEAM, dungeon_level=level)
        gates = [e.get("gate") for e in r["leave_events"] if e.get("ok")]
        check(f"level {level or 2}: done, kills there, the gold banked at home, out by a moongate",
              r["outcome"] == "done" and r["kills"] > 0 and r["gold_banked"] > 0 and r["hunt_s"] > 120 and gates,
              f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} hunt {r['hunt_s']} gates {gates}")


TIME_OUT = (3523, 1915)       # Time Dungeon: the runebook's 'Time Dungeon' rune lands outside, a step S of its entrance
TIME_L1 = (7338, 1220)        # ...level 1's arrival, on a golden moongate's tile
TIME_TEAM = "AlaFlambe, Bussin"


def time_world(start, spawns=(), seed=1, z=-20):
    from sim import pets
    sc = load("time")
    pets.select(sc, TIME_TEAM)
    sc["spawns"] = [{**s, "respawn_s": [9999, 9999]} for s in spawns]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = [start[0], start[1], z]
    return World(sc, seed=seed)


def test_time_recall_rule():
    print("== Time Dungeon's recall rule: beside level 1's golden moongates only (the arrival's among them); its hunted "
          "part away from them refused; the rune's landing outside allowed; the entrance's step N puts us on level 1 ==")
    import escape
    check("a recall on the arrival's golden gate (7338, 1220) and beside the leave's (7354, 1212) is allowed",
          escape.recall_forbidden((*TIME_L1, -55), 0) is None and escape.recall_forbidden((7354, 1211, -30), 0) is None)
    why = escape.recall_forbidden((7390, 1207, -12), 0)
    check("...in the east hall (7390, 1207) refused", why is not None and "Time Dungeon" in why, str(why))
    check("...at the rune's landing outside (3523, 1915) allowed", escape.recall_forbidden((*TIME_OUT, -5), 0) is None)
    w = time_world(TIME_OUT, z=-5)
    _step(w, 0)
    check("a step N from the landing onto (3523, 1914): level 1's arrival (7338, 1220)", w.player.pos[:2] == TIME_L1,
          str(w.player.pos))


def _time_slam(w, m, facing_to, delay=0.5):
    """`m` (a greater headless) slams at once at `facing_to`'s side: its other specials off, its slam due in `delay`."""
    m.spec = {**m.spec, "step_s": 1e9, "specials": [sp for sp in m.spec["specials"] if sp.get("id") == "slam"]}
    m.spec["specials"] = [{**sp, "alt": None} for sp in m.spec["specials"]]
    m.next_step = 1e9
    m.cd["slam"] = w.t + delay
    w._face(m, facing_to)


def test_time_slam_knockback():
    print("== Time Dungeon's knockback: a greater headless's slam on Logan in its cone pushes him 4 tiles straight away "
          "from it, a tile a 0.1 s, held (Hinder) and his steps refused meanwhile; a wall cuts the push short with one "
          "more number ==")
    # live (capture 20261217_130323, docs/NOTES.md "Time Dungeon: level 1 by hand"): 22:18:02.53 Logan 1 off a headless
    # in its cone, -43, pushed 4 tiles east by four 0x77 0.1 s apart, his steps denied; 21:16:33.65 pushed into the
    # corridor wall, 0 tiles and a second number (-7)
    w = time_world((7386, 1207), [{"key": "greater headless", "at": [7384, 1207, -22]}])
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    _hold_on(w, m, w.player)
    for p in w.pets():
        p.mode = "stay"
        w._teleport(p, (7372, 1206, -28))
    _time_slam(w, m, w.player)
    moved, denied = [], []
    while w.t < 3.0:
        w.run_until(w.t + 0.1)
        moved.append((round(w.t, 1), w.player.pos[:2]))
        if w.player.pos[:2] != (7386, 1207) and not denied:
            before = w.player.pos
            _step(w, 6)
            denied.append(w.player.pos == before)
    slam = [(t, n) for t, v, k, n in hurts if v is w.player and k == "spray"]
    check("one slam number on Logan, then pushed east 4 tiles to (7390, 1207), no wall number",
          len(slam) == 1 and w.player.pos[:2] == (7390, 1207)
          and not any(k == "knockback" for _, v, k, _ in hurts if v is w.player),
          f"slam {slam} ends {w.player.pos} path {[p for _, p in moved][:12]}")
    tiles = [t for t, p in moved if p[0] > 7386]
    check("...a tile about every 0.1 s (the last ~0.3 s after the first) and his step during the hold refused",
          tiles and tiles[0] <= slam[0][0] + 0.15 and denied == [True], f"tiles at {tiles[:6]} denied {denied}")
    check("...held with the Hinder icon (19) on him", w.player.root_icon == 19 or w.player.rooted_until == 0.0,
          str(w.player.root_icon))
    # into the wall: Logan 2 north of it, (7380, 1204) a wall a tile behind him
    w = time_world((7380, 1206), [{"key": "greater headless", "at": [7380, 1208, -24]}])
    hurts = _log_hurts(w)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    _hold_on(w, m, w.player)
    for p in w.pets():
        p.mode = "stay"
        w._teleport(p, (7372, 1206, -28))
    _time_slam(w, m, w.player)
    w.run_until(3.0)
    wall = [n for _, v, k, n in hurts if v is w.player and k == "knockback"]
    check("pushed north into a wall after a tile: one wall number (7-9 song-corrected, as live -7)",
          w.player.pos[:2] == (7380, 1205) and len(wall) == 1, f"ends {w.player.pos} wall {wall}")


def test_time_knock_not_teleporter():
    print("== a knockback during a step is no teleporter: the Mover replans from where it put us and remembers no "
          "teleporter tile ==")
    w = time_world((7390, 1207), [{"key": "greater headless", "at": [7392, 1207, -11]}])
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    _hold_on(w, m, w.player)
    m.spec = {**m.spec, "specials": [], "step_s": 1e9}
    m.next_step = 1e9
    kb = load("time")["specials"]["greater headless"][0]["knockback"]
    loop, clock, store, patched = hurt_loop(w, 100)
    orig, fired = w._walk, []

    def walk(p):
        orig(p)
        if not fired and w.steps_taken:
            fired.append(w.player.pos)
            w._knock(w.player, m, kb)            # the push lands with the step, as a slam timed with it would
    w._walk = walk
    out = io.StringIO()
    try:
        before = set(loop.mover.teleporter_tiles(0))
        with contextlib.redirect_stdout(out):
            loop.mover.walk_to(lambda: (7382, 1207), 0, "test walk")
        after = set(loop.mover.teleporter_tiles(0))
    finally:
        store.close()
        simclock.uninstall(patched)
    log_text = out.getvalue()
    check("the push came mid-walk, the walk still got there, no teleporter learnt, 'knocked back' logged",
          fired and tuple(w.player.pos[:2]) == (7382, 1207) and after == before and "knocked back from" in log_text,
          f"fired {fired} ends {w.player.pos} new tiles {after - before} "
          f"{[l for l in log_text.splitlines() if 'knock' in l or 'teleport' in l][:4]}")


def test_time_spike_traps():
    print("== an apostate scout's spike traps: markers (0x0F3F hue 1109, then 2406) 1-2 off the one of us nearest it; "
          "the runner keeps their tiles off its routes and stands; Logan onto one: 39, a 5 x 20 bleed and -25 AR, the "
          "pets within 1 hit too; a pet sets none off; one use ==")
    w = time_world((7390, 1207), [{"key": "apostate scout", "at": [7398, 1207, -3]}], z=-12)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    sp = next(s for s in m.spec["specials"] if s["kind"] == "traps")
    m.spec = {**m.spec, "specials": [], "ranged": None, "melee": None, "step_s": 1e9}   # its traps the test's alone
    m.next_step = 1e9
    hurts = _log_hurts(w)
    loop, clock, store, patched = hurt_loop(w, 100)
    try:
        w.trap_due.append((w.t, "set", m.key, w.player.pos, {**sp, "count": [2, 2]}))
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 2.0:
                w.run_until(w.t + 0.1)
                loop.team.spray_watch(loop.state())
        traps = set(w.traps)
        kept = set(loop.team.scout_traps)
        stands = loop.team.tiles_within(loop.team.view(loop.state()), 4)
    finally:
        store.close()
        simclock.uninstall(patched)
    check("two traps put down 1-2 off Logan; the runner read both markers: walls to its routes, no stand tile",
          len(traps) == 2 and all(1 <= sim_cheb(t, w.player.pos) <= 2 for t in traps) and kept == traps
          and traps <= loop.mover.traps and not any(t[:2] in traps for t in stands),
          f"traps {traps} kept {kept} mover {loop.mover.traps}")
    tile = sorted(traps)[0]
    pet = w.pets()[0]
    w._teleport(pet, (*tile, w.stand_z(tile[0], tile[1], w.player.z)))
    w.run_until(w.t + 0.5)
    check("a pet on a trap's tile sets nothing off", tile in w.traps and not any(k == "spike trap" for *_, k, _ in hurts))
    w._teleport(w.player, (tile[0] + (1 if tile[0] < 7400 else -1), tile[1], w.player.z))
    w._teleport(pet, (w.player.x, w.player.y, w.player.z))          # beside the trap with Logan
    w.player.hits = w.player.hits_max = 1000
    d = next(d for d in range(8) if (w.player.x + _DIRS[d][0], w.player.y + _DIRS[d][1]) == tile)
    _step(w, d)
    w.run_until(w.t + 16.0)
    on_us = [n for _, v, k, n in hurts if v is w.player and k == "spike trap"]
    on_pet = [n for _, v, k, n in hurts if v is pet and k == "spike trap"]
    check("Logan onto it: 39, then 5 bleed ticks of 20, his AR -25 for 60 s; the pet beside him hit too; spent",
          on_us == [39, 20, 20, 20, 20, 20] and on_pet and w.player.pierce[1] == 25 and tile not in w.traps,
          f"on Logan {on_us} on the pet {on_pet[:3]} pierce {w.player.pierce} left {tile in w.traps}")


_DIRS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def test_time_earth_slam_keep():
    print("== Time Dungeon: a greater earth elemental fighting the pets, Logan behind them on its line: the runner keeps "
          "him out of its 11-tile cone and off its tile's 2; its slams on the pets alone ==")
    # live (capture 20261217_130323): 16 slams on Logan, 789 of his 1,573 there, every one with him 1-6 behind the pets
    # on its line; out of its cone 2 of 12 hit
    w = time_world((7395, 1207), [{"key": "greater earth elemental", "at": [7386, 1207, -18]}], z=-6)
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9, "specials": [sp for sp in m.spec["specials"] if sp.get("id") == "slam"]}
    m.next_step = 1e9
    for p in w.pets():
        p.mode = "stay"
        p.hits = p.hits_max = 100000
        p.rooted_until = 1e9
    w._warm(m, True)
    for p in w.pets():
        w._teleport(p, (7389, 1207, -14))
    loop, clock, store, patched = hurt_loop(w, 100, pets_at=((7389, 1207), (7389, 1207)))
    w._face(m, ala)
    hurts = _log_hurts(w)
    m.cd["slam"] = w.t + 4.0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            t0 = tamer.time.monotonic()
            while tamer.time.monotonic() - t0 < 40 and w.player.alive:
                loop.tick()
    finally:
        store.close()
        simclock.uninstall(patched)
    on_pets = [t for t, v, k, _ in hurts if k == "spray" and v is not w.player]
    on_us = [t for t, v, k, _ in hurts if k in ("spray", "knockback") and v is w.player]
    check("its slams in 40 s landed on the pets (2+), none on Logan",
          len(on_pets) >= 2 and not on_us, f"pets {on_pets[:6]} Logan {on_us} ends {w.player.pos}")


def test_time_corpser_fumes():
    print("== a greater corpser's fumes: Greater Poison on a pet with no number, the unpoisoned one first, never Logan, "
          "on while it is pacified ==")
    w = time_world((7390, 1207), [{"key": "greater corpser", "at": [7396, 1207, -6]}])
    m = next(o for o in w.mobs.values() if o.kind == "monster")
    ala = next(p for p in w.pets() if p.name == "AlaFlambe")
    bus = next(p for p in w.pets() if p.name == "Bussin")
    _hold_on(w, m, ala)
    m.spec = {**m.spec, "step_s": 1e9, "specials": [sp for sp in m.spec["specials"] if sp.get("id") == "fumes"]}
    m.next_step = 1e9
    m.aggro_t = 0.0
    for p, at in ((ala, (7393, 1207)), (bus, (7391, 1208))):
        p.mode = "stay"
        w._teleport(p, (*at, -9))
        p.hits = p.hits_max = 100000
    w.player.hits = w.player.hits_max = 100000
    ala.poison_until, ala.poison_next = 1e9, 1e9          # AlaFlambe poisoned already
    m.cd["fumes"] = w.t + 0.5
    w.run_until(1.5)
    first = bus.poison_until > w.t
    m.calm_until = w.t + 30.0                              # pacified: its fumes go on
    m.target = None
    bus.poison_until = 0.0
    m.cd["fumes"] = w.t + 0.5
    w.run_until(w.t + 1.5)
    check("its first fumes on Bussin (AlaFlambe poisoned), again while pacified; never Logan",
          first and bus.poison_until > w.t and w.player.poison_until <= w.t,
          f"first {first} bus {bus.poison_until:.1f} logan {w.player.poison_until:.1f} t {w.t:.1f}")


def test_time_hunt():
    print("== Time Dungeon hunts from home: the rune outside, the entrance teleporter, the crawl inside level 1's east "
          "boxes only, out by the golden gate (7354, 1212) to Totem and home ==")
    from sim import run as simrun
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        r = simrun.run_once(2, [], scenario="time", minutes=20, team=TIME_TEAM)
    gates = [e.get("gate") for e in r["leave_events"] if e.get("ok")]
    check("done or a supplies leave, kills there, the gold banked at home, out by the moongate",
          r["outcome"] in ("done", "aborted") and r["kills"] > 0 and r["gold_banked"] > 0 and gates,
          f"{r['outcome']} {r['error']} kills {r['kills']} banked {r['gold_banked']} gates {gates}")


def main():
    if pathfind.Walkers().get(0) is None:
        print("SKIP: no map files (install dir)")
        return 0
    for t in (test_clock, test_geometry, test_shove, test_aggro, test_aggro_rules, test_shy_wake, test_bard_and_vet, test_specials,
              test_hunt,
              test_standoff, test_fire, test_pet_res, test_unfollow_after_res, test_retreat_sight, test_spacing, test_no_spacing_after_fight,
              test_vet_tile_off_tank, test_calm_heal,
              test_stairs, test_boss_room_door, test_out_of_boss_room, test_backspawn,
              test_area_first, test_leave_called_off, test_leave_from_far, test_leave_pet_out_of_view, test_leave_pet_hurt_held,
              test_leave_pets_fight_in_view, test_gate_dash,
              test_gate_after_vet, test_gate_one_follow,
              test_bard_sight, test_bard_peek, test_bard_peek_corner, test_bard_kill_tile_spot, test_bard_skip_logged,
              test_bard_other_on_pets, test_bard_provoke, test_rope_sight, test_red_flight,
              test_red_out_of_view, test_red_walled, test_tidal_red_unseen, test_tidal_blocked_flight,
              test_rope_cancel_attacked, test_rope_combat_cooldown, test_rope_ranged, test_red_caster_sight,
              test_red_hamstring, test_red_breaks_recall, test_red_follows_teleporter, test_ossuary_reds,
              test_red_paralyze_dump, test_pouch_breaks_paralyze, test_red_rope_quiet, test_gold_banked,
              test_loot_items,
              test_ledge_attacker,
              test_caster_at_12, test_blightmare_reach, test_cover, test_cover_route_clear, test_cover_not_onto_monster,
              test_cover_by_pets, test_cover_disease_not_held, test_to_pet_not_into_shot, test_to_pet_into_caster_shot,
              test_to_pet_not_into_caster_reach, test_blightmare_first_sight,
              test_blightmare_awake_patrol, test_seek_by_kill_value, test_guard_after_dropped_kill,
              test_purger_back_off, test_purger_no_ping_pong, test_caster_room_pets_first, test_patrol_pull, test_patrol_after_back_off,
              test_patrol_after_pass_over, test_vet_channel_not_ours, test_vet_waits_for_us,
              test_restart_inside, test_walk_in_through_neighbour, test_walk_in_shut,
              test_instrument, test_levels, test_recall_charges, test_essence, test_essence_sim, test_vet_supplies,
              test_xp_farm,
              test_until_amulet, test_until_amulet_held,
              test_ghost_walled, test_ghost_start_pets, test_ghost_petram_pocket, test_ghost_totem_landings,
              test_ghost_data_gate,
              test_standoff_sight, test_standoff_ties, test_pet_death_readout,
              test_idle_pet, test_lone_pet_kill, test_pet_shot, test_countess_held_pet, test_countess_reguard, test_loot_lift_gap,
              test_loot_open_pace,
              test_loot_bag, test_loot_bag_popped,
              test_loot_off_area_hitter, test_loot_chased, test_ally_left_alone, test_kill_unseen_once,
              test_theirs_passed_over,
              test_patrol_off_passed_over_area_hitter, test_walk_past_purger_on_another, test_pets_stuck_off_fight,
              test_pets_locked_off_floor, test_to_pets_floor, test_passed_over_then_on_us,
              test_others_corpse_not_looted,
              test_area_peace, test_audit_mechanics, test_blink_stepoff,
              test_heal_in_place,
              test_songs, test_songs_tidal_floor, test_cure_potion,
              test_pull_budget, test_hold_first_sight, test_unseen_target_passed_over, test_ledge_target_not_picked,
              test_never_aggro_walk_out, test_crawl_seeks_in_view, test_rope,
              test_rest_hurt_pet, test_after_trip_stop_at_home_waits, test_walk_in, test_walk_in_fetch_pet,
              test_wait_pets_attacked, test_tele_dash, test_tele_dash_blocked, test_tele_occupied,
              test_walk_in_red_first_level,
              test_walk_in_red_second_level, test_walk_in_stop_turns_back, test_escape_after_walk_in_error, test_go_home,
              test_go_home_tidal_level3,
              test_maus2_steps_out, test_go_home_maus2, test_maus2_gate_from_below,
              test_tidal_gate_no_dest, test_tidal_gate_oxygen_gump, test_ghost_sim_tidal, test_ghost_home_tidal,
              test_corpse_run_record, test_corpse_run, test_corpse_run_expired, test_corpse_run_weight,
              test_corpse_run_not_theirs,
              test_no_escape_on_death_or_stop, test_soul_jar, test_soul_jar_guards, test_soul_jar_defer,
              test_transfixed_walk, test_walk_failed_carries_on, test_career_junctures, test_armor,
              test_tamer_scan_rows, test_pet_aggro_setting, test_party_validation, test_pet_builds, test_anchors_pinned,
              test_pet_mitigation,
              test_pet_cast_reach,
              test_kdmg_barding, test_parity_team, test_perk_conditions, test_dreamlull, test_opportunity_punishment,
              test_vet_codex,
              test_team_run,
              test_cast_then_flight, test_cast_lost_out_of_range, test_cast_not_interrupted, test_trace_roundtrip,
              test_trace_no_side_effects, test_scenario_inherit, test_chain_links, test_tidal_oxygen, test_tidal_dolphin,
              test_tidal_ooze_and_brood, test_tidal_dig, test_tidal_leave_coming, test_tidal_pinch,
              test_tidal_leave_crab, test_tidal_leave_pocket, test_leave_fought_shadowguard, test_leave_fought_red_ahead,
              test_leave_short_of_air,
              test_tidal_voidfin_dive,
              test_tidal_large_swing,
              test_tidal_scorch, test_scorch_telegraph, test_scorch_stand_off, test_standoff_war_sight,
              test_standoff_cover_shuttle, test_standoff_melee_on_us, test_standoff_follow_hops,
              test_standoff_shallow_gain,
              test_scorch_windup_step,
              test_potion_after_vet, test_drink_on_the_move, test_patrol_refused_hold, test_lag_guard,
              test_zoa_lightning, test_scorch_susceptible, test_zoa_volley, test_zoa_on_pets_vet, test_zoa_dip,
              test_loot_tile_zoa_per_tile, test_to_pet_detour, test_rejoin_detour, test_shooter_hits,
              test_shooter_stand_off, test_loose_on_us, test_frenzyfin_reach, test_frenzyfin_on_pet,
              test_patrol_spot_ranged_pet, test_patrol_purger_cluster, test_pets_fight_from_range,
              test_patrol_far_back, test_vet_walk_off_melee, test_war_flicker_awake, test_loot_off_melee, test_pets_fighting_hold,
              test_tidal_bedrock_spray, test_spray_stand_off,
              test_spray_windup_fewest_steps, test_spray_loot_wait, test_spray_hold_awake,
              test_tidal_bubbles, test_tidal_marinerbane, test_bubbles_step_off, test_tidal_level3_bursts,
              test_tidal_recall_rule, test_tidal_backlash, test_tidal_pressure, test_tidal_specials5, test_avoid_backlash,
              test_area_hitters, test_shy_by_ai, test_backspawn_on_arrival, test_retreat_by_the_pets, test_wail_far_reach,
              test_consort_lurk, test_approach_short_of_consort, test_consort_spot_open_after_death,
              test_walk_in_fought, test_oxygen_hop, test_oxygen_stairs, test_oxygen_far, test_oxygen_return,
              test_oxygen_leg_past_shooter, test_cover_leg_shuttle,
              test_shot_wait_nook, test_loot_held_left, test_back_off_hold_nook,
              test_step_in,
              test_step_in_fallback, test_front_gate_crab, test_duck, test_oxygen_dolphin,
              test_tidal_hunt,
              test_ossuary_recall_rule,
              test_ossuary_delayed_bursts, test_target_tile, test_hierarch_sight_ahead, test_hierarch_channel_two_off,
              test_bard_step_channel,
              test_beetle_charge_keep,
              test_blightwalker_blight_step,
              test_embalmer_puddle_step,
              test_ossuary_execution_step, test_deathbringer_rain_step, test_burrowbug_dig_step, test_retreat_dry,
              test_hunter_net_apart, test_embalmer_unseen_steps,
              test_spike_trap_world, test_spike_trap_field, test_pyromancer_fire_field,
              test_ossuary_death_brood, test_ossuary_net_and_blight, test_pets_pass_through, test_ossuary_hunt,
              test_cavernam_upscale, test_week_status, test_calibrate_tag_boxes, test_cavernam_silica_shards,
              test_cavernam_winter_seeds, test_cavernam_crag_spells,
              test_cavernam_wyrm_breath,
              test_cavernam_awake_held, test_cavernam_shards_keep, test_cavernam_shards_on_logan,
              test_cavernam_shards_p24, test_cavernam_standoff_awake, test_cavernam_crag_wave,
              test_cavernam_shards_cue_then, test_cavernam_shards_cue_wait, test_cavernam_shards_bard_cursor,
              test_cavernam_shards_p24, test_cavernam_hornbeast_blast, test_cavernam_hornbeast_lead,
              test_cavernam_crag_first_wave,
              test_cavernam_avalanche_wave,
              test_cavernam_theirs_silicite,
              test_cavernam_theirs_prowler, test_cavernam_barb_swarm, test_cavernam_prowler_front,
              test_cavernam_recall_rule,
              test_cavernam_hunt,
              test_ssc_recall_rule, test_ssc_strips, test_ssc_strip_routes, test_ssc_mud_spray, test_ssc_pontiff_orb,
              test_ssc_stoneshaper, test_ssc_pontiff_volley, test_ssc_others,
              test_ssc_patrol_named, test_ssc_bard_beyond_range, test_ssc_pontiff_flee, test_ssc_rope, test_ssc_red_race,
              test_ssc_hunt,
              test_petram_week_spawns, test_petram_recall_rule, test_petram_strips, test_petram_routes, test_petram_on_tile,
              test_petram_patrol_creek, test_petram_idols_strip, test_petram_dash_melee, test_petram_brood_alone,
              test_petram_harpy_reach,
              test_petram_wisp_shot, test_corpse_run_floors, test_corpse_run_from_outside, test_spare_armor,
              test_petram_hunt,
              test_inferno_recall_rule, test_inferno_teleporters, test_inferno_gateway_blockers, test_inferno_gateway_shut,
              test_inferno_lava_pool, test_inferno_pool_route,
              test_inferno_fire_rain,
              test_inferno_bonfire_wisp, test_inferno_wisp_wall, test_inferno_fragments, test_inferno_charge_step,
              test_inferno_charge_keep,
              test_inferno_ash_tree_volley, test_inferno_ash_tree_cover, test_inferno_boiler_cast,
              test_inferno_boiler_keep_off, test_inferno_boiler_loot, test_far_shot, test_inferno_area_casts,
              test_loot_awake_stop, test_bard_step_shot, test_escape_gate_fight,
              test_inferno_hunt,
              test_time_recall_rule, test_time_slam_knockback, test_time_knock_not_teleporter, test_time_spike_traps,
              test_time_earth_slam_keep, test_time_corpser_fumes, test_time_hunt):
        t()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
