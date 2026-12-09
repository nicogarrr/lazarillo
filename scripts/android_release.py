#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

VERSION_CODE_RE = re.compile(r'android:versionCode="(\d+)"')
VERSION_NAME_RE = re.compile(r'android:versionName="([^"]*)"')
PACKAGE_RE = re.compile(r'<manifest[^>]*\bpackage="([^"]+)"')


def read_text(path):
    return Path(path).read_text(encoding="utf-8")


def manifest_info(manifest):
    text = read_text(manifest)
    code = VERSION_CODE_RE.search(text)
    name = VERSION_NAME_RE.search(text)
    package = PACKAGE_RE.search(text)
    if not code or not name or not package:
        raise ValueError("el AndroidManifest no tiene package/versionCode/versionName legibles")
    return {
        "package": package.group(1),
        "version_code": int(code.group(1)),
        "version_name": name.group(1),
        "manifest": str(Path(manifest)),
    }


def bump_manifest(manifest, version_code, version_name=None):
    text = read_text(manifest)
    if version_code is not None:
        text, count = VERSION_CODE_RE.subn(f'android:versionCode="{int(version_code)}"', text, count=1)
        if count != 1:
            raise ValueError("no se encontró android:versionCode")
    if version_name is not None:
        text, count = VERSION_NAME_RE.subn(f'android:versionName="{version_name}"', text, count=1)
        if count != 1:
            raise ValueError("no se encontró android:versionName")
    Path(manifest).write_text(text, encoding="utf-8")


def sha256_file(apk):
    digest = hashlib.sha256()
    with Path(apk).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def apk_info(apk):
    path = Path(apk)
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "size_bytes": path.stat().st_size,
    }


def apksigner_verify(apk, apksigner=None):
    tool = apksigner or shutil.which("apksigner")
    if not tool:
        return {"checked": False, "ok": None, "reason": "apksigner no está en PATH"}
    result = subprocess.run([tool, "verify", "--print-certs", str(apk)],
                            capture_output=True, text=True)
    return {
        "checked": True,
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "output_tail": (result.stdout + result.stderr).strip().splitlines()[-8:],
    }


def release_manifest(apk, manifest):
    info = manifest_info(manifest)
    info.update(apk_info(apk))
    info["signature"] = apksigner_verify(apk)
    info["tool"] = "scripts/android_release.py"
    return info


def rollback_plan(current, previous, apk=None):
    current_data = json.loads(read_text(current))
    previous_data = json.loads(read_text(previous))
    if current_data.get("package") != previous_data.get("package"):
        raise ValueError("los manifiestos son de paquetes distintos")
    if int(previous_data.get("version_code", 0)) >= int(current_data.get("version_code", 0)):
        raise ValueError("la versión anterior debe tener un versionCode menor")
    target = str(apk or previous_data.get("path", ""))
    if not target:
        raise ValueError("falta la ruta del APK anterior")
    return {
        "package": current_data.get("package"),
        "current_version_code": current_data.get("version_code"),
        "previous_version_code": previous_data.get("version_code"),
        "apk": target,
        "command": f'adb install -r -d "{target}"',
        "warnings": [
            "Solo con ADB activo y el mismo certificado de firma.",
            "-d permite bajar versionCode; Android lo rechaza sin este flag.",
            "En un móvil con Device Owner, activa antes la ventana de mantenimiento.",
            "Desinstalar para volver atrás borra datos y puede requerir reconfigurar el kiosco.",
        ],
    }


def cmd_inspect(args):
    info = manifest_info(args.manifest)
    info.update(apk_info(args.apk))
    print(json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def cmd_bump(args):
    bump_manifest(args.manifest, args.version_code, args.version_name)
    print(json.dumps(manifest_info(args.manifest), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def cmd_write_manifest(args):
    info = release_manifest(args.apk, args.manifest)
    text = json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(args.out)
    else:
        sys.stdout.write(text)
    return 0 if info["signature"]["ok"] is not False else 1


def cmd_verify(args):
    info = manifest_info(args.manifest)
    info.update(apk_info(args.apk))
    info["signature"] = apksigner_verify(args.apk, args.apksigner)
    print(json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True))
    if info["signature"]["checked"] and not info["signature"]["ok"]:
        return 1
    if not info["signature"]["checked"]:
        return 2
    return 0


def cmd_rollback(args):
    try:
        plan = rollback_plan(args.current, args.previous, args.apk)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verifica, versiona y documenta APKs firmados sin guardar claves.")
    sub = parser.add_subparsers(dest="command", required=True)

    inspect = sub.add_parser("inspect", help="versión del manifiesto y SHA-256 del APK")
    inspect.add_argument("--manifest", required=True)
    inspect.add_argument("--apk", required=True)
    inspect.set_defaults(func=cmd_inspect)

    bump = sub.add_parser("bump", help="sube versionCode y, si se indica, versionName")
    bump.add_argument("--manifest", required=True)
    bump.add_argument("--version-code", type=int, required=True)
    bump.add_argument("--version-name")
    bump.set_defaults(func=cmd_bump)

    write = sub.add_parser("write-manifest", help="escribe un manifiesto de release JSON")
    write.add_argument("--manifest", required=True)
    write.add_argument("--apk", required=True)
    write.add_argument("--out")
    write.set_defaults(func=cmd_write_manifest)

    verify = sub.add_parser("verify", help="verifica firma y datos del APK")
    verify.add_argument("--manifest", required=True)
    verify.add_argument("--apk", required=True)
    verify.add_argument("--apksigner")
    verify.set_defaults(func=cmd_verify)

    rollback = sub.add_parser("rollback-plan", help="plan de rollback entre dos manifiestos")
    rollback.add_argument("--current", required=True)
    rollback.add_argument("--previous", required=True)
    rollback.add_argument("--apk")
    rollback.set_defaults(func=cmd_rollback)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
