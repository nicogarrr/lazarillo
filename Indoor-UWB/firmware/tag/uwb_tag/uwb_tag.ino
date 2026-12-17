#include "sketch_fwd.h"  // tipos locales anticipados: el generador de prototipos los necesita aqui
#include <SPI.h>
#include "DW3000.h"
#include <WiFi.h>
#include <AsyncTCP.h>
#include <ESPAsyncWebServer.h>
#define MQTT_MAX_PACKET_SIZE 2048 
#include <PubSubClient.h>
#include <cmath>  // For fabs, sqrt, etc.
#include <cstring>  // strlen for optional MQTT auth/TLS macros
#include <new>      // std::nothrow: OOM en handlers HTTP no debe abortar el tag
#include <cstdarg>  // va_list para cfgJsonAppend
#include <ArduinoJson.h>
#include <Preferences.h>  // NVS: config de anclas de la casa, sobrevive reinicios
#include "mbedtls/md.h"  // HMAC-SHA256: primitiva criptografica de la plataforma

// HMAC-SHA256 sobre mbedTLS (dispositivo; primitiva de la plataforma, no se
// sustituye). En host el mismo simbolo lo define test_tag.cpp con una
// implementacion de referencia validada con vectores RFC 4231, asi la LOGICA
// de autorizacion se prueba verbatim.
// Devuelve false si la primitiva falla: el caller trata ese error como
// autorizacion DENEGADA (fail-closed, auditoria v4); jamas se compara un
// digest que la primitiva no confirmo producir.
bool anchorCfgHmacSha256(const uint8_t* key, size_t klen,
                         const uint8_t* data, size_t dlen, uint8_t out[32]) {
  return mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
                         key, klen, data, dlen, out) == 0;
}
#include "esp_wifi.h"
#include "esp_bt.h"
#include <sys/time.h>
#include <time.h>

// FreeRTOS Includes
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>
#include <esp_task_wdt.h>

// ===== TAG IDENTIFICATION =====
#define TAG_ID 1 

// ===== WiFi CONFIGURATION =====
#define USE_AP_MODE false
// Credentials live in secrets.h (gitignored). Copy secrets.example.h to
// secrets.h next to this sketch and fill in your values.
#include "secrets.h"

// OTA updates over WiFi. OFF by default: /data, /ws and MQTT are already
// unauthenticated on this LAN (documented in PR #5), so OTA gets an explicit
// opt-in PLUS a password (OTA_PASS in secrets.h). When disabled it adds no
// code and no attack surface.
#ifndef ENABLE_OTA
#define ENABLE_OTA false
#endif

// Ahorro WiFi opt-in [medido Espressif: modem-sleep ~15-20 mA continuos vs
// light-sleep DTIM ~0.13-0.93 mA; autonomia estimada del tag ~46 h -> ~4.8
// dias, ver tests/results/power_light_sleep.txt]. OFF por defecto: sube la
// latencia WiFi/MQTT y el consumo real solo es medible en banco.
#ifndef TAG_WIFI_POWER_SAVE
#define TAG_WIFI_POWER_SAVE false
#endif
#if ENABLE_OTA
#include <ArduinoOTA.h>
#endif

// Server configuration 
#define HTTP_PORT 80
AsyncWebServer server(HTTP_PORT);
AsyncWebSocket ws("/ws");

// MQTT Configuration
const char* mqtt_server = "10.42.0.1";
#ifndef MQTT_PORT
#define MQTT_PORT 1883
#endif
const int mqtt_port = MQTT_PORT;

// Optional MQTT auth/TLS, compile-time only. DEFAULTS KEEP TODAY'S BEHAVIOR:
// plaintext anonymous LAN on port 1883. Define MQTT_USER/MQTT_PASS (in
// secrets.h or -D) for user/password auth; set MQTT_USE_TLS=true and
// MQTT_CA_CERT to the broker's real CA PEM for TLS. No certificate is
// invented here: real TLS needs a TLS-enabled broker (typically 8883) and a
// CA you obtained/verified yourself. With TLS on and no CA the tag refuses to
// connect (fail closed) instead of silently using setInsecure().
#ifndef MQTT_USE_TLS
#define MQTT_USE_TLS false
#endif
#ifndef MQTT_USER
#define MQTT_USER ""
#endif
#ifndef MQTT_PASS
#define MQTT_PASS ""
#endif
#ifndef MQTT_CA_CERT
#define MQTT_CA_CERT ""
#endif
#if MQTT_USE_TLS
#include <WiFiClientSecure.h>
#endif
char status_topic[30];
void buildConfigJson();  // definida en el bloque host-testable de config
void anchorCfgJsonSnapshot(char* out, size_t n);
// Version y origen de la config de anclas activa (0/default = la de fabrica).
uint32_t anchorCfgVersion = 0;
char anchorCfgSource[24] = "default";
#if MQTT_USE_TLS
WiFiClientSecure espClient;
#else
WiFiClient espClient;
#endif
PubSubClient client(espClient);

// ===== TDMA Configuration (INDOOR) =====
// One slot per tag. The cycle must be NUM_TAGS * slot, otherwise
// (TAG_ID-1)*slot lies outside [0, cycle) and tags with TAG_ID >= 2 never
// get a slot. Per-tag rate is 1000 / cycle (~15 Hz with 2 tags).
// Build-time bench profile for one isolated TAG_ID=1. Never mix with
// a multi-tag deployment: this transmitter reuses the second tag's slot.
// Keep the factory definition first for the default-profile host extractor.
#ifndef UWB_SINGLE_TAG_33MS
#define UWB_SINGLE_TAG_33MS 0
#endif
#if UWB_SINGLE_TAG_33MS == 0
#define TDMA_NUM_TAGS 2
#elif UWB_SINGLE_TAG_33MS == 1
#define TDMA_NUM_TAGS 1
#else
#error "UWB_SINGLE_TAG_33MS must be 0 or 1"
#endif
static_assert(TAG_ID >= 1 && TAG_ID <= TDMA_NUM_TAGS, "TAG_ID must be in 1..TDMA_NUM_TAGS");
const unsigned long TDMA_SLOT_DURATION_MS = 33;
const unsigned long TDMA_CYCLE_MS = TDMA_NUM_TAGS * TDMA_SLOT_DURATION_MS;

// ===== RANGING CONFIGURATION =====
#define NUM_ANCHORS 6 
int ID_PONG[NUM_ANCHORS] = {1, 2, 3, 4, 5, 6}; 

// Shared Data (Protected by Mutex)
SemaphoreHandle_t dataMutex;
float global_anchor_distance[NUM_ANCHORS] = {0};
float global_pot_sig[NUM_ANCHORS] = {0};
float global_tagPositionX = 0.0;
float global_tagPositionY = 0.0;
float global_tagPositionZ = 0.0;
bool global_fix_valid = false;
bool global_anchor_nlos[NUM_ANCHORS] = {false};
float global_anchor_fp[NUM_ANCHORS] = {0};
bool global_anchor_resp[NUM_ANCHORS] = {false};  // this cycle's anchor answered (dist/rssi stale otherwise)
uint32_t mqtt_json_overflow = 0;                 // status docs dropped because StaticJsonDocument overflowed
uint32_t global_seq = 0;
float global_sigma[3] = {0, 0, 0};
// Random per-boot id so receivers can tell a reboot (seq reset) from packet loss.
uint32_t boot_id = 0;
uint32_t tx_seq = 0;
unsigned long global_fix_age_ms = 0xFFFFFFFFUL;
bool global_z_clamped = false;

// Queue for Inter-Core Communication
struct TagDataPacket {
    float x;
    float y;
    float z;
    float anchor_dist[NUM_ANCHORS];
    float anchor_rssi[NUM_ANCHORS];
    float anchor_fp[NUM_ANCHORS];   // first-path power dBm (para calibrar NLOS_MARGIN con capturas)
#ifdef UWB_DIAG_RAW
    float anchor_raw_m[NUM_ANCHORS];        // distancia DS-TWR antes de mediana/Kalman y antes del filtro de plausibilidad
    DW3000RawDiag anchor_diag[NUM_ANCHORS]; // registros de diagnostico crudos
    bool anchor_diag_ok[NUM_ANCHORS];       // el ancla contesto stage 4 este ciclo (aunque la distancia se rechace)
#endif
    bool anchor_resp[NUM_ANCHORS]; // To know which ones are valid
    bool anchor_nlos[NUM_ANCHORS]; // first path much weaker than total power
    int last_anchor_id; // For legacy support if needed
    unsigned long timestamp;
    uint32_t utc_s;                 // Unix seconds from SNTP, 0 if clock not synced
    uint16_t utc_ms;                // millisecond part of utc_s
    uint32_t seq;                   // increments per published packet, resets on reboot
    float sigma[3];                 // sqrt of Kalman position variance (m); filter-internal, not calibrated
    bool fix_valid;                 // true only if THIS cycle produced a fresh WLSQ fix
    unsigned long fix_age_ms;       // ms since last successful WLSQ fix (0xFFFFFFFF = never)
    bool z_clamped;                 // true if the floor fix rejected an out-of-band z this cycle (previous z retained; z is NOT a measurement)
};
QueueHandle_t uwbQueue;
TaskHandle_t uwbTaskHandle = nullptr;
TaskHandle_t commsTaskHandle = nullptr;

// ===== DYNAMIC ANCHOR SKIPPING (Core 1 Local) =====
bool anchor_is_active[NUM_ANCHORS] = {true, true, true, true, true, true};
int anchor_fail_count[NUM_ANCHORS] = {0};
unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};
const int MAX_FAILURES = 2;
const unsigned long RETRY_INTERVAL = 2000; // cap del backoff de sonda (2 s)
const unsigned long RETRY_BASE_MS = 250;    // primera sonda tras desactivar
// Per-anchor exponential backoff: a burst of lost frames used to bench an
// anchor for a flat 2 s; with correlated (bursty) loss that collapsed the
// fix rate (measured in emulator: 2% under 5%/frame burst loss). Probing
// after 250 ms and doubling up to the 2 s cap recovers ~8x faster while
// still not hammering a dead anchor.
unsigned long anchor_backoff_ms[NUM_ANCHORS] = {0};

// Optional recovery experiment: only after normal TDMA work has finished.
// Disabled pending a two-tag board test (timing, interference and power).
#ifndef UWB_HANDOVER_PROBE
#define UWB_HANDOVER_PROBE 0
#endif

// Counts a failed exchange and deactivates the anchor after MAX_FAILURES in a
// row (it is probed again after the backoff). Single place for what used
// to be the same 4-line snippet in three failure paths.
// A failed PROBE (anchor already inactive, backoff elapsed) re-benches at
// once with doubled backoff: before, fail_count had been reset at
// deactivation, so one probe failure only counted 1/2 and the next sweep
// probed again immediately -- a dead anchor cost TWO 3 ms timeouts inside
// the 33 ms TDMA slot per backoff period instead of one.
// BEGIN TAG-AUDIT HOST-TESTABLE
static void registerAnchorFailure(int anchor_idx) {
    bool was_probe = !anchor_is_active[anchor_idx];
    anchor_fail_count[anchor_idx]++;
    if (was_probe || anchor_fail_count[anchor_idx] >= MAX_FAILURES) {
        anchor_is_active[anchor_idx] = false;
        anchor_inactive_ts[anchor_idx] = millis();
        anchor_fail_count[anchor_idx] = 0;
        anchor_backoff_ms[anchor_idx] = anchor_backoff_ms[anchor_idx]
            ? (anchor_backoff_ms[anchor_idx] * 2 > RETRY_INTERVAL ? RETRY_INTERVAL : anchor_backoff_ms[anchor_idx] * 2)
            : RETRY_BASE_MS;
    }
}
// END TAG-AUDIT HOST-TESTABLE

// Variables for Kalman Filter (Core 1 Local)
float kalman_dist[NUM_ANCHORS][2] = { {0} };
bool kalman_dist_init[NUM_ANCHORS] = {false};  // primera medida: sembrar, no tirar hacia 0
float kalman_dist_q = 0.06; 
float kalman_dist_r = 0.06; 

float kalman_x = 0.0;
float kalman_y = 0.0;
float kalman_z = 0.0;
float kalman_p_x = 1.0;
float kalman_p_y = 1.0;
float kalman_p_z = 1.0;
float kalman_r = 0.05; 

// Variables for WLSQ (Core 1 Local)
unsigned long last_wlsq_time = 0;
float last_valid_position_3d[3] = {0.0, 0.0, 0.0}; 

// ===== MEDIAN FILTER VARIABLES (Core 1 Local) =====
const int MEDIAN_WINDOW_SIZE = 5;
float median_buffer[NUM_ANCHORS][MEDIAN_WINDOW_SIZE] = {0};
int median_idx[NUM_ANCHORS] = {0};
bool median_init[NUM_ANCHORS] = {false};
unsigned long median_last_ms[NUM_ANCHORS] = {0};  // hueco largo = ventana caducada

// ===== GLOBAL ANCHOR POSITIONS (anchors 1-6) =====
// anchorsPosDefault: geometria de fabrica (la sala del TFG), valor de arranque.
// anchorsPos: la fuente unica EN RUNTIME (solver, soft limits y /config la
// leen). Arranca como copia del default y loadAnchorConfig() la sobrescribe
// con la config versionada de la casa guardada en NVS (POST /config/anchors),
// SIN reflashear.
const float anchorsPosDefault[NUM_ANCHORS][3] = {
  {0.0,  0.0,  1.8},   // Anchor 1
  {0.0,  6.35, 0.8},   // Anchor 2 (10cm from wall)
  {4.0,  6.35, 1.8},   // Anchor 3 (10cm from wall)
  {10.6, 6.35, 0.8},   // Anchor 4 (10cm from wall)
  {10.6, 0.0,  1.8},   // Anchor 5
  {5.5,  0.0,  0.8}    // Anchor 6
};
float anchorsPos[NUM_ANCHORS][3];

// ===== HOUSE ANCHOR CONFIG (runtime, versionada) =====
// BEGIN HOST-TESTABLE
// Limites de cordura: el solver rechaza |theta| > 50 m; una ancla a mas de
// 50 m del origen es un error de captura, no un despliegue. z en [-1, 10]
// cubre sotano y techo alto sin aceptar basura.
constexpr float ANCHOR_CFG_MAX_XY = 50.0f;
constexpr float ANCHOR_CFG_MIN_Z = -1.0f;
constexpr float ANCHOR_CFG_MAX_Z = 10.0f;

bool anchorConfigValid(const float pos[][3], int n) {
  if (n != NUM_ANCHORS) return false;
  for (int i = 0; i < n; i++) {
    for (int k = 0; k < 3; k++) {
      if (isnan(pos[i][k]) || isinf(pos[i][k])) return false;
    }
    if (fabs(pos[i][0]) > ANCHOR_CFG_MAX_XY || fabs(pos[i][1]) > ANCHOR_CFG_MAX_XY) return false;
    if (pos[i][2] < ANCHOR_CFG_MIN_Z || pos[i][2] > ANCHOR_CFG_MAX_Z) return false;
  }
  // Geometria degenerada: si un eje no tiene recorrido, el WLSQ de 4
  // parametros es singular (p. ej. las 6 anclas a la misma altura en el
  // techo: instalacion plausible que dejaba el tag ciego sin ningun error).
  // Rechazar en la escritura (400) antes que aceptar una config inservible.
  // 5 cm de recorrido minimo por eje; el despliegue de fabrica tiene
  // 10.6 / 6.35 / 1.0 m.
  for (int k = 0; k < 3; k++) {
    float lo = pos[0][k], hi = pos[0][k];
    for (int i = 1; i < n; i++) {
      if (pos[i][k] < lo) lo = pos[i][k];
      if (pos[i][k] > hi) hi = pos[i][k];
    }
    if (hi - lo < 0.05f) return false;
  }
  return true;
}

void anchorConfigCopy(float dst[][3], const float src[][3], int n) {
  for (int i = 0; i < n; i++) {
    for (int k = 0; k < 3; k++) dst[i][k] = src[i][k];
  }
}

// El campo "source" de la config viaja dentro del JSON de /config via %s:
// cualquier caracter fuera de [A-Za-z0-9._-] romperia el documento. Se
// sustituye por '_' (nunca se rechaza la config por una etiqueta fea).
void anchorCfgSanitizeSource(char* s, size_t n) {
  if (n == 0) return;
  for (size_t i = 0; i < n && s[i] != '\0'; i++) {
    char c = s[i];
    bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
              || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.';
    if (!ok) s[i] = '_';
  }
  s[n - 1] = '\0';
}

// ---- Modo instalacion: la ESCRITURA de la calibracion no tiene el mismo
// riesgo que la telemetria (GET /data, /config, /ws). POST /config/anchors
// exige el modo armado explicitamente (POST /config/install {"enable":true});
// el modo caduca solo (TTL) y se desarma tras cada aplicacion (un solo uso).
// El ESTADO de autenticacion/instalacion (modo armado, nonce, validez) se
// muta y se lee bajo su propia seccion critica (auditoria v4): dos POST
// concurrentes no pueden armar/consumir a medias ni observar un estado
// intermedio. Mux aparte del del buzon: el HMAC se calcula FUERA de la lock
// y no se bloquea al solver.
portMUX_TYPE anchorCfgAuthMux = portMUX_INITIALIZER_UNLOCKED;
constexpr unsigned long ANCHOR_CFG_INSTALL_TTL_MS = 10UL * 60UL * 1000UL;
unsigned long anchorCfgInstallUntilMs = 0;

void anchorCfgInstallArm(unsigned long now) {
  portENTER_CRITICAL(&anchorCfgAuthMux);
  anchorCfgInstallUntilMs = now + ANCHOR_CFG_INSTALL_TTL_MS;
  portEXIT_CRITICAL(&anchorCfgAuthMux);
}
void anchorCfgInstallDisarm() {
  portENTER_CRITICAL(&anchorCfgAuthMux);
  anchorCfgInstallUntilMs = 0;
  portEXIT_CRITICAL(&anchorCfgAuthMux);
}
bool anchorCfgInstallActive(unsigned long now) {
  portENTER_CRITICAL(&anchorCfgAuthMux);
  bool a = anchorCfgInstallUntilMs != 0 && (long)(anchorCfgInstallUntilMs - now) > 0;
  portEXIT_CRITICAL(&anchorCfgAuthMux);
  return a;
}

// ---- Entrega por buzon con exclusion real (v3) ----
// El POST (nucleo 0, AsyncTCP) NUNCA muta anchorsPos: TaskUWB (nucleo 1) la
// lee durante el solver. Un flag volatile NO da acquire/release en C++ ni
// impide que un segundo POST pise el slot a mitad de consumo (auditoria):
// la entrega va por un buzon de un slot protegido por una seccion critica
// (spinlock en el dispositivo; en host el mock la implementa con std::mutex
// para que las pruebas de concurrencia ejerciten exclusion de verdad).
// Semantica last-wins dentro de la lock: nunca hay mezcla de campos.
portMUX_TYPE anchorCfgMux = portMUX_INITIALIZER_UNLOCKED;

struct AnchorCfgSnapshot {
  float pos[NUM_ANCHORS][3];
  uint32_t version;
  char source[24];
  uint32_t seq;
};
static AnchorCfgSnapshot anchorCfgMbox;
static bool anchorCfgMboxFull = false;
static uint32_t anchorCfgMboxSeq = 0;

uint32_t anchorCfgMailboxPut(const float pos[][3], uint32_t version, const char* source) {
  portENTER_CRITICAL(&anchorCfgMux);
  anchorConfigCopy(anchorCfgMbox.pos, pos, NUM_ANCHORS);
  anchorCfgMbox.version = version;
  strncpy(anchorCfgMbox.source, source, sizeof(anchorCfgMbox.source) - 1);
  anchorCfgMbox.source[sizeof(anchorCfgMbox.source) - 1] = '\0';
  anchorCfgMbox.seq = ++anchorCfgMboxSeq;
  anchorCfgMboxFull = true;  // ultimo paso, dentro de la seccion critica
  uint32_t s = anchorCfgMbox.seq;
  portEXIT_CRITICAL(&anchorCfgMux);
  return s;
}

bool anchorCfgMailboxTake(AnchorCfgSnapshot* out) {
  portENTER_CRITICAL(&anchorCfgMux);
  bool ok = anchorCfgMboxFull;
  if (ok) {
    *out = anchorCfgMbox;        // copia completa bajo la lock
    anchorCfgMboxFull = false;   // consumo unico
  }
  portEXIT_CRITICAL(&anchorCfgMux);
  return ok;
}

void anchorCfgResetFrameState() {
  for (int i = 0; i < NUM_ANCHORS; i++) {
    median_init[i] = false;        // las medianas del marco viejo no contaminan
    kalman_dist_init[i] = false;   // la primera distancia resiembra valor y varianza
    anchor_is_active[i] = true;    // fallos/backoff miden el marco nuevo
    anchor_fail_count[i] = 0;
    anchor_backoff_ms[i] = 0;
    anchor_inactive_ts[i] = 0;
  }
  // Las coordenadas y su confianza tampoco se pueden mezclar entre
  // marcos. Mismo estado que en arranque, antes del primer fix.
  kalman_x = kalman_y = kalman_z = 0.0f;
  kalman_p_x = kalman_p_y = kalman_p_z = 1.0f;
  last_wlsq_time = 0;              // el ultimo fix era de OTRO marco: no servirlo
  last_valid_position_3d[0] = 0.0f;
  last_valid_position_3d[1] = 0.0f;
  last_valid_position_3d[2] = 0.0f;
}

