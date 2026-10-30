#!/usr/bin/env bash
# [SIMULADO EN EMULADOR, firmware real del tag extraido] Deteccion de caidas del detector UWB-only
# (host/emu/fall_detect.py, reglas rapida+lenta vigentes) con la cadencia de fix que impondria un TDMA de
# N tags: periodo constante = N * 33 ms (ranura del sketch). Hipotesis de despliegue NO implementada en
# el sketch (hoy TDMA_NUM_TAGS=2). Supuestos: un barrido por periodo, periodo exacto sin jitter, sin ruido
# de enlace calibrado, un solo tag en el aire (no modela colisiones: eso es emu_multitag).
# SLOT_MS (defecto 33, entero 1..200) cambia la ranura por tag: periodo = N*SLOT_MS.
# Necesita generated/emu_fall (build_emu.sh). Uso: bash host/emu/run_fall_vs_ntags.sh [N...]   (defecto 2 4 6 8 12)
# Sale != 0 si falta el binario o fall_detect.py no imprime resultados.
set -euo pipefail
cd "$(dirname "$0")/../.."          # tests/
[ -x generated/emu_fall ] || { echo "FAIL: falta generated/emu_fall (ejecuta host/emu/build_emu.sh)"; exit 2; }
SLOT="${SLOT_MS:-33}"
[[ "$SLOT" =~ ^[1-9][0-9]*$ ]] && [ "$SLOT" -le 200 ] || { echo "FAIL: SLOT_MS debe ser entero 1..200"; exit 2; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
NS=("$@"); [ ${#NS[@]} -gt 0 ] || NS=(2 4 6 8 12)
for N in "${NS[@]}"; do
  [[ "$N" =~ ^[1-9][0-9]*$ ]] && [ "$N" -le 64 ] || { echo "FAIL: N debe ser entero 1..64"; exit 2; }
  P=$((N*SLOT))
  python3 -c "print('\n'.join(['$P']*1400))" > "$T/cad.txt"
  ./generated/emu_fall 6 -1 "$T/cad.txt" > "$T/fall_fixes.txt" 2>/dev/null
  [ -s "$T/fall_fixes.txt" ] || { echo "FAIL: emu_fall sin fixes para N=$N"; exit 3; }
  echo "== N=$N tags, periodo $P ms (~$(python3 -c "print(round(1000/$P,1))") Hz por tag)"
  # el barrido baja la cadencia a proposito: los umbrales de fall_detect
  # (latencia, fix rate) se rompen por diseño a N alto; se imprimen pero no
  # tumban el barrido. Los guards de arriba (binario, fixes, fila fall)
  # siguen fail-closed.
  out=$(cd "$T" && EMU_FALL_NO_CHECK=1 python3 "$OLDPWD/host/emu/fall_detect.py" | grep -v "fix rate real")
  echo "$out" | grep -q "fall " || { echo "FAIL: fall_detect sin fila fall para N=$N"; exit 4; }
  echo "$out"
done
