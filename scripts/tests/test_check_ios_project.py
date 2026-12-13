import plistlib
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_ios_project

try:
    import yaml
except ImportError:  # pragma: no cover - el validador falla claro sin PyYAML
    yaml = None

OLD = "ab" + "uel" + "o"

PROJECT = textwrap.dedent(
    """\
    name: LazarilloOSFamilia
    options:
      bundleIdPrefix: org.lazarillo
      deploymentTarget:
        iOS: "17.0"
    settings:
      base:
        SWIFT_VERSION: "5.10"
        PRODUCT_NAME: LazarilloOSFamilia
        PRODUCT_BUNDLE_IDENTIFIER: org.lazarillo.familia
        MARKETING_VERSION: "2.0"
        CURRENT_PROJECT_VERSION: "1"
    targets:
      LazarilloOSFamilia:
        type: application
        platform: iOS
        sources:
          - path: Sources
          - path: Resources
            buildPhase: resources
        info:
          path: Info.plist
          properties:
            CFBundleDisplayName: LazarilloOS Familia
            CFBundleDevelopmentRegion: es
            UILaunchScreen: {}
            NSMicrophoneUsageDescription: "Graba tu voz."
            NSPhotoLibraryUsageDescription: "Elige fotos."
            NSCameraUsageDescription: "Haz una foto."
            UISupportedInterfaceOrientations:
              - UIInterfaceOrientationPortrait
      FamiliaTests:
        type: bundle.unit-test
        platform: iOS
        deploymentTarget: "17.0"
        sources:
          - path: Tests
        dependencies:
          - target: LazarilloOSFamilia
        settings:
          base:
            GENERATE_INFOPLIST_FILE: YES
            PRODUCT_NAME: FamiliaTests
            PRODUCT_BUNDLE_IDENTIFIER: org.lazarillo.familia.tests
            TEST_HOST: "$(BUILT_PRODUCTS_DIR)/LazarilloOSFamilia.app/LazarilloOSFamilia"
            BUNDLE_LOADER: "$(TEST_HOST)"
    schemes:
      LazarilloOSFamilia:
        build:
          targets:
            LazarilloOSFamilia: all
            FamiliaTests: [test]
        test:
          config: Debug
          targets:
            - FamiliaTests
    """
)

PLIST_DATA = {
    "CFBundleDisplayName": "LazarilloOS Familia",
    "CFBundleDevelopmentRegion": "es",
    "CFBundleExecutable": "$(EXECUTABLE_NAME)",
    "CFBundleIdentifier": "$(PRODUCT_BUNDLE_IDENTIFIER)",
    "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundleName": "$(PRODUCT_NAME)",
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": "2.0",
    "CFBundleVersion": "1",
    "NSMicrophoneUsageDescription": "Graba tu voz.",
    "NSPhotoLibraryUsageDescription": "Elige fotos.",
    "NSCameraUsageDescription": "Haz una foto.",
    "UILaunchScreen": {},
    "UISupportedInterfaceOrientations": ["UIInterfaceOrientationPortrait"],
}


def _mutate(project, mutate):
    spec = yaml.safe_load(project)
    mutate(spec)
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)


