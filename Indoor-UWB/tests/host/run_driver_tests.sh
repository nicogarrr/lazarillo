#!/usr/bin/env bash
# Extract actual library functions, test SPI/register model and mutation guards.
# Host simulation only. Does not validate chip behavior/RF.
set -euo pipefail
cd "$(dirname "$0")"
W=$(mktemp -d "${TMPDIR:-/tmp}/uwb_driver.XXXXXX")
trap 'rm -rf "$W"' EXIT
LIB=../../DW3000/src/DW3000.cpp
awk '/^void DW3000Class::setTXAntennaDelay\(/,/^}/; /^void DW3000Class::setRXAntennaDelay\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/antdelay_real.inc"
awk '/^unsigned int DW3000Class::countBits\(/,/^}/; /^uint32_t DW3000Class::sendBytes\(/,/^}/; /^uint32_t DW3000Class::readOrWriteFullAddress\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/spi_real.inc"
awk '/^uint8_t DW3000Class::read8bit\(/,/^}/; /^void DW3000Class::setBit\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/bit_real.inc"
for n in antenna_write spi_frames setbit; do
 cp "test_$n.cpp" "$W/"
 g++ -O2 -std=gnu++17 -I"$W" "$W/test_$n.cpp" -o "$W/test_$n"
 "$W/test_$n"
done
mkdir "$W/mut"
cp "$W/"*.inc "$W/"*.cpp "$W/mut/"
sed -i 's/, 2);/);/' "$W/mut/antdelay_real.inc"
sed -i 's/header_size + payload_bytes, 0)/2 + payload_bytes, 0)/' "$W/mut/spi_real.inc"
sed -i 's/read(base, sub) \& 0xFF/read(base, sub) >> 24/' "$W/mut/bit_real.inc"
for pair in antenna_write:antdelay spi_frames:spi setbit:bit; do
 n=${pair%:*}; inc=${pair#*:}
 ! cmp -s "$W/${inc}_real.inc" "$W/mut/${inc}_real.inc" || { echo "mutation no-op: $n"; exit 1; }
 g++ -O2 -std=gnu++17 -I"$W/mut" "$W/mut/test_$n.cpp" -o "$W/mut/test_$n"
 if "$W/mut/test_$n" >/dev/null 2>&1; then echo "mutation not detected: $n"; exit 1; fi
 echo "PASS mutation detected: $n"
done
