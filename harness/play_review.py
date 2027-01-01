"""The play review: one stretch of dungeon play as a player watching would tell it, in five lenses, for the coach
that reads a hunt run against the playbook (user 2026-12-15: "Positioning, moving away from mechanics, managing
aggro, spotting incoming threats like a player dragging mobs to us ... these are all things human players do").

    python harness/play_review.py --task hunt-20261215-113523-b1c8 [--logs LOGS] [--compare-days 3] [--json OUT]
    python harness/play_review.py --window 2026-12-14T17:40/2026-12-14T18:55 [--tag TAG ...] [--db DB]
    python harness/play_review.py --task hunt-20261215-113523-b1c8 --moment 11:41:35

The tool shows, the reader judges: every figure is a plain count of seconds or events, and under each table stand the
moments behind it (local time, Logan's tile, one line), each of which `--moment HH:MM:SS` plays back.

Each capture of the window is replayed once through `WorldRuntime` (`scan`): one frame a second while Logan stands
alive in a dungeon (his tile and hits, every hostile monster within 18 with its type and war flag, his pets, the other
players), and beside the frames the rows the lenses need at the packets' own times (the numbers over Logan and the
pets, the signs of a monster on him, the wakes, his own packets, the server's lines, the deaths, the first sightings).
The damage figures are `damage_review.review`'s, not recomputed. Pure functions turn the rows into the sections:

1. **Scorecard** (`scorecard`): seconds alive by level, damage and its telegraphed part an hour, each time he went
   under 50 % and 30 % with the signatures that took him there, potions, vet channels, deaths, kills.
2. **Positioning** (`positioning`), over the fighting seconds (a hostile in war mode within 12 of him): his distance
   to the nearest such hostile and to his nearest living pet, the seconds in front of his pets (a war-mode hostile
   within 7 of him, and he nearer to it than every pet is), the seconds inside a reach the scenario knows of an awake
   monster (`reaches`), and the
   seconds still there.
3. **Aggro** (`aggro_lens`): the monsters on Logan. Outlands sends no swing at us and names no caster of most
   spells, so "on Logan" is read from three signs, each named in the output: **by its swings** (a number on him that
   the damage review calls melee, the monster in war mode within its melee reach and animating in the second before),
   **by its bolts** (a moving effect from it at him, `threats.spell_on_us`; a lightning on him goes to the monster
   that last animated in spell reach), **closing on him: a guess** (it covered 2+ tiles toward him in 2 s while a pet
   was nearer to it and it got no nearer to that pet). A monster is on him from a sign until 3 s after its last, signs
   up to 10 s apart being one episode (`loop_hunt.SWING_RECENT_S`). Each episode is listed with what was seen in the
   5 s before it.
4. **Arrivals** (`arrivals`): the hostiles first seen 10+ tiles off already in war mode or running at us (not the
   ones Logan teleported in among), and every other player (a notoriety word and a letter, never a name) with the
   war-mode monsters that moved with them: a dragged pack.
5. **Tempo** (`tempo`): each second as fighting, walking, looting or channelling, or idle; kills a fighting minute;
   the longest idle stretches with the runner's log then.

`--compare-days N` adds a column to every table: the same measures over the user's own play by hand on the same
scenario and levels in the N days before (`dungeon_day.build_digest`, `source == 'manual'`); the digest replays those
days' captures whole, about half a minute a day. The moments and the lists stay this stretch's. `--moment` prints
only the timeline round that time: the world on each second (Logan, the hostiles within 14, the pets, the players)
and between the seconds every emote, number, effect, art, server line, packet of his and log line at its own time.
`--json` holds the sections and the rows, not the frames.

What the figures can't see (read them with this): no line of sight is computed anywhere, so "walked into its sight"
means "was the nearest of us when it woke"; a swing that misses leaves no number, and a spell that hits every one of
us at once still reads as a bolt at him; a monster's target is never in a packet, so every "on Logan" is inference
from the three signs, and a monster standing by a pet is taken to be hitting it; "in front of his pets" counts a
monster 7 tiles off like one 2 off (the bands and the moments say which); the kills of a `--window` (and of the hand
column) are the hostiles that died within 12 of him, whoever killed them; a player standing still among monsters is
not a dragged pack, and a pack that came into view more than 3 s behind its player is missed; the pets of a gray or
criminal player read as hostile monsters until the server's "(tame)" line for them arrives; `looting` is his lift
and drop packets (and the runner's 'looted' lines with `--task`, which the hand column lacks), so a corpse opened
and left is idle; a second he lay dead is no second of any lens.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import damage_review as dr  # noqa: E402

FIGHT_R = 12            # a hostile in war mode this near Logan: a fighting second, in every lens
FRAME_R = 18            # the hostiles a frame keeps: this near him (the view the server sends)
BANDS = ((0, 1), (2, 2), (3, 4), (5, 7))   # the distance bands of the positioning table; farther is "8+"
STILL_S = 3.0           # on one tile this long: standing still
GAP_S = 2.5             # frames no farther apart than this belong to one stretch
UNDER = (0.5, 0.3)      # the scorecard's low-hits marks, as shares of his maximum
TOOK_S = 5.0            # what took him under a mark: the numbers this long before
ON_S = 10.0             # signs of one monster this close together are one episode (loop_hunt.SWING_RECENT_S)
ON_TAIL_S = 3.0         # a monster stays on him this long after its last sign (a swing's period)
CLOSE_S = 2.0           # "closing on him": over this long...
CLOSE_TILES = 2         # ...it covered this many tiles toward his tile
BEFORE_S = 5.0          # what Logan did this long before an episode began
WAKE_S = 10.0           # a wake, a first sight or a pet's death this long before an episode is its beginning
TARGET_CTX_S = 4.0      # the skill or the pet command this long before a target is what the target answers
BESIDE_R = 2            # Logan this near a pet stands beside it; a monster this near a pet is on it
FRONT_R = 7             # "in front of his pets": a war-mode hostile this near him, nearer to him than every pet (one
#                         10 off with the pets 12 off it is a far monster, not a front: run review hunt-20261219-182310-3522)
ARRIVE_R = 10           # an arrival: first seen this far away or farther...
ARRIVE_S = 2.0          # ...already in war mode, or within this long...
ARRIVE_TILES = 4        # ...this many tiles nearer to where Logan stood
TRACK_S = 3.0           # a first sighting's track is kept this long
RESIGHT_S = 30.0        # out of view for less than this is the same visit, not a new arrival
JUMP_TILES = 5          # Logan's tile changing by more than this at once: a teleporter (sim/calibrate TELEPORT_TILES)
PACK_R = 6              # a dragged pack: war-mode monsters this near a player as they come into view...
PACK_S = 3.0            # ...that within this long...
PACK_MOVE = 2           # ...moved this many tiles the player's way, as the player did, and are still within PACK_R
PACK_HIT_S = 30.0       # a pack's number on Logan or a pet this long after its player's first sight
WALK_S = 2.0            # he moved this recently: walking
LOOT_S = 3.0            # a lift or a drop this recently: looting
CHANNEL_MAX_S = 10.0    # a channel with no 'You finish' line ends after this
KILL_R = 12             # a hostile that died this near him counts as a kill of the stretch
MOMENT_BEFORE_S, MOMENT_AFTER_S = 10.0, 3.0   # --moment's window round its time
MOMENT_R = 14           # ...and the hostiles it lists: this near Logan
GROUP_S = 0.5           # effects, art or steps of one kind this close in time are one timeline line
PRE_S = 12.0            # signs, wakes and his own packets are kept from this long before the window
TOP = 5                 # the longest stretches a lens lists
LIST_MAX = 30           # the rows of a list under a table; the rest are counted (all of them in --json)
OUR_PET = 2             # our pets: the mobiles with `pet` set and this notoriety
OURS = ("Logan Wolf", "Outland Dan")          # the user's characters: the only players ever named
NOTO = {1: "blue", 2: "green", 3: "gray", 4: "criminal", 5: "orange", 6: "red"}   # a player's notoriety word
WORST = ("green", "blue", "gray", "criminal", "orange", "red")   # ...the later the worse; a visit takes its worst
RAIDER = ("orange", "red")                    # the players the runner leaves for
POTION = ("You drink", "healing")             # the server's line for a heal potion: starts with, and holds
CHANNEL_BEGIN = ("You begin using veterinary supplies", "You begin applying")   # a vet (or bandage) channel begun
CHANNEL_END = ("You finish using veterinary supplies", "You finish applying")
LEAVE_LINE = re.compile(r"\bLEAVING\b|\bred\b")       # the runner's answer to a red in its log
KILL_LINE = re.compile(r"^killed (.+?) 0x[0-9A-Fa-f]+")
LOOT_LINE = re.compile(r"^(looted |leaving \d+ item)")
PET_SAY = re.compile(r"^all (kill|follow|guard|patrol|stay|stop|come)", re.I)   # his speech that is safe to print
SKILLS = {9: "Peacemaking", 15: "Discordance", 22: "Provocation", 21: "Hiding", 35: "Animal Taming", 39: "Veterinary",
          46: "Meditation"}                   # the skills his 0x12 packets name by number
BEGAN = ("walked into its sight before a pet did (a guess: he was the nearest of us when it woke)",
         "it came into view already awake", "sent a target or skill at it",
         "healed or stood beside the pet it was hitting", "the pet it fought died", "nothing seen")
HOWS = {"swings": "by its swings", "bolts": "by its bolts", "closing": "closing on him: a guess"}
STATES = ("fighting", "walking", "looting or channelling", "idle")


def hm(t) -> str:
    """Local HH:MM:SS of epoch t."""
    return datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S")


def band(d) -> str:
    """The positioning table's band of distance d: '0-1', '2', '3-4', '5-7' or '8+'."""
    for lo, hi in BANDS:
        if lo <= d <= hi:
            return str(lo) if lo == hi else f"{lo}-{hi}"
    return f"{BANDS[-1][1] + 1}+"


def war_near(f: dict, r: int = FIGHT_R) -> list[tuple[int, dict]]:
    """Frame f's hostiles in war mode within r of Logan as (distance, hostile), the nearest first."""
    out = [(dr.cheb(h["at"], f["at"]), h) for h in f["hostiles"] if h["war"]]
    return sorted((x for x in out if x[0] <= r), key=lambda x: x[0])


