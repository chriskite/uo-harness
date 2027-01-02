"""The ocean runner's choices (harness/fishing_brain.py).

    python harness/test_fishing_brain.py
"""
import itertools
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fishing_brain as fb  # noqa: E402


def line(stops_at, me=0.0, tps=5.8):
    """Seconds between places on a line."""
    return [abs(x - me) / tps for x in stops_at], [[abs(a - b) / tps for b in stops_at] for a in stops_at]


class Tours(unittest.TestCase):
    def worth(self, order, stops, first, between, rate):
        g, at = 0.0, None
        for i in order:
            g += stops[i].value - rate * (stops[i].service_s + (first[i] if at is None else between[at][i]))
            at = i
        return g

    def test_it_is_the_best_of_all_orders(self):
        r = random.Random(3)
        for _ in range(40):
            n = r.randint(1, 5)
            at = [(r.uniform(0, 900), r.uniform(0, 900)) for _ in range(n)]
            stops = [fb.Stop(i, r.uniform(500, 9000), r.uniform(10, 120)) for i in range(n)]
            d = lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1])) / 5.8  # noqa: E731
            first, between = [d((450, 450), p) for p in at], [[d(p, q) for q in at] for p in at]
            best = max((self.worth(o, stops, first, between, rate=42.0)
                        for k in range(n + 1) for o in itertools.permutations(range(n), k)))
            self.assertAlmostEqual(self.worth(fb.tour(stops, first, between, rate=42.0), stops, first, between, rate=42.0), best, places=6)

    def test_two_spots_together_beat_the_nearest_alone(self):
        stops = [fb.spot_stop(k, 10, 9.0) for k in "abc"]
        order = fb.tour(stops, *line([-250, 300, 330]), rate=20.0)
        self.assertEqual([stops[i].key for i in order][0], "a")
        order = fb.tour(stops, *line([-700, 300, 330]), rate=42.0)
        self.assertEqual([stops[i].key for i in order], ["b", "c"])

    def test_the_best_tour_that_goes_on_to_where_we_are_bound(self):
        r = random.Random(1)
        for _ in range(60):
            n = r.randint(2, 5)
            at = [(r.uniform(0, 900), r.uniform(0, 900)) for _ in range(n)]
            stops = [fb.Stop(i, r.uniform(500, 9000), r.uniform(10, 120)) for i in range(n)]
            d = lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1])) / 5.8  # noqa: E731
            first = [d((450, 450), p) if r.random() > 0.15 else math.inf for p in at]
            between = [[d(p, q) for q in at] for p in at]
            worth = {o: self.worth(o, stops, first, between, rate=42.0) for k in range(n + 1) for o in itertools.permutations(range(n), k)}
            top, kept = max(worth.values()), max(v for o, v in worth.items() if o[:1] == (0,))
            got = self.worth(fb.tour(stops, first, between, rate=42.0, bound_for=0), stops, first, between, rate=42.0)
            self.assertAlmostEqual(got, kept if kept > 0 and top <= fb.KEEP * kept else top, places=6)

    def test_it_keeps_the_spot_it_is_bound_for_unless_another_is_clearly_better(self):
        stops = [fb.spot_stop(k, 10, 9.0) for k in "ab"]
        first, between = [30.0, 28.0], [[0, math.inf], [math.inf, 0]]
        self.assertEqual(fb.tour(stops, first, between, rate=42.0), [1])
        self.assertEqual(fb.tour(stops, first, between, rate=42.0, bound_for="a"), [0])
        self.assertEqual(fb.tour(stops, [110.0, 10.0], between, rate=42.0, bound_for="a"), [1])

    def test_no_way_there_and_not_worth_it(self):
        s = [fb.spot_stop("a", 10, 9.0), fb.spot_stop("b", 1, 9.0)]
        self.assertEqual(fb.tour(s, [math.inf, 200.0], [[0, math.inf], [math.inf, 0]], rate=42.0), [])
        self.assertEqual(fb.tour([], [], []), [])


