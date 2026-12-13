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

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel_bench as bench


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
