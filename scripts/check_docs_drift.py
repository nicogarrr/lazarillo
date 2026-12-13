#!/usr/bin/env python3
"""Guarda anti-deriva de la documentacion de estado.

El problema que caza: docs/ESTADO-2026-12.md y docs/PRODUCTO_ESTADO.md
quedaron en la foto del 9-dic (274 @Test, migraciones 001-016) mientras el
codigo avanzaba hasta 001-027 y cientos de tests mas. Un lector se llevaba
cifras viejas creyendo que eran el estado actual.

Como funciona:
  * Ambos documentos llevan UN bloque canonico entre los marcadores
    <!-- docs-drift:begin --> y <!-- docs-drift:end --> con conteos,
    cadena de migraciones, inventario de flags apagados y ultima PR
    fusionada que cubre la foto.
  * Esta guarda recomputa esos valores desde el arbol (sin red) y falla
    si el bloque de cualquiera de los dos documentos no coincide.
  * Tambien exige que la cadena de migraciones sea unica y contigua
    001..N, que cada flag del inventario siga apagado por defecto en su
    fichero, y que las cifras ancladas del README (rango de migraciones,
    @Test Java, XCTest, tests SQL) coincidan con el arbol.
  * La ultima PR se contrasta con `git log` si hay .git: se tolera una
    PR de gracia (la propia PR que actualiza los docs se fusiona despues
    de escribir la foto). Sin .git se avisa y no se finge la comprobacion.

Uso:
  python3 scripts/check_docs_drift.py [raiz]          # comprobar (CI/local)
  python3 scripts/check_docs_drift.py [raiz] --fix    # reescribir bloques
                                                      # y cifras del README
  python3 scripts/check_docs_drift.py [raiz] --print  # imprimir el bloque

Si cambias tests, migraciones o flags, corre --fix y revisa el diff:
encender un flag a proposito exige tocar KNOWN_FLAGS aqui y la foto en
los documentos, que es justo la decision consciente que se busca.
"""
from pathlib import Path
import re
import subprocess
import sys

BEGIN = "<!-- docs-drift:begin -->"
END = "<!-- docs-drift:end -->"
DOCS = ("docs/ESTADO-2026-12.md", "docs/PRODUCTO_ESTADO.md")

# Inventario de flags que hoy nacen APAGADOS. Cada entrada: nombre tal y
# como aparece en la foto, fichero que lo define y patron que prueba que
# el defecto sigue siendo apagado. Si el patron desaparece (flag encendido,
# renombrado o borrado) la guarda falla hasta actualizar inventario y foto.
KNOWN_FLAGS = (
    ("PUSH_REAL_CHANNEL",
     "supabase/functions/push-dispatch/index.ts",
     r'realChannel\s*=\s*truthy\(env\("PUSH_REAL_CHANNEL"\)\)'),
    ("agenda_enabled",
     "apps/lazarilloos/src/org/lazarillo/os/AgendaStore.java",
     r'getBoolean\(K_ENABLED,\s*false\)'),
    ("med_escalation_enabled",
     "supabase/migrations/027_med_escalation.sql",
     r"med_escalation_enabled boolean not null default false"),
    ("remote_volume_enabled",
     "apps/lazarilloos/src/org/lazarillo/os/LazarilloStore.java",
     r'getBoolean\("remote_volume_enabled",\s*false\)'),
    ("RemoteVolumeCard.ENABLED=false",
     "apps/familia-android/src/org/lazarillo/familia/RemoteVolumeCard.java",
     r"boolean ENABLED = false"),
    ("RemoteVolumeCard.enabled=false",
     "apps/familia-ios/Sources/RemoteVolumeCard.swift",
     r"static let enabled = false"),
    ("internet_enabled",
     "apps/lazarilloos/src/org/lazarillo/os/LazarilloStore.java",
     r'getBoolean\("internet_enabled",\s*false\)'),
    ("PushTokenCore.REGISTRATION_ENABLED=false",
     "apps/familia-android/src/org/lazarillo/familia/PushTokenCore.java",
     r"boolean REGISTRATION_ENABLED = false"),
    ("PHOTO_ORPHAN_DRAIN",
     "supabase/functions/retention-worker/index.ts",
     r'truthy\(env\("PHOTO_ORPHAN_DRAIN"\)\)'),
    ("DATA_RETENTION_ENABLED",
     "supabase/functions/retention-worker/index.ts",
     r'truthy\(env\("DATA_RETENTION_ENABLED"\)\)'),
    ("PushTokenCore.registrationEnabled=false",
     "apps/familia-ios/Sources/PushTokenCore.swift",
     r"static let registrationEnabled = false"),
    ("ble_band_enabled",
     "Indoor-UWB/modules/fusion/consumer.py",
     r"ble_band_enabled=False"),
)