class Banking(unittest.TestCase):
    def test_a_near_dock_and_a_hunter_lower_the_bar(self):
        self.assertLess(fb.bank_at(20, fb.LOSS_PER_S), fb.bank_at(240, fb.LOSS_PER_S))
        self.assertGreater(fb.bank_at(80, fb.LOSS_PER_S), 8 * fb.NET_GP)
        self.assertLess(fb.bank_at(80, fb.LOSS_SEEN_PER_S), 0.7 * fb.bank_at(80, fb.LOSS_PER_S))

    def test_a_voyage_about_to_end_at_a_dock_makes_no_detour_to_one(self):
        """Seed 401 sent a crate half a minute before its time was up and docked a minute later."""
        whole = fb.bank_at(80, fb.LOSS_PER_S)
        self.assertEqual(fb.bank_at(80, fb.LOSS_PER_S, 7200.0), whole)
        self.assertGreater(fb.bank_at(80, fb.LOSS_PER_S, 300.0), 3 * whole)
        self.assertEqual(fb.bank_at(80, fb.LOSS_PER_S, 0.0), math.inf)

    def test_waiting_costs_more_with_more_to_lose(self):
        plain = fb.wait_gp_s(0, fb.LOSS_PER_S, 0)
        self.assertEqual(plain, fb.RATE)
        self.assertGreater(fb.wait_gp_s(200_000, fb.LOSS_SEEN_PER_S, 0), 1.2 * plain)
        self.assertGreater(fb.wait_gp_s(0, fb.LOSS_PER_S, 2), fb.wait_gp_s(0, fb.LOSS_PER_S, 1))

    def test_a_fresh_spot_near_by_is_worth_its_time_and_one_far_off_is_not(self):
        s = [fb.spot_stop("a", fb.SPOT_THROWS, fb.THROW_S)]
        self.assertEqual(fb.tour(s, [20.0], [[0]]), [0])
        self.assertEqual(fb.tour(s, [120.0], [[0]]), [])

    def test_two_operator_banking_separates_crate_only_from_salvage_touch_and_go(self):
        # Zero pending salvage never asks for a Touch-and-Go Dock Ship
        p0 = fb.plan_bank(160_000, 0, crate_detour_s=40.0, tng_detour_s=100.0, loss_per_s=fb.LOSS_PER_S)
        self.assertEqual(p0.action, "crate")

        # Wary risk near a guarded dock: 1 contract (20k) is too small to pay the 60 s relaunch wait over a quick Crate,
        # while 2 contracts + 1 upgrade (80k) upgrades the stop to Touch-and-Go
        small = fb.plan_bank(75_000, 20_000, crate_detour_s=40.0, tng_detour_s=100.0, loss_per_s=fb.LOSS_SEEN_PER_S)
        self.assertEqual(small.action, "crate")
        big = fb.plan_bank(40_000, 80_000, crate_detour_s=40.0, tng_detour_s=100.0, loss_per_s=fb.LOSS_SEEN_PER_S)
        self.assertEqual(big.action, "tng")

        # Near an unguarded dock (40 s) but far from any guarded dock (350 s): 40k salvage takes the quick local Crate,
        # while 100k salvage + 110k Hold pays the long guarded Touch-and-Go
        far_small = fb.plan_bank(75_000, 40_000, crate_detour_s=40.0, tng_detour_s=350.0, loss_per_s=fb.LOSS_SEEN_PER_S)
        self.assertEqual(far_small.action, "crate")
        far_big = fb.plan_bank(110_000, 100_000, crate_detour_s=40.0, tng_detour_s=350.0, loss_per_s=fb.LOSS_SEEN_PER_S)
        self.assertEqual(far_big.action, "tng")

        # Pure salvage (Hold empty right after an opportunistic crate) triggers Touch-and-Go once salvage >= tng_at
        pure = fb.plan_bank(0, 110_000, crate_detour_s=35.0, tng_detour_s=95.0, loss_per_s=fb.LOSS_SEEN_PER_S)
        self.assertEqual(pure.action, "tng")

        # Salvage by itself, the Hold just emptied by a crate (live 2027-01-02 03:11:27, 45 minutes to go, a player ship 2 minutes
        # before): one contract doesn't pay for the stop, two or an upgrade do; with no player ship about it takes more
        for salvage, loss, action in ((fb.salvage_gp(1), fb.LOSS_SEEN_PER_S, None), (fb.salvage_gp(2), fb.LOSS_SEEN_PER_S, "tng"),
                                      (fb.salvage_gp(0, 1), fb.LOSS_SEEN_PER_S, "tng"), (fb.salvage_gp(0, 1), fb.LOSS_PER_S, None),
                                      (fb.salvage_gp(1, 1), fb.LOSS_PER_S, "tng")):
            with self.subTest(salvage=salvage, loss=loss):
                self.assertEqual(fb.plan_bank(0, salvage, 27.5, 87.5, loss, 2700.0, rate=48.3).action, action)

        # Right before the voyage ends at a dock anyway, finite-horizon cost suppresses a wasteful Touch-and-Go
        ending = fb.plan_bank(60_000, 60_000, crate_detour_s=40.0, tng_detour_s=100.0, loss_per_s=fb.LOSS_PER_S, left_s=180.0)
        self.assertIsNone(ending.action)


