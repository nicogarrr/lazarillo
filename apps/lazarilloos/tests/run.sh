#!/usr/bin/env bash
# Host-side tests for LazarilloOS Android app: JUnit + Robolectric (binary resources, native graphics).
# No emulator, no device. Usage: ./run.sh [fully.qualified.TestClass ...]
# Without arguments runs every *Test class found in tests/src.
set -euo pipefail
cd "$(dirname "$0")"

SDK="${ANDROID_SDK_ROOT:?set ANDROID_SDK_ROOT}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-36/android.jar"
TESTLIB="${TESTLIB:-$HOME/testlib}"
PYTHON3="${PYTHON3:-python3}"
SEP=':'
WIN=0
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) SEP=';'; WIN=1 ;;
esac
jp() { if [ "$WIN" = "1" ]; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
OUT=build-tests
APP_SRC=../src
GEN="$OUT/gen"
CLASSES="$OUT/classes"
RES_APK="$OUT/resources.apk"

mkdir -p "$GEN" "$CLASSES" "$OUT/res" out

# 1. Compile + link resources (same flags as ../build.sh) so Robolectric gets a binary resources.arsc.
"$BT/aapt2" compile --dir ../res -o "$OUT/res.zip"
if [ -d ../build/res-gen ] && [ -n "$(ls -A ../build/res-gen 2>/dev/null)" ]; then
  "$BT/aapt2" compile --dir ../build/res-gen -o "$OUT/res-gen.zip"
else
  # Sin build previo (checkout limpio): genera los assets como build.sh, con
  # foto de familia placeholder si no hay (assets/ está en .gitignore).
  mkdir -p "$OUT/res-gen"
  PHOTO="../assets/foto_familia.jpg"
  if [ ! -f "$PHOTO" ]; then
    PHOTO="$OUT/foto_familia_placeholder.jpg"
    "$PYTHON3" -c '
from PIL import Image
import sys
Image.new("RGB", (1080, 720), (15, 23, 42)).save(sys.argv[1], "JPEG", quality=90)
' "$PHOTO"
  fi
  PY_FLAGS=(-I)
  if ! "$PYTHON3" -I -c 'import PIL' >/dev/null 2>&1; then
    if "$PYTHON3" -c 'import PIL' >/dev/null 2>&1; then
      PY_FLAGS=()
    else
      echo "ERROR: falta Pillow en $PYTHON3 (python3 -m pip install pillow)." >&2
      exit 1
    fi
  fi
  if [ ${#PY_FLAGS[@]} -gt 0 ]; then
    "$PYTHON3" "${PY_FLAGS[@]}" ../tools/make_assets.py "$PHOTO" "$OUT/res-gen"
  else
    "$PYTHON3" ../tools/make_assets.py "$PHOTO" "$OUT/res-gen"
  fi
  "$BT/aapt2" compile --dir "$OUT/res-gen" -o "$OUT/res-gen.zip"
fi
# Mismo banco de voces locales que build.sh (assets voz/, mp3 sin comprimir).
mkdir -p "$OUT/voice_assets"
if [ -d ../tools/voice_assets ]; then cp -R ../tools/voice_assets/. "$OUT/voice_assets/"; fi
"$BT/aapt2" link -A "$OUT/voice_assets" -0 mp3 -I "$JAR" --manifest ../AndroidManifest.xml --java "$GEN" \
  --min-sdk-version 28 --target-sdk-version 36 -o "$RES_APK" "$OUT/res.zip" "$OUT/res-gen.zip"

# 2. Compile app sources + tests.
if ! compgen -G "$TESTLIB/*.jar" >/dev/null; then
  echo "ERROR: no hay jars en $TESTLIB; ejecuta scripts/fetch_android_testlib.sh" >&2
  exit 1
fi
CP="$(jp "$JAR")"
for jar in "$TESTLIB"/*.jar; do
  CP="$CP$SEP$(jp "$jar")"
done
CP="$CP$SEP"
find "$APP_SRC" "$GEN" src -name '*.java' > "$OUT/sources.txt"
javac -encoding UTF-8 -Xlint:-options -Xlint:-deprecation --release 11 -classpath "$CP" \
  -d "$CLASSES" @"$OUT/sources.txt"

# 3. Discover test classes if none given.
if [ $# -gt 0 ]; then
  TESTS="$*"
else
  TESTS=$(cd src && find . -name '*Test.java' | sed 's|^\./||; s|\.java$||; s|/|.|g' | sort)
fi
echo "Running: $TESTS"

# 4. Run. Robolectric's binary resource mode reads /com/android/tools/test_config.properties
# from the classpath (the Bazel-style Build System API) to find the manifest and resources.apk.
TCFG="$OUT/testconfig/com/android/tools"
mkdir -p "$TCFG"
cat > "$TCFG/test_config.properties" <<EOF
android_merged_manifest=$(jp "$(cd .. && pwd)/AndroidManifest.xml")
android_resource_apk=$(jp "$(pwd)/$RES_APK")
android_custom_package=org.lazarillo.os
EOF
# Robolectric descarga android-all por si mismo; el directorio offline solo se
# usa si ya contiene jars (en CI el cache puede estar vacio en la primera run).
ROBO_OPTS=()
if [ -n "${ROBOLECTRIC_CACHE:-}" ]; then
  mkdir -p "$ROBOLECTRIC_CACHE"
  if compgen -G "$ROBOLECTRIC_CACHE/android-all*.jar" >/dev/null; then
    ROBO_OPTS+=("-Drobolectric.dependency.dir=$(jp "$ROBOLECTRIC_CACHE")")
  fi
fi
if [ ${#ROBO_OPTS[@]} -gt 0 ]; then
  java -Dfile.encoding=UTF-8 "${ROBO_OPTS[@]}" \
    -classpath "$(jp "$CLASSES")$SEP$(jp "$OUT/testconfig")$SEP$CP" \
    org.junit.runner.JUnitCore $TESTS
else
  java -Dfile.encoding=UTF-8 \
    -classpath "$(jp "$CLASSES")$SEP$(jp "$OUT/testconfig")$SEP$CP" \
    org.junit.runner.JUnitCore $TESTS
fi