def fighting(f: dict) -> bool:
    """Whether frame f is a fighting second: a hostile in war mode within FIGHT_R of Logan."""
    return any(h["war"] and dr.cheb(h["at"], f["at"]) <= FIGHT_R for h in f["hostiles"])


def runs(frames: list[dict], marks: list) -> list[tuple[int, int]]:
    """The stretches of marked frames as (first index, last index): consecutive, no more than GAP_S apart."""
    out, start = [], None
    for i, m in enumerate(marks):
        if start is not None and (not m or frames[i]["t"] - frames[i - 1]["t"] > GAP_S):
            out.append((start, i - 1))
            start = None
        if m and start is None:
            start = i
    if start is not None:
        out.append((start, len(marks) - 1))
    return out


def per_hour(n, seconds) -> int:
    """n over `seconds`, an hour."""
    return round(n * 3600.0 / seconds) if seconds else 0


# ------------------------------------------------------------------ the capture side
def reaches(scenario: str | None) -> dict:
    """{monster type: [(what, tiles)]}: the reaches scenario `scenario` knows: `melee_observed.<type>.reach`, each
    `specials` entry's `radius` unless it is centred on its target, `ranged_observed.<type>`'s `range` / `all_r`
    (the farther), as aggro.melee_reach / aggro.shot_reach and damage_review.specials_of read them."""
    import aggro
    sc = next((s for s in aggro.scenarios() if s.get("name") == scenario), None) if scenario else None
    out = collections.defaultdict(list)
    if sc is None:
        return {}
    for k, v in (sc.get("melee_observed") or {}).items():
        if isinstance(v, dict) and v.get("reach"):
            out[k].append(("melee reach", int(v["reach"])))
    for k, sps in (sc.get("specials") or {}).items():
        for sp in sps if isinstance(sps, list) else ():
            if isinstance(sp, dict) and isinstance(sp.get("radius"), (int, float)) and sp.get("center") != "target":
                out[k].append((f"{sp.get('text') or sp.get('id') or sp.get('kind')} radius", int(sp["radius"])))
            if isinstance(sp, dict) and isinstance(sp.get("strike_r"), (int, float)):
                out[k].append((f"{sp.get('id') or sp.get('kind')} strike", int(sp["strike_r"])))
    for k, v in (sc.get("ranged_observed") or {}).items():
        if isinstance(v, dict) and (r := max(v.get("range") or 0, v.get("all_r") or 0)):
            out[k].append(("shot range", int(r)))
    return dict(out)


_SWING = None


def swing_reach(kind: str) -> int:
    """Tiles from which a number on Logan with a monster of `kind` animating is its swing (the 'swings' sign): its melee
    reach (aggro.melee_reach), or a special's `strike_r` that lands with its animation where farther (the voidfin's
    dive from 2: run review hunt-20261219-203304-a3c8, tools, its 2-off numbers missed as 'on Logan')."""
    import aggro
    global _SWING
    if _SWING is None:
        _SWING = {}
        for sc in aggro.scenarios():
            for k, sps in (sc.get("specials") or {}).items():
                for sp in sps if isinstance(sps, list) else ():
                    if isinstance(sp, dict) and isinstance(sp.get("strike_r"), (int, float)):
                        _SWING[k] = max(_SWING.get(k, 0), int(sp["strike_r"]))
    return max(1, aggro.melee_reach(kind), _SWING.get(kind, 0))


