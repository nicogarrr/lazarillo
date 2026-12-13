#!/usr/bin/env bash
# Aplica/verifica todas las migraciones de supabase/migrations/ en un proyecto Supabase REAL.
#
# Uso:
#   SUPABASE_DB_URL='postgresql://...' \
#   SUPABASE_URL='https://<ref>.supabase.co' \
#   SUPABASE_SERVICE_ROLE_KEY='...' \
#   bash scripts/supabase_remote_check.sh --check
#
#   ... bash scripts/supabase_remote_check.sh --apply
#   ... bash scripts/supabase_remote_check.sh --apply --db-only
#
# Variables (SOLO desde el entorno; nunca se escriben en el repo ni se imprimen):
#   SUPABASE_DB_URL            conexion Postgres directa del proyecto
#   SUPABASE_URL               URL del proyecto (verificacion REST)
#   SUPABASE_SERVICE_ROLE_KEY  clave service_role (verificacion REST)
#   PSQL_BIN                   opcional, por defecto `psql`
#
# Si falta una variable para el modo elegido, el script falla con los nombres
# exactos. `--db-only` solo omite la verificacion REST, no la de base de datos.
#
# Limites: no despliega Edge Functions, no ejecuta los tests RLS (para eso esta
# supabase/tests/run_local_tests.sh) y no sustituye a la CLI de Supabase. El
# historial propio vive en lazarilloos.applied_migrations; no toca
# supabase_migrations.schema_migrations de la CLI.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
MIGRATIONS_DIR="$ROOT/supabase/migrations"
PSQL_BIN="${PSQL_BIN:-psql}"
MODE="check"
DB_ONLY=0

usage() {
  sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --check) MODE="check" ;;
    --apply) MODE="apply" ;;
    --db-only) DB_ONLY=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: opcion desconocida: $1 (usa --help)" >&2; exit 2 ;;
  esac
  shift
done

fail() { echo "ERROR: $*" >&2; exit 1; }

# Guarda anti-colision (2026-12-13: hubo dos 022): prefijos numericos
# unicos y cadena contigua 001..N, comprobado ANTES de tocar la base.
python3 - "$MIGRATIONS_DIR" <<'PYEOF' || fail "cadena de migraciones con duplicados o huecos (ver arriba); no se ha tocado ninguna base de datos"
import glob, os, sys
files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(sys.argv[1], '*.sql')))
prefixes = []
for f in files:
    head = f.split('_', 1)[0]
    if len(head) != 3 or not head.isdigit():
        sys.exit(f'migracion sin prefijo NNN_: {f}')
    prefixes.append(int(head))
if prefixes != list(range(1, len(files) + 1)):
    sys.exit(f'cadena de migraciones no contigua o con duplicados: {files}')
PYEOF

# ---------------------------------------------------------------------------
# 1. Variables y herramientas
# ---------------------------------------------------------------------------
MISSING=()
[ -n "${SUPABASE_DB_URL:-}" ] || MISSING+=("SUPABASE_DB_URL")
if [ "$DB_ONLY" = "0" ]; then
  [ -n "${SUPABASE_URL:-}" ] || MISSING+=("SUPABASE_URL")
  [ -n "${SUPABASE_SERVICE_ROLE_KEY:-}" ] || MISSING+=("SUPABASE_SERVICE_ROLE_KEY")
