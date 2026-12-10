#!/usr/bin/env bash
# Compila sin Gradle los dos APK Android de LazarilloOS y valida el toolchain.
#
# Uso:
#   bash scripts/android_build.sh          # valida y compila ambos APK
#   bash scripts/android_build.sh --check  # solo valida el toolchain
#
# Requisitos:
#   - JDK 17 o superior (la CI usa Temurin 17), en JAVA_HOME o en PATH.
#   - Android SDK en ANDROID_SDK_ROOT (o ANDROID_HOME) con
#     build-tools/35.0.0 y platforms/android-36.
#   - Python 3 con Pillow; define PYTHON3 para elegir el interprete.
#
# Salidas:
#   apps/lazarilloos/lazarilloos.apk
#   apps/familia-android/familia.apk
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

CHECK=0
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=1 ;;
    -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) printf 'ERROR: argumento desconocido: %s\n' "$arg" >&2; exit 2 ;;
  esac
done

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

# --- JDK 17+ ---------------------------------------------------------------
if [ -n "${JAVA_HOME:-}" ]; then
  JAVAC="$JAVA_HOME/bin/javac"
  [ -x "$JAVAC" ] || JAVAC="$JAVA_HOME/bin/javac.exe"
  [ -x "$JAVAC" ] || fail "JAVA_HOME=$JAVA_HOME no contiene bin/javac (JDK, no JRE)."
else
  JAVAC="$(command -v javac || true)"
  [ -n "$JAVAC" ] || fail "No hay JAVA_HOME ni 'javac' en PATH. Instala JDK 17 (Temurin) y define JAVA_HOME."
  JAVA_HOME="$("$JAVAC" -XshowSettings:properties -version 2>&1 \
    | sed -n 's/^[[:space:]]*java.home = //p' | head -n 1)"
  [ -n "$JAVA_HOME" ] || fail "No pude deducir JAVA_HOME desde $JAVAC; define JAVA_HOME a mano."
fi
export JAVA_HOME

JAVA_VER="$("$JAVAC" -version 2>&1 | sed -n '1s/.*javac //p')"
[ -n "$JAVA_VER" ] || fail "No pude leer la version de $JAVAC."
JAVA_MAJOR="${JAVA_VER%%.*}"
if [ "$JAVA_MAJOR" = "1" ]; then
  JAVA_MAJOR="$(printf '%s' "$JAVA_VER" | cut -d. -f2)"
fi
case "$JAVA_MAJOR" in
  ''|*[!0-9]*) fail "Version de Java no reconocida: $JAVA_VER" ;;
esac
[ "$JAVA_MAJOR" -ge 17 ] || fail "JDK $JAVA_VER demasiado antiguo: se exige JDK 17+ (CI usa Temurin 17)."

# PATH para build.sh (keytool/javac); en Git Bash se usa la ruta POSIX.
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) JAVA_BIN="$(cygpath -u "$JAVA_HOME")/bin" ;;
  *) JAVA_BIN="$JAVA_HOME/bin" ;;
esac
export PATH="$JAVA_BIN:$PATH"

# --- Android SDK -----------------------------------------------------------
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
if [ -z "$SDK" ]; then
  for cand in \
    "$HOME/Library/Android/sdk" \
    "$HOME/Android/Sdk" \
    "/opt/homebrew/share/android-commandlinetools" \
    "/usr/local/share/android-commandlinetools"; do
    if [ -d "$cand" ]; then SDK="$cand"; break; fi
  done
fi
[ -n "$SDK" ] || fail "Android SDK no encontrado. Define ANDROID_SDK_ROOT (p. ej. export ANDROID_SDK_ROOT=\"\$HOME/Android/Sdk\")."
export ANDROID_SDK_ROOT="$SDK"

BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-36/android.jar"
[ -d "$BT" ] || fail "Falta $BT (Android SDK build-tools 35.0.0). Instalalo con sdkmanager \"build-tools;35.0.0\"."
[ -f "$JAR" ] || fail "Falta $JAR (Android SDK platforms;android-36). Instalalo con sdkmanager \"platforms;android-36\"."

find_tool() {
  for cand in "$BT/$1" "$BT/$1.exe" "$BT/$1.bat"; do
    if [ -f "$cand" ]; then printf '%s' "$cand"; return 0; fi
  done
  return 1
}
AAPT2="$(find_tool aapt2)" || fail "Falta aapt2 en $BT."
ZIPALIGN="$(find_tool zipalign)" || fail "Falta zipalign en $BT."
D8="$(find_tool d8)" || fail "Falta d8/d8.bat en $BT."
APKSIGNER="$(find_tool apksigner)" || fail "Falta apksigner en $BT."

# --- Python + Pillow -------------------------------------------------------
if [ -z "${PYTHON3:-}" ]; then
  if command -v python3 >/dev/null 2>&1; then PYTHON3=python3
  elif command -v python >/dev/null 2>&1; then PYTHON3=python
  else fail "Falta Python 3 (con Pillow)."
  fi
fi
command -v "$PYTHON3" >/dev/null 2>&1 || fail "PYTHON3=$PYTHON3 no es ejecutable."
if ! "$PYTHON3" -I -c 'import PIL' >/dev/null 2>&1 \
   && ! "$PYTHON3" -c 'import PIL' >/dev/null 2>&1; then
  fail "Falta Pillow para $PYTHON3. Instala con: $PYTHON3 -m pip install pillow"
fi
export PYTHON3

printf 'Java:   %s (%s)\n' "$JAVA_VER" "$JAVA_HOME"
printf 'SDK:    %s\n' "$SDK"
printf 'Tools:  %s\n' "$(basename "$AAPT2") / $(basename "$D8") / $(basename "$APKSIGNER")"
printf 'Python: %s\n' "$("$PYTHON3" --version 2>&1)"

if [ "$CHECK" = "1" ]; then
  printf 'Toolchain OK (--check: no se compilo ningun APK).\n'
  exit 0
fi

# --- Compilar --------------------------------------------------------------
printf '\n== LazarilloOS (apps/lazarilloos)\n'
bash "$ROOT/apps/lazarilloos/build.sh"

printf '\n== LazarilloOS Familia (apps/familia-android)\n'
bash "$ROOT/apps/familia-android/build.sh"

printf '\n== Verificacion\n'
for rel in apps/lazarilloos/lazarilloos.apk apps/familia-android/familia.apk; do
  apk="$ROOT/$rel"
  [ -s "$apk" ] || fail "No se genero $rel"
  "$APKSIGNER" verify "$apk" >/dev/null || fail "Firma invalida en $rel"
  printf 'OK  %s (%s)\n' "$rel" "$(du -h "$apk" | cut -f1)"
done
