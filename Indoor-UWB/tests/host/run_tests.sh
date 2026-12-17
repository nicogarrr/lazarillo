#!/usr/bin/env bash
# Host tests for the UWB firmware. Needs only g++ (no Arduino, no hardware).
# Usage: ./run_tests.sh            -> test the sketches as they are in the repo
#        SKETCH=<path-to-anchor.ino> ./run_tests.sh   -> test another anchor copy
set -euo pipefail
bash "$(dirname "$0")/run_driver_tests.sh"
cd "$(dirname "$0")"
# directorio propio por ejecucion: /tmp/test_* fijos colisionan cuando
# varios carriles corren el banco en paralelo en la misma maquina
BUILDDIR=$(mktemp -d "${TMPDIR:-/tmp}/uwb_host_tests.XXXXXX")
trap 'rm -rf "$BUILDDIR"' EXIT
HOST=$(cd ../..; pwd)
ANCHOR_SKETCH="${SKETCH:-$HOST/firmware/anchors/anchor/anchor.ino}"
TAG_SKETCH="${TAG_SKETCH:-$HOST/firmware/tag/uwb_tag/uwb_tag.ino}"

n_begin=$(grep -c "BEGIN HOST-TESTABLE" "$TAG_SKETCH" || true)
n_end=$(grep -c "END HOST-TESTABLE" "$TAG_SKETCH" || true)
# sin esta comprobacion, un END borrado hace que el awk concatene hasta EOF
# en silencio y el test compile contra codigo que no es el del bloque marcado
if [ "$n_begin" -eq 0 ] || [ "$n_begin" != "$n_end" ]; then
  echo "FAIL: marcadores HOST-TESTABLE desbalanceados en $TAG_SKETCH (BEGIN=$n_begin END=$n_end)"; exit 1
fi
awk '/BEGIN HOST-TESTABLE/,/END HOST-TESTABLE/' "$TAG_SKETCH" > tag_helpers.inc
[ -s tag_helpers.inc ] || { echo "no HOST-TESTABLE blocks found in $TAG_SKETCH"; exit 1; }

g++ -std=c++17 -Wall -Wextra -I mock -DSKETCH_FILE="$ANCHOR_SKETCH" test_anchor.cpp -o "$BUILDDIR/test_anchor"
g++ -std=c++17 -Wall -Wextra -pthread -I mock test_tag.cpp -o "$BUILDDIR/test_tag"
g++ -std=c++17 -Wall -Wextra test_rtinfo.cpp -o "$BUILDDIR/test_rtinfo"
awk '/^int DW3000Class::receivedFrameSucc\(/,/^}/; /^void DW3000Class::clearSystemStatus\(/,/^}/' "$HOST/DW3000/src/DW3000.cpp" | sed 's/DW3000Class:://' > "$BUILDDIR/rx_status_real.inc"
g++ -std=c++17 -Wall -Wextra -I"$BUILDDIR" test_lib_constants.cpp -o "$BUILDDIR/test_lib_constants"
# deltaTs40 usa MAX_DELTA_TS40 (linea anterior en el sketch): extraer ambos
awk '/static const long long MAX_DELTA_TS40/,/^}/' "$ANCHOR_SKETCH" > deltats40.inc
LIBCPP="$HOST/DW3000/src/DW3000.cpp"
awk '/^int DW3000Class::ds_processRTInfo\(/,/^}/' "$LIBCPP" | sed 's/^int DW3000Class::ds_processRTInfo(/static int ds_real(/' > ds_real.inc
[ -s ds_real.inc ] || { echo "ds_processRTInfo not found in lib"; exit 1; }
g++ -std=c++17 -O2 -Wall -Wextra test_wrap_drift.cpp -o "$BUILDDIR/test_wrap_drift"
# Mutation: flip the sign of the Da*Db term in a COPY; the test must fail
MUT_DIR="$BUILDDIR/mutation"
mkdir -p "$MUT_DIR"
cp deltats40.inc test_wrap_drift.cpp "$MUT_DIR/"
sed 's/- (long long)t_replyA \* t_replyB/+ (long long)t_replyA * t_replyB/' ds_real.inc > "$MUT_DIR/ds_real.inc"
cmp -s ds_real.inc "$MUT_DIR/ds_real.inc" && { echo "mutation did not apply"; exit 1; }
g++ -std=c++17 -O2 -w -I"$MUT_DIR" "$MUT_DIR/test_wrap_drift.cpp" -o "$BUILDDIR/test_wrap_drift_mut"
# Full-sketch harness: the WHOLE uwb_tag.ino (tasks included) against mocks.
# ArduinoJson: ARDUINOJSON_SRC (CI) o el sketchbook estandar de Arduino.
JSON_INC="${ARDUINOJSON_SRC:-$HOME/Arduino/libraries/ArduinoJson/src}"
if [ ! -f "$JSON_INC/ArduinoJson.h" ]; then
  echo "AVISO: ArduinoJson no encontrado en $JSON_INC"
  echo "       (exporta ARDUINOJSON_SRC=<ruta>/src); se omiten 'tag full sketch' y 'json sizes'"
