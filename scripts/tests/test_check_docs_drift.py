import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_docs_drift as drift


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_tree(root):
    write(root, "supabase/migrations/001_base.sql", "-- base\n")
    write(root, "supabase/migrations/002_extra.sql", "-- extra\n")
    write(root, "supabase/tests/test_001_base.sql", "-- test\n")
    write(root, "apps/lazarilloos/tests/A.java",
          "class A {\n @Test void uno() {}\n @Test void dos() {}\n}\n")
    write(root, "apps/familia-android/tests/B.java",
          "class B {\n @Test public void uno() {}\n}\n")
    write(root, "apps/familia-ios/Tests/CTests.swift",
          "final class CTests { func testUno() {} }\n")
    write(root, ".github/workflows/ci.yml", "name: ci\n")
    for _name, rel, _pattern in drift.KNOWN_FLAGS:
        write(root, rel, flag_source(rel))
    values = drift.compute(root)
    block = drift.render_block(values, "42")
    for rel in drift.DOCS:
        write(root, rel, "# Estado\n\nfoto histórica abajo.\n\n" + block + "\n")
    write(root, "README.md",
          "Migraciones `001-%s`.\n"
          "| Java | %d definidos (%s app del mayor + %s Familia Android) |\n"
          "| XCTest iOS | %s escritos, no ejecutados |\n"
          "| SQL | %s ficheros de test; cadena 001-%s verificada |\n"
          % (values["migraciones"].split("-")[1],
             int(values["tests_java_kiosco"])
             + int(values["tests_java_familia_android"]),
             values["tests_java_kiosco"],
             values["tests_java_familia_android"],
             values["tests_xctest_ios"],
             values["tests_sql_ficheros"],
             values["migraciones"].split("-")[1]))
    return values


def flag_source(rel):
    if rel.endswith("push-dispatch/index.ts"):
        return 'const realChannel = truthy(env("PUSH_REAL_CHANNEL"));\n'
    if rel.endswith("AgendaStore.java"):
        return "return prefs(c).getBoolean(K_ENABLED, false);\n"
    if "med" in rel and rel.endswith(".sql"):
        return "add column med_escalation_enabled boolean not null default false;\n"
    if rel.endswith("RemoteVolumeCard.java"):
        return "static final boolean ENABLED = false;\n"
    if rel.endswith("PushTokenCore.java"):
        return "static final boolean REGISTRATION_ENABLED = false;\n"
    if rel.endswith("PushTokenCore.swift"):
        return "static let registrationEnabled = false\n"
    if rel.endswith("RemoteVolumeCard.swift"):
        return "static let enabled = false\n"
    if rel.endswith("retention-worker/index.ts"):
        # Dos flags en el mismo fichero: la fuente lleva ambos patrones.
        return ('const drain = truthy(env("PHOTO_ORPHAN_DRAIN"));\n'
                'const retention = truthy(env("DATA_RETENTION_ENABLED"));\n')
    if rel.endswith("consumer.py"):
        return "ble_band_enabled=False\n"
    if rel.endswith("LazarilloStore.java"):
        return ('return prefs(c).getBoolean("remote_volume_enabled", false);\n'
                'return prefs(c).getBoolean("internet_enabled", false);\n')
    raise AssertionError(rel)


class DocsDriftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # El fixture usa una cadena corta 001-003: el fichero de la 027
        # del inventario real se apunta a la 003 equivalente del fixture.
        self.orig_flags = drift.KNOWN_FLAGS
        drift.KNOWN_FLAGS = tuple(
            (name, "supabase/migrations/003_med.sql" if "027" in rel else rel,
             pattern)
            for name, rel, pattern in self.orig_flags)
        write(self.root, "supabase/migrations/003_med.sql",
              "add column med_escalation_enabled boolean not null default false;\n")
        self.values = make_tree(self.root)

    def tearDown(self):
        drift.KNOWN_FLAGS = self.orig_flags
        self.tmp.cleanup()

    def test_fixture_en_verde(self):
        errors, _notes, _values = drift.check(self.root)
        self.assertEqual(errors, [])

    def test_conteo_viejo_en_docs_falla_y_fix_repara(self):
        path = self.root / drift.DOCS[0]
        path.write_text(path.read_text().replace(
            "| tests_java_kiosco | 2 |", "| tests_java_kiosco | 1 |"))
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("tests_java_kiosco" in e for e in errors), errors)
        drift.fix(self.root)
        errors, _n, _v = drift.check(self.root)
        self.assertEqual(errors, [])

    def test_migracion_nueva_sin_actualizar_foto_falla(self):
        write(self.root, "supabase/migrations/004_nueva.sql", "-- nueva\n")
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("migraciones" in e for e in errors), errors)

    def test_colision_de_migraciones_falla(self):
        write(self.root, "supabase/migrations/002_otra.sql", "-- colision\n")
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("contigua" in e for e in errors), errors)

    def test_flag_encendido_falla(self):
        path = self.root / "apps/familia-android/src/org/lazarillo/familia/RemoteVolumeCard.java"
        path.write_text("static final boolean ENABLED = true;\n")
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("RemoteVolumeCard" in e for e in errors), errors)

    def test_readme_con_cifra_vieja_falla_y_fix_repara(self):
        path = self.root / "README.md"
        path.write_text(path.read_text().replace("3 definidos", "274 definidos"))
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("README" in e for e in errors), errors)
        drift.fix(self.root)
        errors, _n, _v = drift.check(self.root)
        self.assertEqual(errors, [])

    def test_sin_bloque_falla(self):
        write(self.root, drift.DOCS[1], "# Estado\nfoto histórica\nsin bloque\n")
        errors, _n, _v = drift.check(self.root)
        self.assertTrue(any("bloque" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
