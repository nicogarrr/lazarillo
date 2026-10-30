// formatDiagJson() extraida verbatim de uwb_tag.ino (bloque DIAG-HOST-TESTABLE): longitud en el peor caso, validez,
// NaN/inf y buffer corto. [SIMULADO host con ArduinoJson real]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <ArduinoJson.h>
using std::isnan; using std::isinf;
struct DW3000RawDiag { uint32_t ip_diag1_raw; uint16_t pac; uint8_t dgc; uint32_t f1, f2, f3; bool valid; };
#include "diag_fmt.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    const int ids[6] = {1, 2, 3, 4, 5, 6};
    bool ok[6]; float raw[6]; DW3000RawDiag dg[6];
    for (int i = 0; i < 6; i++) { ok[i] = true; raw[i] = -123.456f; dg[i] = {4294967295UL, 4095, 7, 4194303, 4194303, 4194303, true}; }
    char buf[768]; size_t n = formatDiagJson(buf, sizeof buf, 4294967295UL, 4294967295UL, ok, raw, dg, ids, 6);
    printf("peor caso 6 anclas: %zu bytes (buffer 768)\n", n);
    CHECK(n > 0 && n < sizeof buf - 64, "peor caso cabe en 768 con >=64 B de margen");
    StaticJsonDocument<2048> doc;
    CHECK(deserializeJson(doc, buf) == DeserializationError::Ok, "peor caso: JSON valido");
    CHECK(doc["seq"] == 4294967295UL && doc["boot_id"] == 4294967295UL && doc["anchor_raw"].size() == 6, "seq y 6 anclas");
    CHECK(doc["anchor_raw"]["3"]["f1"] == 4194303 && doc["anchor_raw"]["6"]["pac"] == 4095 && doc["anchor_raw"]["2"]["c1"] == 4294967295UL, "campos conservados (c1 de 32 bits completo)");
    // solo anclas que contestaron; v=0 para pac=0; d nulo si NaN/inf
    for (int i = 0; i < 6; i++) ok[i] = false;
    ok[1] = true; ok[3] = true; dg[3].pac = 0; dg[3].valid = false; raw[3] = NAN; raw[1] = 500.0f; // 500 m: lo rechaza isPlausibleDistance
    n = formatDiagJson(buf, sizeof buf, 7, 4294967295UL, ok, raw, dg, ids, 6);
    doc.clear();
    CHECK(deserializeJson(doc, buf) == DeserializationError::Ok, "subconjunto con NaN: JSON valido");
    CHECK(doc["anchor_raw"].size() == 2 && doc["anchor_raw"].containsKey("2") && doc["anchor_raw"].containsKey("4"), "solo las anclas 2 y 4");
    CHECK(fabs((float)doc["anchor_raw"]["2"]["d"] - 500.0f) < 0.001f && doc["anchor_raw"]["2"]["v"] == 1, "ancla 2: raw 500 m conservado (el firmware lo descarta aguas abajo)");
    CHECK(doc["anchor_raw"]["4"]["d"].isNull() && doc["anchor_raw"]["4"]["v"] == 0, "ancla 4: d=null (NaN) y v=0 (pac=0)");
    raw[3] = INFINITY; n = formatDiagJson(buf, sizeof buf, 7, 4294967295UL, ok, raw, dg, ids, 6); doc.clear();
    CHECK(deserializeJson(doc, buf) == DeserializationError::Ok && doc["anchor_raw"]["4"]["d"].isNull(), "inf -> null (nunca 'inf' en el JSON)");
    for (int i = 0; i < 6; i++) ok[i] = true; raw[3] = 1.0f;
    CHECK(formatDiagJson(buf, 100, 1, 4294967295UL, ok, raw, dg, ids, 6) == 0, "buffer corto: devuelve 0, no trunca");
    CHECK(formatDiagJson(buf, 10, 1, 4294967295UL, ok, raw, dg, ids, 6) == 0, "buffer ridiculo: devuelve 0");
    for (int i = 0; i < 6; i++) ok[i] = false;
    n = formatDiagJson(buf, sizeof buf, 1, 4294967295UL, ok, raw, dg, ids, 6); doc.clear();
    CHECK(n > 0 && deserializeJson(doc, buf) == DeserializationError::Ok && doc["anchor_raw"].size() == 0, "sin anclas: objeto vacio valido");
    ok[0] = true; raw[0] = 3.402823466e38f;
    n = formatDiagJson(buf, sizeof buf, 1, 3, ok, raw, dg, ids, 6); doc.clear();
    CHECK(n && deserializeJson(doc, buf) == DeserializationError::Ok && (double)doc["anchor_raw"]["1"]["d"] > 3.4e38, "float max no se trunca");
    printf(failures ? "DIAG_FORMAT: FAIL\n" : "DIAG_FORMAT: ALL PASS\n"); return failures ? 1 : 0;
}
