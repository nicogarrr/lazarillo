#!/bin/bash
# run_bias_tv_tests.sh - tests del diagnostico de deriva de bias [simulado/host]
set -eu
cd "$(dirname "$0")/../.."
mkdir -p generated
g++ -O2 -std=c++17 -Wall -Wextra -Ihost/emu host/emu/test_bias_tv_truth.cpp -o generated/test_bias_tv_truth
./generated/test_bias_tv_truth
python3 host/emu/test_bias_tv_diag.py
