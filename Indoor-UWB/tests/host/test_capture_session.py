import csv, datetime, json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "../../scripts/capture_session.py")
OLD = os.path.join(HERE, "../../uwb_data/uwb_positions_20251128_122723.csv")
A = range(1, 7)
COLS = (["timestamp", "tag_id", "x", "y", "z"] + [f"anchor_{i}_dist" for i in A] + ["seq", "boot_id"]
        + [f"anchor_{i}_{s}" for s in ("rssi", "fp", "nlos") for i in A])

def run(*a): return subprocess.run([sys.executable, SCRIPT, *a], capture_output=True, text=True)

def rows_ok(n=700, dt=0.5, tags=("1",)):
    t0 = datetime.datetime(2026, 1, 1, 12)
    out = []
    for k in range(n):
        ts = (t0 + datetime.timedelta(seconds=k * dt)).isoformat(sep=" ", timespec="milliseconds")
        out.append(dict(timestamp=ts, tag_id=tags[k % len(tags)], x=2.0 + (0.001 if k % 2 else 0), y=3.0, z=1.0,
                        seq=k, boot_id=1, **{f"anchor_{i}_dist": 4.0 for i in A},
                        **{f"anchor_{i}_rssi": -80 for i in A}, **{f"anchor_{i}_fp": -85 for i in A},
                        **{f"anchor_{i}_nlos": 0 for i in A}))
    return out

