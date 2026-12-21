"""Winterlands (event 2026-12-19 11:00 EST to 12-26; docs/PLAN.md "Winterlands", `ctl know get 17286`): where the
instances are, the session clock, the score, the tickets in the pack and the way to the Train Conductor.

Measured on the user's first run (Hard, capture 20261219_115610, 13:19:39-13:34:28; docs/NOTES.md "Winterlands");
[INFERENCE] marks what that run didn't show.

- **The instances** (map0.uoo, 2026-12-18): two copies of one snow island crossed by railway track, Normal at
  (6616, 64)-(6976, 360) and Hard the same land at (+704, +436). Hard is the east copy (the run walked (7467-7630,
  539-721) and arrived at (7510, 539)); the west copy being Normal follows [INFERENCE until a Normal run]. Both share
  one frame: the Normal copy's coordinates (to_frame).
- **The session**: over our head "*You now have 15 minutes in this realm*" as we arrive, "You now have 10 (5) minutes
  left remaining in this realm." 287 s (588 s) later, and "Your body can no longer sustain itself within the
  Winterlands." at 889 s, then the ejection to (1607, 1532) by the Prevalia bank. The lines are the clock; our
  position opens a session whose start line we missed and closes one whose end line we missed (out of both copies
  LEAVE_GRACE_S, or SESSION_S + LEAVE_GRACE_S past its start).
- **The score**: per kill, system text "You increase your [EventScore by 1,613. Current score is 2,287" (thousands
  with commas). A monster we killed alone pays its full value; a shared one paid 2-26 % of it (`ctl know get 17354`).
- **Tickets**: "winterlands 2026 ticket", graphic 0xB0CB, at the backpack's top level (dropped by a dungeon kill,
  "You have received a Winterlands ticket! It has been placed in your backpack."); counted by name at any depth.
- **The way in**: Logan's rune tome's "Prev Bank" lands at (1606, 1524); Gaston the train conductor (serial 0x8931)
  stands at (1610, 1528). Double-click him: gump 0xD5F60D8C, button 3 "Enter Winterlands"; the same gump id comes
  back with the two instances and their player counts, button 1 Normal, 2 Hard. Our own mount is stabled on entry
  ("Your mount finds a quiet place to rest safely.") and back on exit ("Your mount returns."); pets come along.
  Corpse Creek's conductor: the DTF library's "8. Corpse Creek Bank" (874, 711), his tile unseen.
- **Reindeer** (the user's Normal run, 14:02:13): a killed boreal outrider leaves "a reindeer mount" (body 0x512,
  notoriety 7) on its tile (the user rode one 2 s after the kill; another, left alone, was gone 3-6 s after its
  outrider died); double-clicked, we ride it (mount layer, item graphic 0x2362) until the session
  ends: runs take 0.1 s a tile against 0.2 on foot, the pets kept up (median 4 tiles off against 3), and the score
  came 50 a second after against 42 before (n=1, other things changed too).
- **Couriers** (body 0x165, notoriety 7: yellow, scenery by threats.identify; threats.UNHARMABLE by name too) say
  "*delivers mysterious gift*". A **gift** lies on the ground (graphics GIFT_GRAPHICS, labelled "mysterious gift")
  with a countdown 10..1 over it, a second a number; double-clicked it gave "The gift is a trap!" 4 times of 4
  (16-56 damage, once a bleed). Others took the gifts we didn't within 3 s.
"""
from __future__ import annotations

import re
import time

import combat

FACET = 0
NORMAL_BOX = (6616, 64, 6976, 360)             # x0, y0, x1, y1 (exclusive): the west island with its water
HARD_OFFSET = (704, 436)
INSTANCES = (("normal", (0, 0)), ("hard", HARD_OFFSET))
SESSION_S = 889.0                              # the start line to the end line (20261219_115610)
LEAVE_GRACE_S = 10.0                           # out of both copies this long, or this long past the end: over

TICKET = re.compile(r"\bwinterlands (?:\d{4} )?ticket\b", re.IGNORECASE)
TICKET_GRAPHIC = 0xB0CB
SCORE = re.compile(r"^You increase your \[EventScore by ([\d,]+)\. Current score is ([\d,]+)")
# a gift's score ("The gift contains event score!", "... a large amount of event score!"): the next SCORE line within
# GIFT_SCORE_S is the gift's, not a paid kill (the session's "paid kills" counted them: #19, #26, #33)
GIFT_SCORE = re.compile(r"^The gift contains .*event score!")
GIFT_SCORE_S = 3.0
START = "*You now have 15 minutes in this realm*"
LEFT = re.compile(r"^You now have (\d+) minutes left remaining in this realm\.")
END = "Your body can no longer sustain itself within the Winterlands."
EJECTED_TO = (1607, 1532)
CONDUCTOR = {"name": "train conductor", "serial": 0x8931, "pos": (1610, 1528), "gump_id": 0xD5F60D8C,
             "enter_button": 3, "instance_button": {"normal": 1, "hard": 2}}
