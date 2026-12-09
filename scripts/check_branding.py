#!/usr/bin/env python3
"""Falla si reaparece el nombre anterior fuera del aviso legal de LICENSE.apps.

La cadena se construye en tiempo de ejecucion para que este propio guardia no
contenga el nombre prohibido. El unico fichero permitido es LICENSE.apps, que
conserva el copyright MIT original por obligacion legal.
"""
from pathlib import Path
import os
import sys

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
NEEDLE = "ab" + "uel"
ALLOW = {"LICENSE.apps"}
SKIP_DIRS = {
    ".git", "node_modules", "build", "dist", ".gradle", ".idea",
    "DerivedData", "Pods", "__pycache__", ".venv", "venv", "target",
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
        if rel in ALLOW or p.suffix.lower() in BINARY_EXT:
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
            if NEEDLE in line.lower():
                bad.append(f"{rel}:{n}: {line.strip()[:160]}")

if bad:
    print("FALLO: nombre anterior fuera de LICENSE.apps", file=sys.stderr)
    for item in bad:
        print(item, file=sys.stderr)
    sys.exit(1)
print("branding: sin nombre anterior fuera de LICENSE.apps")
