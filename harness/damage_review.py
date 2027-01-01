"""The damage review: every number on Logan in a dungeon, what was on screen before it, and whether he could have not
been there (docs/HUNT_LOOP.md "The damage review"; user 2026-12-15: "The runner lets Logan stand in many AOE mechanics
and take damage unnecessarily ... I need a repeatable automated strategy for the coding agents to find issues like a
human would who's looking at the game").

    python harness/damage_review.py --task hunt-20261215-113523-b1c8 [--logs LOGS] [--detail 5] [--json OUT]
    python harness/damage_review.py --window 2026-12-15T11:35/2026-12-15T11:45 [--tag TAG ...]

Each capture of the window is replayed through `WorldRuntime`. Every "-N" over Logan while he stands in a dungeon is
one incident, with what a player watching would have seen in the seconds before: the emotes of the monsters round him,
the art put down on the tiles by him, the effects on his tile, the server's line to him at that instant, the monsters
swinging and shooting, and how long he had stood on the tile. `classify` gives each incident a signature:

- **DoT tick** first: a number a damage-over-time buff on him ticked with (`DOT_ICONS`: buff 21 'Damage Every 3
  Seconds'; the update dropping a timer within AT_ONCE_S of it) is that DoT's, named by what put the stack on 0.5 s
  before its timers came (a scenario special's `bleed` line first, the blood trap's pulse 0x5683 on him or its art
  0x7C69 hue 2227 by him only in Time Dungeon (Tidal Tomb's drowned buccaneer's hook sends 0x5683 too), the spike
  trap's line, a number on him up to 1 s before): "blood trap: bleed tick", whatever cue or
  animation came near it (live 2026-12-18 21:33: four such ticks read as an earth elemental's); the last tick, which no
  update comes with, by its timer's end on the server's clock (`DOT_DUE_MS`);
- **gift**: a mysterious gift's trap (the Winterlands), its line over him with the number; with no such line but the trap's
  own art or bleed line (`GIFT_TRAP_ART`), another player's beside him;
- **charge**: the numbers a `shock` special's period apart from its emote over him (the mechanical minion's);
- **mark**: the scenario's `hit_marks`: the art the server puts on or by his tile with a monster's strike, its spell's
  effect on him, before any cue (the winter storm's strikes were read as the worker's '*readies gifts*' beside it), its
  cue the animation it is cast with (`action`, `lead_s`); after the cues the spells only an effect flown to his tile
  (`tell`, a special's `telegraph_effect`) or that animation names (`alone`);
- **cue**: a monster's emote ("*begins rain of death*") the number follows: by the scenario's `specials` delay where it
  knows the text; else a monster's animation the scenario's `specials` name (`action`) its delay before (each `repeat`
  `repeat_s` later too), from within its reach (the boiler's cast, action 4, 1.31 s; the burning ash tree's volley,
  action 23); else the latest emote 0.3-6 s before;
- **line**: the server's line to Logan at the number's instant: the special's whose text it is (its debuff's, root's,
  bleed's), whoever is nearer; else the line itself ("An explosion knocks you off your feet!");
- **ground**: tinted art put down on three or more tiles within 2 of his 0.5 s or more before, or an effect on his
  tile at the instant;
- **tick**: one of three or more numbers a steady period apart (a bleed, a blight); it takes the signature of the cue,
  line or ground incident it follows; a disease's ticks (the server's "*looks violently ill*" over him a period before
  the first) take that of the hit that gave it (a number up to 1 s before), else of the emote before it (a cue), else
  its line; so do a bleed's whose line the scenario's `specials` have (its `bleed` `text`, the server's line to him a
  period before the first: the barbed prowler's swarm, no number of its own), its cue then the special's animation its
  delay before that line; the effect each tick shows on him only when none of these is there;
- **melee** / **shot**: a monster within 2 swinging, or one's bolt or spell at him, with none of the above; else the
  monster that last animated within 2.5 s before, from up to 12 off (`cast (by its animation)`), else from up to 18;
- **unknown** (its `sig` "unknown"): none of these.

Another player is "a player" in every signature and timeline; no name but the user's characters' is written.

`summarize` ranks the signatures by damage and flags what a fix starts from: `telegraphed` (the cue came 1 s or more
before: time to step out), `stood` (he was on the tile from the cue to the landing), `new` (the scenario's `specials`
have nothing with that text, its own or its kind's emote (`KIND_TEXT`: a `charge` says '*charges*'), or nothing for
that monster), `beyond` (it hit him farther from the monster than the
`radius` the scenario and the runner's area rule believe). The table is where to look; the dumps under it (`--detail`)
are what to read: the timeline of the worst incident of each signature, with the runner's own log lines when `--task`
names the run. Telegraphed damage is the avoidable kind: its sum an hour is the figure a fix must move.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import itertools
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from aggro import STATE_EMOTES  # noqa: E402  the server's emotes for a monster's state: never a cue
from winterlands import GIFT_BLEED, GIFT_GRAPHICS, GIFT_TRAP, GIFT_TRAP_ART  # noqa: E402

LOOK_S = 8.0            # what was on screen this long before a number
CUE_S = 6.0             # an emote this long before may be the number's cue
CUE_MIN_S = 0.3         # ...and not one nearer than this (the next cast's, with a tick)
CUE_R = 14              # ...from a monster within this of Logan
KNOWN_EARLY_S, KNOWN_LATE_S = 0.4, 0.5   # a known special's number: its delay_s - 0.4 .. + 0.5 after the emote
GROUND_R = 2            # tinted art put down within this of his tile
GROUND_MIN = 3          # ...on this many tiles
GROUND_LEAD_S = 0.5     # ...this long before
AT_ONCE_S = 0.12        # a line or an effect this close to the number is the number's
MARK_FX_S = 0.7         # an effect on him this long before the number is its own spell's (hit_marks: the wintergrip's 0.5 s)
MELEE_R, MELEE_S = 2, 1.0
SHOT_S = 2.5            # a bolt or spell at him, or a monster's cast animation within CAST_R, this long before
CAST_R = 12
ACT_R = 18              # ...and any animation from this far, for a special the scenario names by its action
TELEGRAPH_S = 1.0       # a cue this long before the number left time to step out (a tile each 0.2 s at a run)
TICK_GAP_S = (1.5, 10.0)
TICK_TOL_S = 0.4
TICK_MIN = 3
DISEASED = ("*looks violently ill*",)   # the server's emote over Logan when a disease takes him: its ticks' start
HIT_S = 1.0             # a number this long before a disease's start is the hit that gave it
# A damage-over-time buff on Logan (the server's 0xFF sub 8): each timer one tick of its value, a stack's five 3 s apart;
# the update that drops a timer comes with the number (live 2026-12-18 21:33, capture 20261218_190918: buff 21 'Damage
# Every 3 Seconds', 5 x 40 from a blood trap's pulse, the update 0.01-0.03 s after each -40). Icon -> what it is.
DOT_ICONS = {21: "bleed"}
DOT_TEXT = "Damage Every"   # ...or any buff whose description begins so
DOT_END_TOL_MS = 50     # one timer's end as two updates give it (they differ by a millisecond)
DOT_SRC_S = 0.5         # what came this long before a stack went on put it on
# what puts a bleed on him with no monster: the effect on him or the art put down 1 off as the stack goes on, the line
# (what, the scenario it is there in): elsewhere the same effect is a monster's (Tidal Tomb's drowned buccaneer's hook
# and giant combustive zoa send 0x5683 too, live 2026-12-19 15:09:55-15:10:05, hunt-20261219-144506-d5fc)
DOT_FX = {0x5683: ("blood trap", "time")}     # the blood trap's pulse (docs/NOTES.md "dead to a blood trap")
DOT_ART = {(0x7C69, 2227): ("blood trap", "time")}  # ...and its mark one tile south-east of each it hits
DOT_LINES = {"You trigger a spike trap!": "spike trap"}
# A zoa's spell on Logan with no source on the wire (docs/SIM.md "Tidal Tomb: the serpent strikes one tile, the giant
# zoas' four spells (nightly 2026-12-24)", 14 captures): a fire column 0x3709 on him in its family's hue, the number 0.5 s
# later (687 of 822; 0.1-0.6 s), an explosion 0x36BD in the hue with it (411 of 414), a lightning bolt (effect type 1)
# 0.2-0.3 s before it (525 of 577), an awake zoa's within LIGHTNING_R. Live 2026-12-22 14:38:57.90 to 2026-12-23
# 16:08:19.65 five columns of a giant astral zoa ~20 off, -40 to -42 as he walked out at level 3's west arrival, read
# "unknown" (nothing within CUE_R of him); others read a greater voidfin's 8-9 off (2026-12-20 12:21:09.96)
SPELL_FX = {0x3709: (0.05, 0.7), 0x36BD: (0.0, 0.15)}   # graphic -> its number this long after
EXPLOSION = 0x36BD      # ...in hue 0 on Logan with a player who may attack him in view: that player's (live 2026-12-25
#                         15:19:16.23, .18.53, hunt-20261225-151014-e2c3: 0x36BD hue 0 and -28 twice, read as a bedrock's swing)
SPELL_HUES = {1593: "astral zoa", 1590: "combustive zoa", 1917: "toxic zoa"}
LIGHTNING_S = (0.1, 0.4)
LIGHTNING_R = 16
LIGHTNING_GONE_S = 5.0  # ...or one's that left the view this long before (live 2026-12-25 16:26:02.80, hunt-20261225-160834-
#                         3511: a giant astral zoa cast at 16:26:01.57, 17 off, out of view 22 off 0.1 s later; -39)
HOSTILE = (3, 4, 5, 6)  # notorieties of what may hurt him
SYSTEM = (0, 0xFFFFFFFF)   # the serials the server's own lines to us come from
WAR_FLAG = 0x40
PLAYER_FLAG = 0x20      # a player's mobile (threats.FLAG_PLAYER_HINT)
PLAYER = "a player"     # what every table and timeline calls another player: no name but the user's characters' is written
PLAYER_LINE = re.compile(r"\b(player) (?!0x)(.+?)( \(| in view| at \d)")   # a name in the runner's leave lines
OUR_PET = 2             # our pets: the mobiles with `pet` set and this notoriety
NO_MARK = GIFT_GRAPHICS | {0x2006}   # hued items on the ground that are no mechanic's art: a gift, a corpse
# A DoT's timer runs out with its number: the number, then up to 20 ms later the update that drops the timer; the last
# timer's number comes with none (live 2026-12-25: 13:05:19.76, 15:11:28.46, 17:21:57.68, 20:25:57.13, the fifth ticks of a
# gift trap's, a razorfin's, an enforcer's and an outrider's bleed, 25-100 ms after the timer's end, read as whatever was in
# view), and the stale timer was then taken for the next stack's first hit (17:26:08.85, 266 s later)
DOT_DUE_MS = (-200, 1000)       # a number this long after a timer's end, on the server's clock, may be its tick
DOT_DUE_N = (0.4, 1.1)          # ...of this share of the timer's value (his resistances, his song: 8-10 of 12, 9 of 14)
UNDER_S = 8.0           # a monster gone (0x1D) and up again within this: its dive's cue is the going under
SHOCK_TOL_S = 0.15      # a charge's tick by its period from the emote over him
# the emote the simulator gives a special of these kinds with no `text` of its own (sim/world.py `_specials`)
KIND_TEXT = {"charge": "*charges*", "transfix": "*attempts to transfix*", "wail": "*wails*"}
# a monster's arrival, never a number's cue: the nest crab's brood coming up (live 2026-12-19 21:20:54.37, a pincer
# crab's '*emerges*' 2 off 1.49 s before the nest crab's dig hit; hunt-20261219-211737-e1ca)
ARRIVALS = ("*emerges*",)
# the server's lines about what Logan himself did: never a mechanic's. Among them his vet supplies' resurrection and the
# free cure potion (run review hunt-20261219-182310-3522: "You are able to resurrect your follower." took the 43 of a
# scorch landing at the same moment, and "You receive a free cure potion consumption ..." a poison tick's 5)
OWN_LINES = ("You drink", "You begin using", "You finish using", "You play", "What do you wish", "You decide against",
             "You or your nearby", "You must wait", "You are no longer", "You have been healed", "Your ", "You feel",
             "You put", "You cannot", "You can't", "You see", "Target", "That is too far", "You fail", "You estimate",
             "You attempt", "You successfully", "You are able to resurrect", "You receive a free", "You may not loot", "[")


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n


def creature(name) -> bool:
    """A monster's name, not a player's: it begins lowercase ("an ossuarian deathbringer", and "frozen dead" or
    "winter tendrils" with no article); a player's begins with a capital."""
    return (name or "")[:1].islower()


