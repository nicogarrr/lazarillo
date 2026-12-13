#!/usr/bin/env python3
"""test_ws_json.py - EJECUTA getDataJson() de uwb_tag.ino (extraida VERBATIM) con
ArduinoJson real. Contrato /ws y /data: sin origen falso (0,0), null en no finitos,
'resp' por ancla, overflow detectado. SIMULADO (host, sin hardware).
Necesita ArduinoJson.h (ARDUINOJSON_SRC o ~/Arduino/libraries/ArduinoJson/src); si
no esta, se omite con aviso (igual que test_json_sizes)."""
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
SKETCH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "../../../firmware/tag/uwb_tag/uwb_tag.ino")
AJ = os.environ.get("ARDUINOJSON_SRC", os.path.expanduser("~/Arduino/libraries/ArduinoJson/src"))
if not os.path.exists(os.path.join(AJ, "ArduinoJson.h")):
    print("(test_ws_json omitido: ArduinoJson.h no encontrado)"); sys.exit(0)
src = open(SKETCH).read()
i = src.index("size_t getDataJson(char* out, size_t out_len) {")
depth, j = 0, src.index("{", i)
k = j
while True:
    if src[k] == "{": depth += 1
    elif src[k] == "}":
        depth -= 1
        if depth == 0: break
    k += 1
# Incluir la variante interna y ejecutar el bloque real de TaskComms sin hilos.
fn = src[src.index("size_t getDataJson("):k + 1]
start = src.index("// 3. WebSocket Broadcast")
broadcast = src[start:src.index("vTaskDelay(1)", start)]
def build(n_anchors):
    return f'''
#include <cmath>
#include <cstring>
#include <cstdio>
#include <cstdint>
#include <ArduinoJson.h>
#include "Arduino.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "ESPAsyncWebServer.h"
#define NUM_ANCHORS {n_anchors}
static int ID_PONG[NUM_ANCHORS];
SemaphoreHandle_t dataMutex = nullptr;
float global_anchor_distance[NUM_ANCHORS]; float global_pot_sig[NUM_ANCHORS]; float global_anchor_fp[NUM_ANCHORS];
bool global_anchor_nlos[NUM_ANCHORS]; bool global_anchor_resp[NUM_ANCHORS];
float global_tagPositionX, global_tagPositionY, global_tagPositionZ; bool global_fix_valid;
uint32_t global_seq, boot_id; float global_sigma[3]; unsigned long global_fix_age_ms; bool global_z_clamped;
{fn}
static AsyncWebSocket ws("/ws");
static void tick(unsigned long now) {{
    mock_millis = now;
    static unsigned long lastWsSend = 0;
    {broadcast}
}}
static void flush(const char* name) {{
    printf("%s\\t[", name);
    for (size_t i = 0; i < ws.sent.size(); i++)
        printf("%s%s", i ? "," : "", ws.sent[i].c_str());
    puts("]");
    ws.sent.clear();
}}
static void scen(const char* name, float x, unsigned long age, bool fv, float d0, bool r0, uint32_t seq) {{
  for (int i = 0; i < NUM_ANCHORS; i++) {{ ID_PONG[i] = i + 1; global_anchor_distance[i] = 2.0f; global_pot_sig[i] = -80; global_anchor_fp[i] = -85; global_anchor_resp[i] = true; global_anchor_nlos[i] = false; }}
  global_anchor_distance[0] = d0; global_anchor_resp[0] = r0;
  global_tagPositionX = x; global_tagPositionY = 2.0f; global_tagPositionZ = 1.0f; global_fix_valid = fv; global_fix_age_ms = age;
  global_seq = seq; boot_id = 7; global_sigma[0] = global_sigma[1] = global_sigma[2] = 0.1f; global_z_clamped = false;
  static char out[4096]; size_t n = getDataJson(out, sizeof(out));
  printf("%s\\t%.*s\\n", name, (int)n, out);
}}
int main() {{
  scen("normal", 4.0f, 60, true, 3.0f, true, 1);
  scen("never_fix", 0.0f, 0xFFFFFFFFUL, false, 3.0f, true, 2);
  scen("nan_pos", NAN, 60, true, 3.0f, true, 3);
  scen("anchor_nan_noresp", 4.0f, 60, true, NAN, false, 4);
  global_seq = 50;
  char full[4096]; const size_t expected = getDataJson(full, sizeof(full));
  bool safe = getDataJson(nullptr, 1) == 0;
  for (size_t cap : {{size_t(0), size_t(1), size_t(2), size_t(40), expected, expected+1}}) {{
    char b[4098]; memset(b, 'Q', sizeof b);
    const size_t n = getDataJson(b+1, cap);
    safe = safe && b[0]=='Q' && b[cap+1]=='Q' && n < (cap ? cap : 1);
    if (cap) safe = safe && b[n+1]=='\\0';
    if (n) {{ DynamicJsonDocument parsed(8192); safe = safe && !deserializeJson(parsed, b+1, n); }}
  }}
  mock_sem_fail = true;
  for (size_t cap : {{size_t(0), size_t(1), size_t(2), size_t(3), size_t(40)}}) {{
    char b[64]; memset(b, 'Q', sizeof b); const size_t n=getDataJson(b+1,cap);
    safe = safe && b[0]=='Q' && b[cap+1]=='Q';
    if (cap) safe = safe && b[n+1]=='\\0';
    if (n) {{ DynamicJsonDocument parsed(8192); safe = safe && !deserializeJson(parsed,b+1,n); }}
  }}
  mock_sem_fail = false;
  printf("buffer_guards\\t{{\\"safe\\":%s}}\\n", safe ? "true" : "false");
  // A short uncached response must not poison the next full response at this seq.
  global_seq = 51; char shortbuf[8]; getDataJson(shortbuf, sizeof shortbuf);
  char after[4096]; getDataJson(after, sizeof after); printf("after_short\\t%s\\n", after);
  // No llega una secuencia nueva entre el fallo y el reintento.
  ws.client_count = 1; global_seq = 52;
  mock_sem_fail = true; tick(1000); flush("busy");
  char busy[16]; getDataJson(busy, sizeof busy); printf("http_busy\\t%s\\n", busy);
  mock_sem_fail = false; tick(1021); tick(1042); flush("unlocked");
  global_seq = 53; ws.next_status = AsyncWebSocket::DISCARDED;
  tick(1063); tick(1064); flush("throttled");
  tick(1084); tick(1105); flush("recovered");
  global_seq = 54; ws.next_status = AsyncWebSocket::PARTIALLY_ENQUEUED;
  tick(1126); tick(1147); flush("partial");
  global_seq = 55; ws.next_status = AsyncWebSocket::DISCARDED; tick(1168);
  global_seq = 56; tick(1189); flush("latest");
  return 0;
}}
'''
d = tempfile.mkdtemp()
def run(n):
    cpp = os.path.join(d, f"t{n}.cpp"); open(cpp, "w").write(build(n))
    exe = os.path.join(d, f"t{n}")
    r = subprocess.run(["g++", "-std=c++17", "-I", os.path.join(HERE, "../mock"), "-I", AJ, cpp, "-o", exe], capture_output=True, text=True)
    if r.returncode: print(r.stderr[:2000]); sys.exit(2)
    return {l.split("\t")[0]: l.split("\t", 1)[1] for l in subprocess.run([exe], capture_output=True, text=True, check=True).stdout.strip().split("\n")}
