#!/usr/bin/env bash
# Diagnostico de GitHub Actions: startup_failure/0 jobs vs billing vs YAML.
# No arregla nada y no toca la cuenta: solo lee estado con gh y da pasos.
#
# Uso:
#   bash scripts/check_actions_health.sh [owner/repo]
#   GH_REPO=owner/repo bash scripts/check_actions_health.sh
#
# Codigos: 0 sin bloqueo de arranque detectado, 1 bloqueo/fallo detectado,
# 2 no se pudo diagnosticar (gh, auth, API o repo no disponible).
#
# Requiere: bash, gh autenticado con repo:read. Billing y permisos de admin
# pueden devolver 403/404: eso se informa como NO VERIFICABLE, no como OK.
set -uo pipefail

REPO="${1:-${GH_REPO:-}}"
LIMIT="${ACTIONS_HEALTH_LIMIT:-10}"
PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python
command -v "$PYTHON" >/dev/null 2>&1 || die "falta python (se usa para leer JSON)"

say() { printf '%s\n' "$*"; }
section() { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
warn() { printf 'AVISO: %s\n' "$*" >&2; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }

command -v gh >/dev/null 2>&1 || die "falta 'gh' en PATH. Instala GitHub CLI: https://cli.github.com/"
gh auth status >/dev/null 2>&1 || die "gh no esta autenticado. Ejecuta: gh auth login"

if [ -z "$REPO" ]; then
  REPO="$(gh repo view --json nameWithOwner --jq .nameWithOwner 2>/dev/null || true)"
fi
[ -n "$REPO" ] || die "no se pudo determinar el repo. Pasa owner/repo o define GH_REPO."
OWNER="${REPO%%/*}"
REPO_NAME="${REPO##*/}"

repo_json="$(gh repo view "$REPO" --json nameWithOwner,visibility,isPrivate,defaultBranchRef 2>/dev/null || true)"
[ -n "$repo_json" ] || die "no se puede leer el repo $REPO (permisos o nombre)."
visibility="$(printf '%s' "$repo_json" | "$PYTHON" -c 'import json,sys; print(json.load(sys.stdin).get("visibility","?"))' 2>/dev/null || echo '?')"
private="$(printf '%s' "$repo_json" | "$PYTHON" -c 'import json,sys; print(str(json.load(sys.stdin).get("isPrivate","?")).lower())' 2>/dev/null || echo '?')"
default_branch="$(printf '%s' "$repo_json" | "$PYTHON" -c 'import json,sys; d=json.load(sys.stdin).get("defaultBranchRef") or {}; print(d.get("name","?"))' 2>/dev/null || echo '?')"

section "Repo"
say "repo: $REPO"
say "visibilidad: $visibility (privado=$private), rama por defecto: $default_branch"
say "gh: $(gh --version | head -1)"

section "Workflows en el repo (API)"
workflows_ok=0
workflow_states=""
workflow_paths=""
if workflow_table="$(gh workflow list --repo "$REPO" --all --json name,path,state --jq '.[] | [.name,.state,.path] | @tsv' 2>/dev/null)"; then
  workflows_ok=1
  if [ -z "$workflow_table" ]; then
    say "no hay workflows listados por la API"
  else
    while IFS=$'\t' read -r name state path; do
      [ -n "$name" ] || continue
      say "  $name  state=$state  $path"
      workflow_states="${workflow_states}${state}"$'\n'
      workflow_paths="${workflow_paths}${path}"$'\n'
    done <<< "$workflow_table"
  fi
else
  say "NO VERIFICABLE: la API no devolvio workflows (permisos o repo)."
fi

disabled_workflows=0
if printf '%s' "$workflow_states" | grep -v '^active$' | grep -q .; then
  disabled_workflows=1
  note "hay workflows en estado distinto de 'active' (disabled_manually/disabled_inactivity)."
fi

section "Acciones habilitadas (repo)"
actions_enabled="unknown"
if enabled="$(gh api "repos/$REPO/actions/permissions" --jq '.enabled' 2>/dev/null)"; then
  actions_enabled="$enabled"
  say "actions.permissions.enabled=$enabled"
else
  say "NO VERIFICABLE con este token (la API de permisos suele exigir admin del repo)."
  note "Comprueba a mano: https://github.com/$REPO/settings/actions"
  note "  Settings -> Actions -> General -> 'Allow all actions and reusable workflows' / Enable."
fi
if [ "$actions_enabled" = "false" ]; then
  note "Actions esta DESHABILITADO para el repo: ningun workflow puede arrancar."
fi

section "Billing / minutos (si es privado)"
billing_state="unknown"
billing_detail=""
if [ "$private" = "true" ]; then
  owner_type="$(gh api "users/$OWNER" --jq '.type' 2>/dev/null || echo 'User')"
  if [ "$owner_type" = "Organization" ]; then
    billing_endpoint="orgs/$OWNER/settings/billing/actions"
  else
    billing_endpoint="users/$OWNER/settings/billing/actions"
  fi
  billing_err="$(mktemp)"
  if billing_json="$(gh api "$billing_endpoint" 2>"$billing_err")"; then
    billing_state="read"
    billing_detail="$(printf '%s' "$billing_json" | "$PYTHON" -c 'import json,sys; d=json.load(sys.stdin); print("included=%s used=%s paid=%s" % (d.get("included_minutes","?"), d.get("total_minutes_used","?"), d.get("total_paid_minutes_used","?")))' 2>/dev/null || true)"
    say "$billing_endpoint: ${billing_detail:-leido}"
    note "Si used >= included y el limite de gasto es 0 (o el pago falla), los runs privados pueden no arrancar."
  else
    billing_state="unavailable"
    reason="$(head -1 "$billing_err" 2>/dev/null || true)"
    say "NO VERIFICABLE: $billing_endpoint"
    [ -n "$reason" ] && note "$reason"
    note "El token necesita scope 'user' (usuario) o admin de org. No es prueba de que no haya deuda."
  fi
  rm -f "$billing_err"
  note "Pasos exactos: https://github.com/settings/billing -> Plans and usage -> Actions;"
  note "  o https://github.com/organizations/$OWNER/settings/billing si es una organizacion."
  note "  Revisa metodo de pago, limite de gasto, minutos incluidos/consumidos y pagos rechazados."
  note "Comprueba tambien la politica de la org: https://github.com/organizations/$OWNER/settings/actions"
else
  say "repo publico: los runners estandar no consumen minutos de pago;"
  note "billing solo aplicaria a runners mayores o limites de gasto. Aun puede estar deshabilitado por politica."
fi

section "Runs recientes (ultimos $LIMIT)"
runs_ok=0
runs_total=0
success_runs=0
failure_with_jobs=0
startup_nojobs=0
startup_jobs=0
startup_external=0
startup_workflow=0
startup_ids=()
if runs_tsv="$(gh run list --repo "$REPO" --limit "$LIMIT" \
  --json databaseId,status,conclusion,event,headBranch,workflowName,name,createdAt \
  --jq '.[] | [.databaseId,.status,(.conclusion//"-"),.event,(.headBranch//"-"),((.workflowName//.name//"") | if . == "" then "(sin nombre)" else . end),.createdAt] | @tsv' 2>/dev/null)"; then
  runs_ok=1
  if [ -n "$runs_tsv" ]; then
    while IFS=$'\t' read -r run_id status conclusion event branch workflow created; do
      [ -n "$run_id" ] || continue
      runs_total=$((runs_total + 1))
      say "  #$run_id  $created  $event  $branch  conclusion=$conclusion  wf=${workflow:-?}"
      if [ "$conclusion" = "success" ]; then
        success_runs=$((success_runs + 1))
      elif [ "$conclusion" = "startup_failure" ]; then
        jobs="?"
        if jobs="$(gh api "repos/$REPO/actions/runs/$run_id/jobs" --jq '.total_count' 2>/dev/null)"; then
          :
        else
          jobs="?"
        fi
        run_path="$(gh api "repos/$REPO/actions/runs/$run_id" --jq '.path // ""' 2>/dev/null || true)"
        say "      jobs=$jobs path=${run_path:-?}"
        if [ "$jobs" = "0" ]; then
          startup_nojobs=$((startup_nojobs + 1))
          startup_ids+=("$run_id")
          if [ "$run_path" = "BuildFailed" ] || [ "${workflow:-}" = "(sin nombre)" ]; then
            startup_external=$((startup_external + 1))
          else
            startup_workflow=$((startup_workflow + 1))
          fi
        elif [ "$jobs" != "?" ]; then
          startup_jobs=$((startup_jobs + 1))
        fi
      elif [ "$conclusion" != "skipped" ] && [ "$conclusion" != "cancelled" ] && [ "$conclusion" != "neutral" ] && [ "$conclusion" != "-" ]; then
        failure_with_jobs=$((failure_with_jobs + 1))
      fi
    done <<< "$runs_tsv"
  else
    say "sin runs recientes (posible filtro paths-ignore o repo sin pushes)."
  fi
else
  say "NO VERIFICABLE: no se pudo listar runs (permisos/API)."
fi

section "YAML local (sintaxis)"
yaml_errors=0
yaml_tool="ninguna"
if command -v actionlint >/dev/null 2>&1; then
  yaml_tool="actionlint $(actionlint -version 2>/dev/null | head -1)"
  if actionlint -no-color >/tmp/actions-health-actionlint.$$ 2>&1; then
    say "actionlint: sin errores"
  else
    yaml_errors=1
    say "actionlint: ERRORES"
    sed 's/^/   /' /tmp/actions-health-actionlint.$$ | head -40
  fi
  rm -f /tmp/actions-health-actionlint.$$
elif "$PYTHON" -c 'import yaml' >/dev/null 2>&1; then
  yaml_tool="PyYAML (solo sintaxis)"
  if yaml_out="$("$PYTHON" - <<'PY' 2>&1
import glob, sys
try:
    import yaml
except Exception as exc:
    print("YAML FAIL: no se pudo importar yaml: %s" % exc)
    sys.exit(1)
files = sorted(glob.glob(".github/workflows/*.yml") + glob.glob(".github/workflows/*.yaml"))
if not files:
    print("YAML FAIL: no hay .github/workflows/*.yml en el directorio actual")
    sys.exit(1)
bad = 0
for path in files:
    try:
        with open(path, encoding="utf-8-sig") as handle:
            doc = yaml.safe_load(handle)
    except Exception as exc:
        print("YAML FAIL %s: %s" % (path, exc))
        bad += 1
        continue
    if not isinstance(doc, dict):
        print("YAML FAIL %s: la raiz no es un mapa" % path)
        bad += 1
        continue
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        print("YAML FAIL %s: sin 'jobs' no vacio" % path)
        bad += 1
        continue
    if "on" not in doc and True not in doc:
        print("YAML FAIL %s: sin 'on'" % path)
        bad += 1
    else:
        print("YAML OK %s (%d jobs)" % (path, len(jobs)))
sys.exit(1 if bad else 0)
PY
)"; then
    say "$yaml_out"
  else
    say "$yaml_out"
    yaml_errors=1
  fi
