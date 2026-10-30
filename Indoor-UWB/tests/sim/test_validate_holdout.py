import os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "../../firmware/tag/uwb_tag/uwb_tag.ino")
D = os.path.join(HERE, "../../uwb_data/uwb_positions_")
A, B = D + "20251127_152533.csv", D + "20251127_154628.csv"
HDR = "timestamp,tag_id,x,y,z,anchor_1_dist,anchor_2_dist,anchor_3_dist,anchor_4_dist,anchor_5_dist,anchor_6_dist\n"

def run(*a):
    return subprocess.run([sys.executable, os.path.join(HERE, "validate_holdout.py"), SK, *a],
                          capture_output=True, text=True, env={**os.environ, "PYTHONPATH": HERE})

class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.mkdtemp()
    def tearDown(self): shutil.rmtree(self.t)
    def mk(self, name, body):
        p = os.path.join(self.t, name); open(p, "w").write(HDR + body); return p
    def test_same_path(self):
        r = run(A, A); self.assertNotEqual(r.returncode, 0); self.assertIn("FUGA", r.stderr)
    def test_symlink(self):
        l = os.path.join(self.t, "l.csv"); os.symlink(os.path.realpath(A), l)
        r = run(A, l); self.assertIn("FUGA", r.stderr)
    def test_copy_same_hash(self):
        c = os.path.join(self.t, "c.csv"); shutil.copy(A, c)
        r = run(A, c); self.assertIn("FUGA", r.stderr)
    def test_too_few_rows(self):
        p = self.mk("s.csv", "2025-01-01 00:00:00.0,1,1,1,1,1,1,1,1,1,1\n" * 5)
        r = run(A, p); self.assertIn("insuficientes", r.stderr)
    def test_nan(self):
        p = self.mk("n.csv", "2025-01-01 00:00:00.0,1,1,1,1,1,1,nan,1,1,1\n" * 200)
        r = run(A, p); self.assertIn("NaN", r.stderr)
    def test_missing_column(self):
        p = os.path.join(self.t, "m.csv"); open(p, "w").write("timestamp,anchor_1_dist\n" + "t,1\n" * 200)
        r = run(A, p); self.assertIn("faltan columnas", r.stderr)
    def test_text_value(self):
        p = self.mk("x.csv", "t,1,1,1,1,1,1,abc,1,1,1\n" * 200)
        r = run(A, p); self.assertIn("invalido", r.stderr)
    def test_empty_value(self):
        p = self.mk("e.csv", "t,1,1,1,1,1,,1,1,1,1\n" * 200)
        r = run(A, p); self.assertIn("invalido", r.stderr)
    def test_no_valid_links(self):
        p = self.mk("z.csv", "t,1,1,1,1,0,0,0,0,0,0\n" * 200)
        r = run(A, p); self.assertNotEqual(r.returncode, 0); self.assertIn("ningun enlace", r.stderr)
    def test_args(self):
        r = run(A); self.assertNotEqual(r.returncode, 0)
    def test_ok(self):
        r = run(A, B); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("HOLDOUT", r.stdout)

if __name__ == "__main__": unittest.main()