def hms(t):
    return datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-4]


def scan(base: str, since: float, until: float) -> tuple[list[dict], dict]:
    """The incidents of one capture in [since, until) and the seconds Logan stood alive in each (scenario, level)."""
    import dungeon_day
    from replay import ReplayRuntime, iter_packets
    from world.parsers import parse_packet
    from world.runtime import S2C
    now = [0.0]
    rt = ReplayRuntime(clock=lambda: now[0])
    st = rt.state
    seen = collections.deque(maxlen=6000)       # (t, kind, text, pos, extra): what was on screen
    trail = collections.deque(maxlen=400)       # (t, tile): where Logan stood
    incidents, seconds = [], collections.Counter()
    nxt = since
    said = (0.0, "")                            # the server's last line to us, his own acts' too
    dot = {}                                    # DoT icon -> Logan's timers [(end ms, value)] as last sent
    dot_text = {}                               # DoT icon -> its description ('Damage Every 3 Seconds')
    dot_src = []                                # [(end ms, the stack's source)]: the stack each timer came with
    dot_wait = [None]                           # a tick (a timer gone) its number has not come with yet: (t, tick)
    names = {}                                  # serial -> the last name it had: a mobile resent with none (the nest
    #                                             crab up from its dig, a brood crab just emerged) keeps its type
    own = set()                                 # the names of Logan and his pets: a mirror ice's copies bear them
    under = {}                                  # serial -> when the server took it off the map (a voidfin's dive)

    gift_t = -1e9                               # a mysterious gift's trap line over him whose number has not come yet

    def hostile(m):
        return m is not None and m.x is not None and not m.pet and m.notoriety in HOSTILE

    def name_of(s, m):
        if m is not None and m.name:
            names[s] = m.name
        return names.get(s, "")

    def is_player(m, name):
        if name and not creature(name):
            own.update(o.name for o in (me, *st.mobiles.values()) if o.name and (o is me or o.pet and o.notoriety == OUR_PET))
            return name not in own
        return bool((m.flags or 0) & PLAYER_FLAG)

    def kind_of(s, m):
        """What the review calls mobile `s`: its type; another player PLAYER; one with no name yet a mark its later name
        replaces (_late_names)."""
        name = name_of(s, m)
        return PLAYER if is_player(m, name) else key(name) or f"#{s:08X}"

    def due(n, t):
        """The tick of a DoT whose last timer runs out at this number (no update comes with it), or None. Its stack ends."""
        sync = st.server_time
        if sync is None or sync.get("t") is None:
            return None
        server_now = sync["ms"] + (t - sync["t"]) * 1000
        for icon, timers in dot.items():
            if not timers:
                continue
            end, value = max(timers)
            if DOT_DUE_MS[0] <= server_now - end <= DOT_DUE_MS[1] and DOT_DUE_N[0] * value <= n <= DOT_DUE_N[1] * value + 1:
                dot[icon] = []
                return _dot_tick(icon, value, end)
        return None

    def _dot_tick(icon, value, end):
        src = next((s for e2, s in dot_src if abs(e2 - end) <= DOT_END_TOL_MS), {})
        return {"icon": icon, "what": DOT_ICONS.get(icon, "damage over time"), "text": dot_text.get(icon, ""),
                "value": value, "src": src}

    def on_dot(t, e, watching):
        """A DoT buff's update or removal on Logan: a timer gone is a tick (its number's, AT_ONCE_S either side), a
        timer new a stack and what put it on (DOT_SRC_S before: the trap's effect or art, the line, a number)."""
        icon = e.get("icon_id", e.get("buff_id"))
        prev = dot.get(icon)
        sync = st.server_time
        if prev and sync is not None and sync.get("t") is not None:
            # a timer dropped before its end is no tick (the buff gone with him: his death), nor one long run out
            server_now = sync["ms"] + (t - sync["t"]) * 1000
            ran_out = [p for p in prev if DOT_DUE_MS[0] <= server_now - p[0] <= DOT_DUE_MS[1]]
        else:
            ran_out = prev or [] if e["ev"] == "buff_update" else []
        if e["ev"] == "buff_remove":
            if prev is None:
                return
            dot.pop(icon)
            timers = []
        else:
            b = st.buffs.get(me.serial, {}).get(icon) or {}
            if icon not in DOT_ICONS and not (b.get("description") or "").startswith(DOT_TEXT):
                return
            timers = [(tm["end"], tm["value"]) for tm in b.get("timers") or ()]
            dot[icon], dot_text[icon] = timers, b.get("description") or ""

        def among(x, xs):
            return any(abs(x[0] - y[0]) <= DOT_END_TOL_MS for y in xs)
        gone = sorted(p for p in ran_out if not among(p, timers))
        if gone and watching:
            tick = _dot_tick(icon, gone[0][1], gone[0][0])
            got = next((i for i in reversed(incidents[-3:]) if 0 <= t - i["t"] <= AT_ONCE_S and "dot" not in i), None)
            if got is not None:
                _dot_on(got, tick)
            else:
                dot_wait[0] = (t, tick)
        new = [n for n in timers if not among(n, prev or [])]
        if new:
            src = _dot_source(t, (me.x, me.y), seen, incidents) if watching else {}
            dot_src.extend((n[0], src) for n in new)

    for t, d, _src, p in iter_packets(base, until):
        now[0] = t
        rt.feed_packet(d, p)
        me = st.self
        if t < since - LOOK_S or me.x is None:
            for e in rt.drain_events():              # the stacks already on him as the window opens: no source
                if e["ev"] in ("buff_update", "buff_remove") and e["serial"] == me.serial:
                    on_dot(t, e, False)
            continue
        at = (me.x, me.y)
        if not trail or trail[-1][1] != at:
            trail.append((t, at))
        place = dungeon_day.place_of(me.x, me.y, me.map)
        if t >= nxt:
            nxt = t + 1.0
            if place is not None and (me.hits or 0) > 0:
                seconds[(place[0] or place[1], place[2] or "-")] += 1
        if d == S2C and p and p[0] == 0xC0:
            f = parse_packet(S2C, p)
            src = st.mobiles.get(f["source"])
            if f["type"] == 2:
                seen.append((t, "fx", None, (f["x"], f["y"]), (f["graphic"], f["hue"])))
            elif f["target"] == me.serial and hostile(src):
                seen.append((t, "shot", kind_of(f["source"], src), (src.x, src.y), (f["graphic"], f["hue"])))
            elif f["target"] == me.serial:           # an effect on him no monster sent: a trap's pulse (DOT_FX)
                seen.append((t, "fx_me", None, at, (f["graphic"], f["hue"])))
                bolt = f["type"] == 1
                if bolt or f["graphic"] in SPELL_FX and f["hue"] in SPELL_HUES:    # ...a zoa's spell: its nearest in view
                    tail = "zoa" if bolt else SPELL_HUES[f["hue"]]
                    near = min(((cheb((o.x, o.y), at), k) for s, o in st.mobiles.items() if hostile(o)
                                and (k := kind_of(s, o)).endswith(tail)
                                and (not bolt or (o.flags or 0) & WAR_FLAG and cheb((o.x, o.y), at) <= LIGHTNING_R)),
                               default=None)
                    if near is None and bolt:                # ...or one just out of view
                        near = min(((cheb((g["x"], g["y"]), at), key(g["name"])) for g in st.last_seen.values()
                                    if g.get("why") == "range" and g.get("x") is not None and g.get("t") is not None
                                    and t - g["t"] <= LIGHTNING_GONE_S and key(g.get("name")).endswith(tail)), default=None)
                    if near or not bolt:
                        seen.append((t, "spell", near[1] if near else tail, None,
                                     (near and near[0], LIGHTNING_S if bolt else SPELL_FX[f["graphic"]], "spell")))
                elif f["graphic"] == EXPLOSION and f["hue"] == 0:   # ...a player's explosion: the nearest who may attack him
                    near = min((cheb((o.x, o.y), at) for s, o in st.mobiles.items()
                                if hostile(o) and is_player(o, name_of(s, o))), default=None)
                    if near is not None:
                        seen.append((t, "spell", PLAYER, None, (near, SPELL_FX[EXPLOSION], "explosion")))
            elif f["source"] == 0 and f["target"] == 0 and f["type"] == 0:
                seen.append((t, "fx_to", None, (f["tx"], f["ty"]), (f["graphic"], f["hue"])))
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "damage":
                amt = int(e.get("amount") or 0)
                if amt <= 0:
                    continue
                if e["serial"] == me.serial:
                    if since <= t and place is not None:
                        incidents.append(_incident(t, amt, me, st, place, seen, trail, hostile, kind_of))
                        if t - gift_t <= AT_ONCE_S:
                            incidents[-1]["gift"], gift_t = True, -1e9
                        if dot_wait[0] is not None and t - dot_wait[0][0] <= AT_ONCE_S:
                            _dot_on(incidents[-1], dot_wait[0][1])
                        elif (tick := due(amt, t)) is not None:
                            _dot_on(incidents[-1], tick)
                        dot_wait[0] = None
                else:
                    m = st.mobiles.get(e["serial"])
                    if m is not None and m.pet and m.x is not None:
                        seen.append((t, "pet_hit", f"-{amt}", (m.x, m.y), (e["serial"], m.name or "a pet")))
            elif ev == "speech_heard":
                text = e["text"] or ""
                m = st.mobiles.get(e["serial"])
                if m is not None and e.get("name") and not m.name:   # its speech names it ('*emerges*')
                    names[e["serial"]] = e["name"]
                number = text.startswith("-") and text[1:].isdigit()
                if e["serial"] == me.serial and text == GIFT_TRAP:   # its number comes with it, either side
                    got = next((i for i in reversed(incidents[-3:]) if 0 <= t - i["t"] <= AT_ONCE_S
                                and "dot" not in i and "gift" not in i), None)
                    if got is not None:
                        got["gift"] = True
                    else:
                        gift_t = t
                if e["serial"] == me.serial and number:
                    if since <= t and place is not None:
                        incidents.append(_incident(t, int(text[1:]), me, st, place, seen, trail, hostile, kind_of))
                        if t - gift_t <= AT_ONCE_S:
                            incidents[-1]["gift"], gift_t = True, -1e9
                        if dot_wait[0] is not None and t - dot_wait[0][0] <= AT_ONCE_S:
                            _dot_on(incidents[-1], dot_wait[0][1])
                        elif (tick := due(int(text[1:]), t)) is not None:
                            _dot_on(incidents[-1], tick)
                        dot_wait[0] = None
                elif number and m is not None and m.pet and m.x is not None:   # a pet's: whose feed it is (_incident)
                    seen.append((t, "pet_hit", text, (m.x, m.y), (e["serial"], m.name or "a pet")))
                elif number:
                    pass
                elif e["serial"] == me.serial and text in DISEASED:   # a disease's start: the emote before it, its line
                    recent = itertools.takewhile(lambda r: t - r[0] <= CUE_S, reversed(seen))
                    got = next((r for r in recent if r[1] == "emote" and CUE_MIN_S <= t - r[0]
                                and cheb(r[3], at) <= CUE_R), None)
                    cue = None
                    if got is not None:                  # the monster's distance as it lands, as a number's cue's
                        o = st.mobiles.get(got[4][0])
                        cue = {"lead": round(t - got[0], 2), "kind": got[4][1], "text": got[2],
                               "dist": cheb((o.x, o.y) if o is not None and o.x is not None else got[3], at)}
                    seen.append((t, "ill", text, None, {"line": said[1] if t - said[0] <= AT_ONCE_S else None,
                                                        "cue": cue}))
                elif e["serial"] == me.serial and text.startswith("*") and text.endswith("*"):
                    seen.append((t, "over_me", text, at, None))
                elif hostile(m) and creature(name_of(e["serial"], m)) and text.startswith("*") and text.endswith("*") \
                        and text not in STATE_EMOTES and not any(c.isdigit() for c in text):
                    # (one with a digit is a timer of our songs, '*discord 48s*': live 2026-12-25 12:41:43, a wintergrip's -23)
                    seen.append((t, "emote", text, (m.x, m.y), (e["serial"], key(names[e["serial"]]))))
                elif e["serial"] in SYSTEM and text:
                    said = (t, text)                     # a disease's line may read as his own ("Your body begins")
                    if not text.startswith(OWN_LINES):
                        seen.append((t, "line", text, None, None))
                        for inc in incidents[-3:]:       # a line just after its number is that number's too
                            if 0 <= t - inc["t"] <= AT_ONCE_S and text not in inc["lines"]:
                                inc["lines"].append(text)
            elif ev == "item_seen":
                it = st.items.get(e.get("serial"))
                if it is not None and getattr(it, "x", None) is not None and getattr(it, "container", None) in (None, 0) \
                        and (getattr(it, "hue", 0) or 0) != 0 and e.get("graphic") not in NO_MARK:
                    seen.append((t, "art", None, (it.x, it.y), (e.get("graphic") or 0, it.hue)))
            elif ev == "animation" and e["serial"] != me.serial:
                m = st.mobiles.get(e["serial"])
                if hostile(m):
                    down = under.pop(e["serial"], None)      # its first since it came up again
                    seen.append((t, "anim", kind_of(e["serial"], m), (m.x, m.y),
                                 (e["action"], e.get("frames"), e["serial"],
                                  round(t - down, 2) if down is not None and t - down <= UNDER_S else None)))
            elif ev == "delete" and creature(names.get(e["serial"])):
                under[e["serial"]] = t
            elif ev in ("buff_update", "buff_remove") and e["serial"] == me.serial:
                on_dot(t, e, True)
    late = {}                                    # the types of those that had no name yet when they were read
    for i in incidents:
        for m in NAMELESS.findall(json.dumps(i)):
            s = int(m[1:], 16)
            late[m] = key(names.get(s) or getattr(st.mobiles.get(s), "name", None)) or "a nameless monster"
    return [_late_names(i, late) for i in incidents] if late else incidents, dict(seconds)


