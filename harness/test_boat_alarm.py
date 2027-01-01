"""Unit & replay tests for nautical player-ship alarm (harness/alerts.py & harness/boat_alarm.py)."""
import io
import json
import os
import struct
import sys
import unittest
import wave

os.environ["UO_QUIET"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import alerts  # noqa: E402
import boat_alarm  # noqa: E402
from world import state as ws  # noqa: E402


HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "testdata", "boating_gumps.json"), encoding="utf-8") as _f:
    CAPTURED = json.load(_f)

_FOOTER_LINES = ["Ships", "Fishing Spots", "Bosses", "Search Radius", "Player", "82", "Other", "164", "Continuous Search"]


def _spyglass_ev(rows: list[tuple[int, int, str, str]]) -> dict:
    """A 0xAC42384C gump_open event for [(icon, hue, name, dist_line), ...], laid out as the server sends it
    (testdata/boating_gumps.json): rows 50 px apart, each a Track and a Map button, the hued icon and two `text`
    tokens in the row's hue; equal strings share one line index."""
    lines: list[str] = []

    def idx(s: str) -> int:
        if s not in lines:
            lines.append(s)
        return lines.index(s)

    layout = ["{ resizepic 30 24 11571 367 528 }"]
    for i, (icon, hue, name, dist) in enumerate(rows):
        y = 40 + i * 50
        layout.append(f"{{ tilepic 33 {y + 11} 5365 }}{{ button 71 {y + 13} 2118 2117 1 0 {100 + i} }}"
                      f"{{ tilepic 82 {y + 12} 5357 }}{{ button 116 {y + 13} 2118 2117 1 0 {200 + i} }}")
        layout.append(f"{{ tilepichue 145 {y + 5} {icon} {hue} }}" if icon == 5363 else f"{{ tilepic 148 {y + 4} {icon} }}")
        layout.append(f"{{ text 197 {y} {hue} {idx(name)} 18 0 1 0 0 0 }}{{ text 197 {y + 20} {hue} {idx(dist)} 18 0 1 0 0 0 }}")
    f = len(lines)
    lines.extend(_FOOTER_LINES)
    layout.append(
        f"{{ gumppictiled 41 437 344 3 96 }}{{ text 86 443 2599 {f} 18 0 1 0 0 0 }}{{ button 62 444 211 210 1 0 1 }}"
        f"{{ text 180 443 2599 {f + 1} 18 0 1 0 0 0 }}{{ button 156 444 211 210 1 0 2 }}"
        f"{{ text 322 443 2599 {f + 2} 18 0 1 0 0 0 }}{{ button 298 444 211 210 1 0 3 }}"
        f"{{ gumppictiled 41 468 344 3 96 }}{{ text 71 475 149 {f + 3} 18 0 1 0 0 0 }}"
        f"{{ text 191 475 2550 {f + 4} 18 0 1 0 0 0 }}{{ text 241 475 2655 {f + 5} 18 0 1 0 0 0 }}"
        f"{{ text 292 475 2402 {f + 6} 18 0 1 0 0 0 }}{{ text 335 475 2655 {f + 7} 18 0 1 0 0 0 }}"
        f"{{ gumppictiled 41 500 344 3 96 }}{{ text 259 513 63 {f + 8} 18 0 1 0 0 0 }}{{ button 221 508 2154 2151 1 0 12 }}"
    )
    return {"ev": "gump_open", "gump_id": boat_alarm.GUMP_SPYGLASS, "layout": "".join(layout), "lines": lines}


ORANGE, RED = 1256, 38


def _ring_scans(scans: list[list[tuple[str, str]]], step: float = 6.0) -> list[int]:
    """The indexes of the scans that ring: each scan is the orange ship rows [(name, dist_line), ...] of one
    Continuous Search refresh, `step` seconds after the one before."""
    w = boat_alarm.PlayerShipWatch()
    st = ws.StateStore()
    return [i for i, rows in enumerate(scans)
            if w.feed([_spyglass_ev([(5363, ORANGE, name, dist) for name, dist in rows])], 100.0 + step * i, st)]


def _galleons(*dists: str) -> list[tuple[str, str]]:
    return [("a galleon", d) for d in dists]


