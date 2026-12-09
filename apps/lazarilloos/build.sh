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

[ -f "$JAR" ] || { echo "missing $JAR"; exit 1; }

if [ ! -f "$PHOTO" ]; then
  mkdir -p ../assets
  python3 -c '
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
  mkdir -p keystore
  keytool -genkeypair -keystore "$KS" -alias lazarilloos -keyalg RSA -keysize 3072 -validity 10000 \
    -storepass:env LAZARILLO_KS_PASS -keypass:env LAZARILLO_KS_PASS -dname "CN=LazarilloOS" >/dev/null
  echo "New signing key: $KS (back it up, never commit it)."
fi

rm -rf build && mkdir -p build/gen build/classes build/dex build/res-gen
python3 -I tools/make_assets.py "$PHOTO" build/res-gen
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" compile --dir build/res-gen -o build/res-gen.zip
"$BT/aapt2" link -I "$JAR" --manifest AndroidManifest.xml --java build/gen \
  --min-sdk-version 28 --target-sdk-version 36 -o build/unsigned.apk build/res.zip build/res-gen.zip
javac -Xlint:all -Xlint:-options -Xlint:-deprecation --release 11 -classpath "$JAR" \
  -d build/classes $(find src build/gen -name '*.java')
"$BT/d8" --release --min-api 28 --lib "$JAR" --output build/dex $(find build/classes -name '*.class')
cp build/unsigned.apk build/with-dex.apk
(cd build/dex && zip -q -j ../with-dex.apk classes.dex)
"$BT/zipalign" -p -f 4 build/with-dex.apk build/aligned.apk
"$BT/apksigner" sign --ks "$KS" --ks-key-alias lazarilloos --ks-pass env:LAZARILLO_KS_PASS \
  --key-pass env:LAZARILLO_KS_PASS --out lazarilloos.apk build/aligned.apk
"$BT/apksigner" verify lazarilloos.apk && echo "BUILT $(pwd)/lazarilloos.apk ($(du -h lazarilloos.apk | cut -f1))"
