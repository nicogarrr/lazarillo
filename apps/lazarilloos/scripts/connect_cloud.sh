#!/usr/bin/env bash
# Connects LazarilloOS on the USB-connected phone to the family's Supabase project.
#
# Reads from .env at the repo root (git-ignored, never committed):
#   LAZARILLO_SUPABASE_URL=https://xxxx.supabase.co
#   LAZARILLO_SUPABASE_ANON_KEY=eyJ...            (Project Settings > API Keys > anon / public)
#   LAZARILLO_ELDER_ID=carmen-a1b2c3             (id of her row in public.elders, from the family app)
#   LAZARILLO_ELDER_NAME=Carmen                  (her name; saved on the phone so it
#                                                never shows the generic placeholder)
#   LAZARILLO_FAMILY_PIN=1234                    (optional: technical panel PIN, 4-8 digits)
#   LAZARILLO_DEVICE_EMAIL=...                   (optional: the phone's own Supabase Auth user)
#   LAZARILLO_DEVICE_PASSWORD=...                (optional: its password)
#   LAZARILLO_DEVICE_CLAIM_CODE=abcdef12         (one-time link code; the family admin gets it
#                                                with rpc/lazarillo_device_invite, migration 010;
#                                                redeemed via Edge Function device-claim, 10/h)
#   LAZARILLO_BAND_MAC=AA:BB:CC:DD:EE:FF         (optional: bracelet BLE MAC; without it the
#                                                band bridge stays inactive)
#   LAZARILLO_ALERT_WEBHOOK_URL=https://...      (optional: real alert channel, HTTPS webhook)
#   LAZARILLO_ALERT_WEBHOOK_TOKEN=...            (optional: bearer for the webhook/ntfy)
#   LAZARILLO_ALERT_NTFY_TOPIC=...               (optional: ntfy topic; the real channel today;
#                                                FCM/APNs still pending credentials)
#
# Since migrations 004+010 the anon key alone reads NOTHING. This script closes
# the whole circle from the family computer (audit 9 dic, C4):
#   1. If there are no device credentials in .env it CREATES the phone's Auth
#      user (signup with the anon key) and saves email+password in .env.
#   2. It logs in as that user and checks the cloud with the DEVICE session,
#      never with the anon key.
#   3. If the elder is not visible yet and LAZARILLO_DEVICE_CLAIM_CODE is set,
#      it redeems it through the device-claim Edge Function (rate limit 10/h):
#      the user joins the family with role 'device' and the code is consumed.
#   4. It saves everything on the phone (broadcast to CloudConfigReceiver).
#
# Usage:
#   scripts/connect_cloud.sh            create/link the device user, save on the phone and sync once
#   scripts/connect_cloud.sh --clear    remove the cloud config (the phone goes back to offline only)
#
# It only sends a broadcast to LazarilloOS (already installed): it installs nothing and never
# touches the lock screen PIN. Passwords and tokens are never printed.
# NOTE: provision_phone.sh disables ADB at the end (opt-out LAZARILLO_KEEP_ADB=1); to use
# this script later, re-enable USB debugging first from the maintenance window.
set -euo pipefail
export PATH="$(brew --prefix 2>/dev/null || echo /opt/homebrew)/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"
PKG="org.lazarillo.os"
RECEIVER="$PKG/.CloudConfigReceiver"

adb get-state >/dev/null 2>&1 || { echo "No phone over USB (adb devices -l)."; exit 1; }
adb shell pm path "$PKG" >/dev/null 2>&1 || { echo "LazarilloOS is not installed on this phone."; exit 1; }

if [ "${1:-}" = "--clear" ]; then
  adb shell am broadcast -f 0x20 -n "$RECEIVER" -a "$PKG.CLEAR_CLOUD" | tail -1
  exit 0
fi

# Read one KEY=value line from .env without executing the file. Strips surrounding quotes.
env_value() {
  [ -f "$ENV_FILE" ] || return 0
  { grep -E "^$1=." "$ENV_FILE" || true; } | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//' | tr -d '\r'
}

