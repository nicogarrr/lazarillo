#!/usr/bin/env bash
# compare_variant.sh DIR_VARIANTE - TUNEL DE VIENTO A/B (lote 47):
# corre el firmware ACTUAL y la VARIANTE (DIR_VARIANTE/uwb_tag.ino [+
# DIR_VARIANTE/anchor.ino si existe]) en el mismo emulador calibrado con los
# CSVs reales, mismas semillas y escenarios, y saca la tabla lado a lado.
# SIMULADO: canal calibrado con CSVs reales, pero NO es banco fisico.
set -euo pipefail
cd "$(dirname "$0")/../.."   # tests/
VDIR="$1"
[ -f "$VDIR/uwb_tag.ino" ] || { echo "falta $VDIR/uwb_tag.ino"; exit 1; }
AINO="$VDIR/anchor.ino"; [ -f "$AINO" ] || AINO="../firmware/anchors/anchor/anchor.ino"
mkdir -p generated/stock generated/variant
echo "== build STOCK (firmware actual) =="
bash host/emu/build_emu.sh >/dev/null
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_fall.cpp -o generated/emu_fall
for b in emu_tests emu_scenarios emu_fall emu_multitag; do cp generated/$b generated/stock/; done
echo "== build VARIANTE ($VDIR) =="
TAG_INO="$VDIR/uwb_tag.ino" ANCHOR_INO="$AINO" bash host/emu/build_emu.sh >/dev/null
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_fall.cpp -o generated/emu_fall
for b in emu_tests emu_scenarios emu_fall emu_multitag; do cp generated/$b generated/variant/; done
echo "== restaurando build stock =="
bash host/emu/build_emu.sh >/dev/null
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_fall.cpp -o generated/emu_fall
echo
echo "===== ESCENARIOS S1-S7c: STOCK ====="
./generated/stock/emu_scenarios 2>&1 | grep -E '^S[0-9]'
echo "===== ESCENARIOS S1-S7c: VARIANTE ====="
./generated/variant/emu_scenarios 2>&1 | grep -E '^S[0-9]'
echo "===== SUITE CAIDAS: STOCK ====="
./generated/stock/emu_fall > /tmp/cmp_stock.txt && python3 host/emu/fall_detect.py < /dev/null 2>/dev/null || true
cp /tmp/cmp_stock.txt fall_fixes.txt && python3 host/emu/fall_detect.py; rm -f fall_fixes.txt
echo "===== SUITE CAIDAS: VARIANTE ====="
./generated/variant/emu_fall > /tmp/cmp_variant.txt
cp /tmp/cmp_variant.txt fall_fixes.txt && python3 host/emu/fall_detect.py; rm -f fall_fixes.txt
echo "(trazas completas: /tmp/cmp_stock.txt, /tmp/cmp_variant.txt)"