NAMELESS = re.compile(r"#[0-9A-F]{8}\b")


def _late_names(x, late: dict):
    """`x` with each nameless mobile's mark (scan kind_of) replaced by its type `late` gives."""
    if isinstance(x, str):
        return NAMELESS.sub(lambda m: late.get(m.group(), m.group()), x)
    if isinstance(x, dict):
        return {k: _late_names(v, late) for k, v in x.items()}
    return [_late_names(v, late) for v in x] if isinstance(x, (list, tuple)) else x


def _dot_source(t, at, seen, incidents) -> dict:
    """What put a DoT stack on Logan at `t`: a trap's effect on him or its art within 1 (DOT_FX, DOT_ART) `name`, else
    the server's line (DOT_LINES `name`, else its `line` for the scenario's `bleeds`), else a number on him up to HIT_S
    before that is no tick itself (`hit`: its time, classify reads its signature), else nothing."""
    recent = list(itertools.takewhile(lambda r: t - r[0] <= DOT_SRC_S, reversed(seen)))
    trap = next(({"trap": tab[k], "t": a} for a, kind, text, pos, extra in recent
                 for tab, k in ((DOT_FX, extra[0] if kind in ("fx", "fx_me") else None),
                                (DOT_ART, tuple(extra) if kind == "art" else None))
                 if k in tab and cheb(pos, at) <= 1), None)
    for a, kind, text, pos, extra in recent:     # the line too: a scenario special's bleed beats a trap's (_dot_reading)
        if kind == "line":
            if text in DOT_LINES:
                return {"name": DOT_LINES[text], "t": a}
            return {**(trap or {}), "line": text, "t": a}
    hit = next((i for i in reversed(incidents) if 0 <= t - i["t"] <= HIT_S and "dot" not in i), None)
    hit = {"hit": hit["t"], "t": hit["t"]} if hit is not None else {}
    return {**trap, **hit} if trap is not None else hit


