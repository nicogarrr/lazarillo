#!/usr/bin/env bash
# run_webui_tests.sh - invariantes (python) + mediciones (node) de la web UI.
set -euo pipefail
cd "$(dirname "$0")"
SKETCH="${SKETCH:-../../../firmware/tag/uwb_tag/uwb_tag.ino}"
python3 test_webui.py "$SKETCH"
if command -v node >/dev/null; then
  if command -v google-chrome >/dev/null; then echo "== medicion navegador real (headless) =="; node measure_browser.mjs || true; fi
  echo "== medicion comms (politica de envio /ws) =="; node measure_comms.mjs
  echo "== medicion suavizado cliente (step response) =="; node measure_lerp.mjs
else
  echo "(sin node; se omiten las mediciones)"
fi
