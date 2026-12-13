#!/usr/bin/env python3
"""Guarda de distribucion/release Android+iOS, sin secretos ni red.

Comprueba lo que hoy solo se descubre al instalar en un movil real:

- Versiones y SDK de los dos APK: AndroidManifest vs build.sh vs tests/run.sh
  (aapt2/d8). Un minSdk distinto en tests que en la app prueba otra app.
- iOS: MARKETING_VERSION/CURRENT_PROJECT_VERSION de project.yml vs
  CFBundleShortVersionString/CFBundleVersion de Info.plist (placeholder
  $(...) o valor identico; un valor duro divergente gana en silencio).
- Bundle id de Familia identico en Android e iOS.
- Modo release fail-closed en los build.sh: con LAZARILLO_RELEASE=1 /
  FAMILIA_RELEASE=1 no se genera clave ni contrasena nuevas (una clave nueva
  = actualizaciones rechazadas y device-owner roto en los moviles ya
  instalados). Tambien exige la huella esperada opcional del firmante.
- .gitignore cubre todo el material de firma y los artefactos de tienda.
- official-release.json del web-installer: null (sin release oficial) o la
  forma exacta que valida release.js, con la version del manifest.
- Familia Android e iOS a la misma version visible; manifiestos con
  allowBackup=false y usesCleartextTraffic=false; PrivacyInfo.xcprivacy
  iOS presente y coherente (sin tracking, razon CA92.1) y con TODAS las
  categorias que la app recoge de verdad (incluida la voz grabada para
  los avisos de medicina: AudioData faltaba y Apple lo rechaza/miente la
  etiqueta si no esta), ligadas a la cuenta y solo para funcionalidad.
- La tabla de versiones de docs/DISTRIBUCION.md y las etiquetas de
  tienda de docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md cuadran con los
  manifiestos y con PrivacyInfo (un bump sin tocar la doc = rojo).
- Ningun fichero de firma/artefacto versionado (via git ls-files si hay
  .git; un keystore local sin versionar es legitimo y no debe fallar).

Sin PyYAML a proposito: corre en cualquier maquina con python3, tambien en
el job secret-scan cuando el token tenga scope workflow (docs/CI.md s.7).

Uso: python3 scripts/check_distribution.py [raiz-del-repo]
Sale 0 si todo cuadra, 1 con la lista de incoherencias.
"""
from __future__ import annotations

import json
import plistlib
import re
import subprocess
import sys
from pathlib import Path

