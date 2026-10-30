"""Tests host de security/checksums.py (SIMULADO: artefactos temporales)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import checksums  # noqa: E402


class TestChecksums(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "a.bin").write_bytes(b"artefacto-a")
        (self.base / "b.bin").write_bytes(b"artefacto-b")

    def tearDown(self):
        self.tmp.cleanup()

    def _sums(self):
        return checksums.sums_text([self.base / "a.bin", self.base / "b.bin"], self.base)

    def test_roundtrip(self):
        self.assertEqual(checksums.verify_sums(self._sums(), self.base), [])

    def test_formato_sha256sum(self):
        for line in self._sums().splitlines():
            self.assertRegex(line, r"^[0-9a-f]{64}  [^ ]+$")

    def test_manipulacion_detectada(self):
        sums = self._sums()
        (self.base / "a.bin").write_bytes(b"cambiado")
        errors = checksums.verify_sums(sums, self.base)
        self.assertEqual(len(errors), 1)
        self.assertIn("a.bin", errors[0])

    def test_artefacto_ausente(self):
        sums = self._sums()
        (self.base / "b.bin").unlink()
        errors = checksums.verify_sums(sums, self.base)
        self.assertEqual(len(errors), 1)
        self.assertIn("b.bin", errors[0])

    def test_linea_malformada(self):
        errors = checksums.verify_sums("no-es-una-suma\n", self.base)
        self.assertEqual(len(errors), 1)

    def test_ruta_fuera_del_base(self):
        (self.base / "a.bin").write_bytes(b"artefacto-a")
        digest = checksums.sha256_file(self.base / "a.bin")
        errors = checksums.verify_sums(f"{digest}  ../a.bin\n", self.base)
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
