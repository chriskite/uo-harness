"""Unit & replay tests for nautical player-ship alarm (harness/alerts.py & harness/boat_alarm.py)."""
import io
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


def _spyglass_ev(rows: list[tuple[int, int, str, str]]) -> dict:
    """Build a synthetic 0xAC42384C gump_open event from [(icon, hue, name, dist_line), ...]."""
    layout = []
    lines = ["Spyglass"]
    for i, (icon, hue, name, dist) in enumerate(rows):
        y = 60 + i * 44
        n_idx = len(lines)
        lines.append(name)
        d_idx = len(lines)
        lines.append(dist)
        layout.append(f"{{ tilepic 40 {y} {icon} }}")
        layout.append(f"{{ croppedtext 110 {y} 160 20 {hue} {n_idx} }}")
        layout.append(f"{{ text 110 {y + 18} 2036 {d_idx} }}")
    return {"ev": "gump_open", "gump_id": boat_alarm.GUMP_SPYGLASS, "layout": "".join(layout), "lines": lines}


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

        # Second player ship (infamous red hue 38) triggers again
        ev4 = _spyglass_ev([
            (5363, 1256, "a galleon", "54 Tiles South"),
            (5363, 38, "a ship of the line", "75 Tiles East"),
        ])
        hit3 = w.feed([ev4], 124.0, st)
        self.assertIsNotNone(hit3)
        self.assertEqual(hit3["count"], 2)

        # Clear for >= 15 s re-arms
        empty = _spyglass_ev([(5363, 2102, "a small ghost ship", "80 Tiles North")])
        self.assertIsNone(w.feed([empty], 130.0, st))
        self.assertIsNone(w.feed([empty], 140.0, st))
        hit4 = w.feed([ev1], 146.0, st)
        self.assertIsNotNone(hit4)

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
