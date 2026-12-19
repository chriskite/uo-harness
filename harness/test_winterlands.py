"""Winterlands (harness/winterlands.py): the instances' frame, the ticket count and the session clock.

Run: python harness/test_winterlands.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import winterlands as wl  # noqa: E402

FAILURES = []
ME, PACK, BAG = 0x00104A60, 0x40000001, 0x40000002
EX, EY = wl.EAST_OFFSET


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def say(text):
    return {"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0, "text": text}


def test_frame():
    print("== the two instances share the west copy's frame; nothing else is in one ==")
    check("a west tile: its own coordinates", wl.to_frame(6800, 200) == ("west", 6800, 200))
    check("the same tile in the east copy: the same frame tile", wl.to_frame(6800 + EX, 200 + EY) == ("east", 6800, 200))
    check("the Prevalia bank, another facet, no position: none",
          [wl.to_frame(1606, 1524), wl.to_frame(6800, 200, 1), wl.to_frame(None, None)] == [None] * 3)


def test_tickets():
    print("== tickets: by name, in the pack at any depth; unnamed or elsewhere: not counted ==")
    items = {f"0x{PACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{ME:08X}"},
             f"0x{BAG:08X}": {"graphic": 0x0E76, "container": f"0x{PACK:08X}"},
             "0x40000010": {"graphic": 0x4F00, "amount": 2, "container": f"0x{PACK:08X}", "name": "Winterlands Ticket"},
             "0x40000011": {"graphic": 0x4F00, "container": f"0x{BAG:08X}", "name": "a winterlands ticket (2026)"},
             "0x40000012": {"graphic": 0x4F00, "container": f"0x{PACK:08X}"},
             "0x40000013": {"graphic": 0x4F00, "container": "0x4AE0DD2C", "name": "Winterlands Ticket"}}
    check("2 in the pack + 1 in a bag", wl.tickets({"items": items}, ME) == 3, str(wl.tickets({"items": items}, ME)))


def test_session():
    print("== the session: from the first look inside to the ejection, the score lines summed ==")
    log = wl.WinterLog()
    log.feed([say("You increase your [EventScore by 950. Current score is 4000")], 0.0, (1606, 1524, 0))
    check("in town: no session, the score kept", log.status(0.0) is None and log.score == 4000)
    log.feed([], 10.0, (6800 + EX, 200 + EY, 0))
    log.feed([say("You increase your [EventScore by 1071. Current score is 5071"), say("hello")], 70.0,
             (6810 + EX, 205 + EY, 0))
    s = log.status(70.0)
    check("east instance, 840 s left, one paid line", s is not None and (s["instance"], s["left_s"], s["gained"],
                                                                          s["paid"], s["score"])
          == ("east", 840.0, 1071, 1, 5071), str(s))
    log.feed([], 905.0, (1650, 1456, 0))
    check("ejected: still on for the grace", log.status(905.0) is not None)
    log.feed([], 905.0 + wl.LEAVE_GRACE_S, (1650, 1456, 0))
    check("out for the grace: over", log.status(915.0) is None)
    log.feed([], 1000.0, (6800, 200, 0))
    log.feed([], 1000.0 + wl.SESSION_S + wl.LEAVE_GRACE_S + 1, (6800, 200, 0))
    check("a new session in the west copy, over past its end even while inside", log.status(2000.0) is None)


def main():
    for t in (test_frame, test_tickets, test_session):
        t()
    print("\nALL PASS" if not FAILURES else f"\n{len(FAILURES)} FAILED: {FAILURES}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
