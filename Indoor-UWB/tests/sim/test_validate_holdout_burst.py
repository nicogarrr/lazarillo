import os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "../../firmware/tag/uwb_tag/uwb_tag.ino")
D = os.path.join(HERE, "../../uwb_data/uwb_positions_")
A, B = D + "20251127_152533.csv", D + "20251127_154628.csv"

def run(*a):
    return subprocess.run([sys.executable, os.path.join(HERE, "validate_holdout_burst.py"), SK, *a],
                          capture_output=True, text=True, env={**os.environ, "PYTHONPATH": HERE})

class T(unittest.TestCase):
    def test_same_file(self): self.assertIn("FUGA", run(A, A).stderr)
    def test_copy(self):
        d = tempfile.mkdtemp(); c = os.path.join(d, "c.csv"); shutil.copy(A, c)
        r = run(A, c); shutil.rmtree(d); self.assertIn("FUGA", r.stderr)
    def test_args(self): self.assertNotEqual(run(A).returncode, 0)
    def test_ok_labels_and_clust(self):
        r = run(A, B); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("sim burst", r.stdout); self.assertIn("clust", r.stdout); self.assertIn("p99", r.stdout)
    def test_stats_ext_clustering(self):
        sys.path.insert(0, HERE)
        import numpy as np
        from validate_holdout_burst import stats_ext
        rng = np.random.default_rng(0); n = 6000
        base = 5 + rng.normal(0, .01, (n, 6))
        # mismas muestras "ruidosas" (sd .15): aisladas (iid) frente a agrupadas en rachas de 8
        mask_iid = rng.random((n, 6)) < .06
        mask_burst = np.zeros((n, 6), bool)
        for i in range(6):
            t = 0
            while t < n:
                if rng.random() < .06 / 8: mask_burst[t:t + 8, i] = True; t += 8
                t += 1
        noise = rng.normal(0, .15, (n, 6))
        iid = base + noise * mask_iid; burst = base + noise * mask_burst
        ci = np.median([s["clust"] for s in stats_ext(iid) if s]); cb = np.median([s["clust"] for s in stats_ext(burst) if s])
        self.assertLess(ci, cb)

if __name__ == "__main__": unittest.main()
