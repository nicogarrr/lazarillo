// Full-sketch host harness for uwb_tag.ino: the REAL sketch (all 1472 lines,
// tasks and all) compiled against mocks (FreeRTOS/WiFi/AsyncWebServer/
// PubSubClient/DW3000/SPI) with ArduinoJson real. Behavioral assertions, not
// line-ticking: scripted anchors at known distances must yield a converged
// fix, MQTT/WS/HTTP outputs must parse and carry the right fields, and the
// failure modes (anchor loss, garbage z, WiFi drop) must behave as designed.
#include <cstdio>
#include <cstring>
#include <cmath>
#include <thread>
#include <chrono>
#include <ArduinoJson.h>

#define STR_(x) #x
#define STR(x) STR_(x)

void setup();
void TaskUWB(void*);
void TaskComms(void*);
size_t getDataJson(char* out, size_t out_len);

#include STR(SKETCH_FILE)

// Deterministic clock: the sketch reads gettimeofday for TDMA slot phase and
// utc. Override it (link-time, before libc) so the harness's mock_millis drives
// BOTH clocks: no real-time slot drift, tests stop being timing races.
static bool mock_clock_unsynced = false;
extern "C" int gettimeofday(struct timeval* tv, void*) {
    if (mock_clock_unsynced) { tv->tv_sec = 1000; tv->tv_usec = 0; return 0; }
    unsigned long long ms = 1700001000ULL * 1000ULL + mock_millis;
    tv->tv_sec = (time_t)(ms / 1000ULL);
    tv->tv_usec = (suseconds_t)((ms % 1000ULL) * 1000ULL);
    return 0;
}

static int failures = 0;
#define CHECK(cond, name) do { \
    if (cond) { printf("PASS  %s\n", name); } \
    else { printf("FAIL  %s  [%s:%d]\n", name, __FILE__, __LINE__); failures++; } \
} while (0)

// pump mock time: 1 ms per ~150 us real, letting the task threads run
static void pump(long ms) {
    for (long i = 0; i < ms; i++) {
        mock_millis++;
        std::this_thread::sleep_for(std::chrono::microseconds(150));
    }
}
// coarse clock advance for multi-minute phases (low power): 10 us/ms
static void pump_fast(long ms) {
    for (long i = 0; i < ms; i++) {
        mock_millis++;
        if ((i & 15) == 0) std::this_thread::sleep_for(std::chrono::microseconds(100));
    }
}
static void pump_until_seq(uint32_t target, long max_ms) {
    for (long i = 0; i < max_ms && global_seq < target; i++) {
        mock_millis++;
        std::this_thread::sleep_for(std::chrono::microseconds(150));
    }
}