def scan(base: str, windows: list[tuple[float, float]], letters: dict | None = None, moment: float | None = None,
         only: set | None = None) -> dict:
    """One capture replayed once: the rows every lens reads, of the (since, until) stretches `windows` (in time
    order, apart). `only`: the (scenario, level) pairs to keep (the hand column's); `letters`: {a player's serial:
    letter}, shared by the captures of one review; `moment`: also the timeline rows round that time. Keys: frames,
    vitals [(t, hits, max)], numbers [{t, on, n, by}], signs [{t, s, how}], wakes, acts (Logan's own packets), lines
    [(t, text)], deaths, kills, sightings, kinds {serial: type}, names (the players' names, for `scrub`: never
    written out), timeline, snaps."""
    import aggro
    import dungeon_day
    import threats
    from replay import ReplayRuntime, iter_packets
    from world.parsers import parse_packet
    from world.runtime import C2S, S2C
    letters = {} if letters is None else letters
    now = [0.0]
    rt = ReplayRuntime(clock=lambda: now[0])
    st = rt.state
    out = {k: [] for k in ("frames", "vitals", "numbers", "signs", "wakes", "acts", "lines", "deaths", "kills",
                           "sightings", "timeline", "snaps")}
    seen = {}           # serial -> {r, at, war, sight}: the monsters and players in view now
    ident = {}          # serial -> (what its role was read from, role)
    roles, named, names, kinds, bodies = {}, set(), {}, {}, {}
    ours, pet_at, pet_died = {}, {}, {}
    last_anim = {}      # serial -> (t, action): a hostile's latest animation
    win = 0                                      # the window that holds t, or the next one
    since, until = windows[0]
    pos, place, tile_t, jump_t, hits, nxt = None, None, since, -1e9, None, since
    m_lo, m_hi = (moment - MOMENT_BEFORE_S, moment + MOMENT_AFTER_S) if moment is not None else (1e18, -1e18)
    snap_t = m_lo
    stop = max(windows[-1][1], m_hi + 0.01) if moment is not None else windows[-1][1]
    me = st.self

    def role(s, m):
        """'hostile' (a monster that may hurt him), 'player' or None, by threats.identify; the role read with the
        mobile's name known is the one the rows keep."""
        key = (m.name, m.graphic, m.notoriety, (m.flags or 0) & threats.FLAG_PLAYER_HINT, m.label_hue)
        got = ident.get(s)
        if got is not None and got[0] == key:
            return got[1]
        kind, player, _ = threats.identify({"graphic": m.graphic, "notoriety": m.notoriety, "flags": m.flags,
                                            "name": m.name, "label_hue": m.label_hue}, st.labels.get(s))
        r = "player" if player else "hostile" if kind == "monster" and m.notoriety in dr.HOSTILE else None
        ident[s] = (key, r)
        if m.name or s not in named:
            roles[s] = r
        if m.name:
            named.add(s)
            names[s], bodies[s] = m.name, m.graphic
            if r == "hostile":
                kinds[s] = dr.key(m.name)
        return r

    def pets_alive():
        return [m for s in ours if (m := st.mobiles.get(s)) is not None and m.x is not None and not m.dead]

    def note(t, s, here, rec):
        """A mobile's packet: its place among `seen`, its first sighting, its wake."""
        m = st.mobiles.get(s)
        if m is None or m.x is None or s == me.serial:
            return
        if m.pet:
            if m.notoriety == OUR_PET:
                ours[s], pet_at[s] = m.name or ours.get(s) or "a pet", [m.x, m.y]
            return
        r = role(s, m)
        if r is None:
            return
        war = bool((m.flags or 0) & dr.WAR_FLAG)
        tr = seen.get(s)
        if tr is None:
            tr = seen[s] = {"r": r, "at": (m.x, m.y), "war": None, "sight": None}
            if here:
                tr["sight"] = {"t": t, "s": s, "at": [m.x, m.y], "me": [me.x, me.y], "war": war,
                               "noto": NOTO.get(m.notoriety, "gray"), "left": None, "track": [],
                               "jump": t - jump_t <= ARRIVE_S}
                out["sightings"].append(tr["sight"])
        elif (sg := tr["sight"]) is not None:
            if t - sg["t"] <= TRACK_S and (m.x, m.y) != tr["at"]:
                sg["track"].append([round(t - sg["t"], 2), m.x, m.y])
            if war and t - sg["t"] <= 0.3:              # the flags come a packet after the first position
                sg["war"] = True
            word = NOTO.get(m.notoriety, "gray")
            if WORST.index(word) > WORST.index(sg["noto"]):
                sg["noto"] = word
        if r == "hostile" and war and tr["war"] is False and rec:
            d_pet = min((dr.cheb((p.x, p.y), (m.x, m.y)) for p in pets_alive()), default=None)
            out["wakes"].append({"t": t, "s": s, "at": [m.x, m.y], "d_me": dr.cheb((m.x, m.y), (me.x, me.y)),
                                 "d_pet": d_pet})
            if m_lo <= t <= m_hi:
                tl(t, "{} goes into war mode {} off Logan", s, dr.cheb((m.x, m.y), (me.x, me.y)))
        tr.update(r=r, at=(m.x, m.y), war=war if m.flags is not None else None)

    def tl(t, text, *args, num=None, group=None, g=None):
        """A timeline row; `args` that are serials are named at the end (the names come late). Rows of one `group`
        close in time print as one line, its 'GFX' the graphics `g` of them all."""
        out["timeline"].append({"t": t, "text": text, "args": args, "num": num, "group": group, "g": g})

    def off(xy):
        return dr.cheb(xy, (me.x, me.y))

    def beside(xy, r):
        """The serials of the hostiles in war mode within r of tile xy."""
        return [s for s, tr in seen.items() if tr["r"] == "hostile" and tr["war"] and dr.cheb(tr["at"], xy) <= r]

    def frame(t):
        hostiles, pets = [], []
        for s, m in st.mobiles.items():
            if s == me.serial or m.x is None:
                continue
            if m.pet:
                if m.notoriety == OUR_PET:
                    ours[s] = m.name or ours.get(s) or "a pet"
                    pet_at[s] = [m.x, m.y]
                    pets.append({"s": s, "at": [m.x, m.y], "hits": m.hits, "hits_max": m.hits_max,
                                 "dead": bool(m.dead)})
                continue
            if role(s, m) is None or (roles.get(s) == "hostile" and off((m.x, m.y)) > FRAME_R):
                continue
            hostiles.append({"s": s, "at": [m.x, m.y], "war": bool((m.flags or 0) & dr.WAR_FLAG),
                             "noto": NOTO.get(m.notoriety, "gray")})
        return {"t": t, "at": [me.x, me.y], "hits": me.hits, "hits_max": me.hits_max, "scenario": place[0],
                "level": place[1], "still_s": round(t - tile_t, 2), "hostiles": hostiles, "pets": pets}

    shots = collections.deque(maxlen=64)        # (t, source, target): moving effects from a hostile at one of us
    for t, d, _src, p in iter_packets(base, stop):
        while snap_t <= min(t, m_hi):            # the world as it stood on the second, before this packet
            if place is not None:
                out["snaps"].append({**frame(snap_t), "t": snap_t})
            snap_t += 1.0
        now[0] = t
        rt.feed_packet(d, p)
        if me.x is None or not p:
            rt.drain_events()
            continue
        while t >= until and win + 1 < len(windows):
            win += 1
            since, until = windows[win]
            nxt = since
        if (me.x, me.y, me.map) != pos:
            if pos is None or (me.x, me.y) != pos[:2]:
                tile_t = t
                if pos is None or me.map != pos[2] or dr.cheb((me.x, me.y), pos[:2]) > JUMP_TILES:
                    jump_t = t
                if m_lo <= t <= m_hi:
                    tl(t, "Logan steps to ({}, {})", me.x, me.y, group="step")
            pos = (me.x, me.y, me.map)
            pl = dungeon_day.place_of(*pos)
            place = None if pl is None else (pl[0] or pl[1], pl[2] or "-")
        known = place is not None and (only is None or place in only)
        inside = since <= t < until and known
        here = inside and (me.hits or 0) > 0                        # damage_review's seconds, to the second
        rec = since - PRE_S <= t < until and known
        mo = m_lo <= t <= m_hi
        if me.hits != hits:
            if inside:
                out["vitals"].append((t, me.hits, me.hits_max))
            if mo and hits is not None:
                tl(t, "Logan's hits {} -> {}", hits, me.hits)
            hits = me.hits
        pid = p[0]
        if d == S2C:
            if pid in (0x20, 0x77):
                note(t, int.from_bytes(p[1:5], "big"), here, rec)
            elif pid == 0x78:
                note(t, int.from_bytes(p[3:7], "big"), here, rec)
            elif pid == 0xC0 and (rec or mo):
                f = parse_packet(S2C, p)
                src, dst = f["source"], f["target"]
                if f["type"] == 0 and src in seen and (dst == me.serial or dst in ours):
                    shots.append((t, src, dst))
                landed, caster = threats.spell_on_us({"ev": "effect", **f}, me.serial)
                if landed and caster in seen and seen[caster]["r"] == "hostile":
                    out["signs"].append({"t": t, "s": caster, "how": "bolts"})
                elif landed and caster is None and f["type"] == 1:
                    # a lightning names no caster: the hostile that last animated in spell reach, not beside him
                    cast = [(a[0], s) for s, a in last_anim.items() if t - a[0] <= dr.SHOT_S and s in seen
                            and seen[s]["war"] and dr.MELEE_R < off(seen[s]["at"]) <= dr.CAST_R]
                    if cast:
                        out["signs"].append({"t": t, "s": max(cast)[1], "how": "bolts"})
                if mo:
                    g, hue = f"0x{f['graphic']:04X}", f["hue"]
                    if f["type"] == 1:
                        tl(t, "lightning on {}", src)
                    elif f["type"] == 3 and (src == me.serial or src in ours or src in seen):
                        tl(t, f"effect {g} hue {hue} on {{}}", src, group=("on", g, hue, src))
                    elif f["type"] == 2 and off((f["x"], f["y"])) <= MOMENT_R:
                        tl(t, f"effect(s) GFX hue {hue} on tiles {{}} off Logan", off((f["x"], f["y"])),
                           group=("at", hue), g=g)
                    elif f["type"] == 0 and src and dst:
                        if {src, dst} & ({me.serial} | set(ours)) or (src in seen and dst in seen):
                            tl(t, f"{{}} sends {g} at {{}}", src, dst, group=("shot", g, src, dst))
                    elif f["type"] == 0 and off((f["tx"], f["ty"])) <= MOMENT_R:
                        tl(t, f"effect(s) GFX hue {hue} " + ("from {} " if src else "{}") + "flying to tiles {} off "
                           "Logan", src or "", off((f["tx"], f["ty"])), group=("to", hue, src), g=g)
        elif d == C2S and pid == 0x05 and rec:
            s = int.from_bytes(p[1:5], "big")
            if s in seen and seen[s]["r"] == "hostile":
                out["acts"].append({"t": t, "what": "attack", "s": s})
        for e in rt.drain_events():
            ev = e["ev"]
            if ev in ("prune", "delete"):
                s = e["serial"]
                tr = seen.pop(s, None)
                if tr is None:
                    continue
                if tr["sight"] is not None:
                    tr["sight"]["left"] = t
                if ev == "prune" and e["why"] == "dead" and tr["r"] == "hostile" and inside \
                        and off(tr["at"]) <= KILL_R:
                    out["kills"].append({"t": t, "s": s, "at": list(tr["at"]), "d": off(tr["at"])})
                    if mo:
                        tl(t, "{} dies {} off Logan", s, off(tr["at"]))
                continue
            if not (rec or mo):
                continue
            if ev in ("speech_heard", "damage"):
                s = e["serial"]
                if ev == "damage":
                    n = int(e.get("amount") or 0)
                    is_dmg = n > 0
                else:
                    text = e["text"] or ""
                    is_dmg = text[:1] == "-" and text[1:].isdigit()
                    n = int(text[1:]) if is_dmg else 0
                if is_dmg:
                    if s == me.serial or s in ours:
                        at = (me.x, me.y) if s == me.serial else tuple(pet_at.get(s) or (me.x, me.y))
                        m = st.mobiles.get(s)
                        if m is not None and m.x is not None:
                            at = (m.x, m.y)
                        by = set(beside(at, dr.MELEE_R)) | {a for u, a, b in shots if b == s and t - u <= dr.SHOT_S}
                        if inside:
                            out["numbers"].append({"t": t, "on": "Logan" if s == me.serial else ours[s], "n": n,
                                                   "by": sorted(by)})
                        if s == me.serial and rec:
                            for h in beside(at, FIGHT_R):
                                a = last_anim.get(h)
                                if a is not None and t - a[0] <= dr.MELEE_S and off(seen[h]["at"]) \
                                        <= swing_reach(kinds.get(h, "")):
                                    out["signs"].append({"t": t, "s": h, "how": "swings"})
                        if mo:
                            tl(t, f"-{n} on {{}}", s, num=n if s == me.serial else None)
                    elif mo and s in seen and off(seen[s]["at"]) <= MOMENT_R:
                        tl(t, f"-{n} on {{}}", s)
                elif e["serial"] in dr.SYSTEM and text:
                    if inside:
                        out["lines"].append((t, text))
                    if mo:
                        tl(t, "line: " + text[:140].replace("{", "(").replace("}", ")"))
                elif mo and s in seen and seen[s]["r"] == "hostile" and text.startswith("*") and text.endswith("*"):
                    tl(t, "{} says " + text.replace("{", "(").replace("}", ")") + " {} off Logan", s,
                       off(seen[s]["at"]))
            elif ev == "swing" and e["defender"] == me.serial and e["attacker"] in seen:
                out["signs"].append({"t": t, "s": e["attacker"], "how": "swings"})
            elif ev == "animation" and e["serial"] in seen and seen[e["serial"]]["r"] == "hostile":
                last_anim[e["serial"]] = (t, e["action"])
                if mo and off(seen[e["serial"]]["at"]) <= MOMENT_R:
                    tl(t, f"{{}} animates (action {e['action']}) {{}} off Logan", e["serial"],
                       off(seen[e["serial"]]["at"]))
            elif ev == "target_response":
                s = e["serial"]
                on = "self" if s == me.serial else "pet" if s in ours else \
                    "hostile" if s in seen and seen[s]["r"] == "hostile" else \
                    "other" if s else "cancel" if e["x"] >= 0xFFFF else "ground"
                if on != "cancel":
                    out["acts"].append({"t": t, "what": "target", "s": s if on in ("pet", "hostile") else None,
                                        "on": on})
                if mo:
                    tl(t, "Logan cancels a target" if on == "cancel" else "Logan sends a target at {}",
                       s if on in ("pet", "hostile", "self") or s in seen else f"the ground ({e['x']}, {e['y']})"
                       if on == "ground" else "an item")
            elif ev == "command" and e["type"] == 0x24:
                sk = (e["text"] or "").split(" ")[0]
                name = SKILLS.get(int(sk), f"skill {sk}") if sk.isdigit() else "a skill"
                out["acts"].append({"t": t, "what": "skill", "text": name})
                if mo:
                    tl(t, f"Logan uses {name}")
            elif ev in ("spell_cast", "command") and (ev == "spell_cast" or e["type"] == 0x56):
                out["acts"].append({"t": t, "what": "spell", "text": "a spell"})
                if mo:
                    tl(t, "Logan casts a spell")
            elif ev == "speech":
                said = (e["text"] or "").strip()
                text = f"'{said}'" if PET_SAY.match(said) else "something"
                out["acts"].append({"t": t, "what": "say", "text": text})
                if mo:
                    tl(t, f"Logan says {text}")
            elif ev in ("lift", "drop"):
                out["acts"].append({"t": t, "what": ev})
                if mo and ev == "lift":
                    tl(t, "Logan lifts an item", group="lift")
            elif ev == "dclick" and e["serial"] in seen and seen[e["serial"]]["r"] == "hostile":
                out["acts"].append({"t": t, "what": "attack", "s": e["serial"]})
            elif ev == "death" and inside:
                out["deaths"].append({"t": t, "who": "Logan", "s": None, "at": [me.x, me.y]})
                if mo:
                    tl(t, "Logan dies")
            elif ev == "pet_status" and e["dead"] and e["serial"] in ours and inside \
                    and t - pet_died.get(e["serial"], -1e9) > 5.0:
                pet_died[e["serial"]] = t
                out["deaths"].append({"t": t, "who": ours[e["serial"]], "s": e["serial"],
                                      "at": pet_at.get(e["serial"])})
                if mo:
                    tl(t, "{} dies", e["serial"])
            elif ev == "item_seen" and mo:
                it = st.items.get(e.get("serial"))
                if it is not None and getattr(it, "x", None) is not None and it.container in (None, 0) \
                        and (it.hue or 0) != 0 and off((it.x, it.y)) <= MOMENT_R:
                    tl(t, f"art GFX hue {it.hue} put down on tiles {{}} off Logan", off((it.x, it.y)),
                       group=("art", it.hue), g=f"0x{e.get('graphic') or 0:04X}")
        if t >= nxt:
            nxt = t + 1.0
            if here:
                out["frames"].append(frame(t))

    def label(s):
        if s == me.serial:
            return "Logan"
        if s in ours:
            return ours[s]
        if roles.get(s) == "hostile":
            return kinds.get(s) or "a monster"
        if roles.get(s) == "player":
            return f"a {NOTO.get(getattr(st.mobiles.get(s), 'notoriety', None), 'gray')} player " \
                   f"{letters.setdefault(s, letter(len(letters)))}"
        return "a mobile"

    def split(f):
        """A frame's raw mobiles as its hostiles (typed) and players (lettered), by the roles the names gave."""
        raw = f.pop("hostiles")
        f["hostiles"] = [{"s": h["s"], "kind": kinds.get(h["s"]) or "a monster", "at": h["at"], "war": h["war"]}
                         for h in raw if roles.get(h["s"]) == "hostile"]
        f["players"] = [{"who": letters.setdefault(h["s"], letter(len(letters))), "noto": h["noto"], "at": h["at"]}
                        for h in raw if roles.get(h["s"]) == "player"]
        for p in f["pets"]:
            p["name"] = ours.get(p["s"], "a pet")

    for sg in out["sightings"]:                  # the letters go in the order the players came into view
        if roles.get(sg["s"]) == "player":
            letters.setdefault(sg["s"], letter(len(letters)))
    for f in out["frames"] + out["snaps"]:
        split(f)
    hostile = {s for s, r in roles.items() if r == "hostile"}
    sights = []
    for sg in out["sightings"]:
        r = roles.get(sg["s"])
        if r == "hostile":
            sights.append({**sg, "role": "hostile", "kind": kinds.get(sg["s"]) or "a monster"})
        elif r == "player":
            sights.append({**sg, "role": "player", "who": letters.setdefault(sg["s"], letter(len(letters))),
                           "s": None})
    out["sightings"] = sights
    out["signs"] = [s for s in out["signs"] if s["s"] in hostile]
    out["wakes"] = [w for w in out["wakes"] if w["s"] in hostile]
    for k in out["kills"]:
        k["kind"] = kinds.get(k["s"]) or "a monster"
    out["kills"] = [k for k in out["kills"] if k["s"] in hostile]
    for n in out["numbers"]:
        n["by"] = [s for s in n["by"] if s in hostile]
    for row in out["timeline"]:
        row["text"] = row.pop("text").format(*(label(a) if isinstance(a, int) and a > 0xFFFF else a
                                               for a in row.pop("args")))
        if isinstance(row["group"], tuple):
            row["group"] = "/".join(str(label(g) if isinstance(g, int) and g > 0xFFFF else g) for g in row["group"])
    out["kinds"] = {s: k for s, k in kinds.items() if s in hostile}
    out["names"] = {n for s, n in names.items() if roles.get(s) == "player"
                    or (roles.get(s) is None and bodies.get(s) in threats.HUMAN_BODIES and not dr.creature(n))}
    out["names"] -= set(ours.values()) | set(OURS)
    return out


