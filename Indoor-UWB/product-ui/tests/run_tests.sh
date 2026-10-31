#!/usr/bin/env bash
# Banco del carril HA/UI (product-ui). stdlib para los tests base; el test de
# broker real local es OPT-IN (--with-live-broker) porque necesita
# `pip install amqtt paho-mqtt` (€0). Nunca se salta en silencio.
set -euo pipefail
cd "$(dirname "$0")"
for t in test_*.py; do
  echo "== $t"
  python3 "$t"
done
if command -v node >/dev/null && command -v google-chrome >/dev/null; then
  echo "== test_ui_browser.mjs (Chrome headless 390px)"
  node test_ui_browser.mjs
else
  echo "NO EJECUTADO: test de browser (falta node o google-chrome)"
fi
if [[ "${1:-}" == "--with-live-broker" ]]; then
  echo "== live_broker_test.py (broker MQTT real en loopback)"
  python3 live_broker_test.py
else
  echo "NO EJECUTADO a propósito: broker real local. Para correrlo: bash run_tests.sh --with-live-broker"
fi
echo "product-ui tests: todo verde"
