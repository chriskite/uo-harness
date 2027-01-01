"""Where Tidal Tomb goes wrong for the hunt runner: a heat map per level of Logan's deaths, the pets' deaths, the pets
wiped twice, the hurt and losing-fight leaves and the damage on Logan an hour spent there, with the monsters met there.

    python harness/tt_heatmap.py [--level 3] [--cell 5] [--since 2026-12-12] [--png logs/reviews/tt3_heat.png]
        [--logs logs] [--db harness/data/harness.db] [--all-levels]

Sources, all read-only:
- the runner's Tidal Tomb tasks: every logs/tasks/hunt-*.log that names Tidal Tomb, its window (the id's start to its
  log's last line), its pets (the "pets (tamed pets ...)" line) and its pet deaths ("<pet> is dead: its ghost ...");
- the captures of those windows (logs/session_<tag>.jsonl, dungeon_day.candidates): the proxy's `step` rows give where
  Logan stood and for how long (the time from a step to the next, at most STAND_MAX_S on one tile, TELEPORT_S where the
  next step starts elsewhere), the overhead "-N" (0xAE from his serial or a pet's) the damage taken; nothing after his
  death in a task counts (the ghost's walk);
- the store (job_events, the hunt's): `death` (Logan's, two rows a death), `no_dip` and its older name `regroup` (the
  pets wiped twice at one group; one incident per 60 s), `leave` / `leave_called_off` / `escape` for a losing fight or
  low hits, and `fight` rows (each monster fought, its end tile, fight_s, hits_lost) for the monsters of each cell and
  the damage's attribution (a number on Logan goes to the fights running at that instant).

Writes the multi-panel PNG (the map's radar picture behind it, game coordinates on the axes) and prints the ranked
cells and rooms (ROOMS) with their hours, deaths, wipes, damage an hour and top monsters.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import glob
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import cpu_budget  # noqa: E402
import damage_review  # noqa: E402
import dungeon_day  # noqa: E402

SCENARIO = os.path.join(HERE, "data", "sim", "tidal_tomb.json")
TT_BOX = (6580, 1880, 7450, 2260)           # every level and Marinerbane's room, facet 0
STAND_MAX_S = 300.0                         # one tile's time from a step to the next at most (a long stand, a stall)
TELEPORT_S = 5.0                            # ...the next step starting elsewhere: a teleporter, a gate ride
PET_POS_S = 30.0                            # a pet death's tile: Logan's within this of it
WIPE_MERGE_S, WIPE_MERGE_R = 60.0, 12       # wiped-twice rows this close are one incident (regroup logged several)
DEATH_MERGE_S = 5.0                         # the store logs a death twice
HURT_LEAVE = re.compile(r"losing fight|below \d+%|hits \d+/\d+|attackers")
PETS_LINE = re.compile(r"pets \(tamed pets[^)]*\): (.*)")
PET_DEAD = re.compile(r"^(\S+) is dead: its ghost")
# Level 3's rooms, read off the map (the PNG outlines them): (name, x0, y0, x1, y1), the first holding a tile names it.
# The NE room is the big cave round the dark pool (7205-7240, 2015-2050): in from the centre by the bridge at y ~2030,
# from the N loop at (7205, 1990), down to the E-mid room by the ladder at (7195, 2075).
ROOMS = {
    "3": [
        ("NE room", 7188, 1993, 7257, 2072),
        ("N loop", 7150, 1906, 7257, 1992),
        ("NW room", 7080, 1930, 7149, 1985),
        ("centre bridge", 7150, 2018, 7187, 2052),
        ("centre cave", 7095, 1986, 7160, 2065),
        ("E-mid room", 7176, 2073, 7225, 2128),
        ("mid island", 7140, 2073, 7175, 2128),
        ("W side", 7047, 1986, 7094, 2160),
        ("W-centre", 7095, 2066, 7139, 2128),
        ("S corridor", 7095, 2129, 7205, 2160),
        ("SE loop", 7206, 2129, 7257, 2223),
        ("arrival / S", 7120, 2161, 7205, 2223),
        ("SW room", 7047, 2161, 7119, 2223),
    ],
}
FOCUS = {"3": "NE room"}                    # the room the report sets against the rest of its level


def levels() -> dict[str, tuple[int, int, int, int]]:
    """Level name -> (x0, y0, x1, y1) from the scenario: level 1 its `area`, the others the runner's levels."""
    sc = json.load(open(SCENARIO, encoding="utf-8"))
    out = {"1": tuple(sc["area"])}
    for lv in sc["runner"]["levels"]:
        if lv.get("area"):
            out[lv["name"]] = tuple(lv["area"])
    return out


