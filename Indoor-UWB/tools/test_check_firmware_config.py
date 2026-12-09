#!/usr/bin/env python3
"""Tests de tools/check_firmware_config.py con sketch y JSON sinteticos.

SIN Arduino ni hardware: solo se compara texto/JSON. Tambien valida el sketch
real del repo (longitud de ANCHOR_BIAS_M == NUM_ANCHORS, etc.).
"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEC = importlib.util.spec_from_file_location(
    "check_firmware_config", HERE / "check_firmware_config.py")
check_fw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_fw)

SKETCH = """\
#define NUM_ANCHORS 3
int ID_PONG[NUM_ANCHORS] = {10, 20, 30};
const float anchorsPos[NUM_ANCHORS][3] = {
  {0.0, 0.0, 2.4},   // A
  {4.0, 0.0, 2.4},   // B
  {4.0, 3.0, 0.35},  // C
};
static const float ANCHOR_BIAS_M[NUM_ANCHORS] = {0.0, 0.1, -0.05};
"""

CONFIG = {
    "anchors_m": {
        "10": [0.0, 0.0, 2.4],
        "20": [4.0, 0.0, 2.4],
        "30": [4.0, 3.0, 0.35],
    },
    "id_pong": [10, 20, 30],
    "anchor_bias_m": [0.0, 0.1, -0.05],
}


class FirmwareConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def config(self, data=None):
        return self.write("config.json", json.dumps(data if data is not None else CONFIG))

    def test_parse_synthetic_sketch(self):
        parsed = check_fw.parse_sketch(self.write("tag.ino", SKETCH))
        self.assertEqual(parsed["num_anchors"], 3)
        self.assertEqual(parsed["ids"], [10, 20, 30])
        self.assertEqual(parsed["anchor_bias_m"], [0.0, 0.1, -0.05])

    def test_matching_sketch_and_config(self):
        errors = check_fw.check(self.write("tag.ino", SKETCH), self.config())
        self.assertEqual(errors, [])

    def test_geometry_mismatch_fails(self):
        bad = json.loads(json.dumps(CONFIG))
        bad["anchors_m"]["20"][2] = 1.0
        errors = check_fw.check(self.write("tag.ino", SKETCH), self.config(bad))
        self.assertTrue(any("geometria" in e for e in errors), errors)

    def test_id_order_mismatch_fails(self):
        bad = json.loads(json.dumps(CONFIG))
        bad["id_pong"] = [20, 10, 30]
        errors = check_fw.check(self.write("tag.ino", SKETCH), self.config(bad))
        self.assertTrue(any("orden/IDs" in e for e in errors), errors)

    def test_anchors_list_order_must_match_id_pong(self):
        listed = {"anchors": [
            {"id": 20, "pos": [4.0, 0.0, 2.4]},
            {"id": 10, "pos": [0.0, 0.0, 2.4]},
            {"id": 30, "pos": [4.0, 3.0, 0.35]},
        ]}
        errors = check_fw.check(self.write("tag.ino", SKETCH), self.config(listed))
        self.assertTrue(any("orden/IDs" in e for e in errors), errors)

    def test_unknown_or_missing_ids_fail(self):
        bad = json.loads(json.dumps(CONFIG))
        del bad["anchors_m"]["30"]
        bad["anchors_m"]["99"] = [0, 0, 0]
        errors = check_fw.check(self.write("tag.ino", SKETCH), self.config(bad))
        self.assertTrue(any("IDs del JSON" in e for e in errors), errors)

    def test_bias_length_mismatch_fails(self):
        sketch = SKETCH.replace(
            "static const float ANCHOR_BIAS_M[NUM_ANCHORS] = {0.0, 0.1, -0.05};",
            "static const float ANCHOR_BIAS_M[12] = {0,0,0,0,0,0,0,0,0,0,0,0};")
        errors = check_fw.check(self.write("tag.ino", sketch), self.config())
        self.assertTrue(any("ANCHOR_BIAS_M" in e for e in errors), errors)

    def test_num_anchors_mismatch_fails(self):
        sketch = SKETCH.replace("#define NUM_ANCHORS 3", "#define NUM_ANCHORS 2")
        errors = check_fw.check(self.write("tag.ino", sketch), self.config())
        self.assertTrue(any("ID_PONG" in e or "anchorsPos" in e for e in errors), errors)

    def test_duplicate_ids_fail(self):
        sketch = SKETCH.replace("{10, 20, 30}", "{10, 20, 20}")
        errors = check_fw.check(self.write("tag.ino", sketch), self.config())
        self.assertTrue(any("duplicados" in e for e in errors), errors)

    def test_real_sketch_bias_matches_num_anchors(self):
        parsed = check_fw.parse_sketch(ROOT / "firmware" / "tag" / "uwb_tag" / "uwb_tag.ino")
        self.assertGreaterEqual(parsed["num_anchors"], 4)
        self.assertEqual(len(parsed["anchor_bias_m"]), parsed["num_anchors"])
        self.assertEqual(len(parsed["ids"]), parsed["num_anchors"])
        self.assertEqual(len(parsed["anchors"]), parsed["num_anchors"])

    def test_real_sketch_with_config_derived_from_it(self):
        sketch = ROOT / "firmware" / "tag" / "uwb_tag" / "uwb_tag.ino"
        parsed = check_fw.parse_sketch(sketch)
        cfg = {
            "anchors_m": {str(anchor_id): pos for anchor_id, pos
                          in zip(parsed["ids"], parsed["anchors"])},
            "id_pong": parsed["ids"],
            "anchor_bias_m": parsed["anchor_bias_m"],
        }
        self.assertEqual(check_fw.check(sketch, self.config(cfg)), [])


if __name__ == "__main__":
    unittest.main()
