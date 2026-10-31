#!/usr/bin/env python3
"""test_capture.py - tests host del paquete capture (stdlib, sin hardware).

  python3 Indoor-UWB/capture/test_capture.py
"""
import json, math, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import session as S  # noqa: E402
import annotate as AN  # noqa: E402
import evaluate as EV  # noqa: E402
import campaign as C  # noqa: E402

T0 = "2026-11-05T10:00:00+01:00"


def iso_after(base, secs):
    from datetime import datetime, timedelta, timezone
    dt = datetime.fromisoformat(base) + timedelta(seconds=secs)
    return dt.astimezone(timezone.utc).isoformat()


def meta(**kw):
    m = json.loads(json.dumps(S.SESSION_TEMPLATE))
    m.update({
        "session_id": "test",
        "started_at": T0,
        "operator": {"declares_real_hardware": True, "name": "tester"},
        "hardware": {"board": "esp32-s3", "chip_revision": "v1.0",
                     "firmware_sha": "abc123", "filter_version": "f1"},
        "frame": {"id": "sala", "units": "m", "description": "origen esquina"},
        "anchors": [{"id": "1", "xyz_m": [0, 0, 2.2], "source": "tape", "tolerance_m": 0.02},
                    {"id": "2", "xyz_m": [5, 0, 2.2], "source": "tape", "tolerance_m": 0.02}],
        "tags": [{"id": "1"}],
        "scenario": "static",
        "condition": "los",
        "samples_origin": "hardware",
        "room": "sala",
    })
    m.update(kw)
    return m


def sample(t_off, xyz=(2.0, 3.0, 1.0), tag="1", cond_anchors=True):
    s = {"t": iso_after(T0, t_off), "tag_id": tag, "seq": int(t_off * 10),
         "boot_id": 1, "t_device_ms": int(t_off * 1000)}
    if xyz is not None:
        s["xyz_m"] = list(xyz)
    if cond_anchors:
        s["anchors"] = {"1": {"dist_m": 3.0, "raw_m": 3.01, "rssi_dbm": -80.0,
                              "fp_dbm": -85.0, "nlos": 0}}
    return s


def truth_row(t_off, xyz=(2.0, 3.0, 1.0), source="tape", tol=0.02, cond=None):
    r = {"t": iso_after(T0, t_off), "xyz_m": list(xyz), "source": source,
         "tolerance_m": tol}
    if cond:
        r["condition"] = cond
    return r


class Case(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write_session(self, m=None, samples=None, truth=None):
        m = m or meta()
        samples = samples if samples is not None else [sample(k * 0.5) for k in range(40)]
        truth = truth if truth is not None else [truth_row(0), truth_row(19.5)]
        with open(os.path.join(self.d, "session.json"), "w") as f:
            json.dump(m, f)
        with open(os.path.join(self.d, "samples.jsonl"), "w") as f:
            for s in samples:
                f.write(json.dumps(s) + "\n")
        with open(os.path.join(self.d, "truth.jsonl"), "w") as f:
            for t in truth:
                f.write(json.dumps(t) + "\n")
        return self.d

    def run_cli(self, mod, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, mod), *args],
                              capture_output=True, text=True)