def letter(n: int) -> str:
    """The n-th player's letter: A..Z, then AA, AB, ..."""
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def melee_signs(signs: list[dict], incidents: list[dict]) -> list[dict]:
    """The signs without the 'swings' the damage review doesn't call melee: a tick, a cue's or a ground mechanic's
    number landing while a monster swings at the pet beside him is no swing at Logan."""
    melee = [i["t"] for i in incidents if i.get("cls") == "melee" or i.get("strike")]   # the voidfin's dive strike too
    return [s for s in signs if s["how"] != "swings" or any(abs(s["t"] - t) < 0.02 for t in melee)]


# ------------------------------------------------------------------ 1. scorecard
def dips(vitals: list, mark: float) -> list[dict]:
    """Each time Logan's hits went from at or over `mark` of his maximum to under it: {t, hits, hits_max, low: the
    lowest before he was back over}."""
    out, under = [], False
    for t, h, mx in vitals:
        if h is None or not mx:
            continue
        if h < mark * mx:
            if not under:
                out.append({"t": t, "hits": h, "hits_max": mx, "low": h})
            out[-1]["low"] = min(out[-1]["low"], h)
            under = True
        else:
            under = False
    return out


def took(incidents: list[dict], t: float) -> list[list]:
    """[signature, damage] of the numbers on Logan in the TOOK_S before t, the most damage first."""
    c = collections.Counter()
    for i in incidents:
        if t - TOOK_S <= i["t"] <= t + 0.3:
            c[i.get("sig") or "unknown"] += i["n"]
    return [list(x) for x in c.most_common()]


def scorecard(frames: list[dict], vitals: list, dmg: dict, incidents: list[dict], lines: list, deaths: list[dict],
              kills: list[dict], log: list | None = None) -> dict:
    """The stretch's headline figures: `dmg` is damage_review's summary (its seconds divide every rate), `log` the
    runner's lines when there is a task (its 'killed' lines are then the kills)."""
    secs = dmg["seconds"] if frames or dmg["damage"] else 0
    lows = [(h / mx, t, h, mx) for t, h, mx in vitals if h is not None and mx] \
        + [(f["hits"] / f["hits_max"], f["t"], f["hits"], f["hits_max"]) for f in frames if f["hits_max"]]
    low = min(lows, default=None)
    potions = sum(1 for _, x in lines if x.startswith(POTION[0]) and POTION[1] in x)
    vet = sum(1 for _, x in lines if x.startswith(CHANNEL_BEGIN))
    pets = collections.defaultdict(list)
    for d in deaths:
        if d["who"] != "Logan":
            pets[d["who"]].append(d["t"])
    logged = None if log is None else [(t, m.group(1)) for t, ln in log if (m := KILL_LINE.match(ln))]
    return {"seconds": secs, "by_place": dmg["by_place"] if secs else {}, "damage": dmg["damage"],
            "numbers": dmg["numbers"], "per_hour": dmg["per_hour"], "telegraphed": dmg["telegraphed"],
            "telegraphed_per_hour": dmg["telegraphed_per_hour"],
            "low": None if low is None else {"t": low[1], "hits": low[2], "hits_max": low[3]},
            "under": {f"{round(m * 100)}": [{**d, "took": took(incidents, d["t"])} for d in dips(vitals, m)]
                      for m in UNDER},
            "potions": potions, "potions_per_hour": per_hour(potions, secs), "vet": vet,
            "vet_per_hour": per_hour(vet, secs),
            "deaths": [d["t"] for d in deaths if d["who"] == "Logan"], "pet_deaths": dict(pets),
            "kills_log": None if logged is None else len(logged),
            "kills_log_per_hour": None if logged is None else per_hour(len(logged), secs),
            "kills_seen": len(kills), "kills_seen_per_hour": per_hour(len(kills), secs)}


# ------------------------------------------------------------------ 2. positioning
def positioning(frames: list[dict], reach: dict | None = None) -> dict:
    """Where Logan stood in the fighting seconds: the bands of his distance to the nearest war-mode hostile and to
    his nearest living pet, the seconds in front of his pets, inside a known reach (`reach`: {type: [(what, tiles)]})
    and still there, and the TOP longest stretches in front or still in a reach."""
    reach = reach or {}
    to_host, to_pet = collections.Counter(), collections.Counter()
    in_reach, front_m, still_m = {}, [], []
    n = front = no_pet = any_reach = still_reach = 0
    for f in frames:
        war = war_near(f)
        front_m.append(None)
        still_m.append(None)
        if not war:
            continue
        n += 1
        to_host[band(war[0][0])] += 1
        pets = [p for p in f["pets"] if not p["dead"]]
        d_pet = min((dr.cheb(p["at"], f["at"]) for p in pets), default=None)
        to_pet["none in view" if d_pet is None else band(d_pet)] += 1
        ahead = [(d, h) for d, h in war if d <= FRONT_R and all(d < dr.cheb(p["at"], h["at"]) for p in pets)]
        if ahead:
            front += 1
            no_pet += not pets
            d, h = ahead[0]
            near = min((dr.cheb(p["at"], h["at"]) for p in pets), default=None)
            front_m[-1] = f"{h['kind']} {d} off him, " + ("no living pet in view" if near is None else
                                                          f"the nearest pet {near} off it")
        inside = {}
        for d, h in war:
            for what, r in reach.get(h["kind"], ()):
                if d <= r:
                    inside.setdefault((h["kind"], what, r), d)
        still = f["still_s"] >= STILL_S
        for k, d in inside.items():
            row = in_reach.setdefault(k, {"kind": k[0], "what": k[1], "r": k[2], "seconds": 0, "still_s": 0})
            row["seconds"] += 1
            row["still_s"] += still
        if inside:
            any_reach += 1
            if still:
                still_reach += 1
                k, d = min(inside.items(), key=lambda x: x[1])
                still_m[-1] = f"{k[0]}'s {k[1]} {k[2]}, {d} off it"
    moments = []
    for marks, what in ((front_m, "in front of the pets"), (still_m, "still inside a reach")):
        for a, b in runs(frames, marks):
            moments.append({"t": frames[a]["t"], "seconds": b - a + 1, "at": frames[a]["at"],
                            "what": f"{what}: {marks[a]}"})
    moments.sort(key=lambda m: (-m["seconds"], m["t"]))
    return {"seconds": n, "to_hostile": dict(to_host), "to_pet": dict(to_pet), "front_s": front,
            "front_no_pet_s": no_pet, "reach_s": any_reach, "still_reach_s": still_reach,
            "reach": sorted(in_reach.values(), key=lambda r: -r["seconds"]), "moments": moments[:TOP]}


