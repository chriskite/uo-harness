"""Offline unit tests for harness/fishing_spot.py and harness/fishing_combat.py (Phase F2)."""
import copy
import json
import os
import statistics
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
from humanize import Human  # noqa: E402

with open(os.path.join(HERE, "testdata", "ship_gumps.json"), encoding="utf-8") as _f:
    SHIP_GUMPS = json.load(_f)


def _ship_gump(name: str) -> dict:
    """A captured ship gump (testdata/ship_gumps.json) as the state port gives it: open."""
    g = copy.deepcopy(SHIP_GUMPS[name])
    return {"serial": g["serial"], "gump_id": g["gump_id"], "open": True, "layout": g["layout"], "lines": g["lines"]}


def _status_gump(hull: str = "2553/3290") -> dict:
    """The captured Status hotbar (hull 2553/3290, 78%) with the hull gauge reading `hull`."""
    g = _ship_gump("status_hull_78")
    g["lines"][2] = hull
    return g


ME = 0x00104A60
PACK = 0x445E9F92
HOLD = 0x753A1A19
LOOT_BAG = 0x753A1A99
SHIP = 0x753A1A16


def _base_world() -> dict:
    return {
        "self": {
            "serial": f"0x{ME:08X}",
            "name": "Logan Wolf",
            "x": 4172,
            "y": 1278,
            "z": -2,
            "map": 0,
            "hits": 100,
            "hits_max": 100,
            "stam": 100,
            "stam_max": 100,
            "mana": 100,
            "mana_max": 100,
            "poisoned": False,
            "dead": False,
            "warmode": False,
            "skills": {str(fc.CHIVALRY_SKILL_ID): {"value": 1200}},
        },
        "mobiles": {},
        "items": {
            f"0x{PACK:08X}": {"graphic": 0x0E75, "container": f"0x{ME:08X}", "layer": 0x15},
            f"0x{HOLD:08X}": {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": 4174, "y": 1278, "z": -5, "name": "[12/125 items]"},
        },
        "labels": {},
        "gumps": [],
        "buffs": {f"0x{ME:08X}": {}},
        "boats": {
            f"0x{SHIP:08X}": {
                "facing": 0, "moving": 0, "speed": 16, "x": 4172, "y": 1278, "z": -5,
                "passengers": [f"0x{ME:08X}", f"0x{HOLD:08X}", "0x0085A2ED"],
            }
        },
    }


def _spyglass_gump() -> dict:
    lines = [
        "Spyglass",
        "Continuous Search: On",
        "Player Ships: 82   Other: 164",
        "A Fishing Spot",
        "48 Tiles Northeast",
        "a large raider ship",
        "53 Tiles Northeast",
        "a galleon",
        "90 Tiles Southwest",
        "A Fishing Spot",
        "110 Tiles North",
    ]
    layout = (
        "{ tilepic 33 51 5365 }"
        "{ tilepic 40 100 28837 }{ croppedtext 110 100 150 20 2603 3 }{ text 110 118 2036 4 }{ button 300 105 4005 4007 1 0 100 }{ tilepic 340 105 5357 }"
        "{ tilepichue 40 150 5363 2102 }{ croppedtext 110 150 150 20 2102 5 }{ text 110 168 2036 6 }{ button 300 155 4005 4007 1 0 101 }"
        "{ tilepichue 40 200 5363 1256 }{ croppedtext 110 200 150 20 1256 7 }{ text 110 218 2036 8 }{ button 300 205 4005 4007 1 0 102 }"
        "{ tilepic 40 250 28837 }{ croppedtext 110 250 150 20 2603 9 }{ text 110 268 2036 10 }{ button 300 255 4005 4007 1 0 103 }"
    )
    return {"serial": "0x08001234", "gump_id": fs.GUMP_SPYGLASS, "open": True, "layout": layout, "lines": lines}


class TestFishingSpot(unittest.TestCase):
    def test_spyglass_parse_hazards_and_spot_selection(self):
        spy = fs.parse_spyglass_gump(_spyglass_gump())
        self.assertTrue(spy.continuous)
        self.assertEqual((spy.player_radius, spy.other_radius), (82, 164))
        self.assertEqual([r.kind for r in spy.rows], ["fishing_spot", "npc_ship", "player_unknown", "fishing_spot"])

        hazards, threats = fs.spyglass_hazards(spy, (1000, 1000))
        self.assertEqual(len(hazards), 2)
        self.assertEqual(len(threats), 1)

        # Spot 0 (48t NE) sits right on top of the NPC raider ship (53t NE -> +60 penalty = 108 vs 110):
        # If spot 0 is in recent_spots, pick_fishing_spot chooses spot 3 (110t North, clear of SW player ship).
        spot0_est = spy.rows[0].est_pos((1000, 1000))
        picked = fs.pick_fishing_spot(spy, (1000, 1000), recent_spots=[spot0_est], ship_hazards=hazards)
        self.assertIsNotNone(picked)
        self.assertEqual(picked.track_button, 103)

    def test_find_spot_target_handles_rowboat_0x6bf5_and_unseen_spot_pos_fallback(self):
        # 1. Verified 0x6BF5 rowboat variant (124 clicks in live captures, skipped before fix)
        w1 = {
            "items": {"0x77CA5925": {"graphic": 0x6BF5, "x": 4678, "y": 772, "z": -5}},
            "boats": {},
        }
        hit1 = fs.find_spot_target(w1, (4670, 770))
        self.assertIsNotNone(hit1)
        self.assertEqual(hit1[0], 0x77CA5925)

        # 2. Unseen prop graphic right on tracked spot_pos -> found via fallback, skipping ship parts & corpses!
        w2 = {
            "items": {
                "0x78000001": {"graphic": 0x3EAE, "x": 4677, "y": 773, "z": -5},   # ship passenger -> skip
                "0x78000002": {"graphic": 0x2006, "x": 4677, "y": 773, "z": -5},   # corpse -> skip
                "0x78000003": {"graphic": 0xABCD, "x": 4677, "y": 773, "z": -5},   # unseen spot prop!
            },
            "boats": {"0x7893C772": {"passengers": ["0x78000001"]}},
        }
        self.assertIsNone(fs.find_spot_target(w2, (4670, 770)))
        hit2 = fs.find_spot_target(w2, (4670, 770), spot_pos=(4677, 773))
        self.assertIsNotNone(hit2)
        self.assertEqual(hit2[0], 0x78000003)

    def test_spot_fisher_cadence_backoff_and_exhaustion(self):
        w = _base_world()
        w["items"]["0x74D5E7E6"] = {"graphic": 0x683E, "x": 4172, "y": 1271, "z": -5}
        fisher = fs.SpotFisher(cadence_s=3.75, human=Human("off"))

        self.assertEqual(fisher.next_throw(w, (4172, 1278), 100.0), 0x74D5E7E6)
        self.assertIsNone(fisher.next_throw(w, (4172, 1278), 102.0))  # within cadence
        # Busy backoff
        fisher.observe([{"ev": "speech_heard", "text": "Someone is currently fishing that spot"}], 103.5)
        self.assertIsNone(fisher.next_throw(w, (4172, 1278), 103.9))
        self.assertEqual(fisher.next_throw(w, (4172, 1278), 104.2), 0x74D5E7E6)
        # Need closer & monster emerge & net break & fished out
        st = fisher.observe([
            {"ev": "speech_heard", "text": "Something emerges from the water!"},
            {"ev": "speech_heard", "text": "Your fishing net has broken."},
            {"ev": "speech_heard", "text": "You have completely fished out that location."},
        ], 108.0)
        self.assertTrue(st.monster_emerged and st.net_broke and st.fished_out)
        self.assertIsNone(fisher.next_throw(w, (4172, 1278), 120.0))

    def test_nets_corpse_loot_exotic_fish_and_hold_dump(self):
        w = _base_world()
        pk = f"0x{PACK:08X}"
        hk = f"0x{HOLD:08X}"
        # Kit items in pack (must NOT be dumped)
        w["items"]["0x40000001"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 0, "name": "exceptional leather fishing net"}
        w["items"]["0x40000002"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": pk, "hue": 2425, "name": "agapite spyglass"}
        w["items"]["0x40000003"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": pk, "name": "scissors"}
        w["items"]["0x40000004"] = {"graphic": fs.TRIDENT_GRAPHIC, "container": pk, "name": "harvest aspect trident"}
        # Loot items in pack (MUST be dumped)
        w["items"]["0x40000010"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 1152, "amount": 3, "name": "special fishing net"}
        w["items"]["0x40000011"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": pk, "amount": 750, "name": "doubloons"}
        w["items"]["0x40000012"] = {"graphic": fs.GOLD_GRAPHIC, "container": pk, "amount": 1200, "name": "gold coin"}
        w["items"]["0x40000013"] = {"graphic": 28837, "container": pk, "name": "Thornback Ray"}
        w["items"]["0x40000014"] = {"graphic": 0x13EF, "container": pk, "name": "unidentified chainmail"}
        # Existing special nets in Hold (5 + 3 in pack = 8 total -> triggers bank!)
        w["items"]["0x40000020"] = {"graphic": fs.NET_GRAPHIC, "container": hk, "hue": 2207, "amount": 5, "name": "special fishing net"}

        self.assertEqual(fs.count_leather_nets(w, ME), 1)
        self.assertEqual(fs.count_special_nets(w, ME, HOLD), 8)
        self.assertEqual(fs.hold_item_count(w, HOLD), (12, 125))
        self.assertEqual(fs.find_scissors(w, ME), 0x40000003)
        self.assertEqual(fs.find_exotic_fish(w, ME), [0x40000013])

        dump = fs.plan_hold_dump(w, ME, HOLD, loot_bag_serial=LOOT_BAG)
        dumped_serials = [s for s, _, _ in dump]
        # Special net first, then doubloons, then gold; unidentified routed to LOOT_BAG; kit untouched
        self.assertEqual(dumped_serials[:3], [0x40000010, 0x40000011, 0x40000012])
        self.assertIn((0x40000014, 1, LOOT_BAG), dump)
        for kit_ser in (0x40000001, 0x40000002, 0x40000003, 0x40000004):
            self.assertNotIn(kit_ser, dumped_serials)

        # Corpse loot order: 0x0DCA Special Net -> 0x0F33 Doubloons -> 0x0EED Gold -> other
        corpse = 0x753F11AA
        w["items"][f"0x{corpse:08X}"] = {"graphic": 0x2006, "x": 4170, "y": 1277, "z": -4}
        w["items"]["0x753F11B1"] = {"graphic": 0x0F13, "container": f"0x{corpse:08X}", "amount": 1}
        w["items"]["0x753F11B2"] = {"graphic": fs.GOLD_GRAPHIC, "container": f"0x{corpse:08X}", "amount": 400}
        w["items"]["0x753F11B3"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": f"0x{corpse:08X}", "amount": 300}
        w["items"]["0x753F11B4"] = {"graphic": fs.NET_GRAPHIC, "container": f"0x{corpse:08X}", "amount": 1, "hue": 2400}
        self.assertEqual(fs.find_sea_corpses(w, (4172, 1278)), [corpse])
        self.assertEqual(
            [s for s, _ in fs.plan_corpse_loot(w, corpse)],
            [0x753F11B4, 0x753F11B3, 0x753F11B2, 0x753F11B1],
        )

    def test_castaway_detection(self):
        w = _base_world()
        w["mobiles"]["0x008128D3"] = {"name": "Kelsey the castaway", "x": 4172, "y": 1276, "z": -2, "notoriety": 7}
        w["labels"]["0x008128D3"] = "Kelsey the castaway (Corpse Creek)"
        w["boats"][f"0x{SHIP:08X}"]["passengers"].append("0x008128D3")
        ca = fs.find_castaway(w, (4172, 1278), own_ship_serial=SHIP)
        self.assertIsNotNone(ca)
        self.assertTrue(ca.aboard)
        self.assertEqual(ca.town, "Corpse Creek")


class TestFishingCombat(unittest.TestCase):
    def test_termite_first_targeting_never_hits_players_crew_or_castaways(self):
        w = _base_world()
        # Own crew (notoriety 2), Castaway (7), PK player (flag 0x20, notoriety 6), sea serpent, termite
        w["mobiles"]["0x0085A2ED"] = {"name": "Yenene", "x": 4172, "y": 1277, "notoriety": 2, "flags": 0}
        w["mobiles"]["0x008128D3"] = {"name": "Kelsey the castaway", "x": 4173, "y": 1278, "notoriety": 7, "flags": 0}
        w["mobiles"]["0x00999999"] = {"name": "Blackbeard", "x": 4174, "y": 1278, "notoriety": 6, "flags": 0x20}
        w["mobiles"]["0x0085ABBD"] = {"name": "sea serpent", "x": 4170, "y": 1278, "graphic": 150, "notoriety": 3, "flags": 0x40}
        w["mobiles"]["0x0085B2C8"] = {"name": "a termite", "x": 4175, "y": 1278, "graphic": 738, "notoriety": 3, "flags": 0x40}

        # Termite wins over closer sea serpent!
        t1 = fc.pick_sea_target(w, ME, own_ship_serial=SHIP)
        self.assertIsNotNone(t1)
        self.assertEqual(t1[0], 0x0085B2C8)
        # Engaging off-warmode emits 0x72 war_mode + 0x34 status + 0x05 attack
        pkts = fc.attack_sequence(w, t1[0])
        self.assertEqual([p[0] for p in pkts], [0x72, 0x34, 0x05])

        # Once termite dead -> sea serpent next; players/crew/castaway ignored
        del w["mobiles"]["0x0085B2C8"]
        t2 = fc.pick_sea_target(w, ME, own_ship_serial=SHIP)
        self.assertEqual(t2[0], 0x0085ABBD)

        del w["mobiles"]["0x0085ABBD"]
        w["mobiles"]["0x008C2B73"] = {"name": "a mongbat", "x": 4180, "y": 1278, "z": 0, "graphic": 0x0027, "notoriety": 3, "flags": 0x00}
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))

    def test_sustain_priority_weapon_equip_and_ship_repair(self):
        w = _base_world()
        pk = f"0x{PACK:08X}"
        w["items"]["0x41000001"] = {"graphic": healing.CURE_POTION_GRAPHIC, "container": pk, "amount": 10}
        w["items"]["0x41000002"] = {"graphic": healing.HEAL_POTION_GRAPHIC, "container": pk, "amount": 10}
        w["items"]["0x41000003"] = {"graphic": fc.BANDAGE_GRAPHIC, "container": pk, "amount": 50}
        w["items"]["0x41000004"] = {"graphic": fc.TRIDENT_GRAPHIC, "container": pk, "amount": 1}
        w["items"]["0x41000005"] = {"graphic": healing.REFRESH_POTION_GRAPHIC, "container": pk, "amount": 10}
        w["items"]["0x41000006"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": pk, "amount": 2}

        sus = fc.BoaterSustain()
        # 1. Poisoned + hurt -> Cure first
        w["self"]["poisoned"] = True
        w["self"]["hits"] = 40
        a1 = sus.step(w, ME, 10.0)
        self.assertEqual(a1.kind, "cure")

        # 2. Cured, missing 60 HP -> Heal potion first
        w["self"]["poisoned"] = False
        a2 = sus.step(w, ME, 11.0)
        self.assertEqual(a2.kind, "heal_pot")

        # 3. Heal potion on 10s CD, still missing 60 HP -> [Holylight
        a3 = sus.step(w, ME, 12.0)
        self.assertEqual(a3.kind, "holy_light")
        sus.observe([{"ev": "speech_heard", "text": "Holy symbols remaining: 8/12"}], 12.2)

        # 4. Holy Light now on 31s CD -> Bandage self
        a4 = sus.step(w, ME, 13.0)
        self.assertEqual(a4.kind, "bandage")
        self.assertTrue(a4.needs_self_target)

        # 5. Full HP, empty hands -> equips Trident (or Harpoon if present)
        w["self"]["hits"] = 100
        a5 = sus.step(w, ME, 14.0)
        self.assertEqual(a5.kind, "equip_weapon")
        w["items"]["0x41000004"]["container"] = f"0x{ME:08X}"
        w["items"]["0x41000004"]["layer"] = 0x02

        # 6. Stamina missing 10 -> Refresh potion
        w["self"]["stam"] = 90
        a6 = sus.step(w, ME, 15.0)
        self.assertEqual(a6.kind, "refresh")

        # 7. Ship repair as captured 20261230_181501 12:01:20-:39: Hull 2553/3290 (78%), repair Ready -> opens the
        #    Repair Kit, then presses button 2 (Hull) with the bytes the user's client sent for that gump
        w["gumps"] = [_status_gump(), _ship_gump("abilities_empty_repair_ready")]
        status = fc.parse_ship_status(w)
        self.assertAlmostEqual(status.hull_pct, 100.0 * 2553 / 3290)
        self.assertEqual((status.sails_pct, status.guns_pct), (100.0, 100.0))
        self.assertEqual((status.repair_ready, status.repair_status), (True, "Ready"))
        rep1 = fc.plan_ship_repair(w, ME)
        self.assertEqual(rep1, ("open_repair_kit_hull", bytes.fromhex("0641000006")))
        w["gumps"].append(_ship_gump("kit_ready"))
        rep2 = fc.plan_ship_repair(w, ME)
        self.assertEqual(rep2, ("repair_hull", bytes.fromhex("b10017081980334bcb6173000000020000000000000000")))

        # 8. Emergency retreat when Hull < 45% and the repair is on cooldown ('2m 26s' under button 13)
        w["gumps"] = [_status_gump("1300/3290"), _ship_gump("abilities_empty_repair_cooldown")]
        self.assertEqual(fc.parse_ship_status(w).repair_status, "2m 26s")
        self.assertTrue(fc.emergency_hull_retreat(w, ME))
        self.assertIsNone(fc.plan_ship_repair(w, ME))
        # ...and none while the repair is Ready and a kit is in the pack
        w["gumps"][1] = _ship_gump("abilities_empty_repair_ready")
        self.assertFalse(fc.emergency_hull_retreat(w, ME))

    def test_ignores_npc_ship_crew_and_activates_mariners_fortune(self):
        w = _base_world()
        # Real live Norse ship crew from 20261230_235127: humanoid graphics 0x0190/0x0191, notoriety 3
        w["mobiles"]["0x00872860"] = {"name": "a norse captain", "graphic": 0x0190, "notoriety": 3, "x": 3264, "y": 2621, "z": -2}
        w["mobiles"]["0x00872861"] = {"name": "a norse crewman", "graphic": 0x0191, "notoriety": 3, "x": 3265, "y": 2621, "z": -2}
        w["self"]["x"], w["self"]["y"] = 3274, 2614
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))

        # The whole Ship Abilities Hotbar (0x69C42589) as captured, Mariner's Fortune in slot 3 (button 7)
        w["gumps"] = [_ship_gump("abilities_fortune_ready_repair_ready")]
        hit = fc.find_ready_ship_ability(w, "mariner's fortune")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1], 7)

        # On cooldown -> None
        w["gumps"] = [_ship_gump("abilities_fortune_cooldown_repair_cooldown")]
        self.assertIsNone(fc.find_ready_ship_ability(w, "mariner's fortune"))

        # Spyglass spot camped by NPC ship (13t West spot + 14t SW Norse ship -> ~11t apart) is skipped!
        spot = fs.SpyglassRow(0, "fishing_spot", "a fishing spot", 13, "West", fs.SPYGLASS_SPOT_ICON, 2102, 100, 200)
        norse = fs.SpyglassRow(1, "npc_ship", "a medium norse ship", 14, "Southwest", fs.SPYGLASS_SHIP_ICON, 2102, 101, 201)
        spy = fs.SpyglassParsed(serial=1, continuous=True, player_radius=82, other_radius=164, rows=[spot, norse])
        hazards, _ = fs.spyglass_hazards(spy, (3278, 2614))
        self.assertIsNone(fs.pick_fishing_spot(spy, (3278, 2614), ship_hazards=hazards))

        # Floating basket (0x70C1) at z=-1 is clickable, and West-facing Ship's Hold (0x3E93) is found!
        w["items"]["0x72B1D9F1"] = {"graphic": 0x70C1, "x": 2973, "y": 2502, "z": -1, "container": None}
        w["items"]["0x763212E7"] = {"graphic": 0x3E93, "x": 2975, "y": 2500, "z": -5, "container": None, "name": "ship's hold"}
        hit_spot = fs.find_spot_target(w, (2981, 2500))
        self.assertIsNotNone(hit_spot)
        self.assertEqual(hit_spot[0], 0x72B1D9F1)
        self.assertEqual(fs.find_hold(w, None, (2981, 2500)), 0x763212E7)

        # plan_hold_dump uses an explicit allowlist: NEVER dumps adventurer's satchel, broadsword, or empty bottles!
        pk = f"0x{PACK:08X}"
        w["items"]["0x4C6E0214"] = {"graphic": 0x5EB6, "container": pk, "name": "adventurer's satchel"}
        w["items"]["0x75CC41C5"] = {"graphic": 0x0F5E, "container": pk}   # broadsword
        w["items"]["0x764182C9"] = {"graphic": 0x0F0E, "container": pk, "amount": 9}  # empty bottles
        w["items"]["0x76447486"] = {"graphic": 0x0F33, "container": pk, "amount": 640}  # doubloons
        w["items"]["0x76447487"] = {"graphic": 0x0DCA, "hue": 2814, "container": pk, "amount": 1,
                                    "name": "special fishing net"}
        w["items"]["0x76447488"] = {"graphic": 0x11202, "hue": 2219, "container": pk, "amount": 1}  # a fishing map
        dump_sers = {m[0] for m in fs.plan_hold_dump(w, ME, 0x763212E7)}
        self.assertEqual(dump_sers, {0x76447486, 0x76447487, 0x76447488})

    def test_hotbar_repair_status_comes_from_the_repair_control_not_an_ability(self):
        """F-01: the hotbar's lines are interned in layout order, the ability's status ahead of the repair's."""
        w = _base_world()
        w["items"]["0x41000006"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 2}

        # Mariner's Fortune just used ('3m 42s'), Ship Repair Ready (20261230_205751)
        w["gumps"] = [_status_gump(), _ship_gump("abilities_fortune_cooldown_repair_ready")]
        status = fc.parse_ship_status(w)
        self.assertEqual((status.repair_ready, status.repair_status), (True, "Ready"))
        self.assertIsNone(fc.find_ready_ship_ability(w, "mariner's fortune"))
        self.assertEqual(fc.plan_ship_repair(w, ME)[0], "open_repair_kit_hull")
        w["gumps"][0] = _status_gump("1300/3290")
        self.assertFalse(fc.emergency_hull_retreat(w, ME))   # the hull can be repaired right now: no dock run

        # The reverse: Mariner's Fortune Ready, Ship Repair on cooldown ('2m 9s', 20261230_233551)
        w["gumps"] = [_status_gump(), _ship_gump("abilities_fortune_ready_repair_cooldown")]
        status = fc.parse_ship_status(w)
        self.assertEqual((status.repair_ready, status.repair_status), (False, "2m 9s"))
        hit = fc.find_ready_ship_ability(w, "mariner's fortune")
        self.assertEqual(hit[1], 7)
        self.assertIsNone(fc.plan_ship_repair(w, ME))        # no kit opened into its cooldown
        w["gumps"][0] = _status_gump("1300/3290")
        self.assertTrue(fc.emergency_hull_retreat(w, ME))    # below the floor and no repair to be had: dock

        # Both Ready share one interned 'Ready' line; both on cooldown read their own times
        w["gumps"] = [_ship_gump("abilities_fortune_ready_repair_ready")]
        self.assertTrue(fc.parse_ship_status(w).repair_ready)
        self.assertEqual(fc.find_ready_ship_ability(w)[1], 7)
        w["gumps"] = [_ship_gump("abilities_fortune_cooldown_repair_cooldown")]
        self.assertEqual(fc.parse_ship_status(w).repair_status, "2m 9s")
        self.assertIsNone(fc.find_ready_ship_ability(w))

        # An ability in slot 4, level with the repair's status: the captured slot 3 moved one slot (43 px) down
        g = _ship_gump("abilities_fortune_cooldown_repair_ready")
        slot3 = "{ button 32 232 9721 9724 1 0 7 }{ text 70 226 2404 1 18 0 1 0 0 0 }{ text 70 245 2404 2 18 0 1 0 0 0 }"
        slot4 = "{ text 70 279 2404 0 18 0 1 0 0 0 }{ tilepichue 26 267 39897 2117 }"
        self.assertIn(slot3 + slot4, g["layout"])
        g["layout"] = g["layout"].replace(slot3 + slot4, (
            "{ text 70 236 2404 0 18 0 1 0 0 0 }{ tilepichue 26 224 39897 2117 }"
            "{ button 32 275 9721 9724 1 0 8 }{ text 70 269 2404 1 18 0 1 0 0 0 }{ text 70 288 2404 2 18 0 1 0 0 0 }"))
        w["gumps"] = [g]
        self.assertIsNone(fc.find_ready_ship_ability(w, "mariner's fortune"))   # '3m 42s', not the repair's Ready
        self.assertTrue(fc.parse_ship_status(w).repair_ready)

    def test_repair_kit_gump_on_cooldown_is_closed_and_the_repair_retried(self):
        """F-01: the server never refreshes or closes the kit gump; left open it used to end repairs for good."""
        w = _base_world()
        w["items"]["0x41000006"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 2}
        # In combat ('Repair Cooldown 17s', 'Fray Remaining 33s', 20261230_181501 12:23:29): closed with button 0,
        # the bytes of the client's own close of that gump
        w["gumps"] = [_status_gump(), _ship_gump("abilities_empty_repair_ready"), _ship_gump("kit_cooldown")]
        clock = fc.RepairClock()
        rep = fc.plan_ship_repair(w, ME, clock=clock, now=1000.0)
        self.assertEqual(rep, ("close_repair_kit", bytes.fromhex("b10017081d8dfd4bcb6173000000000000000000000000")))
        self.assertEqual((clock.retry_t, clock.working), (1017.0, False))
        w["gumps"][2]["open"] = False                         # our reply closed it (world model: C2S 0xB1)
        self.assertIsNone(fc.plan_ship_repair(w, ME, clock=clock, now=1005.0))
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=1017.5)[0], "open_repair_kit_hull")

        # A repair at work ('Repairs Underway', the hotbar still Ready): closed, the kit left alone until the
        # repair has landed and the hotbar has had a refresh to say what follows
        w["gumps"] = [_status_gump(), _ship_gump("abilities_empty_repair_ready"), _ship_gump("kit_underway")]
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=2000.0)[0], "close_repair_kit")
        self.assertEqual((clock.retry_t, clock.working), (2000.0 + fc.REPAIR_HOLD_S, True))

        # Pressing a repair starts its work: no kit before it lands, though the hull still reads 78%
        w["gumps"][2] = _ship_gump("kit_ready")
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=4000.0)[0], "repair_hull")
        w["gumps"][2]["open"] = False
        self.assertIsNone(fc.plan_ship_repair(w, ME, clock=clock, now=4002.0))
        self.assertIsNone(fc.plan_ship_repair(w, ME, clock=clock, now=4012.0))   # landed at ~4011: hotbar not yet heard
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=4000.5 + fc.REPAIR_HOLD_S)[0],
                         "open_repair_kit_hull")

        # Without a clock (the call as it was): still closed, and the hotbar's own cooldown holds the next kit back
        w["gumps"] = [_status_gump(), _ship_gump("abilities_empty_repair_cooldown"), _ship_gump("kit_cooldown")]
        self.assertEqual(fc.plan_ship_repair(w, ME)[0], "close_repair_kit")
        w["gumps"][2]["open"] = False
        self.assertIsNone(fc.plan_ship_repair(w, ME))

    def test_cooldown_ends_with_the_fray_and_a_held_repair_is_no_repair(self):
        """V-1: the server drops what is left of the Repair Cooldown when the fray ends, and while the clock holds
        the kit back for a cooldown the hull can't be repaired, whatever the hotbar still reads."""
        w = _base_world()
        w["items"]["0x41000006"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 2}
        hull_40 = _status_gump("1316/3290")

        # 20261230_233551 12:25:22: 'Repair Cooldown 1m 7s', 'Fray Remaining 39s' -> the fray's 39 s, not 67
        self.assertEqual(fc._kit_times(_ship_gump("kit_cooldown_1m7s")), (67.0, 39.0))
        clock = fc.RepairClock()
        w["gumps"] = [hull_40, _ship_gump("abilities_empty_repair_ready"), _ship_gump("kit_cooldown_1m7s")]
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=3000.0)[0], "close_repair_kit")
        self.assertEqual((clock.retry_t, clock.working), (3039.0, False))
        w["gumps"][2]["open"] = False

        # Held for the cooldown: the hotbar hasn't refreshed and reads Ready, a kit is in the pack, the hull is
        # under the floor -> no repair to be had, so the dock; without the clock the hotbar's Ready hides it
        self.assertIsNone(fc.plan_ship_repair(w, ME, clock=clock, now=3020.0))
        self.assertTrue(fc.emergency_hull_retreat(w, ME, clock=clock, now=3020.0))
        self.assertFalse(fc.emergency_hull_retreat(w, ME))
        # The fray over: the kit again, and no dock run
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=3039.5)[0], "open_repair_kit_hull")
        self.assertFalse(fc.emergency_hull_retreat(w, ME, clock=clock, now=3039.5))

        # The same gump's two times equal ('30s' is one interned line): each is still read under its own label
        g = _ship_gump("kit_cooldown")
        self.assertEqual(g["lines"][10:], ["Repair Cooldown", "17s", "Fray Remaining", "33s"])
        self.assertIn("{ text 299 313 2655 13 ", g["layout"])
        g["layout"] = g["layout"].replace("{ text 299 313 2655 13 ", "{ text 299 313 2655 11 ")
        g["lines"][11:] = ["30s", "Fray Remaining"]
        self.assertEqual(fc._kit_times(g), (30.0, 30.0))
        # In the fray the cooldown is the shorter one (17 s against 33 s): the cooldown's
        self.assertEqual(fc._kit_wait(_ship_gump("kit_cooldown")), (17.0, False))

        # Held for a repair at work: its hit points are coming, no dock run for them...
        w["gumps"] = [hull_40, _ship_gump("abilities_empty_repair_ready"), _ship_gump("kit_ready")]
        self.assertEqual(fc.plan_ship_repair(w, ME, clock=clock, now=5000.0)[0], "repair_hull")
        w["gumps"][2]["open"] = False
        self.assertFalse(fc.emergency_hull_retreat(w, ME, clock=clock, now=5005.0))
        # ...until the hotbar shows the cooldown that followed it with the hull still under the floor
        w["gumps"][1] = _ship_gump("abilities_empty_repair_cooldown")
        self.assertTrue(fc.emergency_hull_retreat(w, ME, clock=clock, now=5013.0))

    def test_crew_of_a_ship_that_has_not_moved_is_known_by_its_deck(self):
        """V-5: a ship that has sent no 0xF6 has no passenger list, only its multi among the items."""
        w = _base_world()
        # Our ship's multi one tile south of Logan: he stands on its deck at (0, -1); its own tile is the mast's
        w["items"][f"0x{SHIP:08X}"] = {"graphic": 0x10, "data_type": 2, "x": 4172, "y": 1279, "z": -5}
        w["boats"][f"0x{SHIP:08X}"]["y"] = 1279
        w["items"]["0x7A00C002"] = {"graphic": 0x18, "data_type": 2, "x": 4184, "y": 1278, "z": -5}   # NPC ship
        crew = {"name": "a bloody hornbeast", "graphic": 0x0188, "notoriety": 3, "flags": 0,
                "x": 4183, "y": 1275, "z": -2}
        w["mobiles"]["0x00A00010"] = crew
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))
        self.assertIsNone(fc.pick_sea_target(w, ME))
        # In the water beside that hull, or swimming under it, it is a sea monster like any other
        crew["x"] = 4179
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x00A00010)
        crew.update(x=4183, z=-5)
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x00A00010)
        crew["z"] = -2

        # A boarder on OUR deck, not yet in our passenger list (the ship stands still): fought, however our ship
        # is known: by its serial, by carrying us, or only by its hull under our feet
        w["mobiles"]["0x00A00011"] = {"name": "a termite", "graphic": 0x02E2, "notoriety": 3, "flags": 0,
                                      "x": 4173, "y": 1281, "z": -2}
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x00A00011)
        self.assertEqual(fc.pick_sea_target(w, ME)[0], 0x00A00011)
        del w["boats"][f"0x{SHIP:08X}"]
        self.assertEqual(fc.pick_sea_target(w, ME)[0], 0x00A00011)

    def test_never_targets_what_rides_another_ship(self):
        """F-13: NPC ship crews are monster-bodied too (bodies, names and z as captured 20261230_233551)."""
        w = _base_world()
        npc_ship = "0x7A00C001"
        w["boats"][npc_ship] = {"facing": 2, "moving": 2, "speed": 16, "x": 4180, "y": 1284, "z": -5,
                                "passengers": ["0x00A00001", "0x00A00002"]}
        w["mobiles"]["0x00A00001"] = {"name": "a jackal spirit", "graphic": 0x0187, "notoriety": 3, "flags": 0,
                                      "x": 4178, "y": 1283, "z": -2}
        w["mobiles"]["0x00A00002"] = {"name": "a blood daemon", "graphic": 0x0009, "notoriety": 3, "flags": 0,
                                      "x": 4179, "y": 1284, "z": -2}
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))
        self.assertIsNone(fc.pick_sea_target(w, ME))          # our ship found by who it carries

        # A crewman whose ship hasn't moved in view yet (no 0xF6, no passenger list) is known by his faction's name
        w["mobiles"]["0x00A00003"] = {"name": "a lizardman elite hunter", "graphic": 0x005E, "notoriety": 3,
                                      "flags": 0, "x": 4176, "y": 1280, "z": -2}
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))
        for name in ("an ossuarian sightless seer", "a vile deckhand", "a drow assassin", "a submerged pirate"):
            self.assertTrue(fc.is_npc_crew_name(name), name)

        # 'drowned dead' is a spot's spawn, not a drow: a boarder on our deck is fought, on theirs left alone
        self.assertFalse(fc.is_npc_crew_name("drowned dead"))
        w["mobiles"]["0x00A00004"] = {"name": "drowned dead", "graphic": 0x00FC, "notoriety": 3, "flags": 0,
                                      "x": 4172, "y": 1280, "z": -2}
        w["boats"][f"0x{SHIP:08X}"]["passengers"].append("0x00A00004")
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x00A00004)
        self.assertEqual(fc.pick_sea_target(w, ME)[0], 0x00A00004)
        w["boats"][f"0x{SHIP:08X}"]["passengers"].remove("0x00A00004")
        w["boats"][npc_ship]["passengers"].append("0x00A00004")
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))

    def test_target_within_weapon_reach_comes_first(self):
        w = _base_world()
        self.assertGreater(fc.COMBAT_RANGE, fc.WEAPON_REACH)
        w["mobiles"]["0x0085B2C8"] = {"name": "a termite", "graphic": 0x02E2, "notoriety": 3, "flags": 0,
                                      "x": 4172 + fc.WEAPON_REACH + 3, "y": 1278, "z": -2}
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x0085B2C8)   # nothing nearer: picked
        w["mobiles"]["0x0085ABBD"] = {"name": "sea serpent", "graphic": 0x0096, "notoriety": 3, "flags": 0,
                                      "x": 4172, "y": 1278 - fc.WEAPON_REACH, "z": -5}
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x0085ABBD)   # the one he can hit
        w["mobiles"]["0x0085B2C8"]["x"] = 4172 + fc.WEAPON_REACH
        self.assertEqual(fc.pick_sea_target(w, ME, own_ship_serial=SHIP)[0], 0x0085B2C8)   # both in reach: termite

    def test_a_worn_spellbook_or_shield_is_not_a_fishing_weapon(self):
        """F-16: a spellbook wears on layer 1, a shield on layer 2; the Trident still has to come out."""
        w = _base_world()
        w["items"]["0x41000004"] = {"graphic": fc.TRIDENT_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 1}
        w["items"]["0x42000001"] = {"graphic": 0x0EFA, "container": f"0x{ME:08X}", "layer": 0x01}   # spellbook
        self.assertFalse(fc.has_weapon_equipped(w, ME))
        act = fc.BoaterSustain().step(w, ME, 10.0)
        self.assertEqual((act.kind, act.packets), ("equip_weapon", (bytes.fromhex("0641000004"),)))
        w["items"]["0x42000001"] = {"graphic": 0x1B74, "container": f"0x{ME:08X}", "layer": 0x02}   # kite shield
        self.assertFalse(fc.has_weapon_equipped(w, ME))
        w["items"]["0x41000004"].update(container=f"0x{ME:08X}", layer=0x02)                         # as worn live
        del w["items"]["0x42000001"]
        self.assertTrue(fc.has_weapon_equipped(w, ME))
        self.assertIsNone(fc.BoaterSustain().step(w, ME, 10.0))

    def test_bandage_latch_starts_when_the_bandage_is_being_applied(self):
        """F-16: a double-click the server dropped must not hold bandaging off for 12 s."""
        w = _base_world()
        w["items"]["0x41000003"] = {"graphic": fc.BANDAGE_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 50}
        w["items"]["0x41000004"] = {"graphic": fc.TRIDENT_GRAPHIC, "container": f"0x{ME:08X}", "layer": 0x02}
        w["self"]["hits"] = 80

        # The click refused (cliloc 500119 "You must wait to perform another action."): again once the gap allows
        sus = fc.BoaterSustain()
        self.assertEqual(sus.step(w, ME, 10.0).kind, "bandage")
        self.assertTrue(sus.bandage_pending)
        self.assertEqual(sus.bandaging_until, 0.0)
        sus.observe([{"ev": "cliloc", "cliloc": 500119, "args": ""}], 10.1)
        self.assertFalse(sus.bandage_pending)
        self.assertIsNone(sus.step(w, ME, 10.3))              # inside the 0.55 s action gap
        self.assertEqual(sus.step(w, ME, 10.6).kind, "bandage")

        # Applied (cliloc 500956 "You begin applying the bandages.", live 20261230_181501): no bandage for its 10 s
        sus.observe([{"ev": "cliloc", "cliloc": 500956, "args": ""}], 10.9)
        self.assertFalse(sus.bandage_pending)
        self.assertEqual(sus.bandaging_until, 10.9 + fc.BANDAGE_TIMEOUT_S)
        self.assertIsNone(sus.step(w, ME, 15.0))
        sus.observe([{"ev": "speech_heard", "text": "You finish applying the bandages."}], 20.9)
        self.assertEqual(sus.step(w, ME, 21.0).kind, "bandage")

        # Nothing heard and nothing confirmed: clicked again after the retry gap, not after 12 s
        sus = fc.BoaterSustain()
        sus.step(w, ME, 30.0)
        self.assertIsNone(sus.step(w, ME, 31.0))
        self.assertEqual(sus.step(w, ME, 30.0 + fc.BANDAGE_RETRY_S).kind, "bandage")

        # The runner's own word: it answered the cursor (confirm) or no cursor came (cancel)
        sus = fc.BoaterSustain()
        sus.step(w, ME, 40.0)
        sus.confirm_bandage(40.3)
        self.assertIsNone(sus.step(w, ME, 45.0))
        self.assertEqual(sus.step(w, ME, 40.3 + fc.BANDAGE_TIMEOUT_S).kind, "bandage")
        sus.cancel_bandage()
        self.assertEqual(sus.step(w, ME, 53.0).kind, "bandage")


