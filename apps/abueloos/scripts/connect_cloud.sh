#!/usr/bin/env bash
# Connects AbueloOS on the USB-connected phone to the family's Supabase project.
#
# Reads from .env at the repo root (git-ignored, never committed):
#   ABUELOOS_SUPABASE_URL=https://xxxx.supabase.co
#   ABUELOOS_SUPABASE_ANON_KEY=eyJ...            (Project Settings > API Keys > anon / public)
#   ABUELOOS_ELDER_ID=carmen                    (id of her row in public.elders)
#   ABUELOOS_DEVICE_EMAIL=movil-carmen@...      (Supabase Auth 'device' user, migration 004)
#   ABUELOOS_DEVICE_PASSWORD=...                (its password; without both, legacy mode)
#
# Usage:
#   scripts/connect_cloud.sh            save the three values on the phone and sync once
#   scripts/connect_cloud.sh --clear    remove them (the phone goes back to offline only)
#
# It only sends a broadcast to AbueloOS (already installed): it installs nothing and never
# touches the lock screen PIN. The key is not printed.
set -euo pipefail
export PATH="$(brew --prefix 2>/dev/null || echo /opt/homebrew)/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"
PKG="org.abueloos.os"
RECEIVER="$PKG/.CloudConfigReceiver"

adb get-state >/dev/null 2>&1 || { echo "No phone over USB (adb devices -l)."; exit 1; }
adb shell pm path "$PKG" >/dev/null 2>&1 || { echo "AbueloOS is not installed on this phone."; exit 1; }

if [ "${1:-}" = "--clear" ]; then
  adb shell am broadcast -f 0x20 -n "$RECEIVER" -a "$PKG.CLEAR_CLOUD" | tail -1
  exit 0
fi

# Read one KEY=value line from .env without executing the file. Strips surrounding quotes.
env_value() {
  [ -f "$ENV_FILE" ] || return 0
  { grep -E "^$1=." "$ENV_FILE" || true; } | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//' | tr -d '\r'
}

URL="$(env_value ABUELOOS_SUPABASE_URL)"
KEY="$(env_value ABUELOOS_SUPABASE_ANON_KEY)"
ELDER="$(env_value ABUELOOS_ELDER_ID)"
DEMAIL="$(env_value ABUELOOS_DEVICE_EMAIL)"
DPASS="$(env_value ABUELOOS_DEVICE_PASSWORD)"
URL="${URL%/}"

missing=()
[ -n "$URL" ] || missing+=(ABUELOOS_SUPABASE_URL)
[ -n "$KEY" ] || missing+=(ABUELOOS_SUPABASE_ANON_KEY)
[ -n "$ELDER" ] || missing+=(ABUELOOS_ELDER_ID)
if [ ${#missing[@]} -gt 0 ]; then
  echo "Missing in $ENV_FILE: ${missing[*]} (see README.md, 'Conectar la nube')."
  exit 1
fi

# These go through the phone's shell, so only allow characters that need no quoting there.
[[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || { echo "ABUELOOS_SUPABASE_URL must look like https://xxxx.supabase.co"; exit 1; }
[[ "$KEY" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "ABUELOOS_SUPABASE_ANON_KEY has unexpected characters"; exit 1; }
[[ "$ELDER" =~ ^[a-z0-9_-]{1,40}$ ]] || { echo "ABUELOOS_ELDER_ID must be lowercase letters/digits (e.g. carmen)"; exit 1; }
if [ -n "$DEMAIL" ] || [ -n "$DPASS" ]; then
  [ -n "$DEMAIL" ] && [ -n "$DPASS" ] || { echo "ABUELOOS_DEVICE_EMAIL and ABUELOOS_DEVICE_PASSWORD must both be set (or neither)."; exit 1; }
  [[ "$DEMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || { echo "ABUELOOS_DEVICE_EMAIL does not look like an email"; exit 1; }
  [ ${#DPASS} -ge 6 ] || { echo "ABUELOOS_DEVICE_PASSWORD is too short"; exit 1; }
fi

echo "==> Checking the cloud answers for '$ELDER' with this key..."
AUTH=(-H "apikey: $KEY")
case "$KEY" in eyJ*) AUTH+=(-H "Authorization: Bearer $KEY") ;; esac
RESP="$(curl -s -w '\n%{http_code}' "$URL/rest/v1/elders?id=eq.$ELDER&select=id" "${AUTH[@]}" || true)"
HTTP="$(printf '%s' "$RESP" | tail -1)"
ROWS="$(printf '%s' "$RESP" | sed '$d')"
if [ "$HTTP" != "200" ]; then
  echo "    The cloud answered HTTP $HTTP. Check the URL and key."; exit 1
fi
if [ "$ROWS" = "[]" ]; then
  echo "    No elder '$ELDER' visible: run all the migrations (001, 002, 003) and check the id."; exit 1
fi
echo "    OK"

echo "==> Saving it on the phone..."
adb logcat -c >/dev/null 2>&1 || true
BC=(am broadcast -f 0x20 -n "$RECEIVER" -a "$PKG.SET_CLOUD"
  --es url "$URL" --es key "$KEY" --es elder_id "$ELDER")
if [ -n "$DEMAIL" ]; then
  BC+=(--es email "$DEMAIL" --es password "$DPASS")
fi
adb shell "${BC[@]}" | tail -1

echo "==> First sync (up to 40 s)..."
for _ in $(seq 1 20); do
  line="$(adb logcat -d -s AbueloSync | grep -E 'sync (ok|failed|skipped)' | tail -1 || true)"
  if [ -n "$line" ]; then echo "    $line"; break; fi
  sleep 2
done
[ -n "${line:-}" ] || echo "    No result yet. Watch it with: adb logcat -s AbueloSync"
