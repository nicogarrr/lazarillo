#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_emu_duplicate_runs.py - detecta la duplicacion del banco emulador.

NO elimina nada: es un test de caracterizacion. Los runners del nucleo UWB
estan testados y la duplicacion es consecuencia de la cadena

    run_all.sh -> host/test_bench_guards.sh (caso G6) -> host/run_tests.sh

que hace que guardas del emulador se lancen una vez dentro de run_tests.sh y
otra en el cuerpo de run_all.sh. Este script compara los COMANDOS que lanza
cada runner (normalizando las rutas al directorio de trabajo que cada uno
fija con `cd`), informa de la interseccion y falla en voz alta si la
duplicacion documentada desaparece, para que se actualicen este test y
tests/README.md a la vez.

Uso: python3 host/test_emu_duplicate_runs.py  (solo stdlib, cualquier cwd).
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # Indoor-UWB/
RUN_ALL = ROOT / "tests/run_all.sh"
GUARDS = ROOT / "tests/host/test_bench_guards.sh"
RUN_TESTS = ROOT / "tests/host/run_tests.sh"

# Cada script hace `cd` a su directorio de trabajo antes de lanzar comandos.
BASES = {RUN_ALL: ROOT / "tests",           # cd "$(dirname "$0")"
         GUARDS: ROOT / "tests",            # cd "$(dirname "$0")/.."
         RUN_TESTS: ROOT / "tests/host"}    # cd "$(dirname "$0")"
CD_LINES = {RUN_ALL: 'cd "$(dirname "$0")"',
            GUARDS: 'cd "$(dirname "$0")/.."',
            RUN_TESTS: 'cd "$(dirname "$0")"'}

# Cadena real de invocaciones (comandos normalizados, repo-relativos).
CHAIN = [(RUN_ALL, "bash tests/host/test_bench_guards.sh"),
         (GUARDS, "bash tests/host/run_tests.sh")]

# Duplicacion conocida y documentada en tests/README.md (normalizada).
EXPECTED_DUPLICATE = "python3 tests/host/emu/test_trace_inventory.py"

PATTERNS = (("python3", re.compile(r"\bpython3?\s+([^\s\";'|&]+)")),
            ("bash", re.compile(r"\b(?:bash|sh)\s+([^\s\";'|&]+)")),
            ("exec", re.compile(r"(\./generated/[^\s\";'|&]+)")))


def _norm_path(script, token):
    """Normaliza un token al directorio de trabajo real del script."""
    if token.startswith("$") or token.startswith("${"):
        return None  # ruta dinamica: no comparable estaticamente
    rel_token = token[2:] if token.startswith("./") else token
    joined = os.path.normpath(str(BASES[script] / rel_token))
    return os.path.relpath(joined, str(ROOT)).replace("\\", "/")


def invocations(script):
    """Devuelve {comando_normalizado: [(script, linea), ...]}."""
    found = {}
    for lineno, raw in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        for label, pattern in PATTERNS:
            for m in pattern.finditer(line):
                norm = _norm_path(script, m.group(1))
                if norm is None:
                    continue
                found.setdefault("%s %s" % (label, norm), []).append(
                    (script.relative_to(ROOT).as_posix(), lineno))
    return found


def main():
    for script in (RUN_ALL, GUARDS, RUN_TESTS):
        if not script.is_file():
            raise AssertionError("falta %s" % script)
        if CD_LINES[script] not in script.read_text(encoding="utf-8"):
            print("FAIL: %s ya no fija el cwd esperado; revisa BASES" %
                  script.relative_to(ROOT))
            return 1
    all_calls = {s: invocations(s) for s in (RUN_ALL, GUARDS, RUN_TESTS)}

    # 1. verificar la cadena que produce la duplicacion
    for script, callee in CHAIN:
        hits = all_calls[script].get(callee)
        print("%s  cadena: %s -> %s (linea %s)" %
              ("PASS" if hits else "FAIL", script.relative_to(ROOT).as_posix(),
               callee, hits[0][1] if hits else "?"))
        if not hits:
            print("DUPLICATE RUNS TEST: FAIL (la cadena cambio; actualiza este test)")
            return 1

    # 2. interseccion de comandos entre runners
    seen = {}
    for script, calls in all_calls.items():
        for cmd, places in calls.items():
            seen.setdefault(cmd, []).extend((script, lineno) for _, lineno in places)
    dupes = {cmd: places for cmd, places in seen.items()
             if len({s for s, _ in places}) > 1}

    print("\nComandos comunes a mas de un runner:")
    if not dupes:
        print("  (ninguno)")
    for cmd, places in sorted(dupes.items()):
        locs = ", ".join("%s:%d" % (Path(s).relative_to(ROOT).as_posix(), n)
                         for s, n in places)
        print("  %s  <-  %s" % (cmd, locs))

    if EXPECTED_DUPLICATE not in dupes:
        print("\nDUPLICATE RUNS TEST: FAIL")
        print("La duplicacion documentada (%s) ya no se detecta." % EXPECTED_DUPLICATE)
        print("Si se elimino, actualiza tests/README.md y la constante EXPECTED_DUPLICATE.")
        return 1
    print("\nPASS  duplicacion detectada y documentada: %s" % EXPECTED_DUPLICATE)
    print("DUPLICATE RUNS TEST: ALL PASS (no se elimino ninguna ejecucion)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