fi
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
  g++ -std=c++17 -Wall -Wextra -pthread -I mock -I "$JSON_INC" -DSKETCH_FILE="$TAG_SKETCH" test_tag_full.cpp -o "$BUILDDIR/test_tag_full"
  RUN_TAG_FULL=1
fi
# Core completo extraido para el A/B del floor fix (lote 35) y test_webui (lote 37)
python3 extract_core.py "$TAG_SKETCH" tag_core.cpp
g++ -std=c++17 -Wall -Wextra -I mock test_floorfix.cpp -o "$BUILDDIR/test_floorfix"
# JSON budget check with the on-device ArduinoJson version (if available locally)
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
    g++ -std=c++17 -Wall -Wextra -I "$JSON_INC" test_json_sizes.cpp -o "$BUILDDIR/test_json_sizes"
    RUN_JSON=1
fi

echo "===== anchor ($ANCHOR_SKETCH) ====="; "$BUILDDIR/test_anchor"
echo "===== tag helpers ====="; "$BUILDDIR/test_tag"
echo "===== rtinfo formula (lib DW3000, APS013) ====="; "$BUILDDIR/test_rtinfo"
echo "===== lib constants vs driver oficial Qorvo ====="; "$BUILDDIR/test_lib_constants"
echo "===== cadena timestamps 40 bit + drift (simulado host) ====="; "$BUILDDIR/test_wrap_drift"
if "$BUILDDIR/test_wrap_drift_mut" >/dev/null 2>&1; then echo "FAIL  mutacion de la formula NO detectada"; exit 1; else echo "PASS  mutacion (signo Da*Db) detectada: el test falla al romper la formula"; fi
# El binario devuelve rc!=0 si hay fallos. El patron anterior
# (`| grep || true` + PIPESTATUS del ultimo comando) nunca fallaba:
# un test_tag_full roto pasaba el banco en silencio (demostrado, carril 8).
if [ "${RUN_TAG_FULL:-0}" = 1 ]; then
  echo "===== tag full sketch ====="
  TF_RC=0
  TF_OUT=$(stdbuf -oL "$BUILDDIR/test_tag_full" 2>&1) || TF_RC=$?
  echo "$TF_OUT" | grep -E 'PASS|FAIL' || true
  if [ "$TF_RC" -ne 0 ]; then echo "FAIL: test_tag_full salio con rc=$TF_RC"; exit 1; fi
else
  echo "(test_tag_full omitido: ArduinoJson no disponible; en CI siempre corre)"
fi
if [ "${RUN_JSON:-0}" = 1 ]; then echo "===== json sizes ====="; "$BUILDDIR/test_json_sizes"; fi
echo "===== floor fix A/B ====="
FF_OUT=$("$BUILDDIR/test_floorfix"); echo "$FF_OUT"
A_RMSE=$(echo "$FF_OUT" | awk '/^A fuerza/ {print $6}')
C_RMSE=$(echo "$FF_OUT" | awk '/^C rechaza/ {print $7}')
[ -n "$A_RMSE" ] && [ -n "$C_RMSE" ] || { echo "FAIL floorfix: salida inesperada"; exit 1; }
awk "BEGIN{exit !($C_RMSE < $A_RMSE)}" || { echo "FAIL floorfix: la politica C (rechazar z OOB) no mejora a A"; exit 1; }
echo "PASS floorfix: C (RMSE $C_RMSE) mejora a A (RMSE $A_RMSE)"
# The stackful scheduler uses glibc ucontext. Do not accidentally check the
# default sketches when the caller supplied a custom A/B input.
if [ "$TAG_SKETCH" = "$HOST/firmware/tag/uwb_tag/uwb_tag.ino" ] &&
   [ "$ANCHOR_SKETCH" = "$HOST/firmware/anchors/anchor/anchor.ino" ] &&
   getconf GNU_LIBC_VERSION >/dev/null 2>&1; then
  echo "===== TaskUWB on shared air ====="; python3 -B emu/capacity_task.py --check
else
  echo "(capacity_task skipped: needs glibc and the default sketches)"
fi
echo "===== fall stress summary guards ====="; python3 emu/test_fall_stress.py
python3 emu/test_fall_burst_anchor.py
python3 emu/test_bias_online_diag.py
python3 emu/test_trace_inventory.py
echo "===== tdma scheduler (static, firmware vs emulator) ====="; python3 emu/test_tdma_scheduler.py
echo "===== webui ====="; python3 webui/test_webui.py "$TAG_SKETCH"
if command -v node >/dev/null; then
  node webui/test_packet_order.mjs "$TAG_SKETCH"
else
  echo "(test_packet_order omitido: Node.js no disponible)"
fi

# Opt-in raw diagnostic must remain buildable; does not enable it in firmware.
bash run_diag_tests.sh

# Bias drift truth and parser regressions (simulation only).
bash emu/run_bias_tv_tests.sh
