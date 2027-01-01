"""What the runner's defaults for the unknown would have fired on in past captures, and how often a number on Logan
followed (docs/NOTES.md "The runner's defaults for the unknown (2026-12-15)"; docs/PLAYBOOK.md P1, P2, P23, P24;
tamer.DEFAULT_GROUND, DEFAULT_EMOTE, DEFAULT_REACH).

    python harness/sim/default_scan.py [--tag TAG ...] [--since YYYYMMDD] [--logs LOGS] [--cache DIR] [--jobs 8]
                                       [--top 12] [--json OUT]
    python harness/sim/default_scan.py --since 20261012 --write

Each capture (default: every scenario's calibration tags and 20261215_103515) is replayed through `WorldRuntime` once
and its raw rows kept in `--cache` (a temp directory by default), so the defaults can be tried again without a replay.
While Logan stands alive in a dungeon the replay keeps:

- **art**: a ground item of a hue other than 0 first seen within ART_LOOK_R of him (not within JUMP_S of a jump of his
  own: a gate, a recall, a level change shows everything at once), with the nearest awake monster's distance;
- **fx**: a moving effect from a location to a location (0xC0 type 0, no source or target) ending within FX_LOOK_R of
  him;
- **emote**: a hostile creature's `*...*` within EMOTE_LOOK_R of him;
- every number over Logan and over anyone within EMOTE_LOOK_R of him, his trail, and for each row above the numbers on
  him in the PAIR_S after it with where he and the monster stood then.

`--write` writes `harness/data/seen_cues.json` from the captures given: the hues and the emotes the runner's defaults
take for seen (`tamer.SEEN`). Run it over every capture (`--since`) once a new dungeon's first runs have been read:
what the defaults fired on there (the run's `default` events, the log's "default (P..)" lines) is by then either a rule
of its own (`tamer.GROUND_POPS`, `GROUND_MARKS`, a scenario special) or flavour, and stops being a stranger.

Without it, `analyze` runs the runner's own tests (`tamer.unknown_ground`, `ground_volley`, `unknown_emote`, the
constants beside them) over the rows and prints, per trigger and dungeon: firings an hour of fighting (a second with an
awake monster within FIGHT_R), what set them off by count, and for each how often a number on Logan followed within
the default's life (a true alarm; and how often with him still in its reach) or didn't (a false one). Each default is
shown at four widths: the plain trigger (any tinted piece beside him, any emote no rule reads), the default's shape with
nothing taken for seen, the default with the dungeon a stranger (seen: what the other dungeons' rows show: what a first
run in a new dungeon costs), and the default as shipped (seen: `tamer.SEEN`). `Base` is the share of all fight seconds
with a number on him in the same life after it: a trigger no better than that is no warning. The last table is the
reach default's: each known special's numbers on Logan at its delay, those from beyond the radius believed, and what
the same window CONTROL_S later gives by chance.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import concurrent.futures
import json
import os
import sys
import tempfile

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
if HARNESS not in sys.path:
    sys.path.insert(0, HARNESS)

EXTRA_TAGS = ("20261215_103515",)
ART_LOOK_R = 3
FX_LOOK_R = 3
EMOTE_LOOK_R = 14
FIGHT_R = 12
JUMP_S = 3.0            # art first seen this soon after Logan's tile jumped more than JUMP_TILES came with the place
JUMP_TILES = 2
PAIR_S = 15.0           # the numbers this long after a row are kept with it
REACT_S = 0.3           # a number sooner than this after a trigger came with it: no step would have been in time
CONTROL_S = 4.0         # the reach default's control: the same window this long after the special's delay
HOSTILE = (3, 4, 5, 6)
WAR_FLAG = 0x40
VERSION = 6             # of the cached rows


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            return n[len(a):]
    return n


def creature(name) -> bool:
    """A monster's name, not a player's: it begins lowercase ("a lemura", and "frozen dead" or "winter tendrils" with
    no article); a player's begins with a capital."""
    return (name or "")[:1].islower()


