#!/usr/bin/env bash
# Reprovisiona un movil que tenia la aplicacion Android anterior de LazarilloOS.
#
# Uso:
#   LEGACY_PACKAGE=<applicationId-anterior> bash scripts/reprovision_android.sh --yes
#   LEGACY_PACKAGE=... bash scripts/reprovision_android.sh   # pide confirmacion
#
# El nombre del paquete anterior NUNCA se hardcodea: llega en LEGACY_PACKAGE.
# Pasos: retira Device Owner, desinstala el paquete anterior, instala el APK
# nuevo y ejecuta apps/lazarilloos/scripts/provision_phone.sh.
#
# DESTRUCTIVO: el desinstalado borra las preferencias y datos locales del
# paquete anterior (PIN, credenciales de nube, contactos guardados en la app).
# Ver docs/MIGRACION-ANDROID.md antes de ejecutarlo.
#
# Requisitos: adb en PATH o ANDROID_SDK_ROOT/platform-tools; Git Bash en
# Windows. Si falta el APK, se compila con scripts/android_build.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PKG="org.lazarillo.os"
APK="${APK:-$ROOT/apps/lazarilloos/lazarilloos.apk}"
YES=0

for arg in "$@"; do
  case "$arg" in
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) printf 'ERROR: argumento desconocido: %s\n' "$arg" >&2; exit 2 ;;
  esac
done

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

LEGACY_PACKAGE="${LEGACY_PACKAGE:-}"
[ -n "$LEGACY_PACKAGE" ] || fail "Define LEGACY_PACKAGE con el applicationId de la app anterior (no se hardcodea)."
case "$LEGACY_PACKAGE" in
  *[!A-Za-z0-9_.]*|.*|*.) fail "LEGACY_PACKAGE no parece un applicationId valido: $LEGACY_PACKAGE" ;;
esac
[ "$LEGACY_PACKAGE" != "$PKG" ] || fail "LEGACY_PACKAGE es el paquete nuevo ($PKG); no hay nada que migrar."

# --- adb -------------------------------------------------------------------
ADB="${ADB:-}"
if [ -z "$ADB" ]; then
  SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
  for cand in "$SDK/platform-tools/adb" "$SDK/platform-tools/adb.exe"; do
    if [ -n "$SDK" ] && [ -x "$cand" ]; then ADB="$cand"; break; fi
  done
fi
if [ -z "$ADB" ]; then
  ADB="$(command -v adb || true)"
fi
[ -n "$ADB" ] || fail "adb no encontrado. Define ANDROID_SDK_ROOT (platform-tools) o pon adb en PATH."
command -v "$ADB" >/dev/null 2>&1 || [ -x "$ADB" ] || fail "adb no es ejecutable: $ADB"

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) ADB_DIR="$(dirname "$(cygpath -u "$ADB")")" ;;
  *) ADB_DIR="$(dirname "$ADB")" ;;
esac
export PATH="$ADB_DIR:$PATH"
if [ -n "${PYTHON3:-}" ]; then
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) PY_DIR="$(dirname "$(cygpath -u "$PYTHON3")")" ;;
    *) PY_DIR="$(dirname "$PYTHON3")" ;;
  esac
  export PATH="$PY_DIR:$PATH"
fi

STATE="$("$ADB" get-state 2>/dev/null | tr -d '\r' || true)"
[ "$STATE" = "device" ] || fail "No hay un movil autorizado por USB. Revisa 'adb devices -l' y acepta la huella RSA."
MODEL="$("$ADB" shell getprop ro.product.model 2>/dev/null | tr -d '\r' || true)"
SDK_VER="$("$ADB" shell getprop ro.build.version.sdk 2>/dev/null | tr -d '\r' || true)"
printf 'Movil: %s (Android SDK %s)\n' "${MODEL:-desconocido}" "${SDK_VER:-?}"

if [ ! -f "$APK" ]; then
  echo "== APK nuevo no encontrado; compilando ambos APK..."
  bash "$ROOT/scripts/android_build.sh"
fi
[ -f "$APK" ] || fail "Falta el APK nuevo: $APK"

