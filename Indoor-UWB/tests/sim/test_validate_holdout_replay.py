import os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "../../firmware/tag/uwb_tag/uwb_tag.ino")
D = os.path.join(HERE, "../../uwb_data/uwb_positions_")
A, B = D + "20251127_152533.csv", D + "20251127_154628.csv"

def run(*a):
    return subprocess.run([sys.executable, os.path.join(HERE, "validate_holdout_replay.py"), SK, *a],
                          capture_output=True, text=True, env={**os.environ, "PYTHONPATH": HERE})

class T(unittest.TestCase):
    def test_same_file(self):
        self.assertIn("FUGA", run(A, A).stderr)
    def test_copy_same_hash(self):
        d = tempfile.mkdtemp(); c = os.path.join(d, "c.csv"); shutil.copy(A, c)
        r = run(A, c); shutil.rmtree(d); self.assertIn("FUGA", r.stderr)
    def test_missing_xy(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "n.csv")
        with open(p, "w") as f:
            f.write("timestamp,anchor_1_dist,anchor_2_dist,anchor_3_dist,anchor_4_dist,anchor_5_dist,anchor_6_dist\n" + "t,1,1,1,1,1,1\n" * 200)
        r = run(A, p); shutil.rmtree(d); self.assertIn("x/y ausentes", r.stderr)
    def test_args(self):
        self.assertNotEqual(run(A).returncode, 0)
    def test_ok_and_labels(self):
        r = run(A, B); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("sim replay", r.stdout); self.assertIn("trayectoria de ESTA sesion", r.stdout)

if __name__ == "__main__": unittest.main()
