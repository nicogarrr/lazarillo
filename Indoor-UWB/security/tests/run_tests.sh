#!/usr/bin/env bash
# Banco del módulo de seguridad: stdlib, sin red, sin broker real, €0.
# Código de salida != 0 si falla algo.
set -euo pipefail
cd "$(dirname "$0")"
for t in test_*.py; do
  echo "== $t"
  python3 "$t"
done
# El escáner anti-secretos también se ejecuta sobre el propio módulo.
echo "== escáner sobre Indoor-UWB/security"
python3 ../secretos.py "$(cd .. && pwd)"
echo "run_tests (security): todo verde"
