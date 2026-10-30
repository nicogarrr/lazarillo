#!/usr/bin/env bash
# Pruebas del contrato unico de datos UWB+CSI. Sin hardware ni MQTT real:
# el mensaje UWB sale del sketch real compilado contra mocks, el CSI y la
# alerta de fusion se fijan con ejemplos dorados hasta que la integracion
# publique observaciones reales.
#   bash contracts/tests/run_contract_tests.sh
# Requisitos: g++, python3 con jsonschema (pip install jsonschema==4.26.0),
# y ArduinoJson 6.21.5 via ARDUINOJSON_SRC (como el banco host).
set -euo pipefail
cd "$(dirname "$0")"
REPO=$(cd ../..; pwd)
HOST_TESTS="$REPO/Indoor-UWB/tests/host"
TAG_SKETCH="${TAG_SKETCH:-$REPO/Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino}"

JSON_INC="${ARDUINOJSON_SRC:-$HOME/Arduino/libraries/ArduinoJson/src}"
if [ ! -f "$JSON_INC/ArduinoJson.h" ]; then
  echo "FAIL: ArduinoJson no encontrado en $JSON_INC"
  echo "      git clone --depth 1 --branch v6.21.5 https://github.com/bblanchon/ArduinoJson.git /tmp/lazarillo-arduinojson"
  echo "      export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src"
  exit 1
fi

BUILDDIR=$(mktemp -d "${TMPDIR:-/tmp}/lazarillo_contract.XXXXXX")
trap 'rm -rf "$BUILDDIR"' EXIT
mkdir -p "$BUILDDIR/out"

echo "== build: emisor con el sketch real del tag =="
g++ -std=c++17 -Wall -Wextra -pthread \
    -I "$HOST_TESTS/mock" -I "$JSON_INC" \
    -DSKETCH_FILE="$TAG_SKETCH" \
    emit_uwb_messages.cpp -o "$BUILDDIR/emit_uwb_messages"

echo "== emision: bytes reales del firmware (host, sin hardware) =="
"$BUILDDIR/emit_uwb_messages" "$BUILDDIR/out"

echo "== validacion contra los schemas del contrato =="
python3 validate_contract.py "$BUILDDIR/out"