# ------------------------------------------------------------------ 3. aggro
def closing(frames: list[dict]) -> list[dict]:
    """The 'closing' signs, from the frames alone: {t, s, how} for a hostile in war mode at both ends of CLOSE_S that
    covered CLOSE_TILES or more toward the tile Logan stands on (within FIGHT_R of him now), while a living pet was
    nearer to it than Logan was and it got no nearer to any such pet."""
    out = []
    for i, f in enumerate(frames):
        j = i - 1
        while j >= 0 and f["t"] - frames[j]["t"] < CLOSE_S - 0.25:
            j -= 1
        if j < 0 or f["t"] - frames[j]["t"] > CLOSE_S + 1.0:
            continue
        g = frames[j]
        was = {h["s"]: h for h in g["hostiles"]}
        pets_was = {p["s"]: p["at"] for p in g["pets"] if not p["dead"]}
        pets_now = {p["s"]: p["at"] for p in f["pets"] if not p["dead"]}
        for h in f["hostiles"]:
            o = was.get(h["s"])
            if o is None or not (h["war"] and o["war"]) or dr.cheb(h["at"], f["at"]) > FIGHT_R \
                    or dr.cheb(o["at"], f["at"]) - dr.cheb(h["at"], f["at"]) < CLOSE_TILES:
                continue
            nearer = [s for s, at in pets_was.items() if dr.cheb(o["at"], at) < dr.cheb(o["at"], g["at"])]
            if nearer and not any(s in pets_now and dr.cheb(h["at"], pets_now[s]) < dr.cheb(o["at"], pets_was[s])
                                  for s in nearer):
                out.append({"t": f["t"], "s": h["s"], "how": "closing"})
    return out


def on_him(frames: list[dict], signs: list[dict]) -> list[dict]:
    """For each frame, {serial: (the signs' hows, the episode's first sign's time)} of the monsters on Logan then: in
    war mode in the frame, between a sign and ON_TAIL_S after the last of its signs no more than ON_S apart."""
    spans = collections.defaultdict(list)       # serial -> [[first, last, hows]]
    for sg in sorted(signs, key=lambda s: s["t"]):
        sp = spans[sg["s"]]
        if sp and sg["t"] - sp[-1][1] <= ON_S:
            sp[-1][1] = sg["t"]
            sp[-1][2].add(sg["how"])
        else:
            sp.append([sg["t"], sg["t"], {sg["how"]}])
    out = []
    for f in frames:
        on = {}
        for h in f["hostiles"]:
            if h["war"]:
                for a, b, hows in spans.get(h["s"], ()):
                    if a <= f["t"] <= b + ON_TAIL_S:
                        on[h["s"]] = (hows, a)
                        break
        out.append(on)
    return out


def how_began(first: float, s: int, frames: list[dict], times: list[float], wakes=(), acts=(), deaths=(), lines=(),
              sightings=()) -> list[str]:
    """What was seen before monster `s` came on Logan at `first`: every BEGAN class that holds, ['nothing seen'] for
    none. The wake, the first sight and the pet's death are looked for WAKE_S before, Logan's own acts BEFORE_S."""
    out = []
    lo, hi = first - BEFORE_S, first + 0.5
    span = frames[bisect.bisect_left(times, lo):bisect.bisect_right(times, hi)]

    def at_pet(f, pet=None):
        """Whether `s` stands within BESIDE_R of a living pet (or of pet `pet`, alive or dead) in frame f; the pet."""
        h = next((h for h in f["hostiles"] if h["s"] == s), None)
        if h is None:
            return None
        return next((p for p in f["pets"] if (p["s"] == pet if pet is not None else not p["dead"])
                     and dr.cheb(p["at"], h["at"]) <= BESIDE_R), None)

    if any(w["s"] == s and first - WAKE_S <= w["t"] <= hi and (w["d_pet"] is None or w["d_me"] < w["d_pet"])
           for w in wakes):
        out.append(BEGAN[0])
    if any(g.get("s") == s and g["war"] and first - WAKE_S <= g["t"] <= hi for g in sightings):
        out.append(BEGAN[1])
    if any(a.get("s") == s and a["what"] in ("target", "attack") and lo <= a["t"] <= hi for a in acts):
        out.append(BEGAN[2])
    on_pet = [(f, p) for f in span if (p := at_pet(f)) is not None]
    healed = any(lo <= t <= hi and x.startswith(CHANNEL_BEGIN) for t, x in lines) \
        or any(a.get("on") == "pet" and lo <= a["t"] <= hi for a in acts)
    if on_pet and (healed or any(dr.cheb(f["at"], p["at"]) <= BESIDE_R for f, p in on_pet)):
        out.append(BEGAN[3])
    for d in deaths:
        if d["who"] != "Logan" and first - WAKE_S <= d["t"] <= hi and any(
                at_pet(f, d["s"]) for f in frames[bisect.bisect_left(times, d["t"] - 3.0):
                                                  bisect.bisect_right(times, d["t"] + 1.0)]):
            out.append(BEGAN[4])
            break
    return out or [BEGAN[5]]


def aggro_lens(frames: list[dict], signs: list[dict], wakes=(), acts=(), deaths=(), lines=(), sightings=()) -> dict:
    """The monsters on Logan: the fighting seconds with 0, 1, 2, 3+ on him, the seconds and episodes by type, each
    episode ({t, end, seconds, s, kind, how, began}) and what the episodes began with. `signs`: the capture's (swings
    the damage review calls melee, bolts); the frames' own 'closing' signs are added here."""
    on = on_him(frames, list(signs) + closing(frames))
    times = [f["t"] for f in frames]
    count, outside, open_, episodes = collections.Counter(), 0, {}, []
    for i, (f, o) in enumerate(zip(frames, on)):
        if fighting(f):
            count[str(min(len(o), 3)) + ("+" if len(o) >= 3 else "")] += 1
        elif o:
            outside += 1
        for s, (hows, first) in o.items():
            ep = open_.get(s)
            if ep is None or f["t"] - ep["end"] > GAP_S:
                h = next(h for h in f["hostiles"] if h["s"] == s)
                ep = open_[s] = {"t": f["t"], "end": f["t"], "seconds": 0, "s": s, "kind": h["kind"], "how": set(),
                                 "first": max(first, f["t"] - 1.0), "at": f["at"], "d": dr.cheb(h["at"], f["at"])}
                episodes.append(ep)
            ep["end"] = f["t"]
            ep["seconds"] += 1
            ep["how"] |= hows
    types, begun = {}, collections.Counter()
    for ep in episodes:
        ep["how"] = [h for h in HOWS if h in ep["how"]]
        ep["began"] = how_began(ep["first"], ep["s"], frames, times, wakes, acts, deaths, lines, sightings)
        begun.update(ep["began"])
        row = types.setdefault(ep["kind"], {"kind": ep["kind"], "seconds": 0, "episodes": 0,
                                            "how": collections.Counter()})
        row["seconds"] += ep["seconds"]
        row["episodes"] += 1
        row["how"].update(ep["how"])
    for row in types.values():
        row["how"] = dict(row["how"])
    kinds = {h["s"]: h["kind"] for f in frames for h in f["hostiles"]}
    moments = []
    for a, b in runs(frames, [len(o) >= 2 for o in on]):
        who = collections.Counter(kinds[s] for o in on[a:b + 1] for s in o)
        most = max(len(o) for o in on[a:b + 1])
        moments.append({"t": frames[a]["t"], "seconds": b - a + 1, "at": frames[a]["at"],
                        "what": f"{most} on him at once: " + ", ".join(sorted(who))})
    for ep in sorted(episodes, key=lambda e: (-e["seconds"], e["t"]))[:TOP]:
        moments.append({"t": ep["t"], "seconds": ep["seconds"], "at": ep["at"],
                        "what": f"{ep['kind']} {on_label(ep['how'])}, {ep['d']} off him at the start; before it: "
                                + "; ".join(ep["began"])})
    return {"seconds": sum(count.values()), "on": {k: count.get(k, 0) for k in ("0", "1", "2", "3+")},
            "outside_s": outside, "episodes": episodes, "types": sorted(types.values(), key=lambda r: -r["seconds"]),
            "began": {k: begun[k] for k in BEGAN if begun[k]}, "moments": moments}


def on_label(hows) -> str:
    """'on Logan (by its swings / closing on him: a guess)' for an episode's signs."""
    return "on Logan (" + " / ".join(HOWS[h] for h in HOWS if h in hows) + ")"


# ------------------------------------------------------------------ 4. arrivals
def pack_of(frames: list[dict], times: list[float], who: str, t0: float) -> tuple[int, list[dict]]:
    """(the hostiles in war mode within PACK_R of player `who` in the PACK_S after t0, those of them that moved with
    the player: [{s, kind}]). Moving with: the player and the monster each covered PACK_MOVE or more tiles, the same
    way, and the monster is still within PACK_R of the player at the end."""
    span = [(f, p) for f in frames[bisect.bisect_left(times, t0 - 0.01):bisect.bisect_right(times, t0 + PACK_S + 1.0)]
            if (p := next((p for p in f["players"] if p["who"] == who), None)) is not None]
    track = {}
    for f, p in span:
        for h in f["hostiles"]:
            if h["s"] in track:
                track[h["s"]][2] = h["at"]
            elif h["war"] and dr.cheb(h["at"], p["at"]) <= PACK_R:
                track[h["s"]] = [h["kind"], h["at"], h["at"]]
    if len(span) < 2:
        return len(track), []
    pa, pb = span[0][1]["at"], span[-1][1]["at"]
    px, py = pb[0] - pa[0], pb[1] - pa[1]
    pack = [{"s": s, "kind": kind} for s, (kind, a, b) in track.items()
            if dr.cheb(pa, pb) >= PACK_MOVE and dr.cheb(a, b) >= PACK_MOVE and dr.cheb(b, pb) <= PACK_R
            and (b[0] - a[0]) * px + (b[1] - a[1]) * py > 0]
    return len(track), pack


