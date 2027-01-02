"""What voyages learn of the ocean (harness/fishing_opt.py), and the new runner's part in it.

    python harness/test_fishing_opt.py
"""
import os
import random
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fisher  # noqa: E402
import fishing_opt as fo  # noqa: E402
import loop_ocean  # noqa: E402
import memory  # noqa: E402
import test_loop_ocean as sea  # noqa: E402

NOW, DAY = 1_798_800_000.0, 86_400.0


def worth(known, seed=1):
    """{sector: how much its water counts}."""
    rich = fo.richness(known, random.Random(seed))
    return {(x, y): rich[y * fo.CELLS, x * fo.CELLS] for x in range(18) for y in range(16)}


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.mem = memory.Memory(os.path.join(self.dir.name, "t.db"))
        self.con = self.mem.con

    def tearDown(self):
        self.mem.close()
        self.dir.cleanup()

    def test_a_voyage_learned_twice_counts_once_and_an_old_one_less(self):
        fo.store(self.con, "a", NOW, [(3, 4, 2.0, 1, 0, 0)])
        fo.store(self.con, "a", NOW, [(3, 4, 2.0, 5, 1, 0)])
        v = fo.sectors(self.con, NOW)[(3, 4)]
        self.assertEqual((v["swept"], v["spots"], v["npc"]), (2.0, 5.0, 1.0))
        later = fo.sectors(self.con, NOW + fo.HALF_LIFE_DAYS * DAY)[(3, 4)]
        self.assertAlmostEqual(later["spots"], 2.5)

    def test_after_many_voyages_the_densities_are_right_within_what_they_say(self):
        r = random.Random(5)
        true = {(x, y): r.gammavariate(8.0, 1.2 / 8.0) for x in range(10) for y in range(8)}
        for v in range(30):
            rows = []
            for k, lam in true.items():
                if r.random() < 0.5:
                    s = r.uniform(0.3, 2.0)
                    n, t = 0, r.expovariate(lam)
                    while t < s:
                        n, t = n + 1, t + r.expovariate(lam)
                    rows.append((*k, s, n, 0, 0))
            fo.store(self.con, f"v{v}", NOW, rows)
        got = fo.sectors(self.con, NOW)
        within = sum(abs(got[k]["density"] - lam) <= 2 * got[k]["sd"] for k, lam in true.items())
        self.assertGreaterEqual(within, 0.9 * len(true))
        richest = sorted(true, key=true.get)[-8:]
        self.assertGreater(sum(got[k]["worth"] for k in richest) / 8, 1.3)
        best = fo.plan(self.con, NOW)["best"][0]["at"]
        self.assertIn(fo.sector(*best), sorted(true, key=true.get)[-12:])

    def test_the_patrol_counts_rich_water_for_more_and_hunted_water_for_less(self):
        fo.store(self.con, "a", NOW, [(0, 0, 40.0, 100, 0, 0), (1, 0, 40.0, 10, 0, 0), (2, 0, 40.0, 50, 0, 12), (3, 0, 40.0, 50, 0, 0)])
        known = fo.sectors(self.con, NOW)
        w = worth(known)
        self.assertGreater(w[0, 0], w[3, 0])
        self.assertGreater(w[3, 0], w[1, 0])
        self.assertGreater(w[3, 0], w[2, 0])
        self.assertTrue(all(fo.WORTH[0] <= w[x, 7] <= fo.WORTH[1] for x in range(18)))
        # the patrol's leg is worth what its whole search shows, not just the sector it ends in
        c = fo.Coverage()
        rich = fo.richness(known, random.Random(1))
        rich[:] = 1.0
        rich[:, :fo.CELLS] = 2.0
        self.assertAlmostEqual(c.fresh((256 + 8, 2000), 160, NOW, worth=rich), 1 + 10 / 21, 2)
        self.assertEqual(c.fresh((256 + 8, 2000), 160, NOW), 1.0)
        self.assertIsNone(fo.richness({}, random.Random(1)))

    def test_a_first_voyage_that_found_next_to_nothing_does_not_make_a_lottery_of_the_ocean(self):
        fo.store(self.con, "a", NOW, [(x, 5, 1.0, int(x == 3), 0, 0) for x in range(15)])
        draws = np.array([list(worth(fo.sectors(self.con, NOW), s).values()) for s in range(20)])
        self.assertLess(np.mean((draws == fo.WORTH[0]) | (draws == fo.WORTH[1])), 0.2)
        self.assertLess(draws.std(), 0.5)

    def test_a_capture_of_a_voyage_on_record_is_not_learned_again(self):
        fo.store(self.con, "voyage-1000", 4600.0, [(3, 4, 2.0, 1, 0, 0)])
        fo.store(self.con, "session_20261230_181501", 9000.0, [(3, 4, 2.0, 1, 0, 0)])
        self.assertEqual(fo.voyages(self.con), [(1000.0, 4600.0)])

    def test_a_locked_store_leaves_no_transaction_open(self):
        other = memory.connect(self.mem.path)
        try:
            self.con.execute("PRAGMA busy_timeout = 20")
            other.execute("BEGIN IMMEDIATE")
            throws = [fisher.Throw(NOW, 1, 1, 1, "large", None, False, {})]
            for store in (lambda: fisher.store(self.con, 7, throws, "a"), lambda: fo.store(self.con, "a", NOW, [(3, 4, 2.0, 1, 0, 0)])):
                with self.assertRaises(memory.sqlite3.OperationalError):
                    store()
                self.assertFalse(self.con.in_transaction)       # (else `ctl stop` would never be seen again)
            other.rollback()
            fisher.store(self.con, 7, throws, "a")
        finally:
            other.close()

    def test_the_plan_warns_of_a_hunter_near_the_dock_and_names_the_net_that_helps(self):
        fo.store(self.con, "a", NOW - 3600, [(16, 5, 1.0, 1, 0, 1), (2, 2, 3.0, 6, 0, 1)])
        fo.store(self.con, "b", NOW - 5 * DAY, [(16, 5, 1.0, 1, 0, 1)])
        parts = {"fishing": 120.0, "links": 10.0, "harvest": 6, "ship": 33.8, "net": 12}
        fisher.store(self.con, 7, [fisher.Throw(NOW - 60, 1, 1, 1, "large", 181.8, False, parts)], "a")
        p = fo.plan(self.con, NOW, (4156, 1425))
        self.assertEqual(len(p["warnings"]), 1)
        self.assertIn("1 h ago", p["warnings"][0])
        self.assertEqual(p["skill"]["leather"], "verehide")         # 181.8 + 10 with Fortune: 13.2 short of 205
        self.assertIn("verehide", fo.plan_text(p))
        self.mem.price_record("verehide", 5000, "t")
        self.mem.price_record("valehide", 4000, "t")
        self.assertEqual(fo.plan(self.con, NOW)["skill"]["leather"], "valehide")

    def test_the_plan_says_where_small_fish_ended_so_far(self):
        r, throws = random.Random(3), []
        for i in range(3000):
            s = r.choice([120.0, 150.0, 165.0, 182.0, 192.0])
            throws.append(fisher.Throw(NOW - i, 1, 1, 1, "small" if r.random() < 0.006 * (196 - s) else "crab", s, False, {"net": 12}))
        fisher.store(self.con, 7, throws, "a")
        self.assertAlmostEqual(fo.skill_view(self.con, NOW)["small_zero_at"], 196, delta=5)

    def test_parts_not_read_this_voyage_are_those_on_record(self):
        old = {"fishing": 120.0, "links": 10.0, "harvest": 6, "ship": 33.8, "net": 12}
        fisher.store(self.con, 7, [fisher.Throw(NOW - DAY, 1, 1, 1, "large", 181.8, False, old),
                                   fisher.Throw(NOW - 60, 1, 1, 1, "large", None, False, dict.fromkeys(old))], "a")
        p = fisher.FisherProfile()
        p.recall(self.con, 7)
        self.assertEqual(p.skill(NOW), 181.8)
        p.hear({"ev": "speech_heard", "text": "(Harvest Aspect 10/2500 xp)"}, NOW)
        net = lambda name: {"items": {"0x40000001": {"graphic": fisher.fs.NET_GRAPHIC, "name": name}}}     # noqa: E731
        p.observe(net("exceptional leather fishing net"), [], NOW)
        self.assertEqual(p.skill(NOW), 182.8)                   # the same net: mastercrafted, though nobody clicked on it
        p.observe(net("exceptional copperhide fishing net"), [], NOW)
        self.assertEqual(p.skill(NOW), 180.8)
        other = fisher.FisherProfile()
        other.recall(self.con, 8)
        self.assertIsNone(other.skill(NOW))

    def test_an_empty_store_makes_a_plan_that_says_so(self):
        p = fo.plan(self.con, NOW, (4156, 1425))
        self.assertEqual((p["voyages"], p["best"], p["warnings"], p["skill"]), (0, [], [], None))
        self.assertAlmostEqual(p["rate_gp_s"], round(fo.brain.RATE, 1))
        self.assertIn("0 voyages", fo.plan_text(p))
        self.assertEqual(fo.heat(self.con, NOW)["sectors"], [])

    def test_live_rate_blends_completed_voyages_with_prior_and_stays_bounded(self):
        import json
        base = fo.live_rate(self.con, NOW)
        self.assertAlmostEqual(base, fo.brain.RATE, places=3)

        # Two brisk 1-hour voyages (28 nets, 50 kills each) pull r_earn up, but stay below RATE_BOUNDS[1]
        for i in range(2):
            t0 = NOW - (i + 1) * 7200
            t1 = t0 + 3600
            self.con.execute(
                "INSERT INTO episodes(loop, t_start, t_end, data) VALUES('fishing', ?, ?, ?)",
                (t0, t1, json.dumps({"duration_s": 3600.0, "spots": 35, "kills": 50, "serpents": 28, "special_nets": 28})),
            )
        fast = fo.live_rate(self.con, NOW)
        self.assertGreater(fast, base + 4.0)
        self.assertLessEqual(fast, fo.brain.RATE_BOUNDS[1])

        # Pre-fix Hold-baseline spike (special_nets=40 with only 8 serpents) is capped at serpents
        self.con.execute("DELETE FROM episodes")
        self.con.execute(
            "INSERT INTO episodes(loop, t_start, t_end, data) VALUES('fishing', ?, ?, ?)",
            (NOW - 3600, NOW, json.dumps({"duration_s": 3600.0, "spots": 12, "kills": 14, "serpents": 8, "special_nets": 40})),
        )
        capped = fo.live_rate(self.con, NOW)
        self.assertLess(capped, base)

        # Market price updates for special fishing nets scale live_rate, and clamping respects RATE_BOUNDS
        self.mem.price_record("special fishing net", 10_000, "discord")
        self.assertGreater(fo.live_rate(self.con, NOW), capped)
        for i in range(10):
            t0 = NOW - (i + 2) * 4000
            self.con.execute(
                "INSERT INTO episodes(loop, t_start, t_end, data) VALUES('fishing', ?, ?, ?)",
                (t0, t0 + 3600, json.dumps({"duration_s": 3600.0, "spots": 60, "kills": 90, "serpents": 60, "special_nets": 60})),
            )
        self.assertEqual(fo.live_rate(self.con, NOW), fo.brain.RATE_BOUNDS[1])


