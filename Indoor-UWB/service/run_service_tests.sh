#!/usr/bin/env bash
# Tests del servicio en vivo (brecha 2). Todo simulado en loopback/proceso.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest discover -s . -p 'test_*.py' -v
