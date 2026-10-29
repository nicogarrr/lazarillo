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

echo "== 2/5 build host"
g++ -O2 -std=c++17 -Igenerated host/pipeline.cpp -o "$BIN"

echo "== 3/5 selftest"
"$BIN" selftest

echo "== 4/5 Monte Carlo + CRLB"
python3 sim/crlb.py "$SKETCH"
PYTHONPATH=sim python3 sim/montecarlo.py "$BIN" --sketch "$SKETCH"

echo "== 5/5 replay de CSVs reales"
if [ -d "$ROOT/uwb_data" ]; then
  python3 replay/replay_csv.py "$BIN" "$ROOT/uwb_data" --golden replay/golden
else
  echo "(sin uwb_data/; se omite)"
fi

echo
echo "Comparativa de estimadores alternativos (opcional, lenta):"
echo "  PYTHONPATH=sim python3 sim/evaluate_alternatives.py $BIN --sketch $SKETCH"

# ===== Emulador DW3000 orientado al canal (firmware real vs radio simulada) =====
echo "--- Emulador DW3000: unitarios E1-E6 ---"
bash host/emu/build_emu.sh
./generated/emu_tests | tee results/emulador_dw3000.txt || exit 1
echo "--- Emulador DW3000: escenarios BEFORE/AFTER ---"
./generated/emu_scenarios | tee results/emulador_escenarios.txt || exit 1

python3 host/test_pipeline_py.py
python3 host/test_analyze_performance.py
python3 csi_sim/test_csi_scenarios.py
