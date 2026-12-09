import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import android_release
import qr_provisioning


class FamilyPayloadTest(unittest.TestCase):
    def payload(self):
        return qr_provisioning.build_family_payload(
            "fam-1", "Familia García", "a1b2c3d4", "carmen-a1b2c3", "Carmen",
            "medio", "https://casa.supabase.co",
            "PUBLIC_ANON_KEY_1234567890", "0123456789ab", created_at_ms=1765000000000)

    def test_contract_fields(self):
        payload = self.payload()
        self.assertEqual(payload["v"], 1)
        self.assertEqual(payload["type"], "lazarillo.family-link")
        self.assertEqual(payload["family_id"], "fam-1")
        self.assertEqual(payload["elder_id"], "carmen-a1b2c3")
        self.assertEqual(payload["profile"], "medio")
        self.assertEqual(payload["supabase_anon_key"], "PUBLIC_ANON_KEY_1234567890")
        self.assertEqual(payload["device_claim_code"], "0123456789ab")
        self.assertEqual(payload["created_at"], 1765000000000)

    def test_deep_link_round_trip(self):
        payload = self.payload()
        link = qr_provisioning.family_deep_link(payload)
        self.assertTrue(link.startswith(qr_provisioning.FAMILY_DEEP_LINK_PREFIX))
        encoded = link[len(qr_provisioning.FAMILY_DEEP_LINK_PREFIX):]
        decoded = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        self.assertEqual(decoded, payload)

    def test_private_keys_are_rejected(self):
        self.assertFalse(qr_provisioning.is_public_anon_key("service_role_1234567890"))
        self.assertFalse(qr_provisioning.is_public_anon_key("private_key_1234567890"))
        role = base64.urlsafe_b64encode(b'{"role":"service_role"}').rstrip(b"=").decode()
        self.assertFalse(qr_provisioning.is_public_anon_key("eyJhbGciOiJub25lIn0." + role + ".firma"))
        with self.assertRaises(ValueError):
            qr_provisioning.build_family_payload(
                "fam-1", "F", "", "carmen", "Carmen", "esencial",
                "https://casa.supabase.co", "service_role_1234567890", "")
        with self.assertRaises(ValueError):
            qr_provisioning.build_family_payload(
                "fam-1", "F", "", "carmen", "Carmen", "esencial",
                "http://casa.supabase.co", "PUBLIC_ANON_KEY_1234567890", "")


class ProvisioningPayloadTest(unittest.TestCase):
    def test_provisioning_payload_has_checksums_and_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "lazarilloos.apk"
            apk.write_bytes(b"apk-de-prueba")
            pem = Path(tmp) / "cert.pem"
            pem.write_text(
                "-----BEGIN CERTIFICATE-----\n"
                + base64.b64encode(b"certificado-de-prueba").decode()
                + "\n-----END CERTIFICATE-----\n", encoding="ascii")
            signature = qr_provisioning.cert_sha256_b64url(pem)
            payload = qr_provisioning.build_provisioning_payload(
                apk, "https://example.test/lazarilloos.apk", signature)
            extra = qr_provisioning.EXTRA
            self.assertEqual(payload[extra + "PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME"],
                             qr_provisioning.COMPONENT)
            self.assertEqual(payload[extra + "PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM"],
                             qr_provisioning.sha256_b64url(apk))
            self.assertEqual(payload[extra + "PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM"],
                             signature)
            self.assertTrue(payload[extra + "PROVISIONING_SKIP_ENCRYPTION"])
            self.assertTrue(payload[extra + "PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED"])
            self.assertTrue(signature.endswith("=") is False)
            self.assertEqual(len(signature), 43)

    def test_http_apk_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "a.apk"
            apk.write_bytes(b"x")
            with self.assertRaises(ValueError):
                qr_provisioning.build_provisioning_payload(
                    apk, "http://example.test/a.apk", "A" * 43)


class ReleaseToolsTest(unittest.TestCase):
    MANIFEST = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    package="org.lazarillo.os"\n'
        '    android:versionCode="2"\n'
        '    android:versionName="2.0">\n'
        '</manifest>\n'
    )

    def test_manifest_bump_and_inspect(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "AndroidManifest.xml"
            manifest.write_text(self.MANIFEST, encoding="utf-8")
            android_release.bump_manifest(manifest, 3, "2.1")
            info = android_release.manifest_info(manifest)
            self.assertEqual(info["version_code"], 3)
            self.assertEqual(info["version_name"], "2.1")
            self.assertEqual(info["package"], "org.lazarillo.os")

    def test_apk_manifest_and_rollback_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "AndroidManifest.xml"
            manifest.write_text(self.MANIFEST, encoding="utf-8")
            apk = Path(tmp) / "app.apk"
            apk.write_bytes(b"apk")
            info = android_release.release_manifest(apk, manifest)
            self.assertEqual(len(info["sha256"]), 64)
            previous = Path(tmp) / "previous.json"
            previous.write_text(json.dumps({
                "package": "org.lazarillo.os", "version_code": 1, "path": str(apk)
            }), encoding="utf-8")
            current = Path(tmp) / "current.json"
            current.write_text(json.dumps(info), encoding="utf-8")
            plan = android_release.rollback_plan(current, previous)
            self.assertIn("-d", plan["command"])
            self.assertEqual(plan["previous_version_code"], 1)


class StaticOnboardingTest(unittest.TestCase):
    def test_setup_activity_is_declared_and_first_run_wired(self):
        manifest = (ROOT / "apps/lazarilloos/AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:name=".SetupActivity"', manifest)
        home = (ROOT / "apps/lazarilloos/src/org/lazarillo/os/HomeActivity.java").read_text(
            encoding="utf-8")
        self.assertIn("SetupFlow.shouldShowFirstRun", home)
        self.assertIn("SetupActivity.class", home)
        store = (ROOT / "apps/lazarilloos/src/org/lazarillo/os/LazarilloStore.java").read_text(
            encoding="utf-8")
        self.assertIn("SetupFlow.PREFS_KEY_COMPLETED", store)
        flow = (ROOT / "apps/lazarilloos/src/org/lazarillo/os/SetupFlow.java").read_text(
            encoding="utf-8")
        self.assertIn('"setup_completed"', flow)

    def test_onboarding_documents_exist(self):
        docs = ROOT / "docs"
        expected = {
            "ONBOARDING-PRODUCTO.md": ["modo simple", "kiosco", "QR", "OEM", "Play"],
            "QR-PROVISIONING.md": ["Device Owner", "PROVISIONING_DEVICE_ADMIN", "HTTPS", "checksum"],
            "DISTRIBUCION-ACTUALIZACIONES.md": ["versionCode", "rollback", "Play internal testing"],
            "OEM-TEST-MATRIX.md": ["Samsung", "Xiaomi", "Motorola", "PENDIENTE"],
        }
        for name, needles in expected.items():
            text = (docs / name).read_text(encoding="utf-8")
            for needle in needles:
                self.assertIn(needle, text, f"{name} no contiene {needle!r}")

    def test_payload_contract_is_in_both_apps(self):
        android = (ROOT / "apps/familia-android/src/org/lazarillo/familia/FamilyLinkPayload.java"
                   ).read_text(encoding="utf-8")
        ios = (ROOT / "apps/familia-ios/Sources/FamilyLinkPayload.swift").read_text(
            encoding="utf-8")
        for needle in ("family_id", "elder_id", "profile", "supabase_url",
                       "supabase_anon_key", "device_claim_code", "service_role"):
            self.assertIn(needle, android)
            self.assertIn(needle, ios)


if __name__ == "__main__":
    unittest.main()
