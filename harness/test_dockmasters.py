"""Unit tests for friendly dockmasters (seed + harness.db + runtime auto-learn)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dockmasters  # noqa: E402
import memory  # noqa: E402
from world import runtime as wr  # noqa: E402
from world import state as ws  # noqa: E402


class TestDockmasters(unittest.TestCase):
    def test_seed_loads_public_and_allied(self):
        rows = dockmasters.load_dockmasters(None)
        self.assertGreaterEqual(len(rows), 25)
        kinds = {r["kind"] for r in rows}
        self.assertIn("public", kinds)
        self.assertIn("allied", kinds)
        dtf = next((r for r in rows if r["id"] == "allied_dtf_gh"), None)
        self.assertIsNotNone(dtf)
        self.assertEqual((dtf["x"], dtf["y"]), (4156, 1425))

    def test_memory_upsert_hide_and_autolearn(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "test.db")
            mem = memory.Memory(db_path)
            try:
                # 1. Upsert an owned dockmaster
                added = mem.upsert_dockmaster(name="Logan Boathouse", kind="owned", x=3575, y=3251)
                self.assertEqual(added["kind"], "owned")
                all_dm = mem.dockmasters()
                self.assertTrue(any(r["id"] == added["id"] and r["kind"] == "owned" for r in all_dm))

                # 2. Hide a seeded dockmaster
                self.assertTrue(mem.hide_dockmaster("pub_shipwreck", True))
                self.assertFalse(any(r["id"] == "pub_shipwreck" for r in mem.dockmasters()))

                # 3. Auto-learn near a seeded public dockmaster updates coords/serial without duplicating or changing kind
                cur = mem.con.cursor()
                did = dockmasters.record_used(
                    cur,
                    {"serial": 0x0011A32F, "name": "Uriah the dockmaster", "x": 1950, "y": 2637, "z": 1, "facet": 0},
                    t=1798674000.0,
                )
                mem.con.commit()
                self.assertEqual(did, "pub_shelter_island")
                shelter = [r for r in mem.dockmasters() if r["id"] == "pub_shelter_island"]
                self.assertEqual(len(shelter), 1)
                self.assertEqual(shelter[0]["kind"], "public")
                self.assertEqual((shelter[0]["x"], shelter[0]["y"]), (1950, 2637))
                self.assertEqual(shelter[0]["serial"], "0x0011A32F")

                # 4. Brand-new dockmaster auto-learned as allied
                new_id = dockmasters.record_used(
                    cur,
                    {"serial": 0x00ABCDEF, "name": "CaptHook the dockmaster", "x": 1234, "y": 567, "z": 5, "facet": 0},
                    t=1798675000.0,
                )
                mem.con.commit()
                rec = next(r for r in mem.dockmasters() if r["id"] == new_id)
                self.assertEqual(rec["name"], "CaptHook")
                self.assertEqual(rec["kind"], "allied")
                self.assertEqual(rec["serial"], "0x00ABCDEF")
            finally:
                mem.close()

    def test_runtime_emits_dockmaster_used_on_dockmaster_gump(self):
        rt = wr.WorldRuntime(clock=lambda: 1000.0)
        rt.state.self.serial = 0x00104A60
        rt.state.self.x, rt.state.self.y, rt.state.self.z, rt.state.self.map = 4154, 1425, 6, 0
        rt.state.mobiles[0x0078D1EF] = ws.Mobile(serial=0x0078D1EF, x=4156, y=1425, z=6, notoriety=7)
        rt.state.labels[0x0078D1EF] = "BigDockEnergy the dockmaster"
        rt.state.mobiles[0x00001234] = ws.Mobile(serial=0x00001234, x=4155, y=1425, z=6, notoriety=7)
        rt.state.labels[0x00001234] = "Other the dockmaster"

        # Prefer last double-clicked dockmaster even when another is closer
        wr._h_dclick(rt, {"serial": 0x0078D1EF})
        wr._gump_open(rt, {"serial": 0x100, "gump_id": 0xC3F338D5, "x": 10, "y": 10, "layout": "", "lines": []})
        evs = [e for e in rt.drain_events() if e["ev"] == "dockmaster_used"]
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["serial"], 0x0078D1EF)
        self.assertEqual(evs[0]["name"], "BigDockEnergy the dockmaster")
        self.assertEqual((evs[0]["x"], evs[0]["y"], evs[0]["z"]), (4156, 1425, 6))


if __name__ == "__main__":
    unittest.main()
