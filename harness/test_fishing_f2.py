"""Offline unit tests for harness/fishing_spot.py and harness/fishing_combat.py (Phase F2)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402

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
        fisher = fs.SpotFisher(cadence_s=3.75)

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

        # 7. Ship repair: Hull at 77.6%, Ready -> opens Repair Kit, then clicks button 2 (Hull)
        w["gumps"] = [
            {"serial": "0x1", "gump_id": fc.GUMP_SHIP_STATUS, "open": True, "layout": "",
             "lines": ["Prom Night", "Hull", "2553/3290 (77.6%)", "Sails", "2809/2809 (100%)", "Guns", "2869/2869 (100%)"]},
            {"serial": "0x2", "gump_id": fc.GUMP_SHIP_ABILITIES, "open": True, "layout": "", "lines": ["Ready"]},
        ]
        rep1 = fc.plan_ship_repair(w, ME)
        self.assertIsNotNone(rep1)
        self.assertEqual(rep1[0], "open_repair_kit_hull")
        w["gumps"].append({
            "serial": "0x3", "gump_id": fc.GUMP_REPAIR_KIT, "open": True, "layout": "",
            "lines": ["Hull", "2553/3290 (77.6%)", "Ready for Repairs"],
        })
        rep2 = fc.plan_ship_repair(w, ME)
        self.assertEqual(rep2[0], "repair_hull")

        # 8. Emergency retreat when Hull < 45% and repair on cooldown
        w["gumps"][0]["lines"][2] = "1300/3290 (39.5%)"
        w["gumps"][1]["lines"] = ["2m 15s"]
        self.assertTrue(fc.emergency_hull_retreat(w, ME))

    def test_ignores_npc_ship_crew_and_activates_mariners_fortune(self):
        w = _base_world()
        # Real live Norse ship crew from 20261230_235127: humanoid graphics 0x0190/0x0191, notoriety 3
        w["mobiles"]["0x00872860"] = {"name": "a norse captain", "graphic": 0x0190, "notoriety": 3, "x": 3264, "y": 2621, "z": -2}
        w["mobiles"]["0x00872861"] = {"name": "a norse crewman", "graphic": 0x0191, "notoriety": 3, "x": 3265, "y": 2621, "z": -2}
        w["self"]["x"], w["self"]["y"] = 3274, 2614
        self.assertIsNone(fc.pick_sea_target(w, ME, own_ship_serial=SHIP))

        # Real Ship Abilities Hotbar (0x69C42589) captured live 20261230_235127
        w["gumps"] = [{
            "serial": "0x08450F70",
            "gump_id": "0x69C42589",
            "open": True,
            "lines": ["No Ability Installed", "Mariner's Fortune", "Ready"],
            "layout": (
                "{ resizepic 15 124 11571 335 200 }"
                "{ button 32 232 2151 2154 1 0 7 }"
                "{ text 70 226 2606 1 18 0 1 0 0 0 }"
                "{ text 70 245 2655 2 18 0 1 0 0 0 }"
            ),
        }]
        hit = fc.find_ready_ship_ability(w, "mariner's fortune")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1], 7)

        # On cooldown -> None
        w["gumps"][0]["lines"][2] = "4m 12s"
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
        w["items"]["0x76447487"] = {"graphic": 0x0DCA, "hue": 2814, "container": pk, "amount": 1}  # special net
        dump_sers = {m[0] for m in fs.plan_hold_dump(w, ME, 0x763212E7)}
        self.assertEqual(dump_sers, {0x76447486, 0x76447487})


if __name__ == "__main__":
    unittest.main()
