#!/usr/bin/env bash
# One repo, one explicit local entry. Host/compile checks are not hardware proof.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-quick}" in
  quick)
    bash contracts/tests/run_contract_tests.sh
    python3 Indoor-UWB/alerts/tests/test_alerts_policy.py
    bash Indoor-UWB/security/tests/run_tests.sh
    python3 Indoor-UWB/capture/test_capture.py
    python3 Indoor-UWB/hil/test_hil_validate.py
    python3 scripts/test_export_stl.py
    python3 Indoor-UWB/tests/host/eldercare/test_eldercare_rules.py
    python3 Indoor-UWB/tests/host/eldercare/test_eldercare_night.py
    python3 Indoor-UWB/tests/imu/test_imu_contract.py
    python3 Indoor-UWB/tests/imu/test_imu_fusion.py
    bash Indoor-UWB/modules/cir-quality/tests/host/run_tests.sh
    bash Indoor-UWB/modules/anchor-matrix/tests/host/run_tests.sh
    bash Indoor-UWB/LazarilloKalman/tests/run_tests.sh
    cargo test --manifest-path Indoor-UWB/modules/csi/vendor/vitals/Cargo.toml
    (cd Indoor-UWB/tools/scan-room && python3 test_geometry.py && python3 test_zones.py && node test_registration.mjs && node test_ply_header.mjs && node test_casa_tipo.mjs)
    bash Indoor-UWB/tests/mqtt/run_mqtt_tests.sh
    cargo test --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml
    cargo build --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml --bin lazarillo_refine
    bash Indoor-UWB/service/run_service_tests.sh
    (cd Indoor-UWB/tests && python3 host/tuning/test_tuning_bench.py)
    bash Indoor-UWB/product-ui/tests/run_tests.sh
    python3 -m unittest discover -s Indoor-UWB/product -p 'test_*.py'
    python3 Indoor-UWB/tests/sim/houses/test_houses.py
    python3 Indoor-UWB/tests/sim/test_wind_tunnel.py
    python3 Indoor-UWB/tests/sim/test_wind_tunnel_bench.py
    python3 -m unittest discover -s Indoor-UWB/installer -p 'test_*.py'
    python3 apps/lazarilloos/tools/test_qr_provisioning.py
    LAZARILLO_SOLVER="$PWD/Indoor-UWB/modules/csi/fusion/range-constraint/target/debug/lazarillo_refine" python3 -m unittest discover -s Indoor-UWB/modules/fusion -p 'test_*.py'
    ;;
  full)
    # quick ya incluye contracts; no repetirlos.
    bash scripts/test_lazarillo.sh quick
    bash Indoor-UWB/tests/host/run_tests.sh
    bash Indoor-UWB/tests/run_all.sh
    bash Indoor-UWB/tests/host/webui/run_webui_tests.sh
    (cd Indoor-UWB/tools/scan-room && node test_browser.mjs)
    # Replay sintetico completo (sin sensores ni hardware).
    MPLBACKEND=Agg python3 Indoor-UWB/tests/host/test_movement_replay.py
    # Requires pinned cJSON source explicitly. No silent skip.
    test -n "${CJSON_DIR:-}" || { echo 'FAIL: set CJSON_DIR to pinned cJSON1.7.19'; exit 2; }
    make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test host_tests_core
    ;;
  esp32)
    # Solo compile/link Xtensa con toolchain fijo y cacheable. No prueba
    # comportamiento en placa (sin hardware).
    bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh
    ;;
  *) echo 'usage: bash scripts/test_lazarillo.sh quick|full|esp32'; exit 2;;
esac
