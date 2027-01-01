"""What a capture's time at sea was like, in the ocean simulator's own rates an hour (docs/SIM.md "The ocean"): the live
side of its parity check.

    python harness/sim/ocean_scan.py CAPTURE [--from HH:MM[:SS]] [--to HH:MM[:SS]] [CAPTURE ...] [--json]

CAPTURE: a session's path without its suffix (logs/session_20261231_213615). Time at sea: the gaps of up to SEA_GAP_S
between our ship's steps, Spyglass searches and throws. Hull, Sails and Guns lost: the falls of the Ship Menu's gauges
(what the crew mends between two readings hides a little).
"""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import replay  # noqa: E402
import fishing_combat as fc  # noqa: E402
from world.runtime import WorldRuntime  # noqa: E402

SEA_GAP_S = 60.0
LINES = (("small", "You catch a fish."), ("large", "You catch a large fish."), ("crab", "You catch a crab."),
         ("lobster", "You catch a lobster."), ("unique", "You have caught something unique."),
         ("spawns", "Something emerges from the water!"), ("spots", "You have completely fished out that location."),
         ("net_breaks", "Your fishing net has broken."), ("scans", "You search with your spyglass."),
         ("spyglasses", "You have worn out your spyglass."))
OUTCOMES = ("small", "large", "crab", "lobster", "unique", "spawns")
GAUGE = re.compile(r"^([\d,]+)/([\d,]+)$")


def measure(base: str, t0: float | None = None, t1: float | None = None) -> dict:
    """The capture's counts at sea between `t0` and `t1` (epoch seconds), with its `hours` there."""
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    c: collections.Counter = collections.Counter()
    sea = last = 0.0
    hits, gauges, kinds = None, None, {}
    lines = {text: k for k, text in LINES}

    def at_sea(t):
        nonlocal sea, last
        if last and t - last <= SEA_GAP_S:
            sea += t - last
        last = t
    for t, d, _src, p in replay.iter_packets(base):
        now[0] = t
        try:
            rt.feed_packet(d, p)
        except Exception:  # noqa: BLE001 - a packet the model can't read costs the scan nothing
            pass
        evs = rt.drain_events()
        if (t0 and t < t0) or (t1 and t > t1):
            continue
        me = rt.state.self
        if d == "s2c" and p[0] == 0xF6 and me.serial is not None and p.find(me.serial.to_bytes(4, "big"), 24) >= 0:
            c["tiles"] += 1
            at_sea(t)
        if p[0] in (0xA1, 0x11) and me.hits is not None:
            if hits is not None and me.hits < hits:
                c["hits_lost"] += hits - me.hits
            hits = me.hits
        for e in evs:
            ev = e.get("ev")
            if ev == "speech_heard":
                k = lines.get(e.get("text") or "")
                if k:
                    c[k] += 1
                    c["throws"] += k in OUTCOMES
                    at_sea(t)
            elif ev == "mobile_death" and last and t - last <= SEA_GAP_S:
                name = (kinds.get(e.get("serial")) or "").lower()
                c["kills"] += 1
                c["serpents"] += "sea serpent" in name
            elif ev == "gump_open" and e.get("gump_id") == fc.GUMP_SHIP_STATUS:
                g = [int(m[1].replace(",", "")) for m in map(GAUGE.match, e.get("lines") or ()) if m][:3]
                if len(g) == 3:
                    if gauges is not None:
                        for k, a, b in zip(("hull", "sails", "guns"), gauges, g):
                            c[f"{k}_lost"] += max(0, a - b)
                    gauges = g
        if p[0] in (0x98, 0x1C, 0xAE):
            kinds.update((s, m.name) for s, m in rt.state.mobiles.items() if m.name)
    return {"capture": os.path.basename(base), "hours": sea / 3600, **c}


def rates(rows: list[dict]) -> dict:
    hours = sum(r["hours"] for r in rows) or 1.0
    keys = sorted({k for r in rows for k in r} - {"capture", "hours"})
    return {"hours": round(hours, 2), "per_hour": {k: round(sum(r.get(k, 0) for r in rows) / hours, 1) for k in keys}}


def _clock(base: str, hms: str | None) -> float | None:
    """`hms` on the capture's own day (the next one when it is before the session's start)."""
    if not hms:
        return None
    day = re.search(r"session_(\d{8})_(\d{6})", base)
    start = datetime.datetime.strptime(day[1] + day[2], "%Y%m%d%H%M%S")
    t = datetime.datetime.combine(start.date(), datetime.time.fromisoformat(hms))
    return (t if t >= start.replace(second=0) else t + datetime.timedelta(days=1)).timestamp()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("captures", nargs="+")
    ap.add_argument("--from", dest="t0")
    ap.add_argument("--to", dest="t1")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = [measure(b, _clock(b, a.t0), _clock(b, a.t1)) for b in a.captures]
    if a.json:
        for r in rows:
            print(json.dumps(r))
    print(json.dumps({"all": rates(rows)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