def arrivals(frames: list[dict], sightings: list[dict], numbers=(), log: list | None = None) -> dict:
    """What came from off screen: `monsters` ({t, kind, d, war, covered, at}: first seen ARRIVE_R or more off in war
    mode, or covering ARRIVE_TILES toward where Logan stood in ARRIVE_S; not the ones he teleported in among, the
    sightings marked `jump`) and `players` (one row a visit: {t, who, noto, d, in_view_s, near_war, pack, hit,
    left_by_then, react_s}); a sighting within RESIGHT_S of the same mobile's leaving is the same visit. `log`: the
    runner's lines, for its answer to a red or orange player."""
    times = [f["t"] for f in frames]
    end = frames[-1]["t"] if frames else 0.0
    monsters, visits, last = [], [], {}
    for sg in sorted(sightings, key=lambda g: g["t"]):
        key = sg["s"] if sg["role"] == "hostile" else sg["who"]
        prev, last[key] = last.get(key), sg
        again = prev is not None and prev["left"] is not None and sg["t"] - prev["left"] < RESIGHT_S
        if sg["role"] == "player":
            if again and visits and (v := next((v for v in reversed(visits) if v["who"] == sg["who"]), None)):
                v["left"] = sg["left"]
                v["noto"] = max(v["noto"], sg["noto"], key=WORST.index)
            else:
                visits.append({"t": sg["t"], "who": sg["who"], "noto": sg["noto"],
                               "d": dr.cheb(sg["at"], sg["me"]), "left": sg["left"]})
            continue
        d = dr.cheb(sg["at"], sg["me"])
        if again or d < ARRIVE_R or sg.get("jump"):      # after his own teleport he came to it, not it to us
            continue
        covered = d - min((dr.cheb(xy, sg["me"]) for dt, *xy in sg["track"] if dt <= ARRIVE_S), default=d)
        if sg["war"] or covered >= ARRIVE_TILES:
            monsters.append({"t": sg["t"], "kind": sg["kind"], "d": d, "war": bool(sg["war"]),
                             "covered": max(covered, 0), "at": sg["at"]})
    players = []
    for v in visits:
        near, pack = pack_of(frames, times, v["who"], v["t"])
        ids = {m["s"] for m in pack}
        hit = next(({"t": n["t"], "on": n["on"], "n": n["n"]} for n in numbers
                    if v["t"] <= n["t"] <= v["t"] + PACK_HIT_S and ids & set(n["by"])), None)
        then = hit["t"] if hit else v["t"] + PACK_HIT_S
        row = {"t": v["t"], "who": v["who"], "noto": v["noto"], "d": v["d"],
               "in_view_s": round((v["left"] if v["left"] is not None else max(end, v["t"])) - v["t"]),
               "still_in_view": v["left"] is None, "near_war": near, "pack": len(pack),
               "pack_kinds": sorted(m["kind"] for m in pack), "hit": hit,
               "left_by_then": v["left"] is not None and v["left"] <= then, "react_s": None, "react_line": None}
        if v["noto"] in RAIDER and log is not None:
            nxt = next(((t, ln) for t, ln in log if t >= v["t"] - 1.0 and LEAVE_LINE.search(ln)), None)
            if nxt is not None:
                row.update(react_s=round(max(nxt[0] - v["t"], 0)), react_line=nxt[1])
        players.append(row)
    moments = [{"t": p["t"], "seconds": p["in_view_s"], "at": None,
                "what": f"a {p['noto']} player {p['who']} {p['d']} off"
                        + (f" with {p['pack']} war-mode monster(s) moving with them ({', '.join(p['pack_kinds'])})"
                           if p["pack"] else "")
                        + (f"; -{p['hit']['n']} on {p['hit']['on']} with one of them beside "
                           f"{round(p['hit']['t'] - p['t'])} s later (a guess), the player "
                           f"{'gone' if p['left_by_then'] else 'still in view'} by then" if p["hit"] else "")
                        + (f"; the runner's next 'LEAVING' / 'red' line {p['react_s']} s later"
                           if p["react_s"] is not None else "; no 'LEAVING' / 'red' line in the runner's log after"
                           if p["noto"] in RAIDER and log is not None else "")}
               for p in players if p["pack"] or p["noto"] in RAIDER]
    return {"monsters": monsters, "players": players, "moments": moments}


# ------------------------------------------------------------------ 5. tempo
def tempo(frames: list[dict], lines=(), acts=(), kills: int = 0, log: list | None = None, seen: int = 0) -> dict:
    """Each frame as fighting (a war-mode hostile within FIGHT_R), else walking (he moved within WALK_S), else looting
    or channelling (a lift or drop within LOOT_S, the runner's 'looted' line, between a 'You begin' and a 'You
    finish' line), else idle: the seconds of each, `kills` (the runner's 'killed' lines, or the hostiles seen dying)
    and `seen` (the hostiles seen dying near him) a fighting minute, and the TOP longest idle stretches with the
    runner's lines then."""
    loot = sorted([a["t"] for a in acts if a["what"] in ("lift", "drop")]
                  + [t for t, ln in log or () if LOOT_LINE.match(ln)])
    spans, begun = [], None
    for t, x in lines:
        if x.startswith(CHANNEL_BEGIN):
            if begun is not None:
                spans.append((begun, min(t, begun + CHANNEL_MAX_S)))
            begun = t
        elif x.startswith(CHANNEL_END) and begun is not None:
            spans.append((begun, min(t, begun + CHANNEL_MAX_S)))
            begun = None
    if begun is not None:
        spans.append((begun, begun + CHANNEL_MAX_S))
    split, states = collections.Counter(), []
    for f in frames:
        t = f["t"]
        i = bisect.bisect_right(loot, t + 1.0)
        if fighting(f):
            s = "fighting"
        elif f["still_s"] < WALK_S:
            s = "walking"
        elif (i and loot[i - 1] > t - LOOT_S) or any(a <= t <= b for a, b in spans):
            s = "looting or channelling"
        else:
            s = "idle"
        states.append(s)
        split[s] += 1
    idle = sorted(runs(frames, [s == "idle" for s in states]), key=lambda r: (r[0] - r[1], r[0]))[:TOP]
    fight_min = split["fighting"] / 60.0
    return {"seconds": len(frames), "split": {s: split.get(s, 0) for s in STATES}, "kills": kills,
            "kills_per_fight_min": round(kills / fight_min, 2) if fight_min else None, "seen": seen,
            "seen_per_fight_min": round(seen / fight_min, 2) if fight_min else None,
            "idle": [{"t": frames[a]["t"], "seconds": b - a + 1, "at": frames[a]["at"],
                      "log": [f"{hm(t)} {ln}" for t, ln in log or ()
                              if frames[a]["t"] - 1.0 <= t <= frames[b]["t"] + 1.0]} for a, b in idle]}


# ------------------------------------------------------------------ the review
def collect(logs: str, windows: list[tuple], letters: dict, only: set | None = None,
            moment: float | None = None) -> dict:
    """The rows (`scan`) of every (since, until, tag) of `windows`, merged in time order: one replay a capture."""
    rows, by_tag = None, collections.defaultdict(list)
    for since, until, tag in windows:
        by_tag[tag].append((since, until))
    for tag, spans in by_tag.items():
        try:
            got = scan(os.path.join(logs, f"session_{tag}"), sorted(spans), letters, moment, only)
        except (ValueError, OSError) as e:           # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        if rows is None:
            rows = got
            continue
        for k, v in got.items():
            if isinstance(v, list):
                rows[k] += v
            else:
                rows[k].update(v)
    if rows is None:
        rows = {k: [] for k in ("frames", "vitals", "numbers", "signs", "wakes", "acts", "lines", "deaths", "kills",
                                "sightings", "timeline", "snaps")} | {"kinds": {}, "names": set()}
    for k, v in rows.items():
        if isinstance(v, list):
            v.sort(key=lambda r: r["t"] if isinstance(r, dict) else r[0])
    return rows


def build(rows: dict, dmg: dict, incidents: list[dict], log: list | None = None) -> dict:
    """The five sections of one column from its rows, damage_review's summary and incidents, and the runner's log
    lines (None without a task)."""
    frames = rows["frames"]
    reach = {}
    for sc in sorted({f["scenario"] for f in frames}):
        for kind, rs in reaches(sc).items():
            reach.setdefault(kind, []).extend(rs)
    card = scorecard(frames, rows["vitals"], dmg, incidents, rows["lines"], rows["deaths"], rows["kills"], log)
    kills = card["kills_log"] if card["kills_log"] is not None else card["kills_seen"]
    return {"scorecard": card, "positioning": positioning(frames, reach),
            "aggro": aggro_lens(frames, melee_signs(rows["signs"], incidents), rows["wakes"], rows["acts"],
                                rows["deaths"], rows["lines"], rows["sightings"]),
            "arrivals": arrivals(frames, rows["sightings"], rows["numbers"], log),
            "tempo": tempo(frames, rows["lines"], rows["acts"], kills, log, card["kills_seen"])}


def manual_stretches(digest: dict, places: set) -> list[dict]:
    """The digest's (dungeon_day.build_digest) stretches played by hand with time on one of `places` ((scenario,
    level) pairs)."""
    return [s for s in digest.get("stretches") or () if s["source"] == "manual"
            and any((s["scenario"], lv) in places and secs > 0 for lv, secs in (s.get("levels") or {}).items())]


def by_hand(logs: str, db: str, since: float, days: int, places: set, letters: dict) -> tuple[dict | None, str]:
    """(the hand column's sections, its heading) over the user's manual stretches on `places` in the `days` before
    `since`; (None, why) when there is no such time or no store to tell manual from the runner's."""
    import dungeon_day
    try:
        digest = dungeon_day.build_digest(logs, db, since - days * 86400.0, since)
    except sqlite3.Error as e:
        return None, f"no hand column: the memory store {db} can't be read ({e})"
    found = manual_stretches(digest, places)
    where = ", ".join(sorted(f"{s} {lv}" for s, lv in places))
    if not found:
        return None, f"no play by hand on {where} in the {days} day(s) before: this stretch's column alone"
    spans = [(s["start"], s["end"] + 1.0, s["tag"]) for s in found]
    rows = collect(logs, spans, letters, places)
    incidents, seconds = [], collections.Counter()
    for tag in sorted({s["tag"] for s in found}):        # damage_review's pass: one a capture too
        mine = [(a, b) for a, b, g in spans if g == tag]
        got, _ = dr.scan(os.path.join(logs, f"session_{tag}"), min(a for a, _ in mine), max(b for _, b in mine))
        incidents += [i for i in got if any(a <= i["t"] < b for a, b in mine)]
    incidents.sort(key=lambda i: i["t"])
    dr.classify(incidents)
    incidents = [i for i in incidents if (i["scenario"], i["level"]) in places]
    for f in rows["frames"]:
        seconds[(f["scenario"], f["level"])] += 1
    if not seconds:
        return None, f"no play by hand on {where} in the {days} day(s) before: this stretch's column alone"
    pack = build(rows, dr.summarize(incidents, dict(seconds)), incidents)
    pack["names"] = rows["names"]
    return pack, (f"by hand, the {days} day(s) before ({sum(seconds.values()) / 60:.1f} min in {len(found)} "
                  f"stretch(es))")


