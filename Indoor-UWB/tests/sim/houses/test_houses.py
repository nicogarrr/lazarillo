import json
import unittest
from pathlib import Path

from validate_house import validate

ROOT = Path(__file__).resolve().parent
LAYOUTS = sorted((ROOT / "layouts").glob("*.json"))


class HouseLayoutsTest(unittest.TestCase):
    def test_layouts_exist(self):
        self.assertGreaterEqual(len(LAYOUTS), 3, "faltan layouts sinteticos")

    def test_all_layouts_validate(self):
        for path in LAYOUTS:
            with self.subTest(path=path.name):
                self.assertEqual(validate(path), [])

    def test_areas_are_spanish_flat_sizes(self):
        for path in LAYOUTS:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertGreaterEqual(data["area_m2"], 55.0)
            self.assertLessEqual(data["area_m2"], 100.0)

    def test_anchors_have_mixed_heights(self):
        for path in LAYOUTS:
            data = json.loads(path.read_text(encoding="utf-8"))
            zs = [float(a["pos"][2]) for a in data["anchors"]]
            self.assertGreaterEqual(len(zs), 5)
            self.assertLessEqual(min(zs), 0.8, "falta ancla baja")
            self.assertGreaterEqual(max(zs), 2.0, "falta ancla alta")

    def test_single_entrance_and_rooms(self):
        for path in LAYOUTS:
            data = json.loads(path.read_text(encoding="utf-8"))
            entrances = [d for d in data["doors"] if d["kind"] == "entrance"]
            self.assertEqual(len(entrances), 1)
            kinds = {z["kind"] for z in data["zones"]}
            for kind in ("living", "kitchen", "bedroom", "bathroom", "hall"):
                self.assertIn(kind, kinds)


if __name__ == "__main__":
    unittest.main()
