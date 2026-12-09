#!/usr/bin/env python3
"""Tests del orquestador del tunel de viento UWB."""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel as wt


def _house_with_heights(heights):
    raw = wt.example_house()
    for anchor, height in zip(raw["anchors"], heights):
        anchor["z"] = height
    return raw


class WindTunnelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _write_json(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(data, str):
                handle.write(data)
            else:
                json.dump(data, handle)
        return path

    def _run(self, house, **kwargs):
        defaults = dict(
            trajectory="static",
            duration=10.0,
            rate_hz=5.0,
            seeds=[3],
            static_position=(3.0, 2.5, 1.2),
            sigma_los=0.10,
            p_nlos=0.0,
            p_drop=0.0,
        )
        defaults.update(kwargs)
        return wt.run_wind_tunnel(house, **defaults)

    def test_noise_free_recovers_position_below_one_cm(self):
        house = wt.normalize_house(wt.example_house())
        result = self._run(
            house, duration=2.0, rate_hz=5.0, sigma_los=0.0,
            static_position=(3.0, 2.5, 1.2))
        metrics = result["results"][0]
        self.assertLess(metrics["rmse_xy"], 0.01)
        self.assertLess(metrics["rmse_z"], 0.01)
        self.assertAlmostEqual(metrics["fix_rate"], 1.0)

    def test_mixed_heights_beat_coplanar_for_z(self):
        coplanar = _house_with_heights([2.5] * 6)
        mixed = _house_with_heights([2.4, 2.4, 2.4, 2.4, 0.3, 2.6])
        cop = self._run(
            coplanar, duration=20.0, rate_hz=2.0, seeds=[5],
            static_position=(3.0, 2.5, 2.0), sigma_los=0.05)["results"][0]
        mix = self._run(
            mixed, duration=20.0, rate_hz=2.0, seeds=[5],
            static_position=(3.0, 2.5, 2.0), sigma_los=0.05)["results"][0]
        self.assertLess(mix["rmse_z"], cop["rmse_z"])
        self.assertGreater(mix["fix_rate"], 0.9)
        self.assertEqual(cop["fix_rate"], 0.0)

    def test_same_seed_is_deterministic(self):
        house = wt.normalize_house(wt.example_house())
        kwargs = dict(
            trajectory="walk",
            duration=10.0,
            rate_hz=5.0,
            seeds=[42],
            sigma_los=0.10,
            p_nlos=0.10,
            p_drop=0.05,
        )
        first = wt.run_wind_tunnel(house, **kwargs)
        second = wt.run_wind_tunnel(house, **kwargs)
        self.assertEqual(first["house"]["n_zones"], 3)
        self.assertEqual(
            json.dumps(wt._json_safe(first), sort_keys=True),
            json.dumps(wt._json_safe(second), sort_keys=True))
        other = wt.run_wind_tunnel(house, **dict(kwargs, seeds=[43]))
        self.assertNotEqual(
            json.dumps(wt._json_safe(first), sort_keys=True),
            json.dumps(wt._json_safe(other), sort_keys=True))

    def test_rate_sweep_returns_finite_metrics(self):
        house = wt.normalize_house(wt.example_house())
        for rate in (1, 2, 5, 10):
            result = self._run(
                house, duration=6.0, rate_hz=rate, seeds=[9],
                sigma_los=0.12, p_nlos=0.15, p_drop=0.10)
            metrics = result["results"][0]
            self.assertEqual(metrics["n_samples"],
                             int(round(6.0 * rate)))
            self.assertEqual(metrics["rate_hz"], float(rate))
            for key in ("rmse_xy", "rmse_z", "bias_z", "p95_z", "fix_rate"):
                self.assertIsNotNone(metrics[key])
                self.assertTrue(math.isfinite(metrics[key]))
            self.assertNotIn("NaN", json.dumps(result, allow_nan=False))

    def test_invalid_house_fails_closed(self):
        no_anchors = self._write_json("no_anchors.json", {
            "bounds": [0.0, 0.0, 8.0, 6.0],
            "ceiling_m": 2.7,
            "walls": [],
            "zones": {},
        })
        with self.assertRaises(ValueError):
            wt.load_house(no_anchors)
        broken = self._write_json("broken.json", '{"anchors": [')
        with self.assertRaises(ValueError):
            wt.load_house(broken)
        house = wt.normalize_house(wt.example_house())
        with self.assertRaises(ValueError):
            wt.generate_trajectory(house, kind="teleport")

    def test_cli_writes_json_and_fixes_csv(self):
        house_path = self._write_json("house.json", wt.example_house())
        out_path = os.path.join(self.tmp, "out.json")
        csv_path = os.path.join(self.tmp, "fixes.csv")
        rc = wt.main([
            "--house", house_path,
            "--trajectory", "static",
            "--duration", "2",
            "--rate", "2",
            "--seeds", "1",
            "--out", out_path,
            "--fixes-csv", csv_path,
        ])
        self.assertEqual(rc, 0)
        with open(out_path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("NaN", text)
        payload = json.loads(text)
        self.assertEqual(payload["schema_version"], wt.SCHEMA_VERSION)
        self.assertEqual(payload["trajectory"]["n_samples"], 4)
        self.assertEqual(len(payload["results"]), 1)
        with open(csv_path, encoding="utf-8") as handle:
            rows = handle.read().strip().splitlines()
        self.assertEqual(len(rows), 5)


if __name__ == "__main__":
    unittest.main()
