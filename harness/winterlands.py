"""Winterlands (event 2026-12-19 11:00 EST to 12-26; docs/PLAN.md "Winterlands", `ctl know get 17286`): where the
instances are, the session clock, the score, the tickets in the pack and the way to the Train Conductor.

Written before the event from the map files and the earlier events; the user's first runs (with a capture) replace
every [INFERENCE] below with what the server does.

- **The instances** (map0.uoo, 2026-12-18): two copies of one snow island crossed by railway track (1,019 "track"
  statics, snow, cedars, a station), west (6616, 64)-(6976, 360) and east, the same land at (+704, +436): every land
  tile of (6700, 120)-(6900, 300) equal at that shift, about a quarter at the neighbouring ones. The west box's last 36
  rows are open water the east copy lacks. That these are the Winterlands' Normal and Hard instances is [INFERENCE]
  (the post's two instances; the Field of Souls' were the same way, fos_field.HARD_OFFSET); which is which, the first
  run shows. Both share one frame: the west copy's coordinates (to_frame).
- **The session** (the post: 15 minutes, then ejected to town): it starts when our position first lands in an
  instance and ends when we are out of it LEAVE_GRACE_S or SESSION_S + LEAVE_GRACE_S have passed. The Field of Souls
  ejected 892-894 s after its start line, the Hunting Grounds 899-904 s; the lines that open and close a Winterlands
  session are unseen, so the position is the clock's source until they are.
- **The score**: the Field of Souls paid each kill as "You increase your [EventScore by N. Current score is M" (system
  text), a kill's points by our share of its damage (`ctl know get 17118`). The same line here is [INFERENCE].
- **Tickets**: bound, stackable or not, graphic unseen; counted by name in the backpack at any depth.
- **The way in**: from Logan's house, his own rune tome's "Prev Bank" rune lands at (1606, 1524), 6 tiles from the
  Prevalia bank (places.landings; the DTF library's "Prev North" lands on the same tile), where the post puts a Train
  Conductor; Corpse Creek's bank is the DTF library's "8. Corpse Creek Bank" (874, 711). The conductor is found by its
  click label near the bank (loop_hg.find_npc's way); its tile is unseen.
- **Invulnerable mobiles**: the Winterlands Courier is scenery by name (threats.UNHARMABLE), never a target.
"""
from __future__ import annotations

import re

import combat

FACET = 0
WEST_BOX = (6616, 64, 6976, 360)               # x0, y0, x1, y1 (exclusive): the west island with its water
EAST_OFFSET = (704, 436)
INSTANCES = (("west", (0, 0)), ("east", EAST_OFFSET))   # which is Normal and which Hard: the first run [INFERENCE]
SESSION_S = 900.0                              # the post's 15 minutes
LEAVE_GRACE_S = 10.0                           # out of the instance this long (the ejection), or past the end: over

TICKET = re.compile(r"\bwinterlands ticket\b", re.IGNORECASE)
SCORE = re.compile(r"^You increase your \[EventScore by (\d+)\. Current score is (\d+)")   # [INFERENCE] the FoS line
CONDUCTOR = "train conductor"
TOWNS = {"prevalia": {"rune": "Prev Bank", "landing": (1606, 1524)},              # Logan's own rune tome
         "corpse creek": {"library": "dtf", "rune": "8. Corpse Creek Bank", "landing": (874, 711)}}
GIFT = re.compile(r"\bmysterious gift\b", re.IGNORECASE)


def to_frame(x, y, facet=FACET):
    """(instance name, frame x, frame y) of a tile inside an instance (the west copy's coordinates), else None."""
    if x is None or y is None or facet != FACET:
        return None
    x0, y0, x1, y1 = WEST_BOX
    for name, (dx, dy) in INSTANCES:
        fx, fy = x - dx, y - dy
        if x0 <= fx < x1 and y0 <= fy < y1:
            return name, fx, fy
    return None


def tickets(world: dict, me: int) -> int:
    """Winterlands tickets in our backpack, any bag depth (by the item's name; an unnamed item doesn't count)."""
    items = world["items"]
    pack = combat.backpack(items, me)
    if pack is None:
        return 0
    return sum(int(it.get("amount") or 1) for _, it in combat.pack_items(items, pack) if TICKET.search(it.get("name") or ""))


class WinterLog:
    """One character's Winterlands sessions from its position and the server's lines (module docstring): feed() each
    look, status() for the runner and the viz."""

    def __init__(self):
        self.session: dict | None = None    # {instance, start, ends, out_t, score0, gained, paid}: paid = score lines
        self.score: int | None = None       # the latest "Current score is M"

    def feed(self, events, now: float, pos) -> None:
        """`pos`: our (x, y[, z]) and facet as (x, y, facet) or None; `events`: the link's new events."""
        where = to_frame(pos[0], pos[1], pos[2] if len(pos) > 2 else FACET) if pos else None
        s = self.session
        if s is None and where is not None:
            s = self.session = {"instance": where[0], "start": now, "ends": now + SESSION_S, "out_t": None,
                                "score0": self.score, "gained": 0, "paid": 0}
        elif s is not None:
            if where is None:
                s["out_t"] = s["out_t"] or now
            else:
                s["out_t"] = None
        for e in events:
            if e.get("ev") != "speech_heard" or not (m := SCORE.match(e.get("text") or "")):
                continue
            self.score = int(m.group(2))
            if s is not None:
                s["gained"] += int(m.group(1))
                s["paid"] += 1
        if s is not None and (now > s["ends"] + LEAVE_GRACE_S
                              or (s["out_t"] is not None and now - s["out_t"] >= LEAVE_GRACE_S)):
            self.session = None

    def status(self, now: float) -> dict | None:
        """The session now ({instance, left_s, elapsed_s, gained, paid, score}), or None outside one."""
        s = self.session
        if s is None:
            return None
        return {"instance": s["instance"], "left_s": round(max(0.0, s["ends"] - now), 1), "gained": s["gained"],
                "paid": s["paid"], "score": self.score, "elapsed_s": round(now - s["start"], 1)}