def scrub(text: str, names) -> str:
    """`text` with every player's name of `names` replaced by 'a player': no player but the user's characters is
    ever named."""
    keep = [n for n in names if n and len(n) >= 3 and not any(n in o or o in n for o in OURS)]
    if keep:
        pat = re.compile(r"(?<!\w)(" + "|".join(re.escape(n) for n in sorted(keep, key=len, reverse=True)) + r")(?!\w)")
        text = pat.sub("a player", text)
    return text


# ------------------------------------------------------------------ the output
def share(n, total) -> str:
    """'12 s (5 %)'."""
    return f"{n} s ({round(100.0 * n / total) if total else 0} %)"


def table_rows(pack: dict) -> dict:
    """{section: [(measure, value)]}: the tables' rows of one column, the measures in print order."""
    c, p, a, r, t = (pack[k] for k in ("scorecard", "positioning", "aggro", "arrivals", "tempo"))
    secs = c["seconds"]
    card = [("alive in the dungeon", f"{secs} s" + (f" ({', '.join(f'{k}: {v} s' for k, v in c['by_place'].items())})"
                                                     if c["by_place"] else "")),
            ("damage on Logan", f"{c['damage']} in {c['numbers']} numbers, {c['per_hour']} an hour"),
            ("...its telegraphed part", f"{c['telegraphed']}, {c['telegraphed_per_hour']} an hour"),
            ("lowest hits", "-" if c["low"] is None else f"{c['low']['hits']}/{c['low']['hits_max']}")]
    for m, ds in c["under"].items():
        card.append((f"times under {m} %", f"{len(ds)}, {per_hour(len(ds), secs)} an hour"))
    card += [("heal potions drunk", f"{c['potions']}, {c['potions_per_hour']} an hour"),
             ("vet channels begun", f"{c['vet']}, {c['vet_per_hour']} an hour"),
             ("Logan's deaths", str(len(c["deaths"]))),
             ("pet deaths", ", ".join(f"{k} {len(v)}" for k, v in sorted(c["pet_deaths"].items())) or "0")]
    if c["kills_log"] is not None:
        card.append(("kills (the runner's 'killed' lines)", f"{c['kills_log']}, {c['kills_log_per_hour']} an hour"))
    card.append((f"hostiles that died within {KILL_R} of him",
                 f"{c['kills_seen']}, {c['kills_seen_per_hour']} an hour"))
    n = p["seconds"]
    labels = [band(lo) for lo, _ in BANDS] + [band(99)]
    pos = [(f"fighting seconds (a war-mode hostile within {FIGHT_R})", f"{n} s")]
    pos += [(f"nearest war-mode hostile {b} off", share(p["to_hostile"].get(b, 0), n)) for b in labels]
    pos += [(f"nearest living pet {b} off", share(p["to_pet"].get(b, 0), n)) for b in labels]
    pos.append(("no living pet in view", share(p["to_pet"].get("none in view", 0), n)))
    pos += [(f"in front of his pets (nearer to a war-mode hostile within {FRONT_R} than every pet)",
             share(p["front_s"], n)),
            ("...of which with no living pet in view", share(p["front_no_pet_s"], n)),
            ("inside a known reach of an awake monster", share(p["reach_s"], n)),
            (f"...standing still there ({STILL_S:g} s+ on the tile)", share(p["still_reach_s"], n))]
    pos += [(f"inside {x['kind']}'s {x['what']} {x['r']}", f"{share(x['seconds'], n)}, still {x['still_s']} s")
            for x in p["reach"]]
    m = a["seconds"]
    agg = [(f"fighting seconds with {k} on him", share(v, m)) for k, v in a["on"].items()]
    if a["outside_s"]:
        agg.append((f"on him with no war-mode hostile within {FIGHT_R}", f"{a['outside_s']} s"))
    agg.append(("episodes of a monster on him", f"{len(a['episodes'])}, {per_hour(len(a['episodes']), secs)} an hour"))
    agg += [(f"{x['kind']} on him", f"{x['seconds']} s in {x['episodes']} episode(s) ("
             + ", ".join(f"{HOWS[h]} {x['how'][h]}" for h in HOWS if h in x["how"]) + ")") for x in a["types"]]
    agg += [(f"episodes after: {k}", str(v)) for k, v in a["began"].items()]
    mons, pls = r["monsters"], r["players"]
    words = collections.Counter(x["noto"] for x in pls)
    arr = [(f"hostiles first seen {ARRIVE_R}+ off already in war mode",
            f"{sum(1 for x in mons if x['war'])}, {per_hour(sum(1 for x in mons if x['war']), secs)} an hour"),
           (f"...{ARRIVE_R}+ off idle, {ARRIVE_TILES}+ tiles toward us in {ARRIVE_S:g} s",
            str(sum(1 for x in mons if not x["war"]))),
           ("other players seen (visits)", f"{len(pls)}" + (" (" + ", ".join(f"{w} {words[w]}" for w in WORST
                                                                            if words[w]) + ")" if pls else "")),
           ("...red or orange", str(sum(1 for x in pls if x["noto"] in RAIDER))),
           ("...with a dragged pack (war-mode monsters moving with them)", str(sum(1 for x in pls if x["pack"]))),
           (f"...whose pack put a number on Logan or a pet within {PACK_HIT_S:g} s (a guess)",
            str(sum(1 for x in pls if x["hit"])))]
    tot = t["seconds"]
    tem = [(s, share(v, tot)) for s, v in t["split"].items()]
    if c["kills_log"] is not None:
        tem.append(("kills a fighting minute (the runner's 'killed' lines)", "-" if t["kills_per_fight_min"] is None
                    else f"{t['kills_per_fight_min']:g} ({t['kills']} kills)"))
    tem += [(f"hostiles dead within {KILL_R} of him a fighting minute", "-" if t["seen_per_fight_min"] is None else
             f"{t['seen_per_fight_min']:g} ({t['seen']})"),
            ("longest idle stretch", f"{max((i['seconds'] for i in t['idle']), default=0)} s")]
    return {"scorecard": card, "positioning": pos, "aggro": agg, "arrivals": arr, "tempo": tem}


def table(mine: list, other: list | None, heads: tuple) -> list[str]:
    """A Markdown table of one section: this stretch's rows, with the hand column's values when there is one (a
    measure only one column has shows '-' in the other)."""
    out = ["| measure | " + " | ".join(heads[:2 if other is not None else 1]) + " |",
           "|---|" + "---|" * (2 if other is not None else 1)]
    theirs = dict(other or ())
    for k, v in mine:
        out.append(f"| {k} | {v} |" + (f" {theirs.pop(k, '-')} |" if other is not None else ""))
    out += [f"| {k} | - | {v} |" for k, v in theirs.items()]
    return out


def moment_lines(moments: list[dict], none: str) -> list[str]:
    """The moments as a list: local time, tile, seconds, what."""
    if not moments:
        return [none]
    return [f"- {hm(m['t'])}" + (f" at ({m['at'][0]}, {m['at'][1]})" if m.get("at") else "")
            + (f", {m['seconds']} s" if m.get("seconds") is not None else "") + f": {m['what']}" for m in moments]


def render(title: str, pack: dict, hand: dict | None = None, hand_head: str = "") -> str:
    """The review as Markdown: five sections, each a table (with the hand column when `hand`) and its moments."""
    mine, theirs = table_rows(pack), table_rows(hand) if hand is not None else {}
    heads = ("this stretch", hand_head)
    c, a, r, t = pack["scorecard"], pack["aggro"], pack["arrivals"], pack["tempo"]
    out = [f"# Play review: {title}", ""]
    if hand is None and hand_head:
        out += [hand_head[0].upper() + hand_head[1:] + ".", ""]
    out += ["Figures are counts of seconds and events; what a heuristic infers says 'a guess'. Play a moment back "
            "with `--moment HH:MM:SS`.", "", "## 1. Scorecard", ""]
    out += table(mine["scorecard"], theirs.get("scorecard"), heads) + ["", "Moments:"]
    low = [{"t": d["t"], "at": None, "seconds": None,
            "what": f"under {m} %: {d['hits']}/{d['hits_max']} (lowest {d['low']}); in the {TOOK_S:g} s before: "
                    + (", ".join(f"{sig} {n}" for sig, n in d["took"]) or "no number on him")}
           for m, ds in c["under"].items() for d in ds]
    low += [{"t": x, "at": None, "seconds": None, "what": "Logan died"} for x in c["deaths"]]
    low += [{"t": x, "at": None, "seconds": None, "what": f"{k} died"} for k, v in c["pet_deaths"].items() for x in v]
    out += moment_lines(sorted(low, key=lambda m: m["t"]), f"- never under {round(UNDER[0] * 100)} %, no death")
    out += ["", "## 2. Positioning", ""] + table(mine["positioning"], theirs.get("positioning"), heads)
    out += ["", f"Moments (the {TOP} longest stretches in front of the pets or still inside a reach):"]
    out += moment_lines(pack["positioning"]["moments"], "- none")
    out += ["", "## 3. Aggro", "",
            "A monster's target is in no packet: 'on him' is read from its swings (a melee number on him with it in "
            "reach and animating), its bolts (an effect from it at him) or its closing on him past a nearer pet (a "
            "guess); an episode can count under several beginnings.", ""]
    out += table(mine["aggro"], theirs.get("aggro"), heads)
    out += ["", f"Moments (every stretch with 2+ on him, then the {TOP} longest episodes):"]
    out += moment_lines(a["moments"], "- nothing seen on him")
    out += ["", "## 4. Arrivals", ""] + table(mine["arrivals"], theirs.get("arrivals"), heads)
    if r["monsters"]:
        out += ["", "| time | hostile | first seen | war mode | toward us in 2 s |", "|---|---|---|---|---|"]
        out += [f"| {hm(x['t'])} | {x['kind']} | {x['d']} off at ({x['at'][0]}, {x['at'][1]}) | "
                f"{'yes' if x['war'] else 'no'} | {x['covered']} tiles |" for x in r["monsters"][:LIST_MAX]]
        if len(r["monsters"]) > LIST_MAX:
            out.append(f"({len(r['monsters']) - LIST_MAX} more in --json)")
    if r["players"]:
        out += ["", "| time | player | first seen | in view | war-mode monsters within 6 | moving with them | "
                    "a number from them within 30 s |", "|---|---|---|---|---|---|---|"]
        out += [f"| {hm(x['t'])} | a {x['noto']} player {x['who']} | {x['d']} off | "
                f"{x['in_view_s']} s{' (to the end)' if x['still_in_view'] else ''} | {x['near_war']} | {x['pack']} | "
                + (f"-{x['hit']['n']} on {x['hit']['on']} (a guess), the player "
                   f"{'gone' if x['left_by_then'] else 'in view'}" if x["hit"] else "no") + " |"
                for x in r["players"][:LIST_MAX]]
        if len(r["players"]) > LIST_MAX:
            out.append(f"({len(r['players']) - LIST_MAX} more in --json)")
    out += ["", "Moments (every dragged pack, every red or orange player):"]
    out += moment_lines(r["moments"], "- none")
    out += ["", "## 5. Tempo", ""] + table(mine["tempo"], theirs.get("tempo"), heads)
    out += ["", f"Moments (the {TOP} longest idle stretches):"]
    for i in t["idle"]:
        out.append(f"- {hm(i['t'])} at ({i['at'][0]}, {i['at'][1]}), {i['seconds']} s idle")
        out += [f"    {ln[:200]}" for ln in i["log"][:8]]
        if len(i["log"]) > 8:
            out.append(f"    ({len(i['log']) - 8} more line(s))")
    if not t["idle"]:
        out.append("- none")
    return "\n".join(out)


