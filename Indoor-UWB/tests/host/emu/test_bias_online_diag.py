import contextlib
import importlib.util
import io
import json
import math
import os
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


class CellIntegrity(unittest.TestCase):
    ANCH = np.array([[0,0,0],[10,0,1],[10,7,2],[0,7,1],[5,3.5,3],[2,6,0.5]], float)
    def fx(self, n, drop=None):
        out = []
        for k in range(n):
            pos = np.array([5+0.6*math.cos(k*0.3), 3.5+0.6*math.sin(k*0.3), 1.2+0.01*(k%7)])
            dd = {i: float(np.linalg.norm(pos-a))+0.1 for i, a in enumerate(self.ANCH) if i != drop}
            out.append((1000*k, pos, dd))
        return out
    def reject(self, fn, *args):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            fn(*args)
        self.assertEqual(e.exception.code, 2)
    def test_ok(self):
        R, U = d.residuals(self.fx(200), self.ANCH)
        d.check_scenario('S1 estatico', R, '<test>')
        self.assertTrue(np.isfinite(d.sensitivity(R, U)).all())
    def test_truncated_dump(self):
        R, _ = d.residuals(self.fx(100), self.ANCH)
        self.reject(d.check_scenario, 'S1 estatico', R, '<test>')
    def test_anchor_never_responds(self):
        R, _ = d.residuals(self.fx(200, drop=5), self.ANCH)
        self.reject(d.check_scenario, 'S1 estatico', R, '<test>')
    def test_degenerate_geometry(self):
        anch = np.array([[0,0,0],[10,0,0],[20,0,0],[-5,0,0],[15,0,0],[25,0,0]], float)
        fx = []
        for k in range(200):
            pos = np.array([1.0+0.1*k, 1e-6, 0.0])
            fx.append((1000*k, pos, {i: float(np.linalg.norm(pos-a))+0.1 for i, a in enumerate(anch)}))
        R, U = d.residuals(fx, anch)
        self.reject(d.sensitivity, R, U)

class WriteOutputs(unittest.TestCase):
    def test_ok_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            t, h = Path(tmp)/'t.txt', Path(tmp)/'h.txt'
            d.write_outputs(['tabla', 'holdout'], [str(t), str(h)])
            self.assertEqual(t.read_text(), 'tabla')
            self.assertEqual(h.read_text(), 'holdout')
            self.assertTrue(Path(str(t)+'.manifest').exists())
            d.verify_outputs([str(t), str(h)])  # sin SystemExit
    def test_no_partial_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)/'t.txt'
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                d.write_outputs(['tabla', 'holdout'], [str(t), str(Path(tmp)/'noexiste'/'h.txt')])
            self.assertEqual(e.exception.code, 2)
            self.assertFalse(t.exists())
            self.assertFalse(Path(str(t)+'.manifest').exists())
            self.assertEqual(list(Path(tmp).glob('.bias_diag_*')), [])
    def test_second_rename_failure_keeps_previous_and_invalidates(self):
        # Inyeccion de fallo en el 2o rename: el holdout anterior se conserva,
        # la tabla queda nueva SIN commit y el manifest obsoleto invalida ambas.
        with tempfile.TemporaryDirectory() as tmp:
            t, h = str(Path(tmp)/'t.txt'), str(Path(tmp)/'h.txt')
            d.write_outputs(['tabla1', 'holdout1'], [t, h])
            real_replace = os.replace
            calls = {'n': 0}
            def boom(a, b):
                calls['n'] += 1
                if calls['n'] == 2:
                    raise OSError('inyectado: segundo rename')
                return real_replace(a, b)
            try:
                os.replace = boom
                with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                    d.write_outputs(['tabla2', 'holdout2'], [t, h])
                self.assertEqual(e.exception.code, 2)
            finally:
                os.replace = real_replace
            self.assertEqual(Path(h).read_text(), 'holdout1')  # resultados anteriores conservados
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                d.verify_outputs([t, h])   # manifest obsoleto -> AMBAS invalidas
            self.assertEqual(e.exception.code, 2)
            self.assertEqual(list(Path(tmp).glob('.bias_diag_*')), [])
    def test_missing_manifest_invalidates_both(self):
        with tempfile.TemporaryDirectory() as tmp:
            t, h = str(Path(tmp)/'t.txt'), str(Path(tmp)/'h.txt')
            Path(t).write_text('tabla'); Path(h).write_text('holdout')
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                d.verify_outputs([t, h])
            self.assertEqual(e.exception.code, 2)

class ManifestGuards(unittest.TestCase):
    def test_malformed(self):
        for payload in [[], None, 1, {}, {'version': 1, 'tool': 'wrong', 'outputs': []},
                        {'version': 1, 'tool': 'bias_online_diag.py', 'outputs': [None,None]}]:
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as tmp:
                t,h = str(Path(tmp)/'t'),str(Path(tmp)/'h')
                Path(t+'.manifest').write_text(json.dumps(payload))
                with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                    d.verify_outputs([t,h])
                self.assertEqual(e.exception.code,2)
    def test_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            t=str(Path(tmp)/'t')
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                d.write_outputs(['a','b'],[t,t+'.manifest'])
            self.assertFalse(Path(t).exists())
    def test_alias_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            t,h = str(Path(tmp)/'t'),str(Path(tmp)/'h')
            d.write_outputs(['a','b'],[t,h])
            d.verify_outputs([tmp+'/./t',tmp+'/./h'])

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
