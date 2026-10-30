#!/usr/bin/env bash
# run_slot_capacity.sh [carril 5] - compila y corre el test de capacidad del
# slot de 16 ms (slot_capacity.cpp). Requiere los cores generados; los
# regenera con build_emu.sh para ser autocontenido.
set -euo pipefail
cd "$(dirname "$0")/../.."   # tests/
bash host/emu/build_emu.sh
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/slot_capacity.cpp -o generated/emu_slot_capacity
./generated/emu_slot_capacity
