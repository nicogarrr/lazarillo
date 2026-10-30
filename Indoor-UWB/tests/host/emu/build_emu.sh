#!/usr/bin/env bash
# build_emu.sh - genera los cores (AFTER=firmware actual, BEFORE=snapshot
# pre-ronda-3) y compila los tests del emulador. Llamado desde run_all.sh.
set -euo pipefail
cd "$(dirname "$0")/../.."   # tests/
mkdir -p generated
TAG_INO="${TAG_INO:-../firmware/tag/uwb_tag/uwb_tag.ino}"   # variante A/B
ANCHOR_INO="${ANCHOR_INO:-../firmware/anchors/anchor/anchor.ino}"
python3 host/extract_core.py "$TAG_INO" generated/tagA_core_raw.cpp >/dev/null
EXTRACT_SKIP_MISSING=refineGaussNewton,registerAnchorFailure,applySoftLimits,selectKalmanZInput,floorFixRestorePz python3 host/extract_core.py host/emu/firmware_pre_r3/uwb_tag.ino generated/tagB_core_raw.cpp >/dev/null
sed 's/namespace tag /namespace tagA /' generated/tagA_core_raw.cpp > generated/tagA_core.cpp
sed 's/namespace tag /namespace tagB /' generated/tagB_core_raw.cpp > generated/tagB_core.cpp
cp generated/tagA_core_raw.cpp generated/tag_core.cpp
for i in $(seq 1 14); do sed "s/namespace tag /namespace tagT$i /" generated/tagA_core_raw.cpp > generated/tagT${i}_core.cpp; done
# Guardia (carril 8): si el formato de extraccion cambia, un sed sin match es
# un NO-OP SILENCIOSO y el A/B BEFORE/AFTER compararia tag contra tag (mismo
# namespace o dos copias identicas) sin que nada falle. Falla en voz alta.
for ns in tagA tagB $(seq -f 'tagT%.0f' 1 14); do
  f="generated/${ns}_core.cpp"
  grep -q "^namespace $ns {" "$f" || { echo "FAIL build_emu: 'namespace $ns' no aplicado en $f (cambio el formato de extraccion?)"; exit 1; }
done
python3 host/emu/gen_anchor_node.py "$ANCHOR_INO" host/emu/anchor_node.h
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/test_emu.cpp -o generated/emu_tests
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/scenarios.cpp -o generated/emu_scenarios
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/multitag.cpp -o generated/emu_multitag
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_fall.cpp -o generated/emu_fall
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_fall2.cpp -o generated/emu_fall2
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/emu_replay.cpp -o generated/emu_replay
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/test_outlier_sign.cpp -o generated/test_outlier_sign
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/stage_loss.cpp -o generated/emu_stage_loss
g++ -O2 -std=c++17 -Igenerated -Ihost/emu host/emu/crosstalk.cpp -o generated/emu_crosstalk
