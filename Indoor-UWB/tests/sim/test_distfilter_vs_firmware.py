"""Compara DistFilter (sim) y FirmwareDistFilter (port) con la funcion REAL del
sketch (extraida verbatim con tests/host/extract_core.py y compilada con g++).
[simulado/host]; no usa hardware. Salida: desviacion maxima por filtro.
 - FirmwareDistFilter debe coincidir con el firmware (tolerancia float32).
 - DistFilter stock se reporta; NO se exige que coincida (hoy no coincide)."""
import os, subprocess, sys, tempfile, unittest, shutil
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.join(HERE, "../host")
INO = os.path.join(HERE, "../../firmware/tag/uwb_tag/uwb_tag.ino")
sys.path.insert(0, HERE)
from evaluate_alternatives import DistFilter
from firmware_filter_ref import FirmwareDistFilter

DRIVER = r'''
#include <cstdint>
#include <cstdio>
#include <sys/time.h>
#include "DW3000.h"
#include "tag_core.cpp"
using namespace tag;
int main(){ int a; float v; while (scanf("%d %f",&a,&v)==2) printf("%.9g\n", kalmanFilterDistance(calculateMedian(v,a),a)); }
'''

def build(tmp):
    core = os.path.join(tmp, "tag_core.cpp")
    subprocess.run([sys.executable, os.path.join(HOST, "extract_core.py"), INO, core], check=True, capture_output=True)
    src = os.path.join(tmp, "drv.cpp"); open(src, "w").write(DRIVER)
    exe = os.path.join(tmp, "drv")
    subprocess.run(["g++", "-std=c++17", "-I", tmp, "-I", os.path.join(HOST, "mock"), src, "-o", exe], check=True, capture_output=True, text=True)
    return exe

def seqs():
    rng = np.random.default_rng(7)
    out = []
    out.append([5 + rng.normal(0, .05) for _ in range(300)])                       # estatico
    out.append([3 + .02 * t + rng.normal(0, .05) for t in range(300)])            # rampa
    out.append([5.0] * 50 + [9.0] * 50 + [5.0] * 50)                               # saltos
    out.append([5 + (rng.random() < .05) * rng.choice([-1, 1]) * rng.uniform(.5, 2) + rng.normal(0, .05) for _ in range(300)])  # outliers
    out.append([0.05, 0.1, 0.3, 0.2, 0.15, 0.25, 0.5])                              # cerca del clamp 0.2
    return out

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(); cls.exe = build(cls.tmp)
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)
    def run_fw(self, s):
        inp = "".join(f"0 {v:.9g}\n" for v in s)
        r = subprocess.run([self.exe], input=inp, capture_output=True, text=True, check=True)
        return np.array([float(x) for x in r.stdout.split()])
    def py(self, cls, s):
        f = cls(1); return np.array([f.update(0, v) for v in s])
    def test_port_matches_firmware(self):
        worst = 0
        for s in seqs():
            worst = max(worst, np.max(np.abs(self.run_fw(s) - self.py(FirmwareDistFilter, s))))
        print(f"\n[host] max|firmware - FirmwareDistFilter| = {worst:.2e} m")
        self.assertLess(worst, 1e-4)
    def test_report_stock_distfilter(self):
        worst = max(np.max(np.abs(self.run_fw(s) - self.py(DistFilter, s))) for s in seqs())
        print(f"\n[host] max|firmware - DistFilter stock| = {worst:.3f} m (informativo)")
        self.assertTrue(np.isfinite(worst))

if __name__ == "__main__":
    unittest.main()
