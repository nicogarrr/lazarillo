#!/usr/bin/env bash
# Banco del carril HA/UI (product-ui). stdlib para los tests base; el test de
# broker real local es OPT-IN (--with-live-broker) porque necesita
# `pip install amqtt paho-mqtt` (€0). Nunca se salta en silencio.
# El test de navegador exige node + Chrome (google-chrome en PATH o
# CHROME_BIN, p. ej. el Chrome for Testing de scripts/bootstrap_toolchain.sh);
# sin ellos FALLA, salvo opt-out explicito con ALLOW_SKIP_BROWSER=1.
set -euo pipefail
cd "$(dirname "$0")"
for t in test_*.py; do
  echo "== $t"
  python3 "$t"
done
CHROME_BIN="${CHROME_BIN:-google-chrome}"; export CHROME_BIN
if command -v node >/dev/null && command -v "$CHROME_BIN" >/dev/null; then
  echo "== test_ui_browser.mjs (Chrome headless 390px)"
  node test_ui_browser.mjs
elif [ "${ALLOW_SKIP_BROWSER:-0}" = "1" ]; then
  echo "AVISO: test de browser omitido (falta node o google-chrome) por ALLOW_SKIP_BROWSER=1" >&2
else
  echo "FAIL: test de browser requiere node y Chrome (google-chrome o CHROME_BIN); exporta ALLOW_SKIP_BROWSER=1 solo para omitirlo de forma explicita" >&2
  exit 1
fi
if [[ "${1:-}" == "--with-live-broker" ]]; then
  echo "== live_broker_test.py (broker MQTT real en loopback)"
  python3 live_broker_test.py
else
  echo "NO EJECUTADO a propósito: broker real local. Para correrlo: bash run_tests.sh --with-live-broker"
fi
echo "product-ui tests: todo verde"