def replay(base: str) -> dict:
    """One capture's raw rows (module docstring)."""
    import dungeon_day
    from replay import timed_packets
    from world.parsers import parse_packet
    from world.runtime import S2C, WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    out = {"version": VERSION, "seconds": collections.Counter(), "fight_t": [], "numbers": [], "art": [], "fx": [],
           "emotes": [], "trail": [], "hits": []}
    live = collections.deque()          # rows still collecting their numbers
    items = set()                       # ground item serials seen and not deleted
    lying = {}                          # art serial -> its row, till it is deleted (its life)
    last, since, jump_t, nxt = None, 0.0, -1e9, 0.0

    def hostile(m):
        return m is not None and m.x is not None and not m.pet and m.notoriety in HOSTILE and creature(m.name)

    def awake(at):
        return min((cheb((m.x, m.y), at) for m in st.mobiles.values()
                    if hostile(m) and (m.flags or 0) & WAR_FLAG), default=None)

    def on(tile) -> dict:
        """Who stands on `tile` and how near the nearest monster and pet are to it."""
        mon = [cheb((m.x, m.y), tile) for m in st.mobiles.values() if hostile(m)]
        pet = [cheb((m.x, m.y), tile) for m in st.mobiles.values() if m.pet and m.x is not None]
        return {"mon": min(mon, default=None), "pet": min(pet, default=None)}

    for t, d, _src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        me = st.self
        if me.x is None or not me.position_absolute:
            rt.drain_events()
            continue
        at = (me.x, me.y)
        if last is None or cheb(last, at) > JUMP_TILES:
            jump_t = t
        place = dungeon_day.place_of(me.x, me.y, me.map)
        if at != last:
            last, since = at, t
            if place is not None:
                out["trail"].append((round(t, 2), me.x, me.y))
        where = None if place is None else f"{place[0] or place[1]}"
        level = None if place is None else place[2] or "-"
        alive = (me.hits or 0) > 0
        if t >= nxt:
            nxt = t + 1.0
            if where is not None and alive:
                out["seconds"][where] += 1
                near = awake(at)
                if near is not None and near <= FIGHT_R:
                    out["fight_t"].append((round(t, 1), where))
        while live and t - live[0]["t"] > PAIR_S:
            live.popleft()
        if d == S2C and p and p[0] == 0xC0 and where is not None and alive:
            f = parse_packet(S2C, p)
            if f["source"] == 0 and f["target"] == 0 and f["type"] == 0 and cheb((f["tx"], f["ty"]), at) <= FX_LOOK_R:
                row = {"t": t, "where": where, "level": level, "g": f["graphic"], "hue": f["hue"],
                       "to": [f["tx"], f["ty"]], "frm": [f["x"], f["y"]], "d": cheb((f["tx"], f["ty"]), at),
                       "awake": awake(at), "on": on((f["tx"], f["ty"])), "src": on((f["x"], f["y"])),
                       "src_d": cheb((f["x"], f["y"]), at), "after": []}
                out["fx"].append(row)
                live.append(row)
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "delete":
                items.discard(e["serial"])
                if (row := lying.pop(e["serial"], None)) is not None:
                    row["life"] = round(t - row["t"], 2)
            elif ev == "item_seen" and e.get("container") is None:
                s = e.get("serial")
                fresh = s not in items
                items.add(s)
                it = st.items.get(s)
                if not fresh or it is None or it.x is None or not (it.hue or 0) or where is None or not alive \
                        or t - jump_t < JUMP_S or cheb((it.x, it.y), at) > ART_LOOK_R:
                    continue
                row = {"t": t, "where": where, "level": level, "g": it.graphic, "hue": it.hue, "to": [it.x, it.y],
                       "d": cheb((it.x, it.y), at), "still": round(t - since, 2), "amount": it.amount,
                       "awake": awake(at), "on": on((it.x, it.y)), "after": []}
                out["art"].append(row)
                live.append(row)
                lying[s] = row
            elif ev == "damage" and int(e.get("amount") or 0) > 0:
                m = st.mobiles.get(e["serial"])
                n = int(e["amount"])
                if where is not None and m is not None and m.x is not None and e["serial"] != me.serial \
                        and cheb((m.x, m.y), at) <= EMOTE_LOOK_R:
                    out["hits"].append((round(t, 2), m.x, m.y, "p" if m.pet else "m" if hostile(m) else "o"))
                elif e["serial"] == me.serial and where is not None:
                    out["hits"].append((round(t, 2), me.x, me.y, "s"))
                    out["numbers"].append({"t": t, "where": where, "level": level, "n": n})
                    for row in live:
                        who = st.mobiles.get(row["serial"]) if "serial" in row else None
                        to = (who.x, who.y) if who is not None and who.x is not None else row["to"]
                        row["after"].append([round(t - row["t"], 2), n, cheb(to, at)])
            elif ev == "speech_heard":
                text = e["text"] or ""
                m = st.mobiles.get(e["serial"])
                if where is not None and m is not None and m.x is not None and e["serial"] != me.serial \
                        and text.startswith("-") and text[1:].isdigit() and cheb((m.x, m.y), at) <= EMOTE_LOOK_R:
                    # a number over another mobile: ours ("p": a pet), a monster's ("m"), else another's ("o")
                    out["hits"].append((round(t, 2), m.x, m.y, "p" if m.pet else "m" if hostile(m) else "o"))
                    continue
                if e["serial"] == me.serial and text.startswith("-") and text[1:].isdigit():
                    if where is None:
                        continue
                    out["hits"].append((round(t, 2), me.x, me.y, "s"))
                    n = int(text[1:])
                    out["numbers"].append({"t": t, "where": where, "level": level, "n": n})
                    for row in live:
                        who = st.mobiles.get(row["serial"]) if "serial" in row else None
                        to = (who.x, who.y) if who is not None and who.x is not None else row["to"]
                        row["after"].append([round(t - row["t"], 2), n, cheb(to, at)])
                elif where is not None and alive and hostile(m) and len(text) > 2 and text.startswith("*") \
                        and text.endswith("*") and cheb((m.x, m.y), at) <= EMOTE_LOOK_R:
                    row = {"t": t, "where": where, "level": level, "text": text, "kind": key(m.name),
                           "serial": e["serial"], "to": [m.x, m.y], "d": cheb((m.x, m.y), at),
                           "war": bool((m.flags or 0) & WAR_FLAG), "after": []}
                    out["emotes"].append(row)
                    live.append(row)
    out["seconds"] = dict(out["seconds"])
    return out


