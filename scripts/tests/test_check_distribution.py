import hashlib
import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_distribution as guard
import make_official_release as maker


def manifest(package, code, name, min_sdk, target=36):
    return (
        f'<manifest package="{package}" android:versionCode="{code}" '
        f'android:versionName="{name}">\n'
        f'<uses-sdk android:minSdkVersion="{min_sdk}" '
        f'android:targetSdkVersion="{target}" />'
        '<application android:allowBackup="false" '
        'android:usesCleartextTraffic="false" /></manifest>\n'
    )


def build_sh(release_env, signer_env, min_sdk, target=36):
    return (
        "#!/usr/bin/env bash\n"
        f'if [ "${{{release_env}:-0}}" = "1" ]; then echo release; fi\n'
        f'EXPECTED="${{{signer_env}:-}}"\n'
        f'aapt2 link --min-sdk-version {min_sdk} '
        f'--target-sdk-version {target}\n'
        f'd8 --min-api {min_sdk}\n'
        'apksigner verify app.apk\n'
    )


def run_sh(min_sdk, target=36):
    return (f'aapt2 link --min-sdk-version {min_sdk} '
            f'--target-sdk-version {target}\n')


GITIGNORE = "\n".join([
    "*.jks", "*.keystore", "*.aab", "*.ipa", "*.p12", "*.mobileprovision",
    "apps/*/keystore/", "apps/*/build/", "*.apk", "*.env", ".env.*",
    "!**/.env.example", "",
])


