#!/usr/bin/env bash
# Host tests del modulo anchor-matrix: solo g++, sin Arduino ni hardware.
set -euo pipefail
cd "$(dirname "$0")"
BUILDDIR=$(mktemp -d "${TMPDIR:-/tmp}/anchor_matrix_tests.XXXXXX")
trap 'rm -rf "$BUILDDIR"' EXIT
g++ -std=c++17 -Wall -Wextra -O2 test_anchor_matrix.cpp -o "$BUILDDIR/test_anchor_matrix"
"$BUILDDIR/test_anchor_matrix"
