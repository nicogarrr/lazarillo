#!/usr/bin/env python3
"""Tests de la auditoria de huecos del tunel UWB (SIMULADO)."""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel_audit as audit


class WindTunnelAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit.run_matrix(
            houses=("es_t2_65",),
            trajectories=("static", "walk", "fall"),
            rates_hz=(5.0,),
            seeds=(11,),
            profiles=("nominal", "stress"),
            outages=audit.OUTAGES)

    def _group(self, profile, outage):
        return self.report["by_profile_outage"][f"{profile}/{outage}"]

    def test_label_and_matrix_are_simulated(self):
        self.assertIn("SIMULADO", self.report["label"])
        self.assertIn("no es firmware", self.report["label"])
        self.assertEqual(self.report["generator"], audit.GENERATOR)
        matrix = self.report["matrix"]
        self.assertEqual(matrix["houses"], ["es_t2_65"])
        self.assertEqual(matrix["trajectories"], ["static", "walk", "fall"])
        self.assertEqual(matrix["outages"], list(audit.OUTAGES))
        self.assertTrue(matrix["single_tag"])
        expected = 1 * 3 * 1 * 1 * 2 * len(audit.OUTAGES)
        self.assertEqual(len(self.report["runs"]), expected)
        json.dumps(self.report, allow_nan=False, sort_keys=True)

    def test_metrics_are_finite_or_explicitly_absent(self):
        allowed_none = {
            "n_samples", "n_fixes", "fix_rate",
            "tff_s", "rmse_xy", "rmse_xy_all", "rmse_z", "rmse_z_all",
            "cep95_xy", "cep95_3d", "bias_z", "p95_abs_z",
            "lowz_absz_p95", "outlier_frac_xy_gt_1m",
            "outlier_frac_xy_gt_1m_all", "outlier_frac_xy_gt_2m",
            "mean_anchors_used", "dop_z_mean", "dop_z_p95",
            "dop_z_gt2_frac", "z_abs_err_dop_gt2_p95",
            "fall_settle_s", "reacq_p95_s", "reacq_mean_s",
            "gap_total_p95_s", "burst_recovered_frac",
            "first_fix_after_burst_xy_mean",
            "first_fix_after_burst_z_mean", "gap_p95_s",
        }
        for run in self.report["runs"]:
            metrics = run["metrics"]
            self.assertEqual(set(metrics), allowed_none)
            for key, value in metrics.items():
                if value is None:
                    continue
                self.assertTrue(math.isfinite(float(value)), key)
                if key != "bias_z":
                    self.assertGreaterEqual(float(value), 0.0, key)
            self.assertLessEqual(metrics["n_fixes"], metrics["n_samples"])
            self.assertGreaterEqual(metrics["fix_rate"], 0.0)
            self.assertLessEqual(metrics["fix_rate"], 1.0)

    def test_same_seed_is_deterministic(self):
        first = audit.run_case(
            "es_t2_65", "walk", 5.0, 11, "stress", "burst_all")
        second = audit.run_case(
            "es_t2_65", "walk", 5.0, 11, "stress", "burst_all")
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True))

    def test_burst_all_costs_fix_rate_and_reports_gap(self):
        base = self._group("nominal", "none")
        burst = self._group("nominal", "burst_all")
        self.assertLess(burst["fix_rate"]["mean"],
                        base["fix_rate"]["mean"])
        self.assertGreaterEqual(burst["gap_total_p95_s"]["mean"],
                                audit.BURST_SECONDS - 0.2)
        self.assertEqual(burst["burst_recovered_frac"]["mean"], 1.0)
        self.assertLessEqual(burst["reacq_p95_s"]["mean"], 0.25)

    def test_single_low_anchor_outage_is_not_total_outage(self):
        burst_all = self._group("nominal", "burst_all")
        burst_low = self._group("nominal", "burst_low")
        self.assertGreater(burst_low["fix_rate"]["mean"],
                           burst_all["fix_rate"]["mean"])
        self.assertGreater(burst_low["dop_z_p95"]["mean"], 1.0)

    def test_one_fix_cannot_recover_two_bursts(self):
        # A 1 Hz se inyectan cortes [3, 5) y [7.2, 9.2). Con esta semilla
        # no hay fix entre cortes; el de t=10 solo corresponde al segundo.
        for house in audit.HOUSE_NAMES:
            with self.subTest(house=house):
                run = audit.run_case(house, "fall", 1, 38, "stress", "burst_all")
                metrics = run["metrics"]
                self.assertEqual(metrics["burst_recovered_frac"], 0.5)
                self.assertEqual(metrics["reacq_mean_s"], 0.0)
                self.assertEqual(metrics["reacq_p95_s"], 0.0)
                self.assertEqual(metrics["gap_total_p95_s"], 2.0)

    def test_fix_inside_next_partial_outage_is_not_a_recovery(self):
        # Durante la segunda ventana se sigue fijando en t=8 y t=9.
        # Ninguno recupera la primera. El siguiente fix es t=11.
        run = audit.run_case("es_t2_65", "fall", 1, 63, "stress", "burst_low")
        metrics = run["metrics"]
        self.assertEqual(metrics["burst_recovered_frac"], 0.5)
        self.assertEqual(metrics["reacq_mean_s"], 1.0)
        self.assertEqual(metrics["gap_total_p95_s"], 3.0)

    def test_last_eligible_cycle_and_no_recovery(self):
        # El ciclo t=7 aun precede al segundo corte, que empieza en 7.2.
        live = audit.run_case("es_t2_65", "fall", 1, 2, "stress", "burst_all")
        self.assertEqual(live["metrics"]["burst_recovered_frac"], 1.0)
        self.assertEqual(live["metrics"]["reacq_mean_s"], 1.0)
        lost = audit.run_case("es_t2_65", "fall", 1, 424, "stress", "burst_all")
        self.assertEqual(lost["metrics"]["burst_recovered_frac"], 0.0)
        for key in ("reacq_mean_s", "reacq_p95_s", "gap_total_p95_s",
                    "first_fix_after_burst_xy_mean", "first_fix_after_burst_z_mean"):
            self.assertIsNone(lost["metrics"][key])

    def test_missing_low_anchor_degrades_vertical_geometry(self):
        base = self._group("nominal", "none")
        missing = self._group("nominal", "low_missing")
        self.assertLess(missing["fix_rate"]["mean"],
                        base["fix_rate"]["mean"])
        self.assertGreater(missing["dop_z_p95"]["mean"],
                           base["dop_z_p95"]["mean"])

    def test_used_anchors_exclude_rejected_samples(self):
        # With one anchor offline, every accepted fix can use at most
        # five anchors; a retained prior contributes zero.
        n_online = len(audit.load_house("es_t2_65")["anchors"]) - 1
        for run in self.report["runs"]:
            if run["outage"] == "low_missing":
                m = run["metrics"]
                self.assertLessEqual(m["mean_anchors_used"],
                                     n_online * m["fix_rate"] + 1e-12)

    def test_fall_settles_nominal_and_stress(self):
        for profile in ("nominal", "stress"):
            run = next(
                item for item in self.report["runs"]
                if item["trajectory"] == "fall"
                and item["profile"] == profile
                and item["outage"] == "none")
            self.assertIsNotNone(run["metrics"]["fall_settle_s"])
            self.assertGreaterEqual(run["metrics"]["fall_settle_s"], 0.0)

    def test_summary_mentions_simulation_and_limits(self):
        text = audit.summary_markdown(self.report)
        self.assertIn("SIMULADO", text)
        self.assertIn("no hay SPI", text)
        self.assertIn("multi-tag", text)


if __name__ == "__main__":
    unittest.main()