JAVA_TEST = re.compile(r"^\s*@Test\b", re.M)
SWIFT_TEST = re.compile(r"^\s*func test\w*\s*\(", re.M)


def count_in_files(root: Path, rel_dir: str, suffix: str, pattern) -> int:
    base = root / rel_dir
    if not base.is_dir():
        return 0
    total = 0
    for path in sorted(base.rglob("*" + suffix)):
        total += len(pattern.findall(path.read_text(encoding="utf-8", errors="replace")))
    return total


def migration_numbers(root: Path):
    mig = root / "supabase" / "migrations"
    numbers = []
    if mig.is_dir():
        for path in sorted(mig.glob("*.sql")):
            m = re.match(r"(\d{3})_", path.name)
            if m:
                numbers.append(int(m.group(1)))
    return numbers


def compute(root: Path) -> dict:
    numbers = migration_numbers(root)
    top = max(numbers) if numbers else 0
    sql_tests = len(list((root / "supabase" / "tests").glob("test_*.sql"))) \
        if (root / "supabase" / "tests").is_dir() else 0
    workflows = len(list((root / ".github" / "workflows").glob("*.yml"))) \
        if (root / ".github" / "workflows").is_dir() else 0
    return {
        "migraciones": "001-%03d" % top,
        "migraciones_total": str(len(numbers)),
        "proxima_migracion_libre": "%03d" % (top + 1),
        "tests_sql_ficheros": str(sql_tests),
        "tests_java_kiosco": str(count_in_files(
            root, "apps/lazarilloos/tests", ".java", JAVA_TEST)),
        "tests_java_familia_android": str(count_in_files(
            root, "apps/familia-android/tests", ".java", JAVA_TEST)),
        "tests_xctest_ios": str(count_in_files(
            root, "apps/familia-ios/Tests", ".swift", SWIFT_TEST)),
        "workflows": str(workflows),
        "flags_apagados": ", ".join(name for name, _, _ in KNOWN_FLAGS),
    }


def render_block(values: dict, prs_hasta: str) -> str:
    rows = [
        ("migraciones", values["migraciones"]),
        ("migraciones_total", values["migraciones_total"]),
        ("proxima_migracion_libre", values["proxima_migracion_libre"]),
        ("tests_sql_ficheros", values["tests_sql_ficheros"]),
        ("tests_java_kiosco", values["tests_java_kiosco"]),
        ("tests_java_familia_android", values["tests_java_familia_android"]),
        ("tests_xctest_ios", values["tests_xctest_ios"]),
        ("workflows", values["workflows"]),
        ("flags_apagados", values["flags_apagados"]),
        ("prs_fusionadas_hasta", prs_hasta),
    ]
    lines = [BEGIN, "| clave | valor |", "|---|---|"]
    lines += ["| %s | %s |" % (k, v) for k, v in rows]
    lines.append(END)
    return "\n".join(lines)