fails = []
def check(name, ok, detail=""):
    print(f"TEST {name:<52} {'PASS' if ok else 'FAIL'}  {detail}")
    if not ok: fails.append(name)
o = run(6)
check("buffer boundaries and terminators", json.loads(o["buffer_guards"])["safe"])
check("short response does not poison seq cache", json.loads(o["after_short"])["seq"] == 51 and "position" in json.loads(o["after_short"]))
J = {k: json.loads(v) for k, v in o.items()}   # JSON estricto: 'NaN' haria fallar json.loads? (python lo acepta) -> se comprueba abajo
check("W10 cada ancla trae resp (bool)", all(isinstance(a.get("resp"), bool) for a in J["normal"]["anchors"]))
check("W10 resp=false propagado y dist null si no finita", J["anchor_nan_noresp"]["anchors"][0].get("resp") is False and J["anchor_nan_noresp"]["anchors"][0]["dist"] is None)
check("W11 sin fix nunca: position x,y,z = null (no 0,0)", all(J["never_fix"]["position"][c] is None for c in "xyz") and J["never_fix"]["fix_age_ms"] is None)
check("W11 x NaN -> null, no 0.0", J["nan_pos"]["position"]["x"] is None and J["nan_pos"]["position"]["y"] == 2.0)
check("W11 normal: posicion y fix_valid presentes", J["normal"]["position"]["x"] == 4.0 and J["normal"]["fix_valid"] is True and J["normal"]["fix_age_ms"] == 60)
check("W12 units: dist en cm (2.0 m -> 200)", J["normal"]["units"]["dist"] == "cm" and abs(J["normal"]["anchors"][1]["dist"] - 200.0) < 1e-3)
check("JSON sin literales NaN/Infinity", not any(re.search(r"\bNaN\b|Infinity", v) for v in o.values()))
check("HTTP: se conserva el fallback con mutex ocupado", J["http_busy"] == {})
check("WS: no se emite {} con el mutex ocupado", J["busy"] == [])
check("WS: tras el mutex se reintenta una sola vez", [d.get("seq") for d in J["unlocked"]] == [52])
check("WS: descarte respeta el intervalo entre intentos", J["throttled"] == [])
check("WS: un descarte total no consume la secuencia", [d.get("seq") for d in J["recovered"]] == [53])
check("WS: sin duplicados al encolar parcialmente", [d.get("seq") for d in J["partial"]] == [54])
check("WS: gana la muestra mas reciente", [d.get("seq") for d in J["latest"]] == [56])
big = run(60)   # 60 anclas desbordan StaticJsonDocument<2048>
check("overflow detectado -> error explicito, no JSON parcial", json.loads(big["normal"]) == {"error": "json_overflow"})
check("WS: no emitir errores HTTP al desbordar", json.loads(big["latest"]) == [])
print("WS JSON TESTS:", "TODO PASS" if not fails else "HAY FALLOS"); sys.exit(1 if fails else 0)
