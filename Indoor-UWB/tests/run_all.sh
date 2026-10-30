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
REPLAY_RC=0
if [ -d "$ROOT/uwb_data" ]; then
  # sin set -e aqui: un FALLO de replay NO debe impedir que corra el emulador
  # (antes salia con rc=1 y las secciones E1-E6 + escenarios jamas corrian)
  set +e
  python3 replay/replay_csv.py "$BIN" "$ROOT/uwb_data" --golden replay/golden
  REPLAY_RC=$?
  set -e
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
echo "--- Perdida por etapa DS-TWR [SIMULADO] ---"
./generated/emu_stage_loss | tee results/emulador_stage_loss.txt
echo "--- Emulador DW3000: escenarios BEFORE/AFTER ---"
./generated/emu_scenarios | tee results/emulador_escenarios.txt || exit 1

# test_pipeline_py.py importa uwb_data_collector y test_analyze_performance.py
# importa analyze_performance (+ pandas): ninguno esta en el repo (solo
# referencias en README/NOTAS, verificado 2026-10-29). Sin guarda, run_all
# muere aqui siempre en un clone limpio aunque todo lo demas este verde.
# La guarda solo omite cuando FALTA el modulo; si esta, el test corre y un
# fallo real sigue rompiendo run_all (set -e).
for t in "host/test_pipeline_py.py:uwb_data_collector" "host/test_analyze_performance.py:analyze_performance"; do
  script="${t%%:*}"; mod="${t##*:}"
  if python3 -c "import $mod" 2>/dev/null; then
    python3 "$script"
  else
    echo "($script omitido: $mod no esta en el repo o sin deps)"
  fi
done
python3 csi_sim/test_csi_scenarios.py

if [ "$REPLAY_RC" != 0 ]; then
  echo "run_all: replay FALLO (rc=$REPLAY_RC); el resto del banco si se ejecuto"
  exit 1
fi
