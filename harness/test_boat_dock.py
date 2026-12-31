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


    def test_unpack_home_shipping_crates_banks_currency_carves_fish_and_runs_dropoff(self):
        now = [500.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        chest = 0x4AE0DD2C
        net_pouch = 0x74D47288
        bank_safe = 0x431E86F5
        crate = 0x78798DAD
        scissors = 0x40000301
        c_chest, c_net, c_crate, c_pack = (
            f"0x{chest:08X}", f"0x{net_pouch:08X}", f"0x{crate:08X}", f"0x{PACK:08X}"
        )
        home = {
            "chest": {"serial": c_chest},
            "fishing": {"special_nets_pouch": c_net},
            "dropoff": {
                "steps": [
                    {"serial": "0x62645C82", "name": "a resource stockpile", "entry": 3006349, "target": "pack"},
                    {"serial": f"0x{bank_safe:08X}", "name": "a bank deposit safe", "entry": 1095566},
                ]
            },
        }

        # Dynamic stateful FakeIO simulating live container opens, lift/drop moves, carving, scissors target
        world = _land_state()["world"]
        world["self"]["weight"] = 180
        world["self"]["max_weight"] = 450
        world["containers"] = []
        world["items"][c_chest] = {"graphic": 0x0E41, "x": 3575, "y": 3250, "z": 23}
        world["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        world["items"][f"0x{scissors:08X}"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": c_pack}
        world["items"]["0x40000302"] = {"graphic": fs.NET_GRAPHIC, "hue": 0, "amount": 1, "container": c_pack}
        crate_items_initial = {
            "0x78721262": {"graphic": fs.NET_GRAPHIC, "hue": 0x0B17, "amount": 1, "container": c_crate},
            "0x787260FB": {"graphic": fs.GOLD_GRAPHIC, "amount": 821, "container": c_crate},
            "0x787260FC": {"graphic": fs.DOUBLOON_GRAPHIC, "amount": 706, "container": c_crate},
            "0x786FC9C2": {"graphic": 0x09CC, "amount": 13, "container": c_crate},      # raw large fish (carvable)
            "0x78710152": {"graphic": 0x1E1E, "amount": 9, "container": c_crate},       # raw fish (carvable)
            "0x786FDCDF": {"graphic": 0x44D1, "amount": 14, "container": c_crate},      # raw crab (stockpile)
            "0x787012A1": {"graphic": 0x44D3, "amount": 11, "container": c_crate},      # raw lobster (stockpile)
            "0x78705555": {"graphic": 0xB881, "amount": 1, "container": c_crate},       # exotic bulletfish (scissors)
        }
        chest_items_initial = {
            c_net: {"graphic": 0x0E79, "container": c_chest},
        }

        class StatefulIO:
            def __init__(self):
                self.sent = []
                self.pending_evs = []
                self.pending_target = False
                self.dropped = []   # (serial, dest_container)
                self.carved = []    # serials dclicked
                self.cut_targets = []  # serials targeted by scissors

            def poll(self):
                evs = list(self.pending_evs)
                self.pending_evs.clear()
                return {"world": world, "movement": {"pos": [3575, 3251, 6]}}, evs

            def send(self, pkt: bytes):
                self.sent.append(pkt)
                op = pkt[0]
                if op == 0x06:
                    ser = int.from_bytes(pkt[1:5], "big")
                    sk = f"0x{ser:08X}"
                    if ser == crate and c_crate not in world["containers"]:
                        world["containers"].append(c_crate)
                        world["items"].update(crate_items_initial)
                    elif ser == chest and c_chest not in world["containers"]:
                        world["containers"].append(c_chest)
                        world["items"].update(chest_items_initial)
                    elif ser == scissors:
                        self.pending_evs.append({"ev": "target", "active": True, "cursor_id": 0x9999, "cursor_type": 0})
                    elif sk in world["items"] and world["items"][sk].get("graphic") in fs.CARVABLE_FISH_GRAPHICS:
                        self.carved.append(ser)
                        world["items"][sk]["graphic"] = fs.RAW_FISH_FILLET_GRAPHIC
                elif op == 0x08:
                    ser = int.from_bytes(pkt[1:5], "big")
                    dest = int.from_bytes(pkt[18:22], "big")
                    self.dropped.append((ser, dest))
                    sk = f"0x{ser:08X}"
                    if dest == bank_safe:
                        world["items"].pop(sk, None)
                    elif sk in world["items"]:
                        world["items"][sk]["container"] = f"0x{dest:08X}"
                elif op == 0x6C:
                    tser = int.from_bytes(pkt[7:11], "big")
                    self.cut_targets.append(tser)
                    sk = f"0x{tser:08X}"
                    if sk in world["items"]:
                        world["items"][sk]["graphic"] = fs.RAW_FISH_FILLET_GRAPHIC

        io = StatefulIO()
        dropoff_calls = []

        def fake_dropoff():
            # Simulate Resource Stockpile sweeping all fillets/crabs/lobsters out of backpack
            swept = [
                k for k, it in list(world["items"].items())
                if it.get("container") == c_pack and it.get("graphic") in fs.RAW_FISH_GRAPHICS
            ]
            for k in swept:
                world["items"].pop(k, None)
            dropoff_calls.append(len(swept))

        res = bd.unpack_home_shipping_crates(
            io, home, cut_exotic=True, dropoff_fn=fake_dropoff, clock=clock, sleep=sleep,
        )
        self.assertEqual(res["nets"], 1)
        self.assertEqual(res["currency_stacks"], 2)
        self.assertEqual(res["crate_items_moved"], 5)
        self.assertEqual(res["carved"], 2)
        self.assertEqual(res["exotic_cut"], 1)
        self.assertEqual(res["batches"], 1)
        # Verify destinations: special net -> chest pouch; gold & doubloons -> Bank Deposit Safe; fish/crab/lobster -> pack
        by_ser = dict(io.dropped)
        self.assertEqual(by_ser[0x78721262], net_pouch)
        self.assertEqual(by_ser[0x787260FB], bank_safe)
        self.assertEqual(by_ser[0x787260FC], bank_safe)
        for s in (0x786FC9C2, 0x78710152, 0x786FDCDF, 0x787012A1, 0x78705555):
            self.assertEqual(by_ser[s], PACK)
        # Both whole raw fish stacks were double-clicked to carve; exotic bulletfish was cut with scissors
        self.assertEqual(set(io.carved), {0x786FC9C2, 0x78710152})
        self.assertEqual(io.cut_targets, [0x78705555])
        # Resource Stockpile swept all 5 seafood stacks (2 carved fillets + 1 exotic fillet + crab + lobster)
        self.assertEqual(dropoff_calls, [5])
        # Crafted leather net stayed untouched in backpack
        self.assertIn("0x40000302", world["items"])

    def test_unpack_home_shipping_crates_splits_batches_when_heavy(self):
        now = [600.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        crate = 0x78798DAE
        c_crate, c_pack = f"0x{crate:08X}", f"0x{PACK:08X}"
        home = {"chest": {"serial": "0x4AE0DD2C"}, "dropoff": {"steps": []}}

        world = _land_state()["world"]
        world["self"]["weight"] = 300
        world["self"]["max_weight"] = 450
        world["containers"] = [c_crate]
        world["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        world["items"]["0x78000001"] = {"graphic": 0x44D1, "amount": 100, "container": c_crate}
        world["items"]["0x78000002"] = {"graphic": 0x44D3, "amount": 100, "container": c_crate}

        class HeavyIO:
            def poll(self):
                return {"world": world, "movement": {"pos": [3575, 3251, 6]}}, []

            def send(self, pkt: bytes):
                if pkt[0] == 0x08:
                    ser = int.from_bytes(pkt[1:5], "big")
                    dest = int.from_bytes(pkt[18:22], "big")
                    world["items"][f"0x{ser:08X}"]["container"] = f"0x{dest:08X}"
                    world["self"]["weight"] += 150

        batches = []

        def fake_dropoff():
            swept = [k for k, it in list(world["items"].items()) if it.get("container") == c_pack and it.get("graphic") in fs.RAW_FISH_GRAPHICS]
            for k in swept:
                world["items"].pop(k, None)
            world["self"]["weight"] = 300
            batches.append(len(swept))

        res = bd.unpack_home_shipping_crates(
            HeavyIO(), home, cut_exotic=False, dropoff_fn=fake_dropoff, clock=clock, sleep=sleep,
        )
        self.assertEqual(res["crate_items_moved"], 2)
        self.assertEqual(res["batches"], 2)
        self.assertEqual(batches, [1, 1])

    def test_eject_from_house_matches_cliloc_and_skips_when_outside(self):
        now = [700.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        # Inside DTF Guild House: popup offers cliloc 1060673 ("Eject") at index 2 -> sends 0xBF 0x15 idx=2 and teleports to (4140, 1453)
        st_in = _land_state()
        st_in["world"]["self"].update(x=4134, y=1429)
        st_out = _land_state()
        st_out["world"]["self"].update(x=4140, y=1453)
        popup_in = {
            "ev": "popup",
            "serial": f"0x{ME:08X}",
            "entries": [
                {"index": 0, "cliloc": 3006123, "flags": 0},
                {"index": 1, "cliloc": 3006145, "flags": 0},
                {"index": 2, "cliloc": bd.CLILOC_EJECT, "flags": 0},
                {"index": 3, "cliloc": 1095564, "flags": 0},
            ],
        }
        io_in = FakeIO([
            (st_in, []),
            (st_in, [popup_in]),
            (st_out, []),
        ])
        res_in = bd.eject_from_house(io_in, clock=clock, sleep=sleep)
        self.assertTrue(res_in["ejected"])
        self.assertEqual(res_in["from"], (4134, 1429))
        self.assertEqual(res_in["to"], (4140, 1453))
        # Sent 0xBF sub 0x13 (request popup) then 0xBF sub 0x15 with index 2
        self.assertEqual(len(io_in.sent), 2)
        self.assertEqual(int.from_bytes(io_in.sent[0][3:5], "big"), 0x13)
        self.assertEqual(int.from_bytes(io_in.sent[1][3:5], "big"), 0x15)
        self.assertEqual(int.from_bytes(io_in.sent[1][9:11], "big"), 2)

        # Outside a house: cliloc 1060673 absent (index 2 is Mastery Chain) -> MUST NOT send 0xBF 0x15!
        popup_out = {
            "ev": "popup",
            "serial": f"0x{ME:08X}",
            "entries": [
                {"index": 0, "cliloc": 3006123, "flags": 0},
                {"index": 1, "cliloc": 3006145, "flags": 0},
                {"index": 2, "cliloc": 1095564, "flags": 0},
            ],
        }
        io_out = FakeIO([
            (st_out, []),
            (st_out, [popup_out]),
        ])
        res_out = bd.eject_from_house(io_out, clock=clock, sleep=sleep)
        self.assertFalse(res_out["ejected"])
        self.assertEqual(res_out["reason"], "not_in_house")
        self.assertEqual(len(io_out.sent), 1)

    def test_pick_town_dock_and_friendly_nearby(self):
        class _FakeOceanMap:
            def approach_point(self, pt, **_kw):
                return (int(pt[0]), int(pt[1]) + 2)

        # Corpse Creek is lawless and must be skipped
        self.assertIsNone(bd.pick_town_dock("Corpse Creek", (900, 700), _FakeOceanMap()))
        # Prevalia has multiple docks; returns closest non-lawless one
        res = bd.pick_town_dock("Prevalia", (1640, 1730), _FakeOceanMap())
        self.assertIsNotNone(res)
        dm, ap = res
        self.assertIn("prevalia", dm["name"].lower())
        self.assertEqual(ap, (dm["x"], dm["y"] + 2))

        # Friendly dockmaster nearby requires both NPC mobile in view and non-lawless dock within max_dist
        w = {
            "mobiles": {
                "0x00001234": {"x": dm["x"], "y": dm["y"], "notoriety": 7, "name": "Harrin the dockmaster"},
            },
        }
        near = bd.is_friendly_dockmaster_nearby(w, (dm["x"], dm["y"] + 5), max_dist=14.0)
        self.assertIsNotNone(near)
        self.assertEqual(near["id"], dm["id"])

        # Corpse Creek dockmaster in view must NOT trigger friendly dockmaster nearby
        cc_w = {
            "mobiles": {
                "0x00001235": {"x": 850, "y": 650, "notoriety": 7, "name": "Salty the dockmaster"},
            },
        }
        self.assertIsNone(bd.is_friendly_dockmaster_nearby(cc_w, (850, 655), max_dist=14.0))

        # pick_nearest_dock avoids a dock camped by a recently spotted player ship
        docks = [
            {"id": "pub_terran", "name": "Terran", "x": 678, "y": 1558, "kind": "public", "facet": 0},
            {"id": "pub_andaria", "name": "Andaria South", "x": 1000, "y": 1558, "kind": "public", "facet": 0},
        ]
        pick_clear = bd.pick_nearest_dock((600, 1558), _FakeOceanMap(), dock_list=docks)
        self.assertEqual(pick_clear[0]["id"], "pub_terran")
        pick_avoid = bd.pick_nearest_dock(
            (600, 1558), _FakeOceanMap(), dock_list=docks, avoid_points=[(660, 1550)],
        )
        self.assertEqual(pick_avoid[0]["id"], "pub_andaria")

if __name__ == "__main__":
    unittest.main()