def level_of(x, y, lvs) -> str | None:
    return next((n for n, (a, b, c, d) in lvs.items() if a <= x <= c and b <= y <= d), None)


def in_tt(x, y) -> bool:
    return TT_BOX[0] <= x <= TT_BOX[2] and TT_BOX[1] <= y <= TT_BOX[3]


def hms(t) -> str:
    return datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S")


# ------------------------------------------------------------------ the tasks
def tt_tasks(logs: str, since: float) -> list[dict]:
    """The runner's Tidal Tomb tasks started from `since`: {id, start, end, pets {serial: name}, pet_deaths [(t, name)],
    lines [(t, text)]}."""
    out = []
    for path in sorted(glob.glob(os.path.join(logs, "tasks", "hunt-*.log"))):
        tid = os.path.basename(path)[:-4]
        start = dungeon_day.task_start(tid)
        if start is None or start < since:
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            if "Tidal Tomb" not in f.read():
                continue
        lines = damage_review.task_log(logs, tid, start)
        if not lines:
            continue
        pets, deaths = {}, []
        for t, ln in lines:
            m = PETS_LINE.search(ln)
            if m:
                for part in m.group(1).split(","):
                    bits = part.split()
                    if len(bits) >= 2 and bits[-1].startswith("0x"):
                        pets[int(bits[-1], 16)] = " ".join(bits[:-1])
            m = PET_DEAD.match(ln)
            if m:
                deaths.append((t, m.group(1)))
        out.append({"id": tid, "start": start, "end": lines[-1][0] + 2.0, "pets": pets, "pet_deaths": deaths,
                    "lines": lines})
    return out


# ------------------------------------------------------------------ the captures
def scan_capture(path: str, windows: list[tuple[float, float]], pet_serials: set[int]) -> dict:
    """One capture's rows inside `windows`: steps [(t, fx, fy, tx, ty)] in Tidal Tomb's box and numbers [(t, serial,
    n)] over its own character (0x1B's serial) or a pet of `pet_serials`."""
    steps, numbers = [], []
    me = None
    starts = [w[0] for w in windows]

    def inside(t):
        i = bisect.bisect_right(starts, t) - 1
        return i >= 0 and t < windows[i][1]

    with open(path, "rb") as f:
        for ln in f:
            head = ln[:40]
            if ln.startswith(b'{"ev": "step"'):
                r = json.loads(ln)
                if inside(r["t"]) and in_tt(*r["to"]):
                    steps.append((r["t"], r["from"][0], r["from"][1], r["to"][0], r["to"][1]))
            elif b'"id": "0x1B"' in head and b'"dir": "s2c"' in head:
                r = json.loads(ln)
                me = int(r["hex"][2:10], 16)
            elif b'"id": "0xFF"' in head and b'"dir": "s2c"' in head and b'ff001500000025' in ln:
                r = json.loads(ln)
                if not inside(r["t"]):
                    continue
                h = bytes.fromhex(r["hex"])
                if len(h) >= 21 and h[11] not in (8, 14, 15):
                    serial = int.from_bytes(h[17:21], "big")
                    amt = int.from_bytes(h[7:11], "big")
                    if amt > 0 and (serial == me or serial in pet_serials):
                        numbers.append((r["t"], serial if serial in pet_serials else 0, amt))
            elif b'"id": "0xAE"' in head and b'"dir": "s2c"' in head:
                i = ln.find(b'"hex": "')
                if i < 0:
                    continue
                serial = int(ln[i + 14:i + 22], 16)
                if serial != me and serial not in pet_serials:
                    continue
                r = json.loads(ln)
                if not inside(r["t"]):
                    continue
                h = bytes.fromhex(r["hex"])
                if h[9] != 0:                        # a number is regular speech
                    continue
                text = h[48:].decode("utf-16-be", "replace").split("\0")[0]
                if text[:1] == "-" and text[1:].isdigit():
                    numbers.append((r["t"], serial if serial in pet_serials else 0, int(text[1:])))
    return {"steps": steps, "numbers": numbers}


