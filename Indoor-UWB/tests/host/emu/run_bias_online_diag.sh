#!/usr/bin/env bash
# Isolated synthetic diagnostic. Scenario failures are evidence, not waived PASS.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ "$#" -eq 1 ] && [ ! -e "$1" ] || { echo 'FAIL: supply a new output directory' >&2; exit 2; }
[ -x generated/emu_scenarios ] || { echo 'FAIL: build_emu.sh required' >&2; exit 2; }
mkdir -p "$1"
OUT=$(cd "$1" && pwd)
for seed in 0 100 200 300; do
  for noise in x1 x10 casa; do
    case "$noise" in
      x1) trace=host/emu/traces/link_noise_bias_diag_x1_4col.txt;;
      x10) trace=host/emu/traces/link_noise_bias_diag_x10_positive.txt;;
      casa) trace=host/emu/traces/link_noise_casa_real_s8.txt;;
    esac
    rc=0
    UWB_BIAS_DIAG="$OUT/s${seed}_${noise}.txt" UWB_SCEN_SEED_OFF="$seed" UWB_LINK_NOISE="$trace" \
      ./generated/emu_scenarios >"$OUT/run-${seed}-${noise}.log" 2>&1 || rc=$?
    [ "$rc" -le 1 ] || { echo "FAIL: scenario process exit=$rc" >&2; exit 2; }
    printf 'seed=%s noise=%s exit=%s\n' "$seed" "$noise" "$rc" >>"$OUT/scenario-status.txt"
    if [ "$rc" -eq 1 ]; then
      grep '^FAIL ' "$OUT/run-${seed}-${noise}.log" >>"$OUT/scenario-status.txt" || { echo 'FAIL: no failure diagnostics' >&2; exit 2; }
    fi
  done
done
python3 host/emu/bias_online_diag.py --inputs "$OUT/s*_*.txt" --out-tabla "$OUT/tabla.txt" --out-holdout "$OUT/holdout.txt"
python3 host/emu/bias_online_diag.py --verify "$OUT/tabla.txt" "$OUT/holdout.txt"
echo 'Diagnostic complete, NOT a scenario-suite PASS. Inspect scenario-status.txt.'
