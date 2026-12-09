#!/usr/bin/env bash
# run_webui_tests.sh - invariantes (python) + mediciones (node) de la web UI.
# Node y Chrome son obligatorios por defecto: si faltan, el banco FALLA.
# Opt-out explicito (solo para entornos sin navegador): ALLOW_SKIP_BROWSER=1.
set -euo pipefail
cd "$(dirname "$0")"
SKETCH="${SKETCH:-../../../firmware/tag/uwb_tag/uwb_tag.ino}"
python3 test_webui.py "$SKETCH"
python3 test_ws_json.py "$SKETCH"

if ! command -v node >/dev/null; then
  if [ "${ALLOW_SKIP_BROWSER:-0}" = "1" ]; then
    echo "AVISO: sin node; tests Node de webui omitidos por ALLOW_SKIP_BROWSER=1" >&2
    exit 0
  fi
  echo "FAIL: falta node (tests de webui); exporta ALLOW_SKIP_BROWSER=1 solo para omitirlos de forma explicita" >&2
  exit 1
fi

node test_ui_behavior.mjs "$SKETCH"

if command -v google-chrome >/dev/null; then
  node test_browser.mjs "$SKETCH"
  MOBILE=1 VW=390 VH=844 node test_browser.mjs "$SKETCH"
  echo "== medicion navegador real (headless) =="
  # medicion no bloqueante (depende del timing del navegador), pero un
  # fallo se anuncia en stderr en vez de ocultarse con `|| true`
  node measure_browser.mjs || echo "AVISO: measure_browser.mjs fallo (rc=$?) - medicion no bloqueante, revisar" >&2
elif [ "${ALLOW_SKIP_BROWSER:-0}" = "1" ]; then
  echo "AVISO: sin google-chrome; test_browser/measure_browser omitidos por ALLOW_SKIP_BROWSER=1" >&2
else
  echo "FAIL: falta google-chrome (tests de navegador); exporta ALLOW_SKIP_BROWSER=1 solo para omitirlos de forma explicita" >&2
  exit 1
fi

echo "== medicion comms (politica de envio /ws) =="; node measure_comms.mjs
echo "== medicion suavizado cliente (step response) =="; node measure_lerp.mjs
