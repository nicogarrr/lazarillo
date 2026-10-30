#!/usr/bin/env bash
# Banco MQTT/HA simulado: sin red, sin broker real, sin dependencias externas
# (solo la stdlib de python3). Codigo de salida != 0 si falla algo.
set -euo pipefail
cd "$(dirname "$0")"
for t in test_*.py; do
  echo "== $t"
  python3 "$t"
done
echo "run_mqtt_tests: todo verde"