TOWNS = {"prevalia": {"rune": "Prev Bank", "landing": (1606, 1524)},              # Logan's own rune tome
         "corpse creek": {"library": "dtf", "rune": "8. Corpse Creek Bank", "landing": (874, 711)}}
GIFT = re.compile(r"\bmysterious gift\b", re.IGNORECASE)
GIFT_GRAPHICS = frozenset((0x46A2, 0x46A7, 0x232A))
GIFT_TRAP = "The gift is a trap!"
# Kinds whose kill pays no event score (no score line after it, capture 20261219_115610, ctl know get 17379; the
# simulator scenario's score table): the broods of a slush, a wintergrip and a mirror ice. Not a target unless on us
# (HuntLoop.pick_target), nor met on its way to us (tamer.Team.free_threats)
NO_SCORE = frozenset(("slush water", "gripping tentacle", "transfixed copy"))
# Each brood's maker: the broods die with it (capture 20261219_115610: every gripping tentacle died in the packet its
# wintergrip died in), so 'All Kill' at a brood goes at its maker instead (tamer.Team.all_kill; user 2026-12-20: "don't
# target the tentacles, only the wintergrip; once it dies so do the tentacles")
BROOD_MAKER = {"gripping tentacle": "wintergrip", "slush water": "slush", "transfixed copy": "mirror ice"}
# A gift this close is worth the walk: at full hits the whole view's near half (user 2026-12-20: "He's also ignoring
# gifts on the ground when at full health"; 8 until then, and the patrol walked past them: HuntLoop.patrol_stop now stops)
GIFT_R = 14
GIFT_FIGHT_R = 8      # ... and with a fight on (the reach until 2026-12-20)
# A trap's hit (12-56) can come with a bleed: 18 every 3 s for 4+ ticks (the runner's session 2026-12-19
# 14:35:31-43), 176 over 8 in the user's Hard run. Logan has 100 hits: the runner opened a second gift 7 s after a
# first one's bleed, at 82 hits with the potion on its cooldown, and died (docs/NOTES.md "Winterlands"). A gift is
# opened only at full hits (user 2026-12-19: "just don't open one when we're under 100 hp"), and not while a bleed or
# poison is on us (a potion to full mid-bleed was the death's lead-up: the next tick takes 18).
GIFT_MIN_FRAC = 1.0
DOT_ICONS = frozenset((21,))                   # buff 21 'Damage Every 3 Seconds' (a bleed; damage_review.DOT_ICONS)
SYSTEM = (None, 0, 0xFFFFFFFF)                 # the system's speech serials (agent_link.SYSTEM_SERIALS)
ISLAND_BOX = (6616, 64, 6975, 323)             # the land (inclusive, --crawl-box): NORMAL_BOX less the open water south


def crawl_box(instance: str) -> tuple:
    """The --crawl-box (x0, y0, x1, y1 inclusive) of `instance` ("normal" or "hard")."""
    dx, dy = dict(INSTANCES)[instance]
    x0, y0, x1, y1 = ISLAND_BOX
    return x0 + dx, y0 + dy, x1 + dx, y1 + dy


def gift_unsafe(world: dict, me: int) -> str | None:
    """Why opening a gift now could kill us (GIFT_MIN_FRAC, DOT_ICONS, poison), else None."""
    s = world["self"]
    hits, top = s.get("hits"), s.get("hits_max")
    if not hits or not top or hits < GIFT_MIN_FRAC * top:
        return f"hits {hits}/{top}"
    if s.get("poisoned"):
        return "poisoned"
    # a buff past its end is stale (the server sends no removal for one that runs out: live 2026-12-20 14:27:30 a bleed
    # ended 7 min before still on Logan, and he stood on a gift at 100/100 without opening it; user: "not opening gifts
    # even when he's standing right on top of them")
    buffs = (world.get("buffs") or {}).get(f"0x{me:08X}") or {}
    now = time.time()
    if any(int(k) in DOT_ICONS and (b.get("ends_t") is None or b["ends_t"] > now) for k, b in buffs.items()):
        return "bleeding"
    return None


