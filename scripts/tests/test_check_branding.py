"""Tests del guarda de marca: upstream si, marca propia no."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "check_branding.py"
OLD = "ab" + "uelo" + "os"


def run_guard(files: dict[str, str]) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel, text in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(GUARD), str(root)],
            capture_output=True, text=True).returncode


class TestCheckBranding(unittest.TestCase):
    def test_marca_propia_falla(self):
        self.assertEqual(run_guard({"app.txt": f"Bienvenido a {OLD}\n"}), 1)

    def test_procedencia_upstream_pasa(self):
        self.assertEqual(run_guard({
            "a.java": f"// Importado de {OLD} v0.3.0, MIT\n",
            "b.md": f"El modelo de {OLD} no se importa.\n",
            "LICENSE.apps": f"Copyright (c) 2026 {OLD} contributors\n",
        }), 0)

    def test_toolchain_ignorada(self):
        # .toolchain (bootstrap) trae SDKs de terceros: no es el repo.
        self.assertEqual(run_guard({
            ".toolchain/esp32/notas.txt": f"Bienvenido a {OLD}\n",
            "a.txt": "LazarilloOS Familia\n",
        }), 0)

    def test_sin_nombre_pasa(self):
        self.assertEqual(run_guard({"a.txt": "LazarilloOS Familia\n"}), 0)


if __name__ == "__main__":
    unittest.main()
