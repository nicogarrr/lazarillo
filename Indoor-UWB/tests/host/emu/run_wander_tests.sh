#!/usr/bin/env bash
# run_wander_tests.sh - tests del wander de reloj. Requiere build_emu.sh previo.
# 1) test_wander (unitario)  2) OFF == sin variable  3) ON con parametros cero == OFF
# 4) ON con RW extremo CAMBIA la salida (el wander esta cableado)
set -euo pipefail
cd "$(dirname "$0")/../.."
BUILD=$(mktemp -d "${TMPDIR:-/tmp}/uwb_wander.XXXXXX")
trap 'rm -rf "$BUILD"' EXIT
g++ -O2 -std=c++17 -Ihost/emu host/emu/test_wander.cpp -o "$BUILD/test_wander" && "$BUILD/test_wander"
run() { env "$@" UWB_PPM_MAX=40 ./generated/emu_scenarios 2>&1; }
A=$(run); B=$(run UWB_WANDER=0)
[ "$A" = "$B" ] && echo "OK: UWB_WANDER=0 identico a sin variable" || { echo "FALLO: OFF difiere"; exit 1; }
C=$(run UWB_WANDER=1 UWB_WANDER_RW_PPM_SQRTS=0)
[ "$A" = "$C" ] && echo "OK: wander ON con parametros cero identico a OFF" || { echo "FALLO: ON con ceros difiere"; exit 1; }
# con wander extremo los umbrales de regresion de emu_scenarios se rompen a
# proposito (es el caso que se fuerza); aqui solo se compara la SALIDA, asi que
# se tolera rc!=0 en este run concreto. Los runs A/B/C siguen fail-closed.
D=$(run UWB_WANDER=1 UWB_WANDER_RW_PPM_SQRTS=20000 || true)
[ "$A" != "$D" ] && echo "OK: wander extremo cambia la salida (cableado)" || { echo "FALLO: wander extremo sin efecto"; exit 1; }
echo "WANDER REGRESION: TODOS OK"
