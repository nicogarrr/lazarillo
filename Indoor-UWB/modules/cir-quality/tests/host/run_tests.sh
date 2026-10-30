#!/usr/bin/env bash
# Host tests del modulo cir-quality: solo g++, sin Arduino ni hardware.
set -euo pipefail
cd "$(dirname "$0")"
BUILDDIR=$(mktemp -d "${TMPDIR:-/tmp}/cir_quality_tests.XXXXXX")
trap 'rm -rf "$BUILDDIR"' EXIT
g++ -std=c++17 -Wall -Wextra -O2 test_cir_quality.cpp -o "$BUILDDIR/test_cir_quality"
"$BUILDDIR/test_cir_quality"
