#!/usr/bin/env bash
# Espejo local de la CI. Ejecuta los mismos bancos que los workflows, o falla
# con un mensaje claro si falta una dependencia. No simula resultados: cada
# banco imprime su propia salida y este script devuelve != 0 si algo falla.
#
#   bash scripts/ci_local.sh
#   bash scripts/ci_local.sh --guards   # solo guardas rapidas (sin cargo/JDK)
#   SKIP_ANDROID=1 SKIP_SUPABASE=1 SKIP_IOS=1 bash scripts/ci_local.sh
#
# Variables: SKIP_QUICK, SKIP_ANDROID, SKIP_SUPABASE, SKIP_IOS (1/true/yes).
# SKIP_QUICK permite correr Android/Supabase sin cargo (banco quick).
# Requisitos por banco:
#   escaner + quick : python3, cargo, node
#   Android         : java, mvn, unzip, Pillow, ANDROID_SDK_ROOT con
#                     build-tools/35.0.0 y platforms/android-36
#   Supabase        : psql + initdb, o Docker con el demonio accesible
#   iOS             : macOS + Xcode + xcodegen
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

is_skip() {
  case "${1:-0}" in
    1|true|TRUE|yes|YES) return 0 ;;
    *) return 1 ;;
  esac
}

step() { printf '\n== %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
need() {
  command -v "$1" >/dev/null 2>&1 || die "falta '$1' en PATH. Instalalo o usa la variable SKIP_* correspondiente si el banco no aplica."
}

GUARDS_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --guards) GUARDS_ONLY=1 ;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) printf 'ERROR: argumento desconocido: %s\n' "$arg" >&2; exit 2 ;;
  esac
done

SKIPPED=()
if is_skip "${SKIP_QUICK:-0}"; then SKIPPED+=("quick"); fi
if is_skip "${SKIP_ANDROID:-0}"; then SKIPPED+=("Android"); fi
if is_skip "${SKIP_SUPABASE:-0}"; then SKIPPED+=("Supabase"); fi
if is_skip "${SKIP_IOS:-0}"; then SKIPPED+=("iOS"); fi

step "Dependencias base"
need python3
if [ "$GUARDS_ONLY" = "0" ] && ! is_skip "${SKIP_QUICK:-0}"; then need cargo; fi
need node
python3 --version
if [ "$GUARDS_ONLY" = "0" ] && ! is_skip "${SKIP_QUICK:-0}"; then cargo --version; fi
node --version

step "Escaner anti-secretos"
python3 Indoor-UWB/security/secretos.py .

step "Guarda de marca"
python3 scripts/check_branding.py .

step "Guarda de distribucion (versiones, manifiestos, privacidad iOS)"
python3 scripts/check_distribution.py .

step "Guarda anti-deriva de docs de estado (conteos/migraciones/flags/PRs)"
python3 scripts/check_docs_drift.py .

step "Guarda del 112 (solo ACTION_DIAL manual)"
python3 scripts/check_112_guard.py .

step "Edge Functions (push-dispatch, escalation-worker, retention-worker, emtusa-bus, family-join, device-claim)"
bash scripts/test_edge_functions.sh

step "Tests de los guardas (scripts/tests)"
python3 -m unittest discover -s scripts/tests -p 'test_*.py'

step "iOS estatico (project.yml/Info.plist, sin Xcode)"
if python3 -c 'import yaml' >/dev/null 2>&1; then
  python3 scripts/check_ios_project.py .
else
  echo "SKIP: falta PyYAML (python3 -m pip install pyyaml); no es un PASS."
  SKIPPED+=("iOS-estatico-sin-PyYAML")
fi

step "Web-installer (node --test, sin red)"
(cd apps/lazarilloos/web-installer && node --test)

