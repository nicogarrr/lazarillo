#!/bin/bash
# run_bias_tv_diag.sh - matriz amp x periodo x semilla de deriva de bias [SIMULADO].
# Cada celda: volcado de escenarios + sidecar de verdad exportado por el emulador.
# Salidas: tabla + holdout publicados con manifest (#144); verificados con --verify.
# Uso: bash host/emu/run_bias_tv_diag.sh [dir_salida]
set -euo pipefail
cd "$(dirname "$0")/../.."
bash host/emu/build_emu.sh > /dev/null 2>&1 || { echo "FAIL: build"; exit 1; }
EMU=./generated/emu_scenarios
NOISE=host/emu/traces/link_noise_bias_diag_x1_4col.txt
OUT=${1:-/tmp/bias_tv_matrix}
[ ! -e "$OUT" ] || { echo 'FAIL: output directory must be new'; exit 2; }
mkdir -p "$OUT"
: > "$OUT/scenario-status.txt"
for A in 0 0.05 0.1 0.15; do
  for P in 40 60 80; do
    for S in 0 100 200 300; do
      d=$OUT/cell_a${A}_P${P}_s${S}.txt
      t=$OUT/truth_a${A}_P${P}_s${S}.txt
      rm -f "$t"
      rc=0
      UWB_BIAS_DIAG="$d" UWB_LINK_NOISE="$NOISE" UWB_TVBIAS_AMP_M=$A UWB_TVBIAS_PERIOD_S=$P \
        UWB_TVBIAS_TRUTH="$t" UWB_SCEN_SEED_OFF=$S $EMU > "$OUT/run_a${A}_P${P}_s${S}.log" 2>&1 || rc=$?
      echo "a$A P$P s$S rc=$rc" >> "$OUT/scenario-status.txt"
      if [ "$rc" -eq 1 ]; then
        grep '^FAIL ' "$OUT/run_a${A}_P${P}_s${S}.log" >> "$OUT/scenario-status.txt" || { echo 'FAIL: rc1 without diagnostics'; exit 2; }
      fi
      # rc 1: umbral de estres preexistente bajo ruido (S7c); se tolera como evidencia
      if [ $rc -ne 0 ] && [ $rc -ne 1 ]; then echo "FAIL rc=$rc celda a$A P$P s$S"; exit 1; fi
      if [ ! -s "$t" ]; then echo "FAIL: sidecar vacio celda a$A P$P s$S"; exit 1; fi
    done
  done
done
python3 host/emu/bias_tv_diag.py --inputs "$OUT/cell_*.txt" --truth "$OUT/truth_*.txt" \
  --out-tabla "$OUT/tabla.txt" --out-holdout "$OUT/holdout.txt" || exit 1
python3 host/emu/bias_tv_diag.py --verify "$OUT/tabla.txt" "$OUT/holdout.txt" || exit 1