class TestValidate(Case):
    def test_valid_declared_hardware_rc0(self):
        self.write_session()
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("FORMATO: VALIDO", r.stdout)
        self.assertIn("DECLARADA", r.stdout)

    def test_not_declared_rc2(self):
        m = meta()
        m["operator"]["declares_real_hardware"] = False
        self.write_session(m=m)
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("NO SOSTENIDA", r.stdout)

    def test_truth_from_solver_rejected(self):
        self.write_session(truth=[truth_row(0, source="solver"), truth_row(19.5)])
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("PROHIBIDA", r.stdout)

    def test_non_finite_truth_rejected(self):
        self.write_session(truth=[truth_row(0, xyz=[float("nan"), 0, 0]), truth_row(1)])
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)

    def test_non_monotonic_samples_rejected(self):
        ss = [sample(0.0), sample(2.0), sample(1.0)]
        self.write_session(samples=ss)
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("monotonico", r.stdout)

    def test_undeclared_anchor_rejected(self):
        s = sample(0.0)
        s["anchors"]["9"] = {"dist_m": 1.0}
        self.write_session(samples=[s, sample(0.5)])
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no declarada", r.stdout)

    def test_template_todos_rejected(self):
        r = self.run_cli("session.py", "init", self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("TODO", r.stdout)

    def test_truth_without_tolerance_rejected(self):
        t = truth_row(0)
        del t["tolerance_m"]
        self.write_session(truth=[t, truth_row(1)])
        r = self.run_cli("session.py", "validate", self.d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("tolerance_m", r.stdout)


class TestAnnotate(Case):
    def plan(self, **kw):
        p = {"rate_hz": 2.0, "segments": [
            {"type": "dwell", "t0": T0, "duration_s": 10, "xyz_m": [2, 3, 1],
             "source": "tape", "tolerance_m": 0.02, "condition": "los"},
            {"type": "move", "t0": iso_after(T0, 10), "duration_s": 10,
             "from_xyz_m": [2, 3, 1], "to_xyz_m": [4, 3, 1],
             "source": "survey", "tolerance_m": 0.05, "condition": "los"}]}
        p.update(kw)
        return p

    def test_waypoints_counts_and_interp(self):
        rows = AN.sample_plan(self.plan())
        self.assertEqual(len(rows), 21 + 21)
        mid = rows[21 + 10]  # mitad del move
        self.assertAlmostEqual(mid["xyz_m"][0], 3.0, places=6)
        self.assertEqual(rows[0]["source"], "tape")
        self.assertEqual(rows[-1]["xyz_m"], [4.0, 3.0, 1.0])

    def test_forbidden_source_rejected(self):
        p = self.plan()
        p["segments"][0]["source"] = "solver"
        with self.assertRaises(SystemExit):
            AN.sample_plan(p)

    def test_overlap_rejected(self):
        p = self.plan()
        p["segments"][1]["t0"] = iso_after(T0, 5)
        with self.assertRaises(SystemExit):
            AN.sample_plan(p)

    def test_events_sorted_and_validated(self):
        ev = os.path.join(self.d, "ev.jsonl")
        with open(ev, "w") as f:
            f.write(json.dumps({"t": iso_after(T0, 5), "xyz_m": [1, 1, 1],
                                "source": "tape", "tolerance_m": 0.02}) + "\n")
            f.write(json.dumps({"t": T0, "xyz_m": [0, 0, 1],
                                "source": "tape", "tolerance_m": 0.02}) + "\n")
        rows = AN.from_events(ev)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["xyz_m"], [0.0, 0.0, 1.0])


class TestEvaluate(Case):
    def test_known_offset(self):
        # verdad (2,3,1); muestras con offset (+0.10, -0.05, 0)
        ss = [sample(k * 0.5, xyz=(2.10, 2.95, 1.0)) for k in range(40)]
        self.write_session(samples=ss)
        r = self.run_cli("evaluate.py", self.d, "--max-bracket-s", "30")
        self.assertEqual(r.returncode, 0, r.stderr)
        rep = json.loads(r.stdout)
        g = rep["metrics"]["all"]
        self.assertAlmostEqual(g["per_axis"]["x"]["bias_m"], 0.10, places=6)
        self.assertAlmostEqual(g["per_axis"]["y"]["bias_m"], -0.05, places=6)
        self.assertAlmostEqual(g["err2d_m"]["p50"], math.hypot(0.10, 0.05), places=6)
        self.assertEqual(rep["n_aligned"], 40)
        self.assertIn("MEDIDO", rep["evidence"])

    def test_simulated_label(self):
        m = meta(samples_origin="simulator")
        self.write_session(m=m)
        r = self.run_cli("evaluate.py", self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["evidence"], "SIMULADO")

    def test_moving_truth_interpolation(self):
        # verdad se mueve x=2 -> 4 en 10 s; muestras exactas -> error 0
        truth = [truth_row(0, xyz=(2, 3, 1)), truth_row(10, xyz=(4, 3, 1))]
        ss = []
        for k in range(21):
            t = k * 0.5
            ss.append(sample(t, xyz=(2 + 0.2 * t, 3.0, 1.0)))
        self.write_session(samples=ss, truth=truth)
        r = self.run_cli("evaluate.py", self.d)
        rep = json.loads(r.stdout)
        g = rep["metrics"]["all"]
        self.assertEqual(rep["n_aligned"], 21)
        self.assertAlmostEqual(g["err3d_m"]["p95"], 0.0, places=6)

    def test_excluded_out_of_coverage_and_gap(self):
        truth = [truth_row(0), truth_row(1), truth_row(100), truth_row(101)]
        ss = [sample(0.5), sample(50.0), sample(100.5), sample(200.0)]
        self.write_session(samples=ss, truth=truth)
        r = self.run_cli("evaluate.py", self.d, "--max-bracket-s", "10")
        rep = json.loads(r.stdout)
        self.assertEqual(rep["n_aligned"], 2)   # 0.5 y 100.5
        self.assertEqual(rep["n_excluded"], 2)  # 50 (hueco) y 200 (fuera)

    def test_condition_split(self):
        truth = [truth_row(0, cond="los"), truth_row(10, cond="los"),
                 truth_row(10, cond="nlos"), truth_row(20, xyz=(2, 3, 1), cond="nlos")]
        truth = [truth_row(0, cond="los"), truth_row(10, cond="los"),
                 truth_row(10.001, cond="nlos"), truth_row(20, cond="nlos")]
        ss = [sample(k * 0.5, xyz=(2.1, 3, 1)) for k in range(21)]       # los: +0.1 x
        ss += [sample(10.001 + k * 0.5, xyz=(2, 3, 1.2)) for k in range(20)]  # nlos: +0.2 z
        self.write_session(samples=ss, truth=truth)
        r = self.run_cli("evaluate.py", self.d)
        rep = json.loads(r.stdout)
        bc = rep["metrics"]["by_condition"]
        self.assertAlmostEqual(bc["los"]["per_axis"]["x"]["bias_m"], 0.1, places=6)
        self.assertAlmostEqual(bc["nlos"]["per_axis"]["z"]["bias_m"], 0.2, places=6)

    def test_no_aligned_no_metrics(self):
        truth = [truth_row(0), truth_row(1)]
        ss = [sample(50.0), sample(60.0, xyz=None)]
        self.write_session(samples=ss, truth=truth)
        r = self.run_cli("evaluate.py", self.d)
        rep = json.loads(r.stdout)
        self.assertIsNone(rep["metrics"])
        self.assertIn("sin muestras alineables", r.stderr)

    def test_invalid_session_not_evaluated(self):
        self.write_session(truth=[truth_row(0, source="uwb"), truth_row(1)])
        r = self.run_cli("evaluate.py", self.d)
        self.assertEqual(r.returncode, 1)


class TestCampaign(Case):
    def test_init_creates_sessions_and_templates_rejected(self):
        r = self.run_cli("campaign.py", "init", self.d, "--anchors", "6")
        self.assertEqual(r.returncode, 0, r.stderr)
        sdir = os.path.join(self.d, "sessions")
        names = sorted(os.listdir(sdir))
        self.assertEqual(len(names), 9)
        self.assertTrue(any("heldout" in n for n in names))
        self.assertTrue(os.path.isfile(os.path.join(self.d, "CAMPAIGN.md")))
        for n in names:
            self.assertTrue(os.path.isfile(os.path.join(sdir, n, "PLAN.md")))
            rv = self.run_cli("session.py", "validate", os.path.join(sdir, n))
            self.assertEqual(rv.returncode, 1, n)  # plantillas con TODO: nunca validas


if __name__ == "__main__":
    unittest.main(verbosity=2)
