// Emisor de mensajes REALES del tag UWB para las pruebas de contrato.
//
// Compila el sketch completo uwb_tag.ino contra los mocks del banco host
// (mismo patron que test_tag_full.cpp), deja correr las tareas reales
// (TaskUWB + TaskComms) y vuelca a disco los bytes EXACTOS que el firmware
// publica por MQTT (uwb/tag/<id>/status) y sirve por /data y /ws
// (getDataJson). El validador Python los coteja con los JSON Schema del
// contrato unico de datos (contracts/schemas/).
//
// Nada de lo emitido es una muestra escrita a mano: si el firmware cambia
// su mensaje, este emisor cambia su salida y el contrato salta.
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

// Reloj determinista, mismo truco que test_tag_full.cpp: mock_millis gobierna
// tanto millis() como el wall-clock, asi utc_s sale sincronizado (>1.7e9).
extern "C" int gettimeofday(struct timeval* tv, void*) {
    unsigned long long ms = 1700001000ULL * 1000ULL + mock_millis;
    tv->tv_sec = (time_t)(ms / 1000ULL);
    tv->tv_usec = (suseconds_t)((ms % 1000ULL) * 1000ULL);
    return 0;
}

static void pump(long ms) {
    for (long i = 0; i < ms; i++) {
        mock_millis++;
        std::this_thread::sleep_for(std::chrono::microseconds(150));
    }
}
static void pump_until_seq(uint32_t target, long max_ms) {
    for (long i = 0; i < max_ms && global_seq < target; i++) {
        mock_millis++;
        std::this_thread::sleep_for(std::chrono::microseconds(150));
    }
}

static bool write_file(const char* path, const std::string& data) {
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    fwrite(data.data(), 1, data.size(), f);
    fclose(f);
    return true;
}

int main(int argc, char** argv) {
    const char* outdir = argc > 1 ? argv[1] : ".";
    // Habitacion guionizada: anclas en sus anchorsPos, tag en TRUE_POS;
    // cada ancla responde con la distancia euclidea exacta.
    const float TX = 3.0f, TY = 2.0f, TZ = 1.0f;
    DW3000.tag_mode = true;
    for (int i = 0; i < NUM_ANCHORS; i++) {
        float dx = TX - anchorsPos[i][0], dy = TY - anchorsPos[i][1], dz = TZ - anchorsPos[i][2];
        auto& a = DW3000.tag_script[ID_PONG[i]];
        a.respond = true; a.err = false;
        a.distance_m = sqrtf(dx*dx + dy*dy + dz*dz);
        a.rssi = -60.0f; a.fp = -63.0f;
    }
    WiFi.connected = true;

    setup();
    std::thread t_uwb([]{ try { TaskUWB(nullptr); } catch (MockYield&) {} });
    std::thread t_com([]{ try { TaskComms(nullptr); } catch (MockYield&) {} });
    pump(900);
    pump_until_seq(8, 1500);
    if (global_seq < 8) { printf("FAIL  el tag no llego a seq>=8\n"); return 1; }

    // Mensaje MQTT status con fix_valid=true (recorrer el historial del mock:
    // un corte de ranura TDMA puede publicar fix_valid=false con la posicion
    // retenida; el contrato cubre ambos, aqui queremos el de fix completo).
    std::string status_json, status_topic;
    for (int tries = 0; tries < 40 && status_json.empty(); tries++) {
        for (auto it = client.published.rbegin(); it != client.published.rend(); ++it) {
            StaticJsonDocument<3072> tmp;
            if (deserializeJson(tmp, it->second) == DeserializationError::Ok && tmp["fix_valid"] == true) {
                status_topic = it->first;
                status_json = it->second;
                break;
            }
        }
        if (status_json.empty()) pump(50);
    }
    if (status_json.empty()) { printf("FAIL  no se publico un status con fix_valid=true\n"); return 1; }
    if (status_topic != "uwb/tag/1/status") {
        printf("FAIL  topic inesperado: %s\n", status_topic.c_str());
        return 1;
    }

    // Mensaje /ws + /data real (misma funcion que sirve ambos).
    char ws_buf[2048];
    size_t ws_n = getDataJson(ws_buf, sizeof ws_buf);
    if (ws_n == 0) { printf("FAIL  getDataJson devolvio 0\n"); return 1; }

    char p1[512], p2[512];
    snprintf(p1, sizeof p1, "%s/uwb_tag_status.real.json", outdir);
    snprintf(p2, sizeof p2, "%s/uwb_tag_ws.real.json", outdir);
    if (!write_file(p1, status_json) || !write_file(p2, std::string(ws_buf, ws_n))) {
        printf("FAIL  no se pudieron escribir las salidas en %s\n", outdir);
        return 1;
    }
    printf("PASS  status MQTT real (%zu bytes) -> %s\n", status_json.size(), p1);
    printf("PASS  /ws+/data real (%zu bytes) -> %s\n", ws_n, p2);
    mock_run.store(false);
    t_uwb.join();
    t_com.join();
    return 0;
}
