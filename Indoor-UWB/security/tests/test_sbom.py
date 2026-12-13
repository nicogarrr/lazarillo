"""Tests host de security/sbom.py (SIMULADO: sobre el árbol del repo)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sbom  # noqa: E402


class TestSbom(unittest.TestCase):
    def test_estructura_cyclonedx(self):
        bom = sbom.build_bom(revision="test-rev")
        self.assertEqual(bom["bomFormat"], "CycloneDX")
        self.assertEqual(bom["specVersion"], "1.5")
        self.assertTrue(bom["serialNumber"].startswith("urn:uuid:"))
        self.assertEqual(bom["metadata"]["component"]["name"], "lazarillo")
        json.dumps(bom)  # serializable

    def test_componentes_conocidos(self):
        bom = sbom.build_bom(revision="test-rev")
        purls = {c["purl"].split("@")[0] for c in bom["components"]}
        self.assertIn("pkg:pypi/paho-mqtt", purls)
        self.assertIn("pkg:pypi/numpy", purls)
        self.assertIn("pkg:cargo/serde", purls)

    def test_evidencia_declarada_en_cada_componente(self):
        bom = sbom.build_bom(revision="test-rev")
        for c in bom["components"]:
            names = {p["name"] for p in c["properties"]}
            self.assertIn("lazarillo:evidence", names, c["name"])
            self.assertIn("lazarillo:fuente", names, c["name"])

    def test_determinista(self):
        a = json.dumps(sbom.build_bom(revision="test-rev"), sort_keys=True)
        b = json.dumps(sbom.build_bom(revision="test-rev"), sort_keys=True)
        self.assertEqual(a, b)

    def test_serial_depende_de_revision(self):
        a = sbom.build_bom(revision="rev-a")["serialNumber"]
        b = sbom.build_bom(revision="rev-b")["serialNumber"]
        self.assertNotEqual(a, b)

    def test_secciones_bench_no_son_dependencias(self):
        bom = sbom.build_bom(revision="test-rev")
        nombres = {c["name"] for c in bom["components"]}
        self.assertNotIn("name", nombres)
        self.assertNotIn("harness", nombres)

    def test_toolchain_ignorada(self):
        # .toolchain (bootstrap) trae SDKs de terceros: fuera del SBOM.
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / ".toolchain" / "cargo"
            d.mkdir(parents=True)
            (d / "Cargo.toml").write_text(
                '[dependencies]\nserde-tercero = "1.0"\n')
            self.assertEqual(sbom.gather_components(tmp), [])

    def test_dev_deps_opcionales(self):
        bom = sbom.build_bom(revision="test-rev")
        por_nombre = {}
        for c in bom["components"]:
            por_nombre.setdefault(c["name"], c)
        if "criterion" in por_nombre:
            self.assertEqual(por_nombre["criterion"]["scope"], "optional")


if __name__ == "__main__":
    unittest.main()