def gifts(world: dict, pos, tried=(), radius: int = GIFT_R) -> list:
    """[(dist, serial key, item)] of the mysterious gifts on the ground within `radius` of `pos` (x, y) inside an
    instance, nearest first, `tried` (serial keys) left out: by graphic or by label."""
    labels = world.get("labels") or {}
    out = []
    for k, it in world["items"].items():
        if k in tried or it.get("container") is not None or it.get("x") is None or to_frame(it["x"], it["y"]) is None:
            continue
        if it.get("graphic") not in GIFT_GRAPHICS and not GIFT.search(labels.get(k) or it.get("name") or ""):
            continue
        d = max(abs(it["x"] - pos[0]), abs(it["y"] - pos[1]))
        if d <= radius:
            out.append((d, k, it))
    return sorted(out, key=lambda g: g[0])


HEALER_FRAME = (6789, 142)   # the wandering healer (Kineta in Normal, Baxter at the same tile in Hard), never moved (n=188 s)
# Out of the station first (user 2026-12-19): where the user's own sessions ran off the platform (6806, 124-134) in
# their first 45 s, west (Normal 13:56) and south (Hard 13:19), both tiles he stood on (capture 20261219_115610)
OPEN_SPOTS = ((6764, 144), (6786, 200))
# The station: the platform we land on (6806, 134) and the track north of it, inclusive (user 2026-12-19 17:32: "he's
# going back into the train area for no reason... there are no mobs in there, it should not patrol in there"; the
# runner's waypoints there that minute: (6791, 120), (6800, 124), (6787, 109), (6806, 119), (6807, 130), (6806, 141),
# (6806, 106)). The wandering healer (HEALER_FRAME) stands just south of it.
STATION_BOX = (6783, 95, 6812, 141)


# Santa's workshop, the compound in the island's south-west (user 2026-12-19: "a target rich environment in the southwest
# part of the Winterlands area, a Santa's workshop themed compound"): where the user's Normal run met its workers,
# overseers, enforcers, kobold engineers and mechanical minions, 14:34-14:42 and 17:36-17:38 (the simulator scenario's
# spawns, capture 20261219_115610: 26 of its 134 within (6650-6730, 218-268), x 6686-6730 y 213-253 for the workshop's
# own kinds), the walled yard west of it included
WORKSHOP_BOX = (6648, 208, 6745, 266)


# The band south of the workshop to the south tip: with the workshop the island's best pay a minute (harness/
# winterlands_efficiency.py over 20 Normal sessions: 18-20 s a 1,000 points where Logan stood, against 27-31 round the
# station, where the runner spent ~70 of 295 min between workshop visits; docs/NOTES.md "Winterlands: seconds per
# point"; user 2026-12-20: yes to a second camp there)
SOUTH_BOX = (6680, 240, 6799, 319)
# What pays least a second of fighting (the same analysis: tree spirit 24.6 s a 1,000 points, 583 a kill; miscreant 23.5,
# 366 a kill; the mean 17.9): never pulled while anything else is in reach, still fought when on us or the pets
# (HuntLoop.pick_target; user 2026-12-20: "I feel like fighting tree spirits is a trap")
LOW_PAY = frozenset(("tree spirit", "winterlands miscreant"))


def frame_box(box: tuple, instance: str) -> tuple:
    """A frame box (x0, y0, x1, y1, inclusive, the Normal copy's coordinates) in `instance`."""
    return (*in_instance(box[:2], instance), *in_instance(box[2:], instance))


def workshop_box(instance: str) -> tuple:
    """Santa's workshop's box (x0, y0, x1, y1, inclusive: a --crawl-prefer box) in `instance`."""
    x0, y0 = in_instance(WORKSHOP_BOX[:2], instance)
    x1, y1 = in_instance(WORKSHOP_BOX[2:], instance)
    return x0, y0, x1, y1


def in_station(frame_xy) -> bool:
    """A frame tile (to_frame's x, y) on the station (STATION_BOX)."""
    return STATION_BOX[0] <= frame_xy[0] <= STATION_BOX[2] and STATION_BOX[1] <= frame_xy[1] <= STATION_BOX[3]


def station_box(instance: str) -> tuple:
    """The station's box (x0, y0, x1, y1, inclusive: a --crawl-avoid box) in `instance`."""
    x0, y0 = in_instance(STATION_BOX[:2], instance)
    x1, y1 = in_instance(STATION_BOX[2:], instance)
    return x0, y0, x1, y1


def in_instance(frame_xy, instance: str) -> tuple:
    """A frame tile (the Normal copy's coordinates) in `instance` ("normal" or "hard")."""
    dx, dy = dict(INSTANCES)[instance]
    return frame_xy[0] + dx, frame_xy[1] + dy


def healer_at(instance: str) -> tuple:
    """The wandering healer's tile in `instance` ("normal" or "hard")."""
    return in_instance(HEALER_FRAME, instance)


