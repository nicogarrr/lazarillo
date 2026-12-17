"""Regresiones del mapa sintético. No importan Blender."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from houses import mapa_uwb as mapa


class MapaUwbTest(unittest.TestCase):
    def test_grid_matches_tunnel_and_never_uses_held_estimates(self):
        m = mapa.simulate("es_t2_65", ["A5"])
        self.assertEqual(m["source"], "SIMULADO")
        self.assertEqual(len(m["cells"]), 70)
        self.assertEqual([a["id"] for a in m["anchors"] if not a["active"]], ["A5"])
        house = mapa.wt.load_house(mapa.HERE / "layouts/es_t2_65.json")
        # Elegir una celda con algún rechazo para detectar si entra el prior.
        c = next(c for c in m["cells"] if 0 < c["valid"] < c["total"])
        run = mapa.wt.run_wind_tunnel(
            house, duration=8, rate_hz=5, seeds=[17], dead=[4], solver="robust",
            static_position=[c["x"], c["y"], 1.2], collect_fixes=True)["results"][0]
        self.assertEqual(c["valid"], run["n_valid"])
        errors = [(r["z_est"] - r["z_true"]) ** 2 for r in run["fixes"] if r["fix_valid"]]
        self.assertAlmostEqual(c["rmse_z_m"], (sum(errors) / len(errors)) ** .5)
        self.assertTrue(any(f["fix"] is not None for f in m["walk"]))

    def test_cli_no_low_anchors_no_false_solution(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "mapa.json"
            cmd = [sys.executable, "-B", str(mapa.HERE / "mapa_uwb.py"),
                   "--offline", "A5", "A6", "--out", str(out)]
            subprocess.run(cmd, check=True, capture_output=True, cwd=d)
            data = out.read_bytes()
            result = json.loads(data)
            self.assertEqual(len(result["walk"]), 15)
            self.assertTrue(all(f["fix"] is None for f in result["walk"]))
            self.assertEqual(sum(c["total"] for c in result["cells"]), 2800)
            for cell in result["cells"]:
                self.assertEqual(cell["valid"], 0)
                self.assertIsNone(cell["rmse_z_m"])
            self.assertNotEqual(subprocess.run(cmd, capture_output=True, cwd=d).returncode, 0)
            self.assertEqual(data, out.read_bytes())

    def test_cli_blend_without_blender_and_bad_paths_fail_fast(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "mapa.blend"
            if importlib.util.find_spec("bpy") is None:
                cmd = [sys.executable, "-B", str(mapa.HERE / "mapa_uwb.py"),
                       "--out", str(out)]
                result = subprocess.run(cmd, capture_output=True, text=True, cwd=d)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Blender", result.stderr)
                self.assertFalse(out.exists())
            for bad in (Path(d) / "mapa.txt", Path(d) / "sin-carpeta" / "mapa.json"):
                with self.subTest(out=bad), contextlib.redirect_stderr(io.StringIO()), \
                        self.assertRaises(SystemExit) as raised:
                    mapa.main(["--out", str(bad)])
                self.assertEqual(raised.exception.code, 2)
                self.assertFalse(bad.exists())

    @unittest.skipUnless(os.environ.get("LAZARILLO_TEST_BLENDER") == "1",
                         "opcional: Blender >= 4.3 en segundo plano")
    def test_real_blender_does_not_rotate_existing_backup(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "piso.blend"
            backup = out.with_suffix(".blend1")
            backup.write_bytes(b"copia de prueba")
            cmd = ["blender", "--background", "--factory-startup", "--disable-autoexec",
                   "--threads", "1", "--python-exit-code", "1", "--python",
                   str(mapa.HERE / "mapa_uwb.py"), "--", "--offline", "A5", "A6",
                   "--out", str(out)]
            proc = subprocess.run(cmd, capture_output=True, cwd=d, timeout=120,
                                  env={**os.environ, "OMP_NUM_THREADS": "1",
                                       "OPENBLAS_NUM_THREADS": "1"})
            self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
            self.assertEqual(backup.read_bytes(), b"copia de prueba")
            self.assertGreater(out.stat().st_size, 0)
            self.assertCountEqual(Path(d).iterdir(), [out, backup])

    def test_unknown_layout_or_anchor_fails_closed(self):
        for name, ids in [("real", []), ("es_t2_78", ["A0"]), ("es_t3_88", ["A5", "A5"])]:
            with self.subTest(layout=name, ids=ids), self.assertRaises(ValueError):
                mapa.simulate(name, ids)
        with self.assertRaises(ValueError):
            mapa.simulate("es_t2_65", "A5")  # Un ID suelto no es una colección.


if __name__ == "__main__":
    unittest.main()
