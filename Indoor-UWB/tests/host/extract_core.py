#!/usr/bin/env python3
"""extract_core.py - extrae el nucleo matematico/de estado de uwb_tag.ino VERBATIM.

Genera generated/tag_core.cpp con las funciones y el estado global del sketch,
tal cual, dentro de `namespace tag`, mas un reset_state() para tests.

No se reimplementa nada: si el sketch cambia y la extraccion falla, falla aqui
(fail-loud), nunca genera una copia "parecida".

Uso: extract_core.py <ruta/a/uwb_tag.ino> <salida.cpp>
"""
import os
import re
import sys

# Funciones extraidas verbatim (cuerpo completo por emparejado de llaves).
FUNCTIONS = [
    "invertMatrix4x4",
    "calculateWLSQPosition",
    "refineGaussNewton",
    "kalmanFilterDistance",
    "kalmanFilterPosition3D",
    "calculateMedian",
    "isPlausibleDistance",
    "registerAnchorFailure",
    "applySoftLimits",
    "selectKalmanZInput",
    "floorFixRestorePz",
]

# Declaraciones de una linea extraidas verbatim (regex sobre el inicio de linea).
DECL_LINES = [
    r"float kalman_dist\[NUM_ANCHORS\]\[2\].*;",
    r"float kalman_dist_q.*;",
    r"float kalman_dist_r.*;",
    r"float kalman_x.*;",
    r"float kalman_y.*;",
    r"float kalman_z.*;",
    r"float kalman_p_x.*;",
    r"float kalman_p_y.*;",
    r"float kalman_p_z.*;",
    r"float kalman_r.*;",
    r"unsigned long last_wlsq_time.*;",
    r"float last_valid_position_3d\[3\].*;",
    r"const int MEDIAN_WINDOW_SIZE.*;",
    r"float median_buffer\[NUM_ANCHORS\]\[MEDIAN_WINDOW_SIZE\].*;",
    r"int median_idx\[NUM_ANCHORS\].*;",
    r"bool median_init\[NUM_ANCHORS\].*;",
    r"bool anchor_is_active\[NUM_ANCHORS\].*;",
    r"int anchor_fail_count\[NUM_ANCHORS\].*;",
    r"unsigned long anchor_inactive_ts\[NUM_ANCHORS\].*;",
    r"const int MAX_FAILURES.*;",
    r"const unsigned long RETRY_INTERVAL.*;",
]

# Declaraciones opcionales (lote 4: backoff por ancla; ausentes en el snapshot BEFORE).
DECL_LINES_OPT = [
    r"const unsigned long RETRY_BASE_MS.*;",
    r"unsigned long anchor_backoff_ms\[NUM_ANCHORS\].*;",
    r"static const float ANCHOR_BIAS_M.*;",
    r"constexpr float SOFT_LIMIT_MARGIN_Y.*;",
    r"constexpr float SOFT_LIMIT_Z_MIN.*;",
    r"constexpr float SOFT_LIMIT_Z_MAX.*;",
    r"constexpr float SOFT_LIMIT_DAMP.*;",
    r"constexpr float FLOOR_FIX_Z_MIN.*;",
    r"constexpr float FLOOR_FIX_Z_MAX.*;",
    r"constexpr float FLOOR_FIX_PZ_GROW.*;",
]

# #defines numericos simples (nombre -> obligatorio)
DEFINES = {
    "NUM_ANCHORS": True,
    "TAG_ID": True,
    "TDMA_SLOT_DURATION_MS": False,   # en main es `const unsigned long`
    "TDMA_CYCLE_MS": False,
    "TDMA_NUM_TAGS": False,           # solo existe en la rama de la PR #5
}

# Variables TDMA que en main se declaran como const unsigned long.
TDMA_CONSTS = [
    r"const unsigned long TDMA_SLOT_DURATION_MS.*;",
    r"const unsigned long TDMA_CYCLE_MS.*;",
    r"#define TDMA_NUM_TAGS.*",
    r"static_assert\(TAG_ID.*;",
]


def extract_function(src: str, name: str) -> str:
    m = re.search(r"^[\w].*\b" + re.escape(name) + r"\s*\(", src, re.MULTILINE)
    if not m:
        sys.exit(f"ERROR: no se encontro la funcion {name} en el sketch")
    start = m.start()
    brace = src.index("{", m.end() - 1)
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[start : i + 1]
    sys.exit(f"ERROR: llaves desbalanceadas extrayendo {name}")


