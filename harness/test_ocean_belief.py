"""harness/ocean_belief.py and harness/fisher.py: what is round our ship, and who is fishing.

    python harness/test_ocean_belief.py
"""
import math
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fisher  # noqa: E402
import fishing_spot as fs  # noqa: E402
import memory  # noqa: E402
import ocean_belief as ob  # noqa: E402
from ocean_nav import WRAP_EAST_X, WRAP_WEST_X, OceanMap, ocean_dist, ocean_offset  # noqa: E402

WORDS = ("east", "southeast", "south", "southwest", "west", "northwest", "north", "northeast")


def sea(h=1000):
    return OceanMap.from_sailable(np.ones((h, 1184), dtype=np.bool_), wrap_west_x=WRAP_WEST_X, wrap_east_x=WRAP_EAST_X)


def sight(us, at, kind="npc_ship", name="a large norse ship"):
    """The row a search from `us` shows of something at `at`: the exact Chebyshev distance and the compass word."""
    dx, dy = ocean_offset(us, at)
    a = math.atan2(dy, dx)
    return ob.Sight(kind, name, round(max(abs(dx), abs(dy))), fs.COMPASS_ANGLES[WORDS[round(a / (math.pi / 4)) % 8]])


def off(tr, at):
    return ocean_dist(tr.mean(), at)