if [ "$YES" != "1" ]; then
  printf '\nEsto RETIRA Device Owner, DESINSTALA %s y BORRA sus datos locales.\n' "$LEGACY_PACKAGE"
  printf 'Escribe REPROVISION para continuar: '
  ANSWER=""
  read -r ANSWER || true
  [ "$ANSWER" = "REPROVISION" ] || fail "Cancelado sin cambios."
fi

policy_has_legacy() {
  local owners policy
  owners="$("$ADB" shell dpm list-owners 2>/dev/null | tr -d '\r' || true)"
  policy="$("$ADB" shell dumpsys device_policy 2>/dev/null | tr -d '\r' || true)"
  printf '%s\n%s\n' "$owners" "$policy" | grep -qF "$LEGACY_PACKAGE"
}

echo "== 1. Retirando Device Owner de $LEGACY_PACKAGE"
if policy_has_legacy; then
  OWNERS="$("$ADB" shell dpm list-owners 2>/dev/null | tr -d '\r' || true)"
  COMPONENT="$(printf '%s\n' "$OWNERS" \
    | sed -n 's/.*ComponentInfo{\([^}]*\)}.*/\1/p' \
    | grep -F "$LEGACY_PACKAGE/" | head -n 1 || true)"
  if [ -z "$COMPONENT" ]; then
    POLICY="$("$ADB" shell dumpsys device_policy 2>/dev/null | tr -d '\r' || true)"
    COMPONENT="$(printf '%s\n' "$POLICY" | tr ' ' '\n' \
      | grep -F "$LEGACY_PACKAGE/" | head -n 1 | tr -d '},' || true)"
  fi
  [ -n "$COMPONENT" ] || fail "No pude identificar el componente Device Owner. Revisa 'adb shell dpm list-owners' y retiralo a mano."
  echo "   dpm remove-active-admin --user 0 $COMPONENT"
  "$ADB" shell dpm remove-active-admin --user 0 "$COMPONENT" || \
    "$ADB" shell dpm remove-active-admin "$COMPONENT" || true
  if policy_has_legacy; then
    fail "Android no permitio retirar Device Owner de $LEGACY_PACKAGE. En builds de produccion suele hacer falta restablecer de fabrica (ver docs/MIGRACION-ANDROID.md)."
  fi
  echo "   Device Owner retirado."
else
  echo "   El paquete anterior no figura como Device Owner."
fi

echo "== 2. Desinstalando $LEGACY_PACKAGE"
if "$ADB" shell pm path "$LEGACY_PACKAGE" >/dev/null 2>&1; then
  if ! OUT="$("$ADB" uninstall "$LEGACY_PACKAGE" 2>&1)"; then
    fail "No se pudo desinstalar $LEGACY_PACKAGE: $(printf '%s' "$OUT" | tr -d '\r'). Si sigue como admin/DO, retiralo primero o restablece de fabrica."
  fi
  printf '   %s\n' "$(printf '%s' "$OUT" | tr -d '\r')"
else
  echo "   Ya no estaba instalado."
fi

echo "== 3. Instalando $APK"
if ! OUT="$("$ADB" install -r "$APK" 2>&1)"; then
  fail "adb install fallo: $(printf '%s' "$OUT" | tr -d '\r'). Si es INSTALL_FAILED_UPDATE_INCOMPATIBLE (firma distinta), desinstala a mano $PKG (perderas sus datos) y repite."
fi
printf '   %s\n' "$(printf '%s' "$OUT" | tr -d '\r' | tail -n 1)"

echo "== 4. Provisionando el movil (roles, Device Owner y ajustes)"
bash "$ROOT/apps/lazarilloos/scripts/provision_phone.sh"

cat <<EOF

Reprovision completado.
- Datos del paquete anterior ($LEGACY_PACKAGE): BORRADOS (preferencias, PIN, credenciales y contactos locales).
- La nube familiar (Supabase) no se borra, pero hay que reconectar el movil con
  apps/lazarilloos/scripts/connect_cloud.sh y revisar docs/MIGRACION-ANDROID.md.
- Si provision_phone.sh desactivo ADB, reactívalo en Ajustes > Opciones para
  desarrolladores para volver a usar este script.
EOF
