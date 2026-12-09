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
    python3 -c '
from PIL import Image
import sys
Image.new("RGB", (1080, 720), (15, 23, 42)).save(sys.argv[1], "JPEG", quality=90)
' "$PHOTO"
  fi
  python3 -I ../tools/make_assets.py "$PHOTO" "$OUT/res-gen"
  "$BT/aapt2" compile --dir "$OUT/res-gen" -o "$OUT/res-gen.zip"
fi
"$BT/aapt2" link -I "$JAR" --manifest ../AndroidManifest.xml --java "$GEN" \
  --min-sdk-version 28 --target-sdk-version 36 -o "$RES_APK" "$OUT/res.zip" "$OUT/res-gen.zip"

# 2. Compile app sources + tests.
CP="$JAR:$(ls "$TESTLIB"/*.jar | tr '\n' ':')"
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
android_merged_manifest=$(cd .. && pwd)/AndroidManifest.xml
android_resource_apk=$(pwd)/$RES_APK
android_custom_package=org.lazarillo.os
EOF
java -Dfile.encoding=UTF-8 \
  -Drobolectric.dependency.dir="${ROBOLECTRIC_CACHE:-$HOME/.robolectric-cache}" \
  -classpath "$CLASSES:$OUT/testconfig:$CP" \
  org.junit.runner.JUnitCore $TESTS