class Belief(unittest.TestCase):
    def belief(self, radius=97, other=194):
        b = ob.OceanBelief(sea(), seed=1)
        b.player_radius, b.other_radius = radius, other
        return b

    def sail(self, b, start, step, at, n, **kw):
        """`n` searches 6 s apart, us moving `step` tiles between them; `at(i)`: where the contact is."""
        for i in range(n):
            us = ((start[0] + step[0] * i), start[1] + step[1] * i)
            if us[0] >= WRAP_EAST_X:
                us = (us[0] - 4668, us[1])
            b._note_us(*us, 100.0 + 6 * i)
            b.scan([sight(us, at(i), **kw)], us, 100.0 + 6 * i)
        return us

    def test_a_still_ship_is_pinned_by_sailing_past_it(self):
        b = self.belief()
        self.sail(b, (1000, 1000), (20, 20), lambda i: (1150, 1040), 8)
        self.assertEqual(len(b.tracks), 1)
        tr = next(iter(b.tracks.values()))
        self.assertLess(off(tr, (1150, 1040)), 4)
        self.assertLess(tr.spread(), 8)
        self.assertGreater(tr.still_share(), 0.9)

    def test_a_search_leaves_a_ship_in_view_its_own_speed(self):
        b = self.belief()
        self.sail(b, (1000, 1000), (0, 0), lambda i: (1040, 1000), 2)
        tr = next(iter(b.tracks.values()))
        tr.serial = 1
        b._pin(tr, 1020.0, 1003.0, (-5.9, 0.0), 106.5)
        b.scan([sight((1000, 1000), (1019, 1003))], (1000, 1000), 106.501)
        self.assertEqual((tr.mean(), tr.rows), ((1020.0, 1003.0), 3))
        self.assertAlmostEqual(tr.velocity()[0], -5.9)

    def test_an_npc_ship_gone_out_of_view_is_thought_to_lie_still(self):
        """Out of view is out of its leash: carried on with its last step, its place was wrong by the next search."""
        b = self.belief()
        self.sail(b, (1000, 1000), (0, 0), lambda i: (1040, 1000), 2)
        tr = next(iter(b.tracks.values()))
        tr.serial = 1
        b._pin(tr, 1028.0, 1003.0, (-5.9, 0.0), 106.5)
        b.update({"self": {"x": 1000, "y": 1000}}, 106.8, 2)
        self.assertIsNone(tr.serial)
        self.assertGreater(tr.still_share(), 0.7)

    def test_a_ship_coming_into_view_is_the_one_of_its_size(self):
        """A hunter that came by an NPC ship was taken for it, and no more for one after us."""
        b = self.belief()
        b._note_us(1000.0, 1000.0, 100.0)
        b.scan([sight((1000, 1000), (1020, 1000), name="a small orc ship"),
                sight((1000, 1000), (1024, 1000), kind="player_unknown", name="a medium dragon ship")], (1000, 1000), 100.0)
        orc, her = sorted(b.tracks.values(), key=lambda t: t.distance)
        hull = {"self": {"x": 1000, "y": 1000}, "items": {"0x40000099": {"data_type": 2, "graphic": 0xC, "x": 1020, "y": 1001}}}
        b.update(hull, 100.3, 1)
        self.assertEqual((orc.serial, her.serial), (None, 0x40000099))
        # and what a search of the water it lies in does not name was mistaken all along
        b.scan([sight((1000, 1000), (1020, 1000), name="a small orc ship")], (1000, 1000), 106.0)
        self.assertEqual([t.name for t in b.tracks.values()], ["a small orc ship"])

    def test_what_lies_over_a_seam_is_neither_seen_nor_ruled_out(self):
        """Of 504 searches within 60 tiles of the east-west seam none showed what lay over it, and over the north one six rows
        gave way to a single other (live 2027-01-02 02:12:43, docs/NOTES.md "The seam")."""
        for us, step, ship, over, back in (((4600, 1000), (10, 5), (4630, 1060), (40, 1030), (4680, 1050)),
                                           ((4176, 130), (5, -8), (4240, 90), (4220, 6100), (4215, 60))):
            with self.subTest(ship=ship):
                b = ob.OceanBelief(sea(1536), seed=1)
                b.player_radius, b.other_radius = 97, 194
                self.sail(b, us, step, lambda i: ship, 8)
                tr = next(iter(b.tracks.values()))
                self.assertLess(off(tr, ship), 5)
                # over the seam a search shows other things; she is not among them, and still where she was
                b.scan([sight(over, (over[0] + 30, over[1] - 20), name="a small orc ship")], over, 160.0)
                self.assertIn(tr.id, b.tracks)
                self.assertLess(off(tr, ship), 5)
                self.assertAlmostEqual(b.coverage.age(*ship, 160.0), 18.0)       # (not searched from there)
                # and back again the row is hers
                b.scan([sight(back, ship)], back, 172.0)
                self.assertEqual(b.tracks[tr.id].rows, 9)
                # a search of her water without her ends it
                b.scan([], back, 178.0)
                self.assertNotIn(tr.id, b.tracks)

    def test_no_place_is_over_the_seam_from_where_a_row_was_seen(self):
        """Live 2027-01-02 02:08:27, a spot 73 tiles northeast of y 74: the middle of that lies past the edge."""
        row = fs.SpyglassRow(0, "fishing_spot", "a fishing spot", 73, "Northeast", 28837, 2603, 100, 200)
        self.assertEqual(row.est_pos((4271, 90)), (4344, 30))
        b = ob.OceanBelief(sea(1536), seed=1)
        b.other_radius = 194
        b.scan([ob.Sight("fishing_spot", "a fishing spot", 73, fs.COMPASS_ANGLES["northeast"])], (4271, 74), 100.0)
        tr = next(iter(b.tracks.values()))
        self.assertTrue((tr.y >= 30).all() and (tr.y < 74).all())

    def test_a_ship_on_a_course_at_us_is_called_dangerous_and_one_sailing_off_is_not(self):
        b = self.belief(radius=97)
        kw = {"kind": "player_unknown", "name": "a carrack"}
        self.sail(b, (1000, 1000), (0, 0), lambda i: (1140 - 27 * i, 1010), 3, **kw)
        tr = next(iter(b.tracks.values()))
        self.assertLess(tr.range_rate, -3)
        self.assertLess(tr.velocity()[0], -1.5)
        b = self.belief(radius=97)
        self.sail(b, (1000, 1000), (0, 0), lambda i: (1080 + 27 * i, 1010), 3, **kw)
        self.assertEqual(b.assess(next(iter(b.tracks.values()))).tier, "watch")

    def test_infamy_from_how_far_off_a_ship_shows(self):
        # the large dragonship of 20261230_233551, 162 tiles off with a 97-tile radius; the small ship of 2026-12-31 at 50
        self.assertEqual(ob.infamy_floor(162, 97, "a large dragon ship"), 7)
        self.assertEqual(ob.infamy_floor(183, 97, "a galleon"), 0)
        self.assertEqual(ob.infamy_floor(50, 97, "a small ship"), 0)
        b = self.belief()
        self.sail(b, (1000, 1000), (0, 0), lambda i: (1162, 1000), 1, kind="player_unknown", name="a large dragon ship")
        self.assertEqual(b.assess(next(iter(b.tracks.values()))).tier, "evade")

    def test_only_fishermen_are_passive(self):
        for name, passive in (("a small fishing ship", True), ("a medium tradesman ship", False), ("a merchant galleon", False),
                              ("orc reaver galleon", False)):
            self.assertEqual(ob.is_passive_npc(name), passive, name)

    def test_a_search_that_should_have_shown_it_rules_a_contact_out(self):
        b = self.belief()
        us = self.sail(b, (1000, 1000), (10, 10), lambda i: (1060, 1000), 3, kind="fishing_spot", name="a fishing spot")
        b.scan([], us, 130.0)
        self.assertEqual(b.tracks, {})

    def test_a_full_page_rules_out_nothing_beyond_its_last_row(self):
        b = self.belief()
        us = self.sail(b, (1000, 1000), (10, 10), lambda i: (1150, 1000), 2, kind="fishing_spot", name="a fishing spot")
        near = [ob.Sight("npc_ship", f"a small crew{i} ship", 40 + i, 0.0) for i in range(8)]
        b.scan(near, us, 118.0, full=True)
        self.assertEqual(len(b.spots()), 1)
        self.assertEqual(b.coverage.age(1030, 1000, 118.0), 0)
        self.assertEqual(b.coverage.age(1150, 1000, 118.0), 12)      # only the searches before it looked there
        self.assertEqual(b.coverage.age(1500, 1000, 118.0), math.inf)