def _dot_on(inc: dict, tick: dict) -> None:
    """A DoT's tick is this number's: so it reads (classify), with a line of it on the timeline."""
    inc["dot"] = tick
    src = tick["src"]
    by = src.get("name") or src.get("line") or ("a number on him" if "hit" in src else "nothing seen")
    lead = f" {inc['t'] - src['t']:.2f} s before" if "t" in src else ""
    inc["timeline"].append([0.0, f"on Logan: a {tick['what']} tick (buff {tick['icon']} '{tick['text']}', "
                                 f"{tick['value']:g} a tick), its stack put on{lead} by {by}"])


def _incident(t, n, me, st, place, seen, trail, hostile, kind_of) -> dict:
    at = (me.x, me.y)
    still_s = t - trail[-1][0] if trail else 0.0
    near = sorted((cheb((o.x, o.y), at), kind_of(s, o), bool((o.flags or 0) & WAR_FLAG))
                  for s, o in st.mobiles.items() if hostile(o) and cheb((o.x, o.y), at) <= CUE_R)
    cues, lines, art, fx, melee, shots, casts, acts, ill, said, timeline = [], [], [], [], [], [], [], [], [], [], []
    spells, over, tells = [], [], []
    emotes, anims, pet_hits = [], [], []         # (t, serial, cue) / (t, serial) / (t, pet, number): whose feed
    marks = []                                   # [what, graphic, hue]: art on his tile at once, a spell's effect on him
    flying = collections.defaultdict(list)      # (what, hue) -> [(lead, tiles off, graphic)]: many effects, one line
    for a, kind, text, pos, extra in seen:
        lead = t - a
        if not 0 <= lead <= LOOK_S:
            continue
        dist = cheb(pos, at) if pos is not None and pos[0] is not None else None
        if kind == "emote" and dist is not None and dist <= CUE_R:
            m = st.mobiles.get(extra[0])
            now_d = cheb((m.x, m.y), at) if m is not None and m.x is not None else dist
            cues.append({"lead": round(lead, 2), "kind": extra[1], "text": text, "dist": now_d})
            emotes.append((a, extra[0], cues[-1]))
            timeline.append((lead, f"{extra[1]} says {text} {now_d} tiles off"))
        elif kind == "pet_hit":
            pet_hits.append((a, extra[1], text))
        elif kind == "ill":
            ill.append({"lead": round(lead, 2), **extra})
            timeline.append((lead, f"on Logan: {text}" + (f" ({extra['line']})" if extra["line"] else "")))
        elif kind == "over_me":
            over.append({"lead": round(lead, 2), "text": text})
            timeline.append((lead, f"on Logan: {text}"))
        elif kind == "line":
            if lead <= AT_ONCE_S:
                lines.append(text)
            said.append({"lead": round(lead, 2), "text": text})
            timeline.append((lead, f"line: {text[:90]}"))
        elif kind == "art" and dist is not None and dist <= GROUND_R:
            art.append((round(lead, 2), extra, pos))
            if dist == 0 and lead <= AT_ONCE_S:
                marks.append(["art", *extra])
            elif (pos[0] - at[0], pos[1] - at[1]) == (1, 1) and lead <= AT_ONCE_S:   # where most strikes' art lands
                marks.append(["art_se", *extra])
        elif kind == "fx" and dist is not None and dist <= 1 and lead <= 0.3:
            fx.append(extra)
        elif kind == "fx" and dist is not None and dist <= GROUND_R + 2:
            flying[("on", extra[1], round(lead))].append((lead, dist, extra[0]))
        elif kind == "fx_to" and dist is not None and dist <= GROUND_R + 3:
            tells.append([round(lead, 2), *extra, [pos[0] - at[0], pos[1] - at[1]]])
            flying[("flying to", extra[1], round(lead))].append((lead, dist, extra[0]))
        elif kind == "fx_me" and lead <= MARK_FX_S:
            marks.append(["fx", *extra])
        elif kind == "spell":
            if extra[1][0] <= lead <= extra[1][1]:
                spells.append({"lead": round(lead, 2), "kind": text, "dist": extra[0], "id": extra[2]})
            timeline.append((lead, f"{text}'s {extra[2]} on Logan" + (f" from {extra[0]} tiles" if extra[0] is not None
                                                                      else "")))
        elif kind == "shot" and lead <= SHOT_S:
            if lead <= MARK_FX_S:
                marks.append(["fx", *extra])
            shots.append({"lead": round(lead, 2), "kind": text})
            timeline.append((lead, f"{text} sends 0x{extra[0]:04X} at Logan from {dist} tiles"))
        if kind == "anim":
            anims.append((a, extra[2]))
        if kind == "anim" and dist is not None and dist <= ACT_R:
            acts.append({"lead": round(lead, 2), "kind": text, "action": extra[0], "frames": extra[1], "dist": dist})
            if len(extra) > 3 and extra[3] is not None:
                acts[-1]["under"] = extra[3]
                timeline.append((lead + extra[3], f"{text} goes under (off the map {extra[3]:g} s)"))
        if kind == "anim" and dist is not None and dist <= MELEE_R and lead <= MELEE_S:
            melee.append({"lead": round(lead, 2), "kind": text})
            timeline.append((lead, f"{text} animates (action {extra[0]}) {dist} off"))
        elif kind == "anim" and dist is not None and MELEE_R < dist <= CAST_R and lead <= SHOT_S:
            casts.append({"lead": round(lead, 2), "kind": text})
            timeline.append((lead, f"{text} animates (action {extra[0]}) {dist} off"))
    for ae, s, c in emotes:
        # the emote's monster on a pet: since the emote it animated with each number on that pet, and not with this
        # one (live 2026-12-19 21:20:52-55, hunt-20261219-211737-e1ca: a bottomfeeder's '*feeds*' on FlUOrencePugh,
        # its action 15 with each -8/-9 on her, read as Logan's pinch and the nest crab's dig)
        if any(s2 == s and abs(t - a2) <= AT_ONCE_S for a2, s2 in anims):
            continue
        on = next(((a2, pn, pt) for a2, s2 in anims if s2 == s and ae <= a2 < t - AT_ONCE_S
                   for ap, pn, pt in pet_hits if abs(ap - a2) <= AT_ONCE_S), None)
        if on is not None:
            c["on"] = on[1]
            timeline.append((t - on[0], f"{c['kind']} animates with {on[2]} on {on[1]}: its {c['text']} is on that pet"))
    for (what, hue, _), rows in flying.items():
        gs = "/".join(f"0x{g:04X}" for g in sorted({g for _, _, g in rows})[:3])
        ds = sorted(d for _, d, _ in rows)
        timeline.append((max(r[0] for r in rows), f"{len(rows)} effect(s) {gs} hue {hue} {what} tiles "
                                                  f"{ds[0]}-{ds[-1]} off him"))
    arts = collections.Counter(a[1] for a in art)
    if art:
        top = arts.most_common(1)[0][0]
        tiles = {a[2] for a in art if a[1] == top}
        lead = max(a[0] for a in art if a[1] == top)
        timeline.append((lead, f"art 0x{top[0]:04X} hue {top[1]} put down on {len(tiles)} tiles within {GROUND_R} of him "
                               f"(on his own: {'yes' if at in tiles else 'no'})"))
        ground = {"n": len(tiles), "lead": lead, "art": list(top), "own_tile": at in tiles}
    else:
        ground = None
    if fx:
        timeline.append((0.0, f"effect 0x{fx[0][0]:04X} hue {fx[0][1]} on his tile or beside it ({len(fx)} tiles)"))
    return {"t": t, "n": n, "at": list(at), "hits": me.hits, "scenario": place[0] or place[1], "level": place[2] or "-",
            "still_s": round(still_s, 2), "hostiles": [list(x) for x in near[:6]], "cues": cues, "lines": lines,
            "ground": ground, "fx": [list(x) for x in fx[:1]], "melee": melee, "shots": shots, "casts": casts,
            "spells": spells, "acts": acts, "ill": ill, "said": said, "marks": marks, "over": over, "tells": tells,
            "timeline": [[round(a, 2), s] for a, s in sorted(timeline, reverse=True)][-40:]}


