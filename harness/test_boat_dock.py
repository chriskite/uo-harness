"""Offline unit tests for harness/boat_dock.py (Phase F3)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boat_dock as bd  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402

ME = 0x00104A60
PACK = 0x445E9F92
DM_SER = 0x0078D1EF


class FakeIO:
    """Deterministic fake LinkIO driving Dockmaster / Launch / Crate / Dock sequences."""

    def __init__(self, states_and_events):
        self.queue = list(states_and_events)
        self.sent = []
        self.last_st = self.queue[0][0]

    def send(self, pkt: bytes):
        self.sent.append(pkt)

    def poll(self):
        if self.queue:
            st, evs = self.queue.pop(0)
            self.last_st = st
            return st, evs
        return self.last_st, []


def _land_state(gumps=()):
    return {
        "world": {
            "self": {"serial": f"0x{ME:08X}", "x": 4154, "y": 1425, "z": 6, "map": 0},
            "mobiles": {
                f"0x{DM_SER:08X}": {"name": "BigDockEnergy", "x": 4156, "y": 1425, "z": 6, "notoriety": 7},
            },
            "labels": {f"0x{DM_SER:08X}": "BigDockEnergy the dockmaster"},
            "items": {
                f"0x{PACK:08X}": {"graphic": 0x0E75, "container": f"0x{ME:08X}", "layer": 0x15},
            },
            "gumps": list(gumps),
            "boats": {},
        }
    }


REAL_DOCKED_GUMP = {
    "serial": "0x08020001",
    "gump_id": f"0x{bd.GUMP_DOCKMASTER:08X}",
    "open": True,
    "lines": [
        "Guide", "Dockmaster", "Docked Ships on Account", "Infamy", "0",
        "Sort by Ship Value", "Launch", "10", "Prom Night", "Inspect",
        "Medium Dragonship", "Ship Value", "15,600", "Retrieve Deed", "Add Ship Deed to Dock",
    ],
    "layout": (
        "{ button 14 15 2094 2095 1 0 1 }"
        "{ button 41 111 2151 2154 1 0 10 }{ text 90 111 1152 8 }{ text 90 130 2036 10 }{ text 250 130 2036 12 }"
        "{ button 171 142 2118 2117 1 0 20 }{ button 465 111 2151 2154 1 0 30 }"
        "{ button 39 515 4011 4013 1 0 6 }"
    ),
}

REAL_ONBOARD_GUMP = {
    "serial": "0x08020002",
    "gump_id": f"0x{bd.GUMP_DOCKMASTER:08X}",
    "open": True,
    "lines": ["Guide", "Dockmaster", "Docked Ships on Account", "Infamy", "0",
              "Sort by Ship Value", "Add Ship Deed to Dock", "Dock Ship", "Shipping Crate"],
    "layout": (
        "{ button 39 515 4011 4013 1 0 6 }"
        "{ button 241 515 4020 4022 1 0 7 }"
        "{ button 369 515 4029 4031 1 0 8 }"
    ),
}


class TestBoatDock(unittest.TestCase):
    def test_parse_dockmaster_gump_and_wait_seconds(self):
        dg = bd.parse_dockmaster_gump(REAL_DOCKED_GUMP)
        self.assertEqual(dg.infamy, 0)
        self.assertFalse(dg.can_dock)
        self.assertFalse(dg.can_shipping_crate)
        self.assertEqual(len(dg.ships), 1)
        self.assertEqual(dg.ships[0].name, "Prom Night")
        self.assertEqual(dg.ships[0].ship_type, "Medium Dragonship")
        self.assertEqual(dg.ships[0].launch_button, 10)

        og = bd.parse_dockmaster_gump(REAL_ONBOARD_GUMP)
        self.assertTrue(og.can_dock)
        self.assertTrue(og.can_shipping_crate)
        self.assertEqual(og.ships, [])

        self.assertEqual(bd.parse_wait_seconds("You have traveled too recently and must wait another 2 minutes and 15 seconds before you may launch a ship."), 135.0)
        self.assertEqual(bd.parse_wait_seconds("The ship has not been stationary long enough to dock. You must wait 2 seconds."), 2.0)
        self.assertEqual(bd.parse_wait_seconds("You must wait 1 minute before doing that."), 60.0)
        self.assertIsNone(bd.parse_wait_seconds("You launch the ship."))

    def test_resolve_launch_dock_dtf_and_any_tome_dock(self):
        t_dtf = bd.resolve_launch_dock("dtf")
        self.assertEqual(t_dtf.method, "dtf_walk")
        self.assertEqual(t_dtf.dock["id"], "allied_dtf_gh")

        t_wh = bd.resolve_launch_dock("Winter Harbor")
        self.assertEqual(t_wh.method, "dtf_tome_recall")
        self.assertIn("Winter Harbor", t_wh.rune_name)
        self.assertIn(t_wh.tome_title, bd.DTF_DOCK_TOME_TITLES)

        t_sh = bd.resolve_launch_dock("Shelter Island")
        self.assertEqual(t_sh.method, "dtf_tome_recall")
        self.assertEqual(t_sh.dock["id"], "pub_shelter_island")

    def test_launch_handles_cooldown_then_succeeds(self):
        now = [100.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        waits = []
        io = FakeIO([
            (_land_state(), []),                                   # poll before open -> dclick DM
            (_land_state([REAL_DOCKED_GUMP]), []),                 # gump opens -> click launch (btn 10)
            (_land_state(), [{"ev": "speech_heard", "text": "You have traveled too recently and must wait another 3 seconds before you may launch a ship."}]),
            # During cooldown sleep (4s -> 4 polls)
            (_land_state(), []), (_land_state(), []), (_land_state(), []), (_land_state(), []),
            # Retry open & launch -> succeeds!
            (_land_state(), []),
            (_land_state([REAL_DOCKED_GUMP]), []),
            (_land_state(), [{"ev": "speech_heard", "text": "You launch the ship."}]),
        ])
        res = bd.launch_ship(io, "Prom Night", on_wait=lambda r, s, e: waits.append(r), clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        self.assertEqual(res["ship"], "Prom Night")
        self.assertGreater(len(waits), 0)
        # Sent two dclicks (0x06) and two gump responses (0xB1)
        self.assertEqual([p[0] for p in io.sent], [0x06, 0xB1, 0x06, 0xB1])

    def test_launch_answers_0x6c_placement_cursor_and_retries_blocked_tile(self):
        now = [150.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        def _st(gumps=(), cursor_id=None):
            s = _land_state(gumps)
            if cursor_id is not None:
                s["world"]["target"] = {"active": True, "cursor_id": cursor_id, "cursor_type": 0}
            return s

        io = FakeIO([
            (_st([REAL_DOCKED_GUMP]), []),
            (_st(cursor_id=0x02BC9001), []),
            (_st(), [{"ev": "speech_heard", "text": "A ship cannot be placed there. You must try another location."}]),
            (_st([REAL_DOCKED_GUMP]), []),
            (_st(cursor_id=0x02BC9002), []),
            (_st(), [{"ev": "speech_heard", "text": "You launch the ship."}]),
        ])
        res = bd.launch_ship(io, "Prom Night", clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        # B1 Launch -> 6C target_xyz (1st tile) -> B1 Launch -> 6C target_xyz (2nd tile)
        self.assertEqual([p[0] for p in io.sent], [0xB1, 0x6C, 0xB1, 0x6C])
        # The two 0x6C target coordinates must differ!
        t1 = (int.from_bytes(io.sent[1][11:15], "big"), int.from_bytes(io.sent[1][15:19], "big"))
        t2 = (int.from_bytes(io.sent[3][11:15], "big"), int.from_bytes(io.sent[3][15:19], "big"))
        self.assertNotEqual(t1, t2)

    def test_shipping_crate_and_dock_ship_retry_stationary_wait(self):
        now = [200.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        # Shipping crate succeeds on first press
        io_crate = FakeIO([
            (_land_state([REAL_ONBOARD_GUMP]), []),
            (_land_state(), [{"ev": "speech_heard", "text": "You pay 250 gold to have your ship's hold contents transported to your house. The shipping crate is now at your house's shipping crate tile location (3573, 3249, 6)."}]),
        ])
        r1 = bd.send_shipping_crate(io_crate, clock=clock, sleep=sleep)
        self.assertTrue(r1["ok"])
        self.assertEqual([p[0] for p in io_crate.sent], [0xB1])

        # Dock ship hits 2s stationary wait then succeeds on retry
        io_dock = FakeIO([
            (_land_state([REAL_ONBOARD_GUMP]), []),
            (_land_state(), [{"ev": "speech_heard", "text": "The ship has not been stationary long enough to dock. You must wait 2 seconds."}]),
            (_land_state([REAL_ONBOARD_GUMP]), []),
            (_land_state(), [{"ev": "speech_heard", "text": "You dock the ship at the dockmaster. You may now access this ship in the future at any dockmaster."}]),
        ])
        r2 = bd.dock_ship(io_dock, clock=clock, sleep=sleep)
        self.assertTrue(r2["ok"])
        self.assertEqual([p[0] for p in io_dock.sent], [0xB1, 0xB1])

    def test_supply_check_and_home_shipping_crates(self):
        st = _land_state()
        w = st["world"]
        pk = f"0x{PACK:08X}"
        w["items"]["0x40000101"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": pk}
        w["items"]["0x40000102"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "name": "exceptional leather fishing net"}
        w["items"]["0x40000103"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": pk}
        w["items"]["0x40000104"] = {"graphic": fc.BANDAGE_GRAPHIC, "container": pk, "amount": 50}
        w["items"]["0x40000105"] = {"graphic": healing.HEAL_POTION_GRAPHIC, "container": pk, "amount": 15}
        w["items"]["0x40000106"] = {"graphic": healing.CURE_POTION_GRAPHIC, "container": pk, "amount": 10}
        w["items"]["0x40000107"] = {"graphic": fc.HARPOON_GRAPHIC, "container": pk}
        w["items"]["0x76000001"] = {"graphic": 0x0E3C, "x": 3573, "y": 3249, "z": 6, "name": "a shipping crate"}

        rep = bd.supply_check(w, ME)
        self.assertTrue(rep.ok, rep.missing)
        self.assertEqual(bd.find_home_shipping_crates(w), [0x76000001])

        # Drop spyglasses to 0 -> triggers home restock
        del w["items"]["0x40000101"]
        rep2 = bd.supply_check(w, ME)
        self.assertFalse(rep2.ok)
        self.assertTrue(any("spyglasses" in m for m in rep2.missing))

    def test_restock_spyglasses_from_pouch_in_main_house_chest(self):
        now = [300.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        chest = 0x4AE0DD2C
        pouch_ser = 0x50000001
        home = {"chest": {"serial": f"0x{chest:08X}"}}

        def _make_st(containers=(), reveal_pouch=False):
            st = _land_state()
            w = st["world"]
            w["containers"] = list(containers)
            w["items"][f"0x{chest:08X}"] = {"graphic": 0x0E41, "x": 3575, "y": 3250, "z": 23}
            if f"0x{chest:08X}" in containers:
                w["items"][f"0x{pouch_ser:08X}"] = {"graphic": 0x0E79, "container": f"0x{chest:08X}"}
            if reveal_pouch:
                for i in range(4):
                    w["items"][f"0x5000010{i}"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": f"0x{pouch_ser:08X}"}
            return st

        io = FakeIO([
            (_make_st(), []),                                                   # initial poll
            (_make_st(), []),                                                   # _open_container_wait(chest) initial poll -> dclick chest
            (_make_st([f"0x{chest:08X}"]), []),                                 # chest opened -> sees pouch
            (_make_st([f"0x{chest:08X}"]), []),                                 # _open_container_wait(pouch) initial poll -> dclick pouch
            (_make_st([f"0x{chest:08X}", f"0x{pouch_ser:08X}"], True), []),     # pouch opened -> 4 spyglasses revealed
        ])
        res = bd.restock_spyglasses_from_chest(io, home, target_count=3, clock=clock, sleep=sleep)
        self.assertEqual(res, {"have": 3, "taken": 3, "short": 0})
        # Two container opens (0x06 chest, 0x06 pouch) + 3 x (0x07 lift + 0x08 drop)
        self.assertEqual([p[0] for p in io.sent], [0x06, 0x06, 0x07, 0x08, 0x07, 0x08, 0x07, 0x08])

    def test_deposit_special_nets_to_chest_pouch_from_pack_and_crate(self):
        now = [400.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        chest = 0x4AE0DD2C
        net_pouch = 0x74D47288
        spy_pouch = 0x74C91A11
        crate = 0x761C3D99
        crate_pouch = 0x757067D2
        home = {"chest": {"serial": f"0x{chest:08X}"}}  # no hint -> tests auto-discovery!

        def _mk(containers=()):
            st = _land_state()
            w = st["world"]
            pk = f"0x{PACK:08X}"
            w["containers"] = list(containers)
            # Backpack: 1 crafted leather net (must stay!) + 1 special fishing net stack (amt=2)
            w["items"]["0x40000201"] = {"graphic": fs.NET_GRAPHIC, "hue": 0, "amount": 1, "container": pk}
            w["items"]["0x40000202"] = {"graphic": fs.NET_GRAPHIC, "hue": 2814, "amount": 2, "container": pk, "name": "special fishing net"}
            # Ground Shipping Crate inside house (at 3574, 3251) holding a nested pouch with 1 special net
            w["items"][f"0x{crate:08X}"] = {"graphic": 0x0E3D, "x": 3574, "y": 3251, "z": 6, "name": "(13 items)"}
            if f"0x{crate:08X}" in containers:
                w["items"][f"0x{crate_pouch:08X}"] = {"graphic": 0x0E79, "container": f"0x{crate:08X}"}
                w["items"]["0x40000203"] = {"graphic": fs.NET_GRAPHIC, "hue": 2871, "amount": 1, "container": f"0x{crate:08X}"}
            if f"0x{crate_pouch:08X}" in containers:
                w["items"]["0x40000204"] = {"graphic": fs.NET_GRAPHIC, "hue": 2839, "amount": 3, "container": f"0x{crate_pouch:08X}"}
            # Main house chest with two pouches: spyglass pouch (lower serial) + special nets pouch (0x74D47288)
            w["items"][f"0x{chest:08X}"] = {"graphic": 0x0E43, "x": 3575, "y": 3250, "z": 23}
            if f"0x{chest:08X}" in containers:
                w["items"][f"0x{spy_pouch:08X}"] = {"graphic": 0x0E79, "container": f"0x{chest:08X}"}
                w["items"][f"0x{net_pouch:08X}"] = {"graphic": 0x0E79, "container": f"0x{chest:08X}"}
            if f"0x{spy_pouch:08X}" in containers:
                w["items"]["0x50000301"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": f"0x{spy_pouch:08X}"}
            if f"0x{net_pouch:08X}" in containers:
                w["items"]["0x50000302"] = {"graphic": fs.NET_GRAPHIC, "hue": 2795, "amount": 1, "container": f"0x{net_pouch:08X}"}
            return st

        c_crate = f"0x{crate:08X}"
        c_cpouch = f"0x{crate_pouch:08X}"
        c_chest = f"0x{chest:08X}"
        c_spy = f"0x{spy_pouch:08X}"
        c_net = f"0x{net_pouch:08X}"
        io = FakeIO([
            (_mk(), []),                                              # initial poll
            (_mk(), []),                                              # open crate
            (_mk([c_crate]), []),                                     # crate opened
            (_mk([c_crate]), []),                                     # open crate_pouch
            (_mk([c_crate, c_cpouch]), []),                           # crate_pouch opened
            (_mk([c_crate, c_cpouch]), []),                           # open chest
            (_mk([c_crate, c_cpouch, c_chest]), []),                  # chest opened -> sees spy_pouch, net_pouch
            (_mk([c_crate, c_cpouch, c_chest]), []),                  # open spy_pouch
            (_mk([c_crate, c_cpouch, c_chest, c_spy]), []),           # spy_pouch has spyglasses, not nets
            (_mk([c_crate, c_cpouch, c_chest, c_spy]), []),           # open net_pouch
            (_mk([c_crate, c_cpouch, c_chest, c_spy, c_net]), []),    # net_pouch has special net -> chosen!
        ])
        res = bd.deposit_special_nets_to_chest(io, home, clock=clock, sleep=sleep)
        self.assertEqual(res, {"moved": 6, "stacks": 3, "dest": c_net, "used_pouch": True})
        # Verify every 0x08 drop targeted net_pouch (0x74D47288), and crafted leather net 0x40000201 was NOT lifted!
        lifts = [int.from_bytes(p[1:5], "big") for p in io.sent if p[0] == 0x07]
        drops = [int.from_bytes(p[18:22], "big") for p in io.sent if p[0] == 0x08]
        self.assertEqual(set(lifts), {0x40000202, 0x40000203, 0x40000204})
        self.assertEqual(drops, [net_pouch, net_pouch, net_pouch])

    @unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
    def test_pick_nearest_dock_excludes_lawless_corpse_creek(self):
        om = ocean_nav.OceanMap.load()
        # Right near Corpse Creek (838, 744) -> excludes lawless Corpse Creek, picks Sunken City or Terran!
        pick = bd.pick_nearest_dock((800, 760), om, exclude_lawless=True)
        self.assertIsNotNone(pick)
        dm, ap = pick
        self.assertNotEqual(dm["id"], "pub_corpse_creek")
        self.assertTrue(om.is_sailable(ap[0], ap[1], 1))

    def test_dtf_launch_stand_and_dm_range_water_candidates(self):
        t = bd.resolve_launch_dock("dtf")
        self.assertEqual(t.method, "dtf_walk")
        self.assertEqual(t.landing, bd.DTF_LAUNCH_STAND)
        om = ocean_nav.OceanMap.load()
        cands = bd.launch_water_candidates(bd.DTF_LAUNCH_STAND, om, dm_pos=(4156, 1425))
        self.assertGreater(len(cands), 0)
        # Top candidates must stay within Outlands' ~8.5-tile player placement range AND Dockmaster's 13-tile radius!
        top_x, top_y = cands[0]
        self.assertLessEqual(max(abs(top_x - bd.DTF_LAUNCH_STAND[0]), abs(top_y - bd.DTF_LAUNCH_STAND[1])), 8)
        self.assertLessEqual(max(abs(top_x - 4156), abs(top_y - 1425)), 13)
        # Coastal water tile (4153, 1414) has land z=-15 + static 0x179C at z=-5 -> must send static graphic!
        um = uomap.UoMap(0)
        td = uomap.tiledata()
        self.assertEqual(bd._water_target_z_and_graphic(um, td, 4153, 1414), (-5, 0x179C))
        # Open ocean tile (4155, 1412) has land z=-5 and no statics -> graphic 0!
        self.assertEqual(bd._water_target_z_and_graphic(um, td, 4155, 1412), (-5, 0))


if __name__ == "__main__":
    unittest.main()
