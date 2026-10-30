#!/usr/bin/env bash
# setup_esp32_toolchain.sh - instala desde cero, aislado y con versiones fijas,
# lo necesario para compilar el firmware para ESP32 (sin hardware, sin
# credenciales) y luego ejecuta compile_esp32.sh.
#
#   bash setup_esp32_toolchain.sh            # instala + compila tag y ancla
#   SETUP_ONLY=1 bash setup_esp32_toolchain.sh   # solo instala
#
# Versiones fijas:
#   arduino-cli v1.5.2-rc.1  (la v1.5.2 final no existe a 2026-10-30), descarga
#                            de release versionada con sha256 comprobado
#   core esp32:esp32 2.0.17 ; ArduinoJson 6.21.5 ; PubSubClient 2.8.0 ;
#   Async TCP 3.5.0 ; ESP Async WebServer 3.12.1 ; pyserial (pip)
# Todo queda bajo $TOOLCHAIN_DIR (por defecto $HOME/.lazarillo-esp32), no toca
# ~/.arduino15 ni ~/Arduino. Necesita: bash, curl, tar, sha256sum, python3+pip,
# internet. Solo Linux x86_64.
set -euo pipefail
CLI_VERSION="1.5.2-rc.1"
CLI_SHA256="396b4dd7d405ce116b7c95c0941784b005d989c52adfde51d983f66c4b0f9531"
TOOLCHAIN_DIR="${TOOLCHAIN_DIR:-$HOME/.lazarillo-esp32}"
HERE="$(cd "$(dirname "$0")" && pwd)"
[ "$(uname -s)-$(uname -m)" = "Linux-x86_64" ] || { echo "ERROR: solo Linux x86_64 (este script descarga el binario Linux_64bit)"; exit 1; }
for c in curl tar sha256sum python3; do command -v $c >/dev/null || { echo "ERROR: falta $c"; exit 1; }; done

mkdir -p "$TOOLCHAIN_DIR/bin" "$TOOLCHAIN_DIR/data" "$TOOLCHAIN_DIR/user" "$TOOLCHAIN_DIR/dl"
if [ ! -x "$TOOLCHAIN_DIR/bin/arduino-cli" ] || ! "$TOOLCHAIN_DIR/bin/arduino-cli" version 2>/dev/null | grep -q "$CLI_VERSION"; then
  T="$TOOLCHAIN_DIR/dl/arduino-cli_${CLI_VERSION}_Linux_64bit.tar.gz"
  curl -fsSL -o "$T" "https://github.com/arduino/arduino-cli/releases/download/v${CLI_VERSION}/arduino-cli_${CLI_VERSION}_Linux_64bit.tar.gz"
  echo "$CLI_SHA256  $T" | sha256sum -c - || { echo "ERROR: sha256 de arduino-cli no coincide"; rm -f "$T"; exit 1; }
  tar -xzf "$T" -C "$TOOLCHAIN_DIR/bin" arduino-cli
fi
export ARDUINO_DIRECTORIES_DATA="$TOOLCHAIN_DIR/data"
export ARDUINO_DIRECTORIES_USER="$TOOLCHAIN_DIR/user"
export ARDUINO_DIRECTORIES_DOWNLOADS="$TOOLCHAIN_DIR/dl"
export ARDUINO_CLI="$TOOLCHAIN_DIR/bin/arduino-cli"
export ESP32_CORE="${ESP32_CORE:-2.0.17}"

# pyserial lo necesita el esptool del core (usa el python3 del PATH). Dentro de
# un venv, `pip install --user` falla ("User site-packages are not visible").
if ! python3 -c "import serial" 2>/dev/null; then
  if python3 -c "import sys; sys.exit(0 if sys.prefix != sys.base_prefix else 1)"; then
    python3 -m pip install pyserial
  else
    python3 -m pip install --user pyserial
  fi
fi
"$ARDUINO_CLI" version
[ -z "${SETUP_ONLY:-}" ] || { "$ARDUINO_CLI" config dump >/dev/null; echo "Toolchain lista en $TOOLCHAIN_DIR (ejecuta compile_esp32.sh con las mismas variables)"; }
[ -n "${SETUP_ONLY:-}" ] || bash "$HERE/compile_esp32.sh"