// Busca en una copia bajo cerrojo: TaskComms sigue publicando en su hilo y
// iterar client.published en crudo era una carrera de datos (UB).
static const std::pair<std::string,std::string>* find_pub(
        const std::vector<std::pair<std::string,std::string>>& pubs,
        const char* topic, long seq = -1) {
    for (auto it = pubs.rbegin(); it != pubs.rend(); ++it) {
        if (it->first != topic) continue;
        if (seq < 0) return &*it;
        StaticJsonDocument<3072> d; if (deserializeJson(d, it->second) == DeserializationError::Ok && (long)d["seq"] == seq) return &*it;
    }
    return nullptr;
}
int main() {
    // [SIMULADO host] sketch REAL con -DUWB_DIAG_RAW contra mocks; anclas en anchorsPos, tag en (3,2,1).
    const float TX = 3.0f, TY = 2.0f, TZ = 1.0f;
    DW3000.tag_mode = true;
    for (int i = 0; i < NUM_ANCHORS; i++) {
        float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = TZ - anchorsPos[i][2];
        auto& a = DW3000.tag_script[ID_PONG[i]];
        a.respond = true; a.err = false; a.distance_m = sqrtf(dx*dx + dy*dy + dz*dz); a.rssi = -60.0f; a.fp = -63.0f;
    }
    WiFi.connected = true;
    setup();
    std::thread t_uwb([]{ try { TaskUWB(nullptr); } catch (MockYield&) {} });
    std::thread t_com([]{ try { TaskComms(nullptr); } catch (MockYield&) {} });
    pump_until_seq(8, 20000);
    CHECK(global_seq >= 8, "base: >=8 paquetes");
    {
        auto pubs = client.published_snapshot();
        auto* any_dp = find_pub(pubs, "uwb/tag/1/diag");
        CHECK(any_dp != nullptr, "se publica uwb/tag/1/diag");
        // Un barrido que cruza el final de su slot TDMA se corta y publica un
        // ciclo parcial (las anclas restantes no se miden ese ciclo), asi que
        // el ULTIMO paquete diag no siempre trae las 6 anclas. Se evalua el
        // paquete completo mas reciente: si ninguno lo es, eso si es fallo.
        const std::pair<std::string,std::string>* dp = nullptr;
        StaticJsonDocument<2048> dfull;
        for (auto it = pubs.rbegin(); it != pubs.rend(); ++it) {
            if (it->first != "uwb/tag/1/diag") continue;
            if (deserializeJson(dfull, it->second) != DeserializationError::Ok) continue;
            if (dfull["anchor_raw"].as<JsonObject>().size() == NUM_ANCHORS) { dp = &*it; break; }
        }
        CHECK(dp != nullptr, "diag: existe un paquete de ciclo completo");
        StaticJsonDocument<2048> d;
        CHECK(dp && deserializeJson(d, dp->second) == DeserializationError::Ok, "diag parsea");
        int n = 0; bool dist_ok = true, v_ok = true;
        if (dp) for (JsonPair kv : d["anchor_raw"].as<JsonObject>()) {
            int id = atoi(kv.key().c_str()); n++;
            if (fabsf((float)kv.value()["d"] - DW3000.tag_script[id].distance_m) > 0.02f) dist_ok = false;
            if (kv.value()["v"] != 1 || kv.value()["pac"] != 100 || kv.value()["c1"] != 200 || kv.value()["dgc"] != 2) v_ok = false;
        }
        CHECK(n == 6, "diag: 6 anclas");
        CHECK(dist_ok, "diag: distancia cruda ~ distancia real de cada ancla (+-2 cm)");
        CHECK(v_ok, "diag: registros crudos del mock (c1 200, pac 100, dgc 2), v=1");
    }
    // ancla 3: 500 m (isPlausibleDistance la rechaza); ancla 4: pac=0 (v=0)
    DW3000.tag_script[3].distance_m = 500.0f;
    DW3000.tag_script[4].pac = 0;
    uint32_t s0 = global_seq; pump_until_seq(s0 + 6, 20000);
    {
        auto pubs = client.published_snapshot();
        auto* dp = find_pub(pubs, "uwb/tag/1/diag");
        StaticJsonDocument<2048> d; bool parsed = dp && deserializeJson(d, dp->second) == DeserializationError::Ok;
        CHECK(parsed, "tras fallos: diag parsea");
        long seq = parsed ? (long)d["seq"] : -1;
        // tras un rechazo el ancla entra en backoff (registerAnchorFailure): no sale en todos los paquetes, si en alguno
        bool saw500 = false;
        for (auto& pub : pubs) {
            if (pub.first != "uwb/tag/1/diag") continue;
            StaticJsonDocument<2048> q; if (deserializeJson(q, pub.second) != DeserializationError::Ok) continue;
            if (q["anchor_raw"].containsKey("3") && fabsf((float)q["anchor_raw"]["3"]["d"] - 500.0f) < 0.05f) saw500 = true;
        }
        CHECK(saw500, "ancla 3: raw 500 m aparece en algun paquete diag (el ancla entra en backoff tras el rechazo)");
        bool saw_pac0 = false;
        for (auto& pub : pubs) {
            if (pub.first != "uwb/tag/1/diag") continue;
            StaticJsonDocument<2048> q; if (deserializeJson(q, pub.second) != DeserializationError::Ok) continue;
            if (q["anchor_raw"].containsKey("4") && q["anchor_raw"]["4"]["v"] == 0 && q["anchor_raw"]["4"]["pac"] == 0) saw_pac0 = true;
        }
        CHECK(saw_pac0, "ancla 4: aparece con v=0, pac=0");
        auto* sp = find_pub(pubs, "uwb/tag/1/status", seq);
        StaticJsonDocument<3072> st; bool sparsed = sp && deserializeJson(st, sp->second) == DeserializationError::Ok;
        CHECK(sparsed, "status con el mismo seq encontrado");
        CHECK(sparsed && d["boot_id"].is<uint32_t>() && d["boot_id"].as<uint32_t>() == st["boot_id"].as<uint32_t>(), "diag y status boot_id coinciden");
        CHECK(sparsed && !st["anchor_distances"].containsKey("3"), "status NO publica ancla 3 (la distancia cruda se pierde sin el diag)");
        // Un barrido que cruza el final de su slot TDMA se corta y publica un
        // ciclo parcial (comportamiento deliberado del sketch: las anclas
        // restantes no se miden ese ciclo), asi que UN paquete suelto puede
        // no llevar la ancla 1 o 2. La propiedad estable es que siguen
        // publicandose tras el fallo de la 3: mismo criterio "aparece en
        // algun paquete" que saw500/saw_pac0 de arriba. Si una regresion las
        // apagara del todo, esto falla.
        bool saw1 = false, saw2 = false;
        for (auto& pub : pubs) {
            if (pub.first != "uwb/tag/1/status") continue;
            StaticJsonDocument<3072> q; if (deserializeJson(q, pub.second) != DeserializationError::Ok) continue;
            if ((long)q["seq"] <= (long)s0) continue;
            if (q["anchor_distances"].containsKey("1")) saw1 = true;
            if (q["anchor_distances"].containsKey("2")) saw2 = true;
        }
        CHECK(saw1 && saw2, "status sigue publicando anclas 1 y 2 (sin cambio; un ciclo parcial TDMA puede omitirlas en un paquete suelto)");
    }
    mock_run = false;
    t_uwb.join(); t_com.join();
    printf(failures ? "DIAG FULL: %d FAILURES\n" : "DIAG FULL: ALL PASS\n", failures);
    return failures ? 1 : 0;
}
