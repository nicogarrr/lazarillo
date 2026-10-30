#!/bin/bash
# [SIMULADO] extrae isLikelyNLOS/rangingQuality REALES del sketch y compila el banco
set -e; cd "$(dirname "$0")/.."; mkdir -p generated
S=../firmware/tag/uwb_tag/uwb_tag.ino
{ echo '#pragma once'; awk '/^#define NLOS_MARGIN_DB/{f=1} f{print} f&&/^static float rangingQuality/{g=1} g&&/^}/{exit}' $S; } > generated/nlos_extract.h
grep -q "rangingQuality" generated/nlos_extract.h
g++ -O2 -std=c++17 -Igenerated host/sim_nlos_decision.cpp -o generated/sim_nlos_decision && ./generated/sim_nlos_decision
