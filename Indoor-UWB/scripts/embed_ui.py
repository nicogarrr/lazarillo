#!/usr/bin/env python3
"""embed_ui.py - copia ui/index.html dentro de INDEX_HTML de uwb_tag.ino.
Uso: embed_ui.py [--check]   (--check: sale 1 si el sketch no coincide con ui/index.html)"""
import os, re, sys
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sk = os.path.join(root, "firmware/tag/uwb_tag/uwb_tag.ino")
html = open(os.path.join(root, "ui/index.html")).read()
assert ')rawliteral"' not in html
src = open(sk).read()
pat = re.compile(r'(const char INDEX_HTML\[\] PROGMEM = R"rawliteral\()(.*?)(\)rawliteral";)', re.S)
m = pat.search(src); assert m, "INDEX_HTML no encontrado"
new = "\n" + html
if "--check" in sys.argv:
    ok = m.group(2) == new; print("OK" if ok else "DESINCRONIZADO: ejecutar scripts/embed_ui.py"); sys.exit(0 if ok else 1)
open(sk, "w").write(src[:m.start(2)] + new + src[m.end(2):]); print("embebido: %d bytes" % len(html))
