#!/usr/bin/env python3
import base64
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qr_provisioning as qr


def url_b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


class ChecksumTest(unittest.TestCase):
    def test_checksum_sin_padding_y_url_safe(self):
        value = qr.checksum_bytes(b"lazarillo")
        self.assertEqual(43, len(value))
        self.assertNotIn("=", value)
        self.assertNotIn("+", value)
        self.assertNotIn("/", value)
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        self.assertEqual(hashlib.sha256(b"lazarillo").digest(), raw)

    def test_apk_checksum_lee_el_fichero_completo(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "lazarilloos.apk"
            apk.write_bytes(b"PK\x03\x04" + b"x" * 200000)
            self.assertEqual(url_b64(hashlib.sha256(apk.read_bytes()).digest()), qr.apk_checksum(apk))

    def test_checksum_invalido(self):
        for value in ["", "abc", "A" * 42, "A" * 44, "A" * 43 + "!", "A" * 42 + "=="]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    qr.validate_checksum(value, "checksum")

    def test_checksum_con_padding_valido(self):
        value = url_b64(hashlib.sha256(b"x").digest()) + "="
        self.assertEqual(value, qr.validate_checksum(value, "checksum"))


class ManifestTest(unittest.TestCase):
    def test_componente_por_defecto_coincide_con_el_manifest(self):
        manifest = Path(__file__).resolve().parents[1] / "AndroidManifest.xml"
        root = ET.parse(manifest).getroot()
        package = root.attrib["package"]
        android = "{http://schemas.android.com/apk/res/android}"
        receivers = [
            r.attrib.get(android + "name")
            for r in root.findall(".//receiver")
        ]
        self.assertIn(".LazarilloDeviceAdminReceiver", receivers)
        self.assertEqual(
            f"{package}/{package}.LazarilloDeviceAdminReceiver", qr.COMPONENT
        )


class PayloadTest(unittest.TestCase):
    def test_package_checksum_y_campos_minimos(self):
        checksum = url_b64(hashlib.sha256(b"apk").digest())
        payload = qr.build_payload(
            qr.COMPONENT,
            "https://example.org/lazarilloos.apk",
            package_checksum=checksum,
        )
        self.assertEqual(qr.COMPONENT, payload[qr.K_COMPONENT])
        self.assertEqual("https://example.org/lazarilloos.apk", payload[qr.K_LOCATION])
        self.assertEqual(checksum, payload[qr.K_PACKAGE_CHECKSUM])
        self.assertNotIn(qr.K_SIGNATURE_CHECKSUM, payload)

    def test_signature_checksum_no_lleva_package(self):
        signature = url_b64(hashlib.sha256(b"cert").digest())
        payload = qr.build_payload(
            "org.lazarillo.os/.LazarilloDeviceAdminReceiver",
            "https://example.org/a.apk",
            signature_checksum=signature,
        )
        self.assertEqual(signature, payload[qr.K_SIGNATURE_CHECKSUM])
        self.assertNotIn(qr.K_PACKAGE_CHECKSUM, payload)

    def test_exige_exactamente_un_checksum(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        with self.assertRaises(ValueError):
            qr.build_payload(qr.COMPONENT, "https://example.org/a.apk")
        with self.assertRaises(ValueError):
            qr.build_payload(
                qr.COMPONENT,
                "https://example.org/a.apk",
                package_checksum=checksum,
                signature_checksum=checksum,
            )

    def test_rechaza_http_y_url_sin_host(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        for url in ["http://example.org/a.apk", "https:///a.apk", "https://exa mple.org/a.apk"]:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    qr.build_payload(qr.COMPONENT, url, package_checksum=checksum)

    def test_rechaza_componente_invalido(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        for component in ["org.lazarillo.os", "org.lazarillo.os/", "/Receiver", "a/b"]:
            with self.subTest(component=component):
                with self.assertRaises(ValueError):
                    qr.build_payload(component, "https://example.org/a.apk", package_checksum=checksum)

    def test_wifi_y_extras(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        payload = qr.build_payload(
            qr.COMPONENT,
            "https://example.org/a.apk",
            package_checksum=checksum,
            wifi_ssid="Casa",
            wifi_password="secreto",
            wifi_security="wpa",
            locale="es-ES",
            time_zone="Europe/Madrid",
            skip_encryption=True,
            leave_all_system_apps_enabled=False,
            admin_extras={"config_token": "abc", "attempts": 1, "debug": False},
        )
        self.assertEqual("Casa", payload[qr.K_WIFI_SSID])
        self.assertEqual("secreto", payload[qr.K_WIFI_PASSWORD])
        self.assertEqual("WPA", payload[qr.K_WIFI_SECURITY])
        self.assertEqual("es-ES", payload[qr.K_LOCALE])
        self.assertEqual("Europe/Madrid", payload[qr.K_TIME_ZONE])
        self.assertIs(True, payload[qr.K_SKIP_ENCRYPTION])
        self.assertIs(False, payload[qr.K_LEAVE_SYSTEM_APPS])
        self.assertEqual(
            {"config_token": "abc", "attempts": 1, "debug": False},
            payload[qr.K_ADMIN_EXTRAS],
        )

    def test_wifi_password_sin_ssid_falla(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        with self.assertRaises(ValueError):
            qr.build_payload(
                qr.COMPONENT,
                "https://example.org/a.apk",
                package_checksum=checksum,
                wifi_password="secreto",
            )

    def test_seguridad_wifi_invalida(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        with self.assertRaises(ValueError):
            qr.build_payload(
                qr.COMPONENT,
                "https://example.org/a.apk",
                package_checksum=checksum,
                wifi_ssid="Casa",
                wifi_security="WPA3",
            )

    def test_extras_no_planos_fallan(self):
        with self.assertRaises(ValueError):
            qr.validate_admin_extras({"nested": {"a": 1}})
        with self.assertRaises(ValueError):
            qr.validate_admin_extras({"list": [1, 2]})
        with self.assertRaises(ValueError):
            qr.validate_admin_extras({"": "x"})

    def test_json_compacto_es_una_linea(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        payload = qr.build_payload(qr.COMPONENT, "https://example.org/a.apk", package_checksum=checksum)
        text = qr.render(payload)
        self.assertNotIn("\n", text)
        self.assertEqual(payload, json.loads(text))


class CliTest(unittest.TestCase):
    def test_cli_escribe_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "lazarilloos.apk"
            apk.write_bytes(b"apk")
            out = Path(tmp) / "payload.json"
            code = qr.main(
                [
                    "--apk",
                    str(apk),
                    "--apk-url",
                    "https://example.org/lazarilloos.apk",
                    "--output",
                    str(out),
                ]
            )
            self.assertEqual(0, code)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(qr.COMPONENT, payload[qr.K_COMPONENT])
            self.assertEqual(url_b64(hashlib.sha256(b"apk").digest()), payload[qr.K_PACKAGE_CHECKSUM])

    def test_cli_imprime_stdout(self):
        checksum = url_b64(hashlib.sha256(b"x").digest())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = qr.main(
                [
                    "--package-checksum",
                    checksum,
                    "--apk-url",
                    "https://example.org/a.apk",
                ]
            )
        self.assertEqual(0, code)
        self.assertEqual(checksum, json.loads(buf.getvalue())[qr.K_PACKAGE_CHECKSUM])

    def test_cli_acepta_extras_con_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "lazarilloos.apk"
            apk.write_bytes(b"apk")
            extras = Path(tmp) / "extras.json"
            extras.write_bytes(b'\xef\xbb\xbf{"config_token":"abc"}')
            out = Path(tmp) / "payload.json"
            code = qr.main(
                [
                    "--apk",
                    str(apk),
                    "--apk-url",
                    "https://example.org/lazarilloos.apk",
                    "--admin-extras-file",
                    str(extras),
                    "--output",
                    str(out),
                ]
            )
            self.assertEqual(0, code)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual({"config_token": "abc"}, payload[qr.K_ADMIN_EXTRAS])

    def test_cli_rechaza_apk_y_firma(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                qr.main(
                    [
                        "--apk",
                        "no-existe.apk",
                        "--signature-checksum",
                        url_b64(hashlib.sha256(b"x").digest()),
                        "--apk-url",
                        "https://example.org/a.apk",
                    ]
                )
        self.assertEqual(2, ctx.exception.code)

    def test_cli_sin_checksum_falla(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                qr.main(["--apk-url", "https://example.org/a.apk"])
        self.assertEqual(2, ctx.exception.code)

    def test_cli_apk_inexistente_devuelve_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()):
                code = qr.main(
                    [
                        "--apk",
                        str(Path(tmp) / "no.apk"),
                        "--apk-url",
                        "https://example.org/a.apk",
                    ]
                )
        self.assertEqual(2, code)


if __name__ == "__main__":
    unittest.main()
