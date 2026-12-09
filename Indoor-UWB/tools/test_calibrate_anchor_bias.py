#!/usr/bin/env python3
"""Tests sinteticos de calibrate_anchor_bias.py (stdlib, sin hardware).

Ejecutar: python3 Indoor-UWB/tools/test_calibrate_anchor_bias.py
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
import calibrate_anchor_bias as cb  # noqa: E402

TOOL = os.path.join(HERE, "calibrate_anchor_bias.py")

ANCHORS = [
    {"id": 1, "x": 0.0, "y": 0.0, "z": 0.3},
    {"id": 2, "x": 0.0, "y": 6.35, "z": 2.2},
    {"id": 3, "x": 4.0, "y": 6.35, "z": 0.3},
    {"id": 4, "x": 10.6, "y": 6.35, "z": 2.2},
    {"id": 5, "x": 10.6, "y": 0.0, "z": 0.3},
    {"id": 6, "x": 5.5, "y": 0.0, "z": 2.2},
]
TRUE_BIAS = [0.12, -0.08, 0.15, -0.05, -0.13, 0.09]
TRUTHS = [(1.0, 1.0, 0.5), (3.9, 2.0, 1.2), (8.0, 5.0, 1.8), (5.3, 3.2, 1.2)]


def dist(a, p):
    return math.sqrt((p[0] - a["x"]) ** 2 + (p[1] - a["y"]) ** 2 + (p[2] - a["z"]) ** 2)


def synthetic_rows(anchor_ids, noise=0.001):
    rows = []
    for k, p in enumerate(TRUTHS):
        row = {"x_true": p[0], "y_true": p[1], "z_true": p[2]}
        for i, aid in enumerate(anchor_ids):
            a = next(x for x in ANCHORS if x["id"] == aid)
            row[f"anchor_{aid}_raw"] = dist(a, p) + TRUE_BIAS[i] + noise * math.sin(k + aid)
        rows.append(row)
    return rows


def write_csv(path, rows):
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


class TestCalibrateAnchorBias(unittest.TestCase):
    def _run(self, rows, tmp, extra_args=("--anchors",)):
        path = os.path.join(tmp, "ranges.csv")
        geom = os.path.join(tmp, "anchors.json")
        out = os.path.join(tmp, "bias.json")
        write_csv(path, rows)
        with open(geom, "w", encoding="utf-8") as f:
            json.dump(ANCHORS, f)
        argv = [path]
        if extra_args:
            argv += list(extra_args) + [geom]
        rc = subprocess.run([sys.executable, TOOL] + argv + ["--json", out],
                            capture_output=True, text=True)
        return rc, out

    def test_recovers_known_biases(self):
        ids = [1, 2, 3, 4, 5, 6]
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = self._run(synthetic_rows(ids), tmp)
            self.assertEqual(rc.returncode, 0, rc.stderr)
            self.assertIn("ANCHOR_BIAS_M 1", rc.stdout)
            self.assertIn("ANCHOR_BIAS_M 6", rc.stdout)
            self.assertNotIn("NO_IDENTIFICADO", rc.stdout)
            with open(out, encoding="utf-8") as f:
                result = json.load(f)
        self.assertFalse(result["subdetermined"])
        self.assertEqual(result["rank"], 6)
        self.assertEqual(result["n_obs"], 24)
        for i, aid in enumerate(ids):
            self.assertAlmostEqual(result["bias_m"][str(aid)], TRUE_BIAS[i], delta=0.003)

    def test_subdetermined_when_an_anchor_has_no_ranges(self):
        ids = [1, 2, 3, 4, 5]  # falta el 6
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = self._run(synthetic_rows(ids), tmp)
        self.assertEqual(rc.returncode, 2)
        self.assertIn("SUBDETERMINADO", rc.stdout + rc.stderr)
        self.assertIn("ANCHOR_BIAS_M 6 NO_IDENTIFICADO", rc.stdout)
        self.assertNotIn("static const float ANCHOR_BIAS_M", rc.stdout)

    def test_one_point_all_anchors_is_exactly_determined(self):
        ids = [1, 2, 3, 4, 5, 6]
        rows = synthetic_rows(ids)[:1]
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = self._run(rows, tmp)
            self.assertEqual(rc.returncode, 0, rc.stderr)
            with open(out, encoding="utf-8") as f:
                result = json.load(f)
        self.assertFalse(result["subdetermined"])
        self.assertEqual(result["n_obs"], 6)
        self.assertTrue(any("pocas observaciones" in w for w in result["warnings"]))

    def test_raw_is_preferred_over_dist(self):
        rows = synthetic_rows([1, 2, 3, 4, 5, 6])
        for row in rows:
            for aid in range(1, 7):
                row[f"anchor_{aid}_dist"] = row[f"anchor_{aid}_raw"] + 5.0
        with tempfile.TemporaryDirectory() as tmp:
            rc, out = self._run(rows, tmp)
            self.assertEqual(rc.returncode, 0, rc.stderr)
            with open(out, encoding="utf-8") as f:
                result = json.load(f)
        self.assertAlmostEqual(result["bias_m"]["1"], TRUE_BIAS[0], delta=0.003)

    def test_missing_truth_fails_closed(self):
        rows = [{"anchor_1_raw": 1.0}]
        with tempfile.TemporaryDirectory() as tmp:
            rc, _ = self._run(rows, tmp)
        self.assertEqual(rc.returncode, 2)
        self.assertIn("verdad", rc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
