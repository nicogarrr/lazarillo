#!/usr/bin/env python3
"""Genera official-release.json del web-installer desde un APK ya firmado.

No firma nada y no lee ningun secreto: calcula SHA-256 y tamano del APK,
toma la version del AndroidManifest de LazarilloOS y la huella del firmante
de `apksigner verify --print-certs` (o de --signer-sha256 si se pasa a mano
tras revisarla). El JSON resultante es el que valida
apps/lazarilloos/web-installer/src/release.js; sin ese fichero (null) el
instalador web no instala nada, que es el estado honesto por defecto.

Uso:
    python3 scripts/make_official_release.py apps/lazarilloos/lazarilloos.apk
    python3 scripts/make_official_release.py <apk> --signer-sha256 <hex> \
        --out apps/lazarilloos/web-installer/official-release.json

Revisa la huella impresa contra la conocida antes de publicar el JSON:
publicar una huella distinta es declarar oficial otra clave de firma.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "apps/lazarilloos/AndroidManifest.xml"
DEFAULT_OUT = ROOT / "apps/lazarilloos/web-installer/official-release.json"
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
MAX_APK_BYTES = 64 * 1024 * 1024


def manifest_version(path: Path = MANIFEST) -> str:
    match = re.search(r'android:versionName="([^"]+)"',
                      path.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"sin versionName en {path}")
    return match.group(1)


def signer_sha256(apk: Path, apksigner: str = "apksigner") -> str:
    out = subprocess.run(
        [apksigner, "verify", "--print-certs", str(apk)],
        capture_output=True, text=True, timeout=120, check=False)
    if out.returncode != 0:
        raise ValueError(
            f"apksigner verify fallo ({out.returncode}): "
            f"{(out.stderr or out.stdout).strip()[:300]}")
    match = re.search(
        r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F:]+)",
        out.stdout)
    if not match:
        raise ValueError("apksigner no imprimio la huella SHA-256 del firmante")
    return match.group(1).replace(":", "").lower()


def build_release(apk: Path, version: str, signer: str) -> dict:
    data = apk.read_bytes()
    if not 0 < len(data) <= MAX_APK_BYTES:
        raise ValueError(f"APK fuera de rango: {len(data)} bytes")
    if not SHA256_RE.match(signer):
        raise ValueError(f"huella del firmante no es SHA-256 hex: {signer!r}")
    return {
        "version": version,
        "apkSha256": hashlib.sha256(data).hexdigest(),
        "signerSha256": signer,
        "apkBytes": len(data),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("apk", type=Path)
    parser.add_argument("--signer-sha256", default=None,
                        help="huella ya revisada; si falta se lee con apksigner")
    parser.add_argument("--apksigner", default="apksigner")
    parser.add_argument("--version", default=None,
                        help="por defecto, versionName del manifest")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if not args.apk.is_file():
        print(f"ERROR: no existe {args.apk}", file=sys.stderr)
        return 1
    try:
        release = build_release(
            args.apk,
            args.version or manifest_version(),
            (args.signer_sha256 or signer_sha256(args.apk, args.apksigner))
            .replace(":", "").lower(),
        )
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    args.out.write_text(json.dumps(release, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {args.out}: version={release['version']} "
          f"apkBytes={release['apkBytes']}")
    print(f"  apkSha256    {release['apkSha256']}")
    print(f"  signerSha256 {release['signerSha256']}")
    print("Revisa la huella contra la conocida ANTES de publicar este JSON.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
