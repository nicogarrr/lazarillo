#!/usr/bin/env bash
# run_all.sh - ejecuta todo el banco de pruebas contra un sketch dado.
#
#   ./run_all.sh                          # usa ../firmware/tag/uwb_tag/uwb_tag.ino
#   SKETCH=/ruta/a/uwb_tag.ino ./run_all.sh
#
# Salida: selftest (T1..T9), Monte Carlo (S1..S4), CRLB, replay de CSVs.
# Codigo de salida != 0 si falla algun test o regresion.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"  # Indoor-UWB/
SKETCH="${SKETCH:-$ROOT/firmware/tag/uwb_tag/uwb_tag.ino}"
mkdir -p generated
BIN=generated/pipeline

echo "== 1/5 extraccion verbatim desde $SKETCH"
python3 host/extract_core.py "$SKETCH" generated/tag_core.cpp

echo "== 1b/5 regresiones de la extraccion (reset total, llaves, prototipos)"
python3 host/test_extract_core.py
bash host/test_bench_guards.sh
python3 sim/test_calibrate_from_csv.py
python3 sim/test_anchor_autocal.py
python3 sim/test_wind_tunnel_audit.py
python3 sim/test_court_frame.py
python3 sim/test_house_setup.py

echo "== 2/5 build host"
g++ -O2 -std=c++17 -Igenerated host/pipeline.cpp -o "$BIN"

echo "== 3/5 selftest"
"$BIN" selftest

echo "== 4/5 Monte Carlo + CRLB"
python3 sim/crlb.py "$SKETCH"
PYTHONPATH=sim python3 sim/montecarlo.py "$BIN" --sketch "$SKETCH"

echo "== 5/5 replay de CSVs reales"
REPLAY_RC=0
if [ -d "$ROOT/uwb_data" ]; then
  # sin set -e aqui: un FALLO de replay NO debe impedir que corra el emulador
  # (antes salia con rc=1 y las secciones E1-E6 + escenarios jamas corrian)
  set +e
  python3 replay/replay_csv.py "$BIN" "$ROOT/uwb_data" --golden replay/golden
  REPLAY_RC=$?
  set -e
else
  # antes se omitia en silencio: un checkout sin uwb_data dejaba el paso 5/5
  # (replay de CSVs reales) en verde sin haber corrido nada
  echo "run_all: FALLO: falta $ROOT/uwb_data (checkout incompleto?; el replay de CSVs reales es parte del banco)"
  REPLAY_RC=1
fi

echo
echo "Comparativa de estimadores alternativos (opcional, lenta):"
echo "  PYTHONPATH=sim python3 sim/evaluate_alternatives.py $BIN --sketch $SKETCH"

# ===== Emulador DW3000 orientado al canal (firmware real vs radio simulada) =====
echo "--- Emulador DW3000: unitarios E1-E6 ---"
bash host/emu/build_emu.sh
bash host/emu/run_wander_tests.sh
bash host/emu/run_link_noise_io_tests.sh
python3 host/emu/test_trace_inventory.py
./generated/test_outlier_sign
./generated/emu_tests | tee results/emulador_dw3000.txt || exit 1
echo "--- Perdida por etapa DS-TWR [SIMULADO] ---"
./generated/emu_stage_loss | tee results/emulador_stage_loss.txt
echo "--- Emulador DW3000: escenarios BEFORE/AFTER ---"
./generated/emu_scenarios | tee results/emulador_escenarios.txt || exit 1

# Banco de escenarios de despliegue (casa/pista/NLOS, comparable antes/despues
# contra baseline committed; regenerar baseline solo a mano con --update-baseline)
echo "--- Banco de escenarios casa/pista/NLOS (tunel de viento) ---"
PYTHONPATH=sim python3 sim/scenario_bench.py --sketch "$SKETCH" \
  --workdir generated/scenario_bench --check

# Guardas de refactor del banco: solo stdlib, se ejecutan desde cualquier cwd.
# La de emulador es de CHARACTERIZATION: detecta la duplicacion documentada en
# README (run_all -> test_bench_guards -> run_tests -> emu/test_trace_inventory)
# sin eliminar ninguna ejecucion del nucleo UWB.
echo "--- Guardas de rutas / zonas / duplicacion del emulador ---"
python3 host/test_player_zone_plan.py
python3 host/test_cwd_independent_paths.py
python3 host/test_emu_duplicate_runs.py

# Tests de los scripts de pipeline. Ambos modulos EXISTEN en el repo
# (mqtt/uwb_data_collector.py, analyze_performance.py): no se omite nada.
# test_pipeline_py.py stubbea paho.mqtt por su cuenta (no hace falta paho).
# test_analyze_performance.py necesita numpy + pandas (requirements.txt):
# si faltan, FALLA con mensaje claro en vez de omitirse en silencio.
python3 -c "import numpy, pandas" 2>/dev/null || {
  echo "ERROR: faltan dependencias obligatorias (numpy, pandas) para los tests Python." >&2
  echo "       Instala: python3 -m pip install numpy pandas" >&2
  exit 1
}
echo "--- Tests pipeline: collector / precision_analysis ---"
python3 host/test_pipeline_py.py
python3 host/test_clean_rows.py
python3 host/test_capture_session.py
python3 csi_sim/test_pkt_rate.py
echo "--- Tests analyze_performance ---"
python3 host/test_analyze_performance.py
echo "--- Reglas ancianos: estancia/inmovilidad y noche [SIMULADO] ---"
python3 host/eldercare/test_eldercare_rules.py
python3 host/eldercare/test_eldercare_night.py
python3 csi_sim/test_csi_scenarios.py
echo "--- Firmware MQTT auth/TLS (estatico, sin Arduino) + E3c/E4/E5 SIMULADOS ---"
python3 host/test_firmware_mqtt_tls.py
python3 ../tools/test_check_firmware_config.py
python3 sim/test_e3c_e4e5_sim.py
# Parametric diagnostics, not the firmware's deployed fall detector.
python3 sim/sensor_fusion_value.py
python3 sim/tag_comfort.py
python3 csi_sim/csi_vitals_sweep.py
# Current host fall detector on a fresh default emulator trace.
FALL_TMP=$(mktemp -d)
./generated/emu_fall > "$FALL_TMP/fall_fixes.txt" 2> "$FALL_TMP/trace.log"
(cd "$FALL_TMP" && python3 "$OLDPWD/host/emu/fall_detect.py")
rm -rf "$FALL_TMP"


if [ "$REPLAY_RC" != 0 ]; then
  echo "run_all: replay FALLO (rc=$REPLAY_RC); el resto del banco si se ejecuto"
  exit 1
fi
