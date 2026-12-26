"""Winterlands (harness/winterlands.py): the instances' frame, the ticket count and the session clock, on the lines
of the user's first run (capture 20261219_115610).

Run: python harness/test_winterlands.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import winterlands as wl  # noqa: E402

FAILURES = []
ME, PACK, BAG = 0x00104A60, 0x40000001, 0x40000002
HX, HY = wl.HARD_OFFSET
TOWN = (1607, 1532, 0)
HARD = (7510, 539, 0)


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def say(text):
    return {"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0, "text": text}


def test_frame():
    print("== the two instances share the Normal copy's frame; nothing else is in one ==")
    check("the Hard arrival tile: hard, its Normal twin", wl.to_frame(7510, 539) == ("hard", 7510 - HX, 539 - HY))
    check("a Normal tile: its own coordinates", wl.to_frame(6800, 200) == ("normal", 6800, 200))
    check("the Prevalia bank, another facet, no position: none",
          [wl.to_frame(1606, 1524), wl.to_frame(6800, 200, 1), wl.to_frame(None, None)] == [None] * 3)


def test_tickets():
    print("== tickets: by name, in the pack at any depth; unnamed or elsewhere: not counted ==")
    items = {f"0x{PACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{ME:08X}"},
             f"0x{BAG:08X}": {"graphic": 0x0E76, "container": f"0x{PACK:08X}"},
             "0x40000010": {"graphic": wl.TICKET_GRAPHIC, "amount": 2, "container": f"0x{PACK:08X}",
                            "name": "winterlands 2026 ticket"},
             "0x40000011": {"graphic": wl.TICKET_GRAPHIC, "container": f"0x{BAG:08X}", "name": "Winterlands Ticket"},
             "0x40000012": {"graphic": wl.TICKET_GRAPHIC, "container": f"0x{PACK:08X}"},
             "0x40000013": {"graphic": wl.TICKET_GRAPHIC, "container": "0x4AE0DD2C", "name": "winterlands 2026 ticket"}}
    check("2 in the pack + 1 in a bag", wl.tickets({"items": items}, ME) == 3, str(wl.tickets({"items": items}, ME)))


def test_session():
    print("== the session: the server's lines are the clock; thousands with commas summed ==")
    log = wl.WinterLog()
    log.feed([say("You increase your [EventScore by 950. Current score is 4,000")], 0.0, TOWN)
    check("in town: no session, the score kept", log.status(0.0) is None and log.score == 4000)
    log.feed([say(wl.START)], 10.0, TOWN)          # the line comes before the teleport's position
    log.feed([say("You increase your [EventScore by 1,613. Current score is 5,613"), say("hello")], 70.0, HARD)
    s = log.status(70.0)
    check("hard, 829 s left, 1,613 from one paid line", s is not None and (s["instance"], s["left_s"], s["gained"],
                                                                            s["paid"], s["score"])
          == ("hard", 829.0, 1613, 1, 5613), str(s))
    log.feed([say("The gift contains a large amount of event score! "),
              say("You increase your [EventScore by 6,000. Current score is 11,613")], 100.0, HARD)
    s = log.status(100.0)
    check("a gift's score line counts in the points, not as a paid kill", (s["gained"], s["paid"]) == (7613, 1), str(s))
    log.feed([say("You now have 5 minutes left remaining in this realm.")], 600.0, HARD)
    check("the 5-minute line re-anchors the end", log.status(600.0)["left_s"] == 301.0, str(log.status(600.0)))
    log.feed([say(wl.END)], 899.0, HARD)            # the end line, the ejection's teleport not yet in
    check("the end line ends it, the stale position inside doesn't reopen it", log.status(899.0) is None)
    log.feed([], 899.1, TOWN)
    check("in town after: none", log.status(899.1) is None)


def test_missed_lines():
    print("== lines missed (a proxy restart): the position opens and closes the session ==")
    log = wl.WinterLog()
    log.feed([], 1000.0, (6800, 200, 0))
    check("inside without the start line: a normal session", (log.status(1000.0) or {}).get("instance") == "normal")
    log.feed([], 1005.0, TOWN)
    check("ejected: still on for the grace", log.status(1005.0) is not None)
    log.feed([], 1005.0 + wl.LEAVE_GRACE_S, TOWN)
    check("out for the grace: over", log.status(1015.0) is None)
    log.feed([], 2000.0, (6800, 200, 0))
    log.feed([], 2000.0 + wl.SESSION_S + wl.LEAVE_GRACE_S + 1, (6800, 200, 0))
    check("past its end even while inside: over", log.session is None)


def test_speaker():
    print("== the session lines count only from the system or over our own head ==")
    log = wl.WinterLog()
    other = {"ev": "speech_heard", "serial": 0x00055555, "type": 0, "text": wl.START}
    log.feed([other], 10.0, TOWN, me=ME)
    check("another's '15 minutes' line over his head: no session", log.session is None)
    log.feed([{**say(wl.START), "serial": ME}], 11.0, HARD, me=ME)
    check("ours: the session", (log.status(11.0) or {}).get("instance") == "hard")
    log.feed([{**say("You increase your [EventScore by 967. Current score is 967"), "serial": "0xFFFFFFFF"}], 12.0,
             HARD, me=ME)
    check("a system line with a hex serial: paid", (log.status(12.0) or {}).get("gained") == 967)


def test_box_and_gifts():
    print("== the crawl box of each instance; gifts by graphic or label, in an instance, nearest first ==")
    check("hard's box is the normal one shifted", wl.crawl_box("hard") == (6616 + HX, 64 + HY, 6975 + HX, 323 + HY))
    check("the wandering healer: Kineta's tile in Normal, Baxter's (7493, 578) in Hard",
          (wl.healer_at("normal"), wl.healer_at("hard")) == ((6789, 142), (7493, 578)))
    check("each open spot off the station lies on the island of the instance it is asked for",
          all(wl.to_frame(*wl.in_instance(s, inst)) == (inst, *s) for s in wl.OPEN_SPOTS for inst in ("normal", "hard")))
    me = (7526, 564)
    world = {"items": {
        "0x41000001": {"graphic": 0x46A2, "x": 7530, "y": 564, "container": None},     # 4 off
        "0x41000002": {"graphic": 0x0EED, "x": 7527, "y": 565, "container": None},     # gold, 1 off
        "0x41000003": {"graphic": 0x9999, "x": 7528, "y": 564, "container": None},     # labelled, 2 off
        "0x41000004": {"graphic": 0x46A7, "x": 7543, "y": 564, "container": None},     # 17 off (GIFT_R 16)
        "0x41000005": {"graphic": 0x232A, "x": 7527, "y": 564, "container": "0x40000001"},   # in a bag
        "0x41000006": {"graphic": 0x232A, "x": 1607, "y": 1532, "container": None}},   # in town
        "labels": {"0x41000003": "mysterious gift"}}
    got = [k for _, k, _ in wl.gifts(world, me)]
    check("the labelled one 2 off, then the 0x46A2 4 off; none past GIFT_R, in a bag or in town", got
          == ["0x41000003", "0x41000001"], str(got))
    check("with radius 17 the one 17 off comes last",
          [k for _, k, _ in wl.gifts(world, me, radius=17)][-1] == "0x41000004")
    check("a tried one is left out", [k for _, k, _ in wl.gifts(world, me, {"0x41000003"})] == ["0x41000001"])
    def w(hits, buffs=None, poisoned=False):
        return {"self": {"hits": hits, "hits_max": 100, "poisoned": poisoned}, "buffs": buffs or {}}
    def ok(hits, buffs=None, poisoned=False, potion_in=0.0, potions=40, instance="normal"):
        return wl.gift_unsafe(w(hits, buffs, poisoned), ME, instance, potion_in, potions, 0.8) is None
    # the worst trap seen (17, then 5 ticks of 20, 3 s apart): a potion ready under 80, 20 back, another 10 s on
    check("a potion ready: a gift down to 88 hits (outlives 17 + 5 x 20 with 10 to spare), not at 87",
          ok(100) and ok(88) and not ok(87))
    check("...at 100 with the potion 5 s off; not with it 9 s off, one potion left, or none: 117 would kill us",
          ok(100, potion_in=5.0) and not ok(100, potion_in=9.0) and not ok(100, potions=1)
          and not ok(100, potion_in=None, potions=0))
    check("...nor in Hard (27 + 8 x 22), nor poisoned, nor bleeding with no end known",
          not ok(100, instance="hard") and not ok(100, poisoned=True)
          and wl.gift_unsafe(w(100, {f"0x{ME:08X}": {"21": {}}}), ME) == "bleeding")
    import time as _t
    check("a bleed past its end is stale (live 14:27:30, a gift under Logan unopened); 3 ticks more of one is too many",
          ok(100, {f"0x{ME:08X}": {"21": {"ends_t": _t.time() - 420}}})
          and not ok(100, {f"0x{ME:08X}": {"21": {"ends_t": _t.time() + 9}}}))
    check("outlives: 60 at 71 leaves 11 over the 10 to spare, at 70 not",
          wl.outlives(71, 100, 60, (), None, 0, 0.8, 0, 10) and not wl.outlives(70, 100, 60, (), None, 0, 0.8, 0, 10))
    mobs = {"mobiles": {"0x00065001": {"graphic": 0x512, "x": 6798, "y": 279},                  # 2 off, by body
                        "0x00065002": {"graphic": 0x0C8, "x": 6799, "y": 280},                  # labelled, 1 off
                        "0x00065003": {"graphic": 0x512, "x": 6815, "y": 279},                  # 15 off (REINDEER_R 14)
                        "0x00065004": {"graphic": 0x191, "x": 6800, "y": 281}},                 # an outrider
            "labels": {"0x00065002": "a reindeer mount", "0x00065004": "a boreal outrider"}}
    got = [k for _, k, _ in wl.reindeers(mobs, (6800, 280))]
    check("reindeer: the labelled one 1 off, the 0x512 body 2 off; not one 15 off, nor the outrider", got
          == ["0x00065002", "0x00065001"], str(got))


def test_approach_unsafe():
    print("== no walk up to a target bleeding out, nor hurt with the potion down (live 12-21 13:53:14) ==")
    import time as _t
    import types
    import tamer
    potion = [True]
    team = types.SimpleNamespace(h=types.SimpleNamespace(me=lambda st: ME), a=types.SimpleNamespace(heal_at=0.8),
                                 potion_ready_soon=lambda st: potion[0])

    def st(hits, bleed_s=None):
        buffs = {f"0x{ME:08X}": {"21": {"ends_t": _t.time() + bleed_s}}} if bleed_s is not None else {}
        return {"world": {"self": {"hits": hits, "hits_max": 100}, "buffs": buffs}}
    why = lambda s: tamer.Team.approach_unsafe(team, s)   # noqa: E731
    check("100 hits with 9 s of a bleed left (~90 to come): held; with 1 tick left: not; no bleed: not",
          why(st(100, 8.5)) is not None and why(st(100, 2.0)) is None and why(st(100)) is None,
          str([why(st(100, 8.5)), why(st(100, 2.0))]))
    # live 2026-12-26 07:34:48: 9 s held at 100 hits for an enforcer's four ticks of 12 (a timer a tick, 3 s apart)
    def ticks(value, n, gone=0):
        s = st(100, 3.0 * n - 0.5)
        s["world"]["buffs"][f"0x{ME:08X}"]["21"]["timers"] = [
            {"value": value, "end": 50000 + 3000 * i} for i in range(1 - gone, n + 1)]
        return s
    check("four ticks of 12 to come: on; four of 26: held; one of 26 left of five: on", why(ticks(12.0, 4)) is None
          and "104" in (why(ticks(26.0, 4)) or "") and why(ticks(26.0, 1, gone=4)) is None,
          str([why(ticks(12.0, 4)), why(ticks(26.0, 4)), why(ticks(26.0, 1, gone=4))]))
    ready = why(st(74))
    potion[0] = False
    check("74 hits under --heal-at 0.8: held with the potion down, not with it ready",
          why(st(74)) is not None and ready is None, "")


def test_reindeer_clear():
    print("== no reindeer walk into an awake monster's reach or while we mustn't approach (live 12-21 21:11:20) ==")
    import types
    import loop_hunt
    deer, storm = 0x00108001, 0x00108002
    unsafe = [None]
    h = types.SimpleNamespace(args=types.SimpleNamespace(winterlands="normal"), reindeer_tried=set(), dead=set(),
                              reindeer_held=None, pos=lambda st: (6667, 249), me=lambda st: ME,
                              team=types.SimpleNamespace(roster={}, approach_unsafe=lambda st: unsafe[0],
                                                         view=lambda st: types.SimpleNamespace(
                                                             mobs=[], first_on_us=lambda t, margin=1: [])))
    h.walk_unclear = lambda st, spot: loop_hunt.HuntLoop.walk_unclear(h, st, spot)

    def st(storm_at=None, war=True):
        mobs = {f"0x{deer:08X}": {"x": 6654, "y": 259, "graphic": wl.REINDEER_BODY, "name": "a reindeer mount"}}
        if storm_at is not None:
            mobs[f"0x{storm:08X}"] = {"x": storm_at[0], "y": storm_at[1], "name": "a winter storm",
                                      "flags": 0x40 if war else 0}
        return {"movement": {"self_serial": ME}, "world": {"mobiles": mobs, "items": {}, "labels": {}}}
    old = loop_hunt.combat.attackable
    loop_hunt.combat.attackable = lambda world, k: (k != f"0x{deer:08X}", "")
    try:
        near = lambda s: loop_hunt.HuntLoop.reindeer_near(h, s)   # noqa: E731
        clear, by_storm, idle_storm, far_storm = near(st()), near(st((6655, 260))), near(st((6655, 260), war=False)), \
            near(st((6662, 259)))
        grip = {"serial": 0x00108003, "pos": (6646, 259), "war": True, "shy": True, "kind": "wintergrip"}
        h.team.view = lambda st: types.SimpleNamespace(mobs=[grip], shot_seen={(grip["serial"], (6646, 259),
                                                                                (6654, 259))},
                                                       first_on_us=lambda t, margin=1: [])
        shot = near(st())
        # live 12-22 12:31:03-14: two idle winterlands enforcers by a gift woke on Logan there, 10 off the pets, dead
        enforcer = {"serial": 0x00108004, "pos": (6656, 260), "war": False, "shy": False, "kind": "winterlands enforcer"}
        h.team.view = lambda st: types.SimpleNamespace(mobs=[enforcer], shot_seen=set(),
                                                       first_on_us=lambda t, margin=1: [enforcer])
        woken = near(st())
        h.team.view = lambda st: types.SimpleNamespace(mobs=[], shot_seen=set(), first_on_us=lambda t, margin=1: [])
        unsafe[0] = "bleeding, ~90 to come at 100/100"
        bleeding = near(st())
    finally:
        loop_hunt.combat.attackable = old
    check("a reindeer with nothing awake by it: taken; an awake winter storm 1 off it (reach 6): not; the storm idle: "
          "taken; the storm 8 off: taken; in an awake wintergrip's shot 8 off: not; an idle enforcer that would take "
          "us there before a pet: not; bleeding out (approach_unsafe): not",
          clear is not None and by_storm is None and idle_storm is not None and far_storm is not None
          and shot is None and woken is None and bleeding is None,
          str([clear is not None, by_storm, idle_storm is not None, far_storm is not None, shot, woken, bleeding]))


def main():
    for t in (test_frame, test_tickets, test_session, test_missed_lines, test_speaker, test_box_and_gifts,
              test_approach_unsafe, test_reindeer_clear):
        t()
    print("\nALL PASS" if not FAILURES else f"\n{len(FAILURES)} FAILED: {FAILURES}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