else
  say "NO VERIFICABLE: no hay actionlint ni PyYAML. No interpretes esta ausencia como error."
  note "Instala actionlint (https://github.com/rhysd/actionlint) para validar sintaxis/expresiones."
fi
[ "$yaml_tool" != "ninguna" ] && note "herramienta: $yaml_tool"

missing_from_api=0
if [ "$workflows_ok" = "1" ] && [ -d .github/workflows ]; then
  for file in .github/workflows/*.yml .github/workflows/*.yaml; do
    [ -e "$file" ] || continue
    if ! printf '%s' "$workflow_paths" | grep -Fqx "$file"; then
      say "  $file no aparece en la API de workflows (posible YAML invalido o nombre no soportado)"
      missing_from_api=$((missing_from_api + 1))
    fi
  done
fi

section "Veredicto"
verdict=""
exit_code=0
if [ "$actions_enabled" = "false" ]; then
  verdict="ACCIONES DESHABILITADAS: ningun workflow puede arrancar."
  exit_code=1
elif [ "$disabled_workflows" = "1" ]; then
  verdict="HAY WORKFLOWS DESHABILITADOS: reactiva el que necesites en Settings -> Actions."
  exit_code=1
elif [ "$yaml_errors" = "1" ]; then
  verdict="ERROR DE YAML/ACCIONES EN LOCAL: corrige la sintaxis antes de culpar a billing."
  exit_code=1
elif [ "$runs_ok" != "1" ]; then
  verdict="NO DIAGNOSTICABLE: no se pudieron leer runs; revisa permisos de gh."
  exit_code=2
elif [ "$runs_total" = "0" ]; then
  verdict="SIN RUNS: no hay evidencia de bloqueo (puede ser paths-ignore o repo sin actividad)."
  exit_code=0
elif [ "$startup_nojobs" -gt 0 ] && [ "$startup_external" -gt 0 ] && [ "$success_runs" -eq 0 ]; then
  verdict="STARTUP_FAILURE/0 JOBS compatibles con bloqueo EXTERNO de cuenta: billing, limite de gasto, pago rechazado o politica de la org. No es un error YAML demostrado."
  exit_code=1
elif [ "$startup_nojobs" -gt 0 ] && [ "$startup_workflow" -gt 0 ]; then
  verdict="STARTUP_FAILURE/0 JOBS en un workflow concreto: revisa su YAML, permisos, 'uses' o matriz; abre el run y sus annotations."
  exit_code=1
elif [ "$startup_jobs" -gt 0 ] || [ "$failure_with_jobs" -gt 0 ]; then
  verdict="Los workflows ARRANCAN (hay jobs). El fallo esta dentro de un job, no en billing de arranque."
  exit_code=1
elif [ "$success_runs" -gt 0 ]; then
  verdict="Hay runs con exito recientes: Actions ejecuta. No hay bloqueo global de billing demostrado."
  exit_code=0
else
  verdict="ESTADO MIXTO/NO CONCLUYENTE: revisa los runs listados y el historial."
  exit_code=0
fi
say "$verdict"

if [ "$startup_nojobs" -gt 0 ]; then
  note "Runs startup_failure con 0 jobs: $startup_nojobs (BuildFailed/sin nombre: $startup_external, con workflow: $startup_workflow)."
  if [ ${#startup_ids[@]} -gt 0 ]; then
    note "Comandos: gh run view ${startup_ids[0]} --repo $REPO;"
    note "  gh api repos/$REPO/actions/runs/${startup_ids[0]}/jobs"
  fi
fi
if [ "$missing_from_api" -gt 0 ]; then
  note "Workflows en disco que la API no lista: ejecuta 'actionlint' y revisa errores de sintaxis/estructura."
fi
if [ "$startup_external" -gt 0 ] && [ "$billing_state" != "read" ]; then
  note "Billing NO VERIFICABLE con este token. No se puede afirmar ni descartar deuda/limite."
fi

section "Que NO demuestra este script"
note "No arregla billing ni reactiva Actions; eso se hace en GitHub (externo al repo)."
note "No prueba que un workflow vaya a pasar: solo clasifica por que no arranca."
note "Un 403/404 de billing/permisos es 'no verificado', nunca 'sin problema'."

exit "$exit_code"