def load(logs: str, tag: str, cache: str) -> dict:
    path = os.path.join(cache, f"default_scan_{tag}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
        if rows.get("version") == VERSION:
            return rows
    rows = replay(os.path.join(logs, f"session_{tag}"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return rows


def default_tags() -> list[str]:
    import aggro
    tags = []
    for sc in aggro.scenarios():
        tags += (sc.get("calibration") or {}).get("tags") or []
    return sorted(set(tags) | set(EXTRA_TAGS))


def since_tags(logs: str, since: str, min_bytes: int = 500_000) -> list[str]:
    """Every capture begun on or after `since` (YYYYMMDD) with at least `min_bytes` of server packets."""
    out = []
    for name in sorted(os.listdir(logs)):
        if name.startswith("session_") and name.endswith(".s2c.raw") and name[8:16] >= since \
                and os.path.getsize(os.path.join(logs, name)) >= min_bytes:
            out.append(name[len("session_"):-len(".s2c.raw")])
    return out


# ---------------------------------------------------------------------------------------------- what was seen
def seen_of(caps: dict, but: str | None = None) -> dict:
    """The hues of the tinted art and of the moving effects put down by Logan and the monsters' emotes (aggro.emote_key)
    over `caps`; `but`: without that dungeon's rows (the dungeon as a stranger)."""
    import aggro
    out = {"art": set(), "fx": set(), "emotes": set()}
    for c in caps.values():
        for kind in ("art", "fx"):
            out[kind].update(r["hue"] for r in c[kind] if r["hue"] and r["where"] != but)
        out["emotes"].update(k for r in c["emotes"] if r["where"] != but and (k := aggro.emote_key(r["text"])))
    return out


def write_seen(caps: dict, path: str) -> dict:
    seen = seen_of(caps)
    doc = {"note": "What the captures have shown by Logan in a dungeon: the hues of tinted ground art put down and of "
                   "moving location effects ending within 3 tiles of him, and hostile creatures' emotes within 14 "
                   "(a victim's name as <name>). tamer's defaults for the unknown (DEFAULT_GROUND, DEFAULT_EMOTE) fire "
                   "only on what is not here. Written by `python harness/sim/default_scan.py --write`.",
           "captures": sorted(caps), "art_hues": sorted(seen["art"]), "fx_hues": sorted(seen["fx"]),
           "emotes": sorted(seen["emotes"])}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    return doc


# ---------------------------------------------------------------------------------------------- the triggers
class Cap:
    """One capture's rows with their time indexes."""

    def __init__(self, tag: str, rows: dict):
        self.tag, self.rows = tag, rows
        self.trail_t = [p[0] for p in rows["trail"]]
        self.hit_t = [h[0] for h in rows["hits"]]
        self.num_t = [n["t"] for n in rows["numbers"]]

    def pos(self, t: float):
        i = bisect.bisect_right(self.trail_t, t) - 1
        return tuple(self.rows["trail"][i][1:]) if i >= 0 else None

    def hits(self, lo: float, hi: float) -> list:
        """[(time, (x, y))] of the numbers over anyone round Logan in [lo, hi]."""
        hs = self.rows["hits"]
        return [(hs[i][0], (hs[i][1], hs[i][2]))
                for i in range(bisect.bisect_left(self.hit_t, lo), bisect.bisect_right(self.hit_t, hi))]

    def numbers(self, lo: float, hi: float) -> list:
        """The times of the numbers over Logan in (lo, hi]."""
        return self.num_t[bisect.bisect_right(self.num_t, lo):bisect.bisect_right(self.num_t, hi)]


def _after(cap: Cap, t: float, life: float, tiles, reach: int) -> tuple[bool, bool]:
    """(a number on Logan followed within `life`, one of them with him within `reach` of one of `tiles`)."""
    ts = cap.numbers(t + REACT_S, t + life)
    return bool(ts), any((p := cap.pos(x)) is not None and any(cheb(p, q) <= reach for q in tiles) for x in ts)


def ground_naive(cap: Cap, kind: str) -> list[dict]:
    """Every tinted piece on Logan's tile or beside it in a fight, one firing a hue a DEFAULT_GROUND_VOLLEY_S."""
    import tamer
    out, last = [], {}
    for r in cap.rows[kind]:
        if r["d"] > 1 or not r["hue"] or r["awake"] is None or r["awake"] > tamer.DEFAULT_AWAKE_R:
            continue
        if r["t"] - last.get(r["hue"], -1e9) > tamer.DEFAULT_GROUND_VOLLEY_S:
            last[r["hue"]] = r["t"]
            hit, near = _after(cap, r["t"], tamer.DEFAULT_GROUND_S, [tuple(r["to"])], tamer.DEFAULT_GROUND_R)
            out.append({"t": r["t"], "where": r["where"], "what": f"hue {r['hue']}", "eg": r["g"], "followed": hit,
                        "in_reach": near})
    return out


def ground_default(cap: Cap, kind: str, seen) -> list[dict]:
    """The runner's ground default (tamer.Team.ground_judge) over one capture's pieces of `kind` ("art" / "fx"), with
    `seen` the hues taken for known: each firing with what followed."""
    import tamer
    by_hue = collections.defaultdict(list)
    for r in cap.rows[kind]:
        if tamer.unknown_ground(kind, r["g"], r["hue"], seen):
            by_hue[r["hue"]].append(r)
    out = []
    for hue, rows in by_hue.items():
        i, hot = 0, -1e9
        while i < len(rows):
            first = rows[i]
            if first["t"] < hot:                  # a further piece of a volley already taken: a mark at once
                out[-1]["tiles"].append(tuple(first["to"]))
                i += 1
                continue
            volley = [r for r in rows[i:] if r["t"] - first["t"] <= tamer.DEFAULT_GROUND_VOLLEY_S]
            fired = None
            for judge in [first["t"] + tamer.DEFAULT_GROUND_SETTLE_S] + [
                    r["t"] for r in volley if r["t"] > first["t"] + tamer.DEFAULT_GROUND_SETTLE_S]:
                got = [r for r in volley if r["t"] <= judge]
                pos = cap.pos(judge)
                if pos is not None and got[-1]["awake"] is not None and got[-1]["awake"] <= tamer.DEFAULT_AWAKE_R \
                        and tamer.ground_volley([(r["t"], tuple(r["to"])) for r in got],
                                                cap.hits(first["t"] - 1.0, judge), pos):
                    fired = (judge, got)
                    break
            if fired is None:
                i += 1
                continue
            judge, got = fired
            out.append({"t": judge, "where": first["where"], "what": f"hue {hue}", "eg": first["g"],
                        "tiles": [tuple(r["to"]) for r in got]})
            hot = judge + tamer.DEFAULT_GROUND_S
            i += len(got)
    for f in out:
        f["followed"], f["in_reach"] = _after(cap, f["t"], tamer.DEFAULT_GROUND_S, f["tiles"], tamer.DEFAULT_GROUND_R)
        del f["tiles"]
    return out


def emote_default(cap: Cap, seen) -> list[dict]:
    """The runner's emote default (tamer.Team.emote_watch) over one capture's emotes, `seen` the ones taken for known;
    `seen` None: every emote no rule reads (tamer.unruled_emote), a wind-up or not."""
    import aggro
    import tamer
    out = []
    for r in cap.rows["emotes"]:
        if r["d"] > tamer.DEFAULT_EMOTE_D or not (tamer.unruled_emote(r["text"]) if seen is None
                                                  else tamer.unknown_emote(r["text"], seen)):
            continue
        late = [x for x in r["after"] if REACT_S <= x[0] <= tamer.DEFAULT_EMOTE_S]
        out.append({"t": r["t"], "where": r["where"], "what": f"{aggro.emote_key(r['text'])} ({r['kind']})",
                    "followed": bool(late), "in_reach": any(x[2] <= tamer.DEFAULT_EMOTE_R for x in late),
                    "beside": r["d"] <= tamer.DEFAULT_EMOTE_R})
    return out


def reach_default(cap: Cap) -> list[dict]:
    """The runner's reach default (tamer.Team.reach_watch) over one capture: each known special's emote with the
    numbers on Logan at its delay (`hit`, the monster's distance then), the default's firings among them (`fired`: the
    radius believed before and the distance seen), and the numbers a control window CONTROL_S later would have given
    (`chance`: what coincidence alone does)."""
    import tamer
    out, area, reach = [], dict(tamer.AREA_R), {}
    for r in cap.rows["emotes"]:
        delay, radius = (tamer.SPECIAL_EMOTES.get(r["text"]) or {}).get(r["kind"], (None, None))
        if delay is None:
            continue
        believed = reach.get(r["kind"], area[r["kind"]] - 1 if r["kind"] in area else radius)
        lo, hi = delay - tamer.DEFAULT_REACH_EARLY_S, delay + tamer.DEFAULT_REACH_LATE_S
        hit = [x[2] for x in r["after"] if lo <= x[0] <= hi]
        ctl = [x[2] for x in r["after"] if lo + CONTROL_S <= x[0] <= hi + CONTROL_S]
        row = {"t": r["t"], "where": r["where"], "what": f"{r['text']} ({r['kind']})", "radius": believed,
               "hit": hit, "fired": None,
               "chance": sum(1 for d in ctl if believed < d <= believed + tamer.DEFAULT_REACH_MAX)}
        far = [d for d in hit if believed < d <= believed + tamer.DEFAULT_REACH_MAX]
        if far:
            row["fired"] = [believed, max(far)]
            reach[r["kind"]] = max(far)
        out.append(row)
    return out


def rules_as_unknown(caps: dict, cs: list) -> list[dict]:
    """The ground default's shape on each mechanic that has a rule (a row of tamer.GROUND_POPS or GROUND_MARKS), as if
    neither the rule nor any capture knew its hue: what the default would have done about it the first time."""
    import tamer
    seen = seen_of(caps)
    out = []
    for kind, table in (("art", "GROUND_POPS"), ("fx", "GROUND_MARKS")):
        rows = getattr(tamer, table)
        for name, row in rows.items():
            if row[1] is None:
                continue
            setattr(tamer, table, {k: v for k, v in rows.items() if k != name})
            try:
                fs = [f for c in cs for f in ground_default(c, kind, seen[kind] - {row[1]})]
            finally:
                setattr(tamer, table, rows)
            out.append({"rule": f"tamer.{table} \"{name}\"", "kind": kind, "hue": row[1], "firings": len(fs),
                        "followed": sum(f["followed"] for f in fs), "in_reach": sum(f["in_reach"] for f in fs)})
    return out


def analyze(caps: dict, shipped: dict | None = None) -> dict:
    """Every trigger over `caps` ({tag: rows}): {"fight_s": {dungeon: s}, "base": {life: {dungeon: share}},
    "triggers": {name: [firing, ...]}, "reach": [...]}. The default-shaped triggers are run three ways: with no hue or
    emote taken for seen ("any"), with each dungeon as a stranger (seen: the other dungeons' rows), and as shipped
    (`shipped`: tamer.SEEN)."""
    import tamer
    fight, base_n = collections.Counter(), collections.defaultdict(collections.Counter)
    cs = [Cap(tag, rows) for tag, rows in caps.items()]
    lives = sorted({tamer.DEFAULT_GROUND_S, tamer.DEFAULT_EMOTE_S})
    for c in cs:
        for t, where in c.rows["fight_t"]:
            fight[where] += 1
            for life in lives:
                base_n[life][where] += bool(c.numbers(t + REACT_S, t + life))
    dungeons = sorted(fight, key=lambda w: -fight[w])
    stranger = {w: seen_of(caps, but=w) for w in dungeons}
    none = {"art": frozenset(), "fx": frozenset(), "emotes": frozenset()}
    shipped = shipped if shipped is not None else tamer.SEEN
    trig = collections.defaultdict(list)
    for c in cs:
        for kind, name in (("art", "ground art"), ("fx", "moving effects")):
            trig[f"{name}: any tinted piece beside him"] += ground_naive(c, kind)
            trig[f"{name}: the default's shape, any hue"] += ground_default(c, kind, none[kind])
            for w in dungeons:
                trig[f"{name}: the default, the dungeon a stranger"] += [
                    f for f in ground_default(c, kind, stranger[w][kind]) if f["where"] == w]
            trig[f"{name}: the default as shipped"] += ground_default(c, kind, shipped[kind])
        trig["emote: any that no rule reads"] += emote_default(c, None)
        trig["emote: the default's shape (a wind-up), seen before or not"] += emote_default(c, none["emotes"])
        for w in dungeons:
            trig["emote: the default, the dungeon a stranger"] += [
                f for f in emote_default(c, stranger[w]["emotes"]) if f["where"] == w]
        trig["emote: the default as shipped"] += emote_default(c, shipped["emotes"])
    by_d = collections.defaultdict(lambda: [0, 0])     # the monster's distance -> [emotes no rule reads, followed]
    for c in cs:
        for r in c.rows["emotes"]:
            if tamer.unruled_emote(r["text"]) is not None:
                by_d[r["d"]][0] += 1
                by_d[r["d"]][1] += any(REACT_S <= x[0] <= tamer.DEFAULT_EMOTE_S for x in r["after"])
    return {"fight_s": dict(fight), "dungeons": dungeons, "emotes_by_distance": dict(sorted(by_d.items())),
            "rules": rules_as_unknown(caps, cs),
            "base": {life: {w: base_n[life][w] / fight[w] for w in dungeons} for life in lives},
            "lives": {"ground": tamer.DEFAULT_GROUND_S, "emote": tamer.DEFAULT_EMOTE_S},
            "triggers": dict(trig), "reach": [r for c in cs for r in reach_default(c)]}


def render(an: dict, top: int) -> str:
    out = []
    hours = {w: s / 3600 for w, s in an["fight_s"].items()}
    out += ["Fight hours (a second with an awake monster within 12): "
            + ", ".join(f"{w} {hours[w]:.1f}" for w in an["dungeons"]) + f"; {sum(hours.values()):.1f} in all.",
            "Base: the share of all fight seconds with a number on Logan in the life after it: "
    + "; ".join(f"{float(life):g} s: " + ", ".join(f"{w} {v:.0%}" for w, v in an["base"][life].items())
                for life in an["base"]) + ".",
            "Emotes no rule reads, by the monster's distance from Logan (a number on him within "
            f"{an['lives']['emote']:g} s): "
            + ", ".join(f"{d}: {n} ({hit / n:.0%})" for d, (n, hit) in an["emotes_by_distance"].items()) + ".", "",
            "| trigger | dungeon | firings | an hour | number followed (true) | ...in its reach | none (false) |",
            "|---|---|---|---|---|---|---|"]
    for name, fs in an["triggers"].items():
        by = collections.defaultdict(list)
        for f in fs:
            by[f["where"]].append(f)
        for w in [w for w in an["dungeons"] if w in by] or ["-"]:
            rows = by.get(w, [])
            h = hours.get(w) or 1.0
            t = sum(f["followed"] for f in rows)
            out.append(f"| {name} | {w} | {len(rows)} | {len(rows) / h:.1f} | {t} | {sum(f['in_reach'] for f in rows)} | "
                       f"{len(rows) - t} |")
        if len(by) > 1:
            t, h = sum(f["followed"] for f in fs), sum(hours.values())
            out.append(f"| {name} | all | {len(fs)} | {len(fs) / h:.1f} | {t} ({t / len(fs):.0%}) | "
                       f"{sum(f['in_reach'] for f in fs)} | {len(fs) - t} |")
    for name, fs in an["triggers"].items():
        if not fs or "any tinted piece" in name:
            continue
        by = collections.defaultdict(list)
        for f in fs:
            by[f["what"]].append(f)
        out += ["", f"**{name}: what set it off** ({len(by)} kinds, the first {min(top, len(by))})", "",
                "| what | firings | number followed | ...in its reach | none | where |", "|---|---|---|---|---|---|"]
        for what, rows in sorted(by.items(), key=lambda kv: -len(kv[1]))[:top]:
            t = sum(f["followed"] for f in rows)
            where = collections.Counter(f["where"] for f in rows)
            eg = collections.Counter(f["eg"] for f in rows if "eg" in f).most_common(1)
            out.append(f"| {what}{f' (0x{eg[0][0]:04X} ...)' if eg else ''} | {len(rows)} | {t} | "
                       f"{sum(f['in_reach'] for f in rows)} | {len(rows) - t} | "
                       f"{', '.join(f'{w} {n}' for w, n in where.most_common(3))} |")
    out += ["", "**The ground default's shape on the mechanics that have a rule**, each as if neither its rule nor any "
                "capture knew its hue:", "", "| rule | pieces | hue | firings | number followed | ...in its reach |",
            "|---|---|---|---|---|---|"]
    out += [f"| {r['rule']} | {'ground art' if r['kind'] == 'art' else 'moving effects'} | {r['hue']} | {r['firings']} | "
            f"{r['followed']} | {r['in_reach']} |" for r in an["rules"]]
    by = collections.defaultdict(list)
    for r in an["reach"]:
        by[r["what"]].append(r)
    out += ["", "**The reach default**: each known special's emote with a delay and a radius round the monster; the "
                "numbers on Logan at its delay; those from beyond the radius believed (the default's firings: the "
                f"first from each distance in a capture); and what a window {CONTROL_S:g} s later gives by chance.", "",
            "| emote (type) | emotes | a number at its delay | the monster's distance then | radius believed | "
            "fired (believed -> seen) | by chance |", "|---|---|---|---|---|---|---|"]
    for what, rows in sorted(by.items(), key=lambda kv: -len(kv[1])):
        ds = sorted(d for r in rows for d in r["hit"])
        fired = [r["fired"] for r in rows if r["fired"]]
        out.append(f"| {what} | {len(rows)} | {sum(bool(r['hit']) for r in rows)} | "
                   f"{f'{ds[0]}-{ds[-1]}' if ds else '-'} | {rows[0]['radius']} | "
                   f"{', '.join(f'{a} -> {b}' for a, b in fired) or '-'} | {sum(r['chance'] for r in rows)} |")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag", action="append", help="capture tags (default: every calibration tag and EXTRA_TAGS)")
    ap.add_argument("--since", metavar="YYYYMMDD", help="every capture of 0.5 MB or more begun on or after that day")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "default_scan"))
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--top", type=int, default=12, help="this many of what set each trigger off")
    ap.add_argument("--write", action="store_true",
                    help="write harness/data/seen_cues.json from these captures (what tamer's defaults take for seen) "
                         "and stop")
    ap.add_argument("--json", help="write the analysis here")
    a = ap.parse_args(argv)
    os.makedirs(a.cache, exist_ok=True)
    tags = sorted(set(a.tag or []) | set(since_tags(a.logs, a.since) if a.since else [])) or default_tags()
    caps = {}
    import cpu_budget
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, a.jobs), initializer=cpu_budget.worker_init) as ex:
        jobs = {tag: ex.submit(load, a.logs, tag, a.cache) for tag in tags}
        for tag, job in jobs.items():
            try:
                caps[tag] = job.result()
            except (ValueError, OSError, KeyError, IndexError) as e:   # a capture whose rows don't match its packets
                print(f"{tag}: skipped ({type(e).__name__}: {e})", file=sys.stderr)
    if a.write:
        path = os.path.join(HARNESS, "data", "seen_cues.json")
        doc = write_seen(caps, path)
        print(f"{path}: {len(doc['captures'])} captures, {len(doc['art_hues'])} art hues, {len(doc['fx_hues'])} effect "
              f"hues, {len(doc['emotes'])} emotes")
        return 0
    an = analyze(caps)
    print(f"{len(caps)} captures: {', '.join(sorted(caps))}\n")
    print(render(an, a.top))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(an, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
