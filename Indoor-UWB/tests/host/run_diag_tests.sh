#!/usr/bin/env bash
# Diagnostico crudo por ancla (opt-in -DUWB_DIAG_RAW). Funciones extraidas verbatim; mutaciones obligatorias.
# [SIMULADO host] ArduinoJson: ARDUINOJSON_SRC (como run_tests.sh).
set -euo pipefail
cd "$(dirname "$0")"
LIB=../../DW3000/src/DW3000.cpp; HDR=../../DW3000/src/DW3000.h; INO="$(cd ../../firmware/tag/uwb_tag && pwd)/uwb_tag.ino"
JSON_INC="${ARDUINOJSON_SRC:-$HOME/Arduino/libraries/ArduinoJson/src}"
[ -f "$JSON_INC/ArduinoJson.h" ] || { echo "FALTA ArduinoJson en $JSON_INC (exporta ARDUINOJSON_SRC)"; exit 1; }
W=$(mktemp -d "${TMPDIR:-/tmp}/uwb_diag.XXXXXX"); trap 'rm -rf "$W"' EXIT
awk '/^struct DW3000RawDiag \{/,/^\};/' "$HDR" > "$W/diag_struct.inc"
awk '/^double DW3000Class::getSignalStrength\(/,/^}/; /^void DW3000Class::readRawDiag\(/,/^}/; /^double DW3000Class::getFirstPathSignalStrength\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/diag_real.inc"
awk '/BEGIN DIAG-HOST-TESTABLE/{f=1;next} /END DIAG-HOST-TESTABLE/{f=0} f' "$INO" > "$W/diag_fmt.inc"
for f in diag_struct diag_real diag_fmt; do [ -s "$W/$f.inc" ] || { echo "extraccion vacia: $f"; exit 1; }; done
cp test_diag_raw.cpp test_diag_format.cpp test_diag_full.cpp "$W/"
g++ -O2 -std=gnu++17 -I"$W" "$W/test_diag_raw.cpp" -o "$W/t_raw"
"$W/t_raw"
g++ -O2 -std=gnu++17 -I"$W" -I"$JSON_INC" "$W/test_diag_format.cpp" -o "$W/t_fmt"
"$W/t_fmt"
g++ -std=c++17 -w -pthread -Imock -I"$JSON_INC" -DUWB_DIAG_RAW -DSKETCH_FILE="$INO" "$W/test_diag_full.cpp" -o "$W/t_full"
"$W/t_full"
# mutaciones: cada una debe romper su test (cada sed debe cambiar el fichero)
mkdir "$W/m"; cp "$W"/*.inc "$W"/*.cpp "$W/m/"
sed -i 's/d->ip_diag1_raw = read(0x0C, 0x2C);/d->ip_diag1_raw = read(0x0C, 0x2C) \& 0x1FF;/' "$W/m/diag_real.inc"  # truncar a 9 bits
sed -i 's/d->valid = d->pac != 0;/d->valid = true;/' "$W/m/diag_real.inc"
g++ -O2 -std=gnu++17 -I"$W/m" "$W/m/test_diag_raw.cpp" -o "$W/m/t_raw"
if "$W/m/t_raw" >/dev/null 2>&1; then echo "mutacion no detectada: diag_raw"; exit 1; else echo "PASS mutacion detectada: diag_raw"; fi
sed -i 's/isnan(raw_m\[i\]) \&\& !isinf(raw_m\[i\])/true/' "$W/m/diag_fmt.inc"
cmp -s "$W/diag_fmt.inc" "$W/m/diag_fmt.inc" && { echo "mutacion no-op: diag_fmt"; exit 1; }
g++ -O2 -std=gnu++17 -w -I"$W/m" -I"$JSON_INC" "$W/m/test_diag_format.cpp" -o "$W/m/t_fmt"
if "$W/m/t_fmt" >/dev/null 2>&1; then echo "mutacion no detectada: diag_fmt"; exit 1; else echo "PASS mutacion detectada: diag_fmt"; fi
