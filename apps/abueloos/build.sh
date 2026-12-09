#!/usr/bin/env bash
# Build abueloos.apk (AbueloOS) without Gradle in ~1.5 seconds.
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
ENV_FILE="../.env"
KS="keystore/abueloos.jks"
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

# Signing key: your own, created on the first build. Its password lives in ../.env
# (ABUELOOS_KS_PASS, git-ignored). Keep both: updates must be signed with the same key.
ABUELOOS_KS_PASS="${ABUELOOS_KS_PASS:-$(grep '^ABUELOOS_KS_PASS=.' "$ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)}"
if [ -z "$ABUELOOS_KS_PASS" ]; then
  if [ -f "$KS" ]; then
    echo "android/$KS exists but .env has no ABUELOOS_KS_PASS. Put its password back in .env." >&2
    exit 1
  fi
  ABUELOOS_KS_PASS="$(openssl rand -hex 16)"
  if grep -q '^ABUELOOS_KS_PASS=' "$ENV_FILE" 2>/dev/null; then
    sed -i.bak "s/^ABUELOOS_KS_PASS=.*/ABUELOOS_KS_PASS=$ABUELOOS_KS_PASS/" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
  else
    if [ -s "$ENV_FILE" ] && [ -n "$(tail -c 1 "$ENV_FILE")" ]; then echo >> "$ENV_FILE"; fi
    printf 'ABUELOOS_KS_PASS=%s\n' "$ABUELOOS_KS_PASS" >> "$ENV_FILE"
  fi
  echo "New signing password saved in .env (ABUELOOS_KS_PASS)."
fi
export ABUELOOS_KS_PASS
if [ ! -f "$KS" ]; then
  mkdir -p keystore
  keytool -genkeypair -keystore "$KS" -alias abueloos -keyalg RSA -keysize 3072 -validity 10000 \
    -storepass:env ABUELOOS_KS_PASS -keypass:env ABUELOOS_KS_PASS -dname "CN=AbueloOS" >/dev/null
  echo "New signing key: android/$KS (back it up, never commit it)."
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
"$BT/apksigner" sign --ks "$KS" --ks-key-alias abueloos --ks-pass env:ABUELOOS_KS_PASS \
  --key-pass env:ABUELOOS_KS_PASS --out abueloos.apk build/aligned.apk
"$BT/apksigner" verify abueloos.apk && echo "BUILT $(pwd)/abueloos.apk ($(du -h abueloos.apk | cut -f1))"
