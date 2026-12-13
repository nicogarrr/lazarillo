"""Tests estaticos del bootstrap de toolchain local (sin descargar nada).

El bootstrap real se verifica corriendo los bancos tras instalar; aqui se
fija el contrato: perfiles, versiones con sha256, dry-run sin efectos,
CHROME_BIN/REQUIRE_DENO cableados y .toolchain fuera del repo.
"""
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / "scripts" / "bootstrap_toolchain.sh"


def run_boot(*args, env_extra=None):
    env = dict(os.environ)
    env.pop("LAZARILLO_TOOLCHAIN", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ["bash", str(BOOT), *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
    )


class BootstrapToolchainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = BOOT.read_text(encoding="utf-8")

    def test_syntax_and_help(self):
        subprocess.run(["bash", "-n", str(BOOT)], check=True)
        out = run_boot("--help")
        self.assertEqual(out.returncode, 0, out.stderr)
        for profile in ("python", "deno", "browser", "android", "rust",
                        "postgres", "cjson", "esp32", "local", "all"):
            self.assertIn(profile, out.stdout)

    def test_unknown_profile_fails(self):
        out = run_boot("no-existe")
        self.assertEqual(out.returncode, 2)
        self.assertIn("perfil desconocido", out.stderr)

    def test_pinned_versions_have_sha256(self):
        for var in ("DENO_SHA256", "CHROME_SHA256", "JDK_SHA256",
                    "MAVEN_SHA256", "ANDROID_PLATFORM_SHA256",
                    "ANDROID_BUILDTOOLS_SHA256", "CJSON_SHA256", "ARDUINOJSON_SHA256", "POSTGRES_SHA256"):
            match = re.search(rf'^{var}="([0-9a-f]{{64}})"', self.text, re.M)
            self.assertIsNotNone(match, f"{var} sin sha256 fijado")
        for var in ("DENO_VERSION", "CHROME_VERSION", "JDK_VERSION",
                    "MAVEN_VERSION", "RUST_TOOLCHAIN", "CJSON_VERSION"):
            self.assertRegex(self.text, rf'(?m)^{var}="[^"]+"', var)

    def test_dry_run_downloads_nothing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tc = os.path.join(tmp, "toolchain")
            out = run_boot("--dry-run", "deno", "browser", "cjson",
                           env_extra={"LAZARILLO_TOOLCHAIN": tc})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("[dry-run]", out.stdout)
            self.assertFalse(os.path.exists(tc),
                             "dry-run no debe crear la toolchain")

    def test_check_reports_missing_without_failing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = run_boot("check", env_extra={
                "LAZARILLO_TOOLCHAIN": os.path.join(tmp, "tc")})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("FALTA", out.stdout)

    def test_no_secrets_or_home_writes(self):
        # El puente de proxy lee credenciales del entorno; el bootstrap no
        # debe incrustar ninguna ni escribir fuera de $TC.
        self.assertNotRegex(self.text, r"(?i)(password|token|secret)\s*=\s*\"[^\"]+\"")
        self.assertIn(".toolchain", self.text)
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".toolchain/", gitignore)

    def test_chrome_bin_and_require_deno_wired(self):
        product_ui = (ROOT / "Indoor-UWB/product-ui/tests/run_tests.sh").read_text()
        self.assertIn("CHROME_BIN", product_ui)
        browser = (ROOT / "Indoor-UWB/product-ui/tests/test_ui_browser.mjs").read_text()
        self.assertIn("process.env.CHROME_BIN", browser)
        edge = (ROOT / "scripts/test_edge_functions.sh").read_text()
        self.assertIn("REQUIRE_DENO", edge)
        self.assertIn("bootstrap_toolchain.sh deno", edge)

    def test_proxy_bridge_is_localhost_only(self):
        bridge = (ROOT / "scripts/proxy_bridge.py").read_text(encoding="utf-8")
        self.assertIn('bind(("127.0.0.1"', bridge)
        # Nunca loguea la credencial: solo metodo y destino.
        self.assertNotIn("print(AUTH", bridge)
        self.assertNotIn("print(auth", bridge)


if __name__ == "__main__":
    unittest.main()