def moment_view(rows: dict, incidents: list[dict], log: list, at: float) -> str:
    """The timeline round `at`: a snapshot each second (Logan, the hostiles within MOMENT_R, the pets, the players)
    and between them what the capture shows at its own time; the numbers on Logan carry the damage review's reading."""
    def snap(s):
        me = s["at"]
        out = [f"### {hm(s['t'])} ({s['t'] - at:+.0f} s): Logan at ({me[0]}, {me[1]}), {s['hits']}/{s['hits_max']} "
               f"hits, on this tile {s['still_s']:g} s"]
        near = sorted(((dr.cheb(h["at"], me), h) for h in s["hostiles"] if dr.cheb(h["at"], me) <= MOMENT_R),
                      key=lambda x: (x[0], x[1]["s"]))    # never the dicts: two at one distance
        out.append(f"    hostiles within {MOMENT_R}: " + ("; ".join(
            f"{h['kind']} ({h['at'][0]}, {h['at'][1]}) {d} off, {'war' if h['war'] else 'idle'}"
            for d, h in near) or "none"))
        out.append("    pets: " + ("; ".join(
            f"{p['name']} ({p['at'][0]}, {p['at'][1]}) {dr.cheb(p['at'], me)} off, "
            + ("dead" if p["dead"] else f"{p['hits']}/{p['hits_max']}") for p in s["pets"]) or "none in view"))
        if s["players"]:
            out.append("    players: " + "; ".join(f"a {p['noto']} player {p['who']} {dr.cheb(p['at'], me)} off"
                                                   for p in s["players"]))
        return out

    events = [(s["t"], 0, snap(s)) for s in rows["snaps"]]
    grouped, open_ = [], {}
    for row in rows["timeline"]:
        g = open_.get(row["group"]) if row["group"] is not None else None
        if g is not None and row["t"] - g["rows"][-1]["t"] <= GROUP_S:
            g["rows"].append(row)
        else:
            g = open_[row["group"]] = {"t": row["t"], "rows": [row]}
            grouped.append(g)
    for g in grouped:
        first, n = g["rows"][0], len(g["rows"])
        text = first["text"].replace("GFX", "/".join(sorted({r["g"] for r in g["rows"] if r["g"]})[:4]))
        if first["group"] == "step" and n > 1:
            text = f"{first['text']}, then {n - 1} more step(s) to {g['rows'][-1]['text'].split(' to ')[1]}"
        elif n > 1:
            ds = sorted(int(m.group(1)) for r in g["rows"] if (m := re.search(r"tiles (\d+) off", r["text"])))
            if ds:
                text = re.sub(r"tiles \d+ off", f"tiles {ds[0]}-{ds[-1]} off", text)
            text = f"{n} x {text}"
        if first["num"] is not None:
            inc = next((i for i in incidents if abs(i["t"] - first["t"]) < 0.02 and i["n"] == first["num"]), None)
            if inc is not None:
                text += f" at ({inc['at'][0]}, {inc['at'][1]}): {inc.get('sig') or 'unknown'}"
                if inc.get("cls") == "tick":
                    text += " (a tick)"
                elif inc.get("lead"):
                    text += f" (the cue {inc['lead']:g} s before" + (f", the monster {inc['dist']} off"
                                                                     if inc.get("dist") is not None else "") + ")"
        events.append((g["t"], 1, [f"  {dr.hms(g['t'])} ({g['t'] - at:+.2f} s)  {text}"]))
    lo, hi = at - MOMENT_BEFORE_S, at + MOMENT_AFTER_S
    events += [(t + 0.999, 2, [f"  {hm(t)}           the runner's log: {ln[:220]}"]) for t, ln in log
               if lo - 1.0 <= t <= hi]
    out = [f"## The moment {hm(at)}: {MOMENT_BEFORE_S:g} s before to {MOMENT_AFTER_S:g} s after", ""]
    if not rows["snaps"]:
        out.append("Logan stood in no dungeon then (or no capture holds that time).")
    for _, _, lines in sorted(events, key=lambda e: (e[0], e[1])):
        out += lines
    return "\n".join(out)


def moment_time(text: str, since: float, until: float) -> float:
    """The epoch of local HH:MM:SS `text` inside [since, until] (the day of `since`, or the next past midnight)."""
    h, m, s = (int(x) for x in text.split(":"))
    day = datetime.datetime.fromtimestamp(since).replace(hour=0, minute=0, second=0, microsecond=0)
    t = (day + datetime.timedelta(hours=h, minutes=m, seconds=s)).timestamp()
    return t + 86400.0 if t < since - 60.0 and t + 86400.0 <= until + 60.0 else t


def main(argv=None) -> int:
    import cpu_budget
    import dungeon_day
    from memory import DEFAULT_DB
    cpu_budget.confine(idle=False)      # off the game's chiplet, below its priority (harness/cpu_budget.py)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--task", help="a hunt task id: its window (the id's start to its log's last line) and its log")
    ap.add_argument("--window", help="local ISO start/end, e.g. 2026-12-14T17:40/2026-12-14T18:55")
    ap.add_argument("--tag", action="append", help="capture tags (default every capture of the window)")
    ap.add_argument("--logs", default=os.path.join(ROOT, "logs"))
    ap.add_argument("--db", default=DEFAULT_DB, help="the memory store, opened read-only (for --compare-days)")
    ap.add_argument("--moment", help="local HH:MM:SS: print the timeline round it instead of the sections")
    ap.add_argument("--compare-days", type=int, default=0,
                    help="add the user's play by hand on the same levels in this many days before")
    ap.add_argument("--json", help="write the sections and the rows (not the frames) here")
    a = ap.parse_args(argv)
    log = None
    if a.task:
        since = dungeon_day.task_start(a.task)
        if since is None:
            ap.error(f"{a.task!r} is no task id")
        log = dr.task_log(a.logs, a.task, since)
        if not log:
            ap.error(f"no log for {a.task} under {os.path.join(a.logs, 'tasks')}")
        until = log[-1][0] + 2.0
    elif a.window:
        since, until = (dungeon_day.parse_local(x) for x in a.window.split("/"))
    else:
        ap.error("give --task or --window")
    at = moment_time(a.moment, since, until) if a.moment else None
    if at is not None:
        # only the stretch round the moment (run review hunt-20261219-203304-a3c8, tools: 80 s a call): its captures,
        # no frames before it, the replay stopped after it, the damage review's in a process beside this one's
        since, until = max(since, at - MOMENT_BEFORE_S), min(until, at + MOMENT_AFTER_S + 0.01)
    tags = a.tag or dungeon_day.candidates(a.logs, since, until)
    letters = {}
    if at is not None:
        from concurrent.futures import ProcessPoolExecutor
        # below normal like this one, not idle: beside a batch of simulator runs an idle one never got a turn (the nightly of
        # 2026-12-26: the moment done here in 78 s, still waiting for the other's 72 s of work after 15 min)
        with ProcessPoolExecutor(1, initializer=cpu_budget.worker_init, initargs=(False,)) as pool:
            fut = pool.submit(dr.review, a.logs, since, until, tags)
            rows = collect(a.logs, [(since, until, tag) for tag in tags], letters, moment=at)
            dmg, incidents = fut.result()
        print(scrub(moment_view(rows, incidents, log or [], at), set(rows["names"])))
        return 0
    rows = collect(a.logs, [(since, until, tag) for tag in tags], letters, moment=at)
    dmg, incidents = dr.review(a.logs, since, until, tags)
    names = set(rows["names"])
    if at is not None:
        print(scrub(moment_view(rows, incidents, log or [], at), names))
        return 0
    pack = build(rows, dmg, incidents, log)
    hand, head = None, ""
    if a.compare_days > 0:
        places = {(f["scenario"], f["level"]) for f in rows["frames"]}
        hand, head = by_hand(a.logs, a.db, since, a.compare_days, places, letters)
        if hand is not None:
            names |= hand.pop("names")
    title = f"{a.task or 'window'}, {dungeon_day.local(since)} to {dungeon_day.local(until)}, capture(s) " \
            + (", ".join(tags) or "none")
    print(scrub(render(title, pack, hand, head), names))
    if a.json:
        keep = {k: v for k, v in rows.items() if k not in ("frames", "names", "timeline", "snaps")}
        doc = {"since": since, "until": until, "tags": tags, **pack, "hand": hand, "hand_head": head, "rows": keep}
        with open(a.json, "w", encoding="utf-8") as f:
            f.write(scrub(json.dumps(doc, indent=1, default=list), names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
