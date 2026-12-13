#!/usr/bin/env python3
"""Guarda estatica de distribucion Android/iOS (sin cuentas ni tiendas).

Falla si las versiones de Familia Android/iOS divergen, si un manifiesto
Android permite backup o trafico en claro, si falta el manifiesto de
privacidad iOS o si hay material de firma versionado. No compila ni firma:
prepara el terreno para que el dia de publicar no haya sorpresas tontas.
Checklist completo y bloqueos externos: docs/DISTRIBUCION.md.

Uso: python3 scripts/check_distribution.py [raiz-del-repo]
"""
from __future__ import annotations

import plistlib
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
bad: list[str] = []


def read(rel: str) -> str:
    p = ROOT / rel
    if not p.is_file():
        bad.append(f"falta {rel}")
        return ""
    return p.read_text(encoding="utf-8")


def manifest(rel: str) -> tuple[str, str]:
    text = read(rel)
    code = re.search(r'android:versionCode="(\d+)"', text)
    name = re.search(r'android:versionName="([^"]+)"', text)
    if not code or not name:
        bad.append(f"{rel}: sin versionCode/versionName")
        return "", ""
    if 'android:allowBackup="false"' not in text:
        bad.append(f"{rel}: allowBackup debe ser false (datos de familia)")
    if 'android:usesCleartextTraffic="false"' not in text:
        bad.append(f"{rel}: usesCleartextTraffic debe ser false explicito")
    return code.group(1), name.group(1)


fam_code, fam_name = manifest("apps/familia-android/AndroidManifest.xml")
manifest("apps/lazarilloos/AndroidManifest.xml")

project = read("apps/familia-ios/project.yml")
marketing = re.search(r'MARKETING_VERSION:\s*"([^"]+)"', project)
build = re.search(r'CURRENT_PROJECT_VERSION:\s*"([^"]+)"', project)
if not marketing or not build:
    bad.append("apps/familia-ios/project.yml: sin MARKETING_VERSION/CURRENT_PROJECT_VERSION")
else:
    if marketing.group(1) != fam_name:
        bad.append(
            f"version Familia divergente: Android {fam_name} vs iOS {marketing.group(1)}")
    if "PrivacyInfo.xcprivacy" not in project:
        bad.append("project.yml no incluye PrivacyInfo.xcprivacy en recursos")

info_path = ROOT / "apps/familia-ios/Info.plist"
if info_path.is_file():
    info = plistlib.loads(info_path.read_bytes())
    if info.get("CFBundleShortVersionString") != "$(MARKETING_VERSION)":
        bad.append("Info.plist: CFBundleShortVersionString debe ser $(MARKETING_VERSION)")
    if info.get("CFBundleVersion") != "$(CURRENT_PROJECT_VERSION)":
        bad.append("Info.plist: CFBundleVersion debe ser $(CURRENT_PROJECT_VERSION)")
else:
    bad.append("falta apps/familia-ios/Info.plist")

privacy_path = ROOT / "apps/familia-ios/PrivacyInfo.xcprivacy"
if privacy_path.is_file():
    privacy = plistlib.loads(privacy_path.read_bytes())
    if privacy.get("NSPrivacyTracking") is not False:
        bad.append("PrivacyInfo.xcprivacy: NSPrivacyTracking debe ser false")
    if not privacy.get("NSPrivacyCollectedDataTypes"):
        bad.append("PrivacyInfo.xcprivacy: sin NSPrivacyCollectedDataTypes")
    reasons = [
        r for entry in privacy.get("NSPrivacyAccessedAPITypes", [])
        for r in entry.get("NSPrivacyAccessedAPITypeReasons", [])
    ]
    if "CA92.1" not in reasons:
        bad.append("PrivacyInfo.xcprivacy: falta razon CA92.1 (UserDefaults)")
else:
    bad.append("falta apps/familia-ios/PrivacyInfo.xcprivacy")

for pattern in ("**/*.jks", "**/*.keystore", "**/*.p12", "**/*.mobileprovision"):
    for p in ROOT.glob(pattern):
        if ".git" not in p.parts:
            bad.append(f"material de firma en el repo: {p.relative_to(ROOT)}")

if bad:
    print("FALLO distribucion:", file=sys.stderr)
    for item in bad:
        print(f"  {item}", file=sys.stderr)
    sys.exit(1)
print(f"distribucion: Familia {fam_name} (Android code {fam_code} / iOS build "
      f"{build.group(1) if build else '?'}), manifiestos y privacidad OK")
