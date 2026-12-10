#!/usr/bin/env python3
"""Tests de los simuladores E3c y E4/E5 (etiquetados SIMULATED).

No son campanas reales: solo comprueban que el software compara geometria
dos-alturas vs coplanar y que el advisory CSI no suprime avisos.
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


e3c = _load("run_e3c_sim")
e4e5 = _load("run_e4e5_sim")


class E3cTest(unittest.TestCase):
    def test_mixed_heights_beat_coplanar_for_z(self):
        result = e3c.run_e3c(duration=8.0, rate_hz=2.0, seeds=[0], z=2.0,
                             sigma_los=0.0)
        mixed = result["mixed_heights"]["summary"]
        cop = result["coplanar"]["summary"]
        self.assertIn("SIMULATED", result["label"])
        self.assertGreater(mixed["fix_rate"]["mean"], 0.9)
        self.assertEqual(cop["fix_rate"]["mean"], 0.0)  # z coplanar no resoluble
        self.assertLess(mixed["rmse_z"]["mean"], cop["rmse_z"]["mean"])
        self.assertTrue(result["reading"]["mixed_better_rmse_z"])
        self.assertEqual(result["mixed_heights"]["z_span_m"] > 0.1, True)
        json.dumps(result, allow_nan=False)


class E4E5Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = e4e5.run_e4e5(duration=70.0, rate_hz=1.0, seed=0,
                                   sigma_los=0.0)

    def test_label_and_evidence(self):
        self.assertEqual(self.result["evidence"], "SIMULATED")
        self.assertIn("SIMULATED", self.result["label"])
        self.assertEqual(self.result["csi"]["source"], "SYNTHETIC_1HZ")

    def test_csi_never_suppresses_alarms(self):
        self.assertTrue(self.result["e5"]["alarms_equal_all_scenarios"])
        self.assertFalse(self.result["e5"]["any_suppressed_alarm"])
        self.assertEqual(self.result["uwb_only"]["final_state"], "AVISO")
        for name, comparison in self.result["csi"]["scenarios"].items():
            self.assertTrue(comparison["alarms_equal_to_uwb_only"], name)
            self.assertEqual(comparison["suppressed_alarms"], 0, name)

    def test_priorities_differ_without_changing_alarms(self):
        scenarios = self.result["csi"]["scenarios"]
        self.assertIn("POR_VERIFICAR", scenarios["empty_still"]["advisory_priorities"])
        self.assertIn("CONFIRMADA_PRESENCIA",
                      scenarios["present_still"]["advisory_priorities"])

    def test_csi_freshness_uses_its_own_window(self):
        fresh = self.result["e4"]["freshness"]["empty_still"]
        self.assertEqual(fresh["window_ms"], 2000)
        self.assertEqual(fresh["rate_hz"], 1.0)
        self.assertEqual(fresh["fresh_fraction"], 1.0)
        gap = self.result["e4"]["freshness"]["csi_gap"]
        self.assertLess(gap["fresh_fraction"], 1.0)
        self.assertGreater(gap["max_gap_s"], 2.0)

    def test_json_is_strict(self):
        json.dumps(self.result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
