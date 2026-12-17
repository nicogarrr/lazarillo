#!/usr/bin/env bash
# Host only. Never compile with a local sketch's secrets.h, or upload firmware.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
host=$(cd "$here/.." && pwd)
tag=$(cd "$host/../../firmware/tag/uwb_tag" && pwd)
json=${ARDUINOJSON_SRC:-"$HOME/Arduino/libraries/ArduinoJson/src"}
if [[ ! -f "$json/ArduinoJson.h" ]]; then
    echo "Set ARDUINOJSON_SRC to the ArduinoJson 6 src directory" >&2
    exit 2
fi
build=$(mktemp -d "${TMPDIR:-/tmp}/uwb_handover.XXXXXX")
trap 'rm -rf "$build"' EXIT
cp "$tag/uwb_tag.ino" "$tag/sketch_fwd.h" "$build/"
flags=(-std=c++17 -Wall -Wextra -Wno-unused-parameter -O1 -pthread
       -I"$host/mock" -I"$json" -I"$build")
"${CXX:-g++}" "${flags[@]}" "$here/replay.cpp" -o "$build/factory"
"${CXX:-g++}" "${flags[@]}" -DUWB_HANDOVER_PROBE=1 "$here/replay.cpp" -o "$build/probe"
python3 -B "$here/bench.py" "$build/factory" "$build/probe" "$@"
