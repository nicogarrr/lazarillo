# Comprobación de Device Owner compartida por provision_phone.sh y
# add_google_account.sh (se carga con source; no ejecutar directamente).
#
# Solo cuenta la sección «Device Owner» del volcado: $PKG también aparece en
# otras partes (p. ej. como app con permisos especiales) y un grep sobre todo
# el volcado da un falso positivo que se salta el set-device-owner y deja el
# quiosco sin activar. Y sin grep -q en la tubería: sale en la primera
# coincidencia y, con pipefail, el SIGPIPE del primer grep se leería como
# "no es owner".
device_owner_activo() {
  local pkg="$1"
  local dump
  dump="$(adb shell dumpsys device_policy 2>/dev/null || true)"
  grep -A3 "Device Owner" <<<"$dump" | grep "admin=ComponentInfo{$pkg/" >/dev/null
}