def specials_of(scenario: str | None) -> dict:
    """The scenario's emote specials: text -> {owner, kind, delay_s, radius, center} (`text`, else its kind's emote,
    KIND_TEXT; `delay_s` a number or the [low, high] the simulator draws from), and (owner, text) -> its own where
    types share an emote; its specials with no emote that an animation announces: (owner, action) -> the same and its
    `id`, `repeat`, `repeat_s`, `reach`, and `frames` where only an animation of that many frames is the cue
    (`frames_only`: the barbed prowler's action 2 of 6, not its 2-frame ones); its types with any special; and the
    server's line of each special's `bleed` (`text`) -> the special, `action`, `id` and `frames` too (bleeds: the line a
    bleed's ticks start from, _ticks). A `spray` (the ocean bedrock's, the white wyrms' chill breath: its rings
    `telegraph_s` + `ring_s` a tile after its animation) has as its delay_s the [first ring, last ring] (run review
    hunt-20261216-210157-0554, tools: its hits read "not telegraphed")."""
    path = os.path.join(HERE, "data", "sim", f"{scenario}.json")
    if not scenario or not os.path.exists(path):
        return {"texts": {}, "owner_texts": {}, "actions": {}, "owners": set(), "bleeds": {}, "arts": {}, "marks": {},
                "lines": {}, "shocks": {}, "tells": []}
    with open(path, encoding="utf-8") as f:
        sc = json.load(f)
    texts, owner_texts, actions, owners, bleeds, arts = {}, {}, {}, set(), {}, {}
    lines, shocks, tells = collections.defaultdict(list), {}, []
    for owner, sps in (sc.get("specials") or {}).items():
        for sp in sps if isinstance(sps, list) else ():
            if not isinstance(sp, dict):
                continue
            owners.add(owner)
            delay = sp.get("delay_s")
            if delay is not None and sp.get("roll"):     # the packed snow's: beside it to the end of its line
                delay = [delay, delay + sp["flight_tile_s"] * sp["reach"]]
            if delay is None and sp.get("kind") == "spray" and sp.get("telegraph_s") is not None:
                delay = [sp["telegraph_s"], sp["telegraph_s"] + sp.get("ring_s", 0.0) * ((sp.get("radius") or 1) - 1)]
            elif delay is None and sp.get("telegraph_s") is not None:
                # its emote to its landing (the nest crab's '*digs*' 1.52-2.06 s: live 2026-12-19 21:20:55.85 its -31
                # read the bottomfeeder's '*feeds*'; run review hunt-20261219-211737-e1ca, tools)
                delay = sp["telegraph_s"]
            k = {"owner": owner, "kind": sp.get("kind"), "delay_s": delay, "radius": sp.get("radius"),
                 "center": sp.get("center")}
            # an `ooze`'s `bursts` `burst_s` apart are its repeats (the oozing noughtilus' aura: live its numbers on
            # Logan came 1.07-1.5 s after its animation 10, the third and fourth bursts; run review
            # hunt-20261219-182310-3522, 5 of its 7 unknowns)
            act = {**k, "id": sp.get("id") or sp.get("kind"), "reach": sp.get("reach"),
                   "repeat": sp.get("repeat", sp.get("bursts", 1)), "repeat_s": sp.get("repeat_s", sp.get("burst_s", 0.0)),
                   "frames": sp.get("frames") if sp.get("frames_only") else None, "strike_r": sp.get("strike_r")}
            # the server's lines to one it strikes: the special's debuff's, its root's, its roll's, its bleed's; a swing's bleed
            for part, line in (("debuff", "text"), ("root", "text"), ("roll", "line"), ("bleed", "text")):
                if isinstance(sp.get(part), dict) and sp[part].get(line) \
                        and (part == "debuff" or sp.get("damage_player") is not None):
                    lines[sp[part][line]].append(act)
            if sp.get("kind") == "bleed" and sp.get("text"):
                lines[sp["text"]].append({**act, "id": "melee"})
                bleeds.setdefault(sp["text"], {**act, "action": None, "number": True})
            if sp.get("kind") == "shock" and sp.get("text"):
                shocks[sp["text"]] = {**act, "ticks": sp["ticks"], "every_s": sp["every_s"]}
            if (fx := sp.get("telegraph_effect")) and sp.get("telegraph_s") is not None and sp.get("radius") is not None:
                tells.append({**act, "effect": [fx["graphic"], fx["hue"]], "off": sp.get("telegraph_off", [1, 1])})
            if text := sp.get("text") or KIND_TEXT.get(sp.get("kind")):
                texts[text] = owner_texts[(owner, text)] = k
            elif sp.get("action") is not None and delay is not None:
                actions[(owner, sp["action"])] = act
            if isinstance(sp.get("bleed"), dict) and sp["bleed"].get("text"):
                bleeds[sp["bleed"]["text"]] = {**act, "action": sp.get("action"),
                                               "number": sp.get("damage_player") is not None}
            if sp.get("graphic") is not None and sp.get("hue") is not None and sp.get("lifetime_s") is not None:
                # art that pops `lifetime_s` after it lands (the clearwater grouper's bubbles: run review
                # hunt-20261219-182310-3522, its worst unknown -34 1.88 s after two of them landed beside Logan)
                arts[(sp["graphic"], sp["hue"])] = {**act, "delay_s": sp["lifetime_s"], "center": "art"}
    return {"texts": texts, "owner_texts": owner_texts, "actions": actions, "owners": owners, "bleeds": bleeds,
            "arts": arts, "marks": {o: ms for o, ms in (sc.get("hit_marks") or {}).items() if o != "note"},
            "lines": dict(lines), "shocks": shocks, "tells": tells}


def _nearest(inc: dict, owners) -> tuple[str | None, int | None]:
    """(kind, distance) of the nearest of the types `owners` in the number's view, (None, None) with none there."""
    return next(((h[1], h[0]) for h in inc["hostiles"] if h[1] in owners), (None, None))


def _mark_owner(inc: dict, marks: dict, whats: tuple = ("art", "fx")):
    """(owner, its mark) of the scenario's `hit_marks` for a number: what the server puts on Logan's tile with that monster's
    strike (`art` [graphic, hue]; `art_se`: one tile south-east of him) or on him with its spell (`fx_hue`, or `fx` [graphic,
    hue], which many cast: only with that monster's own `action` before it, _cast), the number within
    the mark's `n`, the marks of the kinds `whats` only; of several types with one mark the nearest in view; else None. The
    Winterlands' winter storm strikes
    with no cue of its own beside three other animating monsters: live 404 strikes were read as thirteen owners'
    (docs/SIM.md "Winterlands: whose number it was (nightly 2026-12-24)")."""
    got = [(owner, mk) for owner, ms in marks.items() for mk in ms
           if mk["n"][0] <= inc["n"] <= mk["n"][1] and any(what in whats and (
               what == "fx" and hue == mk.get("fx_hue")
               or [g, hue] == mk.get(what) and (what != "fx" or _cast(inc, owner, mk) is not None))
               for what, g, hue in inc.get("marks") or ())]
    near, _ = _nearest(inc, {o for o, _ in got})
    return next((g for g in got if g[0] == near), got[0] if got else None)


def _cast(inc: dict, owner: str, mk: dict) -> dict | None:
    """The animation a `hit_marks` spell is cast with (its `action`), `lead_s` before the number: the cue, or None."""
    lo, hi = mk.get("lead_s") or (0.0, 0.0)
    return next((a for a in reversed(inc.get("acts") or ()) if a["kind"] == owner and a["action"] == mk.get("action")
                 and lo <= a["lead"] <= hi), None) if "action" in mk else None


def _told(inc: dict, tells: list[dict], marks: dict):
    """(a special or a hit mark, its owner, the lead) of a spell told by an effect flying to the tile it lands on: a special's
    `telegraph_effect` its `telegraph_s` before the number with that tile within its radius of Logan, or a hit mark's
    `tell` (`lead_s`, `radius`). The effect's tile is `off` from the one struck (1, 1 for the zoas' wind-ups)."""
    rows = [(t, t["owner"], t["effect"], _delays(t), t["radius"] or 0, t["off"]) for t in tells] + \
        [(mk, o, mk["tell"], mk["lead_s"], mk["radius"], (0, 0)) for o, ms in marks.items() for mk in ms if "tell" in mk]
    got = []
    for k, owner, effect, (lo, hi), r, off in rows:
        late = KNOWN_LATE_S if k.get("n") is None else 0.0
        for lead, g, hue, (dx, dy) in inc.get("tells") or ():
            if [g, hue] == list(effect) and lo - late <= lead <= hi + late and max(abs(dx - off[0]), abs(dy - off[1])) <= r \
                    and (k.get("n") is None or k["n"][0] <= inc["n"] <= k["n"][1]):
                got.append((k, owner, lead))
    near, _ = _nearest(inc, {o for _, o, _ in got})
    return next((g for g in got if g[1] == near), got[0] if got else None)