fi
if [ ${#MISSING[@]} -gt 0 ]; then
  echo "ERROR: faltan variables de entorno: ${MISSING[*]}" >&2
  echo "Define las variables y vuelve a ejecutar. No se ha tocado ninguna base de datos." >&2
  exit 2
fi

command -v "$PSQL_BIN" >/dev/null 2>&1 || \
  fail "no se encontro '$PSQL_BIN' (instala psql o define PSQL_BIN)"
if [ "$DB_ONLY" = "0" ]; then
  command -v curl >/dev/null 2>&1 || fail "no se encontro curl (o usa --db-only)"
fi
[ -d "$MIGRATIONS_DIR" ] || fail "no existe $MIGRATIONS_DIR"
compgen -G "$MIGRATIONS_DIR/*.sql" >/dev/null || \
  fail "no hay migraciones en $MIGRATIONS_DIR"

PSQL=("$PSQL_BIN" "$SUPABASE_DB_URL" -X -q -w -v ON_ERROR_STOP=1)

psql_t() { "${PSQL[@]}" -tA "$@"; }
psql_q() { "${PSQL[@]}" "$@"; }

checksum_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  elif command -v openssl >/dev/null 2>&1; then
    openssl dgst -sha256 "$1" | awk '{print $NF}'
  else
    fail "falta sha256sum/shasum/openssl para calcular checksums"
  fi
}

verify_db_objects() {
  local missing_tables missing_funcs
  missing_tables=$(psql_t -f - <<'SQL'
with expected(name) as (
  values ('families'), ('family_members'), ('elders'), ('elder_contacts'),
         ('elder_reminders'), ('elder_geofences'), ('elder_telemetry'),
         ('elder_band_events'), ('elder_band_state'), ('elder_tv_requests'),
         ('elder_alert_messages'), ('elder_bus_stops'), ('elder_device_claims'),
         ('family_join_attempts'), ('device_claim_attempts'),
         ('elder_expired_notices'), ('elder_alert_confirmations'),
         ('elder_volume_settings'), ('elder_volume_notices'), ('elder_events')
)
select coalesce(string_agg(name, ',' order by name), '')
from expected
where to_regclass('public.' || name) is null;
SQL
)
  if [ -n "$missing_tables" ]; then
    fail "faltan tablas: $missing_tables (aplica las migraciones con --apply)"
  fi

  missing_funcs=$(psql_t -f - <<'SQL'
with expected(name) as (
  values ('lazarillo_join_family'), ('lazarillo_claim_device'),
         ('lazarillo_device_invite'), ('lazarillo_ack_alert'),
         ('lazarillo_bus_stops_limit'), ('lazarillo_rotate_invite_code'),
         ('lazarillo_leave_family'), ('lazarillo_delete_family'),
         ('lazarillo_export_my_data'), ('lazarillo_delete_my_data'),
         ('lazarillo_add_elder_in_family'), ('lazarillo_family_state'),
         ('lazarillo_confirm_alert'), ('lazarillo_set_my_push_tokens')
)
select coalesce(string_agg(e.name, ',' order by e.name), '')
from expected e
where not exists (
  select 1
  from pg_proc p
  join pg_namespace n on n.oid = p.pronamespace
  where n.nspname = 'public' and p.proname = e.name
);
SQL
)
  if [ -n "$missing_funcs" ]; then
    fail "faltan funciones: $missing_funcs"
  fi
  echo "DB: tablas y funciones esperadas presentes"
}

verify_rest() {
  local base="${SUPABASE_URL%/}"
  local key="$SUPABASE_SERVICE_ROLE_KEY"
  local bad=()
  local table code
  [ -n "$base" ] || fail "SUPABASE_URL vacia"
  for table in \
    families family_members elders elder_contacts elder_reminders \
    elder_geofences elder_alert_messages elder_bus_stops \
    family_join_attempts device_claim_attempts; do
    code=$(curl -sS --max-time 20 -o /dev/null -w '%{http_code}' \
      "$base/rest/v1/$table?select=*&limit=1" \
      -H "apikey: $key" -H "Authorization: Bearer $key" || echo "000")
    if [ "$code" != "200" ]; then
      bad+=("$table HTTP $code")
    fi
  done

  local openapi
  openapi=$(curl -sS --max-time 20 \
    "$base/rest/v1/" \
    -H "apikey: $key" -H "Authorization: Bearer $key" \
    -H "Accept: application/openapi+json" || true)
  if [ -z "$openapi" ]; then
    bad+=("OpenAPI REST vacio")
  else
    local fn
    for fn in lazarillo_join_family lazarillo_claim_device \
      lazarillo_ack_alert lazarillo_add_elder_in_family; do
      echo "$openapi" | grep -q "\"$fn\"" || bad+=("RPC $fn no expuesta")
    done
  fi

  if [ ${#bad[@]} -gt 0 ]; then
    fail "verificacion REST: ${bad[*]}"
  fi
  echo "REST: tablas y RPC accesibles con service_role"
}

# ---------------------------------------------------------------------------
# 2. Modo --apply
# ---------------------------------------------------------------------------
apply_migrations() {
  psql_q -c "create schema if not exists lazarilloos" >/dev/null
  psql_q -c "
    create table if not exists lazarilloos.applied_migrations (
      version text primary key,
      name text not null,
      checksum_sha256 text not null,
      applied_at timestamptz not null default now()
    )" >/dev/null

  local applied=0 skipped=0 file version name sum existing
  while IFS= read -r file; do
    version=$(basename "$file" .sql)
    name=$(basename "$file")
    sum=$(checksum_file "$file")
    existing=$(psql_t -c \
      "select checksum_sha256 from lazarilloos.applied_migrations
       where version = '$version' or (name = '$name' and version = split_part('$version', '_', 1))
       order by (version = '$version') desc limit 1" \
      | tr -d '[:space:]')
    if [ -n "$existing" ]; then
      if [ "$existing" != "$sum" ]; then
        fail "la migracion $name cambio despues de aplicarse (checksum distinto). No se reaplica automaticamente."
      fi
      skipped=$((skipped + 1))
      continue
    fi
    echo "Aplicando $name"
    # -1: migracion + registro en la misma transaccion.
    psql_q -1 \
      -f "$file" \
      -c "insert into lazarilloos.applied_migrations (version, name, checksum_sha256)
          values ('$version', '$name', '$sum')" >/dev/null
    applied=$((applied + 1))
  done < <(find "$MIGRATIONS_DIR" -maxdepth 1 -name '*.sql' -type f | LC_ALL=C sort)

  echo "Migraciones: $applied aplicadas, $skipped ya estaban"
}

# ---------------------------------------------------------------------------
# 3. Modo --check
# ---------------------------------------------------------------------------
check_migrations() {
  local has_history
  has_history=$(psql_t -c \
    "select to_regclass('lazarilloos.applied_migrations') is not null" \
    | tr -d '[:space:]')
  if [ "$has_history" != "t" ]; then
    fail "no hay historial lazarilloos.applied_migrations; ejecuta --apply primero en este proyecto"
  fi

  local file version name sum existing checked=0
  while IFS= read -r file; do
    version=$(basename "$file" .sql)
    name=$(basename "$file")
    sum=$(checksum_file "$file")
    existing=$(psql_t -c \
      "select checksum_sha256 from lazarilloos.applied_migrations
       where version = '$version' or (name = '$name' and version = split_part('$version', '_', 1))
       order by (version = '$version') desc limit 1" \
      | tr -d '[:space:]')
    if [ -z "$existing" ]; then
      fail "migracion pendiente: $name (ejecuta --apply)"
    fi
    if [ "$existing" != "$sum" ]; then
      fail "migracion $name modificada despues de aplicarse (checksum distinto)"
    fi
    checked=$((checked + 1))
  done < <(find "$MIGRATIONS_DIR" -maxdepth 1 -name '*.sql' -type f | LC_ALL=C sort)
  echo "Migraciones: $checked verificadas (checksums coinciden)"
}

# ---------------------------------------------------------------------------
# 4. Ejecucion
# ---------------------------------------------------------------------------
echo "Supabase remoto: modo $MODE$([ "$DB_ONLY" = "1" ] && echo " (db-only)")"
if [ "$MODE" = "apply" ]; then
  apply_migrations
else
  check_migrations
fi
verify_db_objects
if [ "$DB_ONLY" = "0" ]; then
  verify_rest
else
  echo "REST: omitido por --db-only"
fi
echo "OK: Supabase remoto verificado (sin secretos en la salida)"