def trails(tasks: list[dict], logs: str, deaths: list[dict]) -> None:
    """Each task's `trail` [(t, x, y, dwell_s)] and `numbers` [(t, who, n)] (who 0 Logan, else the pet's serial),
    cut at Logan's first death in it."""
    windows = sorted((k["start"], k["end"]) for k in tasks)
    pets = set().union(*(k["pets"] for k in tasks)) if tasks else set()
    steps, numbers = [], []
    for tag in sorted({tag for a, b in windows for tag in dungeon_day.candidates(logs, a, b)}):
        got = scan_capture(os.path.join(logs, f"session_{tag}.jsonl"), windows, pets)
        steps += got["steps"]
        numbers += got["numbers"]
    steps.sort()
    numbers.sort()
    st = [s[0] for s in steps]
    nt = [n[0] for n in numbers]
    for k in tasks:
        died = next((d["t"] for d in deaths if k["start"] <= d["t"] <= k["end"]), None)
        end = min(k["end"], died) if died is not None else k["end"]
        k["died"] = died
        a, b = bisect.bisect_left(st, k["start"]), bisect.bisect_right(st, end)
        mine = steps[a:b]
        trail = []
        for i, (t, _fx, _fy, x, y) in enumerate(mine):
            if i + 1 < len(mine):
                n = mine[i + 1]
                cap = STAND_MAX_S if (n[1], n[2]) == (x, y) else TELEPORT_S
                dwell = min(n[0] - t, cap)
            else:
                dwell = min(end - t, TELEPORT_S)
            trail.append((t, x, y, max(dwell, 0.0)))
        k["trail"] = trail
        a, b = bisect.bisect_left(nt, k["start"]), bisect.bisect_right(nt, end)
        k["numbers"] = numbers[a:b]


def where(k: dict, t: float, within: float = PET_POS_S):
    """Logan's tile at `t` in task `k`'s trail (the last step at or before it, within `within`)."""
    ts = k.setdefault("_ts", [p[0] for p in k["trail"]])
    i = bisect.bisect_right(ts, t) - 1
    if i >= 0 and t - k["trail"][i][0] <= within + k["trail"][i][3]:
        return k["trail"][i][1], k["trail"][i][2]
    return None


# ------------------------------------------------------------------ the store
def store_events(db: str, since: float) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("SELECT t, kind, x, y, data FROM job_events WHERE job='hunt' AND facet=0 AND t >= ? AND "
                       "x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND kind IN "
                       "('fight','death','no_dip','regroup','leave','leave_called_off','escape') ORDER BY t",
                       (since, TT_BOX[0], TT_BOX[2], TT_BOX[1], TT_BOX[3])).fetchall()
    con.close()
    out = {"fights": [], "deaths": [], "wipes": [], "leaves": []}
    for t, kind, x, y, data in rows:
        d = json.loads(data)
        if kind == "fight":
            out["fights"].append({"t": t, "x": x, "y": y, "name": (d.get("name") or "?").removeprefix("a ")
                                  .removeprefix("an "), "s": d.get("fight_s") or 0.0,
                                  "lost": d.get("hits_lost") or 0, "outcome": d.get("outcome")})
        elif kind == "death":
            if out["deaths"] and t - out["deaths"][-1]["t"] <= DEATH_MERGE_S:
                continue
            out["deaths"].append({"t": t, "x": x, "y": y, "reason": d.get("reason", "")})
        elif kind in ("no_dip", "regroup"):
            w = out["wipes"]
            if w and t - w[-1]["t"] <= WIPE_MERGE_S and max(abs(x - w[-1]["x"]), abs(y - w[-1]["y"])) <= WIPE_MERGE_R:
                w[-1]["group"] = sorted(set(w[-1]["group"]) | set(d.get("group") or ()))
                continue
            w.append({"t": t, "x": x, "y": y, "group": d.get("group") or [], "kind": kind})
        else:
            why = d.get("why") or ""
            if kind == "escape" or HURT_LEAVE.search(why):
                out["leaves"].append({"t": t, "x": x, "y": y, "kind": kind, "why": why})
    return out


