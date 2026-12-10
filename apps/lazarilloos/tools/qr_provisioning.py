#!/usr/bin/env python3
"""Genera el payload JSON de aprovisionamiento por QR (Device Owner) de Android.

No genera la imagen QR ni implementa el DPC: solo produce el JSON que se
codifica en el QR. Estado: herramienta de apoyo; NO PROBADO en móvil real.

Ejemplo con el APK firmado:

    python apps/lazarilloos/tools/qr_provisioning.py \
        --apk apps/lazarilloos/lazarilloos.apk \
        --apk-url https://ejemplo.org/lazarilloos-2.0.apk \
        --output payload.json

Ejemplo con el checksum de la firma (estable entre actualizaciones):

    python apps/lazarilloos/tools/qr_provisioning.py \
        --signature-checksum <sha256-base64url-de-la-firma> \
        --apk-url https://ejemplo.org/lazarilloos-2.0.apk
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

COMPONENT = "org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver"

K_COMPONENT = "android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME"
K_LOCATION = "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION"
K_PACKAGE_CHECKSUM = "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM"
K_SIGNATURE_CHECKSUM = "android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM"
K_COOKIE = "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_COOKIE_HEADER"
K_WIFI_SSID = "android.app.extra.PROVISIONING_WIFI_SSID"
K_WIFI_PASSWORD = "android.app.extra.PROVISIONING_WIFI_PASSWORD"
K_WIFI_SECURITY = "android.app.extra.PROVISIONING_WIFI_SECURITY_TYPE"
K_LOCALE = "android.app.extra.PROVISIONING_LOCALE"
K_TIME_ZONE = "android.app.extra.PROVISIONING_TIME_ZONE"
K_SKIP_ENCRYPTION = "android.app.extra.PROVISIONING_SKIP_ENCRYPTION"
K_LEAVE_SYSTEM_APPS = "android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED"
K_ADMIN_EXTRAS = "android.app.extra.PROVISIONING_ADMIN_EXTRAS_BUNDLE"

WIFI_SECURITY = {"NONE", "WPA", "WEP", "EAP"}
COMPONENT_RE = re.compile(
    r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+/"
    r"(?:\.[A-Za-z][A-Za-z0-9_]*|"
    r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*)$"
)
CHECKSUM_RE = re.compile(r"^[A-Za-z0-9_-]{43}=?$")


def checksum_bytes(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def apk_checksum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return base64.urlsafe_b64encode(h.digest()).decode("ascii").rstrip("=")


def validate_checksum(value: str, label: str) -> str:
    value = value.strip()
    if not CHECKSUM_RE.match(value):
        raise ValueError(f"{label}: se esperaba SHA-256 en base64url (43 chars, sin padding)")
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if len(raw) != 32:
        raise ValueError(f"{label}: el checksum no tiene 32 bytes")
    return value


def validate_https_url(value: str) -> str:
    value = value.strip()
    if not value.startswith("https://"):
        raise ValueError("apk_url debe empezar por https://")
    rest = value[len("https://"):]
    if not rest or rest.startswith("/"):
        raise ValueError("apk_url no tiene host")
    if any(c.isspace() for c in value):
        raise ValueError("apk_url no puede contener espacios")
    return value


def validate_component(value: str) -> str:
    value = value.strip()
    if not COMPONENT_RE.match(value):
        raise ValueError(
            "component debe ser 'paquete/clase' o 'paquete/.Clase' "
            "(por ejemplo org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver)"
        )
    return value


def validate_admin_extras(extras: dict) -> dict:
    if not isinstance(extras, dict):
        raise ValueError("admin_extras debe ser un objeto JSON")
    clean = {}
    for key, value in extras.items():
        if not isinstance(key, str) or not key:
            raise ValueError("admin_extras: las claves deben ser texto no vacío")
        if isinstance(value, bool):
            clean[key] = value
        elif isinstance(value, int):
            clean[key] = value
        elif isinstance(value, str):
            clean[key] = value
        else:
            raise ValueError(
                f"admin_extras[{key!r}]: solo se admiten texto, entero o booleano"
            )
    return clean


def build_payload(
    component: str,
    apk_url: str,
    *,
    package_checksum: str | None = None,
    signature_checksum: str | None = None,
    download_cookie_header: str | None = None,
    wifi_ssid: str | None = None,
    wifi_password: str | None = None,
    wifi_security: str | None = None,
    locale: str | None = None,
    time_zone: str | None = None,
    skip_encryption: bool | None = None,
    leave_all_system_apps_enabled: bool | None = None,
    admin_extras: dict | None = None,
) -> dict:
    component = validate_component(component)
    apk_url = validate_https_url(apk_url)
    if bool(package_checksum) == bool(signature_checksum):
        raise ValueError(
            "hay que indicar exactamente un checksum: package_checksum o signature_checksum"
        )
    if package_checksum:
        package_checksum = validate_checksum(package_checksum, "package_checksum")
    if signature_checksum:
        signature_checksum = validate_checksum(signature_checksum, "signature_checksum")

    payload = {K_COMPONENT: component, K_LOCATION: apk_url}
    if package_checksum:
        payload[K_PACKAGE_CHECKSUM] = package_checksum
    if signature_checksum:
        payload[K_SIGNATURE_CHECKSUM] = signature_checksum
    if download_cookie_header:
        if any(c in download_cookie_header for c in "\r\n"):
            raise ValueError("download_cookie_header: no se admiten saltos de línea")
        payload[K_COOKIE] = download_cookie_header

    if wifi_password and not wifi_ssid:
        raise ValueError("wifi_password requiere wifi_ssid")
    if wifi_security and not wifi_ssid:
        raise ValueError("wifi_security requiere wifi_ssid")
    if wifi_ssid:
        payload[K_WIFI_SSID] = wifi_ssid
        if wifi_password:
            payload[K_WIFI_PASSWORD] = wifi_password
        if wifi_security:
            sec = wifi_security.strip().upper()
            if sec not in WIFI_SECURITY:
                raise ValueError("wifi_security debe ser NONE, WPA, WEP o EAP")
            payload[K_WIFI_SECURITY] = sec

    if locale:
        if any(c.isspace() for c in locale):
            raise ValueError("locale no puede contener espacios")
        payload[K_LOCALE] = locale
    if time_zone:
        if any(c.isspace() for c in time_zone):
            raise ValueError("time_zone no puede contener espacios")
        payload[K_TIME_ZONE] = time_zone
    if skip_encryption is not None:
        payload[K_SKIP_ENCRYPTION] = bool(skip_encryption)
    if leave_all_system_apps_enabled is not None:
        payload[K_LEAVE_SYSTEM_APPS] = bool(leave_all_system_apps_enabled)
    if admin_extras is not None:
        payload[K_ADMIN_EXTRAS] = validate_admin_extras(admin_extras)
    return payload


def render(payload: dict, *, pretty: bool = False) -> str:
    if pretty:
        return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def load_admin_extras(args: argparse.Namespace) -> dict | None:
    if args.admin_extras_file:
        text = Path(args.admin_extras_file).read_text(encoding="utf-8-sig")
    elif args.admin_extras_json:
        text = args.admin_extras_json
    else:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"admin_extras: JSON inválido ({e})")
    return validate_admin_extras(parsed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Genera el payload JSON de aprovisionamiento por QR (Device Owner). "
        "No genera la imagen QR ni sustituye a un DPC."
    )
    parser.add_argument("--component", default=COMPONENT, help=f"por defecto: {COMPONENT}")
    parser.add_argument("--apk-url", required=True, help="URL HTTPS directa al APK firmado")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--apk", help="APK local para calcular el checksum del paquete")
    source.add_argument("--package-checksum", help="checksum SHA-256 base64url del APK")
    parser.add_argument("--signature-checksum", help="checksum SHA-256 base64url de la firma")
    parser.add_argument("--download-cookie-header", help="cookie HTTP para descargar el APK")
    parser.add_argument("--wifi-ssid")
    parser.add_argument("--wifi-password")
    parser.add_argument("--wifi-security", help="NONE, WPA, WEP o EAP")
    parser.add_argument("--locale")
    parser.add_argument("--time-zone")
    parser.add_argument("--skip-encryption", action="store_true", default=None)
    parser.add_argument(
        "--leave-all-system-apps-enabled", action="store_true", default=None
    )
    extras = parser.add_mutually_exclusive_group()
    extras.add_argument("--admin-extras-json", help="objeto JSON de extras del DPC")
    extras.add_argument("--admin-extras-file", help="fichero con el objeto JSON de extras")
    parser.add_argument("--output", help="fichero de salida (por defecto, stdout)")
    parser.add_argument("--pretty", action="store_true", help="JSON indentado (no para QR)")
    args = parser.parse_args(argv)

    if args.apk and args.signature_checksum:
        parser.error("--apk y --signature-checksum son incompatibles: elige un checksum")
    if not args.apk and not args.package_checksum and not args.signature_checksum:
        parser.error("falta un checksum: --apk, --package-checksum o --signature-checksum")

    try:
        package_checksum = args.package_checksum
        if args.apk:
            apk = Path(args.apk)
            if not apk.is_file():
                raise ValueError(f"no existe el APK: {apk}")
            package_checksum = apk_checksum(apk)
        payload = build_payload(
            args.component,
            args.apk_url,
            package_checksum=package_checksum,
            signature_checksum=args.signature_checksum,
            download_cookie_header=args.download_cookie_header,
            wifi_ssid=args.wifi_ssid,
            wifi_password=args.wifi_password,
            wifi_security=args.wifi_security,
            locale=args.locale,
            time_zone=args.time_zone,
            skip_encryption=args.skip_encryption,
            leave_all_system_apps_enabled=args.leave_all_system_apps_enabled,
            admin_extras=load_admin_extras(args),
        )
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    text = render(payload, pretty=args.pretty)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
