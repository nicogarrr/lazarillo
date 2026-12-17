#!/usr/bin/env bash
# Host only. Check both schedulers and run the complete sketch against mocks.
# WROVER build-only equivalent (from repository root, no upload):
# EXTRA_CXXFLAGS=-DUWB_SINGLE_TAG_33MS=1 bash Indoor-UWB/tests/build/compile_esp32.sh
# Only for one isolated TAG_ID=1. See SINGLE_TAG_33MS.md before any bench trial.
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
host="$root/tests/host"
tag="$root/firmware/tag/uwb_tag"
json=${ARDUINOJSON_SRC:-"$HOME/Arduino/libraries/ArduinoJson/src"}
if [[ ! -f "$json/ArduinoJson.h" ]]; then
    echo "Set ARDUINOJSON_SRC to the ArduinoJson 6 src directory" >&2
    exit 2
fi
w=$(mktemp -d "${TMPDIR:-/tmp}/uwb_single.XXXXXX")
trap 'rm -rf "$w"' EXIT
# Never include a real deployment's secrets.h.
cp "$tag/uwb_tag.ino" "$tag/sketch_fwd.h" "$w/"
flags=(-std=c++17 -O1 -pthread -I"$host/mock" -I"$json" -I"$w"
       -DSKETCH_FILE="$w/uwb_tag.ino")
cat > "$w/check.cpp" <<'CPP'
#define main run_full_tag_tests
#include "test_tag_full.cpp"
#undef main

static_assert(TAG_ID == 1 && TDMA_SLOT_DURATION_MS == 33, "requires factory tag and slot");
static_assert(TDMA_NUM_TAGS == EXPECT_SLOTS && TDMA_CYCLE_MS == 33 * EXPECT_SLOTS,
              "profile did not select the expected cycle");

int main() {
    // Count opportunities, NOT received positions, for 66 virtual seconds.
    uint64_t last = UINT64_MAX;
    unsigned sweeps = 0;
    for (uint64_t t = 0; t < 66000; ++t) {
        if (tdmaSweepDue(true, tdmaTimeInCycleFromMs(t), TAG_ID,
                         tdmaCycleIndexFromMs(t), &last)) ++sweeps;
    }
    if (sweeps != 2000 / EXPECT_SLOTS) return 1;
    printf("PASS %u scheduled sweeps / 66 s, cycle %lu ms\n", sweeps, TDMA_CYCLE_MS);
    return run_full_tag_tests();
}
CPP
for slots in 2 1; do
    opts=()
    if [[ $slots = 1 ]]; then opts=(-DUWB_SINGLE_TAG_33MS=1); fi
    "${CXX:-g++}" "${flags[@]}" -I"$host" -DEXPECT_SLOTS="$slots" "${opts[@]}" \
        "$w/check.cpp" -o "$w/check"
    "$w/check"
done

if "${CXX:-g++}" "${flags[@]}" -DUWB_SINGLE_TAG_33MS=2 -fsyntax-only \
        "$host/test_tag_full.cpp" > "$w/error" 2>&1; then
    echo "FAIL: invalid profile accepted" >&2
    exit 1
fi
grep -Fq 'UWB_SINGLE_TAG_33MS must be 0 or 1' "$w/error" || { cat "$w/error"; exit 1; }
echo "PASS invalid profile rejected"

# A second tag built with the solo profile must not compile. The normal
# TAG_ID range assertion must reject it, not an unrelated compiler error.
sed -E 's/^#define TAG_ID 1[[:space:]]*$/#define TAG_ID 2/' "$tag/uwb_tag.ino" > "$w/uwb_tag.ino"
if "${CXX:-g++}" "${flags[@]}" -DUWB_SINGLE_TAG_33MS=1 -fsyntax-only \
        "$host/test_tag_full.cpp" > "$w/error" 2>&1; then
    echo "FAIL: TAG_ID=2 accepted in the single-tag profile" >&2
    exit 1
fi
grep -Fq 'TAG_ID must be in 1..TDMA_NUM_TAGS' "$w/error" || { cat "$w/error"; exit 1; }
echo "PASS TAG_ID=2 rejected by the single-tag profile"