class TestBoatAlarm(unittest.TestCase):
    def test_foghorn_wav_valid_and_unclipped(self):
        wav_bytes = alerts.sound_wav("foghorn")
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertEqual(w.getframerate(), alerts.RATE)
            nframes = w.getnframes()
            self.assertAlmostEqual(nframes / alerts.RATE, alerts.FOGHORN_LEN_S, places=2)
            samples = struct.unpack(f"<{nframes}h", w.readframes(nframes))
        peak = max(abs(s) for s in samples)
        self.assertGreater(peak, 12000)
        self.assertLess(peak, 32700)

    def test_spyglass_hysteresis_and_filtering(self):
        w = boat_alarm.PlayerShipWatch()
        st = ws.StateStore()

        # NPC ship (2102) and friendly player ship (green 63) do not alarm
        ev = _spyglass_ev([
            (5363, 2102, "a large raider ship", "53 Tiles Northeast"),
            (5363, 63, "a carrack", "44 Tiles West"),
        ])
        self.assertIsNone(w.feed([ev], 100.0, st))

        # Unknown player ship (1256) alarms immediately
        ev1 = _spyglass_ev([(5363, 1256, "a galleon", "152 Tiles Southwest")])
        hit = w.feed([ev1], 106.0, st)
        self.assertIsNotNone(hit)
        self.assertEqual((hit["source"], hit["kind"], hit["name"], hit["distance"]),
                         ("spyglass", "player_unknown", "a galleon", 152))

        # Same ship 6 s later still > 60t: suppressed
        ev2 = _spyglass_ev([(5363, 1256, "a galleon", "119 Tiles Southwest")])
        self.assertIsNone(w.feed([ev2], 112.0, st))

        # Crossing <= 60 tiles triggers re-alert
        ev3 = _spyglass_ev([(5363, 1256, "a galleon", "54 Tiles South")])
        hit2 = w.feed([ev3], 118.0, st)
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2["distance"], 54)

        # A red ship (hue 38) appearing beside the known orange one rings for the red one
        ev4 = _spyglass_ev([
            (5363, 1256, "a galleon", "54 Tiles South"),
            (5363, 38, "a ship of the line", "75 Tiles East"),
        ])
        hit3 = w.feed([ev4], 124.0, st)
        self.assertIsNotNone(hit3)
        self.assertEqual((hit3["kind"], hit3["name"], hit3["distance"], hit3["count"]),
                         ("player_infamous", "a ship of the line", 75, 2))
        # ...and both, still there on the next scan, stay quiet
        self.assertIsNone(w.feed([ev4], 130.0, st))

        # Clear for >= 15 s re-arms
        empty = _spyglass_ev([(5363, 2102, "a small ghost ship", "80 Tiles North")])
        self.assertIsNone(w.feed([empty], 136.0, st))
        self.assertIsNone(w.feed([empty], 142.0, st))
        hit4 = w.feed([ev1], 148.0, st)
        self.assertIsNotNone(hit4)

    def test_new_contact_rings_when_another_leaves_in_the_same_scan(self):
        st = ws.StateStore()
        # An orange ship 50 t north leaves as a red one arrives 55 t south: one contact before, one after
        w = boat_alarm.PlayerShipWatch()
        self.assertIsNotNone(w.feed([_spyglass_ev([(5363, ORANGE, "a carrack", "50 Tiles North")])], 100.0, st))
        hit = w.feed([_spyglass_ev([(5363, RED, "a carrack", "55 Tiles South")])], 106.0, st)
        self.assertIsNotNone(hit)
        self.assertEqual((hit["kind"], hit["distance"], hit["direction"], hit["count"]), ("player_infamous", 55, "South", 1))
        self.assertIsNone(w.feed([_spyglass_ev([(5363, RED, "a carrack", "52 Tiles South")])], 112.0, st))

        # Same hue, another ship type
        w = boat_alarm.PlayerShipWatch()
        self.assertIsNotNone(w.feed([_spyglass_ev([(5363, ORANGE, "a galleon", "120 Tiles West")])], 100.0, st))
        hit = w.feed([_spyglass_ev([(5363, ORANGE, "a carrack", "130 Tiles West")])], 106.0, st)
        self.assertEqual((hit or {}).get("name"), "a carrack")

        # One of two orange ships gives way to a red one
        w = boat_alarm.PlayerShipWatch()
        two = [(5363, ORANGE, "a galleon", "90 Tiles West"), (5363, ORANGE, "a carrack", "140 Tiles East")]
        self.assertIsNotNone(w.feed([_spyglass_ev(two)], 100.0, st))
        self.assertIsNone(w.feed([_spyglass_ev(two)], 106.0, st))
        hit = w.feed([_spyglass_ev([two[0], (5363, RED, "a galleon", "150 Tiles North")])], 112.0, st)
        self.assertEqual(((hit or {}).get("kind"), (hit or {}).get("distance")), ("player_infamous", 150))

    def test_same_named_ship_is_new_where_the_known_one_cannot_be(self):
        st = ws.StateStore()
        w = boat_alarm.PlayerShipWatch()
        self.assertIsNotNone(w.feed([_spyglass_ev([(5363, ORANGE, "a galleon", "150 Tiles Southwest")])], 100.0, st))
        # 6 s on the same name reads 140 t northeast: at least 205 tiles from where the known galleon was
        hit = w.feed([_spyglass_ev([(5363, ORANGE, "a galleon", "140 Tiles Northeast")])], 106.0, st)
        self.assertIsNotNone(hit)
        self.assertEqual((hit["distance"], hit["direction"]), (140, "Northeast"))
        # A galleon sailing on, bearing swinging through the next sector, is the same ship
        self.assertIsNone(w.feed([_spyglass_ev([(5363, ORANGE, "a galleon", "118 Tiles North")])], 112.0, st))
        self.assertIsNone(w.feed([_spyglass_ev([(5363, ORANGE, "a galleon", "151 Tiles Northwest")])], 118.0, st))

    def test_second_ship_closing_inside_60_rings_beside_one_already_close(self):
        st = ws.StateStore()
        w = boat_alarm.PlayerShipWatch()
        self.assertIsNotNone(w.feed([_spyglass_ev([
            (5363, ORANGE, "a galleon", "40 Tiles North"), (5363, ORANGE, "a carrack", "100 Tiles East")])], 100.0, st))
        hit = w.feed([_spyglass_ev([
            (5363, ORANGE, "a galleon", "42 Tiles North"), (5363, ORANGE, "a carrack", "58 Tiles East")])], 106.0, st)
        self.assertEqual((hit or {}).get("name"), "a carrack")

    def test_captured_player_ship_pass(self):
        """Capture 20261230_233551: a galleon closes from 115 t to 8 t and passes, one empty scan, a carrack appears."""
        st = ws.StateStore()
        w = boat_alarm.PlayerShipWatch()
        rang = []
        for i, scan in enumerate(CAPTURED["spyglass_0xAC42384C"]["player_ship_pass"]["scans"]):
            ev = {"ev": "gump_open", "gump_id": boat_alarm.GUMP_SPYGLASS, "layout": scan["layout"], "lines": scan["lines"]}
            hit = w.feed([ev], scan["t"], st)
            if hit is not None:
                rang.append((i, hit["name"], hit["distance"], hit["direction"]))
        self.assertEqual(rang, [(0, "a galleon", 115, "West"),          # first sighting
                                (4, "a galleon", 33, "Northwest"),      # 68 t -> 33 t: inside 60
                                (12, "a carrack", 39, "Northwest"),     # a second ship; the galleon missed one scan
                                # 118 t NE -> 151 t NW in 6 s is 107 tiles at the least: not shown to be the galleon
                                (15, "a galleon", 151, "Northwest")])

    def test_ship_taking_a_departed_ones_place_rings(self):
        g = _galleons
        # The galleon 150 t east leaves; a scan later another shows 140 t south
        self.assertEqual(_ring_scans([g("70 Tiles North", "150 Tiles East"), g("70 Tiles North"),
                                      g("70 Tiles North", "140 Tiles South")]), [0, 2])
        # ...or where the departed one could be: more threats than the last scan showed rings all the same
        self.assertEqual(_ring_scans([g("70 Tiles North", "150 Tiles East"), g("70 Tiles North"),
                                      g("70 Tiles North", "140 Tiles East")]), [0, 2])
        # A lone contact that misses one scan and is back where it was stays quiet
        self.assertEqual(_ring_scans([g("143 Tiles Southeast"), [], g("143 Tiles Southeast")]), [0])
        self.assertEqual(_ring_scans([g("50 Tiles North"), [], g("48 Tiles North")]), [0])

    def test_another_ship_already_inside_60_rings(self):
        g = _galleons
        self.assertEqual(_ring_scans([g("50 Tiles North"), [], g("45 Tiles South")]), [0, 2])
        self.assertEqual(_ring_scans([g("50 Tiles North"), g("50 Tiles South")]), [0, 1])
        self.assertEqual(_ring_scans([g("50 Tiles North"), g("55 Tiles West")]), [0, 1])
        # The same ship passing close by swings through the compass without ringing again (capture 233551)
        self.assertEqual(_ring_scans([g("33 Tiles Northwest"), g("8 Tiles West"), g("19 Tiles Northwest"),
                                      g("37 Tiles Northeast"), g("50 Tiles East"), g("61 Tiles Southeast")]), [0])

    def test_contact_hovering_at_60_rings_once(self):
        # A galleon steady at 40 t and a carrack wobbling between 61 and 60 t: its first sighting, its first crossing
        steady = ("a galleon", "40 Tiles North")
        scans = [[steady, ("a carrack", f"{61 - i % 2} Tiles East")] for i in range(8)]
        self.assertEqual(_ring_scans(scans), [0, 1])
        # Alone: rings again only after it has been out past 70 tiles
        self.assertEqual(_ring_scans([_galleons(f"{d} Tiles East") for d in (61, 60, 61, 60, 75, 58)]), [0, 1, 5])

    def test_row_classes_match_the_table_shared_with_viz(self):
        """testdata/boating_gumps.json spyglass_row_classes is the one table viz/src/boating.test.ts holds
        classifySpyglassHit to as well: the two sides cannot drift apart without one of the tests failing."""
        viz_copy = os.path.join(HERE, os.pardir, "viz", "src", "fixtures", "boating_gumps.json")
        with open(viz_copy, encoding="utf-8") as f:
            self.assertEqual(json.load(f), CAPTURED)
        table = CAPTURED["spyglass_row_classes"]
        ship = table["ship_hues"]
        self.assertEqual([boat_alarm.SPYGLASS_NPC_HUE], ship["npc_ship"])
        self.assertEqual(sorted(boat_alarm.FRIENDLY_HUES), ship["player_friendly"])
        self.assertEqual(sorted(boat_alarm.INFAMOUS_HUES), ship["player_infamous"])
        rings = {"player_infamous": "player_infamous", "npc_ship": None, "player_friendly": None}
        kind_of = {hue: kind for kind, hues in ship.items() for hue in hues}
        lo, hi = table["hue_range"]
        wrong = [hue for hue in range(lo, hi + 1)
                 if boat_alarm.classify_ship_hue(hue) != rings.get(kind_of.get(hue), "player_unknown")]
        self.assertEqual(wrong, [])
        # Rows as the gump shows them: only ship icons ring, whatever hue another icon's row has
        rows = table["rows"]
        ev = _spyglass_ev([(r["icon"], r["hue"], f"row {i}", f"{50 + i} Tiles North") for i, r in enumerate(rows)])
        threats = {h["name"]: h["kind"] for h in boat_alarm.parse_spyglass_player_ships(ev["layout"], ev["lines"])}
        self.assertEqual(threats, {f"row {i}": r["kind"] for i, r in enumerate(rows)
                                   if r["kind"] in ("player_unknown", "player_infamous")})

    def test_direct_visual_player_ship_detection(self):
        w = boat_alarm.PlayerShipWatch()
        st = ws.StateStore()
        st.self.serial = 0x104A60
        st.self.x, st.self.y, st.self.z = 500, 500, -2
        st.boats[0x753A1A16] = {"passengers": [0x104A60, 0x85A2ED]}
        st.boats[0x753A9999] = {"passengers": [0x00999999]}
        # Own crew (notoriety 2) and enemy ship NPC (no 0x20 player flag): ignored
        st.mobiles[0x85A2ED] = ws.Mobile(serial=0x85A2ED, x=501, y=500, z=-2, notoriety=2, flags=0x02)
        st.mobiles[0x00888888] = ws.Mobile(serial=0x00888888, x=512, y=500, z=-2, notoriety=3, flags=0x40)
        self.assertIsNone(w.feed([], 200.0, st))

        # Red player (flags 0x20, notoriety 6) aboard another ship triggers visual alarm once
        st.mobiles[0x00999999] = ws.Mobile(serial=0x00999999, x=514, y=500, z=-2, notoriety=6, flags=0x20, name="Blackbeard")
        hit = w.feed([], 201.0, st)
        self.assertIsNotNone(hit)
        self.assertEqual((hit["source"], hit["kind"], hit["name"], hit["distance"]),
                         ("visual", "player_infamous", "Blackbeard", 14))
        # Same serial still in view next tick: no repeat
        self.assertIsNone(w.feed([], 202.0, st))


if __name__ == "__main__":
    unittest.main()
