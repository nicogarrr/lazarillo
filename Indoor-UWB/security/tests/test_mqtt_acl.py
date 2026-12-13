"""Tests host de security/mqtt_acl.py (SIMULADO: sin broker real)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mqtt_acl  # noqa: E402


class TestReglas(unittest.TestCase):
    def setUp(self):
        self.rules = mqtt_acl.default_policy(tag_ids=[7, 8])

    def test_tag_publica_solo_lo_suyo(self):
        self.assertTrue(mqtt_acl.check(self.rules, "tag7", "write", "uwb/tag/7/status"))
        self.assertTrue(mqtt_acl.check(self.rules, "tag7", "write", "uwb/tag/7/diag"))
        self.assertFalse(mqtt_acl.check(self.rules, "tag7", "write", "uwb/tag/8/status"))
        self.assertFalse(mqtt_acl.check(self.rules, "tag7", "read", "uwb/tag/7/status"))
        self.assertFalse(mqtt_acl.check(self.rules, "tag7", "write", "lazarillo/tag/7/state"))

    def test_puente(self):
        self.assertTrue(mqtt_acl.check(self.rules, "puente", "read", "uwb/tag/7/status"))
        self.assertTrue(mqtt_acl.check(self.rules, "puente", "read", "uwb/tag/8/diag"))
        self.assertTrue(mqtt_acl.check(self.rules, "puente", "write", "lazarillo/zone/salon/occupied"))
        self.assertTrue(mqtt_acl.check(self.rules, "puente", "write", "homeassistant/sensor/lz/config"))
        self.assertFalse(mqtt_acl.check(self.rules, "puente", "read", "lazarillo/tag/7/state"))


    def test_servicio_solo_lee_su_suscripcion(self):
        self.assertTrue(mqtt_acl.check(self.rules, "servicio", "read", "uwb/tag/7/status"))
        self.assertTrue(mqtt_acl.check(self.rules, "servicio", "read", "lazarillo/csi/1/activity"))
        self.assertFalse(mqtt_acl.check(self.rules, "servicio", "write", "uwb/tag/7/status"))
        self.assertFalse(mqtt_acl.check(self.rules, "servicio", "read", "uwb/tag/7/diag"))
        self.assertFalse(mqtt_acl.check(self.rules, "servicio", "read", "lazarillo/zone/salon/occupied"))

    def test_homeassistant(self):
        self.assertTrue(mqtt_acl.check(self.rules, "homeassistant", "read", "lazarillo/zone/salon/occupied"))
        self.assertFalse(mqtt_acl.check(self.rules, "homeassistant", "read", "uwb/tag/7/status"))
        self.assertFalse(mqtt_acl.check(self.rules, "homeassistant", "write", "lazarillo/x"))

    def test_operador_solo_lectura(self):
        self.assertTrue(mqtt_acl.check(self.rules, "operador", "read", "lazarillo/bridge/availability"))
        self.assertFalse(mqtt_acl.check(self.rules, "operador", "write", "lazarillo/cmd/x"))

    def test_desconocido_denegado(self):
        self.assertFalse(mqtt_acl.check(self.rules, "intruso", "read", "lazarillo/#"))

    def test_denegacion_por_defecto(self):
        self.assertFalse(mqtt_acl.check([], "admin", "read", "uwb/tag/7/status"))

    def test_publicacion_con_comodin_rechazada(self):
        rules = [mqtt_acl.AclRule("x", "allow", "write", "#")]
        self.assertFalse(mqtt_acl.check(rules, "x", "write", "uwb/tag/+/status"))

    def test_deny_explícita_gana_por_orden(self):
        rules = [
            mqtt_acl.AclRule("p", "deny", "write", mqtt_acl.ALERTAS_TOPIC + "/#"),
            mqtt_acl.AclRule("p", "allow", "write", "lazarillo/#"),
        ]
        self.assertFalse(mqtt_acl.check(rules, "p", "write", "lazarillo/alertas/caida"))
        self.assertTrue(mqtt_acl.check(rules, "p", "write", "lazarillo/tag/7/state"))

    def test_csi_no_publica_alertas(self):
        # La CSI es advisory: ningún principal csi escribe ni lee alertas.
        filtro = mqtt_acl.ALERTAS_TOPIC
        base = filtro[:-2] if filtro.endswith("/#") else filtro
        self.assertFalse(mqtt_acl.check(self.rules, "csi", "write", base + "/caida"))
        self.assertFalse(mqtt_acl.check(self.rules, "csi", "read", base + "/caida"))

    def test_filtro_invalido_rechazado(self):
        with self.assertRaises(mqtt_acl.AclError):
            mqtt_acl.AclRule("x", "allow", "read", "uwb/#/status/#")


class TestExportadores(unittest.TestCase):
    def test_acl_file_roundtrip(self):
        rules = mqtt_acl.default_policy(tag_ids=[7])
        text = mqtt_acl.acl_file_text(rules)
        parsed = mqtt_acl.parse_acl_file(text)
        for rule in rules:
            for op in (["read", "write"] if rule.op == "readwrite" else [rule.op]):
                for topic in ("uwb/tag/7/status", "lazarillo/zone/x/occupied", "homeassistant/status"):
                    self.assertEqual(
                        mqtt_acl.check(parsed, rule.principal, op, topic),
                        mqtt_acl.check(rules, rule.principal, op, topic),
                        f"{rule.principal} {op} {topic}")

    def test_acl_file_rechaza_deny(self):
        rules = [mqtt_acl.AclRule("p", "deny", "write", mqtt_acl.ALERTAS_TOPIC)]
        with self.assertRaises(mqtt_acl.AclError):
            mqtt_acl.acl_file_text(rules)

    def test_conf_minima_segura(self):
        conf = mqtt_acl.mosquitto_conf_text()
        self.assertIn("listener 8883 127.0.0.1", conf)
        self.assertIn("allow_anonymous false", conf)
        self.assertIn("password_file ", conf)
        self.assertIn("acl_file ", conf)
        self.assertIn("tls_version tlsv1.3", conf)
        self.assertNotIn("listener 1883", conf)

    def test_conf_rechaza_no_loopback(self):
        with self.assertRaises(mqtt_acl.AclError):
            mqtt_acl.mosquitto_conf_text(host="0.0.0.0")

    def test_ejemplos_comprometidos_coinciden_con_generador(self):
        sec = Path(__file__).resolve().parents[1]
        # Los ejemplos pueden estar en CRLF (checkout Windows); el generador
        # emite LF. Normalizamos solo el final de línea, no el contenido.
        conf_ej = (sec / "mosquitto" / "mosquitto.conf.example").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertTrue(conf_ej.endswith(mqtt_acl.mosquitto_conf_text()))
        acl_ej = (sec / "mosquitto" / "acl_file.example").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertTrue(acl_ej.endswith(mqtt_acl.acl_file_text(mqtt_acl.default_policy(tag_ids=[7]))))


if __name__ == "__main__":
    unittest.main()