// Publica el buzon en el limite del ciclo del solver. Devuelve true si
// aplico una config nueva (el caller reconstruye el JSON de /config).
bool anchorCfgApplyMailbox() {
  AnchorCfgSnapshot snap;
  if (!anchorCfgMailboxTake(&snap)) return false;
  anchorConfigCopy(anchorsPos, snap.pos, NUM_ANCHORS);
  anchorCfgVersion = snap.version;
  strncpy(anchorCfgSource, snap.source, sizeof(anchorCfgSource) - 1);
  anchorCfgSource[sizeof(anchorCfgSource) - 1] = '\0';
  anchorCfgResetFrameState();
  return true;
}

// ---- Registro NVS indivisible ----
// Un solo blob con magic + version + crc + state + source + pos: escribir
// tres claves por separado dejaba configs mezcladas version/datos tras un
// corte a mitad. La escritura se verifica releyendo antes de confirmar al
// cliente.
// state distingue PERSISTENTEMENTE un candidato en staging de un registro
// activado (auditoria v5): STAGED = escrito y verificado en el slot inactivo
// pero con la activacion sin confirmar; ACTIVATED = indice releido tras el
// flip. Tras un reinicio SOLO arranca un registro ACTIVATED: un candidato
// STAGED se ignora aunque el indice apunte a el. Magic nuevo: los registros
// sin state (v4, nunca desplegado) no son validos.
constexpr uint32_t ANCHOR_CFG_MAGIC = 0x4C5A4347UL;  // "LZCG"
constexpr uint8_t ANCHOR_CFG_STAGED = 1;
constexpr uint8_t ANCHOR_CFG_ACTIVATED = 2;
struct AnchorCfgRecord {
  uint32_t magic;
  uint32_t version;
  uint32_t crc;
  uint8_t state;  // ANCHOR_CFG_STAGED / ANCHOR_CFG_ACTIVATED
  char source[24];
  float pos[NUM_ANCHORS][3];
};

uint32_t anchorCfgCrc(const uint8_t* d, size_t n) {
  uint32_t c = 2166136261UL;  // FNV-1a
  for (size_t i = 0; i < n; i++) { c ^= d[i]; c *= 16777619UL; }
  return c;
}

void anchorCfgPackRecord(AnchorCfgRecord& rec, const float pos[][3], uint32_t version,
                         const char* source, uint8_t state) {
  memset(&rec, 0, sizeof(rec));
  rec.magic = ANCHOR_CFG_MAGIC;
  rec.version = version;
  rec.state = state;
  strncpy(rec.source, source, sizeof(rec.source) - 1);
  anchorConfigCopy(rec.pos, pos, NUM_ANCHORS);
  rec.crc = 0;
  rec.crc = anchorCfgCrc((const uint8_t*)&rec, sizeof(rec));
}

bool anchorCfgRecordOk(const AnchorCfgRecord& rec) {
  if (rec.magic != ANCHOR_CFG_MAGIC || rec.version == 0) return false;
  AnchorCfgRecord tmp = rec;
  uint32_t expect = tmp.crc;
  tmp.crc = 0;
  if (anchorCfgCrc((const uint8_t*)&tmp, sizeof(tmp)) != expect) return false;
  return anchorConfigValid(rec.pos, NUM_ANCHORS);
}

// ---- Ensamblado del cuerpo por peticion ----
// El buffer estatico compartido mezclaba peticiones concurrentes: cada
// peticion lleva su propio estado en el heap (req->_tempObject en el
// handler), acotado a ANCHOR_CFG_MAX_BODY.
constexpr size_t ANCHOR_CFG_MAX_BODY = 1024;
struct AnchorCfgUpload {
  size_t total;
  bool overflow;
  char buf[ANCHOR_CFG_MAX_BODY + 1];
};

bool anchorCfgUploadBegin(AnchorCfgUpload& up, size_t total) {
  if (total == 0 || total > ANCHOR_CFG_MAX_BODY) return false;
  up.total = total;
  up.overflow = false;
  memset(up.buf, 0, sizeof(up.buf));
  return true;
}

bool anchorCfgUploadAppend(AnchorCfgUpload& up, const uint8_t* data, size_t len, size_t index) {
  // Sin index+len: en 32 bits esa suma puede envolver y pasar el chequeo.
  if (up.overflow || index > up.total || len > up.total - index) { up.overflow = true; return false; }
  memcpy(up.buf + index, data, len);
  up.buf[up.total] = '\0';
  return true;
}
// END HOST-TESTABLE

// ===== SOFT POSITION LIMITS (config por despliegue) =====
// BEGIN HOST-TESTABLE
// Se derivan de las coordenadas de las anclas: un despliegue nuevo (p. ej.
// casa entera con anclas por habitacion) solo cambia anchorsPos y los
// limites le siguen. Con la sala actual (10.6 x 6.35 m) reproducen
// EXACTAMENTE los valores cableados originales:
//   x: [min ax, max ax]                     -> [0, 10.6]
//   y: [min ay, max ay + SOFT_LIMIT_MARGIN_Y] -> [0, 6.35 + 0.05 = 6.40]
//   z: [SOFT_LIMIT_Z_MIN, SOFT_LIMIT_Z_MAX] -> [0, 2.5] (las anclas no acotan el techo;
//     tope 2.5: toda z>2.5 queda >2.5 y el floor fix r4 la rechaza; con tope 3.0
//     una basura de 5 m se comprimia a 2.7 m y ENTRABA al Kalman)
// Fuera de los limites la posicion se comprime con factor SOFT_LIMIT_DAMP
// (como antes), nunca se descarta: el fix sigue siendo usable.
constexpr float SOFT_LIMIT_MARGIN_Y = 0.05f;
constexpr float SOFT_LIMIT_Z_MIN = 0.0f;
constexpr float SOFT_LIMIT_Z_MAX = 2.5f;
constexpr float SOFT_LIMIT_DAMP = 0.1f;

// Floor fix r4: una z fuera de [FLOOR_FIX_Z_MIN, FLOOR_FIX_Z_MAX] no es
// fisica en el despliegue (geometria z degradada) y NO se integra al
// Kalman: se mantiene la anterior y se marca z_clamped. Config por
// despliegue como los soft limits; defaults = banda legacy de la sala.
constexpr float FLOOR_FIX_Z_MIN = 0.0f;
constexpr float FLOOR_FIX_Z_MAX = 2.5f;
// Crecimiento de la covarianza de z por ciclo con z retenida (no medida):
// la persona puede haberse movido; sin esto sigma_z decae a ~0.13 m sobre
// un valor congelado [medido pipeline T12] y la fusion confia la z.
constexpr float FLOOR_FIX_PZ_GROW = 0.005f;

void applySoftLimits(float &x, float &y, float &z) {
  float xmin = anchorsPos[0][0], xmax = anchorsPos[0][0];
  float ymin = anchorsPos[0][1], ymax = anchorsPos[0][1];
  for (int i = 1; i < NUM_ANCHORS; i++) {
    if (anchorsPos[i][0] < xmin) xmin = anchorsPos[i][0];
    if (anchorsPos[i][0] > xmax) xmax = anchorsPos[i][0];
    if (anchorsPos[i][1] < ymin) ymin = anchorsPos[i][1];
    if (anchorsPos[i][1] > ymax) ymax = anchorsPos[i][1];
  }
  ymax += SOFT_LIMIT_MARGIN_Y;
  if (x < xmin) x = xmin + (x - xmin) * SOFT_LIMIT_DAMP;
  else if (x > xmax) x = xmax + (x - xmax) * SOFT_LIMIT_DAMP;
  if (y < ymin) y = ymin + (y - ymin) * SOFT_LIMIT_DAMP;
  else if (y > ymax) y = ymax + (y - ymax) * SOFT_LIMIT_DAMP;
  if (z < SOFT_LIMIT_Z_MIN) z = SOFT_LIMIT_Z_MIN + (z - SOFT_LIMIT_Z_MIN) * SOFT_LIMIT_DAMP;
  else if (z > SOFT_LIMIT_Z_MAX) z = SOFT_LIMIT_Z_MAX + (z - SOFT_LIMIT_Z_MAX) * SOFT_LIMIT_DAMP;
}

// Floor fix r4 (politica C, fijada por A/B del reviewer en ronda 4): una z
// fuera de [FLOOR_FIX_Z_MIN, FLOOR_FIX_Z_MAX] no es fisica en el despliegue
// (geometria z degradada) y NO se integra al Kalman: se retiene la anterior
// y se marca z_clamped. Funcion aparte para que los tests de host la usen
// VERBATIM (un espejo a mano divergio del sketch en lote 35).
float selectKalmanZInput(float z_measured, bool &z_clamped) {
  if (z_measured < FLOOR_FIX_Z_MIN || z_measured > FLOOR_FIX_Z_MAX) { z_clamped = true; return kalman_z; }
  return z_measured;
}

// Con z retenida, kalmanFilterPosition3D recibe kalman_z como "medida" y su
// paso de covarianza REDUCE p_z (p*(1-k)) como si hubieramos medido. Restaurar
// la p_z previa y crecer despacio: z retenida = prediccion, no observacion.
void floorFixRestorePz(float p_z_before) {
  kalman_p_z = p_z_before + FLOOR_FIX_PZ_GROW;
  // Tope: con z retenida para siempre p_z crecia sin limite (sigma_z de
  // metros tras minutos); 4.0 m^2 = sigma 2 m ya dice "no se sabe".
  if (kalman_p_z > 4.0f) kalman_p_z = 4.0f;
}

// Sin fix, la posicion publicada es la ultima conocida: su covarianza debe
// crecer por ciclo (la persona se mueve), no quedarse congelada fingiendo
// la precision del ultimo fix. Mismo ritmo y tope que la z retenida.
void kalmanGrowPNoFix() {
  kalman_p_x += FLOOR_FIX_PZ_GROW; if (kalman_p_x > 4.0f) kalman_p_x = 4.0f;
  kalman_p_y += FLOOR_FIX_PZ_GROW; if (kalman_p_y > 4.0f) kalman_p_y = 4.0f;
  kalman_p_z += FLOOR_FIX_PZ_GROW; if (kalman_p_z > 4.0f) kalman_p_z = 4.0f;
}
// END HOST-TESTABLE

// ===== CONFIG RUNTIME v3: autorizacion, JSON por instantanea, NVS A/B =====
// BEGIN HOST-TESTABLE

// ---- Credencial de instalacion UNICA POR DISPOSITIVO ----
// 32 bytes aleatorios (esp_random, primitiva de plataforma) generados en el
// primer arranque y persistidos en NVS. No es una clave compilada ni
// compartida entre tags. Sin clave cargada, TODA escritura esta cerrada
// (fail-closed).
// La clave se mantiene FUERA de los registros compartidos (auditoria v4):
// nunca aparece en logs de operacion, en el dump JSONL del modo
// mantenimiento, en /config, en MQTT ni en ninguna respuesta HTTP. Solo se
// muestra en la ceremonia FISICA de aprovisionamiento: el instalador
// mantiene pulsado BOOT (GPIO0) durante el arranque y
// anchorCfgShowInstallKey() la imprime por Serial en ese momento (setup()).
uint8_t anchorCfgInstallKey[32];
bool anchorCfgInstallKeyOk = false;

void anchorCfgHex(const uint8_t* d, size_t n, char* out) {
  static const char* H = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) {
    out[2 * i] = H[d[i] >> 4];
    out[2 * i + 1] = H[d[i] & 15];
  }
  out[2 * n] = '\0';
}

bool anchorCfgLoadOrCreateInstallKey() {
  Preferences prefs;
  if (!prefs.begin("anchorcfg", false)) return false;
  size_t got = prefs.getBytes("ikey", anchorCfgInstallKey, 32);
  if (got != 32) {
    for (int i = 0; i < 32; i += 4) {
      uint32_t r = esp_random();
      memcpy(anchorCfgInstallKey + i, &r, 4);
    }
    size_t wrote = prefs.putBytes("ikey", anchorCfgInstallKey, 32);
    uint8_t back[32];
    memset(back, 0, sizeof(back));
    size_t rb = prefs.getBytes("ikey", back, 32);
    if (wrote != 32 || rb != 32 || memcmp(back, anchorCfgInstallKey, 32) != 0) {
      prefs.end();
      anchorCfgInstallKeyOk = false;  // sin clave confirmada: todo cerrado
      return false;
    }
    memset(back, 0, sizeof(back));  // la copia de verificacion no queda en RAM
  }
  prefs.end();
  anchorCfgInstallKeyOk = true;
  return true;
}

// Ceremonia fisica de aprovisionamiento: imprime la clave SOLO cuando setup()
// la llama con el boton BOOT (GPIO0) pulsado en el arranque. Fuera de esa
// ceremonia la clave no se imprime nunca (registros compartidos limpios).
void anchorCfgShowInstallKey() {
  if (!anchorCfgInstallKeyOk) {
    Serial.println("[CONFIG] sin clave de instalacion confirmada: escritura cerrada");
    return;
  }
  char hex[65];
  anchorCfgHex(anchorCfgInstallKey, 32, hex);
  Serial.printf("[CONFIG] clave de instalacion UNICA de este tag (copiarla ahora en la app): %s\n", hex);
  memset(hex, 0, sizeof(hex));  // no queda copia imprimible en RAM
}

// ---- Nonce de un solo uso + autorizacion de la ESCRITURA concreta ----
// GET /config/install/challenge emite un nonce (TTL 60 s). Cada POST que
// muta estado lo consume y presenta HMAC_SHA256(clave, proposito ":" nonce
// ":" cuerpo_exacto): la autorizacion cubre la solicitud de escritura, no
// solo abrir una ventana (auditoria). La comparacion es en tiempo constante.
constexpr unsigned long ANCHOR_CFG_NONCE_TTL_MS = 60000UL;
constexpr size_t ANCHOR_CFG_NONCE_HEX_LEN = 32;  // 16 bytes en hex
char anchorCfgNonceHex[33] = "";
unsigned long anchorCfgNonceIssuedMs = 0;
bool anchorCfgNonceValid = false;

// Emite un nonce bajo la seccion critica y entrega COPIA al caller: dos GET
// /config/install/challenge concurrentes nunca leen un nonce a medio emitir
// ni el del otro (auditoria v4). MIENTRAS el nonce vigente no se use ni
// caduque, el challenge devuelve EL MISMO (auditoria v5): un GET no
// autenticado en bucle ya no puede invalidar el nonce de una operacion
// legitima en curso.
void anchorCfgNonceIssue(unsigned long now, char out[33]) {
  static uint32_t ctr = 0;
  portENTER_CRITICAL(&anchorCfgAuthMux);
  bool vigente = anchorCfgNonceValid
                 && (long)(now - anchorCfgNonceIssuedMs) <= (long)ANCHOR_CFG_NONCE_TTL_MS;
  if (!vigente) {
    uint8_t n[16];
    for (int i = 0; i < 16; i += 4) {
      uint32_t r = esp_random() ^ (++ctr * 0x9E3779B9UL);
      memcpy(n + i, &r, 4);
    }
    anchorCfgHex(n, 16, anchorCfgNonceHex);
    anchorCfgNonceIssuedMs = now;
    anchorCfgNonceValid = true;
    memset(n, 0, sizeof(n));
  }
  memcpy(out, anchorCfgNonceHex, 33);
  portEXIT_CRITICAL(&anchorCfgAuthMux);
}

// Formato de la firma ANTES de leerla (auditoria v4): exactamente 64
// caracteres hex. Sin esta validacion una firma corta hacia leer memoria
// fuera del string en la comparacion. Mayusculas y minusculas aceptadas.
bool anchorCfgHexStrOk(const char* s, size_t n) {
  if (strlen(s) != n) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
    if (!ok) return false;
  }
  return true;
}

bool anchorCfgAuthorize(const char* purpose, const char* nonceHex, const char* hmacHex,
                        const uint8_t* body, size_t bodyLen, unsigned long now) {
  if (nonceHex == nullptr || hmacHex == nullptr) return false;
  if (!anchorCfgHexStrOk(hmacHex, 64)) return false;   // formato antes de leer
  if (strlen(nonceHex) != ANCHOR_CFG_NONCE_HEX_LEN) return false;
  if (!anchorCfgInstallKeyOk) return false;  // sin clave provisionada: todo cerrado
  // HMAC esperado FUERA de la lock: buffers locales y clave de solo lectura.
  // La firma cubre "purpose:nonce:cuerpo", y el purpose nombra la ACCION
  // concreta (p.ej. install_arm / install_disarm): una firma de armar no
  // autoriza desarmar (auditoria v6).
  size_t plen = strlen(purpose);
  size_t nlen = strlen(nonceHex);
  size_t mlen = plen + 1 + nlen + 1 + bodyLen;
  uint8_t* msg = (uint8_t*)malloc(mlen);
  if (msg == nullptr) return false;
  memcpy(msg, purpose, plen);
  msg[plen] = ':';
  memcpy(msg + plen + 1, nonceHex, nlen);
  msg[plen + 1 + nlen] = ':';
  if (bodyLen > 0) memcpy(msg + plen + 1 + nlen + 1, body, bodyLen);
  uint8_t dig[32];
  bool cryptoOk = anchorCfgHmacSha256(anchorCfgInstallKey, 32, msg, mlen, dig);
  memset(msg, 0, mlen);
  free(msg);
  if (!cryptoOk) return false;  // la primitiva fallo: fail-closed (auditoria v4)
  char hex[65];
  anchorCfgHex(dig, 32, hex);
  memset(dig, 0, sizeof(dig));
  // Estado, firma y CONSUMO dentro de la MISMA seccion critica (auditoria
  // v6): una firma invalida NO consume el challenge, y el consumo tras
  // autenticar sigue siendo de un solo uso aun con concurrencia (el segundo
  // hilo ya ve el nonce invalido). Un nonce desconocido tampoco consume: una
  // peticion sin autenticar no quema el de una operacion legitima (v5).
  portENTER_CRITICAL(&anchorCfgAuthMux);
  bool expired = anchorCfgNonceValid
                 && (long)(now - anchorCfgNonceIssuedMs) > (long)ANCHOR_CFG_NONCE_TTL_MS;
  bool ok = anchorCfgNonceValid && !expired
            && strcmp(nonceHex, anchorCfgNonceHex) == 0;
  if (ok) {
    uint8_t diff = 0;  // tiempo constante (64 chars, formato ya validado)
    for (int i = 0; i < 64; i++) {
      char c = hmacHex[i];
      if (c >= 'A' && c <= 'F') c = (char)(c + ('a' - 'A'));  // fold a minuscula
      diff |= (uint8_t)((uint8_t)hex[i] ^ (uint8_t)c);
    }
    ok = (diff == 0);
  }
  if (ok || expired) anchorCfgNonceValid = false;  // un solo uso tras autenticar / caducado
  portEXIT_CRITICAL(&anchorCfgAuthMux);
  memset(hex, 0, sizeof(hex));
  return ok;
}

// Slot del que cargo la config EN USO: 0=A, 1=B, -1=defaults de fabrica.
// backup=true: el activo estaba corrupto y arrancamos del respaldo. Se
// declaran aqui porque buildConfigJson los publica en /config.
int anchorCfgRunningSlot = -1;
bool anchorCfgBootedFromBackup = false;

// ---- CONFIG_JSON por instantanea (doble buffer) ----
// TaskUWB reconstruia CONFIG_JSON mientras el nucleo 0 podia estar
// copiandolo para una respuesta: lectura rasgada (auditoria). Ahora se
// construye en el buffer inactivo y el indice activo se intercambia DENTRO
// de la seccion critica; los lectores copian la instantanea bajo la lock.
static char anchorCfgJsonBuf[2][512];
static int anchorCfgJsonActive = 0;

// Append acotado: snprintf devuelve la longitud QUE HABRIA escrito; sumarla
// sin tope hacia off > 512 y el siguiente 512-off envolvia size_t a un
// tamano gigante -> escritura fuera del buffer estatico. Con 6 anclas no
// cabia el desborde, pero el propio comentario preveia mas anclas.
// Devuelve false si no cabe entero (el caller sirve "{}").
static bool cfgJsonAppend(char* w, size_t cap, size_t* off, const char* fmt, ...) {
  if (*off >= cap) return false;
  va_list ap; va_start(ap, fmt);
  int n = vsnprintf(w + *off, cap - *off, fmt, ap);
  va_end(ap);
  if (n < 0 || (size_t)n >= cap - *off) { w[*off] = '\0'; return false; }
  *off += (size_t)n;
  return true;
}