def _shock(inc: dict, shocks: dict):
    """(the special, which of its ticks, the lead) of a charge running on him: its emote over Logan, then `ticks` numbers
    `every_s` apart from that instant (the mechanical minion's, live 2026-12-25 12:47:50.45: -16, -17, -18, -18)."""
    for o in reversed(inc.get("over") or ()):
        k = shocks.get(o["text"])
        if k is not None:
            i = round(o["lead"] / k["every_s"])
            if i < k["ticks"] and abs(o["lead"] - i * k["every_s"]) <= SHOCK_TOL_S:
                return k, i, o["lead"]
    return None


def _delays(k: dict) -> tuple[float, float]:
    """A special's delay_s as (low, high): a number, or the simulator's [low, high]."""
    d = k["delay_s"]
    return (float(d[0]), float(d[-1])) if isinstance(d, (list, tuple)) else (float(d), float(d))


def _act_match(inc: dict, actions: dict):
    """The animation in `inc` that a known special (specials_of `actions`) times the number by: its delay (or a
    `repeat`'s) before, KNOWN_EARLY_S / KNOWN_LATE_S either side, from within its reach (round itself: `radius`; round
    its target: `reach` + `radius`) + 1. The nearest to its expected time: (act, special), else None."""
    best = None
    for a in inc.get("acts") or ():
        k = actions.get((a["kind"], a["action"]))
        if k is None or k.get("frames") is not None and a.get("frames") != k["frames"]:
            continue
        if k.get("strike_r") is not None and a["lead"] <= AT_ONCE_S and a["dist"] <= k["strike_r"]:
            # its strike as it comes up: the animation and the number at once, from up to `strike_r` (the voidfin's
            # dive, live 2026-12-19 21:15:11.78-16.12 three of them 1-2 off read 'voidfin: melee'; run review
            # hunt-20261219-203304-a3c8, tools)
            best = (0.0, a, k)
            continue
        r = (k.get("reach") or 0) + (k.get("radius") or 0) if k.get("center") == "target" else (k.get("radius") or 0)
        if a["dist"] > r + 1:
            continue
        lo, hi = _delays(k)
        for i in range(k["repeat"]):
            at = a["lead"] - i * k["repeat_s"]
            late = at - hi if at > hi else at - lo if at < lo else 0.0
            if -KNOWN_EARLY_S <= late <= KNOWN_LATE_S and (best is None or abs(late) < best[0]):
                best = (abs(late), a, k)
    return None if best is None else best[1:]


def classify(incidents: list[dict], known=specials_of) -> list[dict]:
    """Each incident's signature (`sig`), class, lead, owner, the owner's distance, and the scenario special it
    matches (`known`). The incidents in time order; returns them."""
    cache = {}
    for inc in incidents:
        sp = cache.setdefault(inc["scenario"], known(inc["scenario"]))
        war = next((h for h in inc["hostiles"] if h[2]), None) or (inc["hostiles"][0] if inc["hostiles"] else None)
        inc.update(sig=None, cls="unknown", lead=0.0, owner=war[1] if war else None, dist=war[0] if war else None,
                   known=None, firm=bool(inc["lines"]))     # firm: the server's own line names it, or a known delay
        if inc.get("dot") is not None:                   # a running DoT's tick before any cue or animation near it
            inc.update(_dot_reading(inc, incidents, sp), cls="tick", firm=True)
            continue
        if inc.get("spells"):                            # a zoa's column on him half a second before: its spell
            c = inc["spells"][-1]
            inc.update(sig=f"{c['kind']}: {c.get('id', 'spell')}", cls="shot", lead=c["lead"], owner=c["kind"],
                       dist=c["dist"], firm=True)
            continue
        if inc.get("gift"):
            inc.update(sig="mysterious gift: trap", cls="gift", owner=None, dist=None, firm=True)
            continue
        if inc["scenario"] == "winterlands" and (GIFT_BLEED in inc["lines"] or any(
                what == "art_se" and (g, hue) in GIFT_TRAP_ART for what, g, hue in inc.get("marks") or ())):
            # no line over him: another player opened it beside him
            inc.update(sig="mysterious gift: another player's trap", cls="gift", owner=None, dist=None, firm=True)
            continue
        if (sh := _shock(inc, sp.get("shocks") or {})) is not None:
            k, i, lead = sh
            inc.update(sig=f"{k['owner']}: {k['id']}", cls="tick" if i else "cue", lead=lead if i == 0 else 0.0,
                       owner=k["owner"], dist=_nearest(inc, {k["owner"]})[1], known=k, firm=True, tick_of=inc["t"] - lead)
            continue
        marks = sp.get("marks") or {}
        if (mk := _mark_owner(inc, marks)) is not None:
            a = _cast(inc, *mk)
            inc.update(sig=f"{mk[0]}: {mk[1]['id']}", cls="cue" if a else "shot", lead=a["lead"] if a else 0.0, owner=mk[0],
                       dist=_nearest(inc, {mk[0]})[1], known={"owner": mk[0]}, firm=True, single=True)
            continue
        matched = None
        for c in inc["cues"]:                           # the nearest in time first (seen is in time order)
            k = (sp.get("owner_texts") or {}).get((c["kind"], c["text"])) or sp["texts"].get(c["text"])
            if k is not None and k.get("delay_s") is not None \
                    and _delays(k)[0] - KNOWN_EARLY_S <= c["lead"] <= _delays(k)[1] + KNOWN_LATE_S:
                matched = (c, k)
        ks = [k for x in inc["lines"] for k in (sp.get("lines") or {}).get(x, ())]     # the specials the server's lines name
        near, d = _nearest(inc, {k["owner"] for k in ks})
        if matched is not None and near is not None and matched[0]["kind"] not in {k["owner"] for k in ks}:
            matched = None                               # a cue timed so, but the line names another beside him (live 2026-12-25
            #                                              17:39:02.97: a tree spirit's vines 0.19 s after a wolfrider's volley)
        if matched is None and (mk := _mark_owner(inc, marks, ("art_se",))) is not None:
            # the splash of a spin on him (live 2026-12-25 16:40:23.93, a voidfin's -28, read as its melee)
            inc.update(sig=f"{mk[0]}: {mk[1]['id']}", cls="shot", owner=mk[0], dist=_nearest(inc, {mk[0]})[1],
                       known={"owner": mk[0]}, firm=True)
            continue
        act = _act_match(inc, sp.get("actions") or {}) if matched is None else None
        if act is not None:                              # a known special by its animation: the boiler's cast
            a, k = act
            strike = k.get("strike_r") is not None and a["lead"] <= AT_ONCE_S             # a swing, for play_review
            # a dive's strike is told by its going under (live 2026-12-25 16:40:24.14 the voidfin off the map with sound
            # 0x657, up at 27.20: -28; hunt-20261225-160834-3511)
            inc.update(sig=f"{a['kind']}: {k['id']} (action {a['action']})", cls="cue",
                       lead=a.get("under") or a["lead"] if strike else a["lead"],
                       owner=a["kind"], dist=a["dist"], known=k, firm=True, strike=strike)
            continue
        if matched is None:                              # the server's own line names the special that struck him
            k = next((k for k in ks if k["owner"] == near), ks[0] if len({k["owner"] for k in ks}) == 1 else None)
            if k is not None:
                own = [c for c in inc["cues"] if c["kind"] == k["owner"] and not c.get("on")]
                inc.update(sig=f"{k['owner']}: {k['id']}", cls="melee" if k["id"] == "melee" else "line",
                           lead=own[-1]["lead"] if own else 0.0, owner=k["owner"], dist=d, known=k, firm=True)
                continue
            if (tl := _told(inc, sp.get("tells") or [], marks)) is not None:
                k, owner, lead = tl
                inc.update(sig=f"{owner}: {k['id']}", cls="cue", lead=lead, owner=owner, dist=_nearest(inc, {owner})[1],
                           known={"owner": owner}, firm=True, single="tell" in k)
                continue
            # ...or a spell's animation its delay before, with no effect of its own on him (the wintergrip's lightning, its
            # bare numbers: live 2026-12-25 12:41:43.38 -23, its action 6 1.45 s before, read as a storm's)
            cast = next(((o, mk, a) for o, ms in marks.items() for mk in ms if mk.get("alone")
                         and mk["alone"][0] <= inc["n"] <= mk["alone"][1] and (a := _cast(inc, o, mk))), None)
            if cast is not None:
                o, mk, a = cast
                inc.update(sig=f"{o}: {mk['id']}", cls="cue", lead=a["lead"], owner=o, dist=a["dist"], known={"owner": o},
                           firm=True, single=True)
                continue
        g = inc["ground"]
        k = (sp.get("arts") or {}).get(tuple(g["art"])) if g and matched is None else None
        if k is not None and _delays(k)[0] - KNOWN_EARLY_S <= g["lead"] <= _delays(k)[1] + KNOWN_LATE_S:
            # a known special's art popping beside him (the grouper's bubbles), however few its pieces
            d = next((h[0] for h in inc["hostiles"] if h[1] == k["owner"]), None)
            inc.update(sig=f"{k['owner']}: {k['id']} (its art popping)", cls="ground", lead=g["lead"], owner=k["owner"],
                       dist=d, known=k, firm=True)
            continue
        if matched is None:                              # ...never one its monster spends on a pet (`on`)
            fresh = [c for c in inc["cues"] if c["text"] not in sp["texts"] and CUE_MIN_S <= c["lead"] <= CUE_S
                     and not c.get("on") and c["text"] not in ARRIVALS]
            if fresh:
                matched = (min(fresh, key=lambda c: c["lead"]), None)
        if matched is not None:
            c, k = matched
            inc.update(sig=f"{c['kind']}: {c['text']}", cls="cue", lead=c["lead"], owner=c["kind"], dist=c["dist"],
                       known=k, firm=inc["firm"] or k is not None)
        elif inc["lines"]:
            inc.update(sig=f"line: {inc['lines'][0]}", cls="line")
        elif inc["ground"] and inc["ground"]["n"] >= GROUND_MIN and inc["ground"]["lead"] >= GROUND_LEAD_S:
            g = inc["ground"]
            inc.update(sig=f"ground art 0x{g['art'][0]:04X} hue {g['art'][1]}", cls="ground", lead=g["lead"])
        elif inc["fx"]:
            inc.update(sig=f"effect 0x{inc['fx'][0][0]:04X} hue {inc['fx'][0][1]} on his tile", cls="ground")
        elif inc["melee"]:
            inc.update(sig=f"{inc['melee'][-1]['kind']}: melee", cls="melee", owner=inc["melee"][-1]["kind"])
        elif inc["shots"]:
            inc.update(sig=f"{inc['shots'][-1]['kind']}: shot", cls="shot", owner=inc["shots"][-1]["kind"])
        elif inc.get("casts"):                           # no bolt at him: the monster that last animated in reach
            inc.update(sig=f"{inc['casts'][-1]['kind']}: cast (by its animation)", cls="shot",
                       owner=inc["casts"][-1]["kind"])
        elif far := [a for a in inc.get("acts") or () if a["dist"] > CAST_R and a["lead"] <= SHOT_S]:
            # ...or beyond CAST_R (a caster's spell round a pet by him: live hunt-20261215-235554-940b 00:44:45, -32
            # with a bonfire wisp 13 off animating every 1.6 s, nothing else in view)
            inc.update(sig=f"{far[-1]['kind']}: cast (by its animation)", cls="shot", owner=far[-1]["kind"],
                       dist=far[-1]["dist"])
        if inc["cls"] == "line" and (own := [c for c in inc["cues"] if not c.get("on") and c["text"] not in ARRIVALS]):
            c = min(own, key=lambda c: c["lead"])        # the line's monster and lead: the latest emote before it
            inc.update(lead=c["lead"], owner=c["kind"], dist=c["dist"], sig=f"{c['kind']}: {c['text']}", cls="cue",
                       known=(sp.get("owner_texts") or {}).get((c["kind"], c["text"])) or sp["texts"].get(c["text"]))
        if inc["cls"] in ("line", "ground") and inc["owner"] and inc["owner"] not in sp["owners"]:
            inc["known"] = None
        elif inc["cls"] in ("line", "ground"):
            inc["known"] = {"owner": inc["owner"]} if inc["owner"] else None
    _ticks(incidents, lambda sc: cache.setdefault(sc, known(sc)))
    for inc in incidents:
        if inc["sig"] is None:
            inc["sig"] = "unknown"                       # nothing before it read (damage.json named it null)
    return incidents