class Repairs(unittest.TestCase):
    EVEN = {"hull": 0.73, "sails": 0.66, "guns": 0.68}

    def first(self, sails, hull, guns, falls=None, dock_s=60.0):
        return fb.repair_first({"hull": hull, "sails": sails, "guns": guns}, {**self.EVEN, **(falls or {})}, dock_s + 10.0)

    def test_sails_first_unless_the_hull_wont_last_to_the_dock(self):
        self.assertEqual(self.first(80, 40, 80), "hull")
        self.assertEqual(self.first(80, 40, 80, {"sails": 1.5, "hull": 0.3}), "sails")
        self.assertEqual(self.first(45, 70, 80), "sails")
        self.assertEqual(self.first(45, 70, 80, dock_s=90.0), "hull")
        self.assertEqual(self.first(30, 80, 80), "sails")

    def test_guns_when_they_open_the_ship_to_boarders_sooner(self):
        self.assertEqual(self.first(90, 90, 40, {"guns": 1.2}), "guns")
        self.assertEqual(self.first(30, 90, 30), "sails")               # both open already: the speed too

    def test_a_repair_is_not_spent_on_a_gauge_nearly_full(self):
        self.assertIsNone(self.first(95, 95, 95))
        self.assertEqual(self.first(90, 30, 90), "hull")

    def test_falls_are_believed_the_more_of_them_are_seen(self):
        self.assertAlmostEqual(fb.fall_rate(0.0, 0.0), fb.FALL0)
        self.assertGreater(fb.fall_rate(60.0, 30.0), 1.5)
        self.assertLess(fb.fall_rate(0.0, 30.0), 0.2)

    def test_pursuit_repairs_start_on_first_salvo_and_post_chase_clears_boarding_floor(self):
        # First salvo (-11% Sails): default 0.7 threshold waits, active pursuit (0.35) starts the 11 s cast at once
        gauges = {"hull": 92.0, "sails": 89.0, "guns": 94.0}
        self.assertIsNone(fb.repair_first(gauges, self.EVEN, 70.0))
        self.assertEqual(fb.repair_first(gauges, self.EVEN, 70.0, min_share=fb.HUNTED_REPAIR_SHARE), "sails")
        # Full gauges while evading out of gun range never burn a repair kit (`0.7 * 11 >= 0.35 * 22` without the <97% guard)
        full = {"hull": 100.0, "sails": 100.0, "guns": 100.0}
        self.assertIsNone(fb.repair_first(full, {"hull": fb.FALL0, "sails": fb.FALL0, "guns": fb.FALL0}, 70.0,
                                          min_share=fb.HUNTED_REPAIR_SHARE, under_fire=True))
        self.assertIsNone(fb.repair_first({"hull": 95.0, "sails": 98.0, "guns": 99.0}, self.EVEN, 70.0,
                                          min_share=fb.REPAIR_SHARE, under_fire=False))

        # Post-carrack state (Hull 57%, Sails 72%, Guns 30%): Guns (< 45%) outrank routine Hull (< 85%)
        self.assertEqual(fb.boarding_repair({"hull": 57.0, "sails": 72.0, "guns": 30.0}), "guns")
        self.assertEqual(fb.boarding_repair({"hull": 57.0, "sails": 38.0, "guns": 30.0}), "sails")
        self.assertIsNone(fb.boarding_repair({"hull": 44.0, "sails": 38.0, "guns": 30.0}))
        self.assertIsNone(fb.boarding_repair({"hull": 57.0, "sails": 72.0, "guns": 52.0}))


if __name__ == "__main__":
    unittest.main()
