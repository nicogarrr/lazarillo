#!/usr/bin/env bash
# Host tests for the UWB firmware. Needs only g++ (no Arduino, no hardware).
# Usage: ./run_tests.sh            -> test the sketches as they are in the repo
#        SKETCH=<path-to-anchor.ino> ./run_tests.sh   -> test another anchor copy
set -euo pipefail
cd "$(dirname "$0")"
HOST=$(cd ../..; pwd)
ANCHOR_SKETCH="${SKETCH:-$HOST/firmware/anchors/anchor/anchor.ino}"
TAG_SKETCH="$HOST/firmware/tag/uwb_tag/uwb_tag.ino"

awk '/BEGIN HOST-TESTABLE/,/END HOST-TESTABLE/' "$TAG_SKETCH" > tag_helpers.inc
[ -s tag_helpers.inc ] || { echo "no HOST-TESTABLE blocks found in $TAG_SKETCH"; exit 1; }

g++ -std=c++17 -Wall -Wextra -I mock -DSKETCH_FILE="$ANCHOR_SKETCH" test_anchor.cpp -o /tmp/test_anchor
g++ -std=c++17 -Wall -Wextra -I mock test_tag.cpp -o /tmp/test_tag
# JSON budget check with the on-device ArduinoJson version (if available locally)
JSON_INC="/home/sandbox/Arduino/libraries/ArduinoJson/src"
if [ -f "$JSON_INC/ArduinoJson.h" ]; then
    g++ -std=c++17 -Wall -Wextra -I "$JSON_INC" test_json_sizes.cpp -o /tmp/test_json_sizes
    RUN_JSON=1
fi

echo "===== anchor ($ANCHOR_SKETCH) ====="; /tmp/test_anchor
echo "===== tag helpers ====="; /tmp/test_tag
if [ "${RUN_JSON:-0}" = 1 ]; then echo "===== json sizes ====="; /tmp/test_json_sizes; fi