class T(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp(); self.p = os.path.join(self.d, "c.csv")
    def write(self, rows=None, mutate=None):
        rows = rows or rows_ok()
        if mutate: mutate(rows)
        with open(self.p, "w", newline="") as f:
            w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(rows)
    def meta(self, hw=True, pose=("2", "3", "1")):
        a = ["meta", self.p, "--pose", *pose, "--condition", "clear", "--firmware", "8af5843"]
        return run(*a, *(["--real-hardware"] if hw else []))
    def good(self, mutate=None, hw=True):
        self.write(mutate=mutate); r = self.meta(hw); self.assertEqual(r.returncode, 0, r.stderr)
    def check(self): return run("check", self.p)
    def bad(self, mutate, text, code=1):
        self.good(mutate); r = self.check(); self.assertEqual(r.returncode, code, r.stdout); self.assertIn(text, r.stdout)

    def test_valid_format_and_declared_evidence(self):
        self.good(); r = self.check(); self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("FORMATO: VALIDO", r.stdout); self.assertIn("DECLARADA", r.stdout); self.assertIn("sin rango crudo", r.stdout)
    def test_no_hw_declaration_is_format_ok_evidence_not(self):
        self.good(hw=False); r = self.check(); self.assertEqual(r.returncode, 2); self.assertIn("FORMATO: VALIDO", r.stdout); self.assertIn("NO SOSTENIDA", r.stdout)
    def test_pose_far_from_solver(self):
        self.write(); self.meta(pose=("5", "3", "1")); r = self.check(); self.assertEqual(r.returncode, 2); self.assertIn("pose de cinta", r.stdout)
    def test_old_csv_rejected(self):
        r = run("check", OLD); self.assertEqual(r.returncode, 1); self.assertIn("INVALIDO", r.stdout)
    def test_nan_x(self): self.bad(lambda r: r[10].update(x="nan"), "no finito")
    def test_inf_y(self): self.bad(lambda r: r[10].update(y="Infinity"), "no finito")
    def test_inf_dist(self): self.bad(lambda r: r[3].update(anchor_2_dist="-inf"), "no finito")
    def test_empty_column(self): self.bad(lambda r: r[5].update(anchor_3_rssi=""), "vacia")
    def test_non_numeric(self): self.bad(lambda r: r[5].update(anchor_3_fp="abc"), "no numerico")
    def test_bad_timestamp(self): self.bad(lambda r: r[5].update(timestamp="ayer"), "timestamp invalido")
    def test_timestamp_backwards(self):
        def m(r): r[50]["timestamp"] = r[10]["timestamp"]
        self.bad(m, "no monotonos")
    def test_seq_not_monotonic(self): self.bad(lambda r: r[20].update(seq=3), "seq no monotono")
    def test_seq_reset_with_new_boot_ok(self):
        def m(r):
            for k in range(350, 700): r[k].update(seq=k - 350, boot_id=2)
        self.good(m); r = self.check(); self.assertEqual(r.returncode, 0, r.stdout); self.assertIn("boot_id", r.stdout)
    def test_fractional_seq_rejected(self): self.bad(lambda r: r[20].update(seq=20.5), "uint32")
    def test_negative_boot_rejected(self): self.bad(lambda r: r[20].update(boot_id=-1), "uint32")
    def test_random_boot_can_decrease(self):
        def m(r):
            for k in range(350, 700): r[k].update(boot_id=0)
        self.good(m); self.assertEqual(self.check().returncode, 0)
    def test_rssi_out_of_range(self): self.bad(lambda r: r[5].update(anchor_1_rssi=40), "fuera de")
    def test_nlos_not_binary(self): self.bad(lambda r: r[5].update(anchor_1_nlos=7), "nlos")
    def test_dist_zero_majority(self):
        def m(r):
            for x in r: x["anchor_4_dist"] = 0
        self.bad(m, "<= 0")
    def test_too_short(self): self.write(rows_ok(200)); self.meta(); r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("duracion", r.stdout)
    def test_not_static(self):
        def m(r):
            for k, x in enumerate(r): x["x"] = 2.0 + (0.3 if k % 2 else 0)
        self.bad(m, "no es estatica")
    def test_two_tags(self): self.write(rows_ok(tags=("1", "2"))); self.meta(); r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("tag_id", r.stdout)
    def test_missing_meta(self): self.write(); r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("meta.json", r.stdout)
    def test_meta_pose_absent(self):
        self.good(); mp = self.p + ".meta.json"; m = json.load(open(mp)); del m["pose_xyz_m"]; json.dump(m, open(mp, "w"))
        r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("pose_xyz_m", r.stdout)
    def test_meta_pose_nan(self):
        self.good(); mp = self.p + ".meta.json"
        with open(mp) as f: m = json.load(f)
        m["pose_xyz_m"] = [float("nan"), 3.0, 1.0]
        with open(mp, "w") as f: json.dump(m, f)   # escribe NaN literal
        r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("pose_xyz_m", r.stdout)
    def test_meta_firmware_empty(self):
        self.good(); mp = self.p + ".meta.json"; m = json.load(open(mp)); m["firmware"] = " "; json.dump(m, open(mp, "w"))
        r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("firmware", r.stdout)
    def test_meta_hash_mismatch(self):
        self.good(); self.write(rows_ok(701)); r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("sha256", r.stdout)
    def test_meta_illegible(self):
        self.write(); open(self.p + ".meta.json", "w").write("{no json"); r = self.check(); self.assertEqual(r.returncode, 1); self.assertIn("ilegible", r.stdout)
    def test_meta_cli_validation(self):
        self.write()
        for args in (["--pose", "2", "3", "9"], ["--pose", "nan", "3", "1"], ["--pose", "inf", "3", "1"], ["--pose", "a", "3", "1"]):
            self.assertNotEqual(run("meta", self.p, *args, "--condition", "clear", "--firmware", "x").returncode, 0, args)
        self.assertNotEqual(run("meta", self.p, "--pose", "2", "3", "1", "--condition", "raro", "--firmware", "x").returncode, 0)
        self.assertNotEqual(run("meta", self.p, "--pose", "2", "3", "1", "--condition", "clear", "--firmware", " ").returncode, 0)
    def test_anchor_geometry_mismatch(self):
        self.write(); af = os.path.join(self.d, "a.json")
        json.dump([[2, 3 + 10, 1]] * 6, open(af, "w"))
        run("meta", self.p, "--pose", "2", "3", "1", "--condition", "clear", "--firmware", "x", "--real-hardware", "--anchors", af)
        r = self.check(); self.assertEqual(r.returncode, 2); self.assertIn("geometrica", r.stdout)
    def test_missing_file(self): self.assertNotEqual(run("check", os.path.join(self.d, "no.csv")).returncode, 0)

if __name__ == "__main__": unittest.main()