if [ "$GUARDS_ONLY" = "1" ]; then
  printf '\n== Resumen (--guards)\n'
  echo "Guardas rapidas OK. NO ejecutados: banco quick, Android, Supabase, iOS."
  if [ ${#SKIPPED[@]} -gt 0 ]; then printf 'Omitidos: %s\n' "${SKIPPED[*]}"; fi
  exit 0
fi

step "Banco rapido (scripts/test_lazarillo.sh quick)"
if is_skip "${SKIP_QUICK:-0}"; then
  echo "SKIP: SKIP_QUICK=${SKIP_QUICK} (no es un PASS del banco quick)"
else
  bash scripts/test_lazarillo.sh quick
fi

step "Android host (JUnit + Robolectric)"
if is_skip "${SKIP_ANDROID:-0}"; then
  echo "SKIP: SKIP_ANDROID=${SKIP_ANDROID}"
else
  need java
  need mvn
  need unzip
  [ -n "${ANDROID_SDK_ROOT:-}" ] || die "Android: define ANDROID_SDK_ROOT (SDK de Android)."
  [ -x "$ANDROID_SDK_ROOT/build-tools/35.0.0/aapt2" ] || die "Android: falta $ANDROID_SDK_ROOT/build-tools/35.0.0/aapt2."
  [ -f "$ANDROID_SDK_ROOT/platforms/android-36/android.jar" ] || die "Android: falta $ANDROID_SDK_ROOT/platforms/android-36/android.jar."
  python3 -c 'import PIL' 2>/dev/null || die "Android: falta Pillow (python3 -m pip install pillow)."
  export TESTLIB="${TESTLIB:-$HOME/testlib}"
  if ! compgen -G "$TESTLIB/*.jar" >/dev/null; then
    bash scripts/fetch_android_testlib.sh
  fi
  bash apps/lazarilloos/tests/run.sh
  bash apps/familia-android/tests/run.sh
fi

step "Supabase local (migraciones + RLS)"
if is_skip "${SKIP_SUPABASE:-0}"; then
  echo "SKIP: SKIP_SUPABASE=${SKIP_SUPABASE}"
else
  HAVE_LOCAL_PG=0
  # PG_BIN puede traer psql+initdb juntos (p. ej. Postgres embebido) sin
  # estar en PATH: cuenta igual que el Postgres del sistema.
  if [ -n "${PG_BIN:-}" ] && [ -x "$PG_BIN/initdb" ] && [ -x "$PG_BIN/psql" ]; then
    HAVE_LOCAL_PG=1
    export PSQL_BIN="${PSQL_BIN:-$PG_BIN/psql}"
  elif command -v psql >/dev/null 2>&1 && command -v initdb >/dev/null 2>&1; then
    HAVE_LOCAL_PG=1
  elif command -v psql >/dev/null 2>&1 && [ -n "${PG_BIN:-}" ] && [ -x "$PG_BIN/initdb" ]; then
    HAVE_LOCAL_PG=1
  fi
  if [ "$HAVE_LOCAL_PG" = 1 ]; then
    bash supabase/tests/run_local_tests.sh
  elif command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    echo "Postgres local no disponible; usando Docker (postgres:16, montaje de solo lectura)."
    HOST_ROOT="$ROOT"
    if command -v cygpath >/dev/null 2>&1; then
      HOST_ROOT="$(cygpath -w "$ROOT")"
    fi
    # La copia dentro del contenedor normaliza CRLF del checkout de Windows sin
    # tocar el repo; el banco corre igual que en Linux.
    MSYS_NO_PATHCONV=1 docker run --rm --user postgres \
      -e PG_BIN=/usr/lib/postgresql/16/bin \
      -e PSQL_BIN=/usr/bin/psql \
      -v "$HOST_ROOT:/src:ro" -w /src \
      postgres:16 bash -c 'cp -a /src/supabase /tmp/supabase && sed -i "s/\r$//" /tmp/supabase/tests/run_local_tests.sh && bash /tmp/supabase/tests/run_local_tests.sh'
  else
    die "Supabase: faltan psql+initdb (o PG_BIN) y Docker no esta disponible. Instala PostgreSQL o usa SKIP_SUPABASE=1."
  fi
fi

step "iOS (xcodegen + xcodebuild test)"
if is_skip "${SKIP_IOS:-0}"; then
  echo "SKIP: SKIP_IOS=${SKIP_IOS}"
else
  [ "$(uname -s)" = "Darwin" ] || die "iOS: requiere macOS con Xcode; usa SKIP_IOS=1 en otro sistema."
  need xcodegen
  need xcodebuild
  need xcrun
  test -f apps/familia-ios/project.yml || die "iOS: falta apps/familia-ios/project.yml."
  (
    cd apps/familia-ios
    xcodegen generate --spec project.yml
    test -d LazarilloOSFamilia.xcodeproj || die "iOS: xcodegen no genero LazarilloOSFamilia.xcodeproj."
    xcodebuild -list -project LazarilloOSFamilia.xcodeproj
    if ! DEVICE_ID="$(xcrun simctl list devices available -j | python3 -c '
import json, sys
data = json.load(sys.stdin).get("devices", {})
for runtime in sorted(data):
    if "iOS" not in runtime:
        continue
    for device in data[runtime]:
        if device.get("isAvailable") and device.get("name", "").startswith("iPhone"):
            print(device["udid"])
            sys.exit(0)
sys.exit(1)
')"; then
      die "iOS: no hay simulador de iPhone disponible."
    fi
    echo "Simulador: $DEVICE_ID"
    xcodebuild -project LazarilloOSFamilia.xcodeproj \
      -scheme LazarilloOSFamilia \
      -configuration Debug \
      -destination "platform=iOS Simulator,id=$DEVICE_ID" \
      CODE_SIGNING_ALLOWED=NO \
      test
  )
fi

printf '\n== Resumen\n'
echo "Bancos ejecutados sin error local. Esto no es evidencia de hardware, iOS ni CI remota."
if [ ${#SKIPPED[@]} -gt 0 ]; then
  printf 'Omitidos por SKIP_*: %s\n' "${SKIPPED[*]}"
fi
