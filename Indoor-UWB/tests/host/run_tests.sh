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
awk '/static bool deltaTs40/,/^}/' "$ANCHOR_SKETCH" > deltats40.inc
LIBCPP="$HOST/DW3000/src/DW3000.cpp"
awk '/^int DW3000Class::ds_processRTInfo\(/,/^}/' "$LIBCPP" | sed 's/^int DW3000Class::ds_processRTInfo(/static int ds_real(/' > ds_real.inc
[ -s ds_real.inc ] || { echo "ds_processRTInfo not found in lib"; exit 1; }
g++ -std=c++17 -O2 -Wall -Wextra test_wrap_drift.cpp -o /tmp/test_wrap_drift
# Mutation: flip the sign of the Da*Db term in a COPY; the test must fail
MUT_DIR=$(mktemp -d)
trap 'rm -rf "$MUT_DIR"' EXIT
cp deltats40.inc test_wrap_drift.cpp "$MUT_DIR/"
sed 's/- (long long)t_replyA \* t_replyB/+ (long long)t_replyA * t_replyB/' ds_real.inc > "$MUT_DIR/ds_real.inc"
cmp -s ds_real.inc "$MUT_DIR/ds_real.inc" && { echo "mutation did not apply"; exit 1; }
g++ -std=c++17 -O2 -w -I"$MUT_DIR" "$MUT_DIR/test_wrap_drift.cpp" -o /tmp/test_wrap_drift_mut
# Full-sketch harness: the WHOLE uwb_tag.ino (tasks included) against mocks.
TAG_FULL_INC="/home/sandbox/Arduino/libraries/ArduinoJson/src"
if [ -f "${ARDUINOJSON_SRC:-$TAG_FULL_INC}/ArduinoJson.h" ]; then
  g++ -std=c++17 -Wall -Wextra -pthread -I mock -I "${ARDUINOJSON_SRC:-$TAG_FULL_INC}" -DSKETCH_FILE="$TAG_SKETCH" test_tag_full.cpp -o /tmp/test_tag_full
  RUN_TAG_FULL=1
fi
# Core completo extraido para el A/B del floor fix (lote 35) y test_webui (lote 37)
python3 extract_core.py "$TAG_SKETCH" tag_core.cpp
g++ -std=c++17 -Wall -Wextra -I mock test_floorfix.cpp -o /tmp/test_floorfix
# JSON budget check with the on-device ArduinoJson version (if available locally)
JSON_INC="${ARDUINOJSON_SRC:-/home/sandbox/Arduino/libraries/ArduinoJson/src}"
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
    g++ -std=c++17 -Wall -Wextra -I "$JSON_INC" test_json_sizes.cpp -o /tmp/test_json_sizes
    RUN_JSON=1
fi

echo "===== anchor ($ANCHOR_SKETCH) ====="; /tmp/test_anchor
echo "===== tag helpers ====="; /tmp/test_tag
echo "===== rtinfo formula (lib DW3000, APS013) ====="; /tmp/test_rtinfo
echo "===== lib constants vs driver oficial Qorvo ====="; /tmp/test_lib_constants
echo "===== cadena timestamps 40 bit + drift (simulado host) ====="; /tmp/test_wrap_drift
if /tmp/test_wrap_drift_mut >/dev/null 2>&1; then echo "FAIL  mutacion de la formula NO detectada"; exit 1; else echo "PASS  mutacion (signo Da*Db) detectada: el test falla al romper la formula"; fi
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
