"""sim/value_scan.py: value and cost per creature type, zone and level from a small store (docs/NIGHTLY_TODO.md
"most-gold-an-hour").

Run: python harness/test_value_scan.py"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import hunt_return  # noqa: E402
import memory  # noqa: E402
from crawl import SEEK_KILL_S  # noqa: E402
from sim import value_scan as vs  # noqa: E402

FAILURES = []
T = hunt_return.LIVE_SINCE + 86400.0
INF2, INF1, MAUS3 = (7920, 2370), (7598, 2219), (5199, 737)
PET = 0xABC
ITEM = iter(range(0x40000001, 0x40010000))


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def job(con, t, kind, at, data):
    con.execute("INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) "
                "VALUES(?, 'hunt', ?, 0, ?, ?, ?, 1)", (t, kind, at[0], at[1], json.dumps(data)))


def event(con, session, seq, t, ev, data):
    con.execute("INSERT INTO events(session, seq, t, origin, ev, data) VALUES(?, ?, ?, 'proxy', ?, ?)",
                (session, seq, t, ev, json.dumps({"ev": ev, **data})))


def kill(con, t, serial, name, at, gold, items=(), fight_s=10.0, hits=2, zone=1, refused=None):
    """One kill: its fight, the kill and the loot (items: [(client name, graphic, amount)], each named by a `names`
    event as the client showed it)."""
    s = f"0x{serial:08X}"
    job(con, t, "fight", at, {"serial": s, "name": name, "fight_s": fight_s, "hits_lost": hits, "outcome": "kill",
                              "zone": zone, "mode": "crawl"})
    job(con, t, "kill", at, {"serial": s, "name": name})
    taken = [{"serial": f"0x{next(ITEM):08X}", "graphic": "0x0EED", "amount": gold}] if gold else []
    for client, graphic, amount in items:
        it = next(ITEM)
        taken.append({"serial": f"0x{it:08X}", "graphic": f"0x{graphic:04X}", "amount": amount})
        event(con, 1, it, t + 1, "names", {"count": 1, "entries": [{"serial": it, "name": client}]})
    if refused:
        job(con, t + 2, "loot", at, {"mob": s, "name": name, "gold": 0, "items": [], "refused": refused})
    else:
        job(con, t + 2, "loot", at, {"mob": s, "name": name, "gold": gold, "items": taken})


def store(path):
    """Inferno level 2's visit of an hour: 30 boilers (900 gold; one dropped research materials, 25k: a big drop) at
    10 s a fight, 30 fire crawlers (800 gold and 5 citrines, 100 gp) at 5 s, two bonfire wisps (thin), a refused boiler
    corpse, a searing lizard on level 1 and a bound soul in the Mausoleum; Logan dead once (logged twice) after a
    boiler fight, Bussin once (seen by two captures) in a fire crawler's."""
    con = memory.connect(path)
    for k, v in {"research materials": 25000, "citrine": 20, "arcane scroll": 1000}.items():
        con.execute("INSERT INTO prices(item, price_gp, t, source) VALUES(?, ?, ?, 'test')", (f"loot:{k}", v, T - 1e5))
    for i in range(30):
        items = [("research materials", 0x5F72, 1)] if i == 3 else [("a blank scroll", 0x0EF3, 1)] if i == 4 else []
        kill(con, T + i * 60, 0x1000 + i, "a boiler", INF2, 900, items, zone=1)
    for i in range(30):
        items = [("citrine : 5", 0x0F15, 5)] + ([("lute", 0x0EB3, 1)] if i == 0 else [])
        kill(con, T + 2000 + i * 60, 0x2000 + i, "a fire crawler", INF2, 800, items, fight_s=5.0, hits=0, zone=2)
    job(con, T + 1990, "fight", INF2, {"serial": "0x00001000", "name": "a boiler", "fight_s": 3.0, "hits_lost": 30,
                                       "outcome": "dropped", "zone": 1, "mode": "crawl"})
    kill(con, T + 1900, 0x1F00, "a boiler", INF2, 0, hits=0, refused="blue")
    for i in range(2):
        kill(con, T + 3800 + i * 30, 0x3000 + i, "a bonfire wisp", INF2, 700, zone=3)
    kill(con, T + 100, 0x4000, "a searing lizard", INF1, 300, zone=None)
    kill(con, T + 200, 0x5000, "bound soul", MAUS3, 1000, [("research materials", 0x5F72, 1)])
    for dt in (10.0, 10.1):
        job(con, T + 600 + dt, "death", INF2, {"cause": "mob", "attackers": [], "threats": {"threats": []}})
    for session, dt in ((1, 0.0), (2, 0.4)):
        event(con, session, 900000 + session, T + 2298 + dt, "mobile_death", {"serial": PET, "corpse": 1})
    row = {"loop": "hunt", "visit": 1, "t_start": T - 60, "t_end": T + 3540, "spot": list(INF2), "kills": 62,
           "gold": 52400, "pets": {f"0x{PET:08X}": "Bussin"},
           "crawl": {"floor": 1, "zones": {"1": {"s": 1800.0}, "2": {"s": 1800.0}}}}
    con.execute("INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES('hunt', ?, ?, ?, 1)",
                (row["t_start"], row["t_end"], json.dumps(row)))
    job(con, T + 3550, "dropoff", (1, 1), {"ok": True, "carried": {"gold": 52400, "items_gp": 25600, "total": 78000}})
    con.commit()
    con.close()