class ReleaseGuardTests(unittest.TestCase):
    def make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for app, package, code, name, min_sdk, rel_env, sign_env in (
            ("lazarilloos", "org.lazarillo.os", 2, "2.0", 28,
             "LAZARILLO_RELEASE", "LAZARILLO_EXPECTED_SIGNER_SHA256"),
            ("familia-android", "org.lazarillo.familia", 2, "2.0", 26,
             "FAMILIA_RELEASE", "FAMILIA_EXPECTED_SIGNER_SHA256"),
        ):
            base = root / "apps" / app
            (base / "tests").mkdir(parents=True)
            (base / "AndroidManifest.xml").write_text(
                manifest(package, code, name, min_sdk), encoding="utf-8")
            (base / "build.sh").write_text(
                build_sh(rel_env, sign_env, min_sdk), encoding="utf-8")
            (base / "tests/run.sh").write_text(
                run_sh(min_sdk), encoding="utf-8")
        ios = root / "apps/familia-ios"
        ios.mkdir(parents=True)
        (ios / "project.yml").write_text(
            'settings:\n  base:\n'
            '    PRODUCT_BUNDLE_IDENTIFIER: org.lazarillo.familia\n'
            '    MARKETING_VERSION: "2.0"\n'
            '    CURRENT_PROJECT_VERSION: "1"\n'
            '      - path: PrivacyInfo.xcprivacy\n', encoding="utf-8")
        (ios / "PrivacyInfo.xcprivacy").write_bytes(plistlib.dumps({
            "NSPrivacyTracking": False,
            "NSPrivacyCollectedDataTypes": [
                {"NSPrivacyCollectedDataType": kind,
                 "NSPrivacyCollectedDataTypeLinked": True,
                 "NSPrivacyCollectedDataTypeTracking": False,
                 "NSPrivacyCollectedDataTypePurposes": [
                     "NSPrivacyCollectedDataTypePurposeAppFunctionality"]}
                for kind in guard.REQUIRED_PRIVACY_TYPES],
            "NSPrivacyAccessedAPITypes": [{
                "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults",
                "NSPrivacyAccessedAPITypeReasons": ["CA92.1"]}],
        }))
        (ios / "Info.plist").write_bytes(plistlib.dumps({
            "CFBundleShortVersionString": "$(MARKETING_VERSION)",
            "CFBundleVersion": "$(CURRENT_PROJECT_VERSION)",
        }))
        (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
        docs = root / "docs"
        docs.mkdir()
        (docs / "DISTRIBUCION.md").write_text(
            "| LazarilloOS (mayor, Android) | 2.0 / code 2 |\n"
            "| LazarilloOS Familia (Android) | 2.0 / code 2 |\n"
            "| LazarilloOS Familia (iOS) | 2.0 / build 1 |\n",
            encoding="utf-8")
        (docs / "ETIQUETAS-PRIVACIDAD-TIENDAS.md").write_text(
            "\n".join(guard.REQUIRED_PRIVACY_TYPES), encoding="utf-8")
        installer = root / "apps/lazarilloos/web-installer"
        installer.mkdir(parents=True)
        (installer / "official-release.json").write_text(
            "null\n", encoding="utf-8")
        return root

    def assert_error(self, root, needle):
        errors = guard.check(root)
        self.assertTrue(any(needle in e for e in errors),
                        f"{needle!r} no esta en {errors}")

    def test_repo_coherente(self):
        self.assertEqual(guard.check(self.make_repo()), [])

    def test_min_sdk_de_tests_diverge_del_manifest(self):
        # El fallo real que motivo la guarda: Familia minSdk 26 en la app
        # y --min-sdk-version 28 en tests/run.sh.
        root = self.make_repo()
        path = root / "apps/familia-android/tests/run.sh"
        path.write_text(run_sh(28), encoding="utf-8")
        self.assert_error(root, "familia-android/tests/run.sh")

    def test_version_ios_dura_divergente(self):
        root = self.make_repo()
        (root / "apps/familia-ios/Info.plist").write_bytes(plistlib.dumps({
            "CFBundleShortVersionString": "1.0",
            "CFBundleVersion": "1",
        }))
        self.assert_error(root, "CFBundleShortVersionString")

    def test_privacidad_sin_audio_de_voz(self):
        # La voz grabada para la medicina se sube al Supabase familiar:
        # sin AudioData la etiqueta de App Store miente.
        root = self.make_repo()
        path = root / "apps/familia-ios/PrivacyInfo.xcprivacy"
        data = plistlib.loads(path.read_bytes())
        data["NSPrivacyCollectedDataTypes"] = [
            e for e in data["NSPrivacyCollectedDataTypes"]
            if not e["NSPrivacyCollectedDataType"].endswith("AudioData")]
        path.write_bytes(plistlib.dumps(data))
        self.assert_error(root, "AudioData")

    def test_privacidad_con_tracking(self):
        root = self.make_repo()
        path = root / "apps/familia-ios/PrivacyInfo.xcprivacy"
        data = plistlib.loads(path.read_bytes())
        data["NSPrivacyCollectedDataTypes"][0][
            "NSPrivacyCollectedDataTypeTracking"] = True
        path.write_bytes(plistlib.dumps(data))
        self.assert_error(root, "Tracking debe ser false")

    def test_bump_sin_actualizar_tabla_distribucion(self):
        root = self.make_repo()
        path = root / "apps/familia-android/AndroidManifest.xml"
        path.write_text(path.read_text().replace(
            'android:versionName="2.0"', 'android:versionName="2.1"'))
        self.assert_error(root, "tabla de versiones")

    def test_etiquetas_tienda_incompletas(self):
        root = self.make_repo()
        path = root / "docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md"
        path.write_text(path.read_text().replace("AudioData", "Audio"))
        self.assert_error(root, "ETIQUETAS-PRIVACIDAD-TIENDAS")

    def test_build_sin_release_fail_closed(self):
        root = self.make_repo()
        path = root / "apps/lazarilloos/build.sh"
        path.write_text(path.read_text().replace("LAZARILLO_RELEASE", "X"))
        self.assert_error(root, "fail-closed")

    def test_gitignore_sin_material_de_firma(self):
        root = self.make_repo()
        (root / ".gitignore").write_text("*.jks\n", encoding="utf-8")
        self.assert_error(root, ".gitignore: falta *.keystore")

    def test_official_release_version_divergente(self):
        root = self.make_repo()
        path = root / "apps/lazarilloos/web-installer/official-release.json"
        path.write_text(json.dumps({
            "version": "9.9", "apkSha256": "a" * 64,
            "signerSha256": "b" * 64, "apkBytes": 10}), encoding="utf-8")
        self.assert_error(root, "official-release.json: version")

    def test_official_release_valida(self):
        root = self.make_repo()
        path = root / "apps/lazarilloos/web-installer/official-release.json"
        path.write_text(json.dumps({
            "version": "2.0", "apkSha256": "a" * 64,
            "signerSha256": "b" * 64, "apkBytes": 10}), encoding="utf-8")
        self.assertEqual(guard.check(root), [])


class MakeOfficialReleaseTests(unittest.TestCase):
    def test_build_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "lazarilloos.apk"
            apk.write_bytes(b"fake-apk-bytes")
            release = maker.build_release(apk, "2.0", "c" * 64)
            self.assertEqual(release["apkBytes"], 14)
            self.assertEqual(
                release["apkSha256"],
                hashlib.sha256(b"fake-apk-bytes").hexdigest())

    def test_huella_invalida(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "x.apk"
            apk.write_bytes(b"x")
            with self.assertRaises(ValueError):
                maker.build_release(apk, "2.0", "no-es-una-huella")


if __name__ == "__main__":
    unittest.main()
