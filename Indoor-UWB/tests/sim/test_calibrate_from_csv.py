#!/usr/bin/env python3
"""Synthetic calibration regression tests. No hardware accuracy claim."""
import csv, json, math, tempfile, unittest
from pathlib import Path
from calibrate_from_csv import fit, load_rows

A = [(0,0,0),(0,6,2),(5,6,0),(10,6,2),(10,0,0),(5,0,2)]
P = (3.2,2.1,1.3)
B = [-.1,.03,.2,-.04,.07,.13]

class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name)/'capture.csv'
    def tearDown(self):
        self.tmp.cleanup()
    def write(self, rows):
        with self.p.open('w',newline='') as f:
            w=csv.writer(f);w.writerow([f'anchor_{i}_dist' for i in range(1,7)]);w.writerows(rows)
    def ranges(self):
        return [math.dist(P,a)+b for a,b in zip(A,B)]
    def test_known_xyz_recovers_biases(self):
        self.write([self.ranges()]*50)
        r=fit(self.p,A,fix_pos=P)
        for actual,expected in zip(r['bias_anchor'],B):self.assertAlmostEqual(actual,expected,places=4)
        json.dumps(r,allow_nan=False)
    def test_known_xyz_half_fit_uses_reference(self):
        self.write([self.ranges()]*50)
        r=fit(self.p,A,fix_pos=P)
        self.assertLess(r['quality']['xval_rms_con'],.001)
    def test_empty_fails(self):
        self.write([])
        with self.assertRaises(SystemExit):fit(self.p,A)
    def test_nonfinite_not_measurements(self):
        self.write([[float('inf'),float('nan'),None,'bad',0,-1]])
        with self.assertRaises(SystemExit):load_rows(self.p)
    def test_single_row_no_xval_claim(self):
        self.write([self.ranges()])
        r=fit(self.p,A,fix_pos=P)
        self.assertIsNone(r['quality']['xval_rms_sin'])
        self.assertFalse(r['quality']['calibration_recommended'])
        json.dumps(r,allow_nan=False)
    def test_conflicting_or_nonfinite_reference_fails(self):
        self.write([self.ranges()]*2)
        for kw in [{'fix_pos':P,'fix_z':1},{'fix_z':float('nan')},{'fix_pos':[0,0,float('inf')]}]:
            with self.assertRaises(ValueError):fit(self.p,A,**kw)

if __name__=='__main__':unittest.main()