def _dot_reading(inc: dict, incidents: list[dict], sp: dict) -> dict:
    """The signature of a number a DoT buff's tick came with (scan `dot`): its stack's source's, '<source>: bleed
    tick' (the blood trap's, the spike trap's; a scenario special's by its `bleed` line, '<owner>: <id> bleed tick'), or
    '<hit's signature> bleed tick' for the number that put it on; else the buff's own."""
    d = inc["dot"]
    src, what = d["src"], d["what"]
    tick_of = src.get("t")
    if (k := (sp.get("bleeds") or {}).get(src.get("line"))) is not None:
        return {"sig": f"{k['owner']}: {k['id']} {what} tick", "owner": k["owner"], "known": k, "tick_of": tick_of}
    name = src.get("name")
    if name is None and src.get("trap") and src["trap"][1] == inc["scenario"]:
        name = src["trap"][0]                    # a trap's effect only where its scenario has that trap
    if name:
        return {"sig": f"{name}: {what} tick", "owner": name, "dist": None, "known": None, "tick_of": tick_of}
    if src.get("line") == GIFT_BLEED:
        return {"sig": f"mysterious gift: {what} tick", "owner": None, "dist": None, "known": None, "tick_of": tick_of}
    if src.get("line"):
        return {"sig": f"line: {src['line']}: {what} tick", "known": None, "tick_of": tick_of}
    hit = next((i for i in incidents if i["t"] == src.get("hit") and i.get("sig")), None)
    if hit is not None:
        return {"sig": f"{hit['sig']} {what} tick", "owner": hit["owner"], "dist": hit["dist"], "lead": hit["lead"],
                "known": hit["known"], "tick_of": tick_of}
    return {"sig": f"{what} (buff {d['icon']} '{d['text']}'): tick", "known": None, "tick_of": tick_of}


def _start(start: dict, first: dict, sp: dict) -> dict | None:
    """The reading of a disease's ticks no hit gave: the emote before its start (a cue), else its line. A bleed's (its
    line a special's `bleed` text, `start["bleed"]`): that special's animation its delay before the line (KNOWN_EARLY_S
    / KNOWN_LATE_S either side, its `frames` if it names them), the lead from it to the line, else the line."""
    if (k := start.get("bleed")) is not None:
        lo, hi = _delays(k) if k.get("delay_s") is not None else (0.0, 0.0)
        acts = [a for a in first.get("acts") or () if a["kind"] == k["owner"] and a["action"] == k.get("action")
                and (k.get("frames") is None or a.get("frames") == k["frames"])
                and lo - KNOWN_EARLY_S <= a["lead"] - start["lead"] <= hi + KNOWN_LATE_S]
        if acts:
            a = min(acts, key=lambda a: abs(a["lead"] - start["lead"] - (lo + hi) / 2))
            return {"sig": f"{k['owner']}: {k['id']} (action {a['action']})", "cls": "cue",
                    "lead": round(a["lead"] - start["lead"], 2), "owner": k["owner"], "dist": a["dist"], "known": k}
        return {"sig": f"line: {start['line']}", "cls": "line", "lead": 0.0, "owner": k["owner"], "dist": first["dist"],
                "known": k}
    c = start["cue"]
    if c is not None:
        return {"sig": f"{c['kind']}: {c['text']}", "cls": "cue", "lead": c["lead"], "owner": c["kind"],
                "dist": c["dist"], "known": (sp.get("owner_texts") or {}).get((c["kind"], c["text"]))
                or sp["texts"].get(c["text"])}
    if start["line"]:
        return {"sig": f"line: {start['line']}", "cls": "line", "lead": 0.0, "owner": first["owner"],
                "dist": first["dist"], "known": {"owner": first["owner"]} if first["owner"] in sp["owners"] else None}
    return None


def _ticks(incidents: list[dict], sp_of) -> None:
    """Chains of TICK_MIN or more numbers a steady period apart, of like size, none firm (no line of its own, no known
    delay met): a disease's ticks (its start a period before the first) are the hit's that gave it, else the emote's
    before its start, else its line's; others are ticks of the cue, line or ground incident just before the first
    (its signature); else of the signature most of them have."""
    loose = [i for i in incidents if not i["firm"]]
    used = set()
    for a in range(len(loose)):
        if id(loose[a]) in used:
            continue
        chain, period = [loose[a]], None
        for b in range(a + 1, len(loose)):
            gap = loose[b]["t"] - chain[-1]["t"]
            if gap > TICK_GAP_S[1] + TICK_TOL_S:
                break
            if id(loose[b]) in used or gap < TICK_GAP_S[0]:
                continue
            like = abs(loose[b]["n"] - chain[0]["n"]) <= max(3, 0.3 * chain[0]["n"])
            if like and (period is None or abs(gap - period) <= TICK_TOL_S):
                period = gap if period is None else period
                chain.append(loose[b])
        if len(chain) < TICK_MIN:
            continue
        first, ids = chain[0], {id(i) for i in chain}
        start = min((s for s in first.get("ill") or () if s["lead"] <= period + 0.6), key=lambda s: s["lead"],
                    default=None)
        if start is None:                                # a bleed's start: its line, the special's `bleed` text
            bleeds = sp_of(first["scenario"]).get("bleeds") or {}
            line = min((s for s in first.get("said") or () if s["text"] in bleeds and s["lead"] <= period + 0.6),
                       key=lambda s: s["lead"], default=None)
            if line is not None:
                start = {"lead": line["lead"], "line": line["text"], "cue": None, "bleed": bleeds[line["text"]]}
        head = None
        if start is not None:                            # the hit that gave the disease, as a bleed's
            at = first["t"] - start["lead"]
            # a bleed whose special puts no number on him (the prowler's swarm): no hit gave it, whatever came just before
            numberless = start.get("bleed") is not None and not start["bleed"].get("number")
            owner = None if numberless else next((i for i in reversed(incidents) if -AT_ONCE_S <= at - i["t"] <= HIT_S
                                                  and id(i) not in ids and i["sig"]), None)
            if owner is None:
                head = _start(start, first, sp_of(first["scenario"]))
        else:
            owner = next((i for i in reversed(incidents) if i["t"] < first["t"] and first["t"] - i["t"] <= period + 0.6
                          and id(i) not in ids and i["cls"] in ("cue", "line", "ground") and not i.get("single")), None)
        sigs = collections.Counter(i["sig"] for i in chain if i["sig"])
        own = sigs.most_common(1)[0][0] if sigs else f"a number every {period:.0f} s"
        for n, i in enumerate(chain):
            used.add(id(i))
            if owner is not None:
                i.update(sig=owner["sig"], cls="tick", lead=owner["lead"], owner=owner["owner"], known=owner["known"],
                         tick_of=owner["t"])
            elif head is not None:                       # the first is the disease's hit the summary counts
                i.update(head, cls=head["cls"] if n == 0 else "tick", tick_of=first["t"])
            else:                                        # the first is the hit the summary counts, the rest its ticks
                i.update(sig=own, cls="ground" if n == 0 and i["cls"] == "ground" else "tick" if n else i["cls"],
                         owner=first["owner"], known=first["known"], lead=first["lead"], tick_of=first["t"])
            i["period"] = round(period, 1)