void buildConfigJson() {
    char* w = anchorCfgJsonBuf[1 - anchorCfgJsonActive];  // inactivo: nadie lo lee
    float lim_xmin = anchorsPos[0][0], lim_xmax = anchorsPos[0][0];
    float lim_ymin = anchorsPos[0][1], lim_ymax = anchorsPos[0][1];
    for (int i = 1; i < NUM_ANCHORS; i++) {
      if (anchorsPos[i][0] < lim_xmin) lim_xmin = anchorsPos[i][0];
      if (anchorsPos[i][0] > lim_xmax) lim_xmax = anchorsPos[i][0];
      if (anchorsPos[i][1] < lim_ymin) lim_ymin = anchorsPos[i][1];
      if (anchorsPos[i][1] > lim_ymax) lim_ymax = anchorsPos[i][1];
    }
    lim_ymax += SOFT_LIMIT_MARGIN_Y;
    size_t off = 0;
    bool ok = cfgJsonAppend(w, 512, &off, "{\"anchors_xy\":[");
    for (int i = 0; ok && i < NUM_ANCHORS; i++) {
      ok = cfgJsonAppend(w, 512, &off, "%s[%.2f,%.2f]",
                         i ? "," : "", anchorsPos[i][0], anchorsPos[i][1]);
    }
    // Estado de persistencia declarado con honestidad (auditoria v4):
    // slot = de donde cargo la config en uso ("A"/"B"/"fab" = defaults);
    // backup = true si el slot activo estaba corrupto y se arranco del
    // respaldo. Lectura de int/bool alineados: atomica en ESP32, sin lock.
    const char* slotName = anchorCfgRunningSlot == 0 ? "A"
                         : anchorCfgRunningSlot == 1 ? "B" : "fab";
    // limits x/y = maximos (contrato historico); x_min/y_min aditivos para
    // despliegues con origen no en la esquina (coordenadas negativas validas).
    ok = ok && cfgJsonAppend(w, 512, &off,
                    "],\"limits\":{\"x\":%.2f,\"y\":%.2f,\"x_min\":%.2f,\"y_min\":%.2f},\"cfg\":{\"v\":%lu,\"src\":\"%s\",\"slot\":\"%s\",\"backup\":%s}}",
                    lim_xmax, lim_ymax, lim_xmin, lim_ymin,
                    (unsigned long)anchorCfgVersion, anchorCfgSource,
                    slotName, anchorCfgBootedFromBackup ? "true" : "false");
    if (!ok) {
      // Mas anclas de las que caben: JSON vacio antes que truncado
      // (presupuesto medido en tests/host/test_json_sizes.cpp).
      w[0] = '{'; w[1] = '}'; w[2] = '\0';
    }
    portENTER_CRITICAL(&anchorCfgMux);
    anchorCfgJsonActive = 1 - anchorCfgJsonActive;  // publicacion atomica
    portEXIT_CRITICAL(&anchorCfgMux);
}

void anchorCfgJsonSnapshot(char* out, size_t n) {
  if (n == 0) return;  // n-1 envolvia size_t y strncpy escribia sin limite
  portENTER_CRITICAL(&anchorCfgMux);
  strncpy(out, anchorCfgJsonBuf[anchorCfgJsonActive], n - 1);
  out[n - 1] = '\0';
  portEXIT_CRITICAL(&anchorCfgMux);
}

// ---- Persistencia NVS: staging A/B + indice, con slot en uso protegido (v4) ----
// Escribir la UNICA clave y releerla no implementa rollback: si la
// verificacion falla tras un putBytes completo, la clave ya pudo ser
// sustituida (auditoria). A/B: el registro nuevo va al slot INACTIVO, se
// verifica por relectura, y solo entonces se intercambia el indice (entrada
// pequena con CRC propio en NVS) y se VERIFICA la relectura del indice.
// STAGING no es ACTIVACION (auditoria v4): el slot escrito y verificado es
// solo candidato hasta que la relectura del indice confirma el flip; solo
// entonces la activacion queda confirmada y se actualiza el slot en uso.
// El slot del que arranco la config EN USO nunca es objetivo de staging
// (auditoria v4): si el activo estaba corrupto y arrancamos del respaldo,
// el indice senala al slot corrupto y la alternancia ciega pisaria el
// respaldo que nos sostiene; el objetivo es el OTRO slot respecto al en uso.
// Un corte en cualquier paso deja un estado arrancable conocido: el indice
// apunta al ultimo slot completo. Si la relectura del indice no confirma,
// NO prometemos que se conserva la config anterior: el caller responde 500
// con "estado no confirmado" y no aplica nada en runtime.
enum AnchorCfgSaveResult {
  ANCHOR_CFG_SAVE_OK = 0,
  ANCHOR_CFG_SAVE_UNAVAILABLE = 1,  // NVS no abre
  ANCHOR_CFG_SAVE_SLOT_FAIL = 2,    // staging no confirmado: config en uso intacta
  ANCHOR_CFG_SAVE_IDX_FAIL = 3,     // flip del indice no confirmado: estado desconocido
  ANCHOR_CFG_SAVE_ACT_FAIL = 4      // activacion no confirmada: queda candidato STAGED
};

const char* anchorCfgSlotKey(int i) { return i ? "cfgB" : "cfgA"; }

// La version debe crecer: sin esto, reenviar una config vieja firmada (o un
// reintento de la app que llega tarde) pisaba una calibracion mas nueva en
// silencio, y dos POST seguidos podian dejar NVS y buzon en orden distinto
// al aceptado. last_accepted lo mantiene el handler (tarea AsyncTCP) desde
// la version cargada al arrancar; solo avanza tras guardar OK.
static bool anchorCfgVersionAcceptable(uint32_t version, uint32_t last_accepted) {
  return version > last_accepted;
}

int saveAnchorConfig(const float pos[][3], uint32_t version, const char* source) {
  AnchorCfgRecord rec;
  anchorCfgPackRecord(rec, pos, version, source, ANCHOR_CFG_STAGED);
  Preferences prefs;
  if (!prefs.begin("anchorcfg", false)) return ANCHOR_CFG_SAVE_UNAVAILABLE;
  uint8_t idx = prefs.getUChar("cfgIdx", 0);
  if (idx > 1) idx = 0;
  // Objetivo de staging: NUNCA el slot en uso. Con config en uso es el otro
  // (aunque el indice este desactualizado por un arranque desde respaldo);
  // sin config en uso (defaults), el no activo segun el indice.
  int target = anchorCfgRunningSlot >= 0 ? 1 - anchorCfgRunningSlot : 1 - (int)idx;
  // 1. staging en el slot inactivo (un corte aqui nunca toca la config en uso)
  size_t wrote = prefs.putBytes(anchorCfgSlotKey(target), &rec, sizeof(rec));
  AnchorCfgRecord back;
  memset(&back, 0, sizeof(back));
  size_t got = prefs.getBytes(anchorCfgSlotKey(target), &back, sizeof(back));
  if (wrote != sizeof(rec) || got != sizeof(rec) || memcmp(&rec, &back, sizeof(rec)) != 0) {
    prefs.end();
    // Staging NO confirmado y el indice NO se ha tocado: la config en uso
    // sigue confirmada intacta.
    return ANCHOR_CFG_SAVE_SLOT_FAIL;
  }
  // 2. flip del indice + verificacion por relectura
  size_t w2 = prefs.putUChar("cfgIdx", (uint8_t)target);
  uint8_t back2 = prefs.getUChar("cfgIdx", 0xFF);
  if (w2 == 0 || back2 != (uint8_t)target) {
    prefs.end();
    // Flip NO confirmado: el registro queda STAGED, nunca arranca (v5); NO
    // prometemos que se conserva la config anterior (el caller responde 500
    // con "estado no confirmado" y no aplica nada en runtime).
    return ANCHOR_CFG_SAVE_IDX_FAIL;
  }
  // 3. ACTIVACION: el registro pasa de STAGED a ACTIVATED y se verifica por
  // relectura. Un corte aqui deja el slot STAGED o corrupto y el indice
  // apuntandole: el arranque lo IGNORA y cae al otro slot (ultimo
  // ACTIVATED), estado arrancable conocido.
  anchorCfgPackRecord(rec, pos, version, source, ANCHOR_CFG_ACTIVATED);
  size_t w3 = prefs.putBytes(anchorCfgSlotKey(target), &rec, sizeof(rec));
  memset(&back, 0, sizeof(back));
  size_t got3 = prefs.getBytes(anchorCfgSlotKey(target), &back, sizeof(back));
  prefs.end();
  if (w3 != sizeof(rec) || got3 != sizeof(rec) || memcmp(&rec, &back, sizeof(rec)) != 0) {
    return ANCHOR_CFG_SAVE_ACT_FAIL;  // activacion no confirmada: candidato STAGED
  }
  // Activacion CONFIRMADA (staging + indice + activacion, todo releido): el
  // slot nuevo pasa a ser el en uso y el anterior queda de respaldo intacto.
  anchorCfgRunningSlot = target;
  anchorCfgBootedFromBackup = false;
  return ANCHOR_CFG_SAVE_OK;
}

// loadAnchorConfig: arranca anchorsPos con el default de fabrica y aplica la
// config del slot ACTIVO solo si es valida; si esta corrupta (corte a mitad
// de una escritura anterior) prueba el slot de respaldo; si ninguno vale, el
// default: nunca basura.
void loadAnchorConfig() {
  anchorConfigCopy(anchorsPos, anchorsPosDefault, NUM_ANCHORS);
  Preferences prefs;
  if (!prefs.begin("anchorcfg", true)) return;  // NVS no disponible: default
  uint8_t idx = prefs.getUChar("cfgIdx", 0);
  if (idx > 1) idx = 0;
  AnchorCfgRecord rec;
  bool ok = false;
  int loadedSlot = -1;
  for (int t = 0; t < 2 && !ok; t++) {
    int slot = ((int)idx + t) % 2;  // activo primero; respaldo despues
    memset(&rec, 0, sizeof(rec));
    size_t got = prefs.getBytes(anchorCfgSlotKey(slot), &rec, sizeof(rec));
    ok = (got == sizeof(rec)) && anchorCfgRecordOk(rec);
    if (ok && rec.state != ANCHOR_CFG_ACTIVATED) {
      // Candidato en staging (activacion interrumpida): NUNCA arranca (v5).
      Serial.println("[CONFIG] slot con candidato no activado: se ignora");
      ok = false;
    }
    if (ok) loadedSlot = slot;
    if (!ok && t == 0 && got != 0) {
      Serial.println("[CONFIG] slot activo NVS invalido: probando respaldo");
    }
  }
  prefs.end();
  // Estado de persistencia declarado (slot en uso / respaldo): lo leen
  // buildConfigJson y saveAnchorConfig.
  anchorCfgRunningSlot = loadedSlot;
  anchorCfgBootedFromBackup = ok && loadedSlot != (int)idx;
  if (!ok) return;  // sin config de casa: default de fabrica
  anchorConfigCopy(anchorsPos, rec.pos, NUM_ANCHORS);
  anchorCfgVersion = rec.version;
  strncpy(anchorCfgSource, rec.source, sizeof(anchorCfgSource) - 1);
  anchorCfgSource[sizeof(anchorCfgSource) - 1] = '\0';
  anchorCfgSanitizeSource(anchorCfgSource, sizeof(anchorCfgSource));
  Serial.printf("[CONFIG] anclas de la casa aplicadas (v%lu, %s)\n",
                (unsigned long)anchorCfgVersion, anchorCfgSource);
}
// END HOST-TESTABLE

