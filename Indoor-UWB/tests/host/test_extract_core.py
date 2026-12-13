#!/usr/bin/env python3
"""test_extract_core.py - regresiones de la extraccion verbatim + reset_state.

Fail-closed: cualquier desviacion rompe el banco (rc != 0). Cubre:

  R1 reset total: harness compilado contra el sketch REAL que salva el
     estado global en boot, lo ensucia entero (memset 0xAA) y exige que
     reset_state() lo restaure bit a bit - incluidas anchor_is_active,
     anchor_fail_count, anchor_inactive_ts y anchor_backoff_ms, que la
     version anterior del reset NO restauraba.
     La lista de variables la genera el propio test parseando las
     declaraciones con extract_core (no hay copia a mano que derive).
  R2 llaves en comentarios/strings dentro de una funcion no truncan ni
     extienden la extraccion.
  R3 prototipo antes de definicion: se extrae la DEFINICION.
  R4 funcion requerida ausente => extract_core.py FALLA.
  R5 llaves desbalanceadas => extract_core.py FALLA.
  R6 raw string C++ (R"delim(...)delim") con llaves y comillas dentro
     (patron del HTML embebido del sketch) no rompe la extraccion.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(TESTS, ".."))
SKETCH = os.path.join(ROOT, "firmware", "tag", "uwb_tag", "uwb_tag.ino")
EXTRACT = os.path.join(HERE, "extract_core.py")

sys.path.insert(0, HERE)
import extract_core as ec

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ---------------------------------------------------------------- R1
def r1_reset_total(tmp):
    gen = os.path.join(tmp, "tag_core.cpp")
    p = run([sys.executable, EXTRACT, SKETCH, gen])
    if p.returncode != 0:
        check("R1 reset total (extraccion)", False, p.stderr[-300:])
        return

    # lista de variables de estado desde las propias declaraciones extraidas
    src = open(SKETCH, encoding="utf-8").read()
    masked = ec.mask_comments_and_literals(src)
    decl_chunks = []
    for pat in ec.DECL_LINES + ec.DECL_LINES_OPT:
        m = __import__("re").search(r"^" + pat.replace(".*;", ".*;.*") + r"[ \t]*$",
                                    masked, __import__("re").MULTILINE)
        if m:
            decl_chunks.append(src[m.start():m.end()].strip())
    saves, dirties, cmps = [], [], []
    n_vars = 0
    for chunk in decl_chunks:
        name, dims, init, is_const = ec.parse_decl(chunk)
        if is_const:
            continue
        n_vars += 1
        decl_izq = chunk.split("=")[0].strip()
        if dims:
            saved_decl = decl_izq.replace(name, f"saved_{name}", 1)
            ref = name  # los arrays decaen a puntero
        else:
            # escalar: se guarda como array de 1 para usar memcpy/memcmp
            saved_decl = decl_izq.replace(name, f"saved_{name}[1]", 1)
            ref = f"&{name}"
        saves.append(f"  static {saved_decl};")
        if name == "anchorsPos":
            # anchorsPos arranca como copia de anchorsPosDefault
            # (loadAnchorConfig en el sketch): ese es su valor de boot.
            saves.append(f"  std::memcpy(saved_{name}, anchorsPosDefault, sizeof {name});")
        else:
            saves.append(f"  std::memcpy(saved_{name}, {ref}, sizeof {name});")
        dirties.append(f"  std::memset({ref}, 0xAA, sizeof {name});")
        cmps.append(f'  if (std::memcmp(saved_{name}, {ref}, sizeof {name})) '
                    f'{{ printf("FAIL reset_state: {name}\\n"); n_fail++; }}')
    harness = f"""#include <cstring>
