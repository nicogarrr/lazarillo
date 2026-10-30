#!/usr/bin/env bash
# Host tests for the UWB firmware. Needs only g++ (no Arduino, no hardware).
# Usage: ./run_tests.sh            -> test the sketches as they are in the repo
#        SKETCH=<path-to-anchor.ino> ./run_tests.sh   -> test another anchor copy
set -euo pipefail
cd "$(dirname "$0")"
HOST=$(cd ../..; pwd)
ANCHOR_SKETCH="${SKETCH:-$HOST/firmware/anchors/anchor/anchor.ino}"
TAG_SKETCH="$HOST/firmware/tag/uwb_tag/uwb_tag.ino"

awk '/BEGIN HOST-TESTABLE/,/END HOST-TESTABLE/' "$TAG_SKETCH" > tag_helpers.inc
[ -s tag_helpers.inc ] || { echo "no HOST-TESTABLE blocks found in $TAG_SKETCH"; exit 1; }

g++ -std=c++17 -Wall -Wextra -I mock -DSKETCH_FILE="$ANCHOR_SKETCH" test_anchor.cpp -o /tmp/test_anchor
g++ -std=c++17 -Wall -Wextra -I mock test_tag.cpp -o /tmp/test_tag
g++ -std=c++17 -Wall -Wextra test_rtinfo.cpp -o /tmp/test_rtinfo
g++ -std=c++17 -Wall -Wextra test_lib_constants.cpp -o /tmp/test_lib_constants
# Full-sketch harness: the WHOLE uwb_tag.ino (tasks included) against mocks.
# ArduinoJson: ARDUINOJSON_SRC (CI) o el sketchbook estandar de Arduino.
JSON_INC="${ARDUINOJSON_SRC:-$HOME/Arduino/libraries/ArduinoJson/src}"
if [ ! -f "$JSON_INC/ArduinoJson.h" ]; then
  echo "AVISO: ArduinoJson no encontrado en $JSON_INC"
  echo "       (exporta ARDUINOJSON_SRC=<ruta>/src); se omiten 'tag full sketch' y 'json sizes'"
fi
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
  g++ -std=c++17 -Wall -Wextra -pthread -I mock -I "$JSON_INC" -DSKETCH_FILE="$TAG_SKETCH" test_tag_full.cpp -o /tmp/test_tag_full
  RUN_TAG_FULL=1
fi
# Core completo extraido para el A/B del floor fix (lote 35) y test_webui (lote 37)
python3 extract_core.py "$TAG_SKETCH" tag_core.cpp
g++ -std=c++17 -Wall -Wextra -I mock test_floorfix.cpp -o /tmp/test_floorfix
# JSON budget check with the on-device ArduinoJson version (if available locally)
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
    g++ -std=c++17 -Wall -Wextra -I "$JSON_INC" test_json_sizes.cpp -o /tmp/test_json_sizes
    RUN_JSON=1
fi

echo "===== anchor ($ANCHOR_SKETCH) ====="; /tmp/test_anchor
echo "===== tag helpers ====="; /tmp/test_tag
echo "===== rtinfo formula (lib DW3000, APS013) ====="; /tmp/test_rtinfo
echo "===== lib constants vs driver oficial Qorvo ====="; /tmp/test_lib_constants
if [ "${RUN_TAG_FULL:-0}" = 1 ]; then echo "===== tag full sketch ====="; stdbuf -oL /tmp/test_tag_full | grep -E 'PASS|FAIL' || true; [ "${PIPESTATUS[0]}" -eq 0 ]; fi
if [ "${RUN_JSON:-0}" = 1 ]; then echo "===== json sizes ====="; /tmp/test_json_sizes; fi
echo "===== floor fix A/B ====="
FF_OUT=$(/tmp/test_floorfix); echo "$FF_OUT"
A_RMSE=$(echo "$FF_OUT" | awk '/^A fuerza/ {print $6}')
C_RMSE=$(echo "$FF_OUT" | awk '/^C rechaza/ {print $7}')
[ -n "$A_RMSE" ] && [ -n "$C_RMSE" ] || { echo "FAIL floorfix: salida inesperada"; exit 1; }
awk "BEGIN{exit !($C_RMSE < $A_RMSE)}" || { echo "FAIL floorfix: la politica C (rechazar z OOB) no mejora a A"; exit 1; }
echo "PASS floorfix: C (RMSE $C_RMSE) mejora a A (RMSE $A_RMSE)"
echo "===== webui ====="; python3 webui/test_webui.py "$TAG_SKETCH"
