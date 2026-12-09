#!/usr/bin/env python3
"""Tests sinteticos de z_analysis.py (stdlib, sin hardware).

Ejecutar: python3 Indoor-UWB/tools/test_z_analysis.py
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import uwb_geometry  # noqa: E402
import z_analysis as za  # noqa: E402

TOOL = os.path.join(HERE, "z_analysis.py")

ANCHORS_TWO_HEIGHTS = [
    {"id": 1, "x": 0.0, "y": 0.0, "z": 0.3},
    {"id": 2, "x": 0.0, "y": 6.35, "z": 2.2},
    {"id": 3, "x": 4.0, "y": 6.35, "z": 0.3},
    {"id": 4, "x": 10.6, "y": 6.35, "z": 2.2},
    {"id": 5, "x": 10.6, "y": 0.0, "z": 0.3},
    {"id": 6, "x": 5.5, "y": 0.0, "z": 2.2},
]
ANCHORS_COPLANAR = [
    {"id": 1, "x": -3.0, "y": -3.0, "z": 1.8},
    {"id": 2, "x": -3.0, "y": 3.0, "z": 1.8},
    {"id": 3, "x": 3.0, "y": 3.0, "z": 1.8},
    {"id": 4, "x": 3.0, "y": -3.0, "z": 1.8},
]


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


class TestZAnalysis(unittest.TestCase):
    def test_known_z_bias_is_recovered(self):
        rows = []
        for i in range(400):
            noise = 0.01 * math.sin(i * 0.7)
            rows.append({"x": 3.9, "y": 2.0, "z": 1.2 + 0.35 + noise, "z_true": 1.2})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            write_csv(path, ["x", "y", "z", "z_true"], rows)
            cols, loaded = za.load_rows(path)
            result = za.analyze(loaded, cols, None)
        self.assertEqual(result["n_used"], 400)
        self.assertAlmostEqual(result["z"]["bias"], 0.35, delta=0.005)
        self.assertAlmostEqual(result["z"]["rmse"], 0.35, delta=0.005)
        self.assertAlmostEqual(result["z"]["mae"], 0.35, delta=0.005)
        self.assertIsNotNone(result["z"]["p95_abs"])

    def test_xy_truth_metrics(self):
        rows = [{"x": 3.9 + 0.1, "y": 2.0 - 0.2, "z": 1.2, "z_true": 1.2,
                 "x_true": 3.9, "y_true": 2.0} for _ in range(20)]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            write_csv(path, ["x", "y", "z", "z_true", "x_true", "y_true"], rows)
            cols, loaded = za.load_rows(path)
            result = za.analyze(loaded, cols, None)
        self.assertTrue(result["xy"]["truth_available"])
        self.assertAlmostEqual(result["xy"]["bias_x"], 0.1, places=9)
        self.assertAlmostEqual(result["xy"]["bias_y"], -0.2, places=9)
        self.assertAlmostEqual(result["xy"]["rmse"], math.hypot(0.1, 0.2), places=9)

    def test_xy_without_truth_is_dispersion_not_accuracy(self):
        rows = [{"x": 3.9 + (0.01 if i % 2 else -0.01), "y": 2.0, "z": 1.2,
                 "z_true": 1.2} for i in range(10)]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            write_csv(path, ["x", "y", "z", "z_true"], rows)
            cols, loaded = za.load_rows(path)
            result = za.analyze(loaded, cols, None)
        self.assertFalse(result["xy"]["truth_available"])
        self.assertIn("NO exactitud", result["xy"]["note"])
        self.assertGreater(result["xy"]["radial_p95"], 0)

    def test_coplanar_geometry_has_infinite_vertical_gdop(self):
        result = za.gdop(uwb_geometry.as_matrix(ANCHORS_COPLANAR), (0.0, 0.0, 1.8))
        self.assertTrue(result["available"])
        self.assertTrue(result["coplanar"])
        self.assertIsNone(result["vertical"])

    def test_two_height_geometry_has_finite_vertical_gdop(self):
        result = za.gdop(uwb_geometry.as_matrix(ANCHORS_TWO_HEIGHTS), (5.3, 3.2, 1.2))
        self.assertTrue(result["available"])
        self.assertFalse(result["coplanar"])
        self.assertIsNotNone(result["vertical"])
        self.assertTrue(math.isfinite(result["vertical"]))
        self.assertGreater(result["vertical"], 0.0)

    def test_geometry_from_anchor_xyz_columns(self):
        # Formato largo: una fila por ancla con anchor_id; x,y,z del tag se
        # repiten. Debe construir la geometria y calcular GDOP.
        rows = []
        for a in ANCHORS_TWO_HEIGHTS:
            rows.append({"x": 3.9, "y": 2.0, "z": 1.2, "z_true": 1.2,
                         "anchor_id": a["id"], "anchor_x": a["x"],
                         "anchor_y": a["y"], "anchor_z": a["z"]})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            write_csv(path, ["x", "y", "z", "z_true", "anchor_id",
                             "anchor_x", "anchor_y", "anchor_z"], rows)
            cols, loaded = za.load_rows(path)
            geometry = za._geometry_from_rows(loaded, cols)
            result = za.analyze(loaded, cols, geometry)
        self.assertEqual(len(geometry), 6)
        self.assertTrue(result["gdop"]["available"])
        self.assertIsNotNone(result["gdop"]["vertical"])

    def test_missing_required_column_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            write_csv(path, ["x", "y", "z"], [{"x": 1, "y": 2, "z": 3}])
            cols, loaded = za.load_rows(path)
            with self.assertRaises(za.InputError):
                za.analyze(loaded, cols, None)

    def test_cli_writes_json_and_rejects_template_geometry(self):
        rows = [{"x": 3.9, "y": 2.0, "z": 1.5, "z_true": 1.2} for _ in range(10)]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "positions.csv")
            out = os.path.join(tmp, "metrics.json")
            geom = os.path.join(tmp, "anchors.json")
            write_csv(path, ["x", "y", "z", "z_true"], rows)
            with open(geom, "w", encoding="utf-8") as f:
                json.dump(ANCHORS_TWO_HEIGHTS, f)
            rc = subprocess.run([sys.executable, TOOL, path, "--geometry", geom,
                                 "--json", out], capture_output=True, text=True)
            self.assertEqual(rc.returncode, 0, rc.stderr)
            with open(out, encoding="utf-8") as f:
                data = json.load(f)
            self.assertAlmostEqual(data["z"]["bias"], 0.3, places=9)
            self.assertIsNotNone(data["gdop"]["vertical"])

            # Plantilla sin rellenar: TODO no es un numero -> rc=2, no metricas.
            template = os.path.join(HERE, "..", "docs", "z_capture_metadata.template.json")
            rc = subprocess.run([sys.executable, TOOL, path, "--metadata", template],
                                capture_output=True, text=True)
            self.assertEqual(rc.returncode, 2)
            self.assertIn("TODO", rc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