class Pages(unittest.TestCase):
    """The Spyglass's page as the client has it: a search each 6.01 s, and the same page again on every click on it."""

    def setUp(self):
        self.rows = []
        for name, fake in (("find_spyglass_gump", lambda w: w), ("parse_spyglass_gump", lambda g: SimpleNamespace(
                rows=self.rows, player_radius=97, other_radius=194))):
            patch = mock.patch.object(fs, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.b = ob.OceanBelief(sea(), seed=1)

    def page(self, us, t, *rows):
        self.rows = [SimpleNamespace(kind=k, name=n, distance=d, direction=w) for k, n, d, w in rows]
        return self.b.update({"self": {"serial": "0x1", "x": us[0], "y": us[1]},
                              "spyglass_scan": {"x": us[0], "y": us[1], "t": t}}, t)

    def test_a_page_sent_again_on_a_click_is_no_search(self):
        rows = [("npc_ship", "a large norse ship", 80, "North"), ("fishing_spot", "a fishing spot", 60, "East")]
        self.assertTrue(self.page((1000, 1000), 100.0, *rows))
        self.assertFalse(self.page((1000, 1018), 103.0, *rows))
        self.assertEqual({t.rows for t in self.b.tracks.values()}, {1})

    def test_a_ship_that_keeps_up_with_us_is_not_lost(self):
        """Its row reads the same in every search: as far off, in the same direction."""
        for i in range(10):
            self.assertTrue(self.page((1000, 1000 + 36 * i), 100.0 + 6.01 * i, ("player_unknown", "a small ship", 80, "North")))
        (tr,) = self.b.tracks.values()
        self.assertEqual(tr.rows, 10)
        self.assertLess(off(tr, (1000, 1000 + 36 * 9 - 80)), 40)


def heard(text, **kw):
    return {"ev": "speech_heard", "text": text, **kw}


class Fisher(unittest.TestCase):
    def profile(self):
        p = fisher.FisherProfile()
        world = {"self": {"skills": {"18": {"value": 1200}}},
                 "items": {"0x40000001": {"graphic": fs.NET_GRAPHIC, "name": "exceptional leather fishing net"},
                           "0x40000002": {"graphic": fs.NET_GRAPHIC, "name": "special fishing net : 3"}}}
        p.observe(world, [], 10.0)
        return p

    def test_logans_build_at_the_end_of_2026_12_31(self):
        p = self.profile()
        self.assertIsNone(p.skill(10.0))                        # not every part has been seen
        p.hear({"ev": "gump_open", "gump_id": fisher.LINKS_GUMP, "lines": ["10", "Effective Harvest Skill (+10.00)"]}, 11.0)
        p.hear({"ev": "gump_open", "gump_id": "0xFB541B76", "lines": ["+2.17%", "Effective Fishing Skill", "+33.8", "+2.0"]}, 12.0)
        p.hear(heard("(Harvest Aspect 1,225.5/2000 xp)"), 13.0)
        p.hear(heard("[mastercrafted by Yves Saint Laure]", serial=0x40000001), 14.0)
        self.assertEqual(p.skill(20.0), 181.8)
        p.hear(heard("Using mariner's fortune!"), 20.0)
        self.assertEqual((p.skill(21.0), p.skill(201.0)), (191.8, 181.8))
        p.hear({"ev": "gump_open", "gump_id": "0x907FC735", "lines": ["500", "Set", "Harvest", "Tier 4", "0/2500xp"]}, 30.0)
        self.assertEqual(p.skill(300.0), 182.8)
        self.assertFalse(p.aspect_full())
        p.hear(heard("(Harvest Aspect 2,500/2500 xp)"), 31.0)
        self.assertTrue(p.aspect_full())

    def test_a_throw_is_logged_with_its_spot_and_kept_once(self):
        w = fisher.ThrowWatch(self.profile())
        w.at((100, 200))
        a = w.hear(heard("You catch a crab."), 50.0)
        w.at((101, 199))                                        # another prop of the same spot
        b = w.hear(heard("Something emerges from the water!"), 53.6)
        self.assertEqual((a.n, b.n, b.outcome, (b.x, b.y)), (1, 2, "spawn", (100, 200)))
        w.hear(heard("You have completely fished out that location."), 54.0)
        w.at((150, 200))
        self.assertEqual(w.hear(heard("You catch a fish."), 60.0).n, 1)
        con = memory.connect(":memory:")
        fisher.store(con, 7, [a, b], "test")
        fisher.store(con, 7, [a, b], "test")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM fishing_throws").fetchone()[0], 2)
        con.close()

    def test_the_fit_finds_where_small_fish_stop(self):
        rng = np.random.default_rng(3)
        rows = [(s, rng.random() < 0.006 * (196 - s)) for s in rng.choice([120, 150, 165, 182, 192], 4000)]
        slope, zero = fisher.fit_small(rows)
        self.assertAlmostEqual(slope, 0.006, delta=0.001)
        self.assertAlmostEqual(zero, 196, delta=4)
        self.assertIsNone(fisher.fit_small(rows[:20]))


if __name__ == "__main__":
    unittest.main()
