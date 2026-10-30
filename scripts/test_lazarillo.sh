#!/usr/bin/env bash
# One repo, one explicit local entry. Host/compile checks are not hardware proof.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-quick}" in
  quick)
    (cd Indoor-UWB/tools/scan-room && python3 test_geometry.py && python3 test_zones.py && node test_registration.mjs)
    bash Indoor-UWB/tests/mqtt/run_mqtt_tests.sh
    cargo test --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml
    ;;
  full)
    bash scripts/test_lazarillo.sh quick
    bash Indoor-UWB/tests/host/run_tests.sh
    bash Indoor-UWB/tests/run_all.sh
    bash Indoor-UWB/tests/host/webui/run_webui_tests.sh
    (cd Indoor-UWB/tools/scan-room && node test_browser.mjs)
    # Requires pinned cJSON source explicitly. No silent skip.
    test -n "${CJSON_DIR:-}" || { echo 'FAIL: set CJSON_DIR to pinned cJSON1.7.19'; exit 2; }
    make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test host_tests_core
    ;;
  *) echo 'usage: bash scripts/test_lazarillo.sh quick|full'; exit 2;;
esac
