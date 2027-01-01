"""GET /api/ocean/belief (viz_server.OceanView) on synthetic states with a captured Spyglass gump.

  python harness/test_ocean_view.py
"""
import collections
import contextlib
import io
import json
import os
import sys
import threading
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import viz_server  # noqa: E402
from ocean_nav import CELL, OCEAN_X_MAX, OCEAN_Y_MAX, OceanMap  # noqa: E402

with open(os.path.join(HERE, "testdata", "boating_gumps.json"), encoding="utf-8") as _f:
    EIGHT_ROWS = json.load(_f)["spyglass_0xAC42384C"]["eight_rows"]

ME, SHIP = "0x00104A60", "0x753A1A16"
T0 = 1_798_681_852.0


class FakeFeed:
    """What OceanView reads of a viz_feed.Feed: its latest state."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state_json, self.ring, self.cursor = None, collections.deque(maxlen=2000), 0

    def event(self, t, **data):
        self.ring.append({"seq": self.cursor, "t": t, "origin": "world", "data": data})
        self.cursor += 1

    def show(self, t, *, x=2000, y=2000, scan_t=None, aboard=True, search=True):
        """A replay state at session time `t`, its last search made where we are."""
        self.state_json = json.dumps({
            "ok": True, "viz": {"mode": "replay", "playback": {"t": t}},
            "world": {
                "self": {"serial": ME, "x": x, "y": y, "z": -2, "map": 0},
                "boats": {SHIP: {"facing": 0, "moving": 0, "speed": 0, "x": x, "y": y, "z": -5, "t": t,
                                 "passengers": [ME] if aboard else []}},
                "items": {SHIP: {"graphic": 0x18, "data_type": 2, "x": x, "y": y, "z": -5}},
                "gumps": [{"serial": "0x081F34DD", "gump_id": "0xAC42384C", "open": True, "lines": EIGHT_ROWS["lines"],
                           "layout": EIGHT_ROWS["layout"]}] if search else [],
                "spyglass_scan": {"x": x, "y": y, "z": -2, "t": t if scan_t is None else scan_t} if search else None,
            }})
        return self


class OceanViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.om = OceanMap(np.full((OCEAN_Y_MAX // CELL, OCEAN_X_MAX // CELL), 63, dtype=np.uint8))

    def setUp(self):
        self.view, self.feed = viz_server.OceanView(self.om), FakeFeed()

    def test_two_searches_follow_the_contacts(self):
        first = self.view.get(self.feed.show(T0))
        self.assertTrue(first["available"])
        rows = sorted((r["kind"], r["name"], r["distance"]) for r in EIGHT_ROWS["rows"])
        self.assertEqual(sorted((t["kind"], t["name"], t["distance"]) for t in first["tracks"]), rows)
        second = self.view.get(self.feed.show(T0 + 6))
        self.assertEqual({t["id"] for t in second["tracks"]}, {t["id"] for t in first["tracks"]})
        self.assertEqual({t["rows"] for t in second["tracks"]}, {2})
        json.dumps(second, allow_nan=False)

    def test_one_search_counts_once_and_ages(self):
        self.view.get(self.feed.show(T0))
        again = self.view.get(self.feed.show(T0 + 4, scan_t=T0))
        self.assertEqual({(t["rows"], t["age_s"]) for t in again["tracks"]}, {(1, 4.0)})

    def test_the_clock_going_back_or_far_ahead_starts_over(self):
        for jump in (-30, 601):
            with self.subTest(jump=jump):
                self.view.get(self.feed.show(T0))
                self.view.get(self.feed.show(T0 + 6))
                self.assertFalse(self.view.get(self.feed.show(T0 + 6 + jump, search=False))["available"])
                body = self.view.get(self.feed.show(T0 + 12 + jump))
                self.assertEqual({t["rows"] for t in body["tracks"]}, {1})

    def test_each_character_has_its_own(self):
        other = FakeFeed().show(T0, search=False)
        self.assertTrue(self.view.get(self.feed.show(T0))["available"])
        self.assertFalse(self.view.get(other)["available"])

    def test_unavailable(self):
        self.assertEqual(self.view.get(self.feed), {"available": False})            # no state yet
        self.assertEqual(self.view.get(self.feed.show(T0, aboard=False)), {"available": False})
        unsearched = self.view.get(self.feed.show(T0, search=False))
        self.assertEqual((unsearched["available"], "tracks" in unsearched, "fisher" in unsearched), (False, False, True))
        self.feed.state_json = '{"ok": false, "error": "state port unreachable"}'
        self.assertEqual(self.view.get(self.feed), {"available": False})

    def test_the_fisher_hears_each_event_once_at_its_own_time(self):
        xp = {"ev": "speech_heard", "text": "You have gained 5 experience. (Harvest Aspect 2,500/2,500 xp)"}
        self.feed.event(T0 - 100, **xp)
        self.feed.event(T0 - 100, ev="speech_heard", text="Your crew is now using Mariner's Fortune.")
        fisher = self.view.get(self.feed.show(T0))["fisher"]
        self.assertEqual([(p["value"], p["age_s"]) for p in fisher["parts"] if p["part"] == "harvest"], [(7, 100)])
        self.assertTrue(fisher["aspect_full"] and fisher["fortune"])
        later = self.view.get(self.feed.show(T0 + 81))["fisher"]    # Fortune's 180 s count from when it was used
        self.assertFalse(later["fortune"])
        self.assertEqual([p["age_s"] for p in later["parts"] if p["part"] == "harvest"], [181])
        # an unpolled quarter of an hour ends the voyage, not what is known of the fisher; going back does
        self.assertEqual([p["value"] for p in self.view.get(self.feed.show(T0 + 1000))["fisher"]["parts"]][2], 7)
        self.feed.ring.clear()
        self.feed.cursor = 0
        self.assertIsNone(self.view.get(self.feed.show(T0 - 500))["fisher"]["parts"][2]["value"])

    def test_an_error_is_unavailable(self):
        self.feed.show(T0, x="nowhere")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.view.get(self.feed), {"available": False})
        self.assertTrue(self.view.get(self.feed.show(T0 + 1))["available"])


if __name__ == "__main__":
    unittest.main()