@unittest.skipUnless(sea.OM is not None, "map0.uoo not installed")
class AtSea(unittest.TestCase):
    def test_a_voyage_leaves_its_throws_and_what_it_searched(self):
        with tempfile.TemporaryDirectory() as d:
            mem = memory.Memory(os.path.join(d, "t.db"))
            try:
                v = sea.Voyage(ships=[(200, 0, "orc", "medium")], spots=[(0, 0), (60, -30)])
                v.mem = mem
                run = v.sail(120)
                run._keep_log()
                thrown = mem.con.execute("SELECT x, y, outcome FROM fishing_throws").fetchall()
                self.assertGreaterEqual(len(thrown), v.w.m["throws"] - 1)       # (one may be in the air)
                self.assertTrue(all(abs(x - sea.OPEN[0]) <= 62 and abs(y - sea.OPEN[1]) <= 32 for x, y, _ in thrown))
                got = fo.sectors(mem.con, v.clock.time())
                self.assertEqual(sum(round(s["spots"]) for s in got.values()), 2)
                self.assertTrue(1.0 < sum(s["swept"] for s in got.values()) < 12.0, got)
            finally:
                mem.close()

    def test_a_ship_that_passes_is_no_hunter(self):
        v = sea.Voyage(spots=[(0, 0)])
        run = v.sail(5)
        st = run._last_st
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            hunts = []
            for start, seconds in ((1000, 25), (1100, 60), (1165, 20), (1300, 20)):
                for t in range(start, start + seconds):
                    run._flight = object()
                    with mock.patch.object(loop_ocean.FishingLoop, "_tick", return_value="evade"):
                        run._tick(st, [], float(t))
                run._flight = None
                hunts.append(len(run._sectors.hunted))
        finally:
            sys.stdout.close()
            sys.stdout = out
        self.assertEqual(hunts, [0, 1, 1, 1])                   # one that went on for a minute, and again a moment later

    def test_a_throw_counts_once_at_the_spot_it_was_thrown_at(self):
        v = sea.Voyage(spots=[(0, 0)])
        run = v.sail(40)
        throws, spot = run._throws, run._throw_watch.spot
        self.assertIsNotNone(spot)
        n = len(throws)
        caught = {"ev": "speech_heard", "text": "You catch a crab."}
        run.target_spot = (spot[0] + 300, spot[1])              # left for another spot with the net in the air
        run.observe_events([caught], [NOW])
        run._event_feed.extend([caught])                        # the same event from a helper's list
        self.assertEqual(len(throws), n + 1)
        self.assertEqual((throws[-1].x, throws[-1].y, throws[-1].t), (*spot, NOW))

    def test_a_busy_store_holds_up_no_tick(self):
        with tempfile.TemporaryDirectory() as d:
            mem = memory.Memory(os.path.join(d, "t.db"))
            other = memory.connect(mem.path)
            try:
                v = sea.Voyage(spots=[(0, 0)])
                v.mem = mem
                run = v.sail(40)
                kept = len(run._throws)
                self.assertGreater(kept, 0)
                other.execute("BEGIN IMMEDIATE")
                t0 = time.perf_counter()
                out, sys.stdout = sys.stdout, open(os.devnull, "w")
                try:
                    run._keep_log(50)
                finally:
                    sys.stdout.close()
                    sys.stdout = out
                self.assertLess(time.perf_counter() - t0, 2.0)
                self.assertEqual(len(run._throws), kept)
                other.rollback()
                run._keep_log()
                self.assertEqual(mem.con.execute("SELECT COUNT(*) FROM fishing_throws").fetchone()[0], kept)
                self.assertEqual(mem.con.execute("PRAGMA busy_timeout").fetchone()[0], 30_000)
            finally:
                other.close()
                mem.close()


if __name__ == "__main__":
    unittest.main()