APPS = {
    "lazarilloos": {
        "dir": Path("apps/lazarilloos"),
        "package": "org.lazarillo.os",
        "release_env": "LAZARILLO_RELEASE",
        "signer_env": "LAZARILLO_EXPECTED_SIGNER_SHA256",
    },
    "familia-android": {
        "dir": Path("apps/familia-android"),
        "package": "org.lazarillo.familia",
        "release_env": "FAMILIA_RELEASE",
        "signer_env": "FAMILIA_EXPECTED_SIGNER_SHA256",
    },
}
IOS_DIR = Path("apps/familia-ios")
VERSION_RE = re.compile(r"^\d+(\.\d+){1,3}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
MAX_APK_BYTES = 64 * 1024 * 1024  # mismo tope que web-installer/src/release.js
GITIGNORE_REQUIRED = [
    "*.jks", "*.keystore", "*.aab", "*.ipa", "*.p12", "*.mobileprovision",
    "apps/*/keystore/", "apps/*/build/", "*.apk",
]
TRACKED_FORBIDDEN = (".jks", ".keystore", ".p12", ".mobileprovision",
                     ".aab", ".ipa", ".apk")
# Categorias que Familia iOS recoge de verdad (cuenta Supabase, contactos,
# fotos de caras/cajas, medicinas, ubicacion del mayor, agenda y la voz
# grabada del familiar). Si una deja de recogerse se retira de aqui, de
# PrivacyInfo.xcprivacy y de docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md a la vez.
REQUIRED_PRIVACY_TYPES = (
    "NSPrivacyCollectedDataTypeEmailAddress",
    "NSPrivacyCollectedDataTypeName",
    "NSPrivacyCollectedDataTypePhoneNumber",
    "NSPrivacyCollectedDataTypePhotosorVideos",
    "NSPrivacyCollectedDataTypeHealth",
    "NSPrivacyCollectedDataTypePreciseLocation",
    "NSPrivacyCollectedDataTypeOtherUserContent",
    "NSPrivacyCollectedDataTypeAudioData",
    "NSPrivacyCollectedDataTypeUserID",
)


def _read(root: Path, rel: Path, errors: list[str]) -> str | None:
    path = root / rel
    if not path.is_file():
        errors.append(f"falta {rel.as_posix()}")
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def _manifest(text: str) -> dict[str, str]:
    out = {}
    for key, pattern in (
        ("package", r'package="([^"]+)"'),
        ("versionCode", r'android:versionCode="(\d+)"'),
        ("versionName", r'android:versionName="([^"]+)"'),
        ("minSdk", r'android:minSdkVersion="(\d+)"'),
        ("targetSdk", r'android:targetSdkVersion="(\d+)"'),
    ):
        match = re.search(pattern, text)
        if match:
            out[key] = match.group(1)
    return out


def _check_android_app(root: Path, name: str, cfg: dict,
                       errors: list[str]) -> dict[str, str]:
    rel = cfg["dir"]
    manifest_text = _read(root, rel / "AndroidManifest.xml", errors)
    build = _read(root, rel / "build.sh", errors)
    run = _read(root, rel / "tests/run.sh", errors)
    info: dict[str, str] = {}
    if manifest_text is None:
        return info
    info = _manifest(manifest_text)
    for key in ("package", "versionCode", "versionName", "minSdk", "targetSdk"):
        if key not in info:
            errors.append(f"{name}: AndroidManifest sin {key}")
    if info.get("package") != cfg["package"]:
        errors.append(
            f"{name}: package {info.get('package')!r} != {cfg['package']!r}")
    if info.get("versionCode", "0") == "0":
        errors.append(f"{name}: versionCode debe ser >= 1")
    if not VERSION_RE.match(info.get("versionName", "")):
        errors.append(
            f"{name}: versionName {info.get('versionName')!r} no es X.Y[.Z]")
    if "minSdk" in info and "targetSdk" in info:
        if int(info["minSdk"]) > int(info["targetSdk"]):
            errors.append(f"{name}: minSdk > targetSdk")

    # build.sh y tests/run.sh deben enlazar con el mismo SDK que el manifest.
    for label, text in (("build.sh", build), ("tests/run.sh", run)):
        if text is None:
            continue
        for flag, key in (("--min-sdk-version", "minSdk"),
                          ("--target-sdk-version", "targetSdk"),
                          ("--min-api", "minSdk")):
            for value in re.findall(re.escape(flag) + r"\s+(\d+)", text):
                if key in info and value != info[key]:
                    errors.append(
                        f"{name}/{label}: {flag} {value} != manifest "
                        f"{key} {info[key]} (se prueba/compila otra app)")

    if build is not None:
        if cfg["release_env"] not in build:
            errors.append(
                f"{name}/build.sh: falta el modo release fail-closed "
                f"({cfg['release_env']}=1 no debe generar clave nueva)")
        if cfg["signer_env"] not in build:
            errors.append(
                f"{name}/build.sh: falta la comprobacion opcional de huella "
                f"del firmante ({cfg['signer_env']})")
        if "apksigner" not in build or "verify" not in build:
            errors.append(f"{name}/build.sh: no verifica la firma con apksigner")
    return info


def _yaml_scalar(text: str, key: str) -> str | None:
    match = re.search(
        r"^\s*" + re.escape(key) + r':\s*"?([^"\n]+)"?\s*$', text, re.M)
    return match.group(1).strip() if match else None


def _check_ios(root: Path, familia_package: str | None,
               errors: list[str]) -> None:
    project = _read(root, IOS_DIR / "project.yml", errors)
    plist_path = root / IOS_DIR / "Info.plist"
    if project is None:
        return
    marketing = _yaml_scalar(project, "MARKETING_VERSION")
    build_no = _yaml_scalar(project, "CURRENT_PROJECT_VERSION")
    bundle = _yaml_scalar(project, "PRODUCT_BUNDLE_IDENTIFIER")
    if not marketing or not VERSION_RE.match(marketing):
        errors.append(f"iOS: MARKETING_VERSION invalida: {marketing!r}")
    if not build_no or not build_no.isdigit() or int(build_no) < 1:
        errors.append(f"iOS: CURRENT_PROJECT_VERSION invalida: {build_no!r}")
    if familia_package and bundle != familia_package:
        errors.append(
            f"iOS: bundle id {bundle!r} != Android Familia "
            f"{familia_package!r}")
    if not plist_path.is_file():
        errors.append(f"falta {(IOS_DIR / 'Info.plist').as_posix()}")
        return
    try:
        data = plistlib.loads(plist_path.read_bytes())
    except Exception as exc:  # plist corrupto: error claro, no traceback
        errors.append(f"iOS Info.plist no valido: {exc}")
        return
    for key, want, placeholder in (
        ("CFBundleShortVersionString", marketing, "$(MARKETING_VERSION)"),
        ("CFBundleVersion", build_no, "$(CURRENT_PROJECT_VERSION)"),
    ):
        seen = data.get(key)
        if seen not in (want, placeholder):
            errors.append(
                f"iOS Info.plist: {key}={seen!r} diverge de project.yml "
                f"({want!r}); usa {placeholder} o el mismo valor")


def _check_gitignore(root: Path, errors: list[str]) -> None:
    text = _read(root, Path(".gitignore"), errors)
    if text is None:
        return
    lines = {line.strip() for line in text.splitlines()
             if line.strip() and not line.strip().startswith("#")}
    for pattern in GITIGNORE_REQUIRED:
        if pattern not in lines:
            errors.append(f".gitignore: falta {pattern} (material de firma)")
    if ".env" not in lines and "*.env" not in lines:
        errors.append(".gitignore: falta .env")
    if ".env.*" not in lines:
        errors.append(
            ".gitignore: falta .env.* (.env.local no lo cubre *.env)")


def _check_official_release(root: Path, os_version: str | None,
                            errors: list[str]) -> None:
    rel = Path("apps/lazarilloos/web-installer/official-release.json")
    text = _read(root, rel, errors)
    if text is None:
        return
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        errors.append(f"official-release.json: JSON invalido: {exc}")
        return
    if value is None:
        return  # sin release oficial: el instalador lo dice y no instala
    if not isinstance(value, dict):
        errors.append("official-release.json: debe ser null u objeto")
        return
    version = value.get("version")
    if not isinstance(version, str) or not re.match(
            r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}$", version):
        errors.append(f"official-release.json: version invalida {version!r}")
    elif os_version and version != os_version:
        errors.append(
            f"official-release.json: version {version} != versionName "
            f"{os_version} de LazarilloOS")
    for key in ("apkSha256", "signerSha256"):
        if not SHA256_RE.match(str(value.get(key, ""))):
            errors.append(f"official-release.json: {key} no es SHA-256 hex")
    size = value.get("apkBytes")
    if not isinstance(size, int) or not 0 < size <= MAX_APK_BYTES:
        errors.append(
            f"official-release.json: apkBytes fuera de rango: {size!r}")


def _check_tracked(root: Path, errors: list[str]) -> None:
    if not (root / ".git").exists():
        return
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files"],
            capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return
    if out.returncode != 0:
        return
    for line in out.stdout.splitlines():
        if line.lower().endswith(TRACKED_FORBIDDEN) or "/keystore/" in line:
            errors.append(f"fichero de firma/artefacto versionado: {line}")


def _check_privacy_and_manifest_flags(root: Path, infos: dict,
                                      errors: list[str]) -> None:
    for name, cfg in APPS.items():
        text = _read(root, cfg["dir"] / "AndroidManifest.xml", errors) or ""
        if 'android:allowBackup="false"' not in text:
            errors.append(f"{name}: allowBackup debe ser false (datos de familia)")
        if 'android:usesCleartextTraffic="false"' not in text:
            errors.append(f"{name}: usesCleartextTraffic debe ser false explicito")
    project = _read(root, IOS_DIR / "project.yml", errors) or ""
    marketing = _yaml_scalar(project, "MARKETING_VERSION")
    familia = infos["familia-android"].get("versionName")
    if marketing and familia and marketing != familia:
        errors.append(
            f"version Familia divergente: Android {familia} vs iOS {marketing}")
    if "PrivacyInfo.xcprivacy" not in project:
        errors.append("project.yml no incluye PrivacyInfo.xcprivacy en recursos")
    privacy_path = root / IOS_DIR / "PrivacyInfo.xcprivacy"
    if not privacy_path.is_file():
        errors.append("falta apps/familia-ios/PrivacyInfo.xcprivacy")
        return
    try:
        privacy = plistlib.loads(privacy_path.read_bytes())
    except Exception as exc:
        errors.append(f"PrivacyInfo.xcprivacy no valido: {exc}")
        return
    if privacy.get("NSPrivacyTracking") is not False:
        errors.append("PrivacyInfo.xcprivacy: NSPrivacyTracking debe ser false")
    collected = {
        entry.get("NSPrivacyCollectedDataType"): entry
        for entry in privacy.get("NSPrivacyCollectedDataTypes", [])
        if isinstance(entry, dict)}
    if not collected:
        errors.append("PrivacyInfo.xcprivacy: sin NSPrivacyCollectedDataTypes")
    for kind in REQUIRED_PRIVACY_TYPES:
        entry = collected.get(kind)
        if entry is None:
            errors.append(
                f"PrivacyInfo.xcprivacy: falta {kind} (la app lo recoge; "
                "la etiqueta de App Store mentiria sin el)")
            continue
        if entry.get("NSPrivacyCollectedDataTypeLinked") is not True:
            errors.append(f"PrivacyInfo.xcprivacy: {kind} debe ir ligado "
                          "a la cuenta (Linked=true)")
        if entry.get("NSPrivacyCollectedDataTypeTracking") is not False:
            errors.append(f"PrivacyInfo.xcprivacy: {kind} Tracking debe "
                          "ser false (sin rastreo)")
        if entry.get("NSPrivacyCollectedDataTypePurposes") != [
                "NSPrivacyCollectedDataTypePurposeAppFunctionality"]:
            errors.append(f"PrivacyInfo.xcprivacy: {kind} solo debe "
                          "declarar AppFunctionality")
    reasons = [r for entry in privacy.get("NSPrivacyAccessedAPITypes", [])
               for r in entry.get("NSPrivacyAccessedAPITypeReasons", [])]
    if "CA92.1" not in reasons:
        errors.append("PrivacyInfo.xcprivacy: falta razon CA92.1 (UserDefaults)")


def _check_store_docs(root: Path, infos: dict, errors: list[str]) -> None:
    dist = _read(root, Path("docs/DISTRIBUCION.md"), errors)
    labels = _read(root, Path("docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md"),
                   errors)
    if dist is not None:
        project = _read(root, IOS_DIR / "project.yml", errors) or ""
        rows = (
            ("LazarilloOS (mayor, Android)",
             infos["lazarilloos"].get("versionName"),
             "code", infos["lazarilloos"].get("versionCode")),
            ("LazarilloOS Familia (Android)",
             infos["familia-android"].get("versionName"),
             "code", infos["familia-android"].get("versionCode")),
            ("LazarilloOS Familia (iOS)",
             _yaml_scalar(project, "MARKETING_VERSION"),
             "build", _yaml_scalar(project, "CURRENT_PROJECT_VERSION")),
        )
        for app, version, kind, number in rows:
            want = f"| {app} | {version} / {kind} {number} |"
            if version and number and want not in dist:
                errors.append(
                    f"docs/DISTRIBUCION.md: tabla de versiones sin "
                    f"{want!r} (bump sin actualizar la doc)")
    if labels is not None:
        for kind in REQUIRED_PRIVACY_TYPES:
            short = kind.removeprefix("NSPrivacyCollectedDataType")
            if short not in labels:
                errors.append(
                    "docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md: sin la "
                    f"categoria {short} de PrivacyInfo (etiquetas de "
                    "tienda incompletas)")


def check(root: Path) -> list[str]:
    errors: list[str] = []
    infos = {name: _check_android_app(root, name, cfg, errors)
             for name, cfg in APPS.items()}
    _check_ios(root, infos["familia-android"].get("package"), errors)
    _check_privacy_and_manifest_flags(root, infos, errors)
    _check_store_docs(root, infos, errors)
    _check_gitignore(root, errors)
    _check_official_release(
        root, infos["lazarilloos"].get("versionName"), errors)
    _check_tracked(root, errors)
    return errors


def main(argv: list[str]) -> int:
    root = (Path(argv[1]).resolve() if len(argv) > 1
            else Path(__file__).resolve().parents[1])
    errors = check(root)
    if errors:
        print("FALLO: release/distribucion incoherente:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        print("Ver docs/DISTRIBUCION.md (checklist de release).",
              file=sys.stderr)
        return 1
    print("Distribucion OK: versiones/SDK Android+iOS, firma fail-closed, "
          ".gitignore y official-release.json cuadran.")
    print("Esto NO firma ni distribuye nada: ver docs/DISTRIBUCION.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