# ------------------------------------------------------------------ the grid
BLOCK = 15                                  # a level without ROOMS: its rates by BLOCK x BLOCK squares
MIN_RATE_S = 300                            # a rate shown or ranked: from this much time there


def blank() -> dict:
    return {"s": 0.0, "dmg": 0, "pet_dmg": 0, "deaths": [], "pet_deaths": [], "wipes": [], "leaves": [],
            "fights": collections.Counter(), "mob_dmg": collections.Counter(), "mob_lost": collections.Counter()}


def room_name(level: str, x: int, y: int) -> str:
    rooms = ROOMS.get(level)
    if not rooms:
        return f"({x // BLOCK * BLOCK}, {y // BLOCK * BLOCK})"
    return next((n for n, a, b, c, d in rooms if a <= x <= c and b <= y <= d), "other")


def build(tasks, ev, lvs, cell: int) -> dict:
    """{"cells": {level: {(x // cell, y // cell): bucket}}, "rooms": {level: {room: bucket}}, "levels": {level:
    bucket}}, a bucket {s: Logan's seconds there, dmg / pet_dmg: the numbers on him / the pets there, deaths,
    pet_deaths, wipes, leaves: the incidents, fights: kind -> fights ended there, mob_lost: kind -> their hits_lost,
    mob_dmg: kind -> the numbers on him there while one of that kind was fought (split between the kinds)}."""
    cells = collections.defaultdict(lambda: collections.defaultdict(blank))
    rooms = collections.defaultdict(lambda: collections.defaultdict(blank))
    whole = collections.defaultdict(blank)

    def buckets(x, y):
        lv = level_of(x, y, lvs)
        if lv is None:
            return ()
        return cells[lv][(x // cell, y // cell)], rooms[lv][room_name(lv, x, y)], whole[lv]

    def task_at(t):
        return next((k["id"] for k in tasks if k["start"] <= t <= k["end"]), "-")

    fights = ev["fights"]
    ft = [f["t"] for f in fights]
    longest = max((f["s"] for f in fights), default=0.0) + 1.0
    for k in tasks:
        for _t, x, y, s in k["trail"]:
            for g in buckets(x, y):
                g["s"] += s
        for t, who, n in k["numbers"]:
            at = where(k, t)
            if at is None:
                continue
            if who:
                for g in buckets(*at):
                    g["pet_dmg"] += n
                continue
            on = {f["name"] for f in fights[bisect.bisect_left(ft, t - 1.0):bisect.bisect_right(ft, t + longest)]
                  if f["t"] - f["s"] - 1.0 <= t and max(abs(f["x"] - at[0]), abs(f["y"] - at[1])) <= 14}
            for g in buckets(*at):
                g["dmg"] += n
                for name in on or {"(no fight logged)"}:
                    g["mob_dmg"][name] += n / max(len(on), 1)
        for t, name in k["pet_deaths"]:
            at = where(k, t)
            if at is not None:
                for g in buckets(*at):
                    g["pet_deaths"].append({"t": t, "pet": name, "task": k["id"], "x": at[0], "y": at[1]})
    for f in fights:
        for g in buckets(f["x"], f["y"]):
            g["fights"][f["name"]] += 1
            g["mob_lost"][f["name"]] += f["lost"]
    for what in ("deaths", "wipes", "leaves"):
        for e in ev[what]:
            for g in buckets(e["x"], e["y"]):
                g[what].append({**e, "task": task_at(e["t"])})
    return {"cells": cells, "rooms": rooms, "levels": whole}


def problems(r: dict) -> int:
    return len(r["deaths"]) + len(r["pet_deaths"]) + len(r["wipes"]) + len(r["leaves"])


def score(r: dict) -> float:
    """A place's trouble: a Logan death 10, a wipe twice 4, a hurt leave 2, a pet death 1."""
    return 10 * len(r["deaths"]) + len(r["pet_deaths"]) + 4 * len(r["wipes"]) + 2 * len(r["leaves"])


def per_h(v, s: float):
    return v / (s / 3600) if s >= MIN_RATE_S else float("nan")


def top_mobs(r: dict, n: int = 4) -> str:
    dmg = {k: v for k, v in r["mob_dmg"].items() if k != "(no fight logged)"}
    if dmg:
        return ", ".join(f"{k} {v:.0f}" for k, v in sorted(dmg.items(), key=lambda kv: -kv[1])[:n])
    return ", ".join(f"{k} x{v}" for k, v in r["fights"].most_common(n)) or "-"


def table(rows: list[tuple[str, dict]]) -> str:
    out = ["| where | hours | Logan deaths | pet deaths | wiped twice | hurt leaves | fights | dmg on Logan | "
           "Logan dmg/h | pet dmg/h | problems/h | top monsters (dmg on Logan while fought) |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, r in rows:
        out.append(f"| {name} | {r['s'] / 3600:.2f} | {len(r['deaths'])} | {len(r['pet_deaths'])} | "
                   f"{len(r['wipes'])} | {len(r['leaves'])} | {sum(r['fights'].values())} | {r['dmg']} | "
                   f"{per_h(r['dmg'], r['s']):.0f} | {per_h(r['pet_dmg'], r['s']):.0f} | "
                   f"{per_h(problems(r), r['s']):.1f} | {top_mobs(r)} |")
    return "\n".join(out)


def poisson_tail(k: int, mu: float) -> float:
    """P(X >= k) for X ~ Poisson(mu)."""
    import math
    if k <= 0:
        return 1.0
    term, cdf = math.exp(-mu), 0.0
    for i in range(k):
        cdf += term
        term *= mu / (i + 1)
    return max(0.0, 1.0 - cdf)


def contrast(rooms: dict, focus: str) -> str:
    """The focus room against the rest of its level: each count an hour in both, the ratio, and the chance of as many
    there or more were the incidents spread by the time spent (Poisson)."""
    if focus not in rooms:
        return f"{focus}: no time there"
    f = rooms[focus]
    rest = blank()
    for name, r in rooms.items():
        if name == focus:
            continue
        rest["s"] += r["s"]
        rest["dmg"] += r["dmg"]
        rest["pet_dmg"] += r["pet_dmg"]
        for k in ("deaths", "pet_deaths", "wipes", "leaves"):
            rest[k] += r[k]
        for k in ("fights", "mob_dmg", "mob_lost"):
            rest[k].update(r[k])
    hf, hr = f["s"] / 3600, rest["s"] / 3600
    share = hf / (hf + hr) if hf + hr else 0.0
    out = [f"{focus}: {hf:.2f} h of the level's {hf + hr:.2f} h ({share:.0%} of the time), "
           f"{sum(f['fights'].values())} of {sum(f['fights'].values()) + sum(rest['fights'].values())} fights",
           "| count | there | rest of level | there /h | rest /h | ratio | P(as many there by chance) |",
           "|---|---|---|---|---|---|---|"]
    for label, a, b in (("Logan deaths", len(f["deaths"]), len(rest["deaths"])),
                        ("pets wiped twice", len(f["wipes"]), len(rest["wipes"])),
                        ("hurt / losing-fight leaves", len(f["leaves"]), len(rest["leaves"])),
                        ("pet deaths", len(f["pet_deaths"]), len(rest["pet_deaths"])),
                        ("all problems", problems(f), problems(rest))):
            ra, rb = a / hf if hf else float("nan"), b / hr if hr else float("nan")
            p = poisson_tail(a, (a + b) * share)
            out.append(f"| {label} | {a} | {b} | {ra:.2f} | {rb:.2f} | "
                       f"{ra / rb if rb else float('inf'):.1f}x | {p:.3f} |")
    for label, a, b in (("damage on Logan", f["dmg"], rest["dmg"]), ("damage on the pets", f["pet_dmg"],
                                                                     rest["pet_dmg"])):
        ra, rb = a / hf if hf else float("nan"), b / hr if hr else float("nan")
        out.append(f"| {label} | {a} | {b} | {ra:.0f} | {rb:.0f} | {ra / rb if rb else float('inf'):.1f}x | - |")
    nf, nr = sum(f["fights"].values()) or 1, sum(rest["fights"].values()) or 1
    out.append("")
    out.append(f"Kinds fought in the {focus} (fights there, share there vs the rest of the level; hits lost in those "
               f"fights; numbers on Logan while fought):")
    for kind, n in f["fights"].most_common(10):
        out.append(f"  {kind}: {n} fights ({n / nf:.0%} vs {rest['fights'][kind] / nr:.0%}), hits lost "
                   f"{f['mob_lost'][kind]}, on Logan {f['mob_dmg'][kind]:.0f}")
    groups = collections.Counter(k for w in f["wipes"] for k in w["group"])
    if groups:
        out.append("  in its wipes-twice groups: " + ", ".join(f"{k} x{v}" for k, v in groups.most_common()))
    return "\n".join(out)


# ------------------------------------------------------------------ the picture
def png(grid: dict, lvs: dict, level: str, cell: int, path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.patches as patches
    import matplotlib.pyplot as plt
    import numpy as np
    import facet
    x0, y0, x1, y1 = lvs[level]
    w, h = x1 - x0 + 1, y1 - y0 + 1
    try:
        rgb = facet.MapRadar(0).rgb(x0, y0, x1 + 1, y1 + 1)
        bg = np.frombuffer(bytes(rgb), dtype=np.uint8).reshape(h, w, 3)
    except Exception:                                     # no install files: a blank background
        bg = np.zeros((h, w, 3), dtype=np.uint8)
    cells = grid["cells"].get(level, {})
    rooms = grid["rooms"].get(level, {})
    named = ROOMS.get(level, [])
    cx0, cy0 = x0 // cell, y0 // cell
    nx, ny = x1 // cell - cx0 + 1, y1 // cell - cy0 + 1
    ext = (cx0 * cell, (cx0 + nx) * cell, (cy0 + ny) * cell, cy0 * cell)

    def by_cell(fn):
        a = np.full((ny, nx), np.nan)
        for (cx, cy), g in cells.items():
            v = fn(g)
            if v:
                a[cy - cy0, cx - cx0] = v
        return a

    def by_room(fn):
        """Each visited cell coloured by its room's value (its centre tile's room); a room under MIN_RATE_S blank."""
        a = np.full((ny, nx), np.nan)
        for (cx, cy), g in cells.items():
            if g["s"] <= 0:
                continue
            r = rooms.get(room_name(level, cx * cell + cell // 2, cy * cell + cell // 2))
            if r is not None and r["s"] >= MIN_RATE_S:
                a[cy - cy0, cx - cx0] = fn(r)
        return a

    panels = [
        ("minutes Logan spent there (cells)", by_cell(lambda g: g["s"] / 60), "viridis", None),
        ("problems there, raw (death 10, wiped twice 4, hurt leave 2, pet death 1)", by_cell(score), "Reds", "marks"),
        ("damage on Logan there, raw (cells)", by_cell(lambda g: g["dmg"]), "magma", "deaths"),
        (f"problems an hour, by room (rooms with {MIN_RATE_S // 60}+ min)",
         by_room(lambda r: problems(r) / (r["s"] / 3600)), "Reds", lambda r: f"{problems(r) / (r['s'] / 3600):.1f}/h"
         f"\n{len(r['deaths'])}d {len(r['wipes'])}w {len(r['pet_deaths'])}p\n{r['s'] / 3600:.1f} h"),
        ("damage on Logan an hour, by room", by_room(lambda r: r["dmg"] / (r["s"] / 3600)), "magma",
         lambda r: f"{r['dmg'] / (r['s'] / 3600):.0f}/h"),
        ("damage on the pets an hour, by room", by_room(lambda r: r["pet_dmg"] / (r["s"] / 3600)), "magma",
         lambda r: f"{r['pet_dmg'] / (r['s'] / 3600) / 1000:.0f}k/h"),
    ]
    tall = h / w
    fig, axes = plt.subplots(2, 3, figsize=(21, 2 * 6.5 * min(max(tall, 0.55), 1.6) + 1.5))
    for ax, (title, vals, cmap, extra) in zip(axes.flat, panels):
        ax.imshow(bg, extent=(x0, x1 + 1, y1 + 1, y0))
        im = ax.imshow(vals, extent=ext, alpha=0.65, cmap=cmap, interpolation="nearest")
        fig.colorbar(im, ax=ax, shrink=0.75)
        for name, a, b, c, d in named:
            ax.add_patch(patches.Rectangle((a, b), c - a + 1, d - b + 1, fill=False, ec="cyan", lw=0.7, ls="--"))
            if callable(extra):
                r = rooms.get(name)
                label = name if r is None or r["s"] < MIN_RATE_S else f"{name}\n{extra(r)}"
            else:
                label = name
            ax.text(a + 1, b + 2, label, color="cyan", fontsize=6.5, va="top",
                    bbox={"fc": "black", "alpha": 0.45, "pad": 0.5, "lw": 0})
        if extra in ("marks", "deaths"):
            g_all = grid["levels"].get(level, blank())
            for e in g_all["deaths"]:
                ax.plot(e["x"], e["y"], "X", ms=13, mec="black", mfc="red")
                right = e["x"] > x0 + 0.6 * w
                ax.annotate(f"death {hms(e['t'])[:11]}", (e["x"], e["y"]), xytext=(-6 if right else 6, 6),
                            textcoords="offset points", ha="right" if right else "left", fontsize=7, color="white",
                            bbox={"fc": "red", "alpha": 0.75, "pad": 1})
            if extra == "marks":
                for e in g_all["wipes"]:
                    ax.plot(e["x"], e["y"], "o", ms=8, mec="black", mfc="orange")
                for e in g_all["pet_deaths"]:
                    ax.plot(e["x"], e["y"], ".", ms=7, color="yellow")
                for e in g_all["leaves"]:
                    ax.plot(e["x"], e["y"], "^", ms=8, mec="black", mfc="deepskyblue")
                ax.plot([], [], "X", mfc="red", mec="black", label="Logan death")
                ax.plot([], [], "o", mfc="orange", mec="black", label="pets wiped twice")
                ax.plot([], [], ".", color="yellow", label="pet death (Logan's tile then)")
                ax.plot([], [], "^", mfc="deepskyblue", mec="black", label="hurt / losing-fight leave")
                ax.legend(loc="lower left", fontsize=7)
        ax.set_title(title, fontsize=9.5)
        ax.set_xlim(x0, x1 + 1)
        ax.set_ylim(y1 + 1, y0)
        ax.set_xlabel("x")
        ax.set_ylabel("y")
    tot = grid["levels"].get(level, blank())
    fig.suptitle(f"Tidal Tomb level {level}, the hunt runner: {tot['s'] / 3600:.1f} h there, "
                 f"{len(tot['deaths'])} Logan deaths, {len(tot['pet_deaths'])} pet deaths, {len(tot['wipes'])} wiped "
                 f"twice, {len(tot['leaves'])} hurt leaves ({cell}x{cell}-tile cells)", fontsize=12)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=80)
    plt.close(fig)


# ------------------------------------------------------------------ the report
def report(grid, tasks, ev, lvs, level: str, cell: int, since: str) -> str:
    cells = grid["cells"].get(level, {})
    rooms = grid["rooms"].get(level, {})
    out = [f"Time and trouble by level (the runner's {len(tasks)} Tidal Tomb tasks from {since}):",
           table([(f"level {lv}", r) for lv, r in sorted(grid["levels"].items())]), ""]
    ranked = sorted(rooms.items(), key=lambda kv: (-score(kv[1]), -kv[1]["s"]))
    out += [f"Level {level} by room ({'ROOMS' if level in ROOMS else f'{BLOCK}x{BLOCK} squares'}; rates from "
            f"{MIN_RATE_S // 60}+ min there):", table(ranked[:20]), ""]
    if level in FOCUS:
        out += [contrast(rooms, FOCUS[level]), ""]
    worst = sorted(((c, g) for c, g in cells.items() if score(g) or (g["s"] >= MIN_RATE_S and g["dmg"])),
                   key=lambda cg: (-score(cg[1]), -per_h(cg[1]["dmg"], max(cg[1]["s"], MIN_RATE_S))))
    out += [f"Level {level}'s worst {cell}x{cell} cells (x0-x1, y0-y1) by trouble, then damage an hour:",
            table([(f"{c[0] * cell}-{c[0] * cell + cell - 1}, {c[1] * cell}-{c[1] * cell + cell - 1} "
                    f"[{room_name(level, c[0] * cell + cell // 2, c[1] * cell + cell // 2)}]", g)
                   for c, g in worst[:15]]), "", f"Level {level}'s incidents:"]
    tot = grid["levels"].get(level, blank())
    inc = [(e["t"], f"LOGAN DEATH ({e['x']}, {e['y']}) [{room_name(level, e['x'], e['y'])}] {e['task']}: "
                    f"{e['reason'][:120]}") for e in tot["deaths"]]
    inc += [(e["t"], f"wiped twice ({e['x']}, {e['y']}) [{room_name(level, e['x'], e['y'])}] {e['task']}: "
                     f"{', '.join(e['group'])}") for e in tot["wipes"]]
    inc += [(e["t"], f"{e['kind']} ({e['x']}, {e['y']}) [{room_name(level, e['x'], e['y'])}] {e['task']}: "
                     f"{e['why'][:110]}") for e in tot["leaves"]]
    inc += [(e["t"], f"pet death {e['pet']} ({e['x']}, {e['y']}) [{room_name(level, e['x'], e['y'])}] {e['task']}")
            for e in tot["pet_deaths"]]
    out += [f"  {hms(t)}  {s}" for t, s in sorted(inc)]
    hunted = [k for k in tasks if sum(s for _, x, y, s in k["trail"] if level_of(x, y, lvs) == level) >= 60]
    off = [(d, k["id"]) for d in ev["deaths"] if level_of(d["x"], d["y"], lvs) != level
           for k in hunted if k["start"] <= d["t"] <= k["end"]]
    if off:
        out += ["", f"Logan's deaths elsewhere in tasks that went to level {level} (the walks in and out):"]
        out += [f"  {hms(d['t'])}  ({d['x']}, {d['y']}) level {level_of(d['x'], d['y'], lvs) or '-'} {tid}: "
                f"{d['reason'][:140]}" for d, tid in off]
        out += ["    the store's incidents of that task's last 5 min: " + "; ".join(
            f"{hms(e['t'])[6:]} {what} ({e['x']}, {e['y']})" for what in ("wipes", "leaves")
            for e in ev[what] if d["t"] - 300 <= e["t"] <= d["t"]) for d, _ in off]
    return "\n".join(out)


def main(argv=None) -> int:
    cpu_budget.confine(idle=False)      # off the game's chiplet, below its priority (harness/cpu_budget.py)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--level", default="3")
    ap.add_argument("--cell", type=int, default=5)
    ap.add_argument("--since", default="2026-12-12", help="local date or ISO time: tasks started from it")
    ap.add_argument("--png", help="default logs/reviews/tt<level>_heat.png")
    ap.add_argument("--all-levels", action="store_true", help="a PNG and the report for every level")
    ap.add_argument("--logs", default=os.path.join(ROOT, "logs"))
    ap.add_argument("--db", default=os.path.join(HERE, "data", "harness.db"))
    a = ap.parse_args(argv)
    lvs = levels()
    since = dungeon_day.parse_local(a.since)
    tasks = tt_tasks(a.logs, since)
    ev = store_events(a.db, since)
    trails(tasks, a.logs, ev["deaths"])
    grid = build(tasks, ev, lvs, a.cell)
    print(f"{len(tasks)} Tidal Tomb tasks from {a.since}: {sum(len(k['trail']) for k in tasks)} steps, "
          f"{sum(len(k['numbers']) for k in tasks)} numbers")
    for lv in sorted(grid["levels"]) if a.all_levels else [a.level]:
        path = a.png if a.png and not a.all_levels else os.path.join(a.logs, "reviews", f"tt{lv}_heat.png")
        png(grid, lvs, lv, a.cell, path)
        print(f"\n## Level {lv} ({path})\n")
        print(report(grid, tasks, ev, lvs, lv, a.cell, a.since))
    return 0


if __name__ == "__main__":
    sys.exit(main())
