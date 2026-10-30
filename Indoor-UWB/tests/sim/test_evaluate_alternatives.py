"""Fail-closed firmware comparison contract, simulated subprocess output."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from evaluate_alternatives import run_firmware

class Contract(unittest.TestCase):
    cycles = [([1.]*6, [-60.]*6, [True]*6)]
    def call(self, text, rc=0):
        with patch('evaluate_alternatives.subprocess.run', return_value=SimpleNamespace(returncode=rc,stdout=text,stderr='test')):
            return run_firmware('mock', self.cycles)
    def test_fix_valid(self):
        self.assertTrue(np.isnan(self.call('RESET_OK\n1,2,3,0,0,0,0,0,0')[0]).all())
        self.assertEqual(self.call('BIAS_OK\n1,2,3,1,0,0,0,0,0'), [[1.,2.,3.]])
    def test_rc(self):
        with self.assertRaises(SystemExit): self.call('',3)
    def test_fields(self):
        with self.assertRaises(SystemExit): self.call('1,2,3')
    def test_count(self):
        with self.assertRaises(SystemExit): self.call('RESET_OK')
if __name__ == '__main__': unittest.main()
