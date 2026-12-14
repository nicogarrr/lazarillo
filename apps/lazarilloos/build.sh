#!/usr/bin/env bash
# Build lazarilloos.apk (LazarilloOS) without Gradle in ~1.5 seconds.
# Compatible with minSdkVersion 28 (Android 9) up to targetSdkVersion 36 (Android 16).
set -euo pipefail
cd "$(dirname "$0")"

BREW="$(brew --prefix 2>/dev/null || echo /opt/homebrew)"  # /opt/homebrew (Apple Silicon) or /usr/local (Intel)
if [ -d "$BREW/opt/openjdk/libexec/openjdk.jdk/Contents/Home" ]; then
  export JAVA_HOME="$BREW/opt/openjdk/libexec/openjdk.jdk/Contents/Home"
  export PATH="$JAVA_HOME/bin:$BREW/bin:$PATH"
fi

SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$BREW/share/android-commandlinetools}}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-36/android.jar"
ENV_FILE=".env"
LEGACY_ENV_FILE="../.env"  # ruta antigua (apps/.env): solo lectura y migración (C5, 9 dic)
KS="keystore/lazarilloos.jks"
PHOTO="../assets/foto_familia.jpg"
PYTHON="${PYTHON3:-python3}"
# Release fail-closed (docs/DISTRIBUCION.md): con LAZARILLO_RELEASE=1 nunca
# se genera clave ni contrasena nuevas. Una clave distinta a la instalada
# hace que Android rechace la actualizacion y rompe el device-owner; si
# falta la clave de siempre, el build de release debe parar, no inventar.
RELEASE=0
case "${LAZARILLO_RELEASE:-0}" in 1|true|TRUE|yes|YES) RELEASE=1 ;; esac

[ -f "$JAR" ] || { echo "missing $JAR"; exit 1; }
command -v "$PYTHON" >/dev/null 2>&1 || { echo "missing $PYTHON (Python 3 con Pillow: python3 -m pip install pillow)" >&2; exit 1; }

if [ ! -f "$PHOTO" ]; then
  mkdir -p ../assets
  "$PYTHON" -c '
from PIL import Image
img = Image.new("RGB", (1080, 720), (15, 23, 42))
img.save("../assets/foto_familia.jpg", "JPEG", quality=90)
'
fi

# Signing key: your own, created on the first build. Its password lives in .env
# (LAZARILLO_KS_PASS, git-ignored), the SAME .env as connect_cloud.sh (C5: before,
# this script used ../.env and the cloud scripts .env — two divergent files).
LAZARILLO_KS_PASS="${LAZARILLO_KS_PASS:-$(grep '^LAZARILLO_KS_PASS=.' "$ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)}"
if [ -z "$LAZARILLO_KS_PASS" ] && [ -f "$LEGACY_ENV_FILE" ]; then
  # Migración desde la ruta antigua: la línea se copia al .env canónico y se
  # conserva en el viejo (borrarlo a mano si se quiere). Nunca se pierde.
  LEGACY_PASS="$(grep '^LAZARILLO_KS_PASS=.' "$LEGACY_ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)"
  if [ -n "$LEGACY_PASS" ]; then
    LAZARILLO_KS_PASS="$LEGACY_PASS"
    # Misma guarda que el bloque de pass nueva: si el .env no acaba en
    # salto de línea, sin ella la pass se pegaría a la última línea y
    # corrompería ese valor (auditoría 9 dic, reproducido).
    if [ -s "$ENV_FILE" ] && [ -n "$(tail -c 1 "$ENV_FILE")" ]; then echo >> "$ENV_FILE"; fi
    printf 'LAZARILLO_KS_PASS=%s\n' "$LAZARILLO_KS_PASS" >> "$ENV_FILE"
    echo "LAZARILLO_KS_PASS migrado de $LEGACY_ENV_FILE a $ENV_FILE (ruta antigua retirada, C5)."
  fi
fi
if [ -z "$LAZARILLO_KS_PASS" ]; then
  if [ -f "$KS" ]; then
    echo "$KS exists but .env has no LAZARILLO_KS_PASS. Put its password back in .env." >&2
    exit 1
  fi
  if [ "$RELEASE" = "1" ]; then
    echo "RELEASE: falta LAZARILLO_KS_PASS y no se genera una nueva." >&2
    echo "Restaura .env + keystore/lazarilloos.jks de la copia de seguridad." >&2
    exit 1
  fi
  LAZARILLO_KS_PASS="$(openssl rand -hex 16)"
  if grep -q '^LAZARILLO_KS_PASS=' "$ENV_FILE" 2>/dev/null; then
    sed -i.bak "s/^LAZARILLO_KS_PASS=.*/LAZARILLO_KS_PASS=$LAZARILLO_KS_PASS/" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
  else
    if [ -s "$ENV_FILE" ] && [ -n "$(tail -c 1 "$ENV_FILE")" ]; then echo >> "$ENV_FILE"; fi
    printf 'LAZARILLO_KS_PASS=%s\n' "$LAZARILLO_KS_PASS" >> "$ENV_FILE"
  fi
  echo "New signing password saved in .env (LAZARILLO_KS_PASS)."