REINDEER = re.compile(r"\breindeer mount\b", re.IGNORECASE)
REINDEER_BODY = 0x512
# A reindeer mount this close is walked to and ridden. 6 until 2026-12-20 (one left alone was gone 3-6 s after its
# outrider died, n=1), but they stand: 0x000EBE71 in view from 23:29:07 to 00:24:46 (capture 20261219_230549; user
# 2026-12-20: "There are reindeer mounts just standing there Logan could have taken and ridden")
REINDEER_R = 14
REINDEER_TRIES = 3    # double-clicks on one (HuntLoop.ride_reindeer): "That is too far away." once from a tile beside it


def reindeers(world: dict, pos, tried=(), radius: int = REINDEER_R) -> list:
    """[(dist, serial key, mobile)] of the reindeer mounts a boreal outrider left (by label or body) within `radius` of
    `pos` (x, y), nearest first, `tried` (serial keys) left out (`ctl know get 17367`)."""
    labels = world.get("labels") or {}
    out = []
    for k, m in world["mobiles"].items():
        if k in tried or m.get("x") is None:
            continue
        if m.get("graphic") != REINDEER_BODY and not REINDEER.search(labels.get(k) or m.get("name") or ""):
            continue
        d = max(abs(m["x"] - pos[0]), abs(m["y"] - pos[1]))
        if d <= radius:
            out.append((d, k, m))
    return sorted(out, key=lambda r: r[0])


def to_frame(x, y, facet=FACET):
    """(instance name, frame x, frame y) of a tile inside an instance (the Normal copy's coordinates), else None."""
    if x is None or y is None or facet != FACET:
        return None
    x0, y0, x1, y1 = NORMAL_BOX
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


def _num(s: str) -> int:
    return int(s.replace(",", ""))


class WinterLog:
    """One character's Winterlands sessions from the server's lines and its position (module docstring): feed() each
    look, status() for the runner and the viz."""

    def __init__(self):
        self.session: dict | None = None    # {instance, start, ends, out_t, gained, paid}: paid = score lines
        self.score: int | None = None       # the latest "Current score is M"
        self.ended: float | None = None     # when the last session ended
        self.gift_t = -1e9                  # when "The gift contains ... event score!" came (GIFT_SCORE)

    def _open(self, now: float, where) -> dict:
        self.session = {"instance": where[0] if where else None, "start": now, "ends": now + SESSION_S,
                        "out_t": None, "gained": 0, "paid": 0}
        return self.session

    def _close(self, now: float) -> None:
        self.session, self.ended = None, now

    def feed(self, events, now: float, pos, me: int | None = None) -> None:
        """`pos`: our (x, y[, facet]) or None; `events`: the link's new events; `me`: our serial (the lines count only
        from the system or over our own head), None for any speaker."""
        where = to_frame(pos[0], pos[1], pos[2] if len(pos) > 2 else FACET) if pos else None
        for e in events:
            if e.get("ev") != "speech_heard":
                continue
            who = e.get("serial")
            who = int(who, 16) if isinstance(who, str) else who
            if me is not None and who not in (*SYSTEM, me):
                continue
            text = e.get("text") or ""
            if text == START:
                self._open(now, where)
            elif text == END:
                self._close(now)
            elif (m := LEFT.match(text)) and self.session is not None:
                self.session["ends"] = now + 60 * int(m.group(1)) + 1
            elif GIFT_SCORE.search(text):
                self.gift_t = now           # the next score line is the gift's, not a kill's
            elif m := SCORE.match(text):
                self.score = _num(m.group(2))
                if self.session is not None:
                    self.session["gained"] += _num(m.group(1))
                    if now - self.gift_t > GIFT_SCORE_S:
                        self.session["paid"] += 1
                    self.gift_t = -1e9
        s = self.session
        if s is None:
            # inside without the start line (missed it): open by position, not in the moment after an end line,
            # while the ejection's teleport is still on its way
            if where is not None and (self.ended is None or now - self.ended >= LEAVE_GRACE_S):
                self._open(now, where)
            return
        if where is not None:
            s["instance"] = s["instance"] or where[0]
            s["out_t"] = None
        elif s["out_t"] is None:
            s["out_t"] = now
        if now > s["ends"] + LEAVE_GRACE_S or (s["out_t"] is not None and now - s["out_t"] >= LEAVE_GRACE_S):
            self._close(now)

    def status(self, now: float) -> dict | None:
        """The session now ({instance, left_s, elapsed_s, gained, paid, score}), or None outside one."""
        s = self.session
        if s is None:
            return None
        return {"instance": s["instance"], "left_s": round(max(0.0, s["ends"] - now), 1), "gained": s["gained"],
                "paid": s["paid"], "score": self.score, "elapsed_s": round(now - s["start"], 1)}
