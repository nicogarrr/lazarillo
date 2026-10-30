#!/usr/bin/env python3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
SCRIPT = Path(__file__).with_name('summarize_fall_stress.py')

class StressSummary(unittest.TestCase):
    def run_case(self, text, seeds=1):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'fixes.txt'
            p.write_text(text)
            return subprocess.run([sys.executable, str(SCRIPT), str(p), '--seeds', str(seeds)], capture_output=True, text=True)
    def fixture(self):
        return ''.join(f'{n} 1 {t} 1 1 1\n' for n in ('fall','slowfall','lie','pick','sitfast','sleepfloor','droptag') for t in (16,17,18))
    def test_valid(self):
        r = self.run_case(self.fixture())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('slowfall   TP 0/1', r.stdout)
        self.assertIn('sleepfloor FP 0/1', r.stdout)
    def test_nonfinite(self):
        self.assertEqual(self.run_case(self.fixture().replace('1 1 1','nan 1 1',1)).returncode,2)
    def test_missing_scenario(self):
        self.assertEqual(self.run_case('fall 1 16 1 1 1\n').returncode,2)
    def test_seed_mismatch(self):
        self.assertEqual(self.run_case(self.fixture(),2).returncode,2)
    def test_timestamp_order(self):
        self.assertEqual(self.run_case(self.fixture()+'fall 1 17 1 1 1\n').returncode,2)
    def test_empty(self):
        self.assertEqual(self.run_case('').returncode,2)
    def test_malformed(self):
        self.assertEqual(self.run_case('bad row').returncode,2)
    def test_negative_seed(self):
        self.assertEqual(self.run_case(self.fixture().replace('fall 1', 'fall -3')).returncode, 2)
    def test_seed_limit(self):
        self.assertEqual(self.run_case(self.fixture(),1001).returncode,2)

if __name__ == '__main__': unittest.main()
