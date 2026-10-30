import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trace_inventory as ti

class T(unittest.TestCase):
    def test_real_traces_ok(self):
        self.assertEqual(ti.problems(), [])
    def test_loader_mirror_3col_defaults_to_positive(self):
        r = ti.loader_mirror(ti.rows_of("link_noise_csv_20251125_120726.txt"))
        self.assertTrue(all(x[3] == 1.0 for x in r))   # A3 medido 0.294 se pierde en el 3col
        x1 = ti.loader_mirror(ti.rows_of("link_noise_bias_diag_x1_4col.txt"))
        self.assertAlmostEqual(x1[2][3], 0.294)
    def _tamper(self, fn):
        old = ti.TR; temp = tempfile.TemporaryDirectory(); d = temp.name; shutil.copytree(old, d, dirs_exist_ok=True)
        ti.TR = d
        try:
            fn(d); return ti.problems()
        finally:
            ti.TR = old; temp.cleanup()
    def test_detects_sha_change(self):
        def f(d):
            p = os.path.join(d, "link_noise_bias_diag_x1_4col.txt"); s = open(p).read().replace("0.294", "0.5")
            open(p, "w").write(s)
        b = self._tamper(f); self.assertTrue(any("sha256 cambio" in x for x in b)); self.assertTrue(any("NO se reproduce" in x for x in b))
    def test_detects_nan_and_missing_column(self):
        def f(d):
            p = os.path.join(d, "link_noise_casa_real_s8.txt")
            s = open(p).read().replace("0.294", "nan"); open(p, "w").write(s)
        b = self._tamper(f); self.assertTrue(any("no finito" in x for x in b))
        def g(d):
            p = os.path.join(d, "link_noise_bias_diag_x10_positive.txt"); L = open(p).read().splitlines(); open(p, "w").write("\n".join(l.rsplit(" ", 1)[0] for l in L))
        b = self._tamper(g); self.assertTrue(any("columnas" in x for x in b))
    def test_detects_unlisted_trace(self):
        b = self._tamper(lambda d: open(os.path.join(d, "nuevo.txt"), "w").write("0 0 0\n")); self.assertTrue(any("no inventariado" in x for x in b))
    def test_nonnumeric_does_not_crash(self):
        def f(d):
            p=os.path.join(d,'link_noise_casa_real_s8.txt')
            open(p,'w').write('abc 0 0 1\n'*6)
        self.assertTrue(any('no numerico' in x for x in self._tamper(f)))
    def test_missing_file_does_not_crash(self):
        b=self._tamper(lambda d: os.remove(os.path.join(d,'link_noise_bias_diag_x1_4col.txt')))
        self.assertTrue(any('falta' in x for x in b))
    def test_detects_missing_line(self):
        def f(d):
            p = os.path.join(d, "link_noise_bias_diag_x1_4col.txt"); L = open(p).read().splitlines(); open(p, "w").write("\n".join(L[:5]) + "\n")
        b = self._tamper(f); self.assertTrue(any("6" in x and "lineas" in x for x in b))

    def test_exact_counts_match_calibrator(self):
        c = ti.exact_sign_counts()
        self.assertEqual(c, [(2, 2), (5, 5), (17, 5), (10, 10), (1, 1), (5, 5)])
        lo, hi = ti.clopper_pearson(28, 40); self.assertTrue(0.5 < lo < 0.56 and 0.8 < hi < 0.85)
        self.assertEqual(ti.clopper_pearson(0, 5)[0], 0.0); self.assertEqual(ti.clopper_pearson(5, 5)[1], 1.0)

if __name__ == "__main__": unittest.main()
