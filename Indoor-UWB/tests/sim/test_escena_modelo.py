"""Reabre una escena recién generada sin utilizar proyectos del usuario."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get("LAZARILLO_TEST_BLENDER") == "1",
                     "opcional: Blender >= 4.3 en segundo plano")
class BlenderSnapshotTest(unittest.TestCase):
    def test_model_survives_reopen(self):
        script = Path(__file__).resolve().parent / "houses" / "mapa_uwb.py"
        blender = ["blender", "--background", "--factory-startup", "--disable-autoexec",
                   "--threads", "1", "--python-exit-code", "1"]
        params = ["--layout", "es_t2_65", "--offline", "A5"]
        extract = """
import bpy, hashlib, sys
from pathlib import Path
text = bpy.data.texts["Lazarillo.modelo.json"]
assert not text.use_module
data = text.as_string().encode("utf-8")
assert bpy.context.scene["lazarillo_model_sha256"] == hashlib.sha256(data).hexdigest()
with Path(sys.argv[-1]).open("xb") as file:
    file.write(data)
"""
        with tempfile.TemporaryDirectory() as d:
            original, scene, embedded = (Path(d) / name for name in
                                         ("original.json", "mapa.blend", "embedded.json"))
            # Mismo intérprete y NumPy: otro entorno puede cambiar decimales.
            for cmd in ([*blender, "--python", str(script), "--", *params, "--out", str(original)],
                        [*blender, "--python", str(script), "--", *params, "--out", str(scene)],
                        [*blender, str(scene), "--python-expr", extract, "--", str(embedded)]):
                result = subprocess.run(cmd, capture_output=True, cwd=d, timeout=120,
                                        env={**os.environ, "OMP_NUM_THREADS": "1",
                                             "OPENBLAS_NUM_THREADS": "1"})
                self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            actual = embedded.read_bytes()
            expected = original.read_bytes()
            self.assertEqual(hashlib.sha256(actual).digest(), hashlib.sha256(expected).digest())
            saved = json.loads(actual)
            self.assertEqual(saved["source"], "SIMULADO")
            self.assertEqual(len(saved["cells"]), 70)
            self.assertTrue(any(0 < c["valid"] < c["total"] for c in saved["cells"]))
            self.assertTrue(any(f["fix"] is not None for f in saved["walk"]))


if __name__ == "__main__":
    unittest.main()
