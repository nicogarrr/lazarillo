#!/usr/bin/env bash
# Diagnostico local del estado de CI. NO es un gate de la CI remota y NUNCA
# afirma que GitHub Actions este verde: el bloqueo por billing/startup_failure
# no se arregla desde el repositorio (ver docs/CI.md).
#
#   bash scripts/ci_status.sh
#
# Comprueba YAML y BOM de .github/workflows, guarda de marca, escaner de
# secretos, validacion estatica iOS y tests del validador. Si `gh` esta
# autenticado, muestra los ultimos runs solo como informacion.
#
# Requisitos: Python 3 + PyYAML (pip install pyyaml). `gh` y `actionlint` son
# opcionales: si faltan se marcan SKIP, nunca PASS.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

PASSED=0
FAILED=0
SKIPPED=0
TMP_STATUS="$(mktemp -d 2>/dev/null || mktemp -d -t ci-status)"
trap 'rm -rf "$TMP_STATUS"' EXIT

pass() { printf 'PASS  %s\n' "$*"; PASSED=$((PASSED + 1)); }
fail() { printf 'FAIL  %s\n' "$*" >&2; FAILED=$((FAILED + 1)); }
skip() { printf 'SKIP  %s\n' "$*"; SKIPPED=$((SKIPPED + 1)); }
section() { printf '\n== %s\n' "$*"; }

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0)' >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done

if [ -n "$PY" ]; then
  pass "Python disponible: $("$PY" --version 2>&1)"
else
  fail "no hay Python en PATH; no se pueden ejecutar los checks estaticos"
fi

section "YAML y BOM de los workflows"
if [ -z "$PY" ]; then
  skip "YAML: sin Python no se puede validar"
elif "$PY" - <<'PY'
import pathlib
import sys

try:
    import yaml
except ImportError:
    print("FALLO: falta PyYAML (python3 -m pip install pyyaml)", file=sys.stderr)
    sys.exit(2)

paths = sorted(pathlib.Path(".github/workflows").glob("*.yml"))
if not paths:
    print("FALLO: no hay workflows en .github/workflows/*.yml", file=sys.stderr)
    sys.exit(1)

errors = []
for path in paths:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append(f"{path}: tiene BOM UTF-8")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"{path}: no es UTF-8: {exc}")
        continue
    try:
        data = yaml.safe_load(text)
    except Exception as exc:
        errors.append(f"{path}: YAML invalido: {exc}")
        continue
    if not isinstance(data, dict):
        errors.append(f"{path}: la raiz no es un mapa YAML")
        continue
    if not isinstance(data.get("jobs"), dict) or not data["jobs"]:
        errors.append(f"{path}: no declara jobs")
    trigger = data.get("on", data.get(True))
    if trigger is None:
        errors.append(f"{path}: no declara el disparador 'on'")
    for job_name, job in (data.get("jobs") or {}).items():
        if not isinstance(job, dict):
            errors.append(f"{path}: el job '{job_name}' no es un mapa")
            continue
        if "runs-on" not in job:
            errors.append(f"{path}: el job '{job_name}' no declara runs-on")
        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            errors.append(f"{path}: el job '{job_name}' no declara pasos")

for path in paths:
    print(f"  {path}: YAML OK")
if errors:
    for error in errors:
        print(f"FALLO: {error}", file=sys.stderr)
    sys.exit(1)
PY
then
  pass "YAML de workflows valido (PyYAML + comprobacion estructural)"
else
  fail "YAML de workflows invalido o PyYAML ausente (ver detalle arriba)"
fi

section "Guarda de marca"
if [ -z "$PY" ]; then
  skip "marca: sin Python"
elif output=$("$PY" scripts/check_branding.py . 2>&1); then
  pass "marca: sin nombre anterior fuera de LICENSE.apps"
  printf '%s\n' "$output"
else
  fail "marca: el nombre anterior reaparece fuera de LICENSE.apps"
  printf '%s\n' "$output" >&2
fi

section "Escaner anti-secretos"
if [ -z "$PY" ]; then
  skip "secretos: sin Python"
elif output=$("$PY" Indoor-UWB/security/secretos.py . 2>&1); then
  pass "secretos: escaner heuristico sin hallazgos"
  printf '%s\n' "$output"
