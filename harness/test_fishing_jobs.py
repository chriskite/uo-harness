"""Unit tests for fishing job analytics in harness/jobs.py."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import jobs
import memory

DAY = 86400.0


class TestFishingJobs(unittest.TestCase):
    def test_empty_inputs(self):
        out = jobs.compute_fishing([], [])
        self.assertEqual(out["job"], "fishing")
        self.assertEqual(out["voyages"], [])
        self.assertEqual(out["docks"], [])
        self.assertEqual(out["days"], [])
        self.assertEqual(out["rolling"], [])
        self.assertEqual(out["events"], [])
        t = out["totals"]
        self.assertEqual(t["voyages"], 0)
        self.assertEqual(t["active_s"], 0.0)
        self.assertIsNone(t["first_t"])
        self.assertIsNone(t["last_t"])
        self.assertIsNone(t["nets_per_hour"])
        self.assertIsNone(t["spots_per_hour"])
        self.assertIsNone(t["serpents_per_hour"])
        self.assertEqual(t["deaths"], 0)
        self.assertEqual(t["outcomes"], {})

        # analytics(None, "fishing") returns empty structure without touching disk
        none_out = jobs.analytics(None, "fishing")
        self.assertEqual(none_out["job"], "fishing")
        self.assertEqual(none_out["totals"]["voyages"], 0)

    def test_multiple_voyages_docks_days_and_rolling(self):
        episodes = [
            # Out-of-order input to verify sorting by t_start
            {
                "t_start": DAY + 100.0,
                "t_end": DAY + 1900.0,  # 1800 s = 0.5 h
                "ship": "Prom Night",
                "launch_dock": "Saltshore Docks",
                "end_reason": "abort: ship stuck",
                "duration_s": 1800.0,
                "spots": 6,
                "serpents": 3,
                "kills": 4,
                "special_nets": 2,
                "crates": 1,
                "castaways": 0,
                "evasions": 1,
                "repairs": 2,
                "net_breaks": 1,
                "stalls": 1,
                "exotic_cut": 3,
            },
            {
                "t_start": 1000.0,
                "t_end": 2800.0,  # 1800 s = 0.5 h
                "ship": "Prom Night",
                "launch_dock": "dtf",
                "end_reason": "done",
                "duration_s": 1800.0,
                "spots": 10,
                "serpents": 5,
                "kills": 7,
                "special_nets": 4,
                "crates": 2,
                "castaways": 1,
                "evasions": 0,
                "repairs": 1,
                "net_breaks": 0,
                "stalls": 0,
                "exotic_cut": 5,
            },
            {
                "t_start": 4000.0,
                "t_end": 5800.0,  # 1800 s = 0.5 h; 3000 s after v1 end (within 3600 s window)
                "ship": "Prom Night",
                "launch_dock": "dtf",
                "end_reason": "restock",
                "duration_s": 1800.0,
                "spots": 14,
                "serpents": 4,
                "kills": 6,
                "special_nets": 2,
                "crates": 1,
                "castaways": 1,
                "evasions": 2,
                "repairs": 0,
                "net_breaks": 2,
                "stalls": 0,
                "exotic_cut": 2,
            },
        ]
        events = [
            {"id": 1, "t": 1500.0, "kind": "shipping_crate", "facet": 0, "x": 1200, "y": 2300,
             "data": {"dock": "Saltshore Docks", "crates": 1, "special_nets": 3}},
            {"id": 2, "t": 2200.0, "kind": "castaway_rescued", "facet": 0, "x": 1400, "y": 2500,
             "data": {"town": "Prevalia"}},
            {"id": 3, "t": 4500.0, "kind": "player_ship_evade", "facet": 0, "x": 1600, "y": 2600,
             "data": {"count": 2, "threats": [{"serial": "0xDEAD", "huge": True}]}},
        ]

        out = jobs.compute_fishing(episodes, events, since=0.0, utc_offset_s=0, window_s=3600.0)
        voyages = out["voyages"]
        self.assertEqual([v["n"] for v in voyages], [1, 2, 3])
        self.assertEqual([v["outcome"] for v in voyages], ["done", "restock", "aborted"])
        self.assertEqual(voyages[0]["nets_per_hour"], 8.0)
        self.assertEqual(voyages[0]["spots_per_hour"], 20.0)
        self.assertEqual(voyages[0]["serpents_per_hour"], 10.0)
        self.assertEqual(voyages[0]["events"], {"shipping_crate": 1, "castaway_rescued": 1})
        self.assertEqual(voyages[1]["events"], {"player_ship_evade": 1})
        self.assertEqual(voyages[2]["events"], {})

        # Totals across 1.5 h (5400 s): 8 nets, 30 spots, 12 serpents
        t = out["totals"]
        self.assertEqual(t["voyages"], 3)
        self.assertEqual(t["active_s"], 5400.0)
        self.assertEqual(t["spots"], 30)
        self.assertEqual(t["serpents"], 12)
        self.assertEqual(t["kills"], 17)
        self.assertEqual(t["special_nets"], 8)
        self.assertEqual(t["crates"], 4)
        self.assertEqual(t["castaways"], 2)
        self.assertEqual(t["evasions"], 3)
        self.assertEqual(t["repairs"], 3)
        self.assertEqual(t["net_breaks"], 3)
        self.assertEqual(t["stalls"], 1)
        self.assertEqual(t["exotic_cut"], 10)
        self.assertEqual(t["deaths"], 0)
        self.assertEqual(t["nets_per_hour"], round(8 * 3600 / 5400, 2))
        self.assertEqual(t["spots_per_hour"], 20.0)
        self.assertEqual(t["serpents_per_hour"], 8.0)
        self.assertEqual(t["outcomes"], {"done": 1, "restock": 1, "aborted": 1})
        self.assertEqual(t["first_t"], 1000.0)
        self.assertEqual(t["last_t"], DAY + 1900.0)

        # Docks sorted by special_nets desc: dtf (6 nets) then Saltshore Docks (2 nets)
        docks = out["docks"]
        self.assertEqual([d["dock"] for d in docks], ["dtf", "Saltshore Docks"])
        self.assertEqual(docks[0]["voyages"], 2)
        self.assertEqual(docks[0]["active_s"], 3600.0)
        self.assertEqual(docks[0]["special_nets"], 6)
        self.assertEqual(docks[0]["nets_per_hour"], 6.0)
        self.assertEqual(docks[0]["spots_per_hour"], 24.0)
        self.assertEqual(docks[1]["voyages"], 1)
        self.assertEqual(docks[1]["nets_per_hour"], 4.0)

        # Days
        days = out["days"]
        self.assertEqual([d["day"] for d in days], ["1970-01-01", "1970-01-02"])
        self.assertEqual(days[0]["voyages"], 2)
        self.assertEqual(days[0]["special_nets"], 6)
        self.assertEqual(days[0]["castaways"], 2)
        self.assertEqual(days[0]["nets_per_hour"], 6.0)
        self.assertEqual(days[1]["voyages"], 1)
        self.assertEqual(days[1]["special_nets"], 2)
        self.assertEqual(days[1]["spots_per_hour"], 12.0)

        # Rolling rates:
        # v1 (t_end=2800): win=[v1] -> 4 nets / 0.5h = 8.0, 10 spots / 0.5h = 20.0
        # v2 (t_end=5800): win=[v1, v2] (2800 > 5800-3600=2200) -> 6/1h = 6.0, 24/1h = 24.0
        # v3 (t_end=DAY+1900): win=[v3] -> 2/0.5h = 4.0, 6/0.5h = 12.0; cum=8/1.5h=5.33, 30/1.5h=20.0
        roll = out["rolling"]
        self.assertEqual(len(roll), 3)
        self.assertEqual((roll[0]["nets_per_hour"], roll[0]["cum_nets_per_hour"]), (8.0, 8.0))
        self.assertEqual((roll[1]["nets_per_hour"], roll[1]["cum_nets_per_hour"]), (6.0, 6.0))
        self.assertEqual((roll[1]["spots_per_hour"], roll[1]["cum_spots_per_hour"]), (24.0, 24.0))
        self.assertEqual((roll[2]["nets_per_hour"], roll[2]["cum_nets_per_hour"]), (4.0, 5.33))
        self.assertEqual((roll[2]["spots_per_hour"], roll[2]["cum_spots_per_hour"]), (12.0, 20.0))

        # Timeline strips TIMELINE_DROP_KEYS ("threats")
        self.assertEqual([e["kind"] for e in out["events"]],
                         ["shipping_crate", "castaway_rescued", "player_ship_evade"])
        self.assertNotIn("threats", out["events"][2]["data"])
        self.assertEqual(out["events"][2]["data"], {"count": 2})

    def test_deaths_not_double_counted(self):
        episodes = [
            # Voyage ended dead with a matching death event inside -> 1 death
            {"t_start": 100.0, "t_end": 700.0, "end_reason": "dead", "launch_dock": "dtf"},
            # Voyage ended dead with NO death event -> still 1 death
            {"t_start": 1000.0, "t_end": 1600.0, "end_reason": "dead", "launch_dock": "dtf"},
            # Voyage with missing end_reason -> outcome "unknown"
            {"t_start": 2000.0, "t_end": 2600.0, "launch_dock": None},
        ]
        events = [
            {"id": 1, "t": 650.0, "kind": "death", "data": {"cause": "mob"}},
            # Outside any voyage -> +1 death
            {"id": 2, "t": 3000.0, "kind": "death", "data": {"cause": "pk"}},
        ]
        out = jobs.compute_fishing(episodes, events)
        self.assertEqual(out["totals"]["deaths"], 3)
        self.assertEqual(out["totals"]["outcomes"], {"dead": 2, "unknown": 1})
        self.assertEqual(out["docks"][0]["dock"], "dtf")
        self.assertEqual(out["docks"][1]["dock"], "unknown")

    def test_range_filtering_and_memory_analytics(self):
        path = os.path.join(tempfile.mkdtemp(), "harness.db")
        m = memory.Memory(path)
        try:
            m.episode("fishing", {
                "t_start": 1000.0, "t_end": 2800.0, "ship": "Prom Night",
                "launch_dock": "dtf", "end_reason": "done", "duration_s": 1800.0,
                "spots": 8, "serpents": 3, "kills": 5, "special_nets": 3,
                "crates": 1, "castaways": 0, "evasions": 0, "repairs": 0,
                "net_breaks": 0, "stalls": 0, "exotic_cut": 1,
            })
            m.episode("fishing", {
                "t_start": 5000.0, "t_end": 6800.0, "ship": "Prom Night",
                "launch_dock": "Saltshore Docks", "end_reason": "staff_hold", "duration_s": 1800.0,
                "spots": 4, "serpents": 1, "kills": 2, "special_nets": 1,
                "crates": 0, "castaways": 1, "evasions": 1, "repairs": 1,
                "net_breaks": 0, "stalls": 0, "exotic_cut": 0,
            })
            # Unrelated job should not leak into fishing analytics
            m.episode("lumber", {"t_start": 2000.0, "t_end": 2500.0, "logs": 40})
            m.job_event("fishing", "shipping_crate", {"dock": "Saltshore Docks", "crates": 1, "special_nets": 3},
                        facet=0, x=1111, y=2222, t=2700.0)
            m.job_event("fishing", "castaway_rescued", {"town": "Cambria"}, facet=0, x=3333, y=4444, t=5500.0)
            m.job_event("lumber", "death", {"cause": "pk"}, t=2100.0)

            full = jobs.analytics(m, "fishing", 0)
            self.assertEqual(full["totals"]["voyages"], 2)
            self.assertEqual(full["totals"]["special_nets"], 4)
            self.assertEqual(len(full["events"]), 2)

            ranged = jobs.analytics(m, "fishing", since=3000.0, until=6000.0)
            self.assertEqual(ranged["totals"]["voyages"], 1)
            self.assertEqual(ranged["voyages"][0]["launch_dock"], "Saltshore Docks")
            self.assertEqual(ranged["voyages"][0]["outcome"], "staff_hold")
            self.assertEqual([e["kind"] for e in ranged["events"]], ["castaway_rescued"])
        finally:
            m.close()

    def test_utc_offset_day_split(self):
        # 23:00 UTC on 1970-01-01 shifts to 1970-01-02 with utc_offset_s = +7200
        ep = {"t_start": 23 * 3600.0, "t_end": 23.5 * 3600.0, "launch_dock": "dtf", "spots": 5, "special_nets": 1}
        utc = jobs.compute_fishing([ep], [], utc_offset_s=0)
        shifted = jobs.compute_fishing([ep], [], utc_offset_s=2 * 3600)
        self.assertEqual([d["day"] for d in utc["days"]], ["1970-01-01"])
        self.assertEqual([d["day"] for d in shifted["days"]], ["1970-01-02"])


if __name__ == "__main__":
    unittest.main()
