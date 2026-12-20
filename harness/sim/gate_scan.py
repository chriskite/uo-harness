"""Every moongate seen inside a known dungeon in the live captures: the data the runner's ghost (and the corpse run's
way out) reads, harness/data/moongates.json (escape.dungeon_gates).

python harness/sim/gate_scan.py [--logs DIR] [--out harness/data/moongates.json] [tag ...]
Every S2C world item (0x1A, 0xF3) with moongate art (moongate.GATE_GRAPHICS) whose tile lies in a known dungeon's boxes
(escape.dungeon_at, on the facet of the last 0xBF 0x08 map change): its tile, z, hue, art, serials, the level
(dungeon_day.place_of), the first and last sighting and whether it was ever sent while we were alive or only while a
ghost (our body in world.state.GHOST_BODIES: the death gates). Hue 0 ones are left out (counted in the note): a
player's Gate Travel, short-lived, a new serial each (live 2026-10-24 .. 2026-11-15, SSC level 2 and others). The
survey (printed, not written): every other ground item inside a dungeon with a gate hue (2820-2826) or art in the
client's moongate ranges, so another gate art shows (none did, 2026-12-14: every gate is 0x0F6C).
"""
from __future__ import annotations

import argparse
import collections
import datetime
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "harness"))
import dungeon_day  # noqa: E402
import escape  # noqa: E402
import moongate  # noqa: E402
from world import parsers  # noqa: E402
from world.state import GHOST_BODIES  # noqa: E402

OUT = os.path.join(REPO, "harness", "data", "moongates.json")
GATE_HUES = range(2820, 2827)
# the client's moongate art (tiledata names "moongate"/"red moongate"/"black moongate": ranges, their animation frames)
GATE_ART = {*range(0x0F6C, 0x0F71), *range(0x0DDA, 0x0DDF), *range(0x1AF3, 0x1AFC), *range(0x1FCB, 0x1FDF)}
HUE_NAMES = {2822: "golden moongate", 2820: "crimson moongate", 2825: "death gate"}
IDS = ('"0x1A"', '"0xF3"', '"0x1B"', '"0x20"', '"0xBF"')


def scan(path: str) -> tuple[list, list]:
    """(sightings, survey) of one capture's jsonl: sightings [t, serial, graphic, x, y, z, hue, facet, ghost] of
    moongate art in a dungeon box; survey [graphic, hue, x, y, facet] of the other gate-like ground items in one."""
    me, body, facet = None, None, 0
    seen, survey = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            head = line[:48]
            if '"s2c"' not in head or not any(i in head for i in IDS):
                continue
            try:
                row = json.loads(line)
                p = bytes.fromhex(row["hex"])
            except (ValueError, KeyError):
                continue
            if len(p) < row.get("len", 0) and p[0] not in (0x1A, 0xF3):
                continue                    # the jsonl keeps 64 bytes of a packet: the long ones aren't ours
            pid = p[0]
            if pid == 0xBF:
                if p[3:5] == b"\x00\x08" and len(p) >= 6:
                    facet = p[5]
                continue
            try:
                d = parsers.parse_packet("s2c", p)
            except Exception:
                continue
            if not d:
                continue
            if pid == 0x1B:
                me, body = d.get("serial"), d.get("graphic")
                continue
            if pid == 0x20:
                if d.get("serial") == me:
                    body = d.get("graphic")
                continue
            if pid == 0xF3 and d.get("data_type") not in (0, None):
                continue                    # a multi
            g, x, y = d.get("graphic"), d.get("x"), d.get("y")
            hue = d.get("hue") or 0
            if x is None or (g not in moongate.GATE_GRAPHICS and g not in GATE_ART and hue not in GATE_HUES):
                continue
            if escape.dungeon_at((x, y), facet) is None:
                continue
            if g in moongate.GATE_GRAPHICS:
                seen.append([row["t"], d["serial"], g, x, y, d.get("z"), hue, facet, body in GHOST_BODIES])
            else:
                survey.append([g, hue, x, y, facet])
    return seen, survey


