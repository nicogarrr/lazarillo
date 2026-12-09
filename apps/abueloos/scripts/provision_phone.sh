#!/usr/bin/env bash
# ============================================================================
# Aprovisionamiento completo de un móvil Android limpio
# como móvil AbueloOS en modo Device Owner.
#
# PASOS PREVIOS EN EL MÓVIL RECIÉN SACADO DE LA CAJA (2 minutos):
# 1. Enciende el móvil y completa la bienvenida SALTANDO Wi-Fi y SALTANDO la cuenta Google
#    (¡MUY IMPORTANTE: debe haber 0 cuentas añadidas en Ajustes > Contraseñas y cuentas!).
# 2. Ve a Ajustes > Acerca del teléfono > toca 7 veces "Número de compilación".
# 3. Ve a Ajustes > Sistema > Opciones para desarrolladores > activa "Depuración por USB".
# 4. Conéctalo por cable USB-C a este Mac, marca "Permitir siempre" en la pantalla del móvil y ejecuta:
#      bash scripts/provision_phone.sh
# ============================================================================
set -euo pipefail
export PATH="$(brew --prefix 2>/dev/null || echo /opt/homebrew)/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APK="$ROOT/android/abueloos.apk"
PKG="org.abueloos.os"
ADMIN="$PKG/.AbueloDeviceAdminReceiver"

echo "==> 1. Comprobando conexión USB con el móvil..."
adb wait-for-device
MODEL="$(adb shell getprop ro.product.model | tr -d '\r')"
SDK_VER="$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
echo "    Conectado: $MODEL (Android SDK $SDK_VER)"

if [ ! -f "$APK" ]; then
  echo "==> Compilando abueloos.apk..."
  bash "$ROOT/android/build.sh"
fi

echo "==> 2. Instalando AbueloOS ($APK)..."
adb install -r "$APK"

# WhatsApp comes preinstalled so its button shows on the home screen from day one.
# Download it from https://www.whatsapp.com/android and leave it at vendor/WhatsApp.apk
# (or point WHATSAPP_APK at it). The APK is checked against WhatsApp's signing certificate.
WHATSAPP_APK="${WHATSAPP_APK:-$ROOT/vendor/WhatsApp.apk}"
WHATSAPP_CERT_SHA256="fb920d381bee1b2093f27dc8f13d994da629dc91887d0529b35c9a2dc4f4a6c2"
if adb shell pm path com.whatsapp >/dev/null 2>&1; then
  echo "==> 2b. WhatsApp ya está instalado."
elif [ -f "$WHATSAPP_APK" ]; then
  APKSIGNER="$(ls -d "${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$(brew --prefix 2>/dev/null || echo /opt/homebrew)/share/android-commandlinetools}}"/build-tools/*/apksigner 2>/dev/null | tail -1)"
  if [ -n "$APKSIGNER" ] && ! "$APKSIGNER" verify --print-certs "$WHATSAPP_APK" 2>/dev/null \
       | grep -qi "SHA-256 digest: $WHATSAPP_CERT_SHA256"; then
    echo "    ⚠️  $WHATSAPP_APK no está firmado por WhatsApp. No se instala."
  else
    echo "==> 2b. Instalando WhatsApp..."
    adb install -r "$WHATSAPP_APK"
  fi
else
  echo "==> 2b. (Opcional) Sin WhatsApp: deja el APK en vendor/WhatsApp.apk para instalarlo."
fi

echo "==> 3. Activando modo Device Owner oficial (conservando Bootloader cerrado y Play Integrity)..."
if adb shell dumpsys device_policy | grep -q "$PKG"; then
  echo "    Device Owner ya estaba activo para $PKG ✓"
else
  adb shell dpm set-device-owner "$ADMIN"
  echo "    ¡Device Owner activado con éxito! ✓"
fi

echo "==> 4. Configurando navegación clásica de 3 botones grandes (sin gestos accidentales en bordes)..."
adb shell cmd overlay enable com.android.internal.systemui.navbar.threebutton >/dev/null 2>&1 || true

echo "==> 5. Asignando Abuelo como Pantalla de Inicio y Teléfono Principal XXL (ROLE_DIALER)..."
adb shell cmd role add-role-holder --user 0 android.app.role.HOME "$PKG" 0 >/dev/null 2>&1 || true
adb shell cmd role add-role-holder --user 0 android.app.role.DIALER "$PKG" 0 >/dev/null 2>&1 || true
adb shell cmd role add-role-holder --user 0 android.app.role.CALL_SCREENING "$PKG" 0 >/dev/null 2>&1 || true

echo "==> 6. Permisos especiales (Brillo mínimo, No Molestar, Exención de batería y Alarmas exactas)..."
adb shell appops set "$PKG" WRITE_SETTINGS allow >/dev/null 2>&1 || true
adb shell appops set "$PKG" SCHEDULE_EXACT_ALARM allow >/dev/null 2>&1 || true
adb shell cmd notification allow_dnd "$PKG" >/dev/null 2>&1 || true
adb shell dumpsys deviceidle whitelist "+$PKG" >/dev/null 2>&1 || true

echo "==> 7. Ajustes de fluidez, pantalla sin bloqueo intermedio (Efecto Móvil de Tapa) y sincronización horaria..."
adb shell locksettings set-disabled true || true
adb shell settings put system screen_off_timeout 120000
adb shell settings put system screen_brightness_mode 0
adb shell settings put system screen_brightness 185
adb shell settings put global window_animation_scale 0.5
adb shell settings put global transition_animation_scale 0.5
adb shell settings put global animator_duration_scale 0.5
adb shell settings put global airplane_mode_radios "bluetooth,uwb,wimax"
adb shell settings put secure volume_hush_gesture 0

EPOCH_MS="$(python3 -c 'import time; print(int(time.time() * 1000))')"
adb shell am broadcast -a org.abueloos.os.SYNC_TIME -n "$ADMIN" --el epoch_ms "$EPOCH_MS" >/dev/null 2>&1 || true

echo "==> 8. Silenciando avisos molestos de fábrica (Consejos Moto, YouTube, Fotos)..."
for noisy in com.motorola.moto com.motorola.actions com.motorola.genie com.google.android.youtube com.google.android.apps.photos; do
  adb shell cmd appops set "$noisy" POST_NOTIFICATION ignore >/dev/null 2>&1 || true
done

echo "==> 9. Lanzando AbueloOS..."
adb shell am start -n "$PKG/.HomeActivity" >/dev/null

echo "==> 10. Conectando con la nube familiar (AbueloOS Familia)..."
if grep -q '^ABUELOOS_SUPABASE_URL=' "$ROOT/.env" 2>/dev/null; then
  bash "$ROOT/scripts/connect_cloud.sh" || echo "    No se pudo conectar ahora; repetir luego con scripts/connect_cloud.sh"
else
  echo "    Sin datos de la nube en .env: el móvil funciona sin conexión familiar."
  echo "    Para conectarlo, ver README.md (Conectar la nube) y ejecutar scripts/connect_cloud.sh"
fi

echo ""
echo "============================================================================"
echo "✅ ¡LISTO! $MODEL aprovisionado con AbueloOS."
echo "   - Para elegir perfil (Carmen / Paco / Manolo / Pilar) o conectar Wi-Fi / Gmail:"
echo "     Mantén pulsada 4 segundos la parte derecha de la franja oscura de la hora."
echo "   - Recuerda quitar el código PIN de la tarjeta SIM antes de entregárselo al abuelo."
echo "============================================================================"
