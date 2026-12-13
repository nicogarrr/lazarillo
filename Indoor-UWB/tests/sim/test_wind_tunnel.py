#!/usr/bin/env python3
"""Tests del orquestador del tunel de viento UWB."""
import csv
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


class WindTunnelHardeningTest(unittest.TestCase):
    """Fail-closed validation, honest output and the robust solver."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.house = wt.normalize_house(wt.example_house())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _run(self, house=None, **kwargs):
        defaults = dict(
            trajectory="static", duration=4.0, rate_hz=5.0, seeds=[3],
            static_position=(3.0, 2.5, 1.2), sigma_los=0.05,
            p_nlos=0.0, p_drop=0.0)
        defaults.update(kwargs)
        return wt.run_wind_tunnel(house or self.house, **defaults)

    def test_all_trajectories_stay_in_house(self):
        for kind in wt.TRAJECTORIES:
            traj = wt.generate_trajectory(
                self.house, kind=kind, duration=10.0, rate_hz=5.0)
            pos = traj.positions
            self.assertEqual(pos.shape, (50, 3), kind)
            xmin, ymin, xmax, ymax = self.house["bounds"]
            self.assertTrue((pos[:, 0] >= xmin).all()
                            and (pos[:, 0] <= xmax).all(), kind)
            self.assertTrue((pos[:, 1] >= ymin).all()
                            and (pos[:, 1] <= ymax).all(), kind)
            self.assertTrue((pos[:, 2] >= 0.0).all()
                            and (pos[:, 2] <= self.house["ceiling_m"]).all(),
                            kind)
        fall = wt.generate_trajectory(
            self.house, kind="fall", duration=10.0, rate_hz=5.0)
        self.assertAlmostEqual(fall.positions[0, 2], 1.5)
        self.assertAlmostEqual(fall.positions[-1, 2], 0.15)
        lie = wt.generate_trajectory(
            self.house, kind="lie", duration=2.0, rate_hz=5.0)
        self.assertTrue((lie.positions[:, 2] == 0.2).all())
        sit = wt.generate_trajectory(
            self.house, kind="sit", duration=2.0, rate_hz=5.0)
        self.assertTrue((sit.positions[:, 2] == 0.75).all())

    def test_invalid_run_parameters_fail_closed(self):
        bad = [
            dict(seeds=[1, 1]), dict(seeds=2.5), dict(seeds=[1.5]),
            dict(seeds="1,,2"), dict(dead=[99]), dict(dead=[-1]),
            dict(dead=[1.5]), dict(nlos_bias=(0.5, 0.1)),
            dict(nlos_bias=(-0.1, 0.2)), dict(body=-0.35),
            dict(body=(1.0, 1.0, 0.0)), dict(body=(1.0, 1.0, 0.3, 9)),
            dict(sigma_los=True), dict(solver="magic"),
            dict(static_position=(100.0, 100.0, 1.2)),
            dict(static_position=(3.0,)), dict(static_position="121"),
            dict(static_position=(3.0, 2.5, 1.2, 0.0)),
        ]
        for kwargs in bad:
            with self.assertRaises(ValueError, msg=str(kwargs)):
                self._run(**kwargs)

    def test_invalid_house_pieces_fail_closed(self):
        base = wt.example_house()
        degenerate_zone = dict(base, zones={"bad": {"rect": [0, 0, 1, 0]}})
        junk_wall = dict(base, walls=["junk"])
        zero_wall = dict(base, walls=[[[1.0, 1.0], [1.0, 1.0]]])
        high_anchor = json.loads(json.dumps(base))
        high_anchor["anchors"][0]["z"] = 9.9
        dup_anchor = json.loads(json.dumps(base))
        dup_anchor["anchors"][1] = dict(dup_anchor["anchors"][0])
        for raw in (degenerate_zone, junk_wall, zero_wall,
                    high_anchor, dup_anchor):
            with self.assertRaises(ValueError):
                wt.normalize_house(raw)

    def test_house_format_variants_parse(self):
        raw = {
            "bounds": {"xmin": 0, "ymin": 0, "xmax": 8, "ymax": 6},
            "ceiling_m": 2.7,
            "walls": [{"x1": 0, "y1": 4, "x2": 8, "y2": 4}],
            "zones": [{"name": "salon", "rect": [0.5, 0.5, 5, 3.8]}],
            "anchors": {"a": [0.5, 0.5, 2.4], "b": [7.5, 0.5, 2.4],
                        "c": [7.5, 5.5, 2.4], "d": [0.5, 5.5, 0.3]},
        }
        house = wt.normalize_house(raw)
        self.assertEqual(len(house["anchors"]), 4)
        self.assertEqual(len(house["walls"]), 1)
        self.assertIn("salon", house["zones"])

    def test_walk_zone_matching_is_whole_token(self):
        raw = wt.example_house()
        raw["zones"] = {
            "ensalada": {"rect": [0.0, 0.0, 2.0, 2.0]},
            "dormitorio": {"rect": [5.2, 0.5, 7.5, 3.8]},
        }
        house = wt.normalize_house(raw)
        # "ensalada" contains "sala" but is not a living room; with no
        # walk zone the preferred centre falls back to the house centre.
        self.assertEqual(wt._preferred_zone_center(house), (4.0, 3.0))

    def test_output_declares_simulated_source_and_limits(self):
        result = self._run()
        self.assertEqual(result["source"], "SIMULADO")
        self.assertEqual(result["solver"], "ls")
        self.assertEqual(len(result["house"]["anchors"]), 6)
        self.assertTrue(any(w.startswith("walls_not_modelled")
                            for w in result["warnings"]))
        self.assertTrue(any("no physical fidelity" in limit
                            for limit in result["model_limitations"]))
        metrics = result["results"][0]
        for key in ("rmse_xy_valid", "rmse_z_valid", "p95_xy",
                    "mean_anchors_available"):
            self.assertIn(key, metrics)
            self.assertTrue(math.isfinite(metrics[key]), key)
        summary = result["summary"]["rmse_z_valid"]
        self.assertLessEqual(summary["min"], summary["mean"])
        self.assertLessEqual(summary["mean"], summary["max"])
        self.assertEqual(summary["n"], 1)

    def test_no_fix_metrics_are_honest(self):
        coplanar = _house_with_heights([2.5] * 6)
        metrics = self._run(
            coplanar, static_position=(3.0, 2.5, 2.0))["results"][0]
        self.assertEqual(metrics["fix_rate"], 0.0)
        self.assertIsNone(metrics["rmse_xy_valid"])
        self.assertIsNone(metrics["rmse_z_valid"])
        # Rejected samples used no anchors, however many were available.
        self.assertEqual(metrics["mean_anchors_used"], 0.0)
        self.assertEqual(metrics["mean_anchors_available"], 6.0)
        dead_all = self._run(dead=list(range(6)))["results"][0]
        self.assertEqual(dead_all["fix_rate"], 0.0)
        for anchor in dead_all["per_anchor"]:
            self.assertEqual(anchor["n"], 0)
            self.assertIsNone(anchor["bias"])
            self.assertIsNone(anchor["sigma"])

    def test_rejected_ranges_are_not_used_in_export(self):
        trial = self._run(dead=[1, 2, 3], collect_fixes=True, sigma_los=0.0)
        run = trial["results"][0]
        self.assertEqual(run["mean_anchors_available"], 3.0)
        self.assertEqual(run["mean_anchors_used"], 0.0)
        path = os.path.join(self.tmp, "fixes.csv")
        wt.write_fixes_csv(path, trial)
        with open(path, newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), run["n_samples"])
        self.assertTrue(all(row["fix_valid"] == "False" for row in rows))
        self.assertEqual({int(row["n_used"]) for row in rows}, {0})

    def test_available_count_is_independent_of_solver_subset(self):
        def drop_last(anchors, ranges, valid, prior, **kwargs):
            return wt.solve_position(anchors, ranges, valid[:-1] + [False], prior)

        trial = self._run(solver=drop_last, collect_fixes=True, sigma_los=0.0)
        run = trial["results"][0]
        self.assertEqual(run["fix_rate"], 1.0)
        self.assertEqual(run["mean_anchors_available"], 6.0)
        self.assertEqual(run["mean_anchors_used"], 5.0)
        self.assertEqual({f["n_used"] for f in run["fixes"]}, {5})

    def test_robust_solver_noise_free_and_coplanar(self):
        metrics = self._run(
            duration=2.0, sigma_los=0.0, solver="robust")["results"][0]
        self.assertLess(metrics["rmse_xy"], 0.01)
        self.assertLess(metrics["rmse_z"], 0.01)
        self.assertEqual(metrics["solver"], "robust")
        coplanar = _house_with_heights([2.5] * 6)
        metrics = self._run(
            coplanar, static_position=(3.0, 2.5, 2.0),
            solver="robust")["results"][0]
        self.assertEqual(metrics["fix_rate"], 0.0)

    def test_robust_rejects_tilted_plane_when_only_off_plane_anchor_dies(self):
        # z = 1 + x/4 has a full metre of height spread, but the ranges
        # cannot distinguish the tag from its reflection across the plane.
        house = wt.example_house()
        for a, (x, y) in zip(house["anchors"],
                             [(0, 0), (4, 0), (0, 4), (4, 4), (2, 1), (1, 2)]):
            a.update(x=x, y=y, z=1.0 + x / 4.0)
        house["anchors"].append({"id": "A7", "x": 3, "y": 2, "z": 0.3})
        kwargs = dict(solver="robust", duration=1, sigma_los=0.0,
                      static_position=(1.0, 2.0, 1.9), prior=(1.5, 1.5, 1.2))
        observable = self._run(house, **kwargs)["results"][0]
        self.assertEqual(observable["fix_rate"], 1.0)
        self.assertLess(observable["rmse_z_valid"], 0.01)
        ambiguous = self._run(house, dead=[6], **kwargs)["results"][0]
        self.assertEqual(ambiguous["mean_anchors_available"], 6)
        self.assertEqual(ambiguous["fix_rate"], 0.0)
        self.assertIsNone(ambiguous["p95_z_valid"])

    def test_robust_solver_beats_linearized_under_outliers(self):
        kwargs = dict(duration=10.0, rate_hz=5.0, seeds=list(range(5)),
                      sigma_los=0.05, p_out=0.10)
        ls = self._run(**kwargs)["summary"]
        robust = self._run(solver="robust", **kwargs)["summary"]
        self.assertLess(robust["rmse_xy"]["mean"],
                        0.75 * ls["rmse_xy"]["mean"])
        self.assertLess(robust["rmse_z"]["mean"],
                        0.75 * ls["rmse_z"]["mean"])
        self.assertGreaterEqual(robust["fix_rate"]["mean"],
                                ls["fix_rate"]["mean"] - 0.02)

    def test_robust_solver_dead_low_anchor_z(self):
        # The linearized solver's z error with the low anchor dead is
        # mostly solver artefact; the nonlinear refinement must show it.
        kwargs = dict(duration=10.0, rate_hz=5.0, seeds=list(range(5)),
                      sigma_los=0.05, dead=[4])
        ls = self._run(**kwargs)["summary"]
        robust = self._run(solver="robust", **kwargs)["summary"]
        self.assertLess(robust["rmse_z_valid"]["mean"],
                        0.35 * ls["rmse_z_valid"]["mean"])

    def test_channel_knobs_smoke(self):
        result = self._run(
            duration=4.0, seeds=[1, 2], p_nlos=0.2,
            nlos_bias=(0.1, 0.4), bias_anchor=0.02, body=(3.0, 2.5, 0.35),
            p_out=0.05, clock_drift=True, k_el=0.05)
        self.assertTrue(any(w.startswith("body_fixed_obstacle")
                            for w in result["warnings"]))
        self.assertEqual(result["channel"]["nlos_bias"], [0.1, 0.4])
        for metrics in result["results"]:
            self.assertTrue(math.isfinite(metrics["rmse_xy"]))
            self.assertTrue(math.isfinite(metrics["rmse_z"]))

    def test_solve_position_shape_validation(self):
        anchors = self.house["anchors"]
        with self.assertRaises(ValueError):
            wt.solve_position(anchors, [1.0, 2.0], [True, True],
                              [0.0, 0.0, 1.0])
        with self.assertRaises(ValueError):
            wt.solve_position(anchors, [0.0] * 6, [False] * 6,
                              [0.0, 0.0, 1.0], min_anchors=0)
        sol, fixed, _ = wt.solve_position(
            anchors, [0.0] * 6, [False] * 6, [0.0, 0.0, 1.0])
        self.assertFalse(fixed)

    def test_cli_solver_nlos_bias_and_strict_dead(self):
        house_path = os.path.join(self.tmp, "house.json")
        with open(house_path, "w", encoding="utf-8") as handle:
            json.dump(wt.example_house(), handle)
        out_path = os.path.join(self.tmp, "out.json")
        rc = wt.main([
            "--house", house_path, "--duration", "2", "--rate", "2",
            "--seeds", "1", "--solver", "robust",
            "--nlos-bias", "0.1,0.4", "--p-nlos", "0.2",
            "--out", out_path])
        self.assertEqual(rc, 0)
        with open(out_path, encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual(payload["solver"], "robust")
        self.assertEqual(payload["source"], "SIMULADO")
        self.assertEqual(payload["channel"]["nlos_bias"], [0.1, 0.4])
        # Fractional / out-of-range dead indices fail closed (rc=2),
        # they do not truncate or silently no-op.
        for dead in ("1.5", "99", "-1"):
            rc = wt.main([
                "--house", house_path, "--duration", "1", "--rate", "1",
                "--seeds", "1", "--dead", dead, "--out", out_path])
            self.assertEqual(rc, 2, dead)

    def test_real_house_layouts_parse_and_run(self):
        # The shipped layouts under houses/layouts/ must survive the
        # fail-closed parser and a short robust run (regression: they were
        # never exercised by this suite, only synthetic variants).
        import glob
        layouts = sorted(glob.glob(os.path.join(HERE, "houses", "layouts", "*.json")))
        self.assertGreaterEqual(len(layouts), 3)
        for path in layouts:
            house = wt.load_house(path)
            self.assertGreaterEqual(len(house["anchors"]), 4, path)
            result = wt.run_wind_tunnel(
                house, trajectory="static", duration=4.0, rate_hz=5.0,
                seeds=[1], solver="robust")
            self.assertEqual(result["source"], "SIMULADO", path)
            self.assertGreater(result["summary"]["fix_rate"]["mean"], 0.9, path)

    def test_absurd_run_sizes_fail_closed(self):
        house = wt.example_house()
        with self.assertRaises(ValueError):
            wt.generate_trajectory(house, duration=1e9, rate_hz=1e6)
        with self.assertRaises(ValueError):
            wt.run_wind_tunnel(house, duration=10.0, rate_hz=5.0,
                               seeds=wt.MAX_SEEDS + 1)

    def test_write_fixes_csv_requires_fixes(self):
        result = self._run()
        with self.assertRaises(ValueError):
            wt.write_fixes_csv(os.path.join(self.tmp, "fixes.csv"), result)


class WindTunnelSweepTest(unittest.TestCase):
    """Barrido secuencial de anclas (slot TDMA) en el tunel."""

    def test_sweep_ms_zero_is_legacy_and_static_is_unaffected(self):
        house = wt.example_house()
        base = wt.run_wind_tunnel(house, trajectory="walk", duration=10,
                                  rate_hz=5, seeds=[7], sigma_los=0.05)
        zero = wt.run_wind_tunnel(house, trajectory="walk", duration=10,
                                  rate_hz=5, seeds=[7], sigma_los=0.05,
                                  sweep_ms=0.0)
        self.assertEqual(base["results"][0]["rmse_xy"],
                         zero["results"][0]["rmse_xy"])
        still_a = wt.run_wind_tunnel(house, trajectory="static", duration=10,
                                     rate_hz=5, seeds=[7], sigma_los=0.0)
        still_b = wt.run_wind_tunnel(house, trajectory="static", duration=10,
                                     rate_hz=5, seeds=[7], sigma_los=0.0,
                                     sweep_ms=33.0)
        self.assertAlmostEqual(still_a["results"][0]["rmse_xy"],
                               still_b["results"][0]["rmse_xy"], places=9)

    def test_sweep_ms_adds_motion_skew_without_noise(self):
        house = wt.example_house()
        errs = {}
        for sweep in (0.0, 33.0, 132.0):
            res = wt.run_wind_tunnel(house, trajectory="walk", duration=20,
                                     rate_hz=10, seeds=[7], sigma_los=0.0,
                                     speed=1.0, sweep_ms=sweep)
            errs[sweep] = res["results"][0]["rmse_xy"]
            self.assertEqual(res["channel"]["sweep_ms"], sweep)
        self.assertLess(errs[0.0], 0.01)
        self.assertGreater(errs[33.0], errs[0.0])
        self.assertGreater(errs[132.0], errs[33.0])
        with self.assertRaises(ValueError):
            wt.run_wind_tunnel(house, trajectory="walk", duration=2,
                               rate_hz=5, seeds=[7], sweep_ms=-1.0)

if __name__ == "__main__":
    unittest.main()