def _when(t: float) -> str:
    return datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tags", nargs="*", help="capture tags (default: every logs/session_*.jsonl)")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    paths = ([os.path.join(a.logs, f"session_{t}.jsonl") for t in a.tags] if a.tags
             else sorted(glob.glob(os.path.join(a.logs, "session_*.jsonl"))))
    gates = {}                           # (dungeon, x, y) -> the record
    survey = collections.Counter()
    spell = set()                        # hue 0: a player's Gate Travel (serials)
    import cpu_budget
    with ProcessPoolExecutor(max_workers=cpu_budget.workers(), initializer=cpu_budget.worker_init) as ex:
        for path, (seen, sv) in zip(paths, ex.map(scan, paths, chunksize=1)):
            tag = os.path.basename(path)[len("session_"):-len(".jsonl")]
            for g, hue, x, y, fac in sv:
                survey[(escape.dungeon_at((x, y), fac)["name"], g, hue)] += 1
            for t, serial, g, x, y, z, hue, fac, ghost in seen:
                if not hue:
                    spell.add(serial)
                    continue
                dname = escape.dungeon_at((x, y), fac)["name"]
                r = gates.setdefault((dname, x, y), {
                    "at": [x, y, z], "hue": hue, "name": HUE_NAMES.get(hue, f"moongate hue {hue}"), "graphic": g,
                    "level": (dungeon_day.place_of(x, y, fac) or (None, None, None))[2], "serials": [],
                    "first": t, "last": t, "first_capture": tag, "last_capture": tag, "captures": set(),
                    "seen_alive": False, "seen_ghost": False, "hues": set()})
                r["first"], r["last"] = min(r["first"], t), max(r["last"], t)
                if t <= r["first"]:
                    r["first_capture"] = tag
                if t >= r["last"]:
                    r["last_capture"] = tag
                if f"0x{serial:08X}" not in r["serials"]:
                    r["serials"].append(f"0x{serial:08X}")
                r["captures"].add(tag)
                r["hues"].add(hue)
                r["seen_ghost" if ghost else "seen_alive"] = True
    out = collections.defaultdict(list)
    for (dname, _, _), r in sorted(gates.items()):
        hues = sorted(r.pop("hues"))
        if len(hues) > 1:
            r["hue_also"] = [h for h in hues if h != r["hue"]]
        r["captures"] = len(r["captures"])
        r["first"], r["last"] = _when(r["first"]), _when(r["last"])
        out[dname].append(r)
    doc = {
        "note": ("every moongate (moongate.GATE_GRAPHICS) the server sent inside a known dungeon's boxes "
                 "(escape.dungeon_at) in the live captures, by python harness/sim/gate_scan.py; read by "
                 "escape.dungeon_gates with each scenario's `gates` and `death_gates` and the store's learned ones "
                 "(memory meta 'moongates:<dungeon>'). seen_alive false: sent only while we were a ghost (a death "
                 "gate, wiki Moongates: 'Seen only by dead players'); level: dungeon_day.place_of (other: a level the "
                 "scenario doesn't hunt); first_capture/last_capture: the logs/session_<tag>.jsonl of the first and "
                 f"last sighting. Left out: {len(spell)} hue-0 moongates (a player's Gate Travel, short-lived)"),
        "captures": len(paths),
        "dungeons": {k: out[k] for k in sorted(out)},
    }
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    for dname, rows in doc["dungeons"].items():
        print(f"{dname}: {len(rows)}")
        for r in rows:
            print(f"  {tuple(r['at'])} {r['name']:<16} hue {r['hue']} art 0x{r['graphic']:04X} level {r['level']} "
                  f"{'alive' if r['seen_alive'] else 'ghost only'} {r['captures']} captures {r['first']} .. "
                  f"{r['last']} {','.join(r['serials'])}")
    if survey:
        print("other gate-like ground items in a dungeon (dungeon, art, hue: sightings):")
        for (dname, g, hue), n in survey.most_common(40):
            print(f"  {dname} 0x{g:04X} hue {hue}: {n}")


if __name__ == "__main__":
    main()
