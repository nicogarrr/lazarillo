#!/usr/bin/env bash
# run_webui_tests.sh - invariantes (python) + mediciones (node) de la web UI.
set -euo pipefail
cd "$(dirname "$0")"
SKETCH="${SKETCH:-../../../firmware/tag/uwb_tag/uwb_tag.ino}"
python3 test_webui.py "$SKETCH"
python3 test_ws_json.py "$SKETCH"
if command -v node >/dev/null; then
  node test_ui_behavior.mjs "$SKETCH"
  if command -v google-chrome >/dev/null; then
    node test_browser.mjs "$SKETCH"
    MOBILE=1 VW=390 VH=844 node test_browser.mjs "$SKETCH"
  fi
  if command -v google-chrome >/dev/null; then
    echo "== medicion navegador real (headless) =="
    # medicion no bloqueante (depende del timing del navegador), pero un
    # fallo se anuncia en stderr en vez de ocultarse con `|| true`
    node measure_browser.mjs || echo "AVISO: measure_browser.mjs fallo (rc=$?) - medicion no bloqueante, revisar" >&2
  fi
  echo "== medicion comms (politica de envio /ws) =="; node measure_comms.mjs
  echo "== medicion suavizado cliente (step response) =="; node measure_lerp.mjs
else
  echo "(sin node; se omiten las mediciones)"
fi