def extract_block(src: str, start_pat: str, end: str = "};") -> str:
    m = re.search(start_pat, src, re.MULTILINE)
    if not m:
        sys.exit(f"ERROR: no se encontro el bloque {start_pat}")
    e = src.index(end, m.start()) + len(end)
    return src[m.start() : e]


def display_path(p: str) -> str:
    """Ruta para la cabecera: relativa a Indoor-UWB/ si es posible.

    Una ruta absoluta haria que el fichero generado dependiera de la maquina
    (diff espurio al regenerar desde otro checkout); con la relativa el
    resultado es byte-identico en cualquier clone.
    """
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    rel = os.path.relpath(os.path.abspath(p), root)
    return rel if not rel.startswith("..") else os.path.basename(p)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("uso: extract_core.py <uwb_tag.ino> <salida.cpp>")
    sketch_path, out_path = sys.argv[1], sys.argv[2]
    src = open(sketch_path, encoding="utf-8").read()

    chunks = []
    defines_found = {}
    for name, required in DEFINES.items():
        m = re.search(r"^#define\s+" + name + r"\b.*$", src, re.MULTILINE)
        if m:
            defines_found[name] = m.group(0).strip()
        elif required:
            sys.exit(f"ERROR: no se encontro #define {name}")
    for d in defines_found.values():
        chunks.append(d)
    for pat in TDMA_CONSTS:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"$", src, re.MULTILINE)
        if m:
            chunks.append(m.group(0).strip())
    chunks.append(extract_block(src, r"^const float anchorsPos\[NUM_ANCHORS\]\[3\]"))
    for pat in DECL_LINES:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"\s*$", src, re.MULTILINE)
        if not m:
            sys.exit(f"ERROR: no se encontro la declaracion /{pat}/")
        chunks.append(m.group(0).strip())
    for pat in DECL_LINES_OPT:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"\s*$", src, re.MULTILINE)
        if m:
            chunks.append(m.group(0).strip())
    skip_missing = set(filter(None, os.environ.get("EXTRACT_SKIP_MISSING", "").split(",")))
    for fn in FUNCTIONS:
        if fn in skip_missing and not re.search(r"^[\w].*\b" + re.escape(fn) + r"\s*\(", src, re.MULTILINE):
            print(f"AVISO: se omite {fn} (ausente en {sketch_path}; EXTRACT_SKIP_MISSING)", file=sys.stderr)
            continue
        chunks.append(extract_function(src, fn))

    has_num_tags = "TDMA_NUM_TAGS" in defines_found or any(
        "TDMA_NUM_TAGS" in c for c in chunks
    )

    header = f"""// GENERADO por tests/host/extract_core.py desde {display_path(sketch_path)}
// NO EDITAR A MANO: regenerar con run_all.sh.
// Todo el codigo dentro de namespace tag es texto VERBATIM del sketch
// (funciones completas + estado global + anchorsPos + constantes).
#include <cmath>
#include <math.h>
#include <cstdint>

namespace tag {{
using std::fabs; using std::pow; using std::sqrt;
using std::isnan; using std::isinf;

{'#define HOST_HAS_TDMA_NUM_TAGS 1' if has_num_tags else '#define HOST_HAS_TDMA_NUM_TAGS 0'}
"""
    reset = """
// Reinicia el estado extraido a sus valores iniciales (los del boot del tag).
void reset_state() {
  for (int i = 0; i < NUM_ANCHORS; i++) {
    kalman_dist[i][0] = 0.0f; kalman_dist[i][1] = 0.0f;
    median_idx[i] = 0; median_init[i] = false;
    for (int j = 0; j < MEDIAN_WINDOW_SIZE; j++) median_buffer[i][j] = 0.0f;
  }
  kalman_x = 0.0f; kalman_y = 0.0f; kalman_z = 0.0f;
  kalman_p_x = 1.0f; kalman_p_y = 1.0f; kalman_p_z = 1.0f;
  last_wlsq_time = 0;
  last_valid_position_3d[0] = 0.0f;
  last_valid_position_3d[1] = 0.0f;
  last_valid_position_3d[2] = 0.0f;
}
}  // namespace tag
"""
    body = "\n\n".join(chunks)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n" + body + "\n" + reset)
    print(f"OK: {len(chunks)} fragmentos verbatim -> {out_path}")


if __name__ == "__main__":
    main()
