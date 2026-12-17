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
awk '/^bool DW3000Class::ds_sendRTInfo\(/,/^}/; /^void DW3000Class::setMode\(/,/^}/; /^uint32_t DW3000Class::write\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/rtinfo_real.inc"
cp ../../DW3000/src/DW3000Constants.h "$W/"
awk '/^uint8_t DW3000Class::read8bit\(/,/^}/; /^void DW3000Class::setBit\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/bit_real.inc"
awk '/^double DW3000Class::getSignalStrength\(/,/^}/; /^double DW3000Class::getFirstPathSignalStrength\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/rssi_real.inc"
awk '/int xtrim_value = readOTP/{f=1} f{print} f&&/write\(FS_CTRL_REG, 0x14, xtrim_value\)/{exit}' "$LIB" > "$W/xtrim_real.inc"
awk '/^void DW3000Class::setFrameLength\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/framelen_real.inc"
awk '/^unsigned long long DW3000Class::readRXTimestamp\(/,/^}/; /^unsigned long long DW3000Class::readTXTimestamp\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/ts_real.inc"
cp ../../DW3000/src/DW3000Constants.h "$W/pll_constants.inc"
awk '/^void DW3000Class::writeSysConfig\(/,/^}/' "$LIB" | sed 's/DW3000Class:://' > "$W/pll_lock_real.inc"
awk '/PLL_CFG to 0x1F3C/,/PLL_CAL config/' "$LIB" > "$W/pll_real.inc"
[ -s "$W/pll_real.inc" ] || { echo "PLL_CFG/PLL_CAL writes not found in lib"; exit 1; }
for n in antenna_write spi_frames rtinfo_wire setbit rssi_inf init_framelen pll_cal timestamp_snapshot; do
 cp "test_$n.cpp" "$W/"
 g++ -O2 -std=gnu++17 -I"$W" "$W/test_$n.cpp" -o "$W/test_$n"
 "$W/test_$n"
done
mkdir "$W/mut"
cp "$W/"*.inc "$W/"*.cpp "$W/DW3000Constants.h" "$W/mut/"
# Break each RTInfo word separately, keeping SPI framing untouched.
for field in t_roundB t_replyB; do
 sed "s/$field, 4);/$field);/" "$W/rtinfo_real.inc" > "$W/mut/rtinfo_real.inc"
 ! cmp -s "$W/rtinfo_real.inc" "$W/mut/rtinfo_real.inc" || { echo "mutation no-op: $field"; exit 1; }
 g++ -O2 -std=gnu++17 -I"$W/mut" "$W/mut/test_rtinfo_wire.cpp" -o "$W/mut/test_rtinfo_wire"
 if "$W/mut/test_rtinfo_wire" >/dev/null 2>&1; then echo "mutation not detected: $field"; exit 1; fi
 echo "PASS mutation detected: $field"
done
sed -i 's/, 2);/);/' "$W/mut/antdelay_real.inc"
sed -i 's/header_size + payload_bytes, 0)/2 + payload_bytes, 0)/' "$W/mut/spi_real.inc"
sed -i 's/read(base, sub) \& 0xFF/read(base, sub) >> 24/' "$W/mut/bit_real.inc"
sed -i '/PAC_val == 0/d' "$W/mut/rssi_real.inc"
sed -i 's/ \& 0x3F;/;/' "$W/mut/xtrim_real.inc"
sed -i 's/tmp_cfg, 4);/tmp_cfg);/' "$W/mut/framelen_real.inc"
sed -i 's/if (ts_high2 == ts_high)/if (true)/' "$W/mut/ts_real.inc"
sed -i 's/0x09, 0x08, 0x81/0x09, 0x80, 0x81/' "$W/mut/pll_real.inc"
sed -i '/sub > 0x7F/,/^    }$/d' "$W/mut/spi_real.inc"
for pair in antenna_write:antdelay spi_frames:spi setbit:bit rssi_inf:rssi init_framelen:xtrim init_framelen:framelen pll_cal:pll timestamp_snapshot:ts; do
 n=${pair%:*}; inc=${pair#*:}
 ! cmp -s "$W/${inc}_real.inc" "$W/mut/${inc}_real.inc" || { echo "mutation no-op: $n"; exit 1; }
 g++ -O2 -std=gnu++17 -I"$W/mut" "$W/mut/test_$n.cpp" -o "$W/mut/test_$n"
 if "$W/mut/test_$n" >/dev/null 2>&1; then echo "mutation not detected: $n"; exit 1; fi
 echo "PASS mutation detected: $n"
done