else
  fail "secretos: el escaner encontro hallazgos o fallo (revisar allowlist con motivo)"
  printf '%s\n' "$output" >&2
fi

section "iOS sin macOS/Xcode"
if [ ! -f scripts/check_ios_project.py ]; then
  fail "iOS: falta scripts/check_ios_project.py"
elif [ -z "$PY" ]; then
  skip "iOS: sin Python"
elif output=$("$PY" scripts/check_ios_project.py . 2>&1); then
  pass "iOS: project.yml, Info.plist, fuentes, recursos y tests coherentes"
  printf '%s\n' "$output"
else
  fail "iOS: proyecto incoherente (esto no es un fallo de compilacion: no se compilo)"
  printf '%s\n' "$output" >&2
fi

section "Tests estaticos del validador iOS"
if [ ! -d scripts/tests ]; then
  fail "tests: falta scripts/tests"
elif [ -z "$PY" ]; then
  skip "tests: sin Python"
elif output=$("$PY" -m unittest discover -s scripts/tests -p 'test_*.py' -v 2>&1); then
  pass "tests estaticos del validador iOS"
  printf '%s\n' "$output"
else
  fail "tests estaticos del validador iOS"
  printf '%s\n' "$output" >&2
fi

section "actionlint (opcional)"
if command -v actionlint >/dev/null 2>&1; then
  if output=$(actionlint -no-color 2>&1); then
    pass "actionlint sin errores"
    printf '%s\n' "$output"
  else
    fail "actionlint encontro errores"
    printf '%s\n' "$output" >&2
  fi
else
  skip "actionlint no instalado; PyYAML valida sintaxis pero no sustituye a actionlint"
fi

section "GitHub Actions (informativo; no es evidencia de CI verde)"
if ! command -v gh >/dev/null 2>&1; then
  skip "gh no instalado: estado remoto NO verificado"
elif ! gh auth status >/dev/null 2>&1; then
  skip "gh sin sesion autenticada: estado remoto NO verificado"
elif [ -z "$PY" ]; then
  skip "gh disponible pero sin Python para resumir el JSON"
elif gh run list --limit 10 \
    --json databaseId,workflowName,headBranch,event,status,conclusion,createdAt,url \
    > "$TMP_STATUS/runs.json" 2> "$TMP_STATUS/gh.err"; then
  "$PY" - "$TMP_STATUS/runs.json" <<'PY'
import collections
import json
import sys

runs = json.load(open(sys.argv[1], encoding="utf-8"))
if not runs:
    print("  no hay runs recientes.")
    sys.exit(0)

counts = collections.Counter(
    (run.get("conclusion") or run.get("status") or "desconocido") for run in runs
)
print(f"  runs recientes: {len(runs)}")
for key in sorted(counts):
    print(f"  {key}: {counts[key]}")
for run in runs[:5]:
    print(
        "  - {created} {workflow} [{branch}] {status}/{conclusion} {url}".format(
            created=run.get("createdAt", "?"),
            workflow=run.get("workflowName", "?"),
            branch=run.get("headBranch", "?"),
            status=run.get("status", "?"),
            conclusion=run.get("conclusion", "?"),
            url=run.get("url", ""),
        )
    )
if "startup_failure" in counts:
    print("  AVISO: startup_failure con 0 jobs apunta a cuenta/billing o Actions")
    print("         deshabilitado, no a un error de YAML.")
    print("  CI remota: BLOQUEADA/NO VERIFICADA. No se puede afirmar 'CI verde'.")
else:
    print("  CI remota: NO VERIFICADA. Estos runs no demuestran que el HEAD pase.")
PY
else
  skip "gh run list no respondio (red/auth): estado remoto NO verificado"
  sed 's/^/  /' "$TMP_STATUS/gh.err" >&2 || true
fi

section "Resumen"
printf 'Checks locales: %d PASS, %d FAIL, %d SKIP\n' "$PASSED" "$FAILED" "$SKIPPED"
echo "CI remota: NO VERIFICADA por este script; no se afirma que este verde."
echo "Un PASS local no demuestra compilacion iOS ni ejecucion real de GitHub Actions."
if [ "$FAILED" -gt 0 ]; then
  exit 1
fi
echo "Estado local: sin fallos en los checks ejecutados (no es evidencia de build iOS)."
exit 0
