#!/usr/bin/env bash
# Build familia.apk (LazarilloOS Familia for Android) without Gradle in a couple of seconds.
# Plain Java + Android framework. minSdkVersion 26 (Android 8) up to targetSdkVersion 36 (Android 16).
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
KS="keystore/familia.jks"
PASS_FILE="keystore/familia.pass"
OUT="familia.apk"
# Release fail-closed (docs/DISTRIBUCION.md): con FAMILIA_RELEASE=1 nunca
# se genera clave ni contrasena nuevas; sin la clave de siempre, parar.
RELEASE=0
case "${FAMILIA_RELEASE:-0}" in 1|true|TRUE|yes|YES) RELEASE=1 ;; esac

[ -f "$JAR" ] || { echo "missing $JAR" >&2; exit 1; }
[ -x "$BT/aapt2" ] || { echo "missing $BT (build-tools 35.0.0)" >&2; exit 1; }

# Signing key: this app's own, created on the first build. Its password lives next to it in
# keystore/familia.pass (the keystore/ folder is git-ignored). Keep both: every update must be
# signed with the same key or Android refuses to install it over the old one.
# FAMILIA_KS_PASS in the environment overrides the file.
if [ -z "${FAMILIA_KS_PASS:-}" ]; then
  if [ -f "$PASS_FILE" ]; then
    FAMILIA_KS_PASS="$(head -n 1 "$PASS_FILE" | tr -d '\r\n')"
  fi
fi
if [ -z "${FAMILIA_KS_PASS:-}" ]; then
  if [ -f "$KS" ]; then
    echo "familia-android/$KS exists but its password is missing." >&2
    echo "Put it back in familia-android/$PASS_FILE (one line) or export FAMILIA_KS_PASS." >&2
    echo "Do not delete the keystore: phones with this app only accept updates signed with it." >&2
    exit 1
  fi
  if [ "$RELEASE" = "1" ]; then
    echo "RELEASE: falta la contrasena de firma y no se genera una nueva." >&2
    echo "Restaura keystore/familia.jks + familia.pass de la copia." >&2
    exit 1
  fi
  mkdir -p keystore
  chmod 700 keystore
  FAMILIA_KS_PASS="$(openssl rand -hex 16)"
  (umask 077 && printf '%s\n' "$FAMILIA_KS_PASS" > "$PASS_FILE")
  chmod 600 "$PASS_FILE"
  echo "New signing password saved in familia-android/$PASS_FILE (git-ignored, back it up)."
fi
export FAMILIA_KS_PASS
if [ ! -f "$KS" ]; then
  if [ "$RELEASE" = "1" ]; then
    echo "RELEASE: falta $KS y no se genera una clave nueva." >&2
    exit 1
  fi
  mkdir -p keystore
  keytool -genkeypair -keystore "$KS" -alias familia -keyalg RSA -keysize 3072 -validity 10000 \
    -storepass:env FAMILIA_KS_PASS -keypass:env FAMILIA_KS_PASS -dname "CN=LazarilloOS Familia" >/dev/null
  chmod 600 "$KS"
  echo "New signing key: familia-android/$KS (back it up, never commit it)."
fi

rm -rf build && mkdir -p build/gen build/classes build/dex
# En Windows el SDK solo trae d8.bat/apksigner.bat; en macOS/Linux, el script sin extensión.
D8="$BT/d8"; [ -x "$D8" ] || D8="$BT/d8.bat"
APKSIGNER="$BT/apksigner"; [ -x "$APKSIGNER" ] || APKSIGNER="$BT/apksigner.bat"
"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link -I "$JAR" --manifest AndroidManifest.xml --java build/gen \
  --min-sdk-version 26 --target-sdk-version 36 -o build/unsigned.apk build/res.zip
javac -encoding UTF-8 -Xlint:all -Xlint:-options -Xlint:-deprecation --release 11 -classpath "$JAR" \
  -d build/classes $(find src build/gen -name '*.java')
"$D8" --release --min-api 26 --lib "$JAR" --output build/dex $(find build/classes -name '*.class')
cp build/unsigned.apk build/with-dex.apk
if command -v zip >/dev/null 2>&1; then (cd build/dex && zip -q -j ../with-dex.apk classes.dex); else (cd build/dex && jar uf ../with-dex.apk classes.dex); fi
"$BT/zipalign" -p -f 4 build/with-dex.apk build/aligned.apk
"$APKSIGNER" sign --ks "$KS" --ks-key-alias familia --ks-pass env:FAMILIA_KS_PASS \
  --key-pass env:FAMILIA_KS_PASS --out "$OUT" build/aligned.apk
"$APKSIGNER" verify "$OUT"
SIGNER_SHA256="$("$APKSIGNER" verify --print-certs "$OUT" \
  | sed -n 's/.*certificate SHA-256 digest: *//p' | head -n 1 | tr -d ': ' | tr 'A-F' 'a-f')"
echo "Signer SHA-256: ${SIGNER_SHA256:-desconocida}"
if [ -n "${FAMILIA_EXPECTED_SIGNER_SHA256:-}" ]; then
  EXPECTED="$(printf '%s' "$FAMILIA_EXPECTED_SIGNER_SHA256" | tr -d ': ' | tr 'A-F' 'a-f')"
  if [ "$SIGNER_SHA256" != "$EXPECTED" ]; then
    echo "ERROR: firmante $SIGNER_SHA256 != esperado $EXPECTED. No distribuir." >&2
    exit 1
  fi
  echo "Firmante verificado contra FAMILIA_EXPECTED_SIGNER_SHA256."
fi
echo "BUILT $(pwd)/$OUT ($(du -h "$OUT" | cut -f1))"
