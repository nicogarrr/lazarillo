#!/usr/bin/env bash
# Compila y corre el test host de LazarilloKalman (sin Arduino ni hardware).
set -euo pipefail
cd "$(dirname "$0")/.."
g++ -O2 -std=c++11 -Wall -Wextra tests/test_host.cpp -o /tmp/lazkalman_test
g++ -O2 -std=c++17 -Wall -Wextra tests/test_host.cpp -o /tmp/lazkalman_test17
/tmp/lazkalman_test
/tmp/lazkalman_test17
echo "LazarilloKalman host tests OK"
