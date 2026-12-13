"""Tests de scripts/check_pilot_release.py (puerta de piloto/rollback)."""
import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "check_pilot_release", ROOT / "scripts" / "check_pilot_release.py")
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

SIGNER = "a" * 64
HASH = "b" * 64


def valid_plan():
    return {
        "package": "org.lazarillo.os",
        "pilotDevices": 5,
        "rings": [1, 2, 2],
        "stopCriteria": "cualquier aviso perdido o SOS fallido para el despliegue",
        "installed": {"versionCode": 1, "sha256": HASH, "signerSha256": SIGNER},
        "candidate": {"versionName": "2.0", "versionCode": 2, "sha256": HASH,
                      "signerSha256": SIGNER, "apkBytes": 10_000_000},
        "rollback": {"versionCode": 3, "sha256": HASH, "signerSha256": SIGNER},
        "checklist": {item: {"by": "nico", "date": "2026-12-13"}
                      for item in mod.REQUIRED_CHECKLIST},
    }


class PilotReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for package, rel in mod.MANIFESTS.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f'<manifest package="{package}" android:versionCode="2" '
                'android:versionName="2.0">', encoding="utf-8")
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def errors(self, plan):
        return mod.check(plan, self.root)

    def test_plan_valido_pasa(self):
        self.assertEqual(self.errors(valid_plan()), [])

    def test_candidata_sin_subir_versioncode_bloquea(self):
        plan = valid_plan()
        plan["installed"]["versionCode"] = 2
        self.assertTrue(any("no sube" in e for e in self.errors(plan)))

    def test_candidata_distinta_del_repo_bloquea(self):
        plan = valid_plan()
        plan["candidate"]["versionName"] = "2.1"
        self.assertTrue(any("versionName del repo" in e for e in self.errors(plan)))

    def test_rollback_a_version_menor_bloquea(self):
        plan = valid_plan()
        plan["rollback"]["versionCode"] = 1
        self.assertTrue(any("forward-fix" in e for e in self.errors(plan)))

    def test_firma_distinta_bloquea(self):
        plan = valid_plan()
        plan["candidate"]["signerSha256"] = "c" * 64
        self.assertTrue(any("firmante distintas" in e for e in self.errors(plan)))

    def test_sin_canario_bloquea(self):
        plan = valid_plan()
        plan["rings"] = [5]
        self.assertTrue(any("canario" in e for e in self.errors(plan)))

    def test_anillos_no_suman_bloquea(self):
        plan = valid_plan()
        plan["rings"] = [1, 2]
        self.assertTrue(any("suma" in e for e in self.errors(plan)))

    def test_checklist_sin_firmar_bloquea(self):
        plan = valid_plan()
        del plan["checklist"]["rollback_probado_en_movil_de_prueba"]
        self.assertTrue(any("sin firmar" in e for e in self.errors(plan)))

    def test_sin_criterio_parada_bloquea(self):
        plan = copy.deepcopy(valid_plan())
        plan["stopCriteria"] = "  "
        self.assertTrue(any("stopCriteria" in e for e in self.errors(plan)))

    def test_hash_invalido_bloquea(self):
        plan = valid_plan()
        plan["candidate"]["sha256"] = "xyz"
        self.assertTrue(any("SHA-256" in e for e in self.errors(plan)))


if __name__ == "__main__":
    unittest.main()
