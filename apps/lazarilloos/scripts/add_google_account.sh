#!/usr/bin/env bash
# ============================================================================
# Añade la cuenta Google al móvil del mayor DESPUÉS de aprovisionar Device
# Owner (flujo OPCIONAL, para las apps de España que la necesitan: Cl@ve,
# tarjeta sanitaria, etc.). 9 dic 2026, petición de Nico y del hilo del autor.
#
# ¿Por qué después y no antes? `dpm set-device-owner` exige 0 cuentas en el
# móvil: con una cuenta ya puesta, el aprovisionamiento falla. Con Device
# Owner activo, añadir la cuenta después SÍ está permitido: LazarilloOS no aplica
# la restricción DISALLOW_MODIFY_ACCOUNTS (ver LazarilloDeviceAdminReceiver).
#
# Seguridad (importante):
# - Play Store NO se oculta ni entra en el kiosk: el mayor nunca la ve ni la
#   abre (KioskPackages.DENIED). El técnico la usa solo dentro de la ventana
#   de mantenimiento para instalar las apps permitidas, y luego la ventana se
#   cierra sola a los 15 minutos.
# - DISALLOW_INSTALL_UNKNOWN_SOURCES sigue activa: fuera de Play Store no se
#   instala nada salvo por cable con este Mac.
# - La cuenta queda a nombre de quien la familia decida. Valora una cuenta
#   dedicada del mayor gestionada por la familia, no la personal de nadie.
#
# Uso:
#   1. Con el móvil ya aprovisionado (provision_phone.sh) y conectado por USB,
#      abre la ventana de mantenimiento en el móvil: mantén pulsada 4 segundos
#      la parte derecha de la franja oscura de la hora.
#   2. Ejecuta:  bash scripts/add_google_account.sh
#   3. En la pantalla del móvil, inicia sesión con la cuenta Google elegida.
#   4. Instala desde Play Store las apps permitidas (Cl@ve, tarjeta sanitaria)
#      y añade sus paquetes a extra_apps del perfil en LazarilloOS Familia.
#   5. Cierra la ventana (botón "Móvil blindado" o espera 15 min).
# ============================================================================
set -euo pipefail
export PATH="$(brew --prefix 2>/dev/null || echo /opt/homebrew)/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

PKG="org.lazarillo.os"

echo "==> Comprobando conexión USB..."
adb wait-for-device

echo "==> Comprobando que LazarilloOS es Device Owner..."
# Misma comprobación que en provision_phone.sh: solo la sección «Device Owner»
# del volcado cuenta; $PKG aparece en otras partes y daba un falso positivo.
# Sin grep -q en la tubería (pipefail + SIGPIPE se leería como fallo).
DPM_DUMP="$(adb shell dumpsys device_policy 2>/dev/null || true)"
if ! grep -A3 "Device Owner" <<<"$DPM_DUMP" | grep "admin=ComponentInfo{$PKG/" >/dev/null; then
  echo "    ✗ LazarilloOS no es Device Owner todavía: ejecuta primero scripts/provision_phone.sh"
  exit 1
fi
echo "    Device Owner activo ✓"

echo "==> Comprobando que no se bloqueó la gestión de cuentas..."
if adb shell dumpsys user 2>/dev/null | grep -qi "no_modify_accounts"; then
  echo "    ✗ La restricción DISALLOW_MODIFY_ACCOUNTS está activa: no se puede añadir la cuenta."
  echo "      LazarilloOS no la aplica; si aparece, revísalo antes de seguir."
  exit 1
fi

echo ""
echo "Abre la ventana de mantenimiento en el móvil (pulsa 4 s la parte derecha"
echo "de la franja de la hora) y pulsa Enter aquí cuando esté abierta..."
read -r _

echo "==> Abriendo Ajustes > Cuentas > Añadir cuenta en el móvil..."
adb shell am start -a android.settings.ADD_ACCOUNT_SETTINGS >/dev/null

cat <<'TXT'
    Sigue en la pantalla del móvil:
      1. Elige "Google" e inicia sesión con la cuenta decidida por la familia.
      2. Instala las apps permitidas desde Play Store (Cl@ve, tarjeta sanitaria).
      3. En LazarilloOS Familia, añade sus paquetes a extra_apps del perfil
         (se descubren con: adb shell pm list packages | grep -i <nombre>).
      4. Cierra la ventana de mantenimiento al terminar.
    Play Store sigue fuera del kiosk: el mayor nunca la verá.
TXT
