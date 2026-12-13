"""Tests host de security/secretos.py (SIMULADO: árboles temporales)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import secretos  # noqa: E402


class TestLoadSecret(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("LAZARILLO_MQTT_PASSWORD", None)

    def _fichero(self, name, contenido="secreto-x-123", mode=0o600):
        p = self.base / name
        p.write_text(contenido + "\n")
        p.chmod(mode)
        return p

    def test_env_gana_a_fichero(self):
        self._fichero("mqtt_password", "del-fichero-1")
        os.environ["LAZARILLO_MQTT_PASSWORD"] = "del-entorno-1"
        self.assertEqual(secretos.load_secret("mqtt_password", self.base), "del-entorno-1")

    @unittest.skipIf(os.name == "nt", "chmod 0600 no es efectivo en Windows (la guarda se verifica en POSIX/CI)")
    def test_fichero_externo_ok(self):
        self._fichero("mqtt_password")
        self.assertEqual(secretos.load_secret("mqtt_password", self.base), "secreto-x-123")

    @unittest.skipIf(os.name == 'nt', 'Windows no aplica modos POSIX 0600')
    def test_permiso_abierto_rechazado(self):
        self._fichero("mqtt_password", mode=0o644)
        with self.assertRaises(secretos.SecretoError):
            secretos.load_secret("mqtt_password", self.base)

    def test_dentro_del_repo_rechazado(self):
        with self.assertRaises(secretos.SecretoError):
            secretos.load_secret("config.sim.json", secretos.REPO_ROOT / "Indoor-UWB" / "product")

    def test_symlink_rechazado(self):
        real = self._fichero("real_secret")
        link = self.base / "link_secret"
        link.symlink_to(real)
        with self.assertRaises(secretos.SecretoError):
            secretos.load_secret("link_secret", self.base)

    def test_ausente(self):
        with self.assertRaises(secretos.SecretoError):
            secretos.load_secret("no_existe", self.base)

    def test_vacio_rechazado(self):
        self._fichero("vacio", contenido="")
        with self.assertRaises(secretos.SecretoError):
            secretos.load_secret("vacio", self.base)


class TestScanner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_detecta_asignacion(self):
        (self.root / "conf.py").write_text('wifi_password = "casa' + '12345"\n')
        findings = secretos.scan_tree(self.root)
        self.assertEqual([(f[0], f[2]) for f in findings], [("conf.py", "asignacion-secreta")])

    def test_detecta_patrones_conocidos(self):
        (self.root / "a.txt").write_text("-----BEGIN OPENSSH " + "PRIVATE KEY-----\n")
        (self.root / "b.txt").write_text("token = ghp_" + "a" * 30 + "\n")
        reglas = {f[2] for f in secretos.scan_tree(self.root)}
        self.assertIn("pem-clave-privada", reglas)
        self.assertIn("github-token", reglas)

    def test_detecta_supabase_y_jwt(self):
        (self.root / "a.txt").write_text("sbp_" + "0123456789abcdef" * 2 + "01234567\n")
        (self.root / "b.txt").write_text(
            "eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 20 + "\n")
        reglas = {f[2] for f in secretos.scan_tree(self.root)}
        self.assertIn("supabase-token", reglas)
        self.assertIn("jwt", reglas)

    def test_detecta_define_de_firmware(self):
        (self.root / "cfg.h").write_text('#define WIFI_' + 'PASSWORD "casa' + '12345"\n')
        findings = secretos.scan_tree(self.root)
        self.assertEqual([(f[0], f[2]) for f in findings], [("cfg.h", "asignacion-secreta")])

    def test_placeholders_no_flaggean(self):
        (self.root / "ok.py").write_text(
            'password = "redacted"\napi_key = "example"\ntoken = None\npassword_file /etc/x/passwords\n')
        self.assertEqual(secretos.scan_tree(self.root), [])

    def test_binario_ignorado(self):
        (self.root / "fw.bin").write_bytes(b"\x00\x01" + b"password = \"casa12345\"\x00")
        self.assertEqual(secretos.scan_tree(self.root), [])

    def test_allowlist_con_motivo(self):
        (self.root / "conf.py").write_text('wifi_password = "casa' + '12345"\n')
        (self.root / secretos.ALLOW_FILE).write_text("conf.py:asignacion-secreta  # falso positivo documentado\n")
        self.assertEqual(secretos.scan_tree(self.root), [])

    def test_toolchain_ignorada(self):
        # .toolchain (bootstrap) trae SDKs de terceros: no es el repo.
        d = self.root / ".toolchain" / "jdk"
        d.mkdir(parents=True)
        (d / "jmxremote.password.template").write_text('pass' + 'word = "casa' + '12345"\n')
        self.assertEqual(secretos.scan_tree(self.root), [])

    def test_directorio_security_limpio(self):
        sec = Path(__file__).resolve().parents[1]
        self.assertEqual(secretos.scan_tree(sec), [])


if __name__ == "__main__":
    unittest.main()
