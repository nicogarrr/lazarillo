#!/usr/bin/env python3
"""test_webui.py - invariantes de la web UI embebida en uwb_tag.ino.

Extrae INDEX_HTML y el bloque de broadcast WS del sketch y verifica las
propiedades que atacan el lag medido (ver measure_*.mjs):
  W1 el punto del tag NO usa transicion CSS (doble suavizado con el lerp JS)
  W2 el lerp es por dt (constante de tiempo, no factor por frame)
  W3 los circulos de distancia se actualizan por transform (sin reflow)
  W4 el broadcast WS es por fix nuevo (seq), no polling a 50 Hz
  W5 no se serializa JSON de /ws sin clientes conectados
  W6 cleanupClients no va en el camino caliente (1 Hz)
"""
import re, sys

SKETCH = sys.argv[1] if len(sys.argv) > 1 else "../../../firmware/tag/uwb_tag/uwb_tag.ino"
src = open(SKETCH).read()
m = re.search(r'R"rawliteral\((.*?)\)rawliteral"', src, re.S)
assert m, "INDEX_HTML no encontrado"
html = m.group(1)
fails = []

def check(name, ok, detail):
    print(f"TEST {name:<44} {'PASS' if ok else 'FAIL'}  {detail}")
    if not ok: fails.append(name)

tagpoint = re.search(r'\.tag-point\s*\{(.*?)\}', html, re.S).group(1)
check("W1 tag-point sin transition CSS", not re.search(r"transition\\s*:", tagpoint), "")
check("W2 lerp por dt (tau)", "LERP_TAU_S" in html and "Math.exp(-dt" in html, "")
check("W3 circulos por transform scale", "scale(${" in html and "circle.style.width" not in html, "")
ws = re.search(r'WebSocket Broadcast(.*?)\n        \}', src, re.S).group(1)
check("W4 broadcast por seq nuevo", "global_seq != last_sent_seq" in ws, "")
check("W5 sin serializar sin clientes", ws.index("ws.count() > 0") < ws.index("getDataJson"), "")
check("W6 cleanupClients a 1 Hz", "lastCleanup > 1000" in ws, "")
check("W7 encuadre desde anclas (vizBounds)", "function vizBounds()" in html and "VIZ_MARGIN_X" in html and "const minX = -0.5, maxX = 11.1" not in html, "")
print("WEBUI TESTS:", "TODO PASS" if not fails else "HAY FALLOS")
sys.exit(0 if not fails else 1)
