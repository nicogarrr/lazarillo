#!/usr/bin/env bash
# Test de device_owner_check.sh con adb simulado: volcados de dumpsys
# device_policy reales en forma y el comportamiento esperado de la comprobación.
# Uso: bash scripts/test_device_owner_check.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PKG="org.lazarillo.os"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"

# adb simulado: vuelca el fichero que el test haya puesto en $DUMP_FILE.
cat > "$TMP/bin/adb" <<'STUB'
#!/usr/bin/env bash
if [ "$1" = "shell" ] && [ "$2" = "dumpsys" ] && [ "$3" = "device_policy" ]; then
  cat "$DUMP_FILE"
  exit 0
fi
echo "adb stub: llamada no prevista: $*" >&2
exit 1
STUB
chmod +x "$TMP/bin/adb"
export PATH="$TMP/bin:$PATH"

source "$HERE/device_owner_check.sh"

pass=0; fail=0
check() { # <nombre> <esperado:0|1>
  local name="$1" want="$2" got=0
  device_owner_activo "$PKG" || got=$?
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $name";
  else fail=$((fail+1)); echo "FALLO $name (esperado $want, obtenido $got)"; fi
}

# 1. Device Owner correcto: admin de LazarilloOS en la sección «Device Owner».
cat > "$TMP/dump1" <<'D1'
Current Device Policy Manager state:
  Device Owner: 
    admin=ComponentInfo{org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver}
    UserHandle: 0
    isAffiliated: true
  Enabled Admins (User 0):
D1
export DUMP_FILE="$TMP/dump1"
check "owner correcto" 0

# 2. Sin Device Owner: no hay sección que lo declare.
cat > "$TMP/dump2" <<'D2'
Current Device Policy Manager state:
  Enabled Admins (User 0):
    com.android.settings/com.android.settings.AdminReceiver
D2
export DUMP_FILE="$TMP/dump2"
check "sin device owner" 1

# 3. El falso positivo original: $PKG aparece FUERA de la sección «Device Owner»
#    (app con permisos especiales) y el owner es de otra app o no existe.
cat > "$TMP/dump3" <<'D3'
Current Device Policy Manager state:
  Enabled Admins (User 0):
    com.otra.app/com.otra.app.AdminReceiver
  Apps with special access:
    admin=ComponentInfo{org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver}
D3
export DUMP_FILE="$TMP/dump3"
check "PKG fuera de la seccion (falso positivo)" 1

# 4. Regresión SIGPIPE/pipefail: volcado grande con la coincidencia al principio.
#    Con grep -q bajo pipefail esto se leía como "no es owner".
{
  echo "Current Device Policy Manager state:"
  echo "  Device Owner: "
  echo "    admin=ComponentInfo{org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver}"
  i=0; while [ $i -lt 5000 ]; do echo "  relleno $i"; i=$((i+1)); done
} > "$TMP/dump4"
export DUMP_FILE="$TMP/dump4"
check "volcado grande, coincidencia temprana (sin SIGPIPE)" 0

echo ""
echo "$pass ok, $fail fallos"
[ "$fail" = 0 ]
