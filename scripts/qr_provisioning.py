#!/usr/bin/env python3
import argparse
import base64
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

COMPONENT = "org.lazarillo.os/.LazarilloDeviceAdminReceiver"
EXTRA = "android.app.extra."
FAMILY_DEEP_LINK_PREFIX = "lazarilloos://familia?v=1&data="
PROVISIONING_MODE = "android.app.extra.PROVISIONING_MODE_FULLY_MANAGED_DEVICE"


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sha256_b64url(path):
    digest = hashlib.sha256(Path(path).read_bytes()).digest()
    return b64url(digest)


def cert_sha256_b64url(path):
    text = Path(path).read_text(encoding="ascii")
    blocks = re.findall(
        r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", text, re.S)
    if not blocks:
        raise ValueError("no hay ningún certificado PEM en el fichero")
    der = base64.b64decode("".join(blocks[0].split()))
    return b64url(hashlib.sha256(der).digest())


def normalize_profile(profile):
    value = (profile or "").strip().lower()
    return value if value in ("medio", "avanzado") else "esencial"


def valid_supabase_url(url):
    return bool(re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/?", (url or "").strip()))


def is_public_anon_key(key):
    value = (key or "").strip()
    if len(value) < 20 or re.search(r"\s", value):
        return False
    lower = value.lower()
    if "service_role" in lower or "private_key" in lower:
        return False
    parts = value.split(".")
    if len(parts) == 3:
        try:
            raw = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4))
            claims = json.loads(raw.decode("utf-8"))
            if claims.get("role") == "service_role":
                return False
        except (ValueError, UnicodeDecodeError):
            return True
    return True


def build_family_payload(family_id, family_name, invite_code, elder_id, elder_name,
                         profile, supabase_url, anon_key, device_claim_code, created_at_ms=None):
    url = (supabase_url or "").strip()
    if not valid_supabase_url(url):
        raise ValueError("supabase_url debe ser https://... sin espacios")
    if not is_public_anon_key(anon_key):
        raise ValueError("anon_key debe ser la clave anon pública, nunca service_role")
    if created_at_ms is None:
        created_at_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    return {
        "v": 1,
        "type": "lazarillo.family-link",
        "family_id": (family_id or "").strip(),
        "family_name": (family_name or "").strip(),
        "invite_code": (invite_code or "").strip(),
        "elder_id": (elder_id or "").strip(),
        "elder_name": (elder_name or "").strip(),
        "profile": normalize_profile(profile),
        "supabase_url": url,
        "supabase_anon_key": anon_key.strip(),
        "device_claim_code": (device_claim_code or "").strip(),
        "created_at": int(created_at_ms),
    }


def family_deep_link(payload):
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return FAMILY_DEEP_LINK_PREFIX + b64url(raw)


def build_provisioning_payload(apk, apk_url, signature_checksum, component=COMPONENT,
                               skip_encryption=True, leave_system_apps=True,
                               android12_mode=False):
    url = (apk_url or "").strip()
    if not re.fullmatch(r"https://\S+", url):
        raise ValueError("apk_url debe ser una URL HTTPS")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", signature_checksum or ""):
        raise ValueError("signature_checksum debe ser base64url sin relleno (43 caracteres)")
    payload = {
        EXTRA + "PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME": component,
        EXTRA + "PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION": url,
        EXTRA + "PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM": sha256_b64url(apk),
        EXTRA + "PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM": signature_checksum,
        EXTRA + "PROVISIONING_SKIP_ENCRYPTION": bool(skip_encryption),
        EXTRA + "PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED": bool(leave_system_apps),
    }
    if android12_mode:
        payload[EXTRA + "PROVISIONING_MODE"] = PROVISIONING_MODE
    return payload


def write_json(payload, out):
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def write_qr(text, png):
    try:
        import qrcode
    except ImportError:
        print("QR no generado: falta la librería opcional qrcode. El payload sí se ha escrito.",
              file=sys.stderr)
        return False
    image = qrcode.make(text)
    image.save(png)
    return True


def cmd_family(args):
    try:
        payload = build_family_payload(
            args.family_id, args.family_name, args.invite_code, args.elder_id,
            args.elder_name, args.profile, args.supabase_url, args.anon_key,
            args.claim_code)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    write_json(payload, args.out)
    link = family_deep_link(payload)
    if args.out:
        print(link)
    if args.png:
        return 0 if write_qr(link, args.png) else 3
    return 0


def cmd_provision(args):
    try:
        signature = args.signature_checksum
        if not signature:
            signature = cert_sha256_b64url(args.cert_pem)
        payload = build_provisioning_payload(
            args.apk, args.apk_url, signature, args.component,
            not args.encrypt, not args.disable_system_apps, args.android12)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    write_json(payload, args.out)
    if args.out:
        print(args.out)
    if args.png:
        return 0 if write_qr(json.dumps(payload, separators=(",", ":")), args.png) else 3
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Genera payloads de vinculación familiar y de aprovisionamiento QR de LazarilloOS.")
    sub = parser.add_subparsers(dest="command", required=True)

    family = sub.add_parser("family", help="payload familiar y deep link, sin secretos privados")
    family.add_argument("--family-id", required=True)
    family.add_argument("--family-name", default="")
    family.add_argument("--invite-code", default="")
    family.add_argument("--elder-id", required=True)
    family.add_argument("--elder-name", default="")
    family.add_argument("--profile", default="esencial", choices=["esencial", "medio", "avanzado"])
    family.add_argument("--supabase-url", required=True)
    family.add_argument("--anon-key", required=True)
    family.add_argument("--claim-code", default="")
    family.add_argument("--out", help="fichero JSON de salida")
    family.add_argument("--png", help="PNG opcional si qrcode está instalado")
    family.set_defaults(func=cmd_family)

    provision = sub.add_parser("provision", help="payload QR de Android para Device Owner")
    provision.add_argument("--apk", required=True)
    provision.add_argument("--apk-url", required=True)
    provision.add_argument("--cert-pem", help="certificado X.509 en PEM")
    provision.add_argument("--signature-checksum", help="SHA-256 del certificado en base64url")
    provision.add_argument("--component", default=COMPONENT)
    provision.add_argument("--encrypt", action="store_true",
                           help="no omitir el cifrado durante el aprovisionamiento")
    provision.add_argument("--disable-system-apps", action="store_true",
                           help="desactivar apps del sistema tras el aprovisionamiento")
    provision.add_argument("--android12", action="store_true",
                           help="añadir PROVISIONING_MODE de Android 12+")
    provision.add_argument("--out", help="fichero JSON de salida")
    provision.add_argument("--png", help="PNG opcional si qrcode está instalado")
    provision.set_defaults(func=cmd_provision)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
