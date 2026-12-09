#!/usr/bin/env python3
"""Comprobacion host ESTATICA del sketch (no compila Arduino, no hardware).

No hay arduino-cli/PlatformIO en este entorno. Este test no sustituye una
compilacion: solo evita regresiones evidentes en los guards de MQTT auth/TLS
(por defecto OFF, sin setInsecure) y en la longitud de ANCHOR_BIAS_M.
"""
import importlib.util
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKETCH = ROOT / "firmware" / "tag" / "uwb_tag" / "uwb_tag.ino"


class FirmwareStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKETCH.read_text(encoding="utf-8")

    def test_mqtt_auth_tls_defaults_are_off(self):
        self.assertIn("#define MQTT_USE_TLS false", self.text)
        self.assertIn('#define MQTT_USER ""', self.text)
        self.assertIn('#define MQTT_PASS ""', self.text)
        self.assertIn('#define MQTT_CA_CERT ""', self.text)
        # No actual insecure TLS call (the word may appear in comments).
        self.assertNotRegex(self.text, r"\.setInsecure\s*\(")

    def test_tls_include_is_guarded_and_ca_configurable(self):
        self.assertRegex(
            self.text,
            r"#if\s+MQTT_USE_TLS\s*\n#include\s*<WiFiClientSecure\.h>")
        self.assertIn("espClient.setCACert(MQTT_CA_CERT)", self.text)
        self.assertIn("refusing to connect", self.text)

    def test_optional_credentials_only_used_when_set(self):
        self.assertIn("strlen(MQTT_USER) > 0", self.text)
        self.assertIn("client.connect(clientId.c_str(), MQTT_USER, MQTT_PASS)",
                      self.text)
        self.assertIn("client.connect(clientId.c_str())", self.text)

    def test_anchor_bias_length_equals_num_anchors(self):
        spec = importlib.util.spec_from_file_location(
            "check_firmware_config", ROOT / "tools" / "check_firmware_config.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        parsed = tool.parse_sketch(SKETCH)
        self.assertEqual(len(parsed["anchor_bias_m"]), parsed["num_anchors"])
        self.assertRegex(self.text, r"ANCHOR_BIAS_M\[NUM_ANCHORS\]")
        self.assertIsNone(re.search(r"ANCHOR_BIAS_M\[12\]", self.text))


if __name__ == "__main__":
    unittest.main()
