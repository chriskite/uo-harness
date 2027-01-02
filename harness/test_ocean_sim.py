"""The simulated ocean (harness/sim/ocean.py, sim/ocean_run.py): its rules against what the captures showed, and a short
voyage of the real fishing runner.

    python harness/test_ocean_sim.py
"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import uomap  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import ocean, ocean_run  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.run import is_batch  # noqa: E402


def sea(start=(4300, 1400), quiet=True, **fisher):
    """A world and its client link; `quiet`: one other ship, no players."""
    sc = copy.deepcopy(ocean.load())
    if quiet:
        sc["npc_ships"].update(count=1, count_far=0)
        sc["player_ships"]["per_hour"] = 0
    sc["fisher"].update(fisher)
    w = ocean.OceanWorld(sc, seed=3, start=start)
    return w, SimLink(w, simclock.SimClock(epoch=ocean_run.EPOCH))


def texts(link):
    return [e.get("text") for e in link.events if e.get("ev") == "speech_heard"]


@unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
class OceanSim(unittest.TestCase):
    def test_the_ship_sails_at_the_measured_pace_and_over_the_seam(self):
        w, link = sea(start=(4660, 1400))
        self.assertEqual(w.facing, 2)
        link.send(actions.say_ascii("[Forward"))
        t0 = None
        while w.x > 4000:
            link.clock.advance(0.02)
            t0 = t0 or (w.t if w.m["tiles"] else None)
            self.assertLess(w.t, 30)
        self.assertEqual(w.x, 31)                              # 4699 -> 31, 30 -> 4698 (live 20261230_181501)
        self.assertEqual(ocean.sail(30, 1400, -1, 1), (4698, 1401))
        per_tile = (w.t - t0) / (w.m["tiles"] - 1)
        self.assertTrue(0.165 < per_tile < 0.18, per_tile)     # speed byte 15: 0.172 s a tile
        me = link.state()["world"]["self"]
        self.assertEqual((me["x"], me["y"]), (w.player.x, w.player.y))   # the client's model came over with the ship

    def test_the_north_seam_carries_the_ship_over_and_back_and_hides_what_lies_there(self):
        """y 30 -> 6111 and 6112 -> 31, x kept (live 2027-01-02 02:48:40, 02:53:56)."""
        w, link = sea(start=(4176, 60))
        w.ships[0].x, w.ships[0].y = 4200, 70
        w._xy[0] = 4200, 70
        glass = next(s for s, it in w.items.items() if it["g"] == 0x14F5)
        for facing, y in ((0, 6111), (4, 31)):
            w.facing, was = facing, w.y
            link.send(actions.say_ascii("[Forward"))
            while abs(w.y - was) < 1000:
                link.clock.advance(0.02)
                self.assertLess(w.t, 60)
            link.send(actions.say_ascii("[Stop"))
            self.assertEqual((w.x, w.y), (4176, y))
            me = link.state()["world"]["self"]
            self.assertEqual((me["x"], me["y"]), (w.player.x, w.player.y))
            w._scan(glass)
            self.assertEqual(w.ships[0] in [row[4] for row in w.spy_rows], y == 31)
        self.assertEqual(w.m["seam_crossings"], 2)

    def test_the_far_side_leaves_our_own_as_it_was(self):
        at = {}
        for far in (0, 50):
            sc = copy.deepcopy(ocean.load())
            sc["npc_ships"]["count_far"] = sc["spots"]["count_far"] = far
            w = ocean.OceanWorld(sc, seed=3, start=(4300, 1400))
            near = [(o.x, o.y) for o in (*w.spots, *w.ships) if o.y < 4128]
            at[far] = near, w.rng.random(), len(w.spots) + len(w.ships) - len(near)
        self.assertEqual(at[0][:2], at[50][:2])
        self.assertEqual((at[0][2], at[50][2]), (0, 100))

    def test_the_spyglass_reaches_as_far_as_its_metal_and_the_ship_carry_it(self):
        """The four radii the captures showed."""
        for exc, mc, ship, radius in ((False, False, 3.78, 164), (False, False, 8.78, 169), (True, True, 8.78, 189),
                                      (True, True, 13.78, 194)):
            with self.subTest(radius=radius):
                w, _ = sea(spyglass={"metal": "agapite", "exceptional": exc, "mastercrafted": mc, "count": 1}, spy_ship=ship)
                self.assertEqual(w.spy_r, radius)

    def test_the_spyglass_gump_reads_as_the_live_one(self):
        w, link = sea()
        x, y = w.player.x, w.player.y
        for i, sp in enumerate(w.spots):
            sp.x, sp.y = (x + 30 + 10 * i, y - 5) if i < 10 else (1000, 1000)
        link.send(actions.dclick(next(s for s, it in w.items.items() if it["g"] == 0x14F5)))
        spy = fs.parse_spyglass_gump(fs.find_spyglass_gump(link.state()["world"]))
        self.assertEqual([r.distance for r in spy.rows], [30 + 10 * i for i in range(8)])    # 8 rows, nearest first
        self.assertEqual({r.kind for r in spy.rows}, {"fishing_spot"})

    def test_a_throw_is_refused_too_soon_and_from_too_far_and_ten_finish_the_spot(self):
        w, link = sea()
        w.sc["spots"]["spawn_p"] = 0.0
        link.clock.advance(1.1)
        prop, y = w.serial(), w.player.y
        sp = ocean.Spot(w.serial(), w.player.x + 13, y, [(prop, w.player.x + 13, y, 0x70B9, -3)], 10, False)
        w.spots.append(sp)
        w.near_spots = [sp]
        link.send(actions.dclick(prop))
        self.assertIn("You must be closer to that fishing spot to use it.", texts(link))
        sp.x, sp.props = w.player.x + 12, [(prop, w.player.x + 12, y, 0x70B9, -3)]
        link.clock.advance(0.3)
        link.send(actions.dclick(prop))             # within the 0.5 s between item uses: no throw either
        link.clock.advance(0.6)
        link.send(actions.dclick(prop))
        link.clock.advance(3.0)
        link.send(actions.dclick(prop))
        link.state()
        self.assertTrue(any("Someone is currently fishing" in t for t in texts(link)))
        for _ in range(9):
            link.clock.advance(3.6)
            link.send(actions.dclick(prop))
        link.clock.advance(4.0)
        link.state()
        self.assertEqual((w.m["throws"], w.m["spots"]), (10, 1))
        self.assertIn("You have completely fished out that location.", texts(link))

    def test_an_older_gumps_button_does_nothing(self):
        """Live 2026-12-31 22:00:51: a hotbar is sent again every 3 s under a new serial; a reply to the old one is lost."""
        w, link = sea()
        old = w.gumps[fc.GUMP_SHIP_ABILITIES][0]
        link.clock.advance(3.2)
        link.send(actions.gump_response(old, fc.GUMP_SHIP_ABILITIES, 7))
        self.assertEqual(w.fortune_until, 0.0)
        link.send(actions.gump_response(w.gumps[fc.GUMP_SHIP_ABILITIES][0], fc.GUMP_SHIP_ABILITIES, 7))
        self.assertGreater(w.fortune_until, w.t)

    def test_a_castaway_aboard_is_still_one_to_the_runner(self):
        """His town comes as plain speech after the label (live 20261230_181501), so "the castaway" stays his label."""
        w, link = sea()
        link.clock.advance(1.1)
        sp = ocean.Spot(w.serial(), w.player.x + 4, w.player.y, [], 10, True)
        w.spots.append(sp)
        w.near_spots = [sp]
        w._look()
        ca = next(iter(w.castaways))
        link.send(actions.single_click(ca))
        link.send(actions.say_ascii("I will take thee"))
        self.assertFalse(w.castaways[ca]["aboard"])           # nothing has come up at the spot yet
        sp.spawned = True
        link.send(actions.say_ascii("I will take thee"))
        link.send(actions.say_ascii("[Forward"))
        link.clock.advance(2.0)
        world = link.state()["world"]
        got = fs.find_castaways(world, (w.player.x, w.player.y), own_ship_serial=w.sc["ship"]["serial"])
        self.assertEqual([(c.serial, c.aboard) for c in got], [(ca, True)])
        self.assertIn(f"({w.castaways[ca]['town']})", texts(link))

    def test_no_hull_lies_over_another(self):
        """49,731 live steps: our hull touched other ships' hulls and never lay over one."""
        w, link = sea()
        s = w.ships[0]
        s.x, s.y, s.hostile, s.multi, s.balls = w.x + 20, w.y, True, 8, 4
        w._xy[0] = (s.x, s.y)
        link.send(actions.say_ascii("[Forward"))
        for _ in range(300):
            link.clock.advance(0.1)
            self.assertFalse(w._into_us(s.x, s.y, s.graphic))
        self.assertTrue(w.m["blocked"] and w.m["volleys"])

    def test_the_real_runner_plays_a_voyage_and_the_seed_decides_it(self):
        a, b = (ocean_run.run_once(ocean.load(), 2, 6.0) for _ in range(2))
        self.assertIsNone(a["error"])
        self.assertTrue(a["throws"] >= 5 and a["scans"] > 30 and a["tiles"] > 100, a)
        for r in (a, b):
            r.pop("wall_s"), r.pop("speed_x")
        self.assertEqual(a, b)


class Guard(unittest.TestCase):
    def test_a_batch_of_voyages_counts_as_a_simulator_batch(self):
        self.assertTrue(is_batch("python harness/sim/ocean_run.py --runs 50"))
        self.assertFalse(is_batch("python harness/sim/ocean_scan.py logs/session_x"))


if __name__ == "__main__":
    unittest.main()
