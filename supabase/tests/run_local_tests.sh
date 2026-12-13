#!/usr/bin/env bash
# Ensayo local de las migraciones Supabase en un Postgres real (temporal, sin red,
# sin tocar ningún Supabase de verdad). Levanta un cluster en /tmp, crea los roles
# anon/authenticated y el stub de auth.uid() como hace Supabase, aplica las
# migraciones en orden y ejecuta los tests SQL (test_*.sql) con ON_ERROR_STOP.
#
# PG_BIN debe tener initdb/pg_ctl/postgres (p. ej. /usr/lib/postgresql/14/bin o
# los binarios "embedded" de zonky en ~/pgsql/bin). psql puede venir del cliente
# del sistema. Sin cuentas, sin servicios externos, 0 EUR.
set -euo pipefail
cd "$(dirname "$0")"

if [ -x /usr/lib/postgresql/14/bin/initdb ]; then
  PG_BIN="${PG_BIN:-/usr/lib/postgresql/14/bin}"
else
  PG_BIN="${PG_BIN:-$HOME/pgsql/bin}"
fi
PSQL_BIN="${PSQL_BIN:-$(command -v psql)}"
# TMPDIR respetado: /tmp puede ser un tmpfs pequeno y llenarse (medido
# 2026-12-13: initdb moria por disco lleno con /tmp al 97%).
PGDATA="$(mktemp -d "${TMPDIR:-/tmp}/lazarilloos-pgdata.XXXXXX")"
SOCK="$(mktemp -d "${TMPDIR:-/tmp}/lazarilloos-pgsock.XXXXXX")"
PORT=55439
DB=lazarilloos_test

cleanup() {
  "$PG_BIN/pg_ctl" -D "$PGDATA" -m immediate stop >/dev/null 2>&1 || true
  rm -rf "$PGDATA" "$SOCK"
}
trap cleanup EXIT

"$PG_BIN/initdb" -D "$PGDATA" --no-sync -E UTF-8 >/dev/null
"$PG_BIN/pg_ctl" -D "$PGDATA" -o "-k $SOCK -p $PORT -c listen_addresses=''" -w start >/dev/null

PSQL="$PSQL_BIN -h $SOCK -p $PORT -X -q -v ON_ERROR_STOP=1"
$PSQL -d postgres -c "create database $DB" >/dev/null

# Roles y stub de Supabase Auth: auth.uid() lee el claim 'sub' del JWT, que en
# el ensayo se fija con:  SET request.jwt.claim.sub = '<uuid>';
$PSQL -d "$DB" <<'SQL'
create role anon nologin;
create role authenticated nologin;
grant usage on schema public to anon, authenticated;
create extension if not exists pgcrypto;
create schema if not exists auth;
create or replace function auth.uid() returns uuid
language sql stable as $$
  select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
$$;
SQL

# Stub SIMULADO de Supabase Storage (en el real lo crea la plataforma): solo lo
# que usa la migración 013. Las políticas se prueban de verdad; el servicio no.
$PSQL -d "$DB" <<'SQL'
create schema if not exists storage;
create table storage.buckets (id text primary key, name text, public boolean default false,
  file_size_limit bigint, allowed_mime_types text[]);
create table storage.objects (id uuid primary key default gen_random_uuid(), bucket_id text, name text);
alter table storage.objects enable row level security;
create or replace function storage.foldername(name text) returns text[]
language sql immutable as $$ select (string_to_array(name, '/'))[1:array_length(string_to_array(name,'/'),1)-1] $$;
grant usage on schema storage to anon, authenticated;
grant select, insert, update, delete on storage.objects to anon, authenticated;
SQL

# Guarda anti-colisión (2026-12-13: hubo dos 022): prefijos numéricos
# únicos y cadena contigua 001..N, o el ensayo no arranca.
python3 - <<'PYEOF'
import glob, os, sys
files = sorted(os.path.basename(p) for p in glob.glob('../migrations/*.sql'))
prefixes = []
for f in files:
    head = f.split('_', 1)[0]
    if len(head) != 3 or not head.isdigit():
        sys.exit(f'migración sin prefijo NNN_: {f}')
    prefixes.append(int(head))
if prefixes != list(range(1, len(files) + 1)):
    sys.exit(f'cadena de migraciones no contigua o con duplicados: {files}')
print(f'== cadena de migraciones OK: 001-{len(files):03d} ({len(files)} ficheros)')
PYEOF

for m in ../migrations/*.sql; do
  echo "== migration $(basename "$m")"
  $PSQL -d "$DB" -f "$m" >/dev/null
done

for t in test_*.sql; do
  echo "== test $t"
  $PSQL -d "$DB" -f "$t"
done

echo "ALL LOCAL SUPABASE TESTS PASSED"