def summarize(incidents: list[dict], seconds: dict) -> dict:
    """The signatures ranked by damage, with the flags a fix starts from, and the review's totals."""
    total_s = sum(seconds.values()) or 1
    per_h = 3600.0 / total_s
    groups = collections.defaultdict(list)
    for i in incidents:
        groups[i["sig"] or "unknown"].append(i)
    rows = []
    for sig, incs in groups.items():
        ticks = [i for i in incs if i["cls"] == "tick"]
        direct = [i for i in incs if i["cls"] != "tick"] or incs   # a DoT's ticks alone: no hit of their own
        lead = statistics.median(i["lead"] for i in direct)
        dists = [i["dist"] for i in direct if i["dist"] is not None]
        known = next((i["known"] for i in incs if i["known"]), None)
        cls = direct[0]["cls"]
        flags = []
        if lead >= TELEGRAPH_S and cls in ("cue", "line", "ground"):
            flags.append("telegraphed")
        stood = sum(1 for i in direct if i["lead"] > 0 and i["still_s"] >= i["lead"])
        if stood:
            flags.append(f"stood {stood}/{len(direct)}")
        if cls in ("cue", "line", "ground") and not known:
            flags.append("new")
        r = (known or {}).get("radius")
        # a bleed's ticks alone (its hit a row of its own): they follow him, their distance is no reach (run review
        # hunt-20261227-191651-c8d6 "Tools": a razorfin's bleed at 3-4 off read as beyond its spin's 2)
        if r is not None and (known or {}).get("center") not in ("target", "art") and len(ticks) < len(incs) \
                and dists and max(dists) > r:
            flags.append(f"beyond radius {r}")
        dmg = sum(i["n"] for i in incs)
        rows.append({"sig": sig, "cls": cls, "hits": len(incs) - len(ticks), "ticks": len(ticks),
                     "damage": dmg, "per_hour": round(dmg * per_h), "lead_s": round(lead, 2),
                     "dist": [min(dists), max(dists)] if dists else None,
                     "owners": sorted({i["owner"] for i in incs if i["owner"]}), "flags": flags,
                     "levels": sorted({f"{i['scenario']} {i['level']}" for i in incs}),
                     "worst_t": max(direct, key=lambda i: i["n"])["t"]})
    rows.sort(key=lambda r: -r["damage"])
    dmg = sum(i["n"] for i in incidents)
    avoid = sum(r["damage"] for r in rows if "telegraphed" in r["flags"])
    return {"seconds": total_s, "by_place": {f"{k[0]} {k[1]}": v for k, v in sorted(seconds.items())},
            "numbers": len(incidents), "damage": dmg, "per_hour": round(dmg * per_h),
            "telegraphed": avoid, "telegraphed_per_hour": round(avoid * per_h),
            "unknown": sum(r["damage"] for r in rows if r["cls"] == "unknown"), "rows": rows}


def task_log(logs: str, task_id: str, start: float) -> list[tuple[float, str]]:
    """(epoch, line) of the run's log (logs/tasks/<id>.log, "HH:MM:SS text" lines), the day from the task's start, with
    the name gone from its 'red player <name> in view' lines."""
    out, day, last = [], datetime.datetime.fromtimestamp(start).replace(hour=0, minute=0, second=0, microsecond=0), 0.0
    try:
        with open(os.path.join(logs, "tasks", task_id + ".log"), encoding="utf-8", errors="replace") as f:
            for ln in f:
                try:
                    h, m, s = int(ln[0:2]), int(ln[3:5]), int(ln[6:8])
                except ValueError:
                    continue
                t = (day + datetime.timedelta(hours=h, minutes=m, seconds=s)).timestamp()
                while t < last - 3600:                   # past midnight
                    day += datetime.timedelta(days=1)
                    t += 86400
                last = t
                out.append((t, PLAYER_LINE.sub(r"\1\3", ln[9:].rstrip())))
    except OSError:
        pass
    return out


def render(summary: dict, incidents: list[dict], detail: int, runner: list[tuple[float, str]]) -> str:
    s = summary
    out = [f"{s['seconds']} s alive in dungeons ({', '.join(f'{k}: {v} s' for k, v in s['by_place'].items())}); "
           f"{s['damage']} on Logan in {s['numbers']} numbers, {s['per_hour']} an hour. Telegraphed (a cue "
           f"{TELEGRAPH_S:g} s or more before, its ticks with it): {s['telegraphed']} "
           f"({s['telegraphed_per_hour']} an hour); unknown: {s['unknown']}.", "",
           "| signature | hits | ticks | damage | an hour | cue to number | monster's distance | flags | where |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in s["rows"]:
        dist = "-" if r["dist"] is None else str(r["dist"][0]) if r["dist"][0] == r["dist"][1] \
            else f"{r['dist'][0]}-{r['dist'][1]}"
        out.append(f"| {r['sig']} | {r['hits']} | {r['ticks']} | {r['damage']} | {r['per_hour']} | "
                   f"{r['lead_s']:g} s | {dist} | {', '.join(r['flags']) or '-'} | {', '.join(r['levels'])} |")
    by_t = {i["t"]: i for i in incidents}
    for r in s["rows"][:detail]:
        i = by_t[r["worst_t"]]
        out += ["", f"### {r['sig']}: its worst, -{i['n']} at {hms(i['t'])} on {tuple(i['at'])}, hits {i['hits']} after; "
                    f"on that tile for {i['still_s']:g} s",
                f"monsters within {CUE_R}: " + (", ".join(f"{k} {d} off{'' if w else ' (idle)'}"
                                                           for d, k, w in i["hostiles"]) or "none")]
        out += [f"  -{a:5.2f} s  {text}" for a, text in i["timeline"]]
        mine = [(t, ln) for t, ln in runner if i["t"] - LOOK_S - 1 <= t <= i["t"] + 1]
        if mine:
            out.append("  the runner's log then:")
            out += [f"    {datetime.datetime.fromtimestamp(t).strftime('%H:%M:%S')} {ln[:200]}" for t, ln in mine[-12:]]
    return "\n".join(out)


def review(logs: str, since: float, until: float, tags: list[str] | None = None) -> tuple[dict, list[dict]]:
    import dungeon_day
    incidents, seconds = [], collections.Counter()
    for tag in tags or dungeon_day.candidates(logs, since, until):
        try:
            got, secs = scan(os.path.join(logs, f"session_{tag}"), since, until)
        except ValueError as e:              # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        incidents += [{"tag": tag, **i} for i in got]
        seconds.update(secs)
    incidents.sort(key=lambda i: i["t"])
    classify(incidents)
    return summarize(incidents, dict(seconds)), incidents


def main(argv=None) -> int:
    import cpu_budget
    import dungeon_day
    cpu_budget.confine(idle=False)      # off the game's chiplet, below its priority (harness/cpu_budget.py)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", help="a hunt task id: its window (the id's start to its log's last line) and its log")
    ap.add_argument("--window", help="local ISO start/end, e.g. 2026-12-15T11:35/2026-12-15T11:45")
    ap.add_argument("--tag", action="append", help="capture tags (default every capture of the window)")
    ap.add_argument("--logs", default=os.path.join(ROOT, "logs"))
    ap.add_argument("--detail", type=int, default=5, help="the worst incident's timeline for this many signatures")
    ap.add_argument("--json", help="write the summary and every incident here")
    a = ap.parse_args(argv)
    runner = []
    if a.task:
        since = dungeon_day.task_start(a.task)
        if since is None:
            ap.error(f"{a.task!r} is no task id")
        runner = task_log(a.logs, a.task, since)
        if not runner:
            ap.error(f"no log for {a.task} under {os.path.join(a.logs, 'tasks')}")
        until = runner[-1][0] + 2.0
    elif a.window:
        since, until = (dungeon_day.parse_local(x) for x in a.window.split("/"))
    else:
        ap.error("give --task or --window")
    summary, incidents = review(a.logs, since, until, a.tag)
    print(render(summary, incidents, a.detail, runner))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"since": since, "until": until, **summary, "incidents": incidents}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
