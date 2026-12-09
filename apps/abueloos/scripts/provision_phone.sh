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
APK="$ROOT/abueloos.apk"
PKG="org.abueloos.os"
ADMIN="$PKG/.AbueloDeviceAdminReceiver"

echo "==> 1. Comprobando conexión USB con el móvil..."
adb wait-for-device
MODEL="$(adb shell getprop ro.product.model | tr -d '\r')"
SDK_VER="$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
echo "    Conectado: $MODEL (Android SDK $SDK_VER)"

if [ ! -f "$APK" ]; then
  echo "==> Compilando abueloos.apk..."
  bash "$ROOT/build.sh"
fi

echo "==> 2. Instalando AbueloOS ($APK)..."
adb install -r "$APK"

# Instala un APK SOLO si está firmado por el certificado esperado (SHA-256).
# Sin apksigner o sin coincidencia de hash, la app NO se instala: ningún APK
# entra en el móvil del mayor sin verificar su firma.
# Uso: install_verified_apk <paquete> <sha256_cert> <ruta_apk> <nombre>
APKSIGNER="$(ls -d "${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$(brew --prefix 2>/dev/null || echo /opt/homebrew)/share/android-commandlinetools}}"/build-tools/*/apksigner 2>/dev/null | tail -1)"
install_verified_apk() {
  local pkg="$1" sha="$2" apk="$3" label="$4"
  if adb shell pm path "$pkg" >/dev/null 2>&1; then
    echo "    $label ($pkg) ya está instalado."
    return 0
  fi
  # El hash es obligatorio y exacto: 64 hex. Sin él, o con un formato raro
  # (vacío, prefijo corto...), la app NO se instala: no hay instalación sin
  # verificación.
  if [[ ! "$sha" =~ ^[0-9a-f]{64}$ ]]; then
    echo "    ⚠️  $label ($pkg): SHA-256 del certificado ausente o inválido (se exigen 64 hex). No se instala."
    return 0
  fi
  [[ "$apk" = /* ]] || apk="$ROOT/$apk"
  if [ ! -f "$apk" ]; then
    echo "    (Opcional) Sin $label: falta el APK ($apk)."
    return 0
  fi
  if [ -z "$APKSIGNER" ]; then
    echo "    ⚠️  Sin apksigner (Android SDK build-tools): $label NO se instala sin verificar."
    return 0
  fi
  # Comparación anclada al final de la línea: un prefijo corto nunca casa.
  if ! "$APKSIGNER" verify --print-certs "$apk" 2>/dev/null | grep -qi "SHA-256 digest: ${sha}\$"; then
    echo "    ⚠️  $apk no está firmado por el certificado esperado de $label. No se instala."
    return 0
  fi
  echo "    Instalando $label ($pkg)..."
  adb install -r "$apk"
}

# WhatsApp comes preinstalled so its button shows on the home screen from day one.
# Download it from https://www.whatsapp.com/android and leave it at vendor/WhatsApp.apk
# (or point WHATSAPP_APK at it). The APK is checked against WhatsApp's signing certificate.
WHATSAPP_APK="${WHATSAPP_APK:-$ROOT/vendor/WhatsApp.apk}"
WHATSAPP_CERT_SHA256="fb920d381bee1b2093f27dc8f13d994da629dc91887d0529b35c9a2dc4f4a6c2"
echo "==> 2b. Apps verificadas por firma..."
install_verified_apk "com.whatsapp" "$WHATSAPP_CERT_SHA256" "$WHATSAPP_APK" "WhatsApp"

# Apps extra de la familia (sanidad, Cl@ve, banco...): lista configurable en
# vendor/extra_apps.tsv (formato y cómo sacar el SHA-256: vendor/extra_apps.example.tsv).
# El repo NO trae hashes ni paquetes de terceros: cada familia añade los suyos
# tras verificarlos, y sin las 4 columnas completas la app no se instala.
# Ojo: para las apps de España con cuenta Google (Cl@ve, tarjeta sanitaria) el
# camino recomendado es Play Store en la ventana de mantenimiento
# (ver INTEGRACION.md > Cuenta Google y apps de España), no un APK suelto.
EXTRA_APPS_TSV="${EXTRA_APPS_TSV:-$ROOT/vendor/extra_apps.tsv}"
if [ -f "$EXTRA_APPS_TSV" ]; then
  while IFS=$'\t' read -r pkg sha apk label; do
    pkg="${pkg%$'\r'}"
    case "$pkg" in ''|'#'*) continue;; esac
    install_verified_apk "$pkg" "$sha" "$apk" "${label:-$pkg}"
  done < "$EXTRA_APPS_TSV"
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
# Rol SMS (best effort): sin él Android puede no entregar todos los SMS a la app,
# así que el filtro anti-estafa NO se promete; solo se intenta y se avisa.
if ! adb shell cmd role add-role-holder --user 0 android.app.role.SMS "$PKG" 0 >/dev/null 2>&1; then
  echo "    AVISO: no se pudo conceder el rol SMS; el filtro de SMS funcionará solo con los mensajes que Android entregue a AbueloOS (no se promete filtrar todos)."
fi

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

# PIN del panel familiar: se genera una sola vez y connect_cloud.sh lo envía
# al receptor junto con el resto de la configuración de nube.
ENV_FILE="$ROOT/.env"
FPIN="$(grep -E '^ABUELOOS_FAMILY_PIN=[0-9]' "$ENV_FILE" 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '\r' || true)"
if ! [[ "$FPIN" =~ ^[0-9]{4,12}$ ]]; then
  SEED="$(od -An -N4 -tu4 /dev/urandom | tr -d ' \n')"
  FPIN="$(printf '%06d' $((10#$SEED % 1000000)))"
  printf 'ABUELOOS_FAMILY_PIN=%s\n' "$FPIN" >> "$ENV_FILE"
  echo "==> PIN del panel familiar (guárdalo; no se volverá a mostrar): $FPIN"
fi
# Se envía ya al receptor (protegido por DUMP): el panel queda usable aunque
# este móvil no tenga nube configurada todavía.
adb shell am broadcast -f 0x20 -n "$PKG/.CloudConfigReceiver" -a "$PKG.SET_CLOUD" \
  --es family_pin "$FPIN" >/dev/null 2>&1 || true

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
echo "   - Para abrir el panel técnico (con el PIN familiar) o conectar Wi-Fi / Gmail:"
echo "     Mantén pulsada 4 segundos la parte derecha de la franja oscura de la hora."
echo "   - El abuelo de este móvil se asigna desde la app AbueloOS Familia (no en el panel)."
echo "   - Recuerda quitar el código PIN de la tarjeta SIM antes de entregárselo al abuelo."
echo "============================================================================"
