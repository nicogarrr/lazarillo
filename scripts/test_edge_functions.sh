#!/usr/bin/env bash
# Banco unico de Edge Functions (fetch simulado, sin red ni Supabase real).
# Es el comando que debe llamar la CI: hoy ci.yml solo corre push-dispatch
# porque el token no tiene scope workflow para tocar .github/workflows;
# cuando lo tenga, el paso de ci.yml se sustituye por este script y los
# bancos quedan cableados de una vez (ver docs/CI.md).
#
#   bash scripts/test_edge_functions.sh
#
# Requiere Node >= 22 (type stripping). Si hay Deno, family-join/device-claim
# corren con el ejecutor real (`deno test`); sin Deno corren con el runner
# Node con shim (supabase/functions/test_node.mjs), nunca se omiten en
# silencio. REQUIRE_DENO=1 exige Deno real y falla si falta: es el modo de
# verificacion tras scripts/bootstrap_toolchain.sh deno, para que el shim
# no pueda pasar por evidencia de Deno.
set -euo pipefail
cd "$(dirname "$0")/.."

command -v node >/dev/null 2>&1 || { echo "ERROR: falta node >= 22 en PATH" >&2; exit 1; }

echo "== push-dispatch (Node, fetch simulado)"
node --experimental-strip-types supabase/functions/push-dispatch/test.mjs

echo "== escalado: evals de politica + worker claim (Node, fetch simulado)"
node --experimental-strip-types supabase/functions/push-dispatch/escalation.test.mjs
node --experimental-strip-types supabase/functions/escalation-worker/test.mjs

echo "== retention-worker: huerfanos Storage + retencion tras flag (Node, fetch simulado)"
node --experimental-strip-types supabase/functions/retention-worker/test.mjs

echo "== emtusa-bus (Node, fetch simulado)"
node --experimental-strip-types supabase/functions/emtusa-bus/test.mjs

echo "== family-join + device-claim (tests Deno)"
if command -v deno >/dev/null 2>&1; then
  (cd supabase/functions && deno test --allow-env family-join/test.ts device-claim/test.ts)
elif [ "${REQUIRE_DENO:-0}" = "1" ]; then
  echo "FAIL: REQUIRE_DENO=1 y no hay deno en PATH (bash scripts/bootstrap_toolchain.sh deno)" >&2
  exit 1
else
  echo "sin Deno en PATH: runner Node con shim (mismos casos test.ts)"
  node --experimental-strip-types supabase/functions/test_node.mjs
fi

echo "Edge Functions: todos los bancos OK"