def test_scan():
    print("== value per type: gold, priced items, the seek cost; the ranks gold-only, full and pooled ==")
    d = tempfile.mkdtemp(prefix="value_scan_")
    try:
        path = os.path.join(d, "harness.db")
        store(path)
        out = os.path.join(d, "out.json")
        vs.main(["--scenario", "inferno", "--level", "2", "--db", path, "--json", out])
        with open(out, encoding="utf-8") as f:
            res = json.load(f)
        check("only level 2 of Inferno", list(res["levels"]) == ["2"], str(list(res["levels"])))
        L = res["levels"]["2"]
        b, c, w = L["types"]["boiler"], L["types"]["fire crawler"], L["types"]["bonfire wisp"]
        check("the refused corpse is no kill", b["kills"] == 30 and b["refused"] == 1, f"{b['kills']} {b['refused']}")
        check("gold a kill", b["gold_kill"] == 900 and c["gold_kill"] == 800, f"{b['gold_kill']} {c['gold_kill']}")
        # the research materials by the client's name, the hued blank scroll the runner took as an arcane scroll
        check("items a kill by the store's prices", b["items_kill"] == round(26000 / 30, 1) and c["items_kill"] == 100,
              f"{b['items_kill']} {c['items_kill']}")
        check("an unpriced item listed, worth 0", c["unpriced"] == {"lute": 1}, str(c["unpriced"]))
        check("hits lost a kill over every fight with the type", b["hits_kill"] == 3.0, str(b["hits_kill"]))
        per_b, per_c = 3600 / (10 + SEEK_KILL_S), 3600 / (5 + SEEK_KILL_S)
        check("gold an hour by the seek cost", b["gold_h"] == round(900 * per_b) and c["gold_h"] == round(800 * per_c),
              f"{b['gold_h']} {c['gold_h']}")
        check("value an hour by the seek cost", b["value_h"] == round((900 + 26000 / 30) * per_b), str(b["value_h"]))
        check("a type under 30 kills is thin and unranked", w["thin"] and "bonfire wisp" not in L["ranks"]["by_value"])
        rk = L["ranks"]
        check("gold ranks the fast crawler first, full value the boiler",
              rk["by_gold"] == ["fire crawler", "boiler"] and rk["by_value"] == ["boiler", "fire crawler"],
              f"{rk['by_gold']} {rk['by_value']}")
        check("the swap and the boiler's item share meet the Decide",
              rk["swapped_pairs"] == [["fire crawler", "boiler"]] and "boiler" in rk["items_25pct"]
              and rk["items_change_ranking"], str(rk))
        # the one big drop spread over the level's 62 kills: the crawler leads again
        big = L["big_drops"]
        check("the level's big drops a kill", big["n"] == 1 and big["per_kill"] == round(25000 / 62, 1), str(big))
        check("pooled: the big drop no longer the boiler's own",
              rk["by_value_pooled"] == ["fire crawler", "boiler"] and rk["swapped_pairs_pooled"] == [],
              str(rk["by_value_pooled"]))
        check("Logan's death (logged twice) with the boiler fought before it",
              b["deaths"] == 1 and c["deaths"] == 0 and L["live"]["deaths"] == 1, f"{b['deaths']} {L['live']}")
        check("the pet's death (two captures) in a fire crawler's fight",
              c["pet_deaths"] == 1 and b["pet_deaths"] == 0 and L["live"]["pet_deaths"] == 1, f"{c['pet_deaths']}")
        lr = L["live"]
        check("the level live: an hour, gold and the drop-off's items",
              lr["hours"] == 1.0 and lr["value_h"] == 78000 and lr["items_share"] == round(25600 / 78000, 3)
              and lr["deaths_h"] == 1.0, str(lr))
        z = L["zones"]
        check("zones: the visit's minutes, the kills' value",
              z["1"]["minutes"] == 30.0 and z["1"]["kills"] == 30 and z["1"]["value_h"] == 2 * (27000 + 26000)
              and z["2"]["kills"] == 30 and z["2"]["hits"] == 0, str(z))
        con = sqlite3.connect("file:" + path.replace("\\", "/") + "?mode=ro", uri=True)
        try:
            every = vs.scan(con, "inferno")
        finally:
            con.close()
        check("every level: level 1's lizard apart, the Mausoleum's soul nowhere",
              sorted(every["levels"]) == ["1", "2"] and list(every["levels"]["1"]["types"]) == ["searing lizard"]
              and all("bound soul" not in L["types"] for L in every["levels"].values()), str(sorted(every["levels"])))
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_scan()
    print("\nFAILED: " + ", ".join(FAILURES) if FAILURES else "\nall passed")
    sys.exit(1 if FAILURES else 0)
