#!/usr/bin/env python3
"""extract_core.py - extrae el nucleo matematico/de estado de uwb_tag.ino VERBATIM.

Genera generated/tag_core.cpp con las funciones y el estado global del sketch,
tal cual, dentro de `namespace tag`, mas un reset_state() para tests.

No se reimplementa nada: si el sketch cambia y la extraccion falla, falla aqui
(fail-loud), nunca genera una copia "parecida".

Robustez (carril 8, banco host):
  - El emparejado de llaves ignora comentarios, literales (cadena/caracter) y
    raw strings C++ (R"delim(...)delim", usadas por el HTML de la web UI):
    una llave dentro de un comentario o un string ya no trunca ni extiende
    la extraccion en silencio.
  - Si hay un prototipo (declaracion con `;`) antes de la definicion, se
    extrae la DEFINICION; si solo hay prototipo, error.
  - reset_state() se GENERA desde los inicializadores verbatim de las propias
    declaraciones extraidas: reinicia TODO el estado global no-const (incl.
    anchor_is_active / anchor_fail_count / anchor_inactive_ts /
    anchor_backoff_ms), no una copia mantenida a mano que pueda derivar.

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
    r"float anchorsPos\[NUM_ANCHORS\]\[3\];",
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
    # Estado nuevo del tag (semilla Kalman / caducidad de la mediana):
    # las funciones extraidas lo usan; sin declararlo el pipeline host
    # no compila (rojo real del banco tuning, 2026-12-13).
    r"bool kalman_dist_init\[NUM_ANCHORS\].*;",
    r"unsigned long median_last_ms\[NUM_ANCHORS\].*;",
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


def mask_comments_and_literals(src: str) -> str:
    """Devuelve `src` con el contenido de comentarios y literales (string,
    char, raw strings C++) sustituido por espacios, preservando longitudes y
    saltos de linea para que los indices sigan siendo validos sobre el
    texto original.

    Se usa para BUSCAR (llaves, prototipos) sin que una llave dentro de un
    comentario o de un literal rompa el emparejado; el texto extraido sale
    siempre del `src` original (verbatim).
    """
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":          # comentario de linea
            j = i
            while j < n and src[j] != "\n":
                out[j] = " "
                j += 1
            i = j
        elif c == "/" and i + 1 < n and src[i + 1] == "*":        # comentario de bloque
            j = i
            while j + 1 < n and not (src[j] == "*" and src[j + 1] == "/"):
                if src[j] != "\n":
                    out[j] = " "
                j += 1
            if j + 1 >= n:
                sys.exit("ERROR: comentario de bloque sin cerrar")
            out[j] = out[j + 1] = " "
            i = j + 2
        elif (c == '"' and i > 0 and src[i - 1] == "R"
              and (i < 2 or not (src[i - 2].isalnum() or src[i - 2] == "_"))):
            # raw string C++: R"delim( ... )delim"  (el HTML de la web UI)
            paren = src.find("(", i + 1)
            bad = (paren == -1 or paren - (i + 1) > 16
                   or any(ch in " \\()" for ch in src[i + 1 : paren]))
            if bad:
                sys.exit('ERROR: raw string R" mal formada')
            delim = src[i + 1 : paren]
            terminator = ")" + delim + '"'
            end = src.find(terminator, paren + 1)
            if end == -1:
                sys.exit('ERROR: raw string R" sin cierre')
            for j in range(i, end + len(terminator)):
                if src[j] != "\n":
                    out[j] = " "
            i = end + len(terminator)
        elif c == '"' or c == "'":                                # literal
            quote = c
            j = i + 1
            while j < n:
                if src[j] == "\\":
                    out[j] = " "
                    if j + 1 < n and src[j + 1] != "\n":
                        out[j + 1] = " "
                    j += 2
                    continue
                if src[j] == quote:
                    break
                if src[j] != "\n":
                    out[j] = " "
                j += 1
            if j >= n:
                sys.exit(f"ERROR: literal {quote} sin cerrar")
            out[j] = " "                                          # comilla de cierre
            i = j + 1
        else:
            i += 1
    return "".join(out)


def find_definition(masked: str, name: str) -> int:
    """Indice de inicio de la DEFINICION de `name` (linea que empieza por
    caracter de palabra y a la que sigue `{` antes que `;`). Ignora
    prototipos y llamadas; error si no hay definicion."""
    for m in re.finditer(r"^[\w].*\b" + re.escape(name) + r"\s*\(", masked, re.MULTILINE):
        brace = masked.find("{", m.end() - 1)
        semi = masked.find(";", m.end() - 1)
        if semi != -1 and (brace == -1 or semi < brace):
            continue  # prototipo o llamada: no hay cuerpo
        if brace == -1:
            continue
        return m.start()
    sys.exit(f"ERROR: no se encontro la definicion de {name} en el sketch")


def match_brace(masked: str, open_idx: int, what: str) -> int:
    """Indice un-pasado-el-final de la llave que cierra masked[open_idx]."""
    depth = 0
    for i in range(open_idx, len(masked)):
        if masked[i] == "{":
            depth += 1
        elif masked[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    sys.exit(f"ERROR: llaves desbalanceadas extrayendo {what}")


def extract_function(src: str, masked: str, name: str) -> str:
    start = find_definition(masked, name)
    brace = masked.index("{", start)
    return src[start : match_brace(masked, brace, name)]


def extract_block(src: str, masked: str, start_pat: str) -> str:
    """Bloque desde start_pat hasta su llave balanceada de cierre + ';'."""
    m = re.search(start_pat, masked, re.MULTILINE)
    if not m:
        sys.exit(f"ERROR: no se encontro el bloque {start_pat}")
    brace = masked.find("{", m.end() - 1)
    if brace == -1:
        sys.exit(f"ERROR: el bloque {start_pat} no contiene '{{'")
    end = match_brace(masked, brace, start_pat)
    semi = masked.find(";", end)
    if semi == -1 or masked[end:semi].strip():
        sys.exit(f"ERROR: el bloque {start_pat} no cierra con '}};'")
    return src[m.start() : semi + 1]


# Declaracion global de una linea: [static] [const|constexpr] tipo nombre[dims] [= init];
DECL_RE = re.compile(
    r"^(?P<prefix>(?:(?:static|const|constexpr)\s+)*[\w][\w\s:\*]*?)\s*"
    r"(?P<name>\w+)\s*(?P<dims>(?:\[[^\]]*\])*)\s*(?:=\s*(?P<init>.*?))?\s*;",
    re.DOTALL,
)


def parse_decl(chunk: str):
    """(name, dims, init|None, es_const) de una declaracion extraida."""
    line = chunk.split(";")[0] + ";"
    m = DECL_RE.match(line.strip())
    if not m:
        sys.exit(f"ERROR: no se pudo parsear la declaracion {chunk!r}")
    is_const = bool(re.search(r"\b(const|constexpr)\b", m.group("prefix")))
    return m.group("name"), m.group("dims"), m.group("init"), is_const


def gen_reset(decl_chunks):
    """reset_state() generado desde los inicializadores verbatim del sketch.

    Arrays: copia local const con el inicializador verbatim + memcpy.
    Escalares: asignacion del inicializador verbatim.
    Sin inicializador: valor de boot de un global (zero-init): memset / {}.
    Declaraciones const/constexpr: no se reinician (no pueden cambiar).
    Devuelve (codigo, n_variables_reiniciadas)."""
    lines = [
        "// Reinicia TODO el estado extraido no-const a sus valores de boot.",
        "// GENERADO desde los inicializadores verbatim del propio sketch:",
        "// si el sketch cambia un valor inicial, reset_state() lo refleja solo.",
        "void reset_state() {",
    ]
    n_reset = 0
    for chunk in decl_chunks:
        name, dims, init, is_const = parse_decl(chunk)
        if is_const:
            continue
        n_reset += 1
        if name == "anchorsPos":
            # La geometria runtime arranca como copia del default de fabrica
            # (loadAnchorConfig en el sketch): el reset reproduce ese boot.
            lines.append("  std::memcpy(anchorsPos, anchorsPosDefault, sizeof anchorsPos);")
            continue
        if dims:
            if init is not None:
                decl_izq = chunk.split("=")[0].strip()
                init_decl = decl_izq.replace(name, name + "__init", 1)
                lines += [
                    "  {",
                    f"    const {init_decl} = {init};",
                    f"    std::memcpy({name}, {name}__init, sizeof {name});",
                    "  }",
                ]
            else:
                lines.append(f"  std::memset({name}, 0, sizeof {name});")
        else:
            if init is not None:
                lines.append(f"  {name} = {init};")
            else:
                lines.append(f"  {name} = {{}};")
    lines.append("}")
    return "\n".join(lines), n_reset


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
    masked = mask_comments_and_literals(src)

    chunks = []
    decl_chunks = []
    defines_found = {}
    for name, required in DEFINES.items():
        m = re.search(r"^#define\s+" + name + r"\b.*$", masked, re.MULTILINE)
        if m:
            defines_found[name] = src[m.start():m.end()].strip()
        elif required:
            sys.exit(f"ERROR: no se encontro #define {name}")
    for d in defines_found.values():
        chunks.append(d)
    for pat in TDMA_CONSTS:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"[ \t]*$", masked, re.MULTILINE)
        if m:
            chunks.append(src[m.start():m.end()].strip())
    if re.search(r"^const float anchorsPosDefault\[NUM_ANCHORS\]\[3\]", masked, re.MULTILINE):
        chunks.append(extract_block(src, masked, r"^const float anchorsPosDefault\[NUM_ANCHORS\]\[3\]"))
    else:
        # Sketch antiguo (snapshot BEFORE pre-r3): la geometria era el array
        # const anchorsPos. Se renombra a anchorsPosDefault para que el core
        # generado sea uniforme (boot estatico + reset_state lo usan); el
        # array runtime anchorsPos se sintetiza en el bucle de DECL_LINES.
        block = extract_block(src, masked, r"^const float anchorsPos\[NUM_ANCHORS\]\[3\]")
        chunks.append(block.replace("anchorsPos", "anchorsPosDefault"))
    for pat in DECL_LINES:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"[ \t]*$", masked, re.MULTILINE)
        if not m and pat.startswith(r"float anchorsPos\["):
            # Sintetizado: sketch antiguo sin array runtime (ver arriba).
            chunk = "float anchorsPos[NUM_ANCHORS][3];"
            chunks.append(chunk)
            decl_chunks.append(chunk)
            continue
        if not m:
            sys.exit(f"ERROR: no se encontro la declaracion /{pat}/")
        chunk = src[m.start():m.end()].strip()
        chunks.append(chunk)
        decl_chunks.append(chunk)
    for pat in DECL_LINES_OPT:
        m = re.search(r"^" + pat.replace(".*;", ".*;.*") + r"[ \t]*$", masked, re.MULTILINE)
        if m:
            chunk = src[m.start():m.end()].strip()
            chunks.append(chunk)
            decl_chunks.append(chunk)
    skip_missing = set(filter(None, os.environ.get("EXTRACT_SKIP_MISSING", "").split(",")))
    for fn in FUNCTIONS:
        if fn in skip_missing and not re.search(r"^[\w].*\b" + re.escape(fn) + r"\s*\(", masked, re.MULTILINE):
            print(f"AVISO: se omite {fn} (ausente en {sketch_path}; EXTRACT_SKIP_MISSING)", file=sys.stderr)
            continue
        chunks.append(extract_function(src, masked, fn))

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
#include <cstring>

namespace tag {{
using std::fabs; using std::pow; using std::sqrt;
using std::isnan; using std::isinf;

{'#define HOST_HAS_TDMA_NUM_TAGS 1' if has_num_tags else '#define HOST_HAS_TDMA_NUM_TAGS 0'}
"""
    reset_body, n_reset = gen_reset(decl_chunks)
    reset = "\n" + reset_body + "\n}  // namespace tag\n"
    body = "\n\n".join(chunks)
    # anchorsPos ya no es const (config runtime de la casa): en el sketch su
    # valor de boot es el default de fabrica via loadAnchorConfig(). El core
    # generado reproduce ese boot con un inicializador estatico, para que
    # todo consumidor (pipeline, emulador, harness) vea la geometria real aun
    # sin llamar a reset_state() antes.
    boot = (
        "\n// Boot de anchorsPos: copia del default de fabrica, como loadAnchorConfig()\n"
        "// en el sketch cuando no hay config de casa valida en NVS.\n"
        "struct AnchorsPosBoot {\n"
        "  AnchorsPosBoot() { std::memcpy(anchorsPos, anchorsPosDefault, sizeof anchorsPos); }\n"
        "};\n"
        "static AnchorsPosBoot anchors_pos_boot;\n"
    )
    body = body + boot
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "\n" + body + "\n" + reset)
    print(f"OK: {len(chunks)} fragmentos verbatim -> {out_path} "
          f"(reset_state cubre {n_reset} variables de estado)")


if __name__ == "__main__":
    main()