def parse_block(text: str):
    """Devuelve (dict, error). Exige exactamente un bloque."""
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        return None, "debe haber exactamente un bloque docs-drift"
    inner = text.split(BEGIN, 1)[1].split(END, 1)[0]
    values = {}
    for line in inner.splitlines():
        m = re.match(r"\|\s*([a-z_]+)\s*\|\s*(.+?)\s*\|$", line.strip())
        if m and m.group(1) != "clave":
            values[m.group(1)] = m.group(2)
    if not values:
        return None, "bloque docs-drift vacio o ilegible"
    return values, None


def git_max_pr(root: Path):
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "log", "-n", "300", "--format=%s"],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    found = [int(n) for n in re.findall(r"\(#(\d+)\)\s*$", out.stdout, re.M)]
    return max(found) if found else None


def check(root: Path):
    """Devuelve (errores, avisos, valores_computados)."""
    errors, notes = [], []
    values = compute(root)

    numbers = migration_numbers(root)
    if numbers != list(range(1, len(numbers) + 1)):
        errors.append(
            "cadena de migraciones no unica/contigua 001..N: %s"
            % ", ".join("%03d" % n for n in numbers))

    for name, rel, pattern in KNOWN_FLAGS:
        path = root / rel
        if not path.is_file():
            errors.append("flag %s: falta %s" % (name, rel))
        elif not re.search(pattern, path.read_text(encoding="utf-8", errors="replace")):
            errors.append(
                "flag %s: ya no consta apagado por defecto en %s "
                "(encendido/renombrado: actualiza KNOWN_FLAGS y la foto)"
                % (name, rel))

    prs_doc = None
    for rel in DOCS:
        path = root / rel
        if not path.is_file():
            errors.append("falta %s" % rel)
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "foto histórica" not in text:
            errors.append(
                "%s: falta marcar las secciones viejas como foto histórica "
                "(sin eso, las cifras antiguas se leen como estado actual)" % rel)
        block, err = parse_block(text)
        if err:
            errors.append("%s: %s" % (rel, err))
            continue
        for key, expected in values.items():
            if block.get(key) != expected:
                errors.append("%s: %s=%r en docs, %r en el arbol "
                              "(corre --fix)" % (rel, key, block.get(key), expected))
        extra = set(block) - set(values) - {"prs_fusionadas_hasta"}
        if extra:
            errors.append("%s: claves desconocidas en el bloque: %s"
                          % (rel, ", ".join(sorted(extra))))
        prs = block.get("prs_fusionadas_hasta", "")
        if not prs.isdigit():
            errors.append("%s: prs_fusionadas_hasta no es un numero: %r" % (rel, prs))
        elif prs_doc is None:
            prs_doc = int(prs)
        elif int(prs) != prs_doc:
            errors.append("prs_fusionadas_hasta difiere entre documentos: "
                          "%s vs %s" % (prs_doc, prs))

    max_pr = git_max_pr(root)
    if prs_doc is not None:
        if max_pr is None:
            notes.append("sin .git legible: prs_fusionadas_hasta=%d no "
                         "contrastado con git log" % prs_doc)
        elif prs_doc > max_pr:
            errors.append("prs_fusionadas_hasta=%d pero git log solo llega "
                          "a #%d (cifra inventada o de otra rama)"
                          % (prs_doc, max_pr))
        elif prs_doc < max_pr - 1:
            errors.append("foto vieja: prs_fusionadas_hasta=%d y git log ya "
                          "va por #%d (gracia de 1 PR; corre --fix)"
                          % (prs_doc, max_pr))

    errors += check_readme(root, values)
    return errors, notes, values


def readme_expectations(values: dict):
    """Patrones anclados del README: (regex con grupos, valores, descripcion)."""
    kiosco = int(values["tests_java_kiosco"])
    familia = int(values["tests_java_familia_android"])
    return [
        (re.compile(r"(\d+) definidos \((\d+) app del mayor \+ (\d+) Familia Android\)"),
         (str(kiosco + familia), str(kiosco), str(familia)), "@Test Java"),
        (re.compile(r"\| XCTest iOS \| (\d+) escritos"),
         (values["tests_xctest_ios"],), "XCTest iOS"),
        (re.compile(r"\| SQL \| (\d+) ficheros de test; cadena 001-(\d{3})"),
         (values["tests_sql_ficheros"], values["migraciones"].split("-")[1]),
         "tests SQL / cadena"),
    ]