fi
export LAZARILLO_KS_PASS
if [ ! -f "$KS" ]; then
  if [ "$RELEASE" = "1" ]; then
    echo "RELEASE: falta $KS y no se genera una clave nueva." >&2
    echo "Restaura el keystore de la copia de seguridad (docs/DISTRIBUCION.md)." >&2
    exit 1
  fi
  mkdir -p keystore
  chmod 700 keystore 2>/dev/null || true
  keytool -genkeypair -keystore "$KS" -alias lazarilloos -keyalg RSA -keysize 3072 -validity 10000 \
    -storepass:env LAZARILLO_KS_PASS -keypass:env LAZARILLO_KS_PASS -dname "CN=LazarilloOS" >/dev/null
  echo "New signing key: $KS (back it up, never commit it)."
fi
chmod 600 "$KS" 2>/dev/null || true
[ -f "$ENV_FILE" ] && chmod 600 "$ENV_FILE" 2>/dev/null || true

rm -rf build && mkdir -p build/gen build/classes build/dex build/res-gen
# En Windows el SDK solo trae d8.bat/apksigner.bat; en macOS/Linux, el script sin extensión.
D8="$BT/d8"; [ -x "$D8" ] || D8="$BT/d8.bat"
APKSIGNER="$BT/apksigner"; [ -x "$APKSIGNER" ] || APKSIGNER="$BT/apksigner.bat"
# Pillow puede estar en el site de usuario (pip --user de Windows), que -I
# oculta; en ese caso se ejecuta sin modo aislado tras comprobar el import.
PY_FLAGS=(-I)
if ! "$PYTHON" -I -c 'import PIL' >/dev/null 2>&1; then
  if "$PYTHON" -c 'import PIL' >/dev/null 2>&1; then
    PY_FLAGS=()
  else
    echo "ERROR: falta Pillow en $PYTHON (python3 -m pip install pillow)." >&2
    exit 1
  fi
fi
if [ ${#PY_FLAGS[@]} -gt 0 ]; then
  "$PYTHON" "${PY_FLAGS[@]}" tools/make_assets.py "$PHOTO" build/res-gen
else
  "$PYTHON" tools/make_assets.py "$PHOTO" build/res-gen
fi
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" compile --dir build/res-gen -o build/res-gen.zip
# Banco local de frases grabadas (AbueloOS 3.4, MIT; ver NOTICE): assets
# voz/ con index.json y mp3 sin comprimir (-0 mp3) para poder abrirlos con
# openFd desde VoiceBank/VoiceSpeaker. Sin el directorio, la app compila
# igual y habla solo con TTS.
mkdir -p build/voice_assets
if [ -d tools/voice_assets ]; then cp -R tools/voice_assets/. build/voice_assets/; fi
"$BT/aapt2" link -A build/voice_assets -0 mp3 -I "$JAR" --manifest AndroidManifest.xml --java build/gen \
  --min-sdk-version 28 --target-sdk-version 36 -o build/unsigned.apk build/res.zip build/res-gen.zip
javac -encoding UTF-8 -Xlint:all -Xlint:-options -Xlint:-deprecation --release 11 -classpath "$JAR" \
  -d build/classes $(find src build/gen -name '*.java')
"$D8" --release --min-api 28 --lib "$JAR" --output build/dex $(find build/classes -name '*.class')
cp build/unsigned.apk build/with-dex.apk
if command -v zip >/dev/null 2>&1; then (cd build/dex && zip -q -j ../with-dex.apk classes.dex); else (cd build/dex && jar uf ../with-dex.apk classes.dex); fi
"$BT/zipalign" -p -f 4 build/with-dex.apk build/aligned.apk
"$APKSIGNER" sign --ks "$KS" --ks-key-alias lazarilloos --ks-pass env:LAZARILLO_KS_PASS \
  --key-pass env:LAZARILLO_KS_PASS --out lazarilloos.apk build/aligned.apk
"$APKSIGNER" verify lazarilloos.apk
# Huella del firmante: publica, sin secretos. Si se declara la esperada
# (LAZARILLO_EXPECTED_SIGNER_SHA256, la de los moviles ya instalados) una
# clave distinta para el build en vez de descubrirse al instalar.
SIGNER_SHA256="$("$APKSIGNER" verify --print-certs lazarilloos.apk \
  | sed -n 's/.*certificate SHA-256 digest: *//p' | head -n 1 | tr -d ': ' | tr 'A-F' 'a-f')"
echo "Signer SHA-256: ${SIGNER_SHA256:-desconocida}"
if [ -n "${LAZARILLO_EXPECTED_SIGNER_SHA256:-}" ]; then
  EXPECTED="$(printf '%s' "$LAZARILLO_EXPECTED_SIGNER_SHA256" | tr -d ': ' | tr 'A-F' 'a-f')"
  if [ "$SIGNER_SHA256" != "$EXPECTED" ]; then
    echo "ERROR: firmante $SIGNER_SHA256 != esperado $EXPECTED. No distribuir." >&2
    exit 1
  fi
  echo "Firmante verificado contra LAZARILLO_EXPECTED_SIGNER_SHA256."
fi
echo "BUILT $(pwd)/lazarilloos.apk ($(du -h lazarilloos.apk | cut -f1))"
