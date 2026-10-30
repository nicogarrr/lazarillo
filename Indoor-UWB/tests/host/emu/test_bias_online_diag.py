import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
import numpy as np

spec = importlib.util.spec_from_file_location('diag', Path(__file__).with_name('bias_online_diag.py'))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

class ParserGuards(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'dump.txt'
            p.write_text(text)
            with contextlib.redirect_stderr(io.StringIO()):
                return d.load(p)
    def reject(self, text):
        with self.assertRaises(SystemExit) as e:
            self.load(text)
        self.assertEqual(e.exception.code,2)
    def test_valid(self):
        a,s = self.load('SCEN S1 estatico AFTER\nANCHOR 0 1 2 3\nFIX 0 1 1 1 1 1 1 0:2\n')
        self.assertEqual(a[0].tolist(),[1,2,3])
        self.assertEqual(len(s[0]['fix']),1)
    def test_blank(self): self.reject('\n')
    def test_unknown(self): self.reject('BOGUS\n')
    def test_anchor_duplicate(self): self.reject('ANCHOR 0 1 2 3\nANCHOR 0 1 2 3\n')
    def test_anchor_index(self): self.reject('ANCHOR 6 1 2 3\n')
    def test_anchor_noninteger(self): self.reject('ANCHOR x 1 2 3\n')
    def test_anchor_nonfinite(self): self.reject('ANCHOR 0 nan 2 3\n')
    def test_fix_before_scenario(self): self.reject('FIX 0 1 1 1 1 1 1 0:2\n')
    def test_scenario_duplicate(self): self.reject('SCEN A\nSCEN A\n')
    def test_fix_nonfinite(self): self.reject('SCEN A\nFIX 0 inf 1 1 1 1 1 0:2\n')
    def test_distance_duplicate(self): self.reject('SCEN A\nFIX 0 1 1 1 1 1 1 0:2 0:3\n')
    def test_distance_badpair(self): self.reject('SCEN A\nFIX 0 1 1 1 1 1 1 bad\n')
    def test_time_order(self): self.reject('SCEN A\nFIX 2 1 1 1 1 1 1 0:2\nFIX 1 1 1 1 1 1 1 0:2\n')
    def test_zero_geometry(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            d.residuals([(0,np.zeros(3),{0:1})],np.zeros((6,3)))

class CliGuards(unittest.TestCase):
    def case(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            cmd=[sys.executable,str(Path(__file__).with_name('bias_online_diag.py')),
                 '--inputs',tmp+'/s*.txt','--out-tabla',tmp+'/t.txt','--out-holdout',tmp+'/h.txt']+extra
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,2,r.stderr)
            self.assertFalse(Path(tmp+'/t.txt').exists())
    def test_empty(self): self.case([])
    def test_overlap(self): self.case(['--semillas-test','0,200'])
    def test_duplicate(self): self.case(['--semillas-train','0,0'])
    def test_noncanonical(self): self.case(['--semillas-train','00,100'])
    def test_outofrange(self): self.case(['--semillas-train','100001,100'])

if __name__=='__main__': unittest.main()