class TestNetsAndThrows(unittest.TestCase):
    def test_unnamed_hued_leather_net_is_not_a_special_net(self):
        """F-07: container packets carry no names; a crafted net takes its leather's hue and never stacks."""
        w = _base_world()
        pk, hk = f"0x{PACK:08X}", f"0x{HOLD:08X}"
        w["items"]["0x40000001"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 2219, "amount": 1}
        w["items"]["0x40000002"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 0, "amount": 1}
        net = w["items"]["0x40000001"]
        self.assertFalse(fs.is_special_fishing_net(w, "0x40000001", net))
        self.assertEqual(fs.count_leather_nets(w, ME), 2)
        self.assertEqual(fs.count_special_nets(w, ME, HOLD), 0)
        self.assertEqual(fs.plan_hold_dump(w, ME, HOLD), [])
        self.assertEqual(fs.unnamed_loot(w, ME, HOLD), [0x40000001, 0x40000002])

        # Named (memory store `names`, sessions 20261230_*): only 'special' in the name makes a special net
        for name, special in (("exceptional bronzehide fishing net", False), ("fishing net", False),
                              ("exceptional leather fishing net", False), ("special fishing net", True),
                              ("special fishing net : 3", True)):
            net["name"] = name
            self.assertEqual(fs.is_special_fishing_net(w, "0x40000001", net), special, name)
            self.assertEqual(fs.is_crafted_leather_net(w, "0x40000001", net), not special, name)
        net["name"] = "exceptional bronzehide fishing net"
        self.assertEqual(fs.count_leather_nets(w, ME), 2)
        self.assertEqual(fs.unnamed_loot(w, ME, HOLD), [0x40000002])

        # An unnamed stack can only be special nets (no query needed); a lone unnamed net in the Hold is asked about
        w["items"]["0x40000010"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 1152, "amount": 3}
        w["items"]["0x40000011"] = {"graphic": fs.NET_GRAPHIC, "container": hk, "hue": 2207, "amount": 1}
        self.assertEqual(fs.count_special_nets(w, ME, HOLD), 3)
        self.assertEqual([m[0] for m in fs.plan_hold_dump(w, ME, HOLD)], [0x40000010])
        self.assertEqual(fs.unnamed_loot(w, ME, HOLD), [0x40000002, 0x40000011])
        self.assertEqual(fs.unnamed_loot(w, ME), [0x40000002])
        w["items"]["0x40000011"]["name"] = "special fishing net"
        self.assertEqual(fs.count_special_nets(w, ME, HOLD), 4)

    def test_unnamed_net_inside_a_bag_is_not_counted_until_named(self):
        """V-6: nobody asks for the name of a net inside a bag, so nothing may be made of it without one."""
        w = _base_world()
        pk, bag = f"0x{PACK:08X}", "0x40000040"
        w["items"][bag] = {"graphic": 0x0E79, "container": pk, "name": "pouch"}
        w["items"]["0x40000041"] = {"graphic": fs.NET_GRAPHIC, "container": bag, "hue": 2207, "amount": 1}
        self.assertEqual(fs.unnamed_loot(w, ME, HOLD), [])
        self.assertEqual((fs.count_leather_nets(w, ME), fs.count_special_nets(w, ME, HOLD)), (0, 0))
        w["items"]["0x40000041"]["name"] = "exceptional leather fishing net"
        self.assertEqual((fs.count_leather_nets(w, ME), fs.count_special_nets(w, ME, HOLD)), (1, 0))
        w["items"]["0x40000041"]["name"] = "special fishing net"
        self.assertEqual((fs.count_leather_nets(w, ME), fs.count_special_nets(w, ME, HOLD)), (0, 1))
        # Directly in the pack an unnamed single net is asked about, and counted as crafted meanwhile
        w["items"]["0x40000042"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 2207, "amount": 1}
        self.assertEqual(fs.unnamed_loot(w, ME, HOLD), [0x40000042])
        self.assertEqual(fs.count_leather_nets(w, ME), 1)

    def test_unnamed_gear_is_asked_about_before_the_hold_dump(self):
        """F-07: 'unidentified' is in the name, and a caught item has none until the client asks."""
        w = _base_world()
        pk = f"0x{PACK:08X}"
        w["items"]["0x40000014"] = {"graphic": 0x13EF, "container": pk}                      # caught gear
        w["items"]["0x40000015"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": pk}         # kit: its graphic says
        w["items"]["0x40000016"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": pk, "amount": 40}   # loot: likewise
        w["items"]["0x40000017"] = {"graphic": 0x0F7A, "container": "0x40000018"}            # in a bag: never moved
        self.assertEqual(fs.unnamed_loot(w, ME), [0x40000014])
        self.assertEqual([m[0] for m in fs.plan_hold_dump(w, ME, HOLD, loot_bag_serial=LOOT_BAG)], [0x40000016])
        w["items"]["0x40000014"]["name"] = "unidentified chainmail skirt"
        self.assertEqual(fs.unnamed_loot(w, ME), [])
        self.assertIn((0x40000014, 1, LOOT_BAG), fs.plan_hold_dump(w, ME, HOLD, loot_bag_serial=LOOT_BAG))

    def test_net_throw_interval_is_jittered_above_the_servers_cycle(self):
        """F-15: never under the gap the server takes, and never the same gap twice in a row."""
        w = _base_world()
        w["items"]["0x74D5E7E6"] = {"graphic": 0x683E, "x": 4172, "y": 1271, "z": -5}
        fisher = fs.SpotFisher(human=Human("normal", seed=7))
        gaps, now = [], 100.0
        for _ in range(300):
            self.assertEqual(fisher.next_throw(w, (4172, 1278), now), 0x74D5E7E6)
            gaps.append(fisher.next_throw_t - now)
            self.assertIsNone(fisher.next_throw(w, (4172, 1278), fisher.next_throw_t - 0.01))
            now = fisher.next_throw_t
        self.assertGreater(min(gaps), fs.THROW_CADENCE_S)
        self.assertLess(max(gaps), fs.THROW_CADENCE_S + 0.6)
        self.assertEqual(len(set(gaps)), len(gaps))
        self.assertGreater(statistics.pstdev(gaps), 0.02)
        self.assertAlmostEqual(statistics.median(gaps), fs.THROW_CADENCE_S + 0.2, delta=0.03)

    def test_messages_in_a_bottle_have_a_home_after_the_crate_is_unpacked(self):
        """F-17: what the Hold list sends home, Logan's drop-off puts in the chest."""
        import dropoff
        with open(os.path.join(HERE, "data", "homes.json"), encoding="utf-8") as f:
            rules = json.load(f)["homes"]["Logan Wolf"]["dropoff"]["to_chest"]
        for g in range(0x11202, 0x1120E):
            self.assertIn(g, fs.HOLD_LOOT_GRAPHICS)
        w = _base_world()
        pk = f"0x{PACK:08X}"
        w["items"]["0x40000030"] = {"graphic": 0x099F, "container": pk}                      # message in a bottle
        w["items"]["0x40000031"] = {"graphic": 0x14ED, "container": pk}                      # SOS
        w["items"]["0x40000032"] = {"graphic": 0x11202, "container": pk}                     # fishing map
        w["items"]["0x40000033"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": pk}         # kit stays
        for s in (0x40000030, 0x40000031, 0x40000032):
            self.assertIn(w["items"][f"0x{s:08X}"]["graphic"], fs.HOLD_LOOT_GRAPHICS)
        state = {"world": w, "movement": {"self_serial": ME}}
        self.assertEqual(sorted(s for s, _ in dropoff.chest_items(state, rules)),
                         [0x40000030, 0x40000031, 0x40000032])


if __name__ == "__main__":
    unittest.main()