URL="$(env_value LAZARILLO_SUPABASE_URL)"
KEY="$(env_value LAZARILLO_SUPABASE_ANON_KEY)"
ELDER="$(env_value LAZARILLO_ELDER_ID)"
NAME="$(env_value LAZARILLO_ELDER_NAME)"
FPIN="$(env_value LAZARILLO_FAMILY_PIN)"
DEMAIL="$(env_value LAZARILLO_DEVICE_EMAIL)"
DPASS="$(env_value LAZARILLO_DEVICE_PASSWORD)"
CLAIM="$(env_value LAZARILLO_DEVICE_CLAIM_CODE)"
BAND_MAC="$(env_value LAZARILLO_BAND_MAC)"
WEBHOOK_URL="$(env_value LAZARILLO_ALERT_WEBHOOK_URL)"
WEBHOOK_TOKEN="$(env_value LAZARILLO_ALERT_WEBHOOK_TOKEN)"
NTFY_TOPIC="$(env_value LAZARILLO_ALERT_NTFY_TOPIC)"
URL="${URL%/}"

missing=()
[ -n "$URL" ] || missing+=(LAZARILLO_SUPABASE_URL)
[ -n "$KEY" ] || missing+=(LAZARILLO_SUPABASE_ANON_KEY)
[ -n "$ELDER" ] || missing+=(LAZARILLO_ELDER_ID)
[ -n "$NAME" ] || missing+=(LAZARILLO_ELDER_NAME)
if [ ${#missing[@]} -gt 0 ]; then
  echo "Missing in $ENV_FILE: ${missing[*]} (see README.md, 'Conectar la nube')."
  exit 1
fi

# These go through the phone's shell, so only allow characters that need no quoting there.
[[ "$URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || { echo "LAZARILLO_SUPABASE_URL must look like https://xxxx.supabase.co"; exit 1; }
[[ "$KEY" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "LAZARILLO_SUPABASE_ANON_KEY has unexpected characters"; exit 1; }
[[ "$ELDER" =~ ^[a-z0-9_-]{1,40}$ ]] || { echo "LAZARILLO_ELDER_ID must be lowercase letters/digits (the id the family app shows)"; exit 1; }
# The name reaches the phone through the device shell: no quote characters,
# and it goes wrapped in single quotes so spaces and accents survive.
[[ ${#NAME} -ge 2 && ${#NAME} -le 60 && ! "$NAME" =~ [\'\"] ]] || { echo "LAZARILLO_ELDER_NAME must be 2-60 chars without quotes (e.g. María José)"; exit 1; }
# Optional: one-time claim code. It goes inside a JSON body, so reject quotes
# and other characters that could break the request.
if [ -n "$CLAIM" ]; then
  [[ "$CLAIM" =~ ^[A-Za-z0-9]{8,64}$ ]] || { echo "LAZARILLO_DEVICE_CLAIM_CODE has unexpected characters"; exit 1; }
fi
# Optional: the technical panel PIN (A1). Digits only, so it is shell-safe.
if [ -n "$FPIN" ]; then
  [[ "$FPIN" =~ ^[0-9]{4,8}$ ]] || { echo "LAZARILLO_FAMILY_PIN must be 4-8 digits"; exit 1; }
fi
# Optional channel/pulsera values travel through the phone shell: same policy
# as the rest (only characters that need no quoting there).
if [ -n "$BAND_MAC" ]; then
  [[ "$BAND_MAC" =~ ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$ ]] \
    || { echo "LAZARILLO_BAND_MAC must look like AA:BB:CC:DD:EE:FF"; exit 1; }
fi
if [ -n "$WEBHOOK_URL" ]; then
  [[ "$WEBHOOK_URL" =~ ^https://[A-Za-z0-9._:/-]+$ ]] \
    || { echo "LAZARILLO_ALERT_WEBHOOK_URL must be https:// without spaces or query"; exit 1; }
fi
if [ -n "$WEBHOOK_TOKEN" ]; then
  [[ "$WEBHOOK_TOKEN" =~ ^[A-Za-z0-9._~+/=-]+$ ]] \
    || { echo "LAZARILLO_ALERT_WEBHOOK_TOKEN has unexpected characters"; exit 1; }
fi
if [ -n "$NTFY_TOPIC" ]; then
  [[ "$NTFY_TOPIC" =~ ^[A-Za-z0-9_-]{1,64}$ ]] \
    || { echo "LAZARILLO_ALERT_NTFY_TOPIC must be letters/digits/_/- (max 64)"; exit 1; }
fi

# Extracts a top-level "field":"value" from a small JSON without jq.
json_field() { sed -n 's/.*"'"$1"'":"\([^"]*\)".*/\1/p' | head -1; }

AUTH_HEADER=(-H "apikey: $KEY" -H "Content-Type: application/json")

# --- 1. Device Auth user: use the one in .env or create it (migration 010 flow).
if [ -z "$DEMAIL" ] || [ -z "$DPASS" ]; then
  echo "==> No device credentials in .env: creating the phone's Auth user..."
  SFX="$(od -An -N3 -tx1 /dev/urandom | tr -d ' \n')"
  DEMAIL="device-${ELDER}-${SFX}@lazarillo-device.local"
  DPASS="$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')"
  RESP="$(curl -s "$URL/auth/v1/signup" "${AUTH_HEADER[@]}" \
      -d "{\"email\":\"$DEMAIL\",\"password\":\"$DPASS\"}" || true)"
  if printf '%s' "$RESP" | grep -q '"access_token"'; then
    : # created and logged in
  elif printf '%s' "$RESP" | grep -qi 'already registered'; then
    : # raced with a previous run: login below
  elif printf '%s' "$RESP" | grep -q '"confirmation_sent_at"\|"email"'; then
    echo "    The project asks for email confirmation: the device user cannot confirm any."
    echo "    Disable 'Confirm email' in Authentication > Sign In / Providers, or set your own"
    echo "    LAZARILLO_DEVICE_EMAIL / LAZARILLO_DEVICE_PASSWORD in .env."
    exit 1
  else
    echo "    Signup failed: $RESP"
    exit 1
  fi
  # Saved so a re-run reuses the same user (env_value reads the LAST match).
  printf 'LAZARILLO_DEVICE_EMAIL=%s\nLAZARILLO_DEVICE_PASSWORD=%s\n' "$DEMAIL" "$DPASS" >> "$ENV_FILE"
  echo "    Created and saved in .env (never commit .env)."
fi

[[ "$DEMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || { echo "LAZARILLO_DEVICE_EMAIL does not look like an email"; exit 1; }
[ ${#DPASS} -ge 6 ] || { echo "LAZARILLO_DEVICE_PASSWORD is too short"; exit 1; }
# Password travels through the phone shell too.
[[ "$DPASS" =~ ^[A-Za-z0-9]+$ ]] || { echo "LAZARILLO_DEVICE_PASSWORD: only letters/digits are allowed"; exit 1; }

echo "==> Logging in as the phone's device user..."
RESP="$(curl -s "$URL/auth/v1/token?grant_type=password" "${AUTH_HEADER[@]}" \
    -d "{\"email\":\"$DEMAIL\",\"password\":\"$DPASS\"}" || true)"
TOKEN="$(printf '%s' "$RESP" | json_field access_token)"
if [ -z "$TOKEN" ]; then
  echo "    Login failed: $RESP"
  echo "    If the user was created elsewhere, fix LAZARILLO_DEVICE_EMAIL/PASSWORD in .env."
  exit 1
fi
DEVICE=(-H "apikey: $KEY" -H "Authorization: Bearer $TOKEN")

# --- 2. Check with the DEVICE session (the anon key alone sees nothing since 004).
echo "==> Checking the cloud answers for '$ELDER' with the device session..."
RESP="$(curl -s -w '\n%{http_code}' "$URL/rest/v1/elders?id=eq.$ELDER&select=id" "${DEVICE[@]}" || true)"
HTTP="$(printf '%s' "$RESP" | tail -1)"
ROWS="$(printf '%s' "$RESP" | sed '$d')"
if [ "$HTTP" != "200" ]; then
  echo "    The cloud answered HTTP $HTTP. Check the URL and key."; exit 1
fi

# --- 3. Not visible yet: redeem the one-time link code if we have it (migration 010).
# The Edge Function enforces the 10 attempts/hour limit; never call the RPC
# directly from this script or that limit is bypassed.
if [ "$ROWS" = "[]" ] && [ -n "$CLAIM" ]; then
  echo "==> Redeeming the link code (Edge Function device-claim, 10/h)..."
  RESP="$(curl -s -w '\n%{http_code}' "$URL/functions/v1/device-claim" "${DEVICE[@]}" \
      -H "Content-Type: application/json" \
      -d "{\"elder_id\":\"$ELDER\",\"code\":\"$CLAIM\"}" || true)"
  HTTP="$(printf '%s' "$RESP" | tail -1)"
  BODY="$(printf '%s' "$RESP" | sed '$d')"
  case "$HTTP" in
    200)
      printf '%s' "$BODY" | grep -q '"ok"[[:space:]]*:[[:space:]]*true' || {
        echo "    The claim service did not confirm success (HTTP $HTTP)."; exit 1;
      }
      ;;
    429)
      echo "    Too many claim attempts in the last hour. Wait and ask for a fresh code."
      exit 1
      ;;
    400|401|403|404|409|422)
      echo "    The code was rejected (HTTP $HTTP). Ask the family admin for a fresh one:"
      echo "    select lazarillo_device_invite('$ELDER');  (with the admin's session)"
      exit 1
      ;;
    *)
      echo "    The claim service failed (HTTP ${HTTP:-?}). Retry later."
      exit 1
      ;;
  esac
  RESP="$(curl -s "$URL/rest/v1/elders?id=eq.$ELDER&select=id" "${DEVICE[@]}" || true)"
  ROWS="$RESP"
fi

if [ "$ROWS" = "[]" ]; then
  echo "    The device user cannot see elder '$ELDER' yet."
  echo "    Fix (migration 010): the family ADMIN generates a one-time code with her session:"
  echo "      select lazarillo_device_invite('$ELDER');"
  echo "    Put it in .env as LAZARILLO_DEVICE_CLAIM_CODE=<code> and run this script again."
  echo "    Do NOT go back to migration 003: those policies let the anon key read and"
  echo "    write the WHOLE database; the device flow above is the supported path."
  exit 1
fi
echo "    OK"

echo "==> Saving it on the phone..."
adb logcat -c >/dev/null 2>&1 || true
BC=(am broadcast -f 0x20 -n "$RECEIVER" -a "$PKG.SET_CLOUD"
  --es url "$URL" --es key "$KEY" --es elder_id "$ELDER" --es elder_name "'$NAME'"
  --es email "$DEMAIL" --es password "$DPASS")
if [ -n "$FPIN" ]; then
  BC+=(--es family_pin "$FPIN")
fi
if [ -n "$BAND_MAC" ]; then
  BC+=(--es band_mac "$BAND_MAC")
fi
if [ -n "$WEBHOOK_URL" ]; then
  BC+=(--es alert_webhook_url "$WEBHOOK_URL")
fi
if [ -n "$WEBHOOK_TOKEN" ]; then
  BC+=(--es alert_webhook_token "$WEBHOOK_TOKEN")
fi
if [ -n "$NTFY_TOPIC" ]; then
  BC+=(--es alert_ntfy_topic "$NTFY_TOPIC")
fi
adb shell "${BC[@]}" | tail -1

echo "==> First sync (up to 40 s)..."
for _ in $(seq 1 20); do
  line="$(adb logcat -d -s LazarilloSync | grep -E 'sync (ok|failed|skipped)' | tail -1 || true)"
  if [ -n "$line" ]; then echo "    $line"; break; fi
  sleep 2
done
[ -n "${line:-}" ] || echo "    No result yet. Watch it with: adb logcat -s LazarilloSync"