@unittest.skipIf(yaml is None, "PyYAML no instalado")
class CheckIosProjectTests(unittest.TestCase):
    def make_repo(self, project=PROJECT, plist=None, files=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        ios = root / "apps" / "familia-ios"
        (ios / "Sources").mkdir(parents=True)
        (ios / "Sources" / "LazarilloOSFamiliaApp.swift").write_text(
            "import SwiftUI\n", encoding="utf-8"
        )
        (ios / "Resources" / "LazarilloArt").mkdir(parents=True)
        (ios / "Resources" / "LazarilloArt" / "nb_avatar_casa.jpg").write_bytes(
            b"\xff\xd8\xff"
        )
        (ios / "Tests").mkdir()
        (ios / "Tests" / "FamilyLinkTextTests.swift").write_text(
            "import XCTest\n", encoding="utf-8"
        )
        (ios / "project.yml").write_text(project, encoding="utf-8")
        (ios / "Info.plist").write_bytes(
            plistlib.dumps(dict(PLIST_DATA if plist is None else plist))
        )
        for rel, content in (files or {}).items():
            path = ios / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
        return root, ios

    def assert_error(self, errors, fragment):
        self.assertTrue(errors, "se esperaba al menos un error")
        self.assertIn(fragment, "\n".join(errors))

    def test_proyecto_valido(self):
        root, _ = self.make_repo()
        self.assertEqual(check_ios_project.check(root), [])

    def test_bundle_id_incorrecto(self):
        project = PROJECT.replace(
            "PRODUCT_BUNDLE_IDENTIFIER: org.lazarillo.familia\n",
            "PRODUCT_BUNDLE_IDENTIFIER: org.example.otra\n",
            1,
        )
        root, _ = self.make_repo(project=project)
        self.assert_error(check_ios_project.check(root), "PRODUCT_BUNDLE_IDENTIFIER")

    def test_falta_fuente_de_la_app(self):
        root, ios = self.make_repo()
        (ios / "Sources" / "LazarilloOSFamiliaApp.swift").unlink()
        self.assert_error(
            check_ios_project.check(root), "Sources/LazarilloOSFamiliaApp.swift"
        )

    def test_falta_directorio_de_recursos(self):
        root, ios = self.make_repo()
        shutil.rmtree(ios / "Resources" / "LazarilloArt")
        self.assert_error(check_ios_project.check(root), "Resources/LazarilloArt")

    def test_recursos_vacios(self):
        root, ios = self.make_repo()
        (ios / "Resources" / "LazarilloArt" / "nb_avatar_casa.jpg").unlink()
        self.assert_error(check_ios_project.check(root), "vacio")

    def test_nombre_anterior_en_project_yml(self):
        root, _ = self.make_repo(project=PROJECT + f"# {OLD}Art\n")
        self.assert_error(check_ios_project.check(root), "nombre anterior")

    def test_falta_target_de_tests(self):
        project = _mutate(PROJECT, lambda spec: spec["targets"].pop("FamiliaTests"))
        root, _ = self.make_repo(project=project)
        self.assert_error(check_ios_project.check(root), "FamiliaTests")

    def test_falta_esquema(self):
        project = _mutate(PROJECT, lambda spec: spec.pop("schemes"))
        root, _ = self.make_repo(project=project)
        self.assert_error(check_ios_project.check(root), "esquema")

    def test_test_host_incorrecto(self):
        def mutate(spec):
            spec["targets"]["FamiliaTests"]["settings"]["base"]["TEST_HOST"] = "mal"

        root, _ = self.make_repo(project=_mutate(PROJECT, mutate))
        self.assert_error(check_ios_project.check(root), "TEST_HOST")

    def test_falta_dependencia_de_la_app(self):
        def mutate(spec):
            spec["targets"]["FamiliaTests"].pop("dependencies")

        root, _ = self.make_repo(project=_mutate(PROJECT, mutate))
        self.assert_error(check_ios_project.check(root), "depender")

    def test_destination_ios_incorrecto(self):
        def mutate(spec):
            spec["options"]["deploymentTarget"]["iOS"] = "16.0"

        root, _ = self.make_repo(project=_mutate(PROJECT, mutate))
        self.assert_error(check_ios_project.check(root), "deploymentTarget")

    def test_info_plist_desincronizado(self):
        plist = dict(PLIST_DATA)
        plist["NSMicrophoneUsageDescription"] = "otra cosa"
        root, _ = self.make_repo(plist=plist)
        self.assert_error(
            check_ios_project.check(root), "NSMicrophoneUsageDescription"
        )

    def test_version_plist_divergente_de_project(self):
        plist = dict(PLIST_DATA)
        plist["CFBundleShortVersionString"] = "1.0"
        root, _ = self.make_repo(plist=plist)
        self.assert_error(check_ios_project.check(root), "CFBundleShortVersionString")

    def test_version_plist_placeholder(self):
        plist = dict(PLIST_DATA)
        plist["CFBundleShortVersionString"] = "$(MARKETING_VERSION)"
        plist["CFBundleVersion"] = "$(CURRENT_PROJECT_VERSION)"
        root, _ = self.make_repo(plist=plist)
        self.assertEqual(check_ios_project.check(root), [])

    def test_info_plist_invalido(self):
        root, _ = self.make_repo(files={"Info.plist": b"no es un plist"})
        self.assert_error(check_ios_project.check(root), "Info.plist")

    def test_falta_el_directorio_ios(self):
        with tempfile.TemporaryDirectory() as tmp:
            errors = check_ios_project.check(Path(tmp))
        self.assert_error(errors, "apps/familia-ios")


if __name__ == "__main__":
    unittest.main()