// HTML Content
const char INDEX_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>Lazarillo</title>
<style>
:root { --ink:#111; --bg:#f4f1ea; --card:#fff; --line:#222; --ok:#0b5d1e; --warn:#f2c200; --bad:#b00020; --info:#1a3d7c; --mute:#3a3a3a; }
* { box-sizing: border-box; }
html { font-size: 125%; }  /* 20 px por defecto, pero respeta la preferencia de tamano de texto del navegador */
body { overflow-wrap:anywhere; margin:0; background:var(--bg); color:var(--ink); font-family: system-ui, "Segoe UI", Roboto, Arial, sans-serif; line-height:1.35; padding-bottom:84px; }
#banner { padding:18px 16px 16px; color:#fff; background:#333; border-bottom:4px solid var(--line); }
#banner.st-ok { background:var(--ok); } #banner.st-lost { background:var(--warn); color:#000; }
#banner.st-fall { background:var(--bad); } #banner.st-out { background:var(--info); } #banner.st-wait { background:#333; }
#b-state { font-size:clamp(1rem, 8vw, 1.9rem); font-weight:800; letter-spacing:.02em; text-transform:uppercase; }
#b-sub { font-size:1.1rem; margin-top:4px; font-weight:600; }
#b-ack { display:none; margin-top:12px; width:100%; }
#banner.st-fall #b-ack { display:block; }
main { max-width:720px; margin:0 auto; padding:12px; }
section { display:none; } section.on { display:block; }
.card { background:var(--card); border:2px solid var(--line); border-radius:6px; padding:14px; margin:0 0 14px; }
h2 { font-size:1.15rem; margin:0 0 10px; }
button { font:inherit; font-weight:700; min-height:52px; padding:10px 16px; border:2px solid var(--line); border-radius:6px; background:#fff; color:var(--ink); cursor:pointer; }
button.primary { background:var(--ink); color:#fff; }
#b-ack { background:#fff; color:#000; }
nav { position:fixed; left:0; right:0; bottom:0; display:flex; background:#fff; border-top:3px solid var(--line); }
nav button { flex:1; border:0; border-right:2px solid var(--line); border-radius:0; min-height:64px; font-size:1.05rem; }
nav button:last-child { border-right:0; }
nav button[aria-current="true"] { background:var(--ink); color:#fff; }
button:focus-visible, textarea:focus-visible, input:focus-visible, summary:focus-visible { outline:4px solid #0a58ff; outline-offset:2px; }
#plan { width:100%; max-width:640px; margin:0 auto; height:auto; display:block; background:#fff; border:2px solid var(--line); }
.room { fill:#fff; stroke:#222; stroke-width:.06; } .room.here { fill:#cfe8d4; stroke-width:.14; }
.room-name { font-size:.55px; font-family:inherit; fill:#111; font-weight:700; }
.anchor { fill:#222; } .anchor-n { font-size:.4px; fill:#fff; text-anchor:middle; font-weight:700; }
.tag-point { fill:#d10000; stroke:#fff; stroke-width:.08; }
.tag-point.stale { fill:#8a8a8a; }
.tag-ring { fill:none; stroke:#111; stroke-width:.07; }
.legend { font-size:.9rem; color:var(--mute); margin:8px 0 0; }
.big { font-size:1.35rem; font-weight:800; margin:0; } .muted { color:var(--mute); }
.rooms { display:grid; grid-template-columns:1fr; gap:10px; }
.rc { border:2px solid var(--line); border-radius:6px; padding:12px; background:#fff; }
.rc.occ { background:#cfe8d4; border-width:4px; } .rc h3 { margin:0; font-size:1.2rem; }
.rc p { margin:4px 0 0; font-size:1rem; font-weight:600; }
#log { list-style:none; margin:0; padding:0; } #log li { padding:8px 0; border-top:1px solid #999; font-size:1rem; }
#log li:first-child { border-top:0; } #log time { font-weight:800; margin-right:8px; }
#log li.bad { color:var(--bad); font-weight:800; }
label { display:block; font-weight:700; margin:12px 0 4px; }
textarea, input[type=number] { font:inherit; width:100%; padding:10px; border:2px solid var(--line); border-radius:6px; background:#fff; color:#000; }
textarea { min-height:7em; font-family: ui-monospace, Menlo, Consolas, monospace; font-size:.9rem; }
.row { display:flex; gap:10px; align-items:flex-end; } .row > * { flex:1; }
#set-msg { font-weight:700; margin-top:8px; min-height:1.4em; }
table { width:100%; border-collapse:collapse; font-size:.95rem; } td, th { text-align:left; padding:6px 4px; border-top:1px solid #999; }
details > summary { font-weight:800; cursor:pointer; min-height:48px; display:flex; align-items:center; }
.note { font-size:.9rem; color:var(--mute); }
@media (min-width:760px) { .rooms { grid-template-columns:1fr 1fr; } html { font-size:118.75%; } }
#banner.st-fall { border-bottom:12px solid #000; }
/* reflow: con zoom 200 % o pantalla de 320 px nada debe salirse (sin scroll horizontal) */
button { max-width:100%; white-space:normal; overflow-wrap:anywhere; }
nav button { min-width:0; padding:8px 2px; }
.row { flex-wrap:wrap; } .row > * { min-width:min(100%, 8rem); }
input, textarea { min-width:0; max-width:100%; }
td, th { overflow-wrap:anywhere; }
.rooms { grid-template-columns:minmax(0,1fr); } .rc { min-width:0; overflow-wrap:anywhere; }
@media (max-width:260px) { nav button { font-size:.62rem; border-right-width:1px; } .rc h3 { font-size:1rem; } .rc { padding:8px; } }
@media (min-width:760px) { .rooms { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
</head>
<body>
<header id="banner" class="st-wait" role="alert" aria-live="assertive" aria-atomic="true">
  <div id="b-state">Conectando</div>
  <div id="b-sub">Esperando datos del tag</div>
  <button id="b-ack" type="button">Estoy bien / ya está atendido</button>
</header>
<main>
  <section id="v-now" class="on">
    <div class="card">
      <p class="big" id="now-room">-</p>
      <p class="muted" id="now-since"></p>
    </div>
    <div class="card">
      <h2>Plano</h2>
      <svg id="plan" role="img" aria-label="Plano de la casa con la posición de la persona"></svg>
      <p class="note">Vista de un solo tag. No confirma que la persona esté bien ni que otras habitaciones estén vacías. Avisos solo en esta pantalla, sin llamada de emergencia.</p>
      <p class="legend">Punto rojo: persona. Gris: posición no actualizada. Cuadrados: anclas.</p>
    </div>
  </section>
  <section id="v-home">
    <div class="card"><h2>Habitaciones</h2><div class="rooms" id="rooms"></div></div>
    <div class="card"><h2>Historial</h2><ul id="log"><li>Sin eventos todavía</li></ul></div>
  </section>
  <section id="v-set">
    <div class="card">
      <h2>Aviso de caída por altura</h2>
      <p class="note">Aviso orientativo basado solo en la altura (z) del tag. La altura es la medida menos fiable del sistema y esta función NO está validada con hardware real. No sustituye a un sistema de alarma.</p>
      <div class="row"><div><label for="s-fz">Altura baja (m)</label><input id="s-fz" type="number" step="0.05" min="0.1" max="1.2"></div>
      <div><label for="s-fs">Durante (s)</label><input id="s-fs" type="number" step="1" min="2" max="60"></div></div>
      <label><input id="s-on" type="checkbox"> Avisar de posible caída</label>
      <label><input id="s-snd" type="checkbox"> Sonido y vibración al avisar</label>
      <label for="s-name">Nombre de la persona</label><input id="s-name" type="text" maxlength="24" style="width:100%;font:inherit;padding:10px;border:2px solid #222;border-radius:6px">
    </div>
    <div class="card">
      <h2>Habitaciones (instalación)</h2>
      <p class="note">Una por línea: Nombre: x0, y0, x1, y1 (metros, esquina inferior izquierda y superior derecha).</p>
      <textarea id="s-rooms" spellcheck="false" aria-label="Habitaciones"></textarea>
      <div class="row" style="margin-top:10px"><button id="s-save" class="primary" type="button">Guardar</button><button id="s-reset" type="button">Restablecer</button></div>
      <div id="set-msg" role="status"></div>
    </div>
    <div class="card">
      <details><summary>Detalles técnicos</summary>
        <table><thead><tr><th>Ancla</th><th>Distancia</th><th>Señal</th></tr></thead><tbody id="anchors-container"></tbody></table>
        <p class="note" id="tech">-</p>
        <p class="note">Home Assistant: el tag publica en MQTT uwb/tag/&lt;id&gt;/status (posición en metros, fix_valid, fix_age_ms).</p>
      </details>
    </div>
  </section>
</main>
<nav aria-label="Secciones">
  <button type="button" data-v="v-now" aria-current="true">Ahora</button>
  <button type="button" data-v="v-home" aria-current="false">Casa</button>
  <button type="button" data-v="v-set" aria-current="false">Ajustes</button>
</nav>
<script>
const $ = (id) => document.getElementById(id);
// ---- configuracion local (solo este navegador) ----
const DEF = { fallZ: 0.4, fallSecs: 4, fallOn: true, sound: false, name: 'Persona', rooms: null };
let cfg = Object.assign({}, DEF);
try { Object.assign(cfg, JSON.parse(localStorage.getItem('lz_cfg') || '{}')); } catch (e) {}
const saveCfg = () => { try { localStorage.setItem('lz_cfg', JSON.stringify(cfg)); } catch (e) {} };

// ---- geometria: anclas desde /config (fuente unica), habitaciones desde Ajustes ----
let roomAnchors = [ { id: 1, x: 0.0, y: 0.0 }, { id: 2, x: 0.0, y: 6.35 }, { id: 3, x: 4, y: 6.35 }, { id: 4, x: 10.6, y: 6.35 }, { id: 5, x: 10.6, y: 0.0 }, { id: 6, x: 5.5, y: 0.0 } ];
function loadConfig(retries) {
  fetch('/config').then(r => r.json()).then(c => {
    if (c && Array.isArray(c.anchors_xy) && c.anchors_xy.length >= 4) {
      roomAnchors = c.anchors_xy.map((p, i) => ({ id: i + 1, x: p[0], y: p[1] }));
      buildPlan();
    } else if (retries > 0) setTimeout(() => loadConfig(retries - 1), 3000);
  }).catch(() => { if (retries > 0) setTimeout(() => loadConfig(retries - 1), 3000); });
}
loadConfig(3);
const VIZ_MARGIN_X = 0.5, VIZ_MARGIN_Y = 0.5;
function vizBounds() {
  const xs = roomAnchors.map(a => a.x), ys = roomAnchors.map(a => a.y);
  return { minX: Math.min(...xs) - VIZ_MARGIN_X, maxX: Math.max(...xs) + VIZ_MARGIN_X, minY: Math.min(...ys) - VIZ_MARGIN_Y, maxY: Math.max(...ys) + VIZ_MARGIN_Y };
}
function defaultRooms() {
  const b = vizBounds(); return [{ name: 'Zona sin configurar', x0: b.minX + VIZ_MARGIN_X, y0: b.minY + VIZ_MARGIN_Y, x1: b.maxX - VIZ_MARGIN_X, y1: b.maxY - VIZ_MARGIN_Y }];
}
const rooms = () => (cfg.rooms && cfg.rooms.length ? cfg.rooms : defaultRooms());
function parseRooms(text) {
  const out = [], errs = [];
  text.split('\n').map(s => s.trim()).filter(Boolean).forEach((ln, i) => {
    const m = ln.match(/^(.+?):\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)$/);
    if (!m) { errs.push('Línea ' + (i + 1) + ': formato Nombre: x0, y0, x1, y1'); return; }
    const [x0, y0, x1, y1] = m.slice(2).map(Number);
    if (!(x1 > x0 && y1 > y0)) { errs.push('Línea ' + (i + 1) + ': x1 e y1 deben ser mayores que x0 e y0'); return; }
    out.push({ name: m[1].trim(), x0, y0, x1, y1 });
  });
  return { rooms: out, errs };
}
const roomsToText = (rs) => rs.map(r => r.name + ': ' + [r.x0, r.y0, r.x1, r.y1].map(v => +v.toFixed(2)).join(', ')).join('\n');
const roomAt = (x, y) => { const r = rooms().find(r => x >= r.x0 && x <= r.x1 && y >= r.y0 && y <= r.y1); return r ? r.name : null; };

// ---- plano SVG (viewBox en metros: se adapta a cualquier ancho) ----
const NS = 'http://www.w3.org/2000/svg';
let plan = { tag: null, ring: null, roomEls: {} };
const tagPosition = { x: 0, y: 0 }, tagTarget = { x: 0, y: 0 };
let havePoint = false;
const el = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
function buildPlan() {
  const b = vizBounds(), svg = $('plan'), H = b.maxY - b.minY;
  svg.innerHTML = '';
  svg.setAttribute('viewBox', `${b.minX} 0 ${b.maxX - b.minX} ${H}`);
  const Y = (y) => b.maxY - y;
  plan.roomEls = {};
  rooms().forEach(r => {
    plan.roomEls[r.name] = el('rect', { class: 'room', x: r.x0, y: Y(r.y1), width: r.x1 - r.x0, height: r.y1 - r.y0 }, svg);
    const t = el('text', { class: 'room-name', x: r.x0 + 0.2, y: Y(r.y1) + 0.65 }, svg); t.textContent = r.name;
  });
  roomAnchors.forEach(a => { el('rect', { class: 'anchor', x: a.x - 0.22, y: Y(a.y) - 0.22, width: 0.44, height: 0.44 }, svg); const t = el('text', { class: 'anchor-n', x: a.x, y: Y(a.y) + 0.14 }, svg); t.textContent = a.id; });
  plan.ring = el('circle', { class: 'tag-ring', r: 0.55, cx: 0, cy: 0, visibility: 'hidden' }, svg);
  plan.tag = el('circle', { class: 'tag-point', r: 0.3, cx: 0, cy: 0, visibility: 'hidden' }, svg);
  if (havePoint) setPoint(tagPosition.x, tagPosition.y);
  if (window.currentFixStale) plan.tag.classList.add('stale');
  highlight();
}
function setPoint(x, y) {
  if (!plan.tag) return; const b = vizBounds(), Y = b.maxY - y;
  plan.tag.setAttribute('cx', x); plan.tag.setAttribute('cy', Y); plan.ring.setAttribute('cx', x); plan.ring.setAttribute('cy', Y);
  plan.tag.setAttribute('visibility', 'visible'); plan.ring.setAttribute('visibility', 'visible');
}
function highlight() { for (const n in plan.roomEls) plan.roomEls[n].classList.toggle('here', n === S.room); }
// Un solo filtro de suavizado, constante de tiempo explicita (sin transicion CSS en .tag-point).
const LERP_TAU_S = 0.09; let lastAnimTs = 0;
function animateTag(ts) {
  const dt = lastAnimTs ? Math.min(0.1, (ts - lastAnimTs) / 1000) : 0.016; lastAnimTs = ts;
  if (havePoint) {
    const dx = tagTarget.x - tagPosition.x, dy = tagTarget.y - tagPosition.y, d = Math.hypot(dx, dy);
    const k = 1 - Math.exp(-dt / (LERP_TAU_S / (1 + d * 0.16)));
    tagPosition.x += dx * k; tagPosition.y += dy * k; setPoint(tagPosition.x, tagPosition.y);
  }
  requestAnimationFrame(animateTag);
}
requestAnimationFrame(animateTag);

// ---- estado de la persona ----
const STALE_FIX_MS = 500;      // fix mas viejo que esto = posicion no actualizada
const LOST_AFTER_S = 4;        // sin posicion fiable continua durante esto = SIN SEÑAL
const ROOM_HOLD_S = 1.5;       // histeresis: cambio de habitacion solo si se mantiene
const NO_DATA_MS = 3000;       // sin mensajes del tag durante esto = sin datos
const S = { room: undefined, roomSince: 0, cand: undefined, candSince: 0, lastMsg: 0, freshSince: 0, staleSince: 0, lost: false, fall: false, fallSince: 0, fallAcked: false, hadFix: false, outside: false, z: null, ever: false };
let lastPacketSeq = null, lastPacketBoot = null;
const retiredPacketBoots = []; // acotado: descarta respuestas tardías de arranques anteriores
const RETIRED_PACKET_BOOTS_MAX = 8;
const logs = [];
const fmt = (t) => new Date(t).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
function logEv(msg, bad) { logs.unshift({ t: Date.now(), msg, bad: !!bad }); logs.length = Math.min(logs.length, 30); renderLog(); }
function renderLog() {
  const ul = $('log'); ul.innerHTML = '';
  if (!logs.length) { const li = document.createElement('li'); li.textContent = 'Sin eventos todavía'; ul.appendChild(li); return; }
  logs.forEach(e => { const li = document.createElement('li'); if (e.bad) li.className = 'bad'; const t = document.createElement('time'); t.textContent = fmt(e.t); li.appendChild(t); li.appendChild(document.createTextNode(e.msg)); ul.appendChild(li); });
}
function isStaleFix(d) { return d.fix_valid !== true || !Number.isFinite(d.fix_age_ms) || d.fix_age_ms < 0 || d.fix_age_ms > STALE_FIX_MS; }
const dur = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return s < 60 ? s + ' s' : s < 3600 ? Math.floor(s / 60) + ' min' : Math.floor(s / 3600) + ' h ' + Math.floor((s % 3600) / 60) + ' min'; };

function onData(d, now) {
  if (!d || typeof d !== 'object' || d.error) { S.staleSince = S.staleSince || now; S.freshSince = 0; S.fallSince = 0; return false; }
  // /data may return the same cached packet repeatedly after UWB stops.
  // Repeated packets are not new measurements or renewed freshness.
  if (!Number.isSafeInteger(d.seq) || d.seq < 0 || d.seq > 0xFFFFFFFF || (!Number.isSafeInteger(d.boot_id) || d.boot_id < 0 || d.boot_id > 0xFFFFFFFF)) {
    S.staleSince = S.staleSince || now; S.freshSince = 0; S.fallSince = 0; return false;
  }
  if (d.boot_id === lastPacketBoot) {
    // Distancia unsigned: acepta el rollover a cero, no duplicados ni
    // muestras fuera de orden. Los paquetes descartados no renuevan lastMsg.
    const step = (d.seq - lastPacketSeq) >>> 0;
    if (step === 0 || step >= 0x80000000) return false;
  } else {
    if (retiredPacketBoots.includes(d.boot_id)) return false;
    if (lastPacketBoot !== null) {
      retiredPacketBoots.push(lastPacketBoot);
      if (retiredPacketBoots.length > RETIRED_PACKET_BOOTS_MAX) retiredPacketBoots.shift();
    }
    // No mezclar una candidata a habitación ni una caída en formación
    // entre arranques. Un aviso ya presentado sigue pendiente de atender.
    S.fallSince = 0;
    S.freshSince = 0;
    S.cand = undefined;
    S.candSince = 0;
  }
  lastPacketSeq = d.seq; lastPacketBoot = d.boot_id;
  if (S.lastMsg && now - S.lastMsg > STALE_FIX_MS) S.fallSince = 0;
  S.lastMsg = now; window.currentAnchorsData = d.anchors; renderAnchors(d);
  const p = d.position, stale = isStaleFix(d), pos = p && Number.isFinite(p.x) && Number.isFinite(p.y);
  window.currentFixStale = stale;
  if (plan.tag) plan.tag.classList.toggle('stale', stale || !pos);
  if (pos) {
    tagTarget.x = p.x; tagTarget.y = p.y;
    if (!havePoint) { tagPosition.x = p.x; tagPosition.y = p.y; havePoint = true; }
  }
  S.z = (p && Number.isFinite(p.z)) ? p.z : null;
  if (stale || !pos || S.z === null || d.z_clamped || !cfg.fallOn) S.fallSince = 0;
  if (!stale && pos) { S.staleSince = 0; if (!S.freshSince) S.freshSince = now; S.hadFix = true; if (!S.ever) { S.ever = true; S.lost = false; } }
  else if (!S.staleSince) { S.staleSince = now; S.freshSince = 0; }
  $('tech').textContent = 'Edad del fix: ' + (d.fix_age_ms == null ? 'sin fix' : d.fix_age_ms + ' ms') + ' · fix_valid: ' + d.fix_valid + ' · seq ' + d.seq + (S.z == null ? '' : ' · z ' + S.z.toFixed(2) + ' m') + (d.z_clamped ? ' · z retenida' : '');
  // habitacion con histeresis, solo con posicion fresca
  if (!stale && pos) {
    const r = roomAt(p.x, p.y);
    if (r !== S.room) {
      if (r !== S.cand) { S.cand = r; S.candSince = now; }
      if (now - S.candSince >= ROOM_HOLD_S * 1000) { S.room = r; S.roomSince = now; S.cand = undefined; logEv(r ? 'Entra en ' + r : 'Sale de las habitaciones'); highlight(); }
    } else S.cand = undefined;
    // caida por altura: z baja y sostenida con fix fresco y z medida (no retenida)
    if (cfg.fallOn && S.z != null && !d.z_clamped) {
      if (S.z < cfg.fallZ) { if (!S.fallSince) S.fallSince = now; if (!S.fall && !S.fallAcked && now - S.fallSince >= cfg.fallSecs * 1000) raiseFall(); }
      else { S.fallSince = 0; S.fallAcked = false; }
    }
  }
  return true;
}
function raiseFall() { S.fall = true; logEv('Posible caída en ' + (S.room || 'zona desconocida') + ' (altura baja)', true); if (cfg.sound) alertSound(); }
$('b-ack').addEventListener('click', () => { S.fall = false; S.fallAcked = true; logEv('Aviso de caída atendido'); render(Date.now()); });
let actx = null;
function alertSound() {
  try { if (navigator.vibrate) navigator.vibrate([400, 200, 400, 200, 400]); } catch (e) {}
  try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); const o = actx.createOscillator(), g = actx.createGain(); o.frequency.value = 880; g.gain.value = 0.2; o.connect(g); g.connect(actx.destination); o.start(); o.stop(actx.currentTime + 0.6); } catch (e) {}
}
// ---- pintado (cada 500 ms: duraciones y deteccion de silencio) ----
function setBanner(cls, state, sub) {
  const b = $('banner'); if (!b.classList.contains(cls)) b.className = cls;
  if ($('b-state').textContent !== state) $('b-state').textContent = state; $('b-sub').textContent = sub;
}
function render(now) {
  const noData = !S.lastMsg || now - S.lastMsg > NO_DATA_MS;
  if (!S.lastMsg || now - S.lastMsg > STALE_FIX_MS) S.fallSince = 0;
  const lostFor = noData ? (S.lastMsg ? now - S.lastMsg : Infinity) : (S.staleSince ? now - S.staleSince : 0);
  const freshNow = !noData && !S.staleSince && S.freshSince > 0;   // recuperar exige un fix fresco, no solo mensajes
  const lost = noData || lostFor > LOST_AFTER_S * 1000 || (S.lost && !freshNow);
  if (lost !== S.lost && S.ever) { S.lost = lost; logEv(lost ? 'Sin señal' : 'Señal recuperada', lost); } else if (!S.ever) S.lost = lost;
  const who = cfg.name || 'Persona';
  let st, sub;
  if (S.fall) { st = 'st-fall'; setBanner(st, 'Posible caída', who + ' · ' + (S.room || 'zona desconocida') + ' · aviso pendiente · z actual ' + (S.z != null ? S.z.toFixed(2) + ' m' : 'sin dato')); }
  else if (!S.lastMsg) { setBanner('st-wait', 'Conectando', 'Esperando datos del tag'); }
  else if (S.lost) { setBanner('st-lost', 'Sin señal', who + ' · última posición ' + (S.room || 'desconocida') + (isFinite(lostFor) ? ' · hace ' + dur(lostFor) : '')); }
  else if (S.room === null && S.roomSince) { setBanner('st-out', 'Fuera de las habitaciones', who + ' · posición fuera del plano'); }
  else if (!S.room) { setBanner('st-wait', 'Localizando', 'Esperando una posición fiable'); }
  else { setBanner('st-ok', 'Señal actualizada', who + ' · ' + S.room + ' · desde hace ' + dur(now - S.roomSince)); }
  $('now-room').textContent = S.lost || !S.room ? (S.room ? 'Última habitación: ' + S.room : (S.roomSince ? 'Fuera de las habitaciones' : 'Sin posición todavía')) : who + ' está en ' + S.room;
  $('now-since').textContent = S.lost ? (isFinite(lostFor) ? 'Sin señal desde hace ' + dur(lostFor) : 'Sin señal') : S.room && S.roomSince ? 'Desde hace ' + dur(now - S.roomSince) : '';
  document.title = (S.fall ? 'CAÍDA - ' : S.lost ? 'Sin señal - ' : '') + 'Lazarillo';
  renderRooms(now);
}
function renderRooms(now) {
  const box = $('rooms'); const rs = rooms(); const key = rs.map(r => r.name + (r.name === S.room && !S.lost ? '*' : '')).join('|') + '|' + S.lost;
  const html = rs.map(r => { const occ = r.name === S.room && !S.lost;
    return '<div class="rc' + (occ ? ' occ' : '') + '"><h3></h3><p>' + (occ ? 'OCUPADA · ' + dur(now - S.roomSince) : r.name === S.room ? 'Última posición conocida' : 'Sin este tag') + '</p></div>'; }).join('');
  if (box.dataset.k !== key + '|' + Math.floor(now / 5000)) { box.innerHTML = html; [...box.children].forEach((c, i) => { c.firstChild.textContent = rs[i].name; }); box.dataset.k = key + '|' + Math.floor(now / 5000); }
}
function renderAnchors(d) {
  const tb = $('anchors-container'); if (!d.anchors) return; tb.innerHTML = '';
  d.anchors.forEach(a => { const ok = a.resp !== false && a.dist !== null && a.dist !== undefined; const tr = document.createElement('tr');
    [ 'Ancla ' + a.id, ok ? (a.dist / 100).toFixed(2) + ' m' : '--', ok && a.rssi !== null ? a.rssi.toFixed(1) + ' dBm' : '--' ].forEach(t => { const td = document.createElement('td'); td.textContent = t; tr.appendChild(td); }); tb.appendChild(tr); });
}
setInterval(() => render(Date.now()), 500);

// ---- transporte: WebSocket con reconexion; /data a 1 Hz si no hay WS ----
let socket = null;
let pollIssued = 0, pollAccepted = 0, wsAccepted = 0;
function connectWS() {
  const conn = new WebSocket(`ws://${window.location.host}/ws`);
  socket = conn;
  conn.addEventListener('message', (evt) => {
    if (socket !== conn) return;
    try {
      const now = Date.now();
      if (onData(JSON.parse(evt.data), now)) wsAccepted++;
      render(now);
    } catch (e) { console.error('WS parse error', e); }
  });
  conn.addEventListener('close', () => { if (socket === conn) setTimeout(connectWS, 2000); });
  conn.addEventListener('error', () => conn.close());
}
connectWS();
function fetchData() {
  const request = ++pollIssued, wsAtStart = wsAccepted;
  fetch('/data').then(r => r.json()).then(d => {
    // Solo una muestra posterior YA aceptada puede invalidar esta
    // respuesta: con red lenta puede haber siempre otro poll en vuelo.
    if (request < pollAccepted || wsAtStart !== wsAccepted) return;
    const now = Date.now();
    if (onData(d, now)) pollAccepted = request;
    render(now);
  }).catch(() => {});
}
setInterval(() => { if (!socket || socket.readyState !== WebSocket.OPEN) fetchData(); }, 1000);

// ---- navegacion y ajustes ----
document.querySelectorAll('nav button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('section').forEach(s => s.classList.toggle('on', s.id === b.dataset.v));
  document.querySelectorAll('nav button').forEach(x => x.setAttribute('aria-current', x === b ? 'true' : 'false')); window.scrollTo(0, 0);
}));
function loadForm() { $('s-fz').value = cfg.fallZ; $('s-fs').value = cfg.fallSecs; $('s-on').checked = !!cfg.fallOn; $('s-snd').checked = !!cfg.sound; $('s-name').value = cfg.name || ''; $('s-rooms').value = roomsToText(rooms()); }
$('s-save').addEventListener('click', () => {
  const r = parseRooms($('s-rooms').value), fz = parseFloat($('s-fz').value), fs = parseFloat($('s-fs').value);
  if (r.errs.length || !r.rooms.length) { $('set-msg').textContent = r.errs[0] || 'Añade al menos una habitación'; return; }
  if (!(fz >= 0.1 && fz <= 1.2) || !(fs >= 2 && fs <= 60)) { $('set-msg').textContent = 'Altura entre 0,1 y 1,2 m; tiempo entre 2 y 60 s'; return; }
  cfg.rooms = r.rooms; cfg.fallZ = fz; cfg.fallSecs = fs; cfg.fallOn = $('s-on').checked; cfg.sound = $('s-snd').checked; cfg.name = $('s-name').value.trim() || 'Persona';
  saveCfg(); S.room = undefined; S.roomSince = 0; buildPlan(); render(Date.now()); $('set-msg').textContent = 'Guardado';
  if (cfg.sound) alertSound();
});
$('s-reset').addEventListener('click', () => { cfg = Object.assign({}, DEF); saveCfg(); loadForm(); S.room = undefined; S.roomSince = 0; buildPlan(); render(Date.now()); $('set-msg').textContent = 'Valores por defecto restablecidos'; });
buildPlan(); loadForm(); render(Date.now());
</script>
</body>
</html>
)rawliteral";

// ===== HELPER FUNCTIONS =====

bool invertMatrix4x4(float A[4][4], float A_inv[4][4]) {
  // Partial pivoting + threshold relative to the largest diagonal: a
  // degenerate anchor set (e.g. 4 coplanar anchors) makes H_T_W_H singular
  // and the old fixed 1e-6 test "inverted" it into garbage/NaN positions.
  float max_diag = 0.0f;
  for (int i = 0; i < 4; i++) {
    if (fabs(A[i][i]) > max_diag) max_diag = fabs(A[i][i]);
  }
  const float eps = max_diag * 1e-5f;
  for (int i = 0; i < 4; i++) {
    for (int j = 0; j < 4; j++) {
      A_inv[i][j] = (i == j) ? 1.0f : 0.0f;
    }
  }
  for (int i = 0; i < 4; i++) {
    int piv = i;
    for (int r = i + 1; r < 4; r++) {
      if (fabs(A[r][i]) > fabs(A[piv][i])) piv = r;
    }
    if (piv != i) {
      for (int j = 0; j < 4; j++) {
        float t = A[i][j]; A[i][j] = A[piv][j]; A[piv][j] = t;
        t = A_inv[i][j]; A_inv[i][j] = A_inv[piv][j]; A_inv[piv][j] = t;
      }
    }
    float pivot = A[i][i];
    if (fabs(pivot) < eps) return false;
    for (int j = 0; j < 4; j++) {
      A[i][j] /= pivot;
      A_inv[i][j] /= pivot;
    }
    for (int k = 0; k < 4; k++) {
      if (k != i) {
        float factor = A[k][i];
        for (int j = 0; j < 4; j++) {
          A[k][j] -= factor * A[i][j];
          A_inv[k][j] -= factor * A_inv[i][j];
        }
      }
    }
  }
  return true;
}

// local_quality: per-anchor weight multiplier from rangingQuality() (1.0 =
// full trust). Solver internals unchanged: this only feeds input quality.
bool calculateWLSQPosition(int* available_anchors, int count, float* x, float* y, float* z, float* local_anchor_dist, float* local_pot_sig, const float* local_quality) {
  if (count < 4) return false; 
  float H_T_W_H[4][4] = {0};
  float H_T_W_Y[4] = {0};

  for (int i = 0; i < count; i++) {
    int anchor_idx = available_anchors[i];
    float ax = anchorsPos[anchor_idx][0];
    float ay = anchorsPos[anchor_idx][1];
    float az = anchorsPos[anchor_idx][2];
    float d = local_anchor_dist[anchor_idx];

    // Uniform noise per anchor is what the captures show: residual sigma has
    // no measurable correlation with RSSI (corr -0.17, R2=0.04 over 24
    // series) or distance (+0.06), so the statistically justified weight is
    // 1/sigma^2 = constant. The old 10^((rssi+90)/20)/(d^2+0.1) form
    // down-weighted far anchors - the ones that carry the z information.
    float weight = 1.0f;
    weight *= local_quality[anchor_idx];
    if (weight < 0.001f) weight = 0.001f;

    float h_row[4] = { -2.0f * ax, -2.0f * ay, -2.0f * az, 1.0f };
    float k_i = ax*ax + ay*ay + az*az;
    float y_val = d*d - k_i;

    for (int r = 0; r < 4; r++) {
      for (int c = 0; c < 4; c++) {
        H_T_W_H[r][c] += h_row[r] * weight * h_row[c];
      }
    }
    for (int r = 0; r < 4; r++) {
      H_T_W_Y[r] += h_row[r] * weight * y_val;
    }
  }

  float H_T_W_H_inv[4][4];
  if (!invertMatrix4x4(H_T_W_H, H_T_W_H_inv)) return false;

  float theta[4] = {0};
  for (int r = 0; r < 4; r++) {
    for (int c = 0; c < 4; c++) {
      theta[r] += H_T_W_H_inv[r][c] * H_T_W_Y[c];
    }
  }
  // A near-singular geometry can still "invert" numerically and return
  // inf/NaN or a point absurdly far outside the anchor volume. Reject it
  // here: a NaN accepted once poisons the Kalman state (and the 2 s
  // last-position fallback) until reboot.
  if (isnan(theta[0]) || isinf(theta[0]) ||
      isnan(theta[1]) || isinf(theta[1]) ||
      isnan(theta[2]) || isinf(theta[2]) ||
      isnan(theta[3]) || isinf(theta[3])) return false;
  if (fabs(theta[0]) > 50.0f || fabs(theta[1]) > 50.0f || fabs(theta[2]) > 50.0f) return false;
  *x = theta[0]; *y = theta[1]; *z = theta[2];
  return true;
}

// Gauss-Newton refinement on the WLSQ fix. The quadratic WLSQ solves a
// LINEARIZED cost (Chan-Ho style): fast and robust as an initializer, but
// biased. One or two Gauss-Newton iterations on the true range cost
// sum w_i * (|p - a_i| - d_i)^2 remove most of that bias and, in simulation,
// eliminate the rare far-off excursion the linearized solver can produce
// (measured: RMSE z 0.415 -> 0.335 m with NLOS+motion, 13.8 m excursion
// gone). Returns false if the refinement diverges or hits a degenerate
// geometry; the caller then keeps the WLSQ point, so this can only help.
bool refineGaussNewton(int* available_anchors, int count, float* x, float* y, float* z, float* local_anchor_dist, float* local_pot_sig, const float* local_quality, int iterations) {
  for (int it = 0; it < iterations; it++) {
    float HtH[3][3] = {{0}};
    float Htr[3] = {0};
    for (int i = 0; i < count; i++) {
      int idx = available_anchors[i];
      float dx = *x - anchorsPos[idx][0];
      float dy = *y - anchorsPos[idx][1];
      float dz = *z - anchorsPos[idx][2];
      float rng = sqrtf(dx*dx + dy*dy + dz*dz);
      if (!(rng > 1e-4f) || isnan(rng) || isinf(rng)) return false;
      // Same weight model as the WLSQ: RSSI, distance and per-anchor quality.
      // Same model as the WLSQ: uniform per-anchor noise (measured), so the
      // only weight left is the per-anchor NLOS quality.
      float weight = 1.0f;
      weight *= local_quality[idx];
      if (weight < 0.001f) weight = 0.001f;
      float residual = rng - local_anchor_dist[idx];
      float h0 = dx / rng, h1 = dy / rng, h2 = dz / rng;
      HtH[0][0] += weight * h0 * h0; HtH[0][1] += weight * h0 * h1; HtH[0][2] += weight * h0 * h2;
      HtH[1][0] += weight * h1 * h0; HtH[1][1] += weight * h1 * h1; HtH[1][2] += weight * h1 * h2;
      HtH[2][0] += weight * h2 * h0; HtH[2][1] += weight * h2 * h1; HtH[2][2] += weight * h2 * h2;
      Htr[0] += weight * h0 * residual;
      Htr[1] += weight * h1 * residual;
      Htr[2] += weight * h2 * residual;
    }
    // Solve the 3x3 normal equations with partial pivoting.
    float m[3][4];
    for (int r = 0; r < 3; r++) { for (int c = 0; c < 3; c++) m[r][c] = HtH[r][c]; m[r][3] = Htr[r]; }
    for (int col = 0; col < 3; col++) {
      int piv = col;
      for (int r = col + 1; r < 3; r++) if (fabs(m[r][col]) > fabs(m[piv][col])) piv = r;
      if (fabs(m[piv][col]) < 1e-12f) return false;
      if (piv != col) { for (int c = col; c < 4; c++) { float t = m[col][c]; m[col][c] = m[piv][c]; m[piv][c] = t; } }
      for (int r = col + 1; r < 3; r++) {
        float f = m[r][col] / m[col][col];
        for (int c = col; c < 4; c++) m[r][c] -= f * m[col][c];
      }
    }
    float delta[3];
    for (int r = 2; r >= 0; r--) {
      delta[r] = m[r][3];
      for (int c = r + 1; c < 3; c++) delta[r] -= m[r][c] * delta[c];
      delta[r] /= m[r][r];
    }
    if (isnan(delta[0]) || isinf(delta[0]) || isnan(delta[1]) || isinf(delta[1]) || isnan(delta[2]) || isinf(delta[2])) return false;
    // Damped step (0.7): full GN removes more bias but amplifies the z
    // variance on noisy static ranges (measured in sim: std z 0.155 ->
    // 0.216 undamped vs 0.163 damped, with nearly the same motion gain).
    *x -= delta[0] * 0.7f; *y -= delta[1] * 0.7f; *z -= delta[2] * 0.7f;
  }
  // Same guardrail as the WLSQ |theta|>50 rejection, re-checked AFTER the
  // refinement: GN can legitimately start inside the guard (WLSQ |x|<50)
  // and walk far past it on adversarial ranges (measured in the T8 fuzz:
  // fixes at x~122 m, compressed by the soft limits to 21.8 m and accepted
  // into the Kalman). Out -> false: the caller skips this fix.
  if (fabs(*x) > 50.0f || fabs(*y) > 50.0f || fabs(*z) > 50.0f) return false;
  return true;
}

// Gauss-Newton refinement on the WLSQ fix. The quadratic WLSQ solves a
// LINEARIZED cost (Chan-Ho style): fast and robust as an initializer, but
// biased. One or two Gauss-Newton iterations on the true range cost
// sum w_i * (|p - a_i| - d_i)^2 remove most of that bias and, in simulation,
// eliminate the rare far-off excursion the linearized solver can produce
// (measured: RMSE z 0.415 -> 0.335 m with NLOS+motion, 13.8 m excursion
// gone). Returns false if the refinement diverges or hits a degenerate
// geometry; the caller then keeps the WLSQ point, so this can only help.

// Sesgo de ranging por ancla (m). Ceros por defecto; medir en el despliegue
// (procedimiento: tests/results/anchor_autocal.txt, APS014/ALADIn).
// INDICE INTERNO: es la posicion 0-based del array (ii), la MISMA fila que
// anchorsPos[ii] y ID_PONG[ii]; NO es el id fisico del ancla. Con IDs
// 1..6 el sesgo del ancla 3 va en ANCHOR_BIAS_M[2]. Debe tener exactamente
// NUM_ANCHORS entradas; tools/check_firmware_config.py lo verifica.
static const float ANCHOR_BIAS_M[NUM_ANCHORS] = {0,0,0,0,0,0};  // AJUSTAR POR DESPLIEGUE

float kalmanFilterDistance(float measurement, int anchor_id) {
    // Correccion de sesgo por ancla [medido CSV: +-0.10..0.45 m; proyecta ~4.5x
    // mas en z que en xy]. ANCHOR_BIAS_M a cero = sin correccion. Constante, da
    // igual antes o despues de la mediana; aqui cubre pipeline y emulador.
    measurement -= ANCHOR_BIAS_M[anchor_id];
    if (measurement < 0.2f) measurement = 0.2f;
    if (!kalman_dist_init[anchor_id]) {
        // Primera medida del ancla: sembrar el estado. Desde 0 con p=0 el
        // primer fix salia ~6% corto (10 m -> 9.43 m) tirando a origen.
        kalman_dist_init[anchor_id] = true;
        kalman_dist[anchor_id][0] = measurement;
        kalman_dist[anchor_id][1] = kalman_dist_r;
        return measurement;
    }
  // Innovation-scaled process noise (same idea as kalmanFilterPosition3D):
  // a fast tag (futsal sprint) changes ranges ~0.3 m between cycles and the
  // fixed q lagged ~2 updates behind; static tags keep the smooth q=0.06.
  float innov_d = measurement - kalman_dist[anchor_id][0];
  float q_eff = kalman_dist_q + 2.0f * innov_d * innov_d;
  if (q_eff > 1.0f) q_eff = 1.0f;
  kalman_dist[anchor_id][1] = kalman_dist[anchor_id][1] + q_eff;
  float k = kalman_dist[anchor_id][1] / (kalman_dist[anchor_id][1] + kalman_dist_r);
  kalman_dist[anchor_id][0] = kalman_dist[anchor_id][0] + k * (measurement - kalman_dist[anchor_id][0]);
  kalman_dist[anchor_id][1] = (1 - k) * kalman_dist[anchor_id][1];
  return kalman_dist[anchor_id][0];
}

void kalmanFilterPosition3D(float measured_x, float measured_y, float measured_z) {
  // Continuous innovation-scaled process noise, PER AXIS: the stepped Q
  // lagged ~1 m behind a 4.5 m/s futsal sprint (emulator A/B: CEP95 1.11 m
  // with the steps), but the shared 3D dist_moved let the noisy z
  // measurement (~6.7x the x/y noise) blow the q of x and y open when
  // static. Q ~ innov_axis^2 tracks velocity smoothly per axis; the cap
  // keeps a garbage fix from blowing the covariance open.
  float inx = measured_x - kalman_x, iny = measured_y - kalman_y, inz = measured_z - kalman_z;
  float q_x = 0.005f + 4.0f * inx * inx;
  float q_y = 0.005f + 4.0f * iny * iny;
  float q_z = 0.005f + 4.0f * inz * inz;
  if (q_x > 0.5f) q_x = 0.5f;
  if (q_y > 0.5f) q_y = 0.5f;
  if (q_z > 0.5f) q_z = 0.5f;
  
  kalman_p_x += q_x; kalman_p_y += q_y; kalman_p_z += q_z;
  float k_x = kalman_p_x / (kalman_p_x + kalman_r);
  float k_y = kalman_p_y / (kalman_p_y + kalman_r);
  float k_z = kalman_p_z / (kalman_p_z + kalman_r);
  
  kalman_x += k_x * (measured_x - kalman_x);
  kalman_y += k_y * (measured_y - kalman_y);
  kalman_z += k_z * (measured_z - kalman_z);
  
  kalman_p_x *= (1 - k_x); kalman_p_y *= (1 - k_y); kalman_p_z *= (1 - k_z);
}

// Generate data in JSON format (Thread-Safe Reading).
// Writes into the caller's buffer: the /ws loop used to build an Arduino
// String (heap alloc + serialize) at 50 Hz forever - classic ESP32 heap
// fragmentation source. StaticJsonDocument lives on the stack.
// Doc budget measured in host with ArduinoJson 6.21.5
// (Indoor-UWB/tests/host/test_json_sizes.cpp).
// /data returns diagnostic JSON on failure; /ws must only queue snapshots.
size_t getDataJson(char* out, size_t out_len, bool allowFallback) {
  if (!out || out_len == 0) return 0;
  out[0] = '\0';
  // Never return partial JSON, including error and mutex-timeout responses.
  const auto response = [out, out_len, allowFallback](const char* text) -> size_t {
    if (!allowFallback) return 0;
    const size_t n = strlen(text);
    if (n >= out_len) return 0;
    memcpy(out, text, n + 1);
    return n;
  };
  // Cache keyed by global_seq: the /ws loop serializes at 50 Hz but the fix
  // only advances at the TDMA rate (~15 Hz), so ~70% of the serializations
  // were byte-identical. StaticJsonDocument on the stack + serialize was the
  // hottest alloc/CPU path in TaskWeb. Cache lives inside the mutex, so the
  // async HTTP task and the WS loop can't tear it.
  static char json_cache[2048];
  static size_t json_cache_n = 0;
  static uint32_t json_cache_seq = 0xFFFFFFFFUL;
  StaticJsonDocument<2048> doc;
  
  // Lock Mutex to read globals safely
  if (xSemaphoreTake(dataMutex, pdMS_TO_TICKS(10)) == pdTRUE) {
      if (global_seq == json_cache_seq && json_cache_n > 0 && json_cache_n < out_len) {
        memcpy(out, json_cache, json_cache_n);
        out[json_cache_n] = '\0';
        xSemaphoreGive(dataMutex);
        return json_cache_n;
      }
      JsonArray anchorsArray = doc.createNestedArray("anchors");
      for (int i = 0; i < NUM_ANCHORS; i++) {
        JsonObject anchorObject = anchorsArray.createNestedObject();
        anchorObject["id"] = ID_PONG[i];
        anchorObject["resp"] = global_anchor_resp[i];
        // non-finite -> null (never an invented 0 m / -100 dBm); UI shows "--"
        if ((!isnan(global_anchor_distance[i]) && !isinf(global_anchor_distance[i]))) anchorObject["dist"] = global_anchor_distance[i] * 100; else anchorObject["dist"] = nullptr;
        if ((!isnan(global_pot_sig[i]) && !isinf(global_pot_sig[i]))) anchorObject["rssi"] = global_pot_sig[i]; else anchorObject["rssi"] = nullptr;
        anchorObject["fp"] = isnan(global_anchor_fp[i]) || isinf(global_anchor_fp[i]) ? -100.0 : global_anchor_fp[i];
        anchorObject["nlos"] = global_anchor_nlos[i];
      }
      JsonObject positionObject = doc.createNestedObject("position");
      // null (not 0.0) when non-finite or before the first fix: 0,0 would draw a false origin
      const bool have_fix_ever = global_fix_age_ms != 0xFFFFFFFFUL;
      if (have_fix_ever && (!isnan(global_tagPositionX) && !isinf(global_tagPositionX))) positionObject["x"] = global_tagPositionX; else positionObject["x"] = nullptr;
      if (have_fix_ever && (!isnan(global_tagPositionY) && !isinf(global_tagPositionY))) positionObject["y"] = global_tagPositionY; else positionObject["y"] = nullptr;
      if (have_fix_ever && (!isnan(global_tagPositionZ) && !isinf(global_tagPositionZ))) positionObject["z"] = global_tagPositionZ; else positionObject["z"] = nullptr;
      // /data and /ws: position in m, anchor dist in cm (legacy, kept for the web UI).
      // MQTT is all metres. Units are now explicit so nobody has to guess.
      JsonObject units = doc.createNestedObject("units");
      units["position"] = "m"; units["dist"] = "cm";
      doc["seq"] = global_seq;
      doc["boot_id"] = boot_id;
      JsonArray sg = doc.createNestedArray("sigma_m");
      for (int k = 0; k < 3; k++) sg.add(global_sigma[k]);
      doc["fix_valid"] = global_fix_valid;
      if (global_fix_age_ms == 0xFFFFFFFFUL) doc["fix_age_ms"] = nullptr; else doc["fix_age_ms"] = global_fix_age_ms;
      doc["z_clamped"] = global_z_clamped;
      if (doc.overflowed()) {  // fields were dropped: say so instead of serving a partial doc
        xSemaphoreGive(dataMutex);
        return response("{\"error\":\"json_overflow\"}");
      }
      if (measureJson(doc) >= out_len) {
        xSemaphoreGive(dataMutex);
        return response("{\"error\":\"buffer_too_small\"}");
      }
      size_t n = serializeJson(doc, out, out_len);
      // Cache update inside the mutex: a half-written cache could otherwise
      // pass the seq check in the async HTTP task and serve torn JSON.
      if (n > 0 && n < sizeof(json_cache)) {
        memcpy(json_cache, out, n);
        json_cache_n = n;
        json_cache_seq = global_seq;
      }
      xSemaphoreGive(dataMutex);
      return n;
  }
  // Failed to take mutex, return empty object
  return response("{}");
}

size_t getDataJson(char* out, size_t out_len) {
  return getDataJson(out, out_len, true);
}

// Median Filter Function
// BEGIN TAG-AUDIT HOST-TESTABLE
float calculateMedian(float new_val, int anchor_idx) {
    // Ventana caducada: tras >1 s sin medidas (ancla en backoff, tag fuera
    // de alcance) la mediana de valores viejos retenia la distancia antigua
    // 2-3 ciclos aunque la persona se hubiera movido.
    if (median_init[anchor_idx] && millis() - median_last_ms[anchor_idx] > 1000UL) {
        median_init[anchor_idx] = false;
    }
    median_last_ms[anchor_idx] = millis();
    // Initialize buffer if first run
    if (!median_init[anchor_idx]) {
        for(int i=0; i<MEDIAN_WINDOW_SIZE; i++) median_buffer[anchor_idx][i] = new_val;
        median_init[anchor_idx] = true;
    }

    // Add new value to circular buffer
    median_buffer[anchor_idx][median_idx[anchor_idx]] = new_val;
    median_idx[anchor_idx] = (median_idx[anchor_idx] + 1) % MEDIAN_WINDOW_SIZE;

    // Create a temporary array for sorting
    float sorted[MEDIAN_WINDOW_SIZE];
    for (int i = 0; i < MEDIAN_WINDOW_SIZE; i++) {
        sorted[i] = median_buffer[anchor_idx][i];
    }

    // Bubble Sort (Efficient for small N=5)
    for (int i = 0; i < MEDIAN_WINDOW_SIZE - 1; i++) {
        for (int j = 0; j < MEDIAN_WINDOW_SIZE - i - 1; j++) {
            if (sorted[j] > sorted[j + 1]) {
                float temp = sorted[j];
                sorted[j] = sorted[j + 1];
                sorted[j + 1] = temp;
            }
        }
    }

    // Return Median
    return sorted[MEDIAN_WINDOW_SIZE / 2];
}
// END TAG-AUDIT HOST-TESTABLE

// ===== RANGING FRAME VALIDATION =====
// BEGIN HOST-TESTABLE
// Sanity bounds for one ranging result. The room diagonal is ~12.4 m, so
// 30 m is generous. Values outside (0.2, 30) m - including the 0.0 that a
// failed/garbage exchange produced - are radio/protocol garbage. Feeding
// them into the filters was bad enough; worse, calculateWLSQPosition gives
// d=0 the HIGHEST weight (1/(d^2+0.1) = 10) and such anchors still counted
// as 'responded', so one corrupt ranging dragged the whole fix.
static bool isPlausibleDistance(float d) {
    return d > 0.2f && d < 60.0f;  // [medido] 30 m rechazaba rangings VALIDOS en
    // campo 40x20 (esquina-ancla ~45 m). 60 m sigue rechazando basura.
}

// A frame may only advance the exchange if it is exactly the stage we are
// waiting for. With 2 tags in the air, frames from the OTHER tag's exchange
// (its polls carry the same destination anchor ID, its finals arrive while we
// wait for a report) used to be accepted as ours: stage 1 accepted any
// non-error frame with matching destination (another tag's POLL qualifies!)
// and stage 3 accepted any non-error frame at all (another tag's FINAL
// qualifies, and ds_processRTInfo then read t_roundB/t_replyB out of a
// 4-byte frame). That mixed two exchanges and fed garbage timestamps into
// the median/Kalman filters.
static bool isExpectedRangingFrame(int rx_status, int expected_stage,
                                   int expected_sender, int expected_dest) {
    if (rx_status != 1) return false; // 0 = no frame yet, 2 = RX error
    if (DW3000.ds_isErrorFrame()) return false;
    if (DW3000.ds_getStage() != expected_stage) return false;
    if (expected_sender >= 0 && DW3000.getSenderID() != expected_sender) return false;
    if (expected_dest >= 0 && DW3000.getDestinationID() != expected_dest) return false;
    return true;
}
// Coordinated identity (anchor.ino + this tag; reflash TOGETHER - a mixed
// fleet fails closed and simply does not range):
//   poll/final:  sender = TAG_ID,   dest = anchor ID
//   response:    sender = anchor,   dest = TAG_ID (echo of the poll sender)
//   RT report:   byte1 = anchor,    byte2 = TAG_ID (ds_sendRTInfo writes
//                the anchor's destination var to byte1, sender var to byte2;
//                anchor.ino sets them to ID_PONG / peer before sending)
// Before this, the response carried sender 0 / dest anchor and the report
// dest 0, so with two tags in the air either could accept the other's
// response/report when slots overlapped (fallback clock, grace window).
// Maint initiators identify as 0xA0|anchor, outside the tag namespace, so
// their exchanges can never pass these checks either.
static bool isExpectedReportFrame(int rx_status, int expected_anchor) {
    return isExpectedRangingFrame(rx_status, 4, expected_anchor, TAG_ID);
}
// Decision al recibir algo esperando RESP/REPORT. Clave: tras una trama
// ajena o un error RX el DW3000 sale de RX (sin RXAUTR en SYS_CFG; el
// firmware de ancla rearma con standardRX() tras cada trama ajena). La
// gracia anterior solo extendia el timeout SIN rearmar: esperaba con la
// radio apagada y la respuesta real se perdia igual. Rearmar siempre que
// lo recibido no sea lo esperado; la gracia (una extension) es aparte.
// RxWaitAction esta definido en sketch_fwd.h (prototipos generados).
static RxWaitAction rxWaitAction(bool is_expected, bool grace_used) {
    if (is_expected) return RX_WAIT_ACCEPT;
    return grace_used ? RX_WAIT_REARM_ONLY : RX_WAIT_REARM_GRACE;
}
// DW3000 timestamps are 40-bit: they wrap every 2^40 * 15.65 ps ~= 17.2 s
// (not hours). Masking the delta to 40 bits survives the wrap. The bound
// is the live exchange, same as anchor.ino: this tag abandons an exchange
// 3 ms after its last frame, so a round/reply delta beyond 8 ms is a
// stale/foreign timestamp, not timing - and zero means the same register
// was read twice. (The old bound, 2^31 units ~= 33 ms, let both through.)
static const long long MAX_DELTA_TS40 = 511182108LL; // 8 ms / 15.65 ps
static bool deltaTs40(long long rx_ts, long long tx_ts, int* out) {
    long long d = (rx_ts - tx_ts) & 0xFFFFFFFFFFLL;
    if (d <= 0 || d > MAX_DELTA_TS40) return false;
    *out = (int)d;
    return true;
}
// Same live-exchange bound for the t_roundB/t_replyB that arrive ON THE
// WIRE in the RT report: a stale/spoofed report claiming a >8 ms round
// can still land inside the distance plausibility window.
static bool wireDeltasPlausible(int t_roundB, int t_replyB) {
    return t_roundB > 0 && t_roundB <= MAX_DELTA_TS40
        && t_replyB > 0 && t_replyB <= MAX_DELTA_TS40;
}
// END HOST-TESTABLE

// ===== TDMA SLOT POSITION =====
// BEGIN HOST-TESTABLE
// Slot position inside the TDMA cycle. When SNTP has synced the wall clock,
// derive it from epoch milliseconds: two tags then share the cycle phase no
// matter when each one booted. With the old millis() basis the phase came
// from each boot instant - nothing aligns two boots, and crystal drift
// (~20-50 ppm, i.e. ~2-6 ms/hour on a 33 ms slot) walks the slots into each
// other. While unsynced it falls back to millis() (documented as NOT
// synchronized between tags). SNTP accuracy on a LAN (order of ms) is far
// below the 33 ms slot width, so sync jitter cannot flip a slot.
struct TdmaTick {
    unsigned long in_cycle;  // ms inside the current TDMA cycle
    uint64_t cycle;          // cycle counter (one sweep max per value)
};

static unsigned long tdmaTimeInCycleFromMs(uint64_t basis_ms) {
    return (unsigned long)(basis_ms % TDMA_CYCLE_MS);
}

static uint64_t tdmaCycleIndexFromMs(uint64_t basis_ms) {
    return basis_ms / TDMA_CYCLE_MS;
}

// One snapshot of the time basis for BOTH fields: calling gettimeofday twice
// around a cycle boundary could pair the old cycle index with the new slot
// phase and skip or duplicate a sweep.
static TdmaTick tdmaTick(unsigned long fallback_millis) {
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    uint64_t basis_ms = fallback_millis;
    if (tv.tv_sec > 1700000000L) { // same "synced" criterion as utc_s
        basis_ms = (uint64_t)tv.tv_sec * 1000ULL + (uint64_t)(tv.tv_usec / 1000);
    }
    TdmaTick t;
    t.in_cycle = tdmaTimeInCycleFromMs(basis_ms);
    t.cycle = tdmaCycleIndexFromMs(basis_ms);
    return t;
}

static unsigned long tdmaTimeInCycle(unsigned long fallback_millis) {
    return tdmaTick(fallback_millis).in_cycle;
}

static bool tdmaIsMySlot(unsigned long time_in_cycle, int tag_id) {
    unsigned long slot_start = (unsigned long)(tag_id - 1) * TDMA_SLOT_DURATION_MS;
    return time_in_cycle >= slot_start && time_in_cycle < slot_start + TDMA_SLOT_DURATION_MS;
}

// One sweep per TDMA cycle, not merely one per 12 ms poll. The old gate reset
// its update timer every 12 ms, so inside the 33 ms slot a sweep that ended
// early (all anchors skipped/backed off) could start again two or three times,
// burning airtime and colliding with the next tag. The emulator already
// models one sweep per slot (tests/host/emu/tag_runner.inc, last_slot_idx);
// this makes the sketch match it. probe_due is false between the 1 Hz probes
// while the tag sleeps in low power, so the same helper also throttles those.
// No empezar un intercambio pegado al fin del slot: el chequeo anterior
// solo miraba "sigo en mi slot" antes de cada ancla, asi que un poll a
// 32.9 ms con timeout de 3 ms (+gracia) transmitia/esperaba dentro del
// slot del otro tag. Exigir un minimo restante acota el cruce al caso de
// gracia por trama ajena (el otro tag ya esta en el aire).
static bool tdmaCanStartExchange(unsigned long time_in_cycle, int tag_id,
                                 unsigned long min_remaining_ms) {
    if (!tdmaIsMySlot(time_in_cycle, tag_id)) return false;
    unsigned long slot_end = (unsigned long)tag_id * TDMA_SLOT_DURATION_MS;
    return slot_end - time_in_cycle >= min_remaining_ms;
}

// Orden de barrido rotado por ciclo: si el slot se agota a mitad, el
// truncamiento ya no castiga siempre a las ultimas anclas (la 6 quedaba
// sistematicamente sin medir cuando las respuestas iban lentas).
static int tdmaAnchorOrderIndex(int position, uint64_t cycle_index, int num_anchors) {
    return (int)((position + (int)(cycle_index % (uint64_t)num_anchors)) % num_anchors);
}

static bool tdmaSweepDue(bool probe_due, unsigned long time_in_cycle, int tag_id,
                         uint64_t cycle_index, uint64_t* last_cycle) {
    if (!probe_due) return false;
    if (!tdmaIsMySlot(time_in_cycle, tag_id)) return false;
    if (*last_cycle == cycle_index) return false;
    *last_cycle = cycle_index;
    return true;
}
// END HOST-TESTABLE

// ===== RANGING QUALITY (NLOS) =====
// BEGIN HOST-TESTABLE
// NLOS heuristic: when the first path is much weaker than the total received
// power, the direct ray was attenuated (person/wall in between) and the
// ranging tends to read LONG. Margin is a Decawave-style rule of thumb to be
// calibrated against measured data; the factor only DOWNWEIGHTS the anchor
// in the solver, it never discards it (geometry still beats no geometry).
#define NLOS_MARGIN_DB 6.0f
#define NLOS_WEIGHT_FACTOR 0.25f
static bool isLikelyNLOS(float total_dbm, float first_path_dbm) {
    // getSignalStrength puede dar -inf (CIRpower=0 -> log10(0)): con total
    // -inf y fp finito el margen era -inf y la calidad salia plena (1.0)
    // para una medida sin senal valida. Sin datos finitos: desconfiar.
    if (isnan(total_dbm) || isinf(total_dbm) || isnan(first_path_dbm) || isinf(first_path_dbm)) return true;
    return (total_dbm - first_path_dbm) > NLOS_MARGIN_DB;
}
static float rangingQuality(float total_dbm, float first_path_dbm) {
    return isLikelyNLOS(total_dbm, first_path_dbm) ? NLOS_WEIGHT_FACTOR : 1.0f;
}
// END HOST-TESTABLE

#ifdef UWB_DIAG_RAW
// ===== DIAGNOSTICO CRUDO POR ANCLA (opt-in, -DUWB_DIAG_RAW; por defecto NO se compila) =====
// BEGIN DIAG-HOST-TESTABLE
// {"seq":N,"anchor_raw":{"<id>":{"d":m,"c1":..,"pac":..,"dgc":..,"f1":..,"f2":..,"f3":..,"v":0|1},..}}
// Solo anclas que contestaron stage 4. d = null si no es finita. Devuelve 0 si no cabe en out (sin truncar).
static size_t formatDiagJson(char* out, size_t n, uint32_t seq, uint32_t boot, const bool* ok, const float* raw_m, const DW3000RawDiag* dg, const int* ids, int count) {
    size_t off = 0;
    int w = snprintf(out, n, "{\"seq\":%lu,\"boot_id\":%lu,\"anchor_raw\":{", (unsigned long)seq, (unsigned long)boot);
    if (w < 0 || (size_t)w >= n) return 0;
    off = (size_t)w;
    bool first = true;
    for (int i = 0; i < count; i++) {
        if (!ok[i]) continue;
        char dbuf[64];
        if (!isnan(raw_m[i]) && !isinf(raw_m[i])) snprintf(dbuf, sizeof dbuf, "%.9g", raw_m[i]); else snprintf(dbuf, sizeof dbuf, "null");
        w = snprintf(out + off, n - off, "%s\"%d\":{\"d\":%s,\"c1\":%lu,\"pac\":%u,\"dgc\":%u,\"f1\":%lu,\"f2\":%lu,\"f3\":%lu,\"v\":%d}",
                     first ? "" : ",", ids[i], dbuf, (unsigned long)dg[i].ip_diag1_raw, (unsigned)dg[i].pac, (unsigned)dg[i].dgc,
                     (unsigned long)dg[i].f1, (unsigned long)dg[i].f2, (unsigned long)dg[i].f3, dg[i].valid ? 1 : 0);
        if (w < 0 || (size_t)w >= n - off) return 0;
        off += (size_t)w; first = false;
    }
    if (off + 3 > n) return 0;
    out[off++] = '}'; out[off++] = '}'; out[off] = 0;
    return off;
}
// END DIAG-HOST-TESTABLE
static uint32_t mqtt_diag_overflow = 0;
static char diag_topic[30];
#endif

// ===== LOW POWER POLICY =====
// BEGIN HOST-TESTABLE
// Enter low power after 5 min without ANY anchor answering (e.g. anchors off
// or all out of range), probe at ~1 Hz while in it, and leave as soon as one
// anchor responds. The old code could never enter (it counted "having a TDMA
// slot" as activity, and the slot always exists) and could never leave (it
// stopped ranging altogether in low power, so no anchor could ever answer).
static bool lowPowerShouldEnter(unsigned long ms_since_any_response) {
    return ms_since_any_response >= 300000UL;
}
static bool lowPowerShouldExit(bool any_anchor_responded) {
    return any_anchor_responded;
}
// END HOST-TESTABLE

// ===== TASKS =====

// CORE 1: UWB Physics Task
void TaskUWB(void *pvParameters) {
    Serial.println("[Core 1] UWB Task Started");

    // Subscribe to the Task Watchdog (already running for loopTask in
    // Arduino). If the radio state machine ever wedges (the library has
    // unbounded wait loops, e.g. init()'s IDLE waits), the TWDT panics and
    // reboots instead of hanging the positioning silently. No-op if the
    // TWDT is disabled in sdkconfig.
    esp_task_wdt_add(nullptr);

    // Local variables for this task
    float local_anchor_distance[NUM_ANCHORS] = {0};
    float local_pot_sig[NUM_ANCHORS] = {0};
    bool local_anchor_responded[NUM_ANCHORS] = {false};
    
    float local_anchor_quality[NUM_ANCHORS] = {0};
    bool local_anchor_nlos[NUM_ANCHORS] = {false};
    float local_anchor_fp[NUM_ANCHORS] = {0};
#ifdef UWB_DIAG_RAW
    float local_raw_m[NUM_ANCHORS] = {0};
    DW3000RawDiag local_diag[NUM_ANCHORS] = {};
    bool local_diag_ok[NUM_ANCHORS] = {false};
#endif

    // Ranging state variables
    int curr_stage = 0;
    int t_roundA = 0, t_replyA = 0;
    long long rx = 0, tx = 0;
    int clock_offset = 0;
    int report_t_roundB = 0, report_t_replyB = 0; // captured at report detection (stage 3)
    float report_rssi = -120.0f, report_fp = -120.0f;
#ifdef UWB_DIAG_RAW
    DW3000RawDiag report_diag = {};
#endif
    int ranging_time = 0;
    bool waitingForResponse = false;
    bool foreign_grace_used = false; // one extra window when someone else's frame ate ours
    unsigned long timeoutStart = 0;
    const unsigned long RESPONSE_TIMEOUT = 3;
    int rx_status;
    int fin_de_com = 0;
    int consecutive_timeouts = 0; // across anchors: a full sweep of failures means a wedged radio
    int consecutive_tx_fails = 0; // TX never left the chip (upstream issue #16): a sweep of those means wedged radio

    // ds_sendFrame returns false when the DW3000 never completed the TX (the
    // wedge scenario of upstream issue #16). Not the anchor's fault, so no
    // backoff for it: just radio recovery. Same escalation policy as the
    // timeout streak: light recovery per failure, full re-init when a whole
    // sweep fails. Root cause (chip lockup in RX) is NOT fixed here; that
    // needs hardware validation (see tests/INFORME or the lib review).
    auto txFailRecover = [&](int anchor_idx) {
        consecutive_tx_fails++;
        if (consecutive_tx_fails >= NUM_ANCHORS) {
            consecutive_tx_fails = 0;
            // init() acotado pero largo (esperas IDLE 2+2 s + PGF 1 s si el
            // chip esta muerto): sin alimentar el TWDT (5 s) la recuperacion
            // moria en panic-reboot antes de poder devolver false.
            esp_task_wdt_reset();
            DW3000.softReset(); delay(1);
            if (!DW3000.init()) Serial.println("[UWB] re-init tras TX fails: IDLE no alcanzado");
            esp_task_wdt_reset();
            DW3000.configureAsTX(); DW3000.clearSystemStatus();
        } else {
            DW3000.clearSystemStatus(); DW3000.standardRX();
        }
        local_anchor_distance[anchor_idx] = 0; local_pot_sig[anchor_idx] = -120.0f;
    };

    unsigned long lastActivityTime = millis();
    bool lowPowerMode = false;
    unsigned long lastProbeMs = millis(); // low power: at most one probe per second
    uint64_t last_swept_cycle = UINT64_MAX;
#if UWB_HANDOVER_PROBE
    unsigned long handover_last_probe[NUM_ANCHORS] = {};
    constexpr int sweep_limit = NUM_ANCHORS + 1;
#else
    constexpr int sweep_limit = NUM_ANCHORS;
#endif

    for(;;) {
        unsigned long currentMillis = millis();
        esp_task_wdt_reset();

        // Config de anclas pendiente (POST /config/anchors): se publica AQUI,
        // en el limite del ciclo del solver, nunca a media lectura; se
        // reinicia el estado dependiente del marco y se reconstruye /config.
        if (anchorCfgApplyMailbox()) {
            buildConfigJson();
        }

        // Low Power Logic: activity means an anchor actually answered.
        if (!lowPowerMode && lowPowerShouldEnter(currentMillis - lastActivityTime)) {
            lowPowerMode = true;
        }

        // In low power we still probe at ~1 Hz: ranging is the only way to
        // notice the anchors came back. The 1 s gate must NOT be consumed by
        // checks outside our slot (the old code reset its timer before the
        // slot test, so a miss cost another whole second and re-acquisition
        // could take many seconds). Evaluate the slot every tick; the probe
        // decision throttles, and tdmaSweepDue guarantees one sweep/cycle.
        bool probe_due = !lowPowerMode || (currentMillis - lastProbeMs >= 1000);
        TdmaTick tick = tdmaTick(currentMillis);
        if (tdmaSweepDue(probe_due, tick.in_cycle, TAG_ID, tick.cycle, &last_swept_cycle)) {
            if (lowPowerMode) lastProbeMs = currentMillis;
                
            // Reset local status. Distancia/RSSI/FP/NLOS a centinela: antes
            // un ancla saltada (backoff, fin de slot) publicaba el valor
            // filtrado viejo con resp=false; quien no mire resp leia una
            // distancia fantasma como si fuera de este ciclo.
            for(int k=0; k<NUM_ANCHORS; k++) {
                local_anchor_responded[k] = false;
                local_anchor_distance[k] = 0;
                local_pot_sig[k] = -120.0f;
                local_anchor_fp[k] = -120.0f;
                local_anchor_nlos[k] = false;
                local_anchor_quality[k] = 0;
            }
            bool any_report_received = false;  // contacto radio aunque la distancia sea basura
#ifdef UWB_DIAG_RAW
            for(int k=0; k<NUM_ANCHORS; k++) local_diag_ok[k] = false;
#endif

            // Ranging Loop (orden rotado por ciclo: ver tdmaAnchorOrderIndex)
#if UWB_HANDOVER_PROBE
            int candidate = -1;
#endif
            for (int pos_i = 0; pos_i < sweep_limit; pos_i++) {
                int ii = tdmaAnchorOrderIndex(pos_i, tick.cycle, NUM_ANCHORS);
#if UWB_HANDOVER_PROBE
                const bool extra = pos_i == NUM_ANCHORS;
                unsigned long saved_since = 0, saved_backoff = 0;
                if (extra) {
                    // A recent fix disappeared but at least one link survived:
                    // a previously hidden anchor may now be in view. Never
                    // displace normal polls or repeat an anchor in this sweep.
                    if (candidate < 0 || !last_wlsq_time || lowPowerMode ||
                        millis() - last_wlsq_time >= RETRY_INTERVAL) break;
                    int seen = 0;
                    for (bool ok : local_anchor_responded) seen += ok;
                    if (!seen || seen >= 4) break;
                    // Reserve both waits, one foreign-frame grace and guard.
                    // Does not bound SPI or radio recovery time.
                    if (!tdmaCanStartExchange(tdmaTimeInCycle(millis()), TAG_ID,
                                              3 * RESPONSE_TIMEOUT + 1)) break;
                    ii = candidate;
                    saved_since = anchor_inactive_ts[ii];
                    saved_backoff = anchor_backoff_ms[ii];
                    handover_last_probe[ii] = millis();
                }
#endif
                if (pos_i < NUM_ANCHORS && !anchor_is_active[ii]) {
                    const unsigned long now = millis();
                    const unsigned long age = now - anchor_inactive_ts[ii];
                    if (age < anchor_backoff_ms[ii]) {
#if UWB_HANDOVER_PROBE
                        if (candidate < 0 && age >= RETRY_BASE_MS &&
                            now - handover_last_probe[ii] >= RETRY_BASE_MS)
                            candidate = ii;
#endif
                        local_anchor_distance[ii] = 0;
                        local_pot_sig[ii] = -120.0f;
                        continue;
                    }
                }

                // A slow anchor (or its recovery) may have eaten the rest
                // of our slot: do not START an exchange that cannot fit
                // (poll + 3 ms timeout) before the next tag's slot. The
                // remaining anchors are simply not ranged this cycle
                // (published as resp=false with sentinel values).
                // Phase alone can look valid again after a long recovery or
                // the switch from uptime to SNTP. Never carry the old sweep
                // (and its partial ranges) into a different cycle.
                const TdmaTick exchange_tick = tdmaTick(millis());
                if (exchange_tick.cycle != tick.cycle ||
                    !tdmaCanStartExchange(exchange_tick.in_cycle, TAG_ID, RESPONSE_TIMEOUT + 1)) {
                    break;
                }

                DW3000.setSenderID(TAG_ID); // restate: identity must not drift
                DW3000.setDestinationID(ID_PONG[ii]);
                fin_de_com = 0;
                curr_stage = 0;
                waitingForResponse = false;
                foreign_grace_used = false;

                while (fin_de_com == 0) {
                    // Timeout Logic
                    if (waitingForResponse && ((millis() - timeoutStart) >= RESPONSE_TIMEOUT)) {
                        registerAnchorFailure(ii);
                        consecutive_timeouts++;
                        // Light recovery first: clear status + re-arm RX is
                        // enough after a lost frame. The old full
                        // softReset+init costs 300+ ms (softReset has a
                        // 100 ms delay, init() 200 ms + IDLE waits) - ten
                        // TDMA slots lost per single timeout. Escalate to
                        // the full re-init only when a whole sweep fails,
                        // which points to a wedged radio, not a lost frame.
                        if (consecutive_timeouts >= NUM_ANCHORS) {
                            consecutive_timeouts = 0;
                            esp_task_wdt_reset();  // ver txFailRecover: init largo acotado
                            DW3000.softReset(); delay(1);
                            if (!DW3000.init()) Serial.println("[UWB] re-init tras timeouts: IDLE no alcanzado");
                            esp_task_wdt_reset();
                            DW3000.configureAsTX(); DW3000.clearSystemStatus();
                        } else {
                            DW3000.clearSystemStatus(); DW3000.standardRX();
                        }
                        local_anchor_distance[ii] = 0; local_pot_sig[ii] = -120.0f;
                        fin_de_com = 1; break;
                    }

                    // State Machine
                    switch (curr_stage) {
                        case 0: // Poll
                            // Limpiar SYS_STATUS antes de TX: ds_sendFrame
                            // espera TXFRS sin limpiarlo; un bit viejo (p.
                            // ej. tras descartar por deltaTs40, que no
                            // limpiaba) lo daba por enviado al instante y
                            // readTXTimestamp leia el TX anterior.
                            DW3000.clearSystemStatus();
                            if (!DW3000.ds_sendFrame(1)) {
                                // POLL never left the chip: the old code read a
                                // stale TX timestamp and burned a whole
                                // RESPONSE_TIMEOUT waiting for an answer to a
                                // frame nobody received. Recover immediately.
                                txFailRecover(ii);
                                fin_de_com = 1;
                                break;
                            }
                            consecutive_tx_fails = 0;
                            tx = DW3000.readTXTimestamp();
                            curr_stage = 1; timeoutStart = millis(); waitingForResponse = true;
                            break;
                        case 1: // Wait for Response
                            if ((rx_status = DW3000.receivedFrameSucc())) {
                                DW3000.clearSystemStatus();
                                bool expected = isExpectedRangingFrame(rx_status, 2, ID_PONG[ii], TAG_ID);
                                RxWaitAction act = rxWaitAction(expected, foreign_grace_used);
                                if (act == RX_WAIT_ACCEPT) {
                                    // Capture RX_TIME at detection: the next
                                    // frame heard overwrites it, and stage 2
                                    // runs a loop iteration later.
                                    rx = DW3000.readRXTimestamp();
                                    curr_stage = 2; waitingForResponse = false;
                                } else {
                                    // Trama ajena o error RX: el DW3000 ha
                                    // salido de RX (sin RXAUTR). Rearmar o la
                                    // RESP real, que puede venir justo detras,
                                    // se pierde con la radio apagada. Una
                                    // sola extension de gracia por intercambio.
                                    DW3000.standardRX();
                                    if (act == RX_WAIT_REARM_GRACE) {
                                        foreign_grace_used = true; timeoutStart = millis();
                                    }
                                }
                            }
                            break;
                        case 2: // Send Final
                            // rx captured in stage 1 at detection.
                            DW3000.clearSystemStatus();  // idem poll: TXFRS fresco
                            if (!DW3000.ds_sendFrame(3)) {
                                // FINAL never left the chip: the anchor times
                                // out on its side; drop the exchange now with
                                // the same recovery as a failed POLL.
                                txFailRecover(ii);
                                fin_de_com = 1;
                                break;
                            }
                            consecutive_tx_fails = 0;
                            {
                                long long tx_prev = tx;
                                tx = DW3000.readTXTimestamp();
                                if (!deltaTs40(rx, tx_prev, &t_roundA) || !deltaTs40(tx, rx, &t_replyA)) {
                                    // 40-bit wrap or absurd delay: drop the
                                    // exchange instead of feeding the
                                    // ranging math garbage.
                                    waitingForResponse = false;
                                    fin_de_com = 1;
                                    break;
                                }
                            }
                            curr_stage = 3; timeoutStart = millis(); waitingForResponse = true;
                            break;
                        case 3: // Wait for Report
                            if ((rx_status = DW3000.receivedFrameSucc())) {
                                DW3000.clearSystemStatus();
                                bool expected = isExpectedReportFrame(rx_status, ID_PONG[ii]);
                                RxWaitAction act = rxWaitAction(expected, foreign_grace_used);
                                if (act == RX_WAIT_ACCEPT) {
                                    // Capture the whole report NOW: RX buffer
                                    // and CIA diagnostics belong to the last
                                    // frame heard, so a foreign frame landing
                                    // before stage 4 would silently swap the
                                    // deltas/RSSI/FP paired with this exchange.
                                    clock_offset = DW3000.getRawClockOffset();
                                    report_t_roundB = DW3000.read(0x12, 0x04);
                                    report_t_replyB = DW3000.read(0x12, 0x08);
                                    report_rssi = DW3000.getSignalStrength();
                                    report_fp = DW3000.getFirstPathSignalStrength();
#ifdef UWB_DIAG_RAW
                                    DW3000.readRawDiag(&report_diag);
#endif
                                    curr_stage = 4; waitingForResponse = false;
                                } else {
                                    DW3000.standardRX();  // rearmar: ver etapa 1
                                    if (act == RX_WAIT_REARM_GRACE) {
                                        foreign_grace_used = true; timeoutStart = millis();
                                    }
                                }
                                // Report identity (anchor + this tag) is
                                // checked in isExpectedReportFrame.
                            }
                            break;
                        case 4: // Calculate
                            // Report recibido: la radio vive aunque la
                            // distancia salga implausible; no debe sumar a
                            // la racha que dispara el re-init completo.
                            any_report_received = true;
                            consecutive_timeouts = 0;
                            // Wire deltas outside the live-exchange bound
                            // are stale/spoofed: distance -1 routes them
                            // into the garbage path below, never the solver.
                            float distance_meters = -1.0f;
                            if (wireDeltasPlausible(report_t_roundB, report_t_replyB)) {
                                ranging_time = DW3000.ds_processRTInfo(t_roundA, t_replyA, report_t_roundB, report_t_replyB, clock_offset);
                                distance_meters = DW3000.convertToCM(ranging_time) / 100.0;
                            }
                            local_pot_sig[ii] = report_rssi;
#ifdef UWB_DIAG_RAW
                            local_raw_m[ii] = distance_meters; local_diag[ii] = report_diag; local_diag_ok[ii] = true;
#endif

                            if (isPlausibleDistance(distance_meters)) {
                                local_anchor_responded[ii] = true;
                                anchor_is_active[ii] = true; anchor_fail_count[ii] = 0; anchor_backoff_ms[ii] = 0;
                                consecutive_timeouts = 0;

                                // NLOS quality for the solver + telemetry
                                float fp_dbm = report_fp; // captured with the report in stage 3
                                local_anchor_fp[ii] = fp_dbm;
                                local_anchor_nlos[ii] = isLikelyNLOS(local_pot_sig[ii], fp_dbm);
                                local_anchor_quality[ii] = rangingQuality(local_pot_sig[ii], fp_dbm);

                                // 1. Apply Median Filter (Remove Glitches)
                                float median_dist = calculateMedian(distance_meters, ii);

                                // 2. Apply Kalman Filter (Smooth Noise)
                                local_anchor_distance[ii] = kalmanFilterDistance(median_dist, ii);
                            } else {
                                // Garbage ranging: exclude it from the fix
                                // (before it stayed 'responded' with d=0,
                                // the maximum solver weight) and count it
                                // as a failed exchange for skip logic.
                                local_anchor_responded[ii] = false;
                                local_anchor_distance[ii] = 0;
                                registerAnchorFailure(ii);
                            }
                            fin_de_com = 1;
                            break;
                    }
                }
#if UWB_HANDOVER_PROBE
                if (extra && !local_anchor_responded[ii]) {
                    // A failed opportunistic probe must never defer the
                    // regular retry. The separate cooldown still applies.
                    anchor_inactive_ts[ii] = saved_since;
                    anchor_backoff_ms[ii] = saved_backoff;
                }
#endif
            } // End Anchor Loop
            int responding_anchors = 0;
            int responded_idx[NUM_ANCHORS];
            for(int k=0; k<NUM_ANCHORS; k++) {
                if(local_anchor_responded[k]) responded_idx[responding_anchors++] = k;
            }

            bool fix_ok = false;
            bool z_clamped = false;
            if (responding_anchors >= 4) {
                float x, y, z;
                // 1 damped Gauss-Newton iteration on the true range cost
                // (measured best trade-off: 2 undamped iterations win more
                // in motion but cost static z variance). GN failure => the
                // fix is SKIPPED, we no longer keep the WLSQ point: a WLSQ
                // point that GN cannot refine is itself suspect (fuzz T8:
                // WLSQ (29,19,-32) kept on GN divergence, compressed by
                // the soft limits to x=15.4 m and integrated into the
                // Kalman; the |theta|>50 guard cannot see it, it passes at
                // <50). [medido: fuzz T8 host 10 fixes fuera de cota -> 0]
                if (calculateWLSQPosition(responded_idx, responding_anchors, &x, &y, &z, local_anchor_distance, local_pot_sig, local_anchor_quality)
                    && refineGaussNewton(responded_idx, responding_anchors, &x, &y, &z, local_anchor_distance, local_pot_sig, local_anchor_quality, 1)) {
                    // Smooth Limits (derivados de anchorsPos; con la sala
                    // actual identicos a los valores cableados originales)
                    applySoftLimits(x, y, z);

                    // Floor fix r4: una z fuera de [0, 2.5] nunca es fisica en
                    // la sala (geometria z degradada). Antes se forzaba z=1.0
                    // DESPUES de integrarla: la basura entraba al Kalman y la
                    // publicacion saltaba a 1.0 m, ocultando una caida real el
                    // 55% de los ciclos con picos [medido host test_floorfix].
                    // Ahora la z OOB no se integra: se mantiene la anterior y
                    // se marca z_clamped. RMSE tumbado 0.42 -> 0.17 m, caida
                    // visible 45% -> 66% de los ciclos, 0 falsas caidas de pie.
                    float p_z_before = kalman_p_z;
                    float z_input = selectKalmanZInput(z, z_clamped); // z retenida, no medida
                    kalmanFilterPosition3D(x, y, z_input);
                    if (z_clamped) floorFixRestorePz(p_z_before); // sigma_z no finje precision

                    last_wlsq_time = millis();
                    fix_ok = true;
                    last_valid_position_3d[0] = kalman_x;
                    last_valid_position_3d[1] = kalman_y;
                    last_valid_position_3d[2] = kalman_z;
                }
            }
            if (!fix_ok) {
                // Posicion retenida, no medida: sigma crece (con tope) en
                // vez de fingir la precision del ultimo fix para siempre.
                kalmanGrowPNoFix();
                if (responding_anchors < 4 && millis() - last_wlsq_time < 2000) {
                    kalman_x = last_valid_position_3d[0];
                    kalman_y = last_valid_position_3d[1];
                    kalman_z = last_valid_position_3d[2];
                }
            }

            if (responding_anchors > 0 || any_report_received) {
                lastActivityTime = currentMillis;
                if (lowPowerShouldExit(true) && lowPowerMode) {
                    lowPowerMode = false;
                }
            }

            // Send Data to Queue
            TagDataPacket packet;
            packet.x = kalman_x;
            packet.y = kalman_y;
            packet.z = kalman_z;
            packet.timestamp = millis();
            // x/y/z may be the last known position, not a new measurement:
            // consumers must check fix_valid / fix_age_ms.
            packet.fix_valid = fix_ok;
            packet.z_clamped = z_clamped;
            packet.seq = ++tx_seq;
            {
                struct timeval tv;
                gettimeofday(&tv, nullptr);
                // Treat anything before 2023-11 as "not synced" (epoch default is 1970).
                bool synced = tv.tv_sec > 1700000000L;
                packet.utc_s = synced ? (uint32_t)tv.tv_sec : 0;
                packet.utc_ms = synced ? (uint16_t)(tv.tv_usec / 1000) : 0;
            }
            packet.sigma[0] = sqrtf(kalman_p_x);
            packet.sigma[1] = sqrtf(kalman_p_y);
            packet.sigma[2] = sqrtf(kalman_p_z);
            packet.fix_age_ms = (last_wlsq_time == 0) ? 0xFFFFFFFFUL : (millis() - last_wlsq_time);
            for(int i=0; i<NUM_ANCHORS; i++) {
                packet.anchor_dist[i] = local_anchor_distance[i];
                packet.anchor_rssi[i] = local_pot_sig[i];
                packet.anchor_fp[i] = local_anchor_fp[i];
                packet.anchor_resp[i] = local_anchor_responded[i];
                packet.anchor_nlos[i] = local_anchor_nlos[i];
#ifdef UWB_DIAG_RAW
                packet.anchor_raw_m[i] = local_raw_m[i]; packet.anchor_diag[i] = local_diag[i]; packet.anchor_diag_ok[i] = local_diag_ok[i];
#endif
            }

            // Overwrite if full (we want latest data)
            xQueueOverwrite(uwbQueue, &packet);
        }
        // En low power despertar cada 1 ms para sondear 1 vez/s es gasto
        // puro; 10 ms sigue cayendo dentro de la ventana de slot (33 ms).
        vTaskDelay(pdMS_TO_TICKS(lowPowerMode ? 10 : 1));
    }
}

// Subidas de config en curso (handlers HTTP): el cuerpo se ensambla en heap
// ANTES de autenticar; sin tope, N POST lentos sin autenticar retenian N
// buffers de 1 KB y N conexiones. Maximo 2 simultaneas.
static int anchorCfgUploadsInFlight = 0;
static bool anchorCfgUploadAcquire() {
    portENTER_CRITICAL(&anchorCfgMux);
    bool ok = anchorCfgUploadsInFlight < 2;
    if (ok) anchorCfgUploadsInFlight++;
    portEXIT_CRITICAL(&anchorCfgMux);
    return ok;
}
static void anchorCfgUploadRelease() {
    portENTER_CRITICAL(&anchorCfgMux);
    if (anchorCfgUploadsInFlight > 0) anchorCfgUploadsInFlight--;
    portEXIT_CRITICAL(&anchorCfgMux);
}

// CORE 0: Communications Task
void TaskComms(void *pvParameters) {
    Serial.println("[Core 0] Comms Task Started");

    // WiFi Setup
    if (USE_AP_MODE) {
        WiFi.mode(WIFI_AP);
        WiFi.softAP(AP_SSID, AP_PASS);
    } else {
        WiFi.mode(WIFI_STA);
#if TAG_WIFI_POWER_SAVE
        esp_wifi_set_ps(WIFI_PS_MAX_MODEM); // DTIM sleep entre beacons (opt-in)
#else
        esp_wifi_set_ps(WIFI_PS_NONE);
#endif
        WiFi.begin(STA_SSID, STA_PASS);
        // Espera inicial acotada: si el router esta caido al arrancar, este
        // while infinito dejaba el tag mudo para siempre (MQTT solo reintenta
        // sobre un WiFi vivo). El lazo de salud del bucle reintenta la
        // asociacion, aqui y tras cualquier caida posterior.
        {
            unsigned long wifi_t0 = millis();
            while (WiFi.status() != WL_CONNECTED && millis() - wifi_t0 < 10000) {
                vTaskDelay(pdMS_TO_TICKS(500));
                Serial.print(".");
            }
        }
        if (WiFi.status() == WL_CONNECTED) {
            Serial.println("\nWiFi Connected");
            WiFi.setTxPower(WIFI_POWER_19_5dBm);
        }
    }
    // Wall-clock time: SNTP against the broker host (local network may have no
    // internet) with a public pool as fallback. Until synced, utc_s stays 0.
    configTime(0, 0, mqtt_server, "pool.ntp.org");

#if ENABLE_OTA
    ArduinoOTA.setPassword(OTA_PASS);
    ArduinoOTA.begin();
    Serial.println("[OTA] Enabled (password-protected)");
#endif

    // WebServer Setup
    server.on("/", HTTP_GET, [](AsyncWebServerRequest *req){ req->send_P(200, "text/html", INDEX_HTML); });
    server.on("/data", HTTP_GET, [](AsyncWebServerRequest *req){
        static char http_buf[1792]; // handlers run on the AsyncTCP task; ws has its own buffer
        size_t n = getDataJson(http_buf, sizeof http_buf);
        req->send(200, "application/json", (const uint8_t*)http_buf, n);
    });
    server.on("/config", HTTP_GET, [](AsyncWebServerRequest *req){
        char snap[512];
        anchorCfgJsonSnapshot(snap, sizeof(snap));
        req->send(200, "application/json", snap);
    });
    // GET /config/install/challenge: nonce de un solo uso (TTL 60 s) que la
    // app firma con la clave de instalacion UNICA del tag.
    server.on("/config/install/challenge", HTTP_GET, [](AsyncWebServerRequest *req){
        char nonce[33];
        anchorCfgNonceIssue(millis(), nonce);  // copia propia: nunca la de otro GET
        char body[96];
        snprintf(body, sizeof(body), "{\"nonce\":\"%s\",\"ttl_s\":60}", nonce);
        req->send(200, "application/json", body);
    });
    // POST /config/install {"enable":bool,"nonce":"...","hmac":"..."}.
    // CONTRATO con la app (Familia): la firma es HMAC-SHA256 de la clave
    // unica del tag sobre "<accion>:" nonce ":", donde <accion> nombra la
    // accion concreta: "install_arm" para armar (enable:true) e
    // "install_disarm" para desarmar (enable:false). Una firma de armar NO
    // autoriza desarmar (v6). Sin clave provisionada el modo NUNCA arma.
    // Armar y desarmar exigen autorizacion (v5): un POST sin autenticar no
    // puede desarmar una operacion legitima, y una firma invalida no consume
    // el challenge (v6). Desarmar no muta calibracion.
    server.on("/config/install", HTTP_POST,
        [](AsyncWebServerRequest *req){
            req->send(400, "application/json", "{\"error\":\"body required\"}");
        },
        NULL,
        [](AsyncWebServerRequest *req, uint8_t *data, size_t len, size_t index, size_t total){
            // Ensamblar por peticion igual que /config/anchors: exigir
            // len==total rechazaba cualquier POST fragmentado en varios
            // chunks TCP (y respondia 400 una vez por chunk).
            if (index == 0) {
                if (!anchorCfgUploadAcquire()) {
                    req->send(503, "application/json", "{\"error\":\"busy\"}");
                    return;
                }
                auto* up = new (std::nothrow) AnchorCfgUpload();
                if (!up || !anchorCfgUploadBegin(*up, total)) {
                    delete up;
                    anchorCfgUploadRelease();
                    req->send(413, "application/json", "{\"error\":\"too large\"}");
                    return;
                }
                req->_tempObject = up;
                // Si el cliente aborta a mitad de cuerpo, liberar buffer y
                // cupo: sin esto, dos abortos bloqueaban la config para
                // siempre (y el buffer se fugaba, como en el codigo previo).
                req->onDisconnect([req]() {
                    auto* u = (AnchorCfgUpload*)req->_tempObject;
                    if (u) { delete u; req->_tempObject = nullptr; anchorCfgUploadRelease(); }
                });
            }
            auto* up = (AnchorCfgUpload*)req->_tempObject;
            if (!up) { req->send(400, "application/json", "{\"error\":\"bad upload state\"}"); return; }
            if (!anchorCfgUploadAppend(*up, data, len, index)) {
                delete up;
                req->_tempObject = nullptr;
                anchorCfgUploadRelease();
                req->send(413, "application/json", "{\"error\":\"too large\"}");
                return;
            }
            if (index + len < total) return;
            AnchorCfgUpload done = *up;
            delete up;
            req->_tempObject = nullptr;
            anchorCfgUploadRelease();
            StaticJsonDocument<256> doc;
            if (deserializeJson(doc, done.buf, done.total)) {
                req->send(400, "application/json", "{\"error\":\"bad json\"}");
                return;
            }
            // ARMAR y DESARMAR exigen autorizacion, y la firma cubre la
            // accion concreta (auditoria v6): purpose distinto para cada una.
            bool enable = doc["enable"] | false;
            const char* nonce = doc["nonce"] | "";
            const char* hmac = doc["hmac"] | "";
            if (!anchorCfgAuthorize(enable ? "install_arm" : "install_disarm",
                                    nonce, hmac, nullptr, 0, millis())) {
                req->send(403, "application/json", "{\"error\":\"install authorization failed\"}");
                return;
            }
            if (!enable) {
                anchorCfgInstallDisarm();
                req->send(200, "application/json", "{\"install_mode\":\"disarmed\"}");
                return;
            }
            anchorCfgInstallArm(millis());
            req->send(200, "application/json", "{\"install_mode\":\"armed\",\"ttl_s\":600}");
        });
    // POST /config/anchors {"version":N,"source":"app","anchors":[[x,y,z] x NUM_ANCHORS]}
    // Config de anclas de la casa SIN reflashear. Flujo fail-closed:
    //   1. exige el modo instalacion armado (403 sin el);
    //   2. cuerpo ensamblado en un buffer POR PETICION (nada compartido);
    //   3. valida coordenadas (anchorConfigValid), 4xx ante entrada invalida;
    //   4. persiste en NVS (staging STAGED -> flip del indice -> activacion
    //      ACTIVATED) y VERIFICA cada paso por relectura: staging fallido =
    //      500 y la config previa queda intacta; indice o activacion no
    //      confirmados = 500 y el estado al reiniciar es DESCONOCIDO (nunca
    //      se promete que se conserva la anterior); un candidato STAGED
    //      nunca arranca;
    //   5. NO muta anchorsPos: la deja pendiente y TaskUWB la publica en el
    //      limite de su ciclo reiniciando el estado dependiente del marco
    //      (202 = aceptada, aplicada en el siguiente ciclo del solver).
    server.on("/config/anchors", HTTP_POST,
        [](AsyncWebServerRequest *req){
            req->send(400, "application/json", "{\"error\":\"body required\"}");
        },
        NULL,
        [](AsyncWebServerRequest *req, uint8_t *data, size_t len, size_t index, size_t total){
            if (index == 0) {
                if (!anchorCfgUploadAcquire()) {
                    req->send(503, "application/json", "{\"error\":\"busy\"}");
                    return;
                }
                auto* up = new (std::nothrow) AnchorCfgUpload();
                if (!up || !anchorCfgUploadBegin(*up, total)) {
                    delete up;
                    anchorCfgUploadRelease();
                    req->send(413, "application/json", "{\"error\":\"too large\"}");
                    return;
                }
                req->_tempObject = up;
                // Si el cliente aborta a mitad de cuerpo, liberar buffer y
                // cupo: sin esto, dos abortos bloqueaban la config para
                // siempre (y el buffer se fugaba, como en el codigo previo).
                req->onDisconnect([req]() {
                    auto* u = (AnchorCfgUpload*)req->_tempObject;
                    if (u) { delete u; req->_tempObject = nullptr; anchorCfgUploadRelease(); }
                });
            }
            auto* up = (AnchorCfgUpload*)req->_tempObject;
            if (!up) { req->send(400, "application/json", "{\"error\":\"bad upload state\"}"); return; }
            if (!anchorCfgUploadAppend(*up, data, len, index)) {
                delete up;
                req->_tempObject = nullptr;
                anchorCfgUploadRelease();
                req->send(413, "application/json", "{\"error\":\"too large\"}");
                return;
            }
            if (index + len < total) return;
            AnchorCfgUpload done = *up;
            delete up;
            req->_tempObject = nullptr;
            anchorCfgUploadRelease();
            if (!anchorCfgInstallActive(millis())) {
                req->send(403, "application/json",
                          "{\"error\":\"install mode required: POST /config/install {\\\"enable\\\":true}\"}");
                return;
            }
            // Autorizacion de ESTA escritura: HMAC de la clave unica del tag
            // sobre "anchors:" nonce ":" cuerpo exacto (cabeceras firmadas).
            const char* nonce = req->hasHeader("X-Cfg-Nonce") ? req->getHeader("X-Cfg-Nonce")->value().c_str() : "";
            const char* hmac = req->hasHeader("X-Cfg-Hmac") ? req->getHeader("X-Cfg-Hmac")->value().c_str() : "";
            if (!anchorCfgAuthorize("anchors", nonce, hmac, (const uint8_t*)done.buf, done.total, millis())) {
                req->send(403, "application/json", "{\"error\":\"write authorization failed\"}");
                return;
            }
            StaticJsonDocument<1024> doc;
            if (deserializeJson(doc, done.buf)) {
                req->send(400, "application/json", "{\"error\":\"bad json\"}");
                return;
            }
            JsonArray arr = doc["anchors"].as<JsonArray>();
            uint32_t version = doc["version"] | 0U;
            if (arr.isNull() || arr.size() != NUM_ANCHORS || version == 0) {
                req->send(400, "application/json", "{\"error\":\"need version>=1 and anchors[NUM_ANCHORS][3]\"}");
                return;
            }
            // Version estrictamente creciente (ver anchorCfgVersionAcceptable).
            // static: solo lo toca esta tarea (AsyncTCP); arranca de la
            // version cargada de NVS en setup().
            static uint32_t lastAcceptedCfgVersion = anchorCfgVersion;
            if (!anchorCfgVersionAcceptable(version, lastAcceptedCfgVersion)) {
                req->send(409, "application/json", "{\"error\":\"stale config version\"}");
                return;
            }
            float pos[NUM_ANCHORS][3];
            for (int i = 0; i < NUM_ANCHORS; i++) {
                for (int k = 0; k < 3; k++) pos[i][k] = arr[i][k] | NAN;
            }
            if (!anchorConfigValid(pos, NUM_ANCHORS)) {
                req->send(400, "application/json", "{\"error\":\"invalid coordinates\"}");
                return;
            }
            char source[24];
            strncpy(source, doc["source"] | "app", sizeof(source) - 1);
            source[sizeof(source) - 1] = '\0';
            anchorCfgSanitizeSource(source, sizeof(source));
            int sr = saveAnchorConfig(pos, version, source);
            if (sr == ANCHOR_CFG_SAVE_SLOT_FAIL) {
                // El indice NO se toco: la config previa sigue confirmada.
                req->send(500, "application/json", "{\"error\":\"nvs slot write not verified; previous config confirmed kept\"}");
                return;
            }
            if (sr == ANCHOR_CFG_SAVE_ACT_FAIL) {
                // La ACTIVACION no se pudo CONFIRMAR: si el corte fue en la
                // escritura el registro queda STAGED (se ignora al arrancar),
                // pero si la escritura llego y lo que fallo fue la relectura,
                // el arranque cargara la NUEVA version. No se puede saber
                // cual de las dos paso: el estado al reiniciar es
                // DESCONOCIDO y no se promete que se conserva la anterior
                // (auditoria v6). Runtime intacto.
                req->send(500, "application/json", "{\"error\":\"activation not confirmed; boot state unknown, runtime not updated\"}");
                return;
            }
            if (sr != ANCHOR_CFG_SAVE_OK) {
                // El flip del indice no se pudo confirmar: NO prometemos
                // rollback. Runtime intacto; al arrancar, el candidato
                // STAGED se ignora y carga el ultimo slot ACTIVATED.
                req->send(500, "application/json", "{\"error\":\"nvs index flip unconfirmed; boot config unknown, runtime not updated\"}");
                return;
            }
            lastAcceptedCfgVersion = version;  // solo tras guardar OK
            anchorCfgMailboxPut(pos, version, source);  // entrega atomica a TaskUWB
            anchorCfgInstallDisarm(); // un solo uso por armado
            req->send(202, "application/json", "{\"status\":\"queued; applied at next solver cycle\"}");
        });
    ws.onEvent([](AsyncWebSocket *s, AsyncWebSocketClient *c, AwsEventType t, void*, uint8_t*, size_t){});
    server.addHandler(&ws);
    server.begin();

    // MQTT Setup
#if MQTT_USE_TLS
    if (strlen(MQTT_CA_CERT) > 0) {
        espClient.setCACert(MQTT_CA_CERT);
        Serial.println("[MQTT] TLS enabled with configured CA");
    } else {
        Serial.println("[MQTT] TLS enabled but MQTT_CA_CERT is empty: refusing to connect (no setInsecure)");
    }
#endif
    client.setServer(mqtt_server, mqtt_port);
    // Sin esto, connect()/publish() contra un broker inalcanzable bloquean
    // TaskComms hasta el timeout de socket por defecto (15 s): WS, salud
    // WiFi y OTA quedaban parados ese tiempo en cada reintento.
    client.setSocketTimeout(3);
    snprintf(status_topic, sizeof(status_topic), "uwb/tag/%d/status", TAG_ID);
#ifdef UWB_DIAG_RAW
    snprintf(diag_topic, sizeof(diag_topic), "uwb/tag/%d/diag", TAG_ID);
#endif

    TagDataPacket packet;
    unsigned long lastMqttReconnect = 0;
    unsigned long lastWsSend = 0;

    // Watchdog tambien para comms: si MQTT/WiFi se cuelga, reboot en vez de
    // tag mudo con el UWB vivo. Suscribirse AQUI (tras la espera WiFi de
    // arranque) y alimentar cada vuelta; los bloqueos conocidos (connect
    // con socket timeout 3 s) quedan por debajo del TWDT de 5 s.
    esp_task_wdt_add(nullptr);
    unsigned long lastStackLog = millis();

    for(;;) {
        esp_task_wdt_reset();
        if (millis() - lastStackLog > 60000) {
            lastStackLog = millis();
            Serial.printf("[STACK] comms libre>=%u B, uwb libre>=%u B\n",
                          (unsigned)uxTaskGetStackHighWaterMark(nullptr),
                          uwbTaskHandle ? (unsigned)uxTaskGetStackHighWaterMark(uwbTaskHandle) : 0u);
        }
        // 1. Receive Data from Queue
        if (xQueueReceive(uwbQueue, &packet, pdMS_TO_TICKS(10)) == pdTRUE) {
            // Update Globals (Protected)
            if (xSemaphoreTake(dataMutex, pdMS_TO_TICKS(10)) == pdTRUE) {
                global_tagPositionX = packet.x;
                global_tagPositionY = packet.y;
                global_tagPositionZ = packet.z;
                global_fix_valid = packet.fix_valid;
                global_seq = packet.seq;
                for (int k = 0; k < 3; k++) global_sigma[k] = packet.sigma[k];
                global_fix_age_ms = packet.fix_age_ms;
                global_z_clamped = packet.z_clamped;
                for(int i=0; i<NUM_ANCHORS; i++) {
                    global_anchor_distance[i] = packet.anchor_dist[i];
                    global_anchor_resp[i] = packet.anchor_resp[i];
                    global_pot_sig[i] = packet.anchor_rssi[i];
                    global_anchor_nlos[i] = packet.anchor_nlos[i];
                    global_anchor_fp[i] = packet.anchor_fp[i];
                }
                xSemaphoreGive(dataMutex);
            }

            // MQTT Publish
            if (client.connected()) {
                // Capacity follows ArduinoJson slot size (host 64-bit vs ESP32 32-bit).
                // 17 top-level fields, 3 sigma values, xyz, 4 maps of 6 dynamic keys.
                StaticJsonDocument<JSON_OBJECT_SIZE(17) + JSON_ARRAY_SIZE(3) + JSON_OBJECT_SIZE(3) + 4 * JSON_OBJECT_SIZE(NUM_ANCHORS) + 128> doc;
                doc["tag_id"] = TAG_ID;
                doc["timestamp_ms"] = packet.timestamp;  // uptime ms, not wall clock
                doc["seq"] = packet.seq;
                if (packet.utc_s) { doc["utc_s"] = packet.utc_s; doc["utc_ms"] = packet.utc_ms; }
                else { doc["utc_s"] = nullptr; }  // clock not synced yet
                doc["boot_id"] = boot_id;
                doc["units"] = "m";
                JsonArray sg = doc.createNestedArray("sigma_m");
                for (int k = 0; k < 3; k++) sg.add(packet.sigma[k]);
                doc["fix_valid"] = packet.fix_valid;
                if (packet.fix_age_ms == 0xFFFFFFFFUL) doc["fix_age_ms"] = nullptr; else doc["fix_age_ms"] = packet.fix_age_ms;
                // true => an out-of-band z was rejected this cycle (previous z retained); do not trust z this cycle
                doc["z_clamped"] = packet.z_clamped;

                JsonObject position = doc.createNestedObject("position");
                position["x"] = packet.x; position["y"] = packet.y; position["z"] = packet.z;

                JsonObject anchorDistances = doc.createNestedObject("anchor_distances");
                JsonObject anchorNlos = doc.createNestedObject("anchor_nlos");
                JsonObject anchorRssi = doc.createNestedObject("anchor_rssi");
                JsonObject anchorFp = doc.createNestedObject("anchor_fp");
                for (int i = 0; i < NUM_ANCHORS; i++) {
                    if (packet.anchor_resp[i]) {
                        anchorDistances[String(ID_PONG[i])] = packet.anchor_dist[i];
                        anchorNlos[String(ID_PONG[i])] = packet.anchor_nlos[i];
                        anchorRssi[String(ID_PONG[i])] = packet.anchor_rssi[i]; // dBm; RSSI-driven analisis (NLOS, salud de ancla)
                        anchorFp[String(ID_PONG[i])] = packet.anchor_fp[i]; // dBm primera via; margen total-fp alimenta la calibracion de NLOS_MARGIN_DB
                    }
                }

                char buffer[1536];
                if (doc.overflowed()) {  // never publish a doc with silently dropped fields
                    mqtt_json_overflow++;
                    Serial.printf("[MQTT] doc overflow, dropped seq=%lu (total %lu)\n", (unsigned long)packet.seq, (unsigned long)mqtt_json_overflow);
                } else {
                    if (measureJson(doc) >= sizeof(buffer)) {
                        mqtt_json_overflow++; // JSON text would truncate even if the pool fits
                    } else {
                        size_t n = serializeJson(doc, buffer, sizeof(buffer));
                        if (!client.publish(status_topic, buffer, n)) {
                            // Antes el fallo se ignoraba: paquetes perdidos
                            // sin rastro. Contar y loguear con moderacion.
                            static uint32_t mqtt_publish_fail = 0;
                            if (++mqtt_publish_fail == 1 || mqtt_publish_fail % 100 == 0) {
                                Serial.printf("[MQTT] publish fallo (total %lu)\n",
                                              (unsigned long)mqtt_publish_fail);
                            }
                        }
#ifdef UWB_DIAG_RAW
                        { char dbuf[768];
                          size_t dn = formatDiagJson(dbuf, sizeof dbuf, packet.seq, boot_id, packet.anchor_diag_ok, packet.anchor_raw_m, packet.anchor_diag, ID_PONG, NUM_ANCHORS);
                          if (dn) client.publish(diag_topic, dbuf, dn); else mqtt_diag_overflow++; }
#endif
                    }
                }
            }
        }

        // 1b. WiFi health: tras una caida nada reconectaba - el reintento MQTT
        // falla sobre un enlace muerto y el tag quedaba mudo hasta un ciclo de
        // alimentacion. Desconectar y re-asociar cada 10 s hasta volver.
        if (!USE_AP_MODE) {
            static unsigned long lastWifiCheck = 0;
            static bool wifiWasDown = false;
            if (millis() - lastWifiCheck > 10000) {
                lastWifiCheck = millis();
                if (WiFi.status() != WL_CONNECTED) {
                    Serial.println("[WiFi] caida; reasociando");
                    wifiWasDown = true;
                    WiFi.disconnect();
                    WiFi.begin(STA_SSID, STA_PASS);
                } else if (wifiWasDown) {
                    wifiWasDown = false;
                    WiFi.setTxPower(WIFI_POWER_19_5dBm);  // como al arrancar
                    Serial.println("[WiFi] reconectado");
                }
            }
        }

        // 2. Maintain MQTT Connection
        if (!client.connected()) {
            if (millis() - lastMqttReconnect > 5000) {
                lastMqttReconnect = millis();
                String clientId = "ESP32-Tag-" + String(TAG_ID) + "-" + WiFi.macAddress();
                bool tls_ready = true;
#if MQTT_USE_TLS
                tls_ready = strlen(MQTT_CA_CERT) > 0;  // fail closed without CA
#endif
                if (!tls_ready) {
                    static bool ca_warned = false;
                    if (!ca_warned) {
                        ca_warned = true;
                        Serial.println("[MQTT] no connect: TLS without CA");
                    }
                } else {
                    // User/password are optional and only applied when set;
                    // with the defaults this is byte-identical to connect(id).
                    bool connected = strlen(MQTT_USER) > 0
                        ? client.connect(clientId.c_str(), MQTT_USER, MQTT_PASS)
                        : client.connect(clientId.c_str());
                    if (connected) {
                        Serial.println("[MQTT] Connected");
                    }
                }
            }
        }
        client.loop();

#if ENABLE_OTA
        ArduinoOTA.handle();
#endif

        // 3. WebSocket Broadcast (event-driven: only on a NEW fix)
        // Before: 50 Hz polling sent the same cached JSON ~3x per fix (fixes
        // arrive at the ~15 Hz TDMA rate) and serialized it even with zero
        // clients. Now: no clients -> no work; new seq -> one send.
        // Measured in host sim (tests/host/webui): sends/s 50 -> ~15.2,
        // duplicate payloads 34.8/s -> 0, serializations 50/s -> 15.2/s.
        static uint32_t last_sent_seq = 0xFFFFFFFFUL;
        static unsigned long lastCleanup = 0;
        if (millis() - lastCleanup > 1000) { lastCleanup = millis(); ws.cleanupClients(); }
        if (ws.count() > 0 && global_seq != last_sent_seq && millis() - lastWsSend > 20) {
            lastWsSend = millis(); // throttle failed attempts too
            static char ws_buf[1792];
            size_t n = getDataJson(ws_buf, sizeof ws_buf, false);
            // Retry the latest snapshot if nobody could queue it. A partial
            // enqueue counts: rebroadcasting would duplicate it for fast clients.
            if (n && ws.textAll(ws_buf, n) != AsyncWebSocket::DISCARDED) {
                last_sent_seq = global_seq; // only TaskComms advances this
            }
        }

        vTaskDelay(1); // Yield
    }
}

void setup() {
  Serial.begin(115200);
  boot_id = esp_random();
  
  // Init Mutex & Queue (sin comprobar, un fallo de heap dejaba punteros
  // nulos que explotaban en la primera tarea; reboot con log es mejor)
  dataMutex = xSemaphoreCreateMutex();
  uwbQueue = xQueueCreate(1, sizeof(TagDataPacket)); // Size 1, overwrite mode
  if (!dataMutex || !uwbQueue) {
    Serial.println("[ERROR] sin heap para mutex/queue; reiniciando");
    delay(100);
    ESP.restart();
  }

  // Init DW3000
  SPI.begin();
  DW3000.begin();
  SPI.setFrequency(8000000);
  DW3000.hardReset(); delay(200);
  DW3000.softReset(); delay(200);

  // FORCE CHANNEL 5 CONFIGURATION (Override library defaults)
  DW3000.setChannel(CHANNEL_5);
  DW3000.setPreambleCode(9);

  // Antenna delay calibration (NOT SET - intentionally):
  // the library default TX delay is 0x3FCA and RX is left at 0. A delay
  // common to all units cancels in DS-TWR, so today's ranges are consistent
  // with the existing CSV dataset. Setting RX/TX delays changes EVERY
  // measured distance; only do it with a calibration run at known distances
  // (e.g. 1/2/3/5 m, solve per-unit delay) and then set BOTH:
  //   DW3000.setTXAntennaDelay(value); DW3000.setRXAntennaDelay(value);
  // The OTP 0x0B per-unit factory value is a candidate source (format
  // undocumented; see DW3000.cpp setRXAntennaDelay note).
  
  esp_task_wdt_reset();  // init acotado pero puede acercarse al TWDT si el chip no responde
  if (!DW3000.init()) {
    // Chip never reached IDLE (wiring/power/dead chip). The old library hung
    // here forever; now boot continues so WiFi/MQTT/HTTP stay up for
    // diagnosis and the TaskUWB watchdog keeps retrying the radio.
    Serial.println("[ERROR] DW3000 init: IDLE nunca alcanzado; siguiendo sin radio");
  }
  DW3000.setupGPIO();
  DW3000.configureAsTX();
  DW3000.clearSystemStatus();
  // Identidad en el aire (coordinada con anchor.ino, reflashear juntos;
  // mezcla de firmwares = sin ranging, fail-closed): poll/final llevan
  // sender=TAG_ID y el ancla devuelve ese eco en RESP (dest) y REPORT
  // (byte2), que es lo que validan isExpectedRangingFrame/ReportFrame.
  DW3000.setSenderID(TAG_ID);

  loadAnchorConfig();  // anchorsPos: default de fabrica + NVS si es valida
  // Clave UNICA del tag (1er arranque la genera). NUNCA se imprime en
  // operacion normal: solo en la ceremonia fisica de aprovisionamiento, con
  // el boton BOOT (GPIO0, activo a LOW) mantenido durante el arranque.
  anchorCfgLoadOrCreateInstallKey();
  pinMode(0, INPUT_PULLUP);
  if (digitalRead(0) == LOW) anchorCfgShowInstallKey();
  buildConfigJson();

  // Create Tasks (comprobar: si una no nace, el tag quedaba medio vivo en
  // silencio; reboot con log)
  // Core 1: UWB (High Priority)
  BaseType_t uwb_ok = xTaskCreatePinnedToCore(TaskUWB, "UWB_Task", 10000, NULL, 2, &uwbTaskHandle, 1);
  // Core 0: Comms (Standard Priority)
  BaseType_t comms_ok = xTaskCreatePinnedToCore(TaskComms, "Comms_Task", 10000, NULL, 1, &commsTaskHandle, 0);
  if (uwb_ok != pdPASS || comms_ok != pdPASS) {
    Serial.printf("[ERROR] xTaskCreate fallo (uwb=%ld comms=%ld); reiniciando\n",
                  (long)uwb_ok, (long)comms_ok);
    delay(100);
    ESP.restart();
  }
}

void loop() {
  // Empty - tasks handle everything
  vTaskDelete(NULL);
}