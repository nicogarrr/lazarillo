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

static bool last_mqtt_json(JsonDocument& doc) {
    if (client.published.empty()) return false;
    return deserializeJson(doc, client.published.back().second) == DeserializationError::Ok;
}
// True if any of the last n MQTT payloads has fix_valid (recovery checks must
// not depend on which exact packet the comms thread sampled last).
static bool recent_fix_valid(int n) {
    int k = 0;
    for (auto it = client.published.rbegin(); it != client.published.rend() && k < n; ++it, ++k) {
        StaticJsonDocument<3072> doc;
        if (deserializeJson(doc, it->second) == DeserializationError::Ok && doc["fix_valid"] == true) return true;
    }
    return false;
}

int main() {
    const float TX = 3.0f, TY = 2.0f, TZ = 1.0f;
    WiFi.connected = false; // boot with the router DOWN: bounded wait + health retry
    int boot_begin0 = -1;

    setup();

    // Scripted room: anchors at their anchorsPos coordinates, tag truly at
    // TRUE_POS; each anchor answers with the exact euclidean distance.
    // OJO (cfg runtime): anchorsPos arranca en CEROS y toma la geometria en
    // setup() (loadAnchorConfig: default de fabrica + NVS). Scriptar antes
    // de setup() programaba las 6 anclas en el origen (distancias todas
    // iguales a |truth|, regresion silenciosa del harness).
    DW3000.tag_mode = true;
    for (int i = 0; i < NUM_ANCHORS; i++) {
        float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = TZ - anchorsPos[i][2];
        auto& a = DW3000.tag_script[ID_PONG[i]];
        a.respond = true; a.err = false;
        a.distance_m = sqrtf(dx*dx + dy*dy + dz*dz);
        a.rssi = -60.0f; a.fp = -63.0f; // LOS: small total-vs-firstpath margin
    }

    // /config built in setup() from anchorsPos (v3: instantanea por doble
    // buffer, ya no hay macro CONFIG_JSON)
    auto cfgNow = [] { static char b[512]; anchorCfgJsonSnapshot(b, sizeof b); return std::string(b); };
    {
        StaticJsonDocument<1024> cfg;
        CHECK(deserializeJson(cfg, cfgNow().c_str()) == DeserializationError::Ok, "setup: /config parses");
        CHECK(cfg["anchors_xy"].size() == 6, "setup: /config has 6 anchors");
        CHECK(fabs((float)cfg["limits"]["x"] - 10.6f) < 0.01f, "setup: /config limit x");
        CHECK(fabs((float)cfg["limits"]["y"] - 6.40f) < 0.01f, "setup: /config limit y (6.35+0.05)");
    }

    // start the two tasks as the MCU would
    boot_begin0 = WiFi.begin_calls;
    std::thread t_uwb([]{ try { TaskUWB(nullptr); } catch (MockYield&) {} });
    std::thread t_com([]{ try { TaskComms(nullptr); } catch (MockYield&) {} });
    pump(300); // Comms iterates its bounded boot wait with WiFi down
    WiFi.connected = true; // router comes back; health loop must land it
    pump(600);
    CHECK(WiFi.begin_calls >= boot_begin0 + 1, "boot: WiFi down at power-on -> waited and re-associated");

    // ---- happy path: ~600 ms of air time -> converged fix over MQTT ----
    pump_until_seq(8, 1500);
    CHECK(global_seq >= 8, "happy: >=8 fixes published to queue");
    // fix_valid is PER CYCLE ("this cycle produced a fresh WLSQ fix"): a sweep
    // cut by the TDMA slot boundary publishes fix_valid=false with retained
    // position (consumers must check fix_valid/fix_age_ms). So assert on the
    // most recent FULL-FIX packet, not on whatever packet happened to be last.
    {
        StaticJsonDocument<3072> doc;
        bool got_valid = false;
        for (int tries = 0; tries < 40 && !got_valid; tries++) {
            for (auto it = client.published.rbegin(); it != client.published.rend(); ++it) {
                StaticJsonDocument<3072> tmp;
                if (deserializeJson(tmp, it->second) == DeserializationError::Ok && tmp["fix_valid"] == true) {
                    doc = tmp; got_valid = true; break;
                }
            }
            if (!got_valid) pump(50);
        }
        CHECK(got_valid, "happy: a fix_valid=true packet was published");
        CHECK(fabs((float)doc["position"]["x"] - TX) < 0.3f, "happy: x converged to truth");
        CHECK(fabs((float)doc["position"]["y"] - TY) < 0.3f, "happy: y converged to truth");
        CHECK(fabs((float)doc["position"]["z"] - TZ) < 0.3f, "happy: z converged to truth");
        CHECK(doc["fix_valid"] == true, "happy: fix_valid true");
        CHECK(doc["z_clamped"] == false, "happy: z_clamped false");
        CHECK(doc["sigma_m"][2].as<float>() < 0.5f, "happy: sigma_z settled");
        CHECK(doc["anchor_distances"].size() >= 4, "happy: >=4 anchor distances in JSON (slot boundary can cut a sweep)");
        CHECK(doc["utc_s"].as<uint32_t>() > 1700000000UL, "happy: utc synced (host clock)");
    }
    CHECK(fabs(global_tagPositionX - TX) < 0.3f, "happy: global x matches truth");

    // ---- cadence: one sweep per TDMA cycle, not one per 12 ms poll ----
    // With instant scripted anchors the old 12 ms gate started 2-3 sweeps in
    // the same 33 ms slot. That wastes airtime (and collides with the other
    // tag); tag_runner.inc already models one sweep per slot.
    {
        int polls0 = 0;
        for (int i = 1; i <= NUM_ANCHORS; i++) polls0 += DW3000.polls[i];
        uint32_t seq0 = global_seq;
        pump(1000);
        int polls = 0;
        for (int i = 1; i <= NUM_ANCHORS; i++) polls += DW3000.polls[i];
        int polls_delta = polls - polls0;
        uint32_t fix_delta = global_seq - seq0;
        int max_cycles = 1000 / TDMA_CYCLE_MS + 2; // boundary slack
        CHECK(polls_delta <= NUM_ANCHORS * max_cycles,
              "cadence: <= 1 sweep per TDMA cycle (no duplicate sweeps in a slot)");
        CHECK(fix_delta <= (uint32_t)(1000 / TDMA_CYCLE_MS + 3),
              "cadence: fix rate bounded by the TDMA cycle");
    }

    // ---- /data endpoint: the REAL getDataJson through the registered handler ----
    {
        AsyncWebServerRequest req;
        bool found = false;
        for (auto& h : server.handlers) if (h.path == "/data") { h.fn(&req); found = true; }
        CHECK(found && req.code == 200, "http: /data served");
        AsyncWebServerRequest req2; // second call must hit the seq cache
        for (auto& h : server.handlers) if (h.path == "/data") h.fn(&req2);
        CHECK(req2.body == req.body, "http: /data cache hit serves same bytes");
        // /data reflects the LATEST consumed cycle; sample again (bounded)
        // until a full-fix cycle lands, then assert on that document.
        StaticJsonDocument<3072> doc;
        bool http_valid = false;
        for (int tries = 0; tries < 20 && !http_valid; tries++) {
            for (auto& h : server.handlers) if (h.path == "/data") h.fn(&req);
            http_valid = deserializeJson(doc, req.body) == DeserializationError::Ok && doc["fix_valid"] == true;
            if (!http_valid) pump(50);
        }
        CHECK(http_valid, "http: /data JSON parses (real getDataJson), fix_valid true on a full-fix cycle");
        CHECK(fabs((float)doc["position"]["x"] - TX) < 0.3f, "http: /data x matches truth");
    }
    {
        AsyncWebServerRequest req;
        bool found = false;
        for (auto& h : server.handlers) if (h.path == "/config") { h.fn(&req); found = true; }
        CHECK(found && req.code == 200 && req.body == cfgNow(), "http: /config served verbatim");
    }

    // ---- WS policy: one send per new fix while a client is attached ----
    {
        ws.client_count = 1;
        size_t sent0 = ws.sent.size();
        uint32_t seq0 = global_seq;
        pump(300);
        size_t sends = ws.sent.size() - sent0;
        uint32_t fixes = global_seq - seq0;
        CHECK(sends > 0, "ws: sends while client attached");
        CHECK(sends <= fixes + 1, "ws: event-driven (no duplicate payloads per fix)");
        StaticJsonDocument<3072> doc;
        CHECK(deserializeJson(doc, ws.sent.back()) == DeserializationError::Ok, "ws: payload parses");
        ws.client_count = 0;
        sent0 = ws.sent.size();
        pump(150);
        CHECK(ws.sent.size() == sent0, "ws: no clients -> no work");
    }

    // ---- garbage z burst: floor fix must mark z_clamped and keep z in band ----
    {
        for (int i = 0; i < NUM_ANCHORS; i++) { // geometry consistent with z=3.0 (OOB)
            float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = 3.0f - anchorsPos[i][2];
            DW3000.tag_script[ID_PONG[i]].distance_m = sqrtf(dx*dx + dy*dy + dz*dz);
        }
        uint32_t seq0 = global_seq;
        pump(900); // median(5)+kalman per-anchor lag before z crosses the band
        bool saw_clamp = false; bool z_in_band = true;
        for (auto& pub : client.published) {
            StaticJsonDocument<3072> doc;
            if (deserializeJson(doc, pub.second) != DeserializationError::Ok) continue;
            if (doc["z_clamped"] == true) {
                saw_clamp = true;
                float z = doc["position"]["z"];
                if (z < 0.0f || z > 2.5f) z_in_band = false;
            }
        }
        CHECK(global_seq > seq0, "garbage-z: fixes kept coming");
        CHECK(saw_clamp, "garbage-z: z_clamped seen on MQTT");
        CHECK(z_in_band, "garbage-z: published z always within [0,2.5]");
        for (int i = 0; i < NUM_ANCHORS; i++) { // back to the true z=1.0 geometry
            float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = TZ - anchorsPos[i][2];
            DW3000.tag_script[ID_PONG[i]].distance_m = sqrtf(dx*dx + dy*dy + dz*dz);
        }
        pump(600);
    }

    // ---- total anchor loss: fix_valid false, age grows, position holds ----
    {
        for (int i = 1; i <= NUM_ANCHORS; i++) DW3000.tag_script[i].respond = false;
        pump(500);
        StaticJsonDocument<3072> doc;
        CHECK(last_mqtt_json(doc), "loss: MQTT still publishing");
        CHECK(doc["fix_valid"] == false, "loss: fix_valid false");
        CHECK(!doc["fix_age_ms"].isNull(), "loss: fix_age_ms present");
        CHECK(fabs((float)doc["position"]["x"] - TX) < 0.5f, "loss: position holds last value");
        for (int i = 1; i <= NUM_ANCHORS; i++) DW3000.tag_script[i].respond = true;
        uint32_t seq0 = global_seq;
        pump(3200); // backoff cap 2 s + probes + re-convergence
        StaticJsonDocument<3072> doc2;
        CHECK(global_seq > seq0 && recent_fix_valid(10), "loss: recovery after anchors return");
    }

    // ---- contended mutex: getDataJson must serve the "{}" fallback ----
    {
        mock_sem_fail = true;
        AsyncWebServerRequest req;
        for (auto& h : server.handlers) if (h.path == "/data") h.fn(&req);
        mock_sem_fail = false;
        CHECK(req.body == "{}", "mutex: /data fallback is empty JSON, not garbage");
    }

    // ---- absurd timestamps: deltaTs40 must drop the exchange, radio survives ----
    {
        DW3000.tag_ts_absurd = true;
        pump(150);
        DW3000.tag_ts_absurd = false;
        pump(400);
        CHECK(recent_fix_valid(10), "timestamps: absurd deltas dropped, fixes continue");
    }

    // ---- error frame ONLY on the RT report: stage-3 grace path ----
    {
        DW3000.tag_script[3].err_rtinfo = true;
        pump(400);
        CHECK(recent_fix_valid(10), "rtinfo-err: fix survives a poisoned report");
        DW3000.tag_script[3].err_rtinfo = false;
        pump(300);
    }

    // ---- TX failure (upstream issue #16): failed POLL ends the exchange NOW ----
    // No stale TX timestamp is consumed, no full RESPONSE_TIMEOUT is burned;
    // light recovery re-arms RX and the sweep moves on.
    {
        int rx0 = DW3000.standardRX_calls, fails0 = DW3000.tx_fails_simulated;
        DW3000.tx_fail_next = 1; // the very next POLL dies on the chip
        pump(500);
        CHECK(DW3000.tx_fails_simulated > fails0, "txfail: a failed TX was injected");
        CHECK(DW3000.standardRX_calls > rx0, "txfail: failed POLL triggers immediate RX re-arm");
        CHECK(recent_fix_valid(10), "txfail: system keeps fixing after a single failed TX");
    }

    // ---- failed FINAL (stage 2): same immediate recovery as a failed POLL ----
    {
        int rx0 = DW3000.standardRX_calls;
        DW3000.fail_next_final = true;
        pump(500);
        CHECK(!DW3000.fail_next_final, "txfail: a failed FINAL was injected");
        CHECK(DW3000.standardRX_calls > rx0, "txfail: failed FINAL triggers immediate RX re-arm");
        CHECK(recent_fix_valid(10), "txfail: system keeps fixing after a failed FINAL");
    }

    // ---- wedged chip (issue #16 lockup): a sweep of failed TXs -> watchdog re-init ----
    {
        int sr0 = DW3000.softReset_calls, in0 = DW3000.init_calls;
        DW3000.tx_fail_next = NUM_ANCHORS + 2; // every TX dies: the wedge scenario
        pump(1500);
        CHECK(DW3000.softReset_calls > sr0 && DW3000.init_calls > in0,
              "txfail: sweep of failed TXs -> softReset+init watchdog");
        // the wedge clears (radio heals): fixes resume without a sketch restart
        pump(1500);
        CHECK(recent_fix_valid(10), "txfail: recovered and fixing after the wedge");
    }

    // ---- error frames + implausible distances: grace path, then failure ----
    {
        DW3000.tag_script[1].err = true;      // anchor 1 answers with error frames
        DW3000.tag_script[2].distance_m = 999.0f; // anchor 2: radio garbage
        pump(400);
        CHECK(true, "noise: survived error frames + garbage distances");
        StaticJsonDocument<3072> doc;
        CHECK(last_mqtt_json(doc), "noise: still publishing");
        CHECK(recent_fix_valid(10), "noise: fix survives with 4 clean anchors");
        CHECK(doc["anchor_distances"].size() <= 5, "noise: garbage anchor excluded from JSON");
        DW3000.tag_script[1].err = false;
        for (int i = 0; i < NUM_ANCHORS; i++) {
            float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = TZ - anchorsPos[i][2];
            DW3000.tag_script[ID_PONG[i]].distance_m = sqrtf(dx*dx + dy*dy + dz*dz);
        }
        pump(400);
    }

    // ---- unsynced clock: utc_s null on MQTT, TDMA falls back to millis ----
    {
        mock_clock_unsynced = true;
        pump(600); // several millis()-phase slot windows
        bool saw_null_utc = false;
        for (auto it = client.published.rbegin(); it != client.published.rend(); ++it) {
            StaticJsonDocument<3072> doc;
            if (deserializeJson(doc, it->second) == DeserializationError::Ok && doc["utc_s"].isNull()) { saw_null_utc = true; break; }
        }
        CHECK(saw_null_utc, "unsynced: utc_s null on MQTT");
        CHECK(recent_fix_valid(15), "unsynced: fixes continue on millis() slots");
        mock_clock_unsynced = false;
        pump(200);
    }

    // ---- low power: 300 s of silence -> enter; responses -> exit at 1 Hz probe ----
    {
        for (int i = 1; i <= NUM_ANCHORS; i++) DW3000.tag_script[i].respond = false;
        pump_fast(301000); // lowPowerShouldEnter at 300 s
        pump(100);
        for (int i = 1; i <= NUM_ANCHORS; i++) DW3000.tag_script[i].respond = true;
        pump(4000); // 1 Hz probes: a couple of probe cycles to exit + re-fix
        CHECK(recent_fix_valid(10), "lowpower: exited and fixing after anchors return");
    }

    // ---- WiFi drop: the health loop must re-associate; recovery resumes ----
    {
        int begin0 = WiFi.begin_calls;
        WiFi.connected = false;
        pump(11000); // health check period is 10 s

        CHECK(WiFi.begin_calls >= begin0 + 1, "wifi: reconnect attempted after drop");
        WiFi.connected = true;
        pump(1000);
        CHECK(recent_fix_valid(10), "wifi: publishing after recovery");
    }

    loop();
    mock_run = false;
    t_uwb.join(); t_com.join();

    // After stopping the tasks, exercise a hot geometry change without races.
    // Reassigning anchor IDs changes ranges for the same stationary tag.
    {
        float next[NUM_ANCHORS][3];
        for (int i = 0; i < NUM_ANCHORS; i++)
            memcpy(next[i], anchorsPos[NUM_ANCHORS - 1 - i], sizeof(next[i]));
        CHECK(anchorConfigValid(next, NUM_ANCHORS), "frame: replacement geometry valid");
        anchorCfgMailboxPut(next, 1, "test");
        CHECK(anchorCfgApplyMailbox(), "frame: replacement applied at boundary");
        bool fresh = true;
        for (int i = 0; i < NUM_ANCHORS; i++) {
            float dx = TX - next[i][0], dy = TY - next[i][1], dz = TZ - next[i][2];
            float range = sqrtf(dx*dx + dy*dy + dz*dz);
            float first = kalmanFilterDistance(calculateMedian(range, i), i);
            float expected = fmaxf(0.2f, range - ANCHOR_BIAS_M[i]);
            fresh &= fabsf(first - expected) < 1e-5f && kalman_dist[i][1] == kalman_dist_r;
        }
        CHECK(fresh, "frame: first new ranges seed filters, never blended with old IDs");
    }
    printf(failures ? "TAG FULL-SKETCH: %d FAILURES\n" : "TAG FULL-SKETCH: ALL PASS\n", failures);
    return failures ? 1 : 0;
}