#include <cstdio>
// el codigo extraido usa millis() (registerAnchorFailure); el harness lo
// provee, igual que pipeline.cpp
static unsigned long millis() {{ return 0; }}
#include "{gen}"
using namespace tag;
int main() {{
  int n_fail = 0;
{chr(10).join(saves)}
  // ensucia TODO el estado extraido
{chr(10).join(dirties)}
  reset_state();
{chr(10).join(cmps)}
  printf(n_fail ? "RESET: %d variables NO restauradas\\n" : "RESET: ALL PASS\\n", n_fail);
  return n_fail ? 1 : 0;
}}
"""
    hp = os.path.join(tmp, "test_reset.cpp")
    open(hp, "w").write(harness)
    b = run(["g++", "-std=c++17", "-Wall", "-Wextra", hp, "-o", os.path.join(tmp, "test_reset")])
    if b.returncode != 0:
        check("R1 reset total (compilacion harness)", False, b.stderr[-500:])
        return
    r = run([os.path.join(tmp, "test_reset")])
    check(f"R1 reset_state restaura las {n_vars} variables de estado",
          r.returncode == 0, (r.stdout + r.stderr)[-400:])


# ------------------------------------------------- sketch sintetico
SYNTH = """#define NUM_ANCHORS 6
#define TAG_ID 1
const unsigned long TDMA_SLOT_DURATION_MS = 100;
const unsigned long TDMA_CYCLE_MS = 100;
const float anchorsPosDefault[NUM_ANCHORS][3] = {
  {0.0, 0.0, 2.2}, {1.0, 0.0, 2.2}, {0.0, 1.0, 2.2},
  {1.0, 1.0, 2.2}, {2.0, 0.0, 2.2}, {0.0, 2.0, 2.2}
};
float anchorsPos[NUM_ANCHORS][3];
float kalman_dist[NUM_ANCHORS][2] = { {0} };
bool kalman_dist_init[NUM_ANCHORS] = {false};
float kalman_dist_q = 0.06;
float kalman_dist_r = 0.06;
float kalman_x = 0.0;
float kalman_y = 0.0;
float kalman_z = 0.0;
float kalman_p_x = 1.0;
float kalman_p_y = 1.0;
float kalman_p_z = 1.0;
float kalman_r = 0.05;
unsigned long last_wlsq_time = 0;
float last_valid_position_3d[3] = {0.0, 0.0, 0.0};
const int MEDIAN_WINDOW_SIZE = 5;
float median_buffer[NUM_ANCHORS][MEDIAN_WINDOW_SIZE] = {0};
int median_idx[NUM_ANCHORS] = {0};
bool median_init[NUM_ANCHORS] = {false};
unsigned long median_last_ms[NUM_ANCHORS] = {0};
bool anchor_is_active[NUM_ANCHORS] = {true, true, true, true, true, true};
int anchor_fail_count[NUM_ANCHORS] = {0};
unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};
const int MAX_FAILURES = 3;
const unsigned long RETRY_INTERVAL = 5000;
const unsigned long RETRY_BASE_MS = 250;
unsigned long anchor_backoff_ms[NUM_ANCHORS] = {0};
%(proto)s
bool invertMatrix4x4(float A[4][4], float O[4][4]) { return true; }
float calculateWLSQPosition() { return 0.0; }
float refineGaussNewton() { return 0.0; }
float kalmanFilterDistance() { return 0.0; }
float kalmanFilterPosition3D() { return 0.0; }
float calculateMedian() {
  // una llave en comentario: } no cierra la funcion
  const char* s = "{ tampoco esta en un string }";
  char c = '}';
  return 42.0;  // MARCA_FINAL
}
bool isPlausibleDistance(float d) { return d > 0; }
static void registerAnchorFailure(int a) { anchor_fail_count[a]++; }
float applySoftLimits() { return 0.0; }
float selectKalmanZInput() { return 0.0; }
float floorFixRestorePz() { return 0.0; }
%(raw)s
float despuesDelRaw() { return 7.0; }
"""


def synth_extract(tmp, name, sketch):
    sp = os.path.join(tmp, name + ".ino")
    op = os.path.join(tmp, name + ".cpp")
    open(sp, "w").write(sketch)
    return run([sys.executable, EXTRACT, sp, op]), op


def r2_llaves_en_comentarios(tmp):
    p, op = synth_extract(tmp, "r2", SYNTH % {"proto": "", "raw": ""})
    ok = p.returncode == 0 and "MARCA_FINAL" in open(op).read()
    check("R2 llaves en comentario/string/char no truncan la extraccion",
          ok, p.stderr[-300:])


def r3_prototipo(tmp):
    p, op = synth_extract(tmp, "r3", SYNTH % {
        "proto": "float calculateMedian();  // prototipo antes de la definicion",
        "raw": ""})
    ok = p.returncode == 0 and "MARCA_FINAL" in open(op).read()
    check("R3 prototipo antes de definicion: se extrae la definicion",
          ok, p.stderr[-300:])


def r4_funcion_ausente(tmp):
    sin = SYNTH.replace("bool isPlausibleDistance(float d) { return d > 0; }", "")
    p, _ = synth_extract(tmp, "r4", sin % {"proto": "", "raw": ""})
    check("R4 funcion requerida ausente => fallo de la extraccion",
          p.returncode != 0 and "isPlausibleDistance" in p.stderr)


def r5_desbalanceada(tmp):
    roto = SYNTH.replace("float floorFixRestorePz() { return 0.0; }",
                         "float floorFixRestorePz() { return 0.0;")
    p, _ = synth_extract(tmp, "r5", roto % {"proto": "", "raw": ""})
    check("R5 llaves desbalanceadas => fallo de la extraccion", p.returncode != 0)


def r6_raw_string(tmp):
    raw = 'const char* HTML = R"rawliteral(<html><script>if (a) { f("}"); }</script></html>)rawliteral";'
    p, op = synth_extract(tmp, "r6", SYNTH % {"proto": "", "raw": raw})
    ok = p.returncode == 0 and "despuesDelRaw" not in open(op).read() \
        and "MARCA_FINAL" in open(op).read()
    check("R6 raw string con llaves/comillas no rompe la extraccion",
          ok, p.stderr[-300:])


def main():
    tmp = tempfile.mkdtemp(prefix="test_extract_core_")
    r1_reset_total(tmp)
    r2_llaves_en_comentarios(tmp)
    r3_prototipo(tmp)
    r4_funcion_ausente(tmp)
    r5_desbalanceada(tmp)
    r6_raw_string(tmp)
    print(f"\n{len(fails)} fallos" if fails else "\nEXTRACT CORE: ALL PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
