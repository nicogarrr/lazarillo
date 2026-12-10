#!/usr/bin/env bash
# compile_esp32.sh - compila de verdad el firmware (tag y ancla) para ESP32
# con arduino-cli: cierra el hueco "host con mocks" vs "toolchain real".
# Esto prueba que COMPILA y ENLAZA (tamano flash/RAM). NO prueba nada de
# comportamiento en placa: no hay hardware real.
#
# Requisitos (todo gratis): arduino-cli en el PATH (o ARDUINO_CLI=ruta), acceso
# a internet la primera vez (core esp32 y librerias), pyserial (post-enlace de
# esptool).
#   ESP32_CORE   version del core (por defecto 2.0.17, la del 2.x estable)
#   EXTRA_CXXFLAGS  flags extra de C++ (p.ej. -DUWB_DIAG_RAW para el diagnostico opt-in; por defecto vacio)
#   FQBN         por defecto esp32:esp32:esp32wrover (README: ESP32 WROVER + PSRAM)
set -euo pipefail
cd "$(dirname "$0")/../.."          # Indoor-UWB/
ROOT=$(pwd)
CLI="${ARDUINO_CLI:-arduino-cli}"
ESP32_CORE="${ESP32_CORE:-2.0.17}"
FQBN="${FQBN:-esp32:esp32:esp32wrover}"
command -v "$CLI" >/dev/null || { echo "ERROR: arduino-cli no encontrado (ARDUINO_CLI=ruta)"; exit 1; }
python3 -c "import serial" 2>/dev/null || { echo "ERROR: falta pyserial (python3 -m pip install pyserial)"; exit 1; }

"$CLI" config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json >/dev/null 2>&1 || true
"$CLI" core update-index >/dev/null
"$CLI" core list | grep -q "esp32:esp32 *$ESP32_CORE" || "$CLI" core install "esp32:esp32@$ESP32_CORE"
# Versiones fijas. OJO: la libreria "ESPAsyncWebServer" del indice (3.1.0) NO
# vale: el sketch usa req->send(code,type,const uint8_t*,len), que solo existe
# en "ESP Async WebServer" (ESP32Async) reciente.
# lib update-index defensivo: con un indice de librerias parcial (p.ej. cache
# de actions/cache restaurado a medias) `lib install` falla con "not found"
# (reproducido 2026-10-31); con indice fresco no cambia nada.
"$CLI" lib update-index >/dev/null
"$CLI" lib install "ArduinoJson@6.21.5" "PubSubClient@2.8.0" "Async TCP@3.5.0" "ESP Async WebServer@3.12.1" >/dev/null

B=$(mktemp -d); trap 'rm -rf "$B"' EXIT
mkdir -p "$B/uwb_tag" "$B/anchor"
cp firmware/tag/uwb_tag/uwb_tag.ino firmware/tag/uwb_tag/secrets.example.h firmware/tag/uwb_tag/sketch_fwd.h "$B/uwb_tag/"
cp firmware/tag/uwb_tag/secrets.example.h "$B/uwb_tag/secrets.h"   # valores de mentira
cp firmware/anchors/anchor/anchor.ino "$B/anchor/"
# arduino-cli no resuelve <ArduinoJson.h> en esta combinacion de libs (verificado
# 2026-10-30 con cli 1.5.2): se pasa el include explicito.
JSON_SRC="$("$CLI" config get directories.user)/libraries/ArduinoJson/src"
[ -f "$JSON_SRC/ArduinoJson.h" ] || { echo "ERROR: ArduinoJson no esta en $JSON_SRC"; exit 1; }
for sk in uwb_tag anchor; do
  echo "===== compilando $sk para $FQBN (core $ESP32_CORE) ====="
  rc=0
  OUT=$("$CLI" compile --fqbn "$FQBN" --library "$ROOT/DW3000" \
    --build-property "compiler.cpp.extra_flags=-I$JSON_SRC ${EXTRA_CXXFLAGS:-}" "$B/$sk" 2>&1) || rc=$?
  echo "$OUT" | grep -E "Sketch uses|Global variables|error|warning: " || true
  [ "$rc" -eq 0 ] || { echo "FAIL: $sk no compila (rc=$rc)"; exit 1; }
  echo "PASS: $sk compila y enlaza"
done
