#!/usr/bin/env bash
# test_bench_guards.sh - META-regresion del banco (carril 8): comprueba que
# los guards DETECTAN. Un guard que no detecta es peor que ninguno, porque
# da confianza falsa. Fail-closed: cualquier guard ciego rompe el banco.
#
# Casos (todos sobre un CSV pequeno para que la suite tarde segundos):
#   G1 replay con golden ausente        => debe FALLAR
#   G2 replay --update-golden           => crea y PASA
#   G3 replay con golden ya creado      => PASA
#   G4 golden con digest manipulado     => debe FALLAR
#   G5 directorio sin CSVs              => debe FALLAR
#   G6 sketch con marcadores HOST-TESTABLE desbalanceados => run_tests FALLA
set -euo pipefail
cd "$(dirname "$0")/.."   # tests/
WORK=$(mktemp -d "${TMPDIR:-/tmp}/bench_guards.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
fails=0

expect_fail() {  # nombre comando...
  local name="$1"; shift
  if "$@" > "$WORK/out.log" 2>&1; then
    echo "FAIL $name: el guard NO detecto (rc=0)"; fails=$((fails+1))
  else
    echo "OK   $name"
  fi
}
expect_ok() {    # nombre comando...
  local name="$1"; shift
  if "$@" > "$WORK/out.log" 2>&1; then
    echo "OK   $name"
  else
    echo "FAIL $name: el caso sano fue rechazado"; sed 's/^/     /' "$WORK/out.log"; fails=$((fails+1))
  fi
}

CSV="../uwb_data/uwb_positions_20250702_125802.csv"   # 22 filas: rapido
[ -f "$CSV" ] || { echo "FAIL: falta $CSV (checkout incompleto?)"; exit 1; }

# pipeline host fresco (misma construccion que run_all.sh)
python3 host/extract_core.py ../firmware/tag/uwb_tag/uwb_tag.ino "$WORK/tag_core.cpp" > /dev/null
g++ -O2 -std=c++17 -I"$WORK" host/pipeline.cpp -o "$WORK/pipeline"

expect_fail "G1 replay: golden ausente detectado" \
  python3 replay/replay_csv.py "$WORK/pipeline" "$CSV" --golden "$WORK/g_vacio"
expect_ok   "G2 replay: --update-golden crea el golden" \
  python3 replay/replay_csv.py "$WORK/pipeline" "$CSV" --golden "$WORK/g_upd" --update-golden
expect_ok   "G3 replay: golden presente => verde" \
  python3 replay/replay_csv.py "$WORK/pipeline" "$CSV" --golden "$WORK/g_upd"

# G4: digest manipulado => GOLDEN CAMBIO detectado
mkdir -p "$WORK/g_malo"
echo "0000000000000000" > "$WORK/g_malo/$(basename "$CSV").sha256"
expect_fail "G4 replay: golden manipulado detectado" \
  python3 replay/replay_csv.py "$WORK/pipeline" "$CSV" --golden "$WORK/g_malo"

# G5: directorio sin CSVs
mkdir -p "$WORK/sin_csv"
expect_fail "G5 replay: 0 CSVs detectado" \
  python3 replay/replay_csv.py "$WORK/pipeline" "$WORK/sin_csv" --golden "$WORK/g_upd"

# G6: marcadores desbalanceados. TAG_SKETCH sobreescribible por entorno
# (carril 8: run_tests.sh lo permite); la comprobacion es previa a compilar,
# asi que este caso tarda <1s.
sed '0,/END HOST-TESTABLE/s///' ../firmware/tag/uwb_tag/uwb_tag.ino > "$WORK/tag_sin_end.ino"
expect_fail "G6 run_tests: END HOST-TESTABLE borrado detectado" \
  env TAG_SKETCH="$WORK/tag_sin_end.ino" bash host/run_tests.sh

echo
if [ "$fails" -ne 0 ]; then echo "BENCH GUARDS: $fails guards ciegos"; exit 1; fi
echo "BENCH GUARDS: TODOS DETECTAN"
