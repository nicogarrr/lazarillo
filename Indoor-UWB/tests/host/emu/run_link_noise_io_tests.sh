#!/usr/bin/env bash
# Prueba del lector estricto de ruido por enlace. Desde tests/: bash host/emu/run_link_noise_io_tests.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p generated
g++ -O2 -std=c++17 -Wall -Wextra -Ihost/emu host/emu/test_link_noise_io.cpp -o generated/test_link_noise_io
./generated/test_link_noise_io
