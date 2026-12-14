#!/usr/bin/env python3
"""Tests del banco reproducible del tunel de viento UWB (SIMULADO).

Comprueban etiqueta, finitud de metricas, determinismo y la guarda de
regresion contra el baseline committed. No son validacion en hardware.
"""
import copy
import json
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel as wt
import wind_tunnel_bench as bench


class BenchGeometryTest(unittest.TestCase):
    @staticmethod
    def _house():
        # z = 1 + x/4: un metro de desnivel no basta para distinguir
        # el tag de su reflejo. Solo la septima ancla sale de ese plano.
        house = wt.example_house()
        house["anchors"] = [(x, y, 1 + x / 4) for x, y in
                            [(0, 0), (4, 0), (0, 4), (4, 4), (2, 1), (1, 2)]]
        house["anchors"].append((3, 2, 0.3))
        return wt.normalize_house(house)

    def _trial(self, variant, seed, **channel):
        house = self._house()
        trajectory = wt.generate_trajectory(
            house, kind="static", duration=1, rate_hz=5,
            static_position=(1, 2, 1.9))
        solver = bench.variants()[variant].solver_factory()
        result = wt.run_seed(house, trajectory, seed=seed, solver=solver,
                             prior=(1.5, 1.5, 1.2), collect_fixes=True, **channel)
        return result, bench.compute_metrics(result["fixes"], "static", 1)

    def test_tilted_plane_outage_and_positive_control(self):
        for variant in bench.STRESS_VARIANTS:
            for seed in bench.MATRIX_SEEDS:
                for sigma in (0.0, 0.01):
                    with self.subTest(variant=variant, seed=seed, sigma=sigma):
                        _, live = self._trial(variant, seed, sigma_los=sigma)
                        self.assertEqual(live["n_fixes"], 5)
                        self.assertLess(live["rmse_z"], 0.05 if sigma else 0.01)
                        run, lost = self._trial(
                            variant, seed, sigma_los=sigma, dead=[6])
                        self.assertEqual(run["mean_anchors_available"], 6)
                        self.assertEqual(lost["n_fixes"], 0)
                        self.assertEqual(lost["mean_anchors_used"], 0)
                        self.assertIsNone(lost["rmse_z"])

    def test_old_range_and_last_fix_are_not_a_new_measurement(self):
        anchors = np.asarray(self._house()["anchors"])
        ranges = np.linalg.norm(anchors - (1, 2, 1.9), axis=1)
        for variant in bench.STRESS_VARIANTS:
            with self.subTest(variant=variant):
                solver = bench.variants()[variant].solver_factory()
                live, ok, _ = solver(anchors, ranges, [True] * 7, (1.5, 1.5, 1.2))
                self.assertTrue(ok)
                # El rango sigue en memoria, pero A7 no respondio en este ciclo.
                held, ok, _ = solver(anchors, ranges, [True] * 6 + [False], live)
                self.assertFalse(ok)
                np.testing.assert_array_equal(held, live)
                recovered, ok, n_used = solver(anchors, ranges, [True] * 7, held)
                self.assertTrue(ok)
                self.assertEqual(n_used, 7)
                np.testing.assert_allclose(recovered, (1, 2, 1.9), atol=0.01)

    def test_inlier_refit_cannot_rely_on_a_rejected_anchor(self):
        for variant in ("robust_cauchy", "robust_gated", "rssi_weighted"):
            with self.subTest(variant=variant):
                # La septima responde pero queda fuera del subconjunto.
                run, metrics = self._trial(
                    variant, 11, sigma_los=0, bias_anchor=[0] * 6 + [1])
                self.assertEqual(run["mean_anchors_available"], 7)
                self.assertEqual(metrics["n_fixes"], 0)
                self.assertEqual(metrics["mean_anchors_used"], 0)

    def test_refit_counts_only_its_observable_subset(self):
        for variant in bench.STRESS_VARIANTS:
            with self.subTest(variant=variant):
                # Se descarta la primera: aun hay seis anclas no coplanares.
                run, metrics = self._trial(
                    variant, 11, sigma_los=0, bias_anchor=[5] + [0] * 6)
                self.assertEqual(run["mean_anchors_available"], 7)
                self.assertEqual(metrics["n_fixes"], 5)
                self.assertLess(metrics["rmse_z"], 0.01)
                self.assertEqual({f["n_used"] for f in run["fixes"]}, {6})
                self.assertEqual(metrics["mean_anchors_used"], 6)

    def test_refit_needs_four_ranges_even_when_the_seed_had_four(self):
        for variant in ("robust_cauchy", "robust_gated"):
            with self.subTest(variant=variant):
                kwargs = dict(sigma_los=0, dead=[3, 4, 5])
                _, live = self._trial(variant, 11, **kwargs)
                self.assertEqual(live["n_fixes"], 5)
                self.assertEqual(live["mean_anchors_used"], 4)
                run, lost = self._trial(
                    variant, 11, bias_anchor=[0] * 6 + [1], **kwargs)
                self.assertEqual(run["mean_anchors_available"], 4)
                self.assertEqual(lost["n_fixes"], 0)
                self.assertIsNone(lost["rmse_z"])

    def test_jump_gate_uses_the_count_of_the_accepted_linear_fix(self):
        anchors = np.asarray(self._house()["anchors"])
        ranges = np.linalg.norm(anchors - (1, 2, 1.9), axis=1)
        ranges[0] += 1
        valid = [True] * 7
        prior = (1.5, 1.5, 1.2)
        linear, ok, _ = wt.solve_position(anchors, ranges, valid, prior)
        self.assertTrue(ok)
        solver = bench.GatedCauchySolver(gate_m=0.1)
        warm, ok, _ = solver(anchors, np.linalg.norm(anchors - linear, axis=1),
                             valid, prior)
        self.assertTrue(ok)
        # Cauchy descarta A1 y salta mas de 10 cm; la puerta acepta LS.
        fitted, ok, n_used = solver(anchors, ranges, valid, warm)
        self.assertTrue(ok)
        np.testing.assert_allclose(fitted, linear, atol=1e-8)
        self.assertEqual(n_used, 7)


class WindTunnelBenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = bench.run_matrix("baseline", **bench.QUICK)

    def test_label_and_matrix_are_simulated(self):
        self.assertIn("SIMULADO", self.report["label"])
        self.assertIn("no es placa", self.report["label"])
        self.assertEqual(self.report["generator"], bench.GENERATOR)
        matrix = self.report["matrix"]
        self.assertEqual(matrix["houses"], list(bench.HOUSE_NAMES))
        self.assertEqual(matrix["trajectories"], ["static", "walk", "fall"])
        self.assertEqual(matrix["rates_hz"], [2.0, 5.0])
        self.assertEqual(matrix["seeds"], [11, 22, 33])
        expected = 3 * 3 * 2 * 3
        self.assertEqual(len(self.report["runs"]), expected)
        self.assertEqual(len(self.report["cells"]), 3 * 3 * 2)
        json.dumps(self.report, allow_nan=False, sort_keys=True)

    def test_metrics_are_finite_and_consistent(self):
        for run in self.report["runs"]:
            metrics = run["metrics"]
            self.assertGreater(metrics["n_samples"], 0)
            self.assertGreaterEqual(metrics["n_fixes"], 0)
            self.assertLessEqual(metrics["n_fixes"], metrics["n_samples"])
            self.assertGreaterEqual(metrics["fix_rate"], 0.0)
            self.assertLessEqual(metrics["fix_rate"], 1.0)
            self.assertAlmostEqual(
                metrics["fix_rate"],
                metrics["n_fixes"] / metrics["n_samples"],
                places=12)
            for key in ("rmse_xy_all", "rmse_z_all", "cep95_xy",
                        "p95_abs_z"):
                value = metrics[key]
                self.assertIsNotNone(value, key)
                self.assertTrue(math.isfinite(value), key)
                self.assertGreaterEqual(value, 0.0, key)
            if metrics["n_fixes"]:
                for key in ("rmse_xy", "rmse_z", "cep95_xy", "bias_z"):
                    self.assertTrue(math.isfinite(metrics[key]), key)
                self.assertGreaterEqual(metrics["outlier_frac_xy_gt_1m"], 0.0)
                self.assertLessEqual(metrics["outlier_frac_xy_gt_1m"], 1.0)
            else:
                self.assertIsNone(metrics["rmse_xy"])
                self.assertIsNone(metrics["rmse_z"])
        low_z_runs = [run for run in self.report["runs"]
                      if run["trajectory"] == "fall"]
        self.assertTrue(low_z_runs)
        for run in low_z_runs:
            self.assertIsNotNone(run["metrics"]["fall_settle_s"])

    def test_same_seeds_are_deterministic(self):
        again = bench.run_matrix("baseline", **bench.QUICK)
        first = json.dumps(bench._strip_runs(self.report), sort_keys=True)
        second = json.dumps(bench._strip_runs(again), sort_keys=True)
        self.assertEqual(first, second)

    def test_no_regression_against_committed_baseline(self):
        self.assertTrue(
            os.path.isfile(bench.BASELINE_PATH),
            f"falta baseline committed: {bench.BASELINE_PATH}")
        with open(bench.BASELINE_PATH, "r", encoding="utf-8") as handle:
            baseline = json.load(handle)
        self.assertIn("SIMULADO", baseline["label"])
        problems = bench.check_against_baseline(self.report, baseline)
        self.assertEqual(problems, [], "\n".join(problems[:12]))

    def test_robust_cauchy_stress_is_not_worse(self):
        kwargs = dict(
            houses=("es_t2_65",),
            trajectories=("static", "walk", "fall", "lie"),
            rates_hz=(5.0,),
            seeds=(11, 22),
        )
        base = bench.run_matrix(
            "baseline", profile=bench.STRESS_PROFILE, **kwargs)
        cauchy = bench.run_matrix(
            "robust_cauchy", profile=bench.STRESS_PROFILE, **kwargs)
        gated = bench.run_matrix(
            "robust_gated", profile=bench.STRESS_PROFILE, **kwargs)
        base_overall = base["overall"]
        cauchy_overall = cauchy["overall"]
        self.assertLess(cauchy_overall["rmse_xy_all"]["mean"],
                        base_overall["rmse_xy_all"]["mean"])
        self.assertLessEqual(cauchy_overall["rmse_z_all"]["mean"],
                             base_overall["rmse_z_all"]["mean"])
        self.assertGreaterEqual(cauchy_overall["fix_rate"]["mean"],
                                base_overall["fix_rate"]["mean"])
        self.assertLessEqual(
            cauchy_overall["outlier_frac_xy_gt_1m"]["mean"],
            base_overall["outlier_frac_xy_gt_1m"]["mean"] + 0.01)
        gated_overall = gated["overall"]
        self.assertLessEqual(
            gated_overall["outlier_frac_xy_gt_1m"]["mean"],
            cauchy_overall["outlier_frac_xy_gt_1m"]["mean"] + 1e-9)
        self.assertLessEqual(gated_overall["rmse_xy_all"]["mean"],
                             base_overall["rmse_xy_all"]["mean"])

    def test_check_rejects_empty_report_against_full_baseline(self):
        with open(bench.BASELINE_PATH, "r", encoding="utf-8") as handle:
            baseline = json.load(handle)
        self.assertEqual(len(baseline["cells"]), 45)
        for empty in ({}, {"cells": {}}):
            with self.subTest(empty=empty):
                report = {"matrix": baseline["matrix"], **empty}
                problems = bench.check_against_baseline(report, baseline)
                self.assertEqual(len(problems), 1)
                self.assertIn("sin celdas", problems[0])

    def test_check_requires_exactly_the_cells_selected_by_report(self):
        # El baseline admite celdas adicionales, no el informe de --quick.
        with open(bench.BASELINE_PATH, "r", encoding="utf-8") as handle:
            baseline = json.load(handle)
        cells = self.report["cells"].copy()
        missing = next(iter(cells))
        del cells[missing]
        extra = min(baseline["cells"].keys() - self.report["cells"].keys())
        cells[extra] = baseline["cells"][extra]
        report = dict(self.report, cells=cells)
        problems = bench.check_against_baseline(report, baseline)
        self.assertCountEqual(problems, [
            f"{missing}: falta en informe",
            f"{extra}: fuera de la matriz del informe",
        ])

    def test_check_does_not_pass_without_comparable_metrics(self):
        # Un recorte declarado de una celda es valido, incluso con tasa entera.
        selection = dict(houses=["es_t2_65"], trajectories=["static"],
                         rates_hz=[2])
        cell = "es_t2_65/static/2.0"
        report = {"matrix": selection, "cells": {cell: self.report["cells"][cell]}}
        self.assertEqual(bench.check_against_baseline(report, self.report), [])
        self.assertTrue(bench.check_against_baseline(report, {"cells": {}}))
        self.assertTrue(bench.check_against_baseline(
            dict(report, matrix={}), self.report))
        self.assertTrue(bench.check_against_baseline(
            dict(report, matrix=dict(selection, houses=[])), self.report))
        empty = dict(report, cells={cell: {}})
        self.assertEqual(bench.check_against_baseline(empty, empty),
                         [f"{cell}: sin metricas comparables"])

    def test_check_detects_regression_and_missing_cells(self):
        baseline = json.loads(
            json.dumps(bench._strip_runs(self.report), sort_keys=True))
        self.assertEqual(
            bench.check_against_baseline(self.report, baseline), [])
        regressed_report = copy.deepcopy(self.report)
        cell = next(iter(regressed_report["cells"]))
        regressed_report["cells"][cell]["rmse_xy_all"]["mean"] *= 2.0
        problems = bench.check_against_baseline(regressed_report, baseline)
        self.assertTrue(any("rmse_xy_all" in problem for problem in problems))
        missing = copy.deepcopy(baseline)
        missing["cells"].pop(cell)
        problems = bench.check_against_baseline(self.report, missing)
        self.assertTrue(any("falta en baseline" in problem
                            for problem in problems))


if __name__ == "__main__":
    unittest.main()
