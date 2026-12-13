#!/usr/bin/env python3
"""Falla si reaparece el nombre anterior fuera de la atribucion legal.

La cadena se construye en tiempo de ejecucion para que este propio guardia no
contenga el nombre prohibido. Permitidos: LICENSE.apps, NOTICE y LICENSES/
(avisos de copyright MIT) y las lineas de cabecera de procedencia de los
ficheros importados. En la interfaz y en el resto del codigo, nunca.
"""
from pathlib import Path
import os
import sys

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
NEEDLE = "ab" + "uel"
ALLOW = {"LICENSE.apps", "NOTICE"}
ALLOW_DIRS = ("LICENSES/",)
# Lineas de procedencia/comparacion con el upstream importado (MIT): el nombre
# anterior solo puede aparecer refiriendose a ese proyecto de terceros, nunca
# como marca propia. Marcadores de contexto, no el nombre a secas.
_UP = NEEDLE + "oos"
PROVENANCE = (
    "importado de " + NEEDLE,
    "importadas de " + NEEDLE,
    "importacion " + _UP,
    "importaci\u00f3n " + _UP,
    "adaptado de " + NEEDLE,
    "copyright (c) 2026 " + NEEDLE,
    "copyright: \u00a9 2026 " + NEEDLE,
    "licenses/" + NEEDLE,
    "movil-" + NEEDLE + "os",
    "origen: " + _UP,
    _UP + " v0.3.0",
    "de " + _UP,
    "sobre " + _UP,
    _UP + " confiaba",
    _UP + " usa ",
    _UP + " tal cual",
)
SKIP_DIRS = {
    ".git", "node_modules", "build", "dist", ".gradle", ".idea",
    "DerivedData", "Pods", "__pycache__", ".venv", "venv", "target",
    ".toolchain",  # SDKs de terceros regenerables (bootstrap, gitignored)
}
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".apk",
    ".jks", ".keystore", ".zip", ".gz", ".bin", ".o", ".a", ".so",
    ".dll", ".exe", ".woff", ".woff2", ".ttf", ".mp3", ".mp4", ".wav",
    ".ogg",
}

bad = []
for dp, dns, fns in os.walk(ROOT):
    dns[:] = [d for d in dns if d not in SKIP_DIRS]
    for fn in fns:
        p = Path(dp) / fn
        rel = p.relative_to(ROOT).as_posix()
        if rel in ALLOW or rel.startswith(ALLOW_DIRS) or p.suffix.lower() in BINARY_EXT:
            continue
        if NEEDLE in rel.lower():
            bad.append(f"{rel}: nombre anterior en la ruta")
            continue
        try:
            if p.stat().st_size > 2_000_000:
                continue
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            if NEEDLE in low and not any(mark in low for mark in PROVENANCE):
                bad.append(f"{rel}:{n}: {line.strip()[:160]}")

if bad:
    print("FALLO: nombre anterior fuera de la atribucion legal", file=sys.stderr)
    for item in bad:
        print(item, file=sys.stderr)
    sys.exit(1)
print("branding: sin nombre anterior fuera de la atribucion legal")