def check_readme(root: Path, values: dict):
    errors = []
    path = root / "README.md"
    if not path.is_file():
        return ["falta README.md"]
    text = path.read_text(encoding="utf-8", errors="replace")
    top = values["migraciones"].split("-")[1]
    for found in re.findall(r"001-(\d{3})", text):
        if found != top:
            errors.append("README.md: menciona migraciones 001-%s y la "
                          "cadena real es 001-%s" % (found, top))
    for pattern, expected, label in readme_expectations(values):
        m = pattern.search(text)
        if not m:
            errors.append("README.md: no se encontro la cifra anclada de %s "
                          "(si cambiaste la redaccion, actualiza la guarda)"
                          % label)
        elif m.groups() != expected:
            errors.append("README.md: %s dice %s y el arbol dice %s "
                          "(corre --fix)" % (label, m.groups(), expected))
    return errors


def fix(root: Path) -> list:
    changed = []
    values = compute(root)
    max_pr = git_max_pr(root)
    for rel in DOCS:
        path = root / rel
        text = path.read_text(encoding="utf-8")
        block, err = parse_block(text)
        if err:
            raise SystemExit("%s: %s; no se puede --fix sin bloque" % (rel, err))
        prs = str(max_pr) if max_pr is not None else block["prs_fusionadas_hasta"]
        new = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END),
                     render_block(values, prs), text, count=1, flags=re.S)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(rel)
    readme = root / "README.md"
    text = readme.read_text(encoding="utf-8")
    new = text
    top = values["migraciones"].split("-")[1]
    new = re.sub(r"001-\d{3}", "001-" + top, new)
    kiosco = int(values["tests_java_kiosco"])
    familia = int(values["tests_java_familia_android"])
    new = re.sub(r"\d+ definidos \(\d+ app del mayor \+ \d+ Familia Android\)",
                 "%d definidos (%d app del mayor + %d Familia Android)"
                 % (kiosco + familia, kiosco, familia), new)
    new = re.sub(r"(\| XCTest iOS \| )\d+( escritos)",
                 r"\g<1>%s\g<2>" % values["tests_xctest_ios"], new)
    new = re.sub(r"(\| SQL \| )\d+( ficheros de test; cadena )001-\d{3}",
                 r"\g<1>%s\g<2>001-%s" % (values["tests_sql_ficheros"], top), new)
    if new != text:
        readme.write_text(new, encoding="utf-8")
        changed.append("README.md")
    return changed


def main(argv) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[1]
    if "--print" in argv:
        values = compute(root)
        print(render_block(values, str(git_max_pr(root) or 0)))
        return 0
    if "--fix" in argv:
        changed = fix(root)
        print("docs-drift --fix: %s" % (", ".join(changed) if changed else "sin cambios"))
    errors, notes, values = check(root)
    for note in notes:
        print("AVISO docs-drift: " + note)
    if errors:
        for err in errors:
            print("ERROR docs-drift: " + err, file=sys.stderr)
        print("Guarda anti-deriva EN ROJO (%d errores). "
              "Actualiza la foto o corre: python3 scripts/check_docs_drift.py --fix"
              % len(errors), file=sys.stderr)
        return 1
    print("docs-drift OK: migraciones %s, @Test %s+%s, XCTest %s, "
          "tests SQL %s, %d flags apagados"
          % (values["migraciones"], values["tests_java_kiosco"],
             values["tests_java_familia_android"], values["tests_xctest_ios"],
             values["tests_sql_ficheros"], len(KNOWN_FLAGS)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
