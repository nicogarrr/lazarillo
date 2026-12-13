"""CSI auth key provisioning regressions; hardware/NVS generation mocked.

The key is the same secret the host service loads for udp.auth
(modules/fusion/csi_wire.py). It must reach NVS security/csi_auth_key,
never host state or output, and a reprovision must resupply it or
explicitly clear it -- silently dropping it would either break a
service requiring udp.auth or downgrade the node to unsigned vitals.
"""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location(
    "provision_csi_auth", Path(__file__).resolve().parents[1] / "provision.py")
provision = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(provision)
FAKE_KEY = "cd" * 32
FAKE_OTA = "ab" * 32


class CsiAuthProvisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.state = str(self.root / "state")
        self.base = ["--port", "COM7", "--state-dir", self.state,
                     "--ssid", "test-network", "--password", "synthetic-password",
                     "--target-ip", "192.0.2.1"]
        self.csv = []

    def tearDown(self):
        self.temp.cleanup()

    def key_file(self, value=FAKE_KEY, name="csi-key.txt"):
        path = self.root / name
        path.write_bytes(value.encode("ascii"))
        path.chmod(0o600)
        return str(path)

    def run_main(self, *options, generator_error=None):
        def generate(csv, _size):
            self.csv.append(csv)
            if generator_error:
                raise generator_error
            return b"synthetic-nvs"

        out, err = io.StringIO(), io.StringIO()
        old_cwd = os.getcwd()
        try:
            os.chdir(self.root)
            with mock.patch.object(sys, "argv", ["provision.py", *self.base, *options]), \
                    mock.patch.object(provision, "read_chip_mac", return_value=None) as read_mac, \
                    mock.patch.object(provision, "flash_nvs") as flash, \
                    mock.patch.object(provision, "generate_nvs_binary", side_effect=generate), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = 0
                try:
                    provision.main()
                except SystemExit as exc:
                    code = exc.code
            return code, out.getvalue(), err.getvalue(), read_mac, flash
        finally:
            os.chdir(old_cwd)

    def test_key_reaches_security_namespace_but_never_state_or_output(self):
        code, out, err, _, flash = self.run_main(
            "--csi-auth-key-file", self.key_file())
        self.assertEqual(code, 0)
        flash.assert_called_once()
        rows = list(provision.csv.reader(io.StringIO(self.csv[-1])))
        namespace = rows.index(["security", "namespace", "", ""])
        self.assertEqual(rows[namespace + 1],
                         ["csi_auth_key", "data", "string", FAKE_KEY])
        saved = Path(provision._state_path_for("COM7", self.state)).read_text()
        self.assertNotIn(FAKE_KEY, saved + out + err)
        self.assertNotIn('"csi_auth_key"', saved)
        self.assertTrue(json.loads(saved)[provision.CSI_AUTH_STATE_KEY])
        code, out, err, read_mac, flash = self.run_main("--state", "--show-secrets")
        self.assertEqual(code, 0)
        self.assertNotIn(FAKE_KEY, out + err)
        read_mac.assert_not_called()
        flash.assert_not_called()

    def test_ota_and_csi_keys_share_one_security_namespace(self):
        code, out, err, _, _ = self.run_main(
            "--ota-psk-file", self.key_file(FAKE_OTA, "ota.txt"),
            "--csi-auth-key-file", self.key_file())
        self.assertEqual(code, 0)
        rows = list(provision.csv.reader(io.StringIO(self.csv[-1])))
        self.assertEqual(rows.count(["security", "namespace", "", ""]), 1)
        namespace = rows.index(["security", "namespace", "", ""])
        self.assertEqual(rows[namespace + 1], ["ota_psk", "data", "string", FAKE_OTA])
        self.assertEqual(rows[namespace + 2],
                         ["csi_auth_key", "data", "string", FAKE_KEY])
        self.assertNotIn(FAKE_KEY + FAKE_OTA, out + err)

    def test_known_key_must_be_resupplied_or_explicitly_removed(self):
        self.run_main("--csi-auth-key-file", self.key_file())
        self.csv.clear()
        code, _, err, _, flash = self.run_main("--node-id", "2")
        self.assertEqual(code, 2)
        self.assertIn("keys are not cached", err)
        self.assertEqual(self.csv, [])
        flash.assert_not_called()
        code, _, _, _, flash = self.run_main("--clear-csi-auth-key")
        self.assertEqual(code, 0)
        flash.assert_called_once()
        self.assertNotIn("csi_auth_key", self.csv[-1])
        self.assertFalse(
            provision.load_state("COM7", self.state)[provision.CSI_AUTH_STATE_KEY])

    def test_validation_window_mirrors_firmware_and_service(self):
        for value in ["", "a" * 31, "a" * 129, "a" * 20 + " " + "a" * 20,
                      "a" * 40 + "\n", "é" * 40]:
            with self.subTest(length=len(value)):
                code, out, err, read_mac, flash = self.run_main(
                    "--csi-auth-key", value)
                self.assertEqual(code, 2)
                self.assertIn("32-128 printable ASCII", err)
                if len(value) > 20:
                    self.assertNotIn(value, out + err)
                read_mac.assert_not_called()
                flash.assert_not_called()
        for length in (32, 128):
            self.assertEqual(
                provision.validate_csi_auth_key("k" * length), "k" * length)

    def test_file_validation_allows_one_newline_and_rejects_oversize(self):
        for suffix in ["", "\n", "\r\n"]:
            self.assertEqual(
                provision.read_csi_auth_key_file(self.key_file(FAKE_KEY + suffix)),
                FAKE_KEY)
        for value in [FAKE_KEY + "\n\n", "a" * 10000, "short"]:
            with self.assertRaises(ValueError):
                provision.read_csi_auth_key_file(self.key_file(value))
        with self.assertRaises(ValueError):
            provision.read_csi_auth_key_file(str(self.root))
        with self.assertRaises(ValueError):
            provision.read_csi_auth_key_file(str(self.root / "missing"))

    @unittest.skipIf(sys.platform == "win32", "POSIX permission/symlink model")
    def test_file_rejects_insecure_permissions_and_symlinks(self):
        key = Path(self.key_file())
        key.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "owner-only"):
            provision.read_csi_auth_key_file(str(key))
        key.chmod(0o600)
        link = self.root / "csi-key-link"
        link.symlink_to(key)
        with self.assertRaisesRegex(ValueError, "not a symlink"):
            provision.read_csi_auth_key_file(str(link))

    def test_generator_failure_redacts_key_from_diagnostic(self):
        code, out, err, _, flash = self.run_main(
            "--csi-auth-key-file", self.key_file(),
            generator_error=RuntimeError(FAKE_KEY))
        self.assertEqual(code, 1)
        self.assertNotIn(FAKE_KEY, out + err)
        flash.assert_not_called()

    def test_state_writer_strips_key_as_backstop(self):
        path = provision.save_state("COM7", self.state, {"csi_auth_key": FAKE_KEY})
        self.assertNotIn(FAKE_KEY, Path(path).read_text())
        self.assertTrue(
            provision.load_state("COM7", self.state)[provision.CSI_AUTH_STATE_KEY])


if __name__ == "__main__":
    unittest.main()
