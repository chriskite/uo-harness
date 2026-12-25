"""hunt_return: the carried value and V* (docs/HUNT_LOOP.md "Taking the loot home").

Run: python harness/test_hunt_return.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import combat  # noqa: E402
import hunt_return  # noqa: E402

FAILURES = []
ME, PACK, BAG = 0x104A60, 0x445E9F92, 0x46E9ABA2
PRICES = {f"loot:{k}": {"price_gp": v} for k, v in {
    "research materials": 25000, "blood aspect core": 14000, "aspect core": 10000, "chromatic core": 35000,
    "arcane scroll": 1000, "gold ore map": 12000, "citrine": 20, "amber": 40, "skill scroll": 5000,
    "treasure map": 18000, "bouncing air bubble": 550000, "cleverly drawn treasure map (level 4)": 32500}.items()}


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def test_price():
    print("== prices by the client's name, a kind's row for the rest ==")
    cases = [({"graphic": 0x5F72, "name": "research materials : 2"}, 25000),
             ({"graphic": 0x0F91, "hue": 2087, "name": "blood aspect core"}, 14000),
             ({"graphic": 0x0F91, "hue": 1150, "name": "void aspect core"}, 10000),        # unseen kind: 10k (user)
             ({"graphic": 0x0FB9}, 35000),                                                   # tiledata 'chroma core'
             ({"graphic": 0x0EF3, "hue": 2609}, 1000),                                       # a pink blank scroll
             ({"graphic": 0x1120A, "name": "gold ore map"}, 12000),
             ({"graphic": 0xDD8F}, 550000),                                                  # tiledata 'bubbles' (user)
             ({"graphic": 0xDD8F, "name": "bouncing air bubble"}, 550000),
             ({"graphic": 0x0F25}, 40),                                                      # 'piece of amber'
             ({"graphic": 0x227A, "hue": 2291, "name": "Alchemy skill mastery scroll"}, 5000),
             ({"graphic": 0x1120A, "name": "iron ore map"}, None),
             ({"graphic": 0x14EC, "name": "cleverly drawn treasure map (level 4)"}, 32500),
             ({"graphic": 0x14EC}, 18000),                                                   # its level not shown yet
             ({"graphic": 0x14EC, "name": "diabolically drawn treasure map (level 7)"}, None),   # no buyers (user)
             ({"graphic": 0x1120D}, None)]                                                   # a resource map
    for it, want in cases:
        got = hunt_return.price(it, PRICES)
        check(f"{it.get('name') or hex(it['graphic'])}: {want}", got == want, str(got))


def test_carried():
    print("== the carried value: the pack's top level, gold and priced loot; our bags aside ==")
    items = {f"0x{PACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{ME:08X}"},
             f"0x{BAG:08X}": {"graphic": 0x0E76, "container": f"0x{PACK:08X}"},
             "0x40000001": {"graphic": combat.GOLD_GRAPHIC, "amount": 12011, "container": f"0x{PACK:08X}"},
             "0x40000002": {"graphic": 0x0F15, "amount": 6, "name": "citrine : 6", "container": f"0x{PACK:08X}"},
             "0x40000003": {"graphic": 0x5F72, "amount": 1, "name": "research materials", "container": f"0x{PACK:08X}"},
             "0x40000004": {"graphic": 0x4E2E, "amount": 1, "container": f"0x{PACK:08X}"},                # a shawm
             "0x40000005": {"graphic": 0x0F0C, "amount": 30, "container": f"0x{BAG:08X}"},                # our potions
             "0x40000006": {"graphic": combat.GOLD_GRAPHIC, "amount": 500, "container": f"0x{BAG:08X}"}}
    c = hunt_return.carried({"world": {"items": items}, "movement": {"self_serial": ME}}, PRICES)
    check("gold 12011 + 6 citrine 120 + research materials 25000; the shawm unpriced; the bag's potions and gold not "
          "counted", c == {"gold": 12011, "items_gp": 25120, "total": 37131, "unpriced": ["shawm"]}, str(c))
    # the loot bag (docs/HUNT_LOOP.md "Loot"): the loot's gold pile and items lie in a trapped pouch inside our bag
    pouch_s = 0x4C302375
    items.update({f"0x{pouch_s:08X}": {"graphic": 0x0E79, "hue": 38, "container": f"0x{BAG:08X}"},
                  "0x40000007": {"graphic": combat.GOLD_GRAPHIC, "amount": 4200, "container": f"0x{pouch_s:08X}"},
                  "0x40000008": {"graphic": 0x0F15, "amount": 2, "name": "citrine : 2",
                                 "container": f"0x{pouch_s:08X}"}})
    st = {"world": {"items": items}, "movement": {"self_serial": ME}}
    c = hunt_return.carried(st, PRICES, [pouch_s])
    check("with the loot bag: its 4200 gold and 2 citrine counted too; the bag's own potions and gold still not",
          c == {"gold": 16211, "items_gp": 25160, "total": 41371, "unpriced": ["shawm"]}, str(c))
    check("without it (as before): the pouch's loot not counted",
          hunt_return.carried(st, PRICES)["total"] == 37131)


def death(t, x=5199, y=700, cause="mob"):
    return {"kind": "death", "t": t, "x": x, "y": y, "facet": 0, "data": {"cause": cause}}


def leave(t, why, out_s=None, x=5199, y=700):
    return {"kind": "leave", "t": t, "x": x, "y": y, "facet": 0,
            "data": {"why": why, **({"out_s": out_s} if out_s is not None else {})}}


def test_model():
    print("== V* = r sqrt(2T/h): h = encounters x P(death | encounter) + monster deaths; T measured ==")
    P = hunt_return
    visits = [{"spot": [5199, 737], "t_start": 0.0, "t_end": 60.0 * 70, "gold": 193_000},
              {"spot": [1912, 2557], "t_start": 0.0, "t_end": 60.0 * 600, "gold": 1}]          # another place
    events = [death(1000.0, cause="unknown"), leave(1000.4, "red player Tugarin zmey in view at 18 tiles"),
              death(2000.0, cause="pk"),                                     # a PK death with no leave: an encounter
              death(3000.0, cause="mob"),
              leave(4000.0, "red player Chaos Agent in view at 17 tiles"),   # escapes
              leave(5000.0, "hostile player Hallik (grey) at 3 tiles"),
              leave(6000.0, "Bob is attacking us (server notice)"),
              leave(7000.0, "hits 41/100 below 50%"),                         # not a player
              death(8000.0, x=1500, y=1600)]                                  # another place
    m = P.model(visits, events, (5199, 737), 0)
    enc, pk = 5, 2
    h_pk = (P.ENC_PRIOR + enc) / (P.ENC_PRIOR_MIN + 70) * (P.P_PK_PRIOR[0] + pk) / (sum(P.P_PK_PRIOR) + enc)
    h_mob = (P.MOB_PRIOR + 1) / (P.ENC_PRIOR_MIN + 70)
    t_min = P.OUT_PRIOR_MIN + P.DROPOFF_PRIOR_MIN + P.IN_PRIOR_MIN
    want = int(193_000 / 70 * math.sqrt(2 * t_min / (h_pk + h_mob)))
    check("4 player leaves + 1 PK death unseen = 5 encounters; the death 0.4 s before a red's leave is a PK death",
          (m["encounters"], m["pk_deaths"], m["deaths"]) == (enc, pk, 3), str(m))
    check(f"V* {want} from the split hazard", m["v_star"] == want, str(m))
    more = P.model(visits, events + [leave(9000.0 + i, "red player X in view at 18 tiles") for i in range(5)],
                   (5199, 737), 0)
    check("five more escapes: P(death | encounter) falls", more["p_pk"] < m["p_pk"], f"{more['p_pk']} vs {m['p_pk']}")
    p = P.model([], [], (5199, 737), 0)
    h0 = P.ENC_PRIOR / P.ENC_PRIOR_MIN * P.P_PK_PRIOR[0] / sum(P.P_PK_PRIOR) + P.MOB_PRIOR / P.ENC_PRIOR_MIN
    check("no data: the priors, under the floor", p["v_star"] == max(P.V_MIN, int(P.PRIOR_GOLD_MIN * math.sqrt(
        2 * t_min / h0))) == P.V_MIN, str(p))
    # live 2026-12-17: the night's --xp-farm visits (gold 0, the corpses' gold as xp) put r at 0 and V* at its floor
    xp_rows = [{"spot": [5199, 737], "t_start": 0.0, "t_end": 60.0 * 90, "gold": 0, "xp": 90_000}]
    xm = P.model(xp_rows, [], (5199, 737), 0)
    check("an --xp-farm visit's xp (the corpses' gold) is its gold a minute", xm["r"] == 1000.0, str(xm))


def loot(t, items, x=5199, y=700):
    return {"kind": "loot", "t": t, "x": x, "y": y, "facet": 0, "data": {"items": items}}


def test_items_rate():
    print("== r: the visits' gold plus the priced items they looted (the carried value counts them too) ==")
    P = hunt_return
    visits = [{"spot": [5199, 737], "t_start": 0.0, "t_end": 60.0 * 100, "gold": 100_000},
              {"spot": [5199, 737], "t_start": 9000.0, "t_end": 9000.0 + 60.0 * 100, "gold": 100_000}]
    events = [loot(100.0, [{"serial": "0x1", "graphic": "0x0EED", "amount": 2000},
                           {"serial": "0x2", "graphic": "0x5F72", "amount": 1, "name": "research materials"}]),
              loot(9100.0, [{"serial": "0x3", "graphic": "0x0F15", "amount": 5, "name": "citrine"}]),
              loot(7000.0, [{"serial": "0x4", "graphic": "0x5F72", "amount": 1, "name": "research materials"}]),
              loot(200.0, [{"serial": "0x5", "graphic": "0x5F72", "amount": 1, "name": "research materials"}],
                   x=1500, y=1600)]
    m = P.model(visits, events, (5199, 737), 0, prices=PRICES)
    check("the research materials and the citrine inside the visits count, not one between them nor elsewhere, "
          "the gold not twice", m["items"] == 25_100 and m["r"] == round((200_000 + 25_100) / 200, 1), str(m))
    g = P.model(visits, events, (5199, 737), 0)
    check("no prices: gold only", g["items"] == 0 and g["r"] == 1000.0, str(g))
    check("V* rises with the items", m["v_star"] > g["v_star"] or m["v_star"] == P.V_MAX, f"{m['v_star']} {g['v_star']}")


def test_trip():
    print("== T: the way out, the drop-off and the way in, each shrunk to its prior ==")
    P = hunt_return
    visits = [{"spot": [5199, 737], "t_start": 0.0, "t_end": 600.0, "gold": 1000, "in_s": 132.0},
              {"spot": [5199, 737], "t_start": 700.0, "t_end": 1300.0, "gold": 1000, "in_s": 210.0},
              {"spot": [1912, 2557], "t_start": 0.0, "t_end": 600.0, "gold": 1, "in_s": 6000.0}]   # elsewhere
    events = [leave(600.0, "red player X in view at 17 tiles", out_s=9.0),
              leave(1300.0, "taking the loot home: 30000 gp carried", out_s=81.0),
              {"kind": "dropoff", "t": 640.0, "x": 403, "y": 923, "facet": 3, "data": {"ok": True, "elapsed_s": 29.0}}]
    m = P.model(visits, events, (5199, 737), 0)
    want = {"out": (P.OUT_PRIOR_MIN + 9 / 60 + 81 / 60) / 3, "dropoff": (P.DROPOFF_PRIOR_MIN + 29 / 60) / 2,
            "in": (P.IN_PRIOR_MIN + 132 / 60 + 210 / 60) / 3}
    check("each part's mean with its prior as one more sample; the drop-off at home counts",
          all(abs(m["trip"][k] - want[k]) < 0.01 for k in want) and m["trip_samples"] == {"out": 2, "dropoff": 1, "in": 2},
          str(m["trip"]))
    check("T is their sum", abs(m["trip_min"] - sum(want.values())) < 0.02, str(m["trip_min"]))


def main():
    test_price()
    test_carried()
    test_model()
    test_items_rate()
    test_trip()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
