"""Tests host de security/auth.py (SIMULADO: ficheros temporales, sin red)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auth  # noqa: E402


class TestLoopback(unittest.TestCase):
    def test_loopback_ok(self):
        for host in ("127.0.0.1", "::1", "localhost"):
            auth.require_loopback(host)

    def test_externo_rechazado(self):
        for host in ("0.0.0.0", "192.168.1.10", "example.com", ""):
            with self.assertRaises(auth.AuthError):
                auth.require_loopback(host)


class TestTokenStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store_path = Path(self.tmp.name) / "tokens"

    def tearDown(self):
        self.tmp.cleanup()

    def _store_con(self, principal="puente", rol="admin"):
        token = auth.mint_token(self.store_path, principal, rol)
        return auth.TokenStore(self.store_path), token

    def test_mint_y_autentica(self):
        store, token = self._store_con()
        self.assertTrue(token.startswith("lzr_"))
        self.assertEqual(store.authenticate(token), "puente")

    def test_en_disco_solo_hash(self):
        _, token = self._store_con()
        contenido = self.store_path.read_text()
        self.assertNotIn(token, contenido)
        self.assertIn(auth.hash_token(token), contenido)

    def test_token_incorrecto_rechazado(self):
        store, _ = self._store_con()
        self.assertIsNone(store.authenticate("lzr_" + "0" * 48))
        self.assertIsNone(store.authenticate("corto"))
        self.assertIsNone(store.authenticate(""))
        self.assertIsNone(store.authenticate(None))

    @unittest.skipIf(os.name == "nt", "los permisos POSIX 0600 no se pueden verificar en Windows")
    def test_permisos_0600(self):
        self._store_con()
        self.assertEqual(os.stat(self.store_path).st_mode & 0o777, 0o600)

    def test_lineas_malformadas_rechazadas(self):
        self.store_path.write_text("sin-formato\n")
        with self.assertRaises(auth.AuthError):
            auth.TokenStore(self.store_path)

    def test_rol_desconocido_rechazado(self):
        self.store_path.write_text("a:superuser:" + "0" * 64 + "\n")
        with self.assertRaises(auth.AuthError):
            auth.TokenStore(self.store_path)

    def test_principal_duplicado_rechazado(self):
        auth.mint_token(self.store_path, "puente", "admin")
        auth.mint_token(self.store_path, "puente", "lectura")
        with self.assertRaises(auth.AuthError):
            auth.TokenStore(self.store_path)

    def test_comentarios_y_vacias_ok(self):
        self.store_path.write_text("# tokens\n\n")
        self.assertEqual(auth.TokenStore(self.store_path)._entries, {})

    def test_store_inexistente(self):
        with self.assertRaises(auth.AuthError):
            auth.TokenStore(self.store_path)


class TestAuthorize(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store_path = Path(self.tmp.name) / "tokens"

    def tearDown(self):
        self.tmp.cleanup()

    def _token(self, principal, rol):
        return auth.mint_token(self.store_path, principal, rol)

    def test_matriz_roles(self):
        casos = [
            ("admin", "escribir_config", True), ("admin", "administrar_credenciales", True),
            ("operador", "confirmar_evento", True), ("operador", "escribir_config", False),
            ("lectura", "leer_estado", True), ("lectura", "confirmar_evento", False),
            ("dispositivo", "publicar_telemetria", True), ("dispositivo", "leer_estado", False),
        ]
        for rol, accion, esperado in casos:
            self.assertEqual(auth.authorize(rol, accion), esperado, f"{rol}/{accion}")

    def test_accion_desconocida_denegada(self):
        self.assertFalse(auth.authorize("admin", "borrar_todo"))
        self.assertFalse(auth.authorize("nadie", "leer_estado"))

    def test_authorize_con_store_fail_closed(self):
        token = self._token("op", "operador")
        store = auth.TokenStore(self.store_path)
        principal, ok = store.authorize(token, "confirmar_evento")
        self.assertEqual((principal, ok), ("op", True))
        principal, ok = store.authorize(token, "escribir_config")
        self.assertEqual((principal, ok), ("op", False))
        principal, ok = store.authorize("lzr_" + "f" * 48, "leer_estado")
        self.assertEqual((principal, ok), (None, False))


if __name__ == "__main__":
    unittest.main()
