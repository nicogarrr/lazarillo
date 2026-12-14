// Host tests for the ranging/TDMA helpers extracted VERBATIM from uwb_tag.ino
// (run_tests.sh extracts the BEGIN/END HOST-TESTABLE blocks). Build: run_tests.sh
#include <cstdio>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <sys/time.h>
#include <thread>
#include <atomic>
#include "DW3000.h" // mock
#include <Preferences.h>  // mock NVS con inyeccion de cortes

// Doble host del simbolo del sketch, sobre la REFERENCIA compartida
// (hmac_ref.h, validada con RFC 4231 caso 1 mas abajo).
#include "hmac_ref.h"

// Doble host de la primitiva: la misma firma bool que el sketch (fail-closed
// ante error de la primitiva). mock_hmac_fail inyecta ese error (cfgv4).
static bool mock_hmac_fail = false;
bool anchorCfgHmacSha256(const uint8_t* key, size_t klen,
                         const uint8_t* data, size_t dlen, uint8_t out[32]) {
    if (mock_hmac_fail) return false;
    hmac_sha256_ref(key, klen, data, dlen, out);
    return true;
}

#include <vector>

#define TAG_ID 1
#define NUM_ANCHORS 6
// Sala actual (10.6 x 6.35 m): los limites derivados deben reproducir los
// valores cableados originales. Si la sala cambia, actualizar este fixture.
float anchorsPos[NUM_ANCHORS][3] = {
  {0.0,  0.0,  1.8},
  {0.0,  6.35, 0.8},
  {4.0,  6.35, 1.8},
  {10.6, 6.35, 0.8},
  {10.6, 0.0,  1.8},
  {5.5,  0.0,  0.8}
};
const float anchorsPosDefault[NUM_ANCHORS][3] = {
  {0.0,  0.0,  1.8},
  {0.0,  6.35, 0.8},
  {4.0,  6.35, 1.8},
  {10.6, 6.35, 0.8},
  {10.6, 0.0,  1.8},
  {5.5,  0.0,  0.8}
};
// Estado que el bloque extraido (config runtime v2) referencia; en el sketch
// es global. Version/origen activos los declara el propio bloque.
bool median_init[NUM_ANCHORS] = {false};
bool kalman_dist_init[NUM_ANCHORS] = {false};
float kalman_x = 0.0f, kalman_y = 0.0f;
bool anchor_is_active[NUM_ANCHORS] = {true};
int anchor_fail_count[NUM_ANCHORS] = {0};
unsigned long anchor_backoff_ms[NUM_ANCHORS] = {0};
unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};
unsigned long last_wlsq_time = 0;
float last_valid_position_3d[3] = {0.0f, 0.0f, 0.0f};
uint32_t anchorCfgVersion = 0;
char anchorCfgSource[24] = "default";
#define TDMA_NUM_TAGS 2
static_assert(TAG_ID >= 1 && TAG_ID <= TDMA_NUM_TAGS, "TAG_ID must be in 1..TDMA_NUM_TAGS");
const unsigned long TDMA_SLOT_DURATION_MS = 33;
const unsigned long TDMA_CYCLE_MS = TDMA_NUM_TAGS * TDMA_SLOT_DURATION_MS;

// Estado global que usan algunos helpers extraidos (en el sketch es global).
float kalman_z = 0.0f;
float kalman_p_x = 1.0f; // kalmanGrowPNoFix grows all three axes
float kalman_p_y = 1.0f;
float kalman_p_z = 1.0f;
// RxWaitAction vive en sketch_fwd.h (prototipos de arduino-builder);
// el bloque extraido lo usa y sin el header no compila en host.
#include "../../firmware/tag/uwb_tag/sketch_fwd.h"
#include "tag_helpers.inc"

static int failures = 0;
#define CHECK(cond, name) do { \
    if (cond) { printf("PASS  %s\n", name); } \
    else { printf("FAIL  %s  [%s:%d]\n", name, __FILE__, __LINE__); failures++; } \
} while (0)

int main() {
    // ---- Frame acceptance matrix (stage 1 waits the anchor's stage-2 response) ----
    // Coordinated identity: response sender=anchor 5, dest=TAG_ID (1 here).
    DW3000.current = {1, 1, 2, false, 5};
    CHECK(isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: anchor stage-2 response to this tag accepted");
    DW3000.current = {1, 2, 2, false, 5};   // response to the OTHER tag
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: other tag's response rejected");
    DW3000.current = {1, 5, 1, false, 1};   // another tag's POLL to the same anchor
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: other tag's poll rejected (old code accepted it)");
    DW3000.current = {1, 1, 4, false, 5};   // stale RT report
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: stale report rejected");
    DW3000.current = {1, 1, 2, false, 6};   // response from another anchor
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: other anchor rejected");
    DW3000.current = {1, 0, 2, false, 0};   // legacy anchor frame (sender 0, dest 0)
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: legacy identity rejected (fail closed)");
    DW3000.current = {1, 1, 2, true, 5};    // error frame
    CHECK(!isExpectedRangingFrame(1, 2, 5, TAG_ID), "resp: error frame rejected");
    DW3000.current = {2, 0, 0, false};
    CHECK(!isExpectedRangingFrame(2, 2, 5, TAG_ID), "resp: rx-error status rejected");
    DW3000.current = {0, 0, 0, false};
    CHECK(!isExpectedRangingFrame(0, 2, 5, TAG_ID), "resp: no frame rejected");

    // ---- Stage 3 waits the stage-4 RT report addressed to THIS tag ----
    DW3000.current = {1, 1, 4, false, 5};
    CHECK(isExpectedReportFrame(1, 5), "report: report from expected anchor to this tag accepted");
    DW3000.current = {1, 2, 4, false, 5};   // report for the other tag
    CHECK(!isExpectedReportFrame(1, 5), "report: other tag's report rejected");
    DW3000.current = {1, 1, 4, false, 6};   // report from another anchor
    CHECK(!isExpectedReportFrame(1, 5), "report: report from another anchor rejected (was accepted)");
    DW3000.current = {1, 0, 4, false, 5};   // legacy dest 0
    CHECK(!isExpectedReportFrame(1, 5), "report: legacy identity rejected (fail closed)");
    DW3000.current = {1, 1, 3, false, 5};   // another tag's FINAL
    CHECK(!isExpectedReportFrame(1, 5), "report: stage-3 frame rejected even with valid identity");
    DW3000.current = {1, 1, 4, true, 5};    // poisoned report
    CHECK(!isExpectedReportFrame(1, 5), "report: error frame rejected even with valid identity");

    // ---- 40-bit timestamp deltas (wrap every ~17.2 s, bound = live exchange) ----
    int dv = 0;
    CHECK(deltaTs40(2000000, 1000000, &dv) && dv == 1000000, "ts40: normal delta");
    CHECK(deltaTs40(10, (1LL << 40) - 10, &dv) && dv == 20, "ts40: across the 40-bit wrap");
    CHECK(!deltaTs40(100, 200, &dv), "ts40: negative (impossible order) rejected");
    CHECK(!deltaTs40(100, 100, &dv), "ts40: zero (stale register) rejected");
    CHECK(deltaTs40(511182108LL, 0, &dv), "ts40: exactly 8 ms accepted");
    CHECK(!deltaTs40(511182109LL, 0, &dv), "ts40: beyond 8 ms rejected (stale/foreign)");
    CHECK(!deltaTs40(3000000000LL, 0, &dv), "ts40: > 32-bit wire range rejected");
    CHECK(wireDeltasPlausible(100000, 50000), "wire: plausible report deltas accepted");
    CHECK(!wireDeltasPlausible(0, 50000), "wire: zero round rejected");
    CHECK(!wireDeltasPlausible(600000000, 50000), "wire: >8 ms round rejected");
    CHECK(!wireDeltasPlausible(100000, -5), "wire: negative reply rejected");

    // ---- Distance sanity ----
    CHECK(!isPlausibleDistance(-1.0f), "dist: -1 m rejected");
    CHECK(!isPlausibleDistance(0.0f), "dist: 0 m rejected (was max solver weight)");
    CHECK(!isPlausibleDistance(0.1f), "dist: 0.1 m rejected");
    CHECK(!isPlausibleDistance(0.2f), "dist: exactly 0.2 m rejected");
    CHECK(isPlausibleDistance(0.21f), "dist: 0.21 m accepted");
    CHECK(isPlausibleDistance(5.0f), "dist: 5 m accepted");
    CHECK(isPlausibleDistance(12.4f), "dist: room diagonal accepted");
    CHECK(isPlausibleDistance(29.9f), "dist: 29.9 m accepted");
    CHECK(isPlausibleDistance(45.0f), "dist: 45 m accepted (campo 40x20 esquina-ancla)");
    CHECK(isPlausibleDistance(59.9f), "dist: 59.9 m accepted");
    CHECK(!isPlausibleDistance(60.0f), "dist: 60 m rejected");
    CHECK(!isPlausibleDistance(300.0f), "dist: 300 m rejected");
    CHECK(!isPlausibleDistance(NAN), "dist: NaN rejected");
    CHECK(!isPlausibleDistance(INFINITY), "dist: inf rejected");

    // ---- NLOS quality ----
    CHECK(!isLikelyNLOS(-60.0f, -61.0f), "nlos: 1 dB gap -> LOS");
    CHECK(isLikelyNLOS(-60.0f, -70.0f), "nlos: 10 dB gap -> NLOS");
    CHECK(!isLikelyNLOS(-60.0f, -66.0f), "nlos: exactly 6 dB -> LOS (margin is strict)");
    CHECK(rangingQuality(-60.0f, -61.0f) == 1.0f, "nlos: LOS keeps full weight");
    CHECK(rangingQuality(-60.0f, -70.0f) == 0.25f, "nlos: NLOS downweights x0.25");

    // ---- Low power: can enter on silence and leave on activity ----
    CHECK(!lowPowerShouldEnter(299999), "lp: 4:59 min of silence -> normal");
    CHECK(lowPowerShouldEnter(300000), "lp: 5 min of silence -> low power");
    CHECK(lowPowerShouldExit(true), "lp: any response exits low power");
    CHECK(!lowPowerShouldExit(false), "lp: silence keeps low power");

    // ---- TDMA slots are disjoint and exact for both tags ----
    bool overlap = false; int t1 = 0, t2 = 0;
    for (unsigned long t = 0; t < TDMA_CYCLE_MS; t++) {
        bool a = tdmaIsMySlot(t, 1), b = tdmaIsMySlot(t, 2);
        if (a && b) overlap = true;
        t1 += a; t2 += b;
    }
    CHECK(!overlap, "tdma: tags 1 and 2 never share a slot ms");
    CHECK(t1 == 33 && t2 == 33, "tdma: each tag gets exactly 33 ms per 66 ms cycle");

    // ---- One sweep per TDMA cycle (not one per 12 ms poll) ----
    {
        CHECK(tdmaTimeInCycleFromMs(0) == 0 && tdmaTimeInCycleFromMs(65) == 65 &&
              tdmaTimeInCycleFromMs(66) == 0 && tdmaTimeInCycleFromMs(67) == 1,
              "tdma: in-cycle position from a basis ms");
        CHECK(tdmaCycleIndexFromMs(0) == 0 && tdmaCycleIndexFromMs(65) == 0 &&
              tdmaCycleIndexFromMs(66) == 1 && tdmaCycleIndexFromMs(132) == 2,
              "tdma: cycle index advances exactly every 66 ms");
        uint64_t last = UINT64_MAX;
        int starts = 0;
        // Evaluate every millisecond for 3 cycles (the firmware loop does):
        // exactly one start per cycle, always inside our slot.
        for (uint64_t ms = 0; ms < 3 * (uint64_t)TDMA_CYCLE_MS; ms++) {
            uint64_t cyc = tdmaCycleIndexFromMs(ms);
            unsigned long tic = tdmaTimeInCycleFromMs(ms);
            if (tdmaSweepDue(true, tic, 1, cyc, &last)) starts++;
        }
        CHECK(starts == 3, "tdma: exactly one sweep per cycle when checked every ms");
        last = UINT64_MAX; starts = 0;
        for (uint64_t ms = 0; ms < 3 * (uint64_t)TDMA_CYCLE_MS; ms++) {
            uint64_t cyc = tdmaCycleIndexFromMs(ms);
            unsigned long tic = tdmaTimeInCycleFromMs(ms);
            if (tdmaSweepDue(true, tic, 2, cyc, &last)) starts++;
        }
        CHECK(starts == 3, "tdma: tag 2 also gets exactly one sweep per cycle");
        last = UINT64_MAX;
        CHECK(!tdmaSweepDue(false, 0, 1, 0, &last), "tdma: low-power probe gate blocks between probes");
        CHECK(tdmaSweepDue(true, 0, 1, 0, &last), "tdma: probe due starts the first sweep");
        CHECK(!tdmaSweepDue(true, 1, 1, 0, &last), "tdma: same cycle cannot start a second sweep");
        CHECK(tdmaSweepDue(true, 0, 1, 1, &last), "tdma: next cycle starts a new sweep");
    }

    // ---- Floor fix r4: banda configurable con defaults legacy ----
    CHECK(FLOOR_FIX_Z_MIN == 0.0f && FLOOR_FIX_Z_MAX == 2.5f,
          "floorfix: banda por defecto [0, 2.5] (legacy)");
    {
        kalman_z = 1.2f;
        bool clamped = false;
        float in = selectKalmanZInput(1.4f, clamped);
        CHECK(in == 1.4f && !clamped, "floorfix: z en banda pasa tal cual, sin clamp");
        clamped = false;
        in = selectKalmanZInput(2.75f, clamped);
        CHECK(in == 1.2f && clamped, "floorfix: z OOB (2.75) -> retiene kalman_z + clamp");
        clamped = false;
        in = selectKalmanZInput(-0.3f, clamped);
        CHECK(in == 1.2f && clamped, "floorfix: z OOB (-0.3) -> retiene kalman_z + clamp");
        kalman_p_z = 0.02f;
        floorFixRestorePz(0.02f);
        CHECK(kalman_p_z == 0.02f + FLOOR_FIX_PZ_GROW && FLOOR_FIX_PZ_GROW == 0.005f,
              "floorfix: p_z restaurada + crecimiento 0.005/ciclo con z retenida");
    }

    // ---- Soft limits derivados de anchorsPos: comportamiento por defecto intacto ----
    {
        float x, y, z;
        x = 5.0f; y = 3.0f; z = 1.2f; applySoftLimits(x, y, z);
        CHECK(x == 5.0f && y == 3.0f && z == 1.2f, "soft: punto interior intacto");
        x = 10.6f; y = 6.40f; z = 2.5f; applySoftLimits(x, y, z);
        CHECK(x == 10.6f && y == 6.40f && z == 2.5f, "soft: limites exactos (10.6/6.40/2.5; tope z bajado en P4 para floor fix r4)");
        x = -2.0f; y = 3.0f; z = 1.0f; applySoftLimits(x, y, z);
        CHECK(fabsf(x - (-0.2f)) < 1e-6f, "soft: x=-2 -> -0.2 (legacy)");
        x = 11.6f; y = 7.40f; z = 4.0f; applySoftLimits(x, y, z);
        CHECK(fabsf(x - 10.7f) < 1e-5f && fabsf(y - 6.5f) < 1e-5f && fabsf(z - 2.65f) < 1e-5f,
              "soft: compresion 0.1 fuera de sala (11.6/7.4/4.0 -> 10.7/6.5/2.65 con tope z 2.5)");
    }

    // ---- Wall-clock basis: both tags derive the same phase from epoch ms ----
    struct timeval tv; gettimeofday(&tv, nullptr);
    unsigned long expect = (unsigned long)(((uint64_t)tv.tv_sec * 1000ULL + tv.tv_usec / 1000) % TDMA_CYCLE_MS);
    unsigned long got = tdmaTimeInCycle(123456);
    long diff = (long)got - (long)expect;
    CHECK(diff >= -2 && diff <= 2, "tdma: synced basis follows epoch ms");

    // ---- Why the old millis() basis was broken: a 33 ms boot offset = 100% slot collision ----
    bool slots_coincide = true;
    for (unsigned long t = 0; t < 6600; t++) {
        bool tagA = ((t % TDMA_CYCLE_MS) < 33);                    // tag 1, booted at t=0
        bool tagB = (((t + 33) % TDMA_CYCLE_MS) >= 33);            // tag 2's slot, booted 33 ms later
        if (tagA != tagB) slots_coincide = false;                  // both transmit in the same 33 ms window
    }
    CHECK(slots_coincide, "tdma: demo - with millis() basis + 33 ms boot offset, slots coincide 100%");

    // ---- House anchor config (runtime, sin reflashear) ----
    {
        float ok_pos[NUM_ANCHORS][3] = {
            {0.0f, 0.0f, 1.8f}, {0.0f, 6.35f, 0.8f}, {4.0f, 6.35f, 1.8f},
            {10.6f, 6.35f, 0.8f}, {10.6f, 0.0f, 1.8f}, {5.5f, 0.0f, 0.8f}
        };
        CHECK(anchorConfigValid(ok_pos, NUM_ANCHORS), "cfg: la sala actual es valida");
        CHECK(!anchorConfigValid(ok_pos, NUM_ANCHORS - 1), "cfg: cuenta incorrecta rechazada");
        float bad[NUM_ANCHORS][3];
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[2][0] = NAN;
        CHECK(!anchorConfigValid(bad, NUM_ANCHORS), "cfg: NaN rechazado");
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[0][1] = INFINITY;
        CHECK(!anchorConfigValid(bad, NUM_ANCHORS), "cfg: inf rechazado");
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[4][0] = 50.1f;
        CHECK(!anchorConfigValid(bad, NUM_ANCHORS), "cfg: |x|>50 rechazado");
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[1][2] = -1.1f;
        CHECK(!anchorConfigValid(bad, NUM_ANCHORS), "cfg: z<-1 rechazada");
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[1][2] = 10.1f;
        CHECK(!anchorConfigValid(bad, NUM_ANCHORS), "cfg: z>10 rechazada");
        anchorConfigCopy(bad, ok_pos, NUM_ANCHORS);
        bad[3][2] = -0.5f;  // sotano: dentro de [-1, 10]
        CHECK(anchorConfigValid(bad, NUM_ANCHORS), "cfg: z de sotano aceptada");
        float dst[NUM_ANCHORS][3] = {{0}};
        anchorConfigCopy(dst, ok_pos, NUM_ANCHORS);
        CHECK(fabsf(dst[5][0] - 5.5f) < 1e-6f && fabsf(dst[2][2] - 1.8f) < 1e-6f,
              "cfg: copia exacta");
        char src[24] = "app android\"rota{}";
        anchorCfgSanitizeSource(src, sizeof(src));
        CHECK(strchr(src, '"') == NULL && strchr(src, '{') == NULL,
              "cfg: source sanitizado (sin romper /config)");
        char trunc[8] = "abcdefg";  // llena el buffer: el saneo debe dejar '\0' al final
        trunc[7] = 'X';             // sin terminador: el saneo lo fuerza
        anchorCfgSanitizeSource(trunc, sizeof(trunc));
        CHECK(trunc[7] == '\0', "cfg: source truncado dentro del buffer");
    }

    // ---- Config v2: modo instalacion, aplicacion en limite de ciclo, NVS, upload ----
    {
        // Modo instalacion: cerrado por defecto, armado con TTL, un solo uso.
        anchorCfgInstallDisarm();
        CHECK(!anchorCfgInstallActive(1000), "cfgv2: sin armar, escritura cerrada");
        anchorCfgInstallArm(1000);
        CHECK(anchorCfgInstallActive(1001), "cfgv2: armado abre la ventana");
        CHECK(!anchorCfgInstallActive(1001 + ANCHOR_CFG_INSTALL_TTL_MS),
              "cfgv2: la ventana caduca sola (TTL)");
        anchorCfgInstallDisarm();
        CHECK(!anchorCfgInstallActive(2000), "cfgv2: desarmado explicito cierra");

        // Aplicacion en el limite de ciclo: anchorsPos NO cambia hasta apply.
        float casa[NUM_ANCHORS][3] = {
            {0.0f, 0.0f, 2.2f}, {0.0f, 4.0f, 2.2f}, {3.0f, 4.0f, 0.4f},
            {3.0f, 0.0f, 1.4f}, {6.0f, 4.0f, 2.2f}, {6.0f, 0.0f, 0.4f}
        };
        anchorCfgMailboxPut(casa, 7, "test");
        median_init[2] = true;           // estado del marco viejo
        kalman_dist_init[2] = true;
        kalman_x = 8.0f; kalman_y = 4.0f; kalman_z = 1.8f;
        kalman_p_x = kalman_p_y = kalman_p_z = 0.05f;
        anchor_fail_count[1] = 3;
        last_wlsq_time = 12345;
        last_valid_position_3d[0] = 9.9f;
        float antes = anchorsPos[0][2];
        CHECK(fabsf(anchorsPos[0][2] - antes) < 1e-6f && fabsf(anchorsPos[0][2] - 1.8f) < 1e-6f,
              "cfgv2: pendiente no muta la geometria activa (limite de ciclo)");
        CHECK(anchorCfgApplyMailbox(), "cfgv2: apply consume el buzon");
        CHECK(fabsf(anchorsPos[0][2] - 2.2f) < 1e-6f && anchorCfgVersion == 7
              && strcmp(anchorCfgSource, "test") == 0,
              "cfgv2: apply publica geometria + version + origen");
        CHECK(!median_init[2] && anchor_fail_count[1] == 0 && last_wlsq_time == 0
              && fabsf(last_valid_position_3d[0]) < 1e-6f,
              "cfgv2: apply reinicia el estado dependiente del marco");
        CHECK(!kalman_dist_init[2] && kalman_x == 0 && kalman_y == 0 && kalman_z == 0 &&
              kalman_p_x == 1 && kalman_p_y == 1 && kalman_p_z == 1,
              "cfgv2: sin distancias, coordenadas ni confianza del marco anterior");
        AnchorCfgSnapshot so;
        CHECK(!anchorCfgMailboxTake(&so), "cfgv2: buzon vacio tras apply");
        kalman_dist_init[2] = true;
        kalman_x = 2.0f; kalman_p_x = 0.05f;
        CHECK(!anchorCfgApplyMailbox(), "cfgv2: apply sin buzon es no-op");
        CHECK(kalman_dist_init[2] && kalman_x == 2.0f && kalman_p_x == 0.05f,
              "cfgv2: sin cambio no se reinician los filtros");
        CHECK(fabsf(anchorsPos[0][2] - 2.2f) < 1e-6f, "cfgv2: no-op no muta la geometria");
        // restaurar la sala para los tests que siguen
        float sala[NUM_ANCHORS][3] = {
            {0.0f, 0.0f, 1.8f}, {0.0f, 6.35f, 0.8f}, {4.0f, 6.35f, 1.8f},
            {10.6f, 6.35f, 0.8f}, {10.6f, 0.0f, 1.8f}, {5.5f, 0.0f, 0.8f}
        };
        anchorConfigCopy(anchorsPos, sala, NUM_ANCHORS);

        // Registro NVS indivisible: pack/verify, corrupcion detectada.
        AnchorCfgRecord rec;
        anchorCfgPackRecord(rec, sala, 3, "app", ANCHOR_CFG_ACTIVATED);
        CHECK(anchorCfgRecordOk(rec), "cfgv2: registro NVS integro aceptado");
        AnchorCfgRecord mal = rec;
        ((uint8_t*)&mal)[40] ^= 0xFF;   // un byte corrompido
        CHECK(!anchorCfgRecordOk(mal), "cfgv2: registro NVS corrupto rechazado (crc)");
        mal = rec; mal.version = 0;
        mal.crc = 0; mal.crc = anchorCfgCrc((const uint8_t*)&mal, sizeof(mal));
        CHECK(!anchorCfgRecordOk(mal), "cfgv2: version 0 rechazada");
        mal = rec; mal.pos[0][0] = 99.0f;
        mal.crc = 0; mal.crc = anchorCfgCrc((const uint8_t*)&mal, sizeof(mal));
        CHECK(!anchorCfgRecordOk(mal), "cfgv2: coordenadas fuera de bounds rechazadas");

        // Ensamblado por peticion: fragmentado, concurrente, oversize.
        AnchorCfgUpload u1;
        CHECK(anchorCfgUploadBegin(u1, 64), "cfgv2: upload begin ok");
        const char* body = "{\"version\":7,\"source\":\"app\",\"anchors\":[[0,0,0]]}";
        size_t blen = strlen(body);
        AnchorCfgUpload u2;
        CHECK(anchorCfgUploadBegin(u2, blen), "cfgv2: segundo upload independiente");
        // interleavado de dos peticiones: cada una con su buffer
        CHECK(anchorCfgUploadAppend(u2, (const uint8_t*)body, 10, 0), "cfgv2: frag 1 peticion B");
        CHECK(anchorCfgUploadAppend(u1, (const uint8_t*)"0123456789", 10, 0), "cfgv2: frag 1 peticion A");
        CHECK(anchorCfgUploadAppend(u2, (const uint8_t*)body + 10, blen - 10, 10),
              "cfgv2: frag 2 peticion B completa");
        CHECK(memcmp(u2.buf, body, blen) == 0, "cfgv2: cuerpo fragmentado reensamblado exacto");
        CHECK(u1.buf[0] == '0' && u1.buf[9] == '9' && u1.buf[10] == '\0',
              "cfgv2: peticion A intacta (sin mezcla)");
        AnchorCfgUpload u3;
        CHECK(!anchorCfgUploadBegin(u3, ANCHOR_CFG_MAX_BODY + 1), "cfgv2: oversize rechazado en begin");
        CHECK(!anchorCfgUploadAppend(u2, (const uint8_t*)body, 1, blen), "cfgv2: append fuera de total rechazado");
    }

    // ---- Config v3: buzon con exclusion, autorizacion HMAC, NVS A/B ----
    {
        float sala[NUM_ANCHORS][3] = {
            {0.0f, 0.0f, 1.8f}, {0.0f, 6.35f, 0.8f}, {4.0f, 6.35f, 1.8f},
            {10.6f, 6.35f, 0.8f}, {10.6f, 0.0f, 1.8f}, {5.5f, 0.0f, 0.8f}
        };

        // Primitiva HMAC del doble de host validada con RFC 4231 (caso 1).
        uint8_t k4231[20]; memset(k4231, 0x0b, 20);
        uint8_t d4231[32];
        anchorCfgHmacSha256(k4231, 20, (const uint8_t*)"Hi There", 8, d4231);
        char h4231[65]; anchorCfgHex(d4231, 32, h4231);
        CHECK(strcmp(h4231, "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7") == 0,
              "cfgv3: primitiva HMAC-SHA256 (RFC 4231 caso 1)");

        // Buzon: numeracion, last-wins, consumo unico.
        float pa[NUM_ANCHORS][3]; memcpy(pa, sala, sizeof pa); pa[0][2] = 2.0f;
        float pb[NUM_ANCHORS][3]; memcpy(pb, sala, sizeof pb); pb[0][2] = 2.5f;
        uint32_t s1 = anchorCfgMailboxPut(pa, 10, "t1");
        uint32_t s2 = anchorCfgMailboxPut(pb, 11, "t2");
        CHECK(s2 == s1 + 1, "cfgv3: buzon numera publicaciones");
        AnchorCfgSnapshot snap;
        CHECK(anchorCfgMailboxTake(&snap), "cfgv3: take tras put");
        CHECK(snap.version == 11 && fabsf(snap.pos[0][2] - 2.5f) < 1e-6f
              && strcmp(snap.source, "t2") == 0,
              "cfgv3: last-wins: el segundo POST pisa al primero, sin mezcla");
        CHECK(!anchorCfgMailboxTake(&snap), "cfgv3: consumo unico");

        // Concurrencia real (el portMUX del mock es std::mutex): productor
        // "HTTP" (nucleo 0) publica 400 configs y el "solver" (nucleo 1)
        // consume; toda instantanea es internamente consistente (pos y
        // source corresponden a la MISMA version), nunca una mezcla rasgada.
        {
            std::atomic<bool> fin{false};
            std::atomic<bool> rasgada{false};
            std::atomic<int> tomadas{0};
            std::thread productor([&] {
                for (uint32_t v = 1; v <= 400; v++) {
                    float p[NUM_ANCHORS][3];
                    for (int i = 0; i < NUM_ANCHORS; i++) {
                        p[i][0] = (float)v; p[i][1] = 1.0f; p[i][2] = 2.0f;
                    }
                    char srct[24]; snprintf(srct, sizeof srct, "v%u", v);
                    anchorCfgMailboxPut(p, v, srct);
                }
                fin = true;
            });
            AnchorCfgSnapshot s;
            for (;;) {
                if (anchorCfgMailboxTake(&s)) {
                    tomadas++;
                    char esperado[24]; snprintf(esperado, sizeof esperado, "v%u", s.version);
                    bool ok = strcmp(s.source, esperado) == 0;
                    for (int i = 0; i < NUM_ANCHORS && ok; i++)
                        ok = fabsf(s.pos[i][0] - (float)s.version) < 1e-6f;
                    if (!ok) rasgada = true;
                } else if (fin) break;
                else std::this_thread::yield();  // como TaskUWB: ciclo, no spin
            }
            productor.join();
            // Drenado final: la ultima config publicada SIEMPRE es tomable.
            while (anchorCfgMailboxTake(&s)) {
                tomadas++;
                char esperado[24]; snprintf(esperado, sizeof esperado, "v%u", s.version);
                bool ok = strcmp(s.source, esperado) == 0;
                for (int i = 0; i < NUM_ANCHORS && ok; i++)
                    ok = fabsf(s.pos[i][0] - (float)s.version) < 1e-6f;
                if (!ok) rasgada = true;
            }
            CHECK(!rasgada, "cfgv3: 400 publicaciones concurrentes sin lectura rasgada");
            CHECK(tomadas >= 1 && tomadas <= 400, "cfgv3: consumos dentro del rango publicado");
        }

        // JSON por instantanea: refleja la config aplicada.
        anchorCfgMailboxPut(sala, 12, "snap");
        CHECK(anchorCfgApplyMailbox(), "cfgv3: apply consume buzon");
        buildConfigJson();
        char j1[512]; anchorCfgJsonSnapshot(j1, sizeof j1);
        CHECK(strstr(j1, "\"v\":12") != nullptr && strstr(j1, "\"src\":\"snap\"") != nullptr,
              "cfgv3: snapshot JSON refleja la config aplicada");
        buildConfigJson();
        char j2[512]; anchorCfgJsonSnapshot(j2, sizeof j2);
        CHECK(strcmp(j1, j2) == 0, "cfgv3: snapshots estables entre rebuilds identicos");

        // Autorizacion: sin clave todo cerrado; clave unica persistente.
        mock_pref_reset();
        anchorCfgInstallKeyOk = false;
        anchorCfgNonceValid = false;
        CHECK(!anchorCfgAuthorize("install", "00", "00", nullptr, 0, 1000),
              "cfgv3: sin clave provisionada, toda escritura cerrada");
        CHECK(anchorCfgLoadOrCreateInstallKey(), "cfgv3: clave unica provisionada");
        uint8_t k1[32]; memcpy(k1, anchorCfgInstallKey, 32);
        CHECK(anchorCfgLoadOrCreateInstallKey(), "cfgv3: segundo arranque carga la clave");
        CHECK(memcmp(k1, anchorCfgInstallKey, 32) == 0, "cfgv3: misma clave entre arranques");

        // Helper local: firma como la app (purpose ":" nonce ":" cuerpo).
        auto firma = [&](const char* purpose, const char* nonce,
                         const uint8_t* cuerpo, size_t clen, char* out) {
            size_t plen = strlen(purpose), nlen = strlen(nonce);
            std::vector<uint8_t> m(plen + 1 + nlen + 1 + clen);
            memcpy(m.data(), purpose, plen);
            m[plen] = ':';
            memcpy(m.data() + plen + 1, nonce, nlen);
            m[plen + 1 + nlen] = ':';
            if (clen) memcpy(m.data() + plen + 1 + nlen + 1, cuerpo, clen);
            uint8_t d[32];
            anchorCfgHmacSha256(anchorCfgInstallKey, 32, m.data(), m.size(), d);
            anchorCfgHex(d, 32, out);
        };
        const char* cuerpo = "{\"version\":9}";
        char n[33], mac[65];

        anchorCfgNonceIssue(1000, n);
        firma("anchors", n, (const uint8_t*)cuerpo, strlen(cuerpo), mac);
        CHECK(anchorCfgAuthorize("anchors", n, mac, (const uint8_t*)cuerpo, strlen(cuerpo), 1001),
              "cfgv3: escritura autorizada con firma valida");
        CHECK(!anchorCfgAuthorize("anchors", n, mac, (const uint8_t*)cuerpo, strlen(cuerpo), 1002),
              "cfgv3: nonce de un solo uso (replay cerrado)");

        anchorCfgNonceIssue(2000, n);
        firma("anchors", n, (const uint8_t*)cuerpo, strlen(cuerpo), mac);
        const char* otro = "{\"version\":8}";
        CHECK(!anchorCfgAuthorize("anchors", n, mac, (const uint8_t*)otro, strlen(otro), 2001),
              "cfgv3: cuerpo manipulado no autorizado (firma cubre la escritura)");

        anchorCfgNonceIssue(3000, n);
        firma("install", n, nullptr, 0, mac);
        CHECK(!anchorCfgAuthorize("install", n, mac, nullptr, 0, 3001 + ANCHOR_CFG_NONCE_TTL_MS),
              "cfgv3: nonce caducado rechazado");
        anchorCfgNonceIssue(4000, n);
        firma("install", n, nullptr, 0, mac);
        CHECK(anchorCfgAuthorize("install", n, mac, nullptr, 0, 4001),
              "cfgv3: armado de instalacion autorizado");

        // ---- cfgv4: frentes defensivos de la auditoria ----
        // Formato de la firma validado ANTES de leerla: 63/65 chars y no-hex
        // se rechazan; mayusculas aceptadas (mismo HMAC).
        anchorCfgNonceIssue(5000, n);
        firma("install", n, nullptr, 0, mac);
        CHECK(!anchorCfgAuthorize("install", n, mac + 1, nullptr, 0, 5001),
              "cfgv4: firma de 63 hex rechazada (longitud)");
        anchorCfgNonceIssue(5002, n);
        firma("install", n, nullptr, 0, mac);
        std::string mac65 = std::string(mac) + "0";
        CHECK(!anchorCfgAuthorize("install", n, mac65.c_str(), nullptr, 0, 5003),
              "cfgv4: firma de 65 hex rechazada (longitud)");
        anchorCfgNonceIssue(5004, n);
        firma("install", n, nullptr, 0, mac);
        char macNoHex[65]; strcpy(macNoHex, mac); macNoHex[10] = 'g';
        CHECK(!anchorCfgAuthorize("install", n, macNoHex, nullptr, 0, 5005),
              "cfgv4: firma no-hex rechazada (formato)");
        anchorCfgNonceIssue(5006, n);
        firma("install", n, nullptr, 0, mac);
        char macMay[65]; strcpy(macMay, mac);
        for (char* p = macMay; *p; p++) if (*p >= 'a' && *p <= 'f') *p = (char)(*p - 32);
        CHECK(anchorCfgAuthorize("install", n, macMay, nullptr, 0, 5007),
              "cfgv4: firma en mayusculas aceptada (mismo HMAC)");

        // Error de la primitiva criptografica = autorizacion DENEGADA.
        anchorCfgNonceIssue(5100, n);
        firma("install", n, nullptr, 0, mac);
        mock_hmac_fail = true;
        CHECK(!anchorCfgAuthorize("install", n, mac, nullptr, 0, 5101),
              "cfgv4: error de la primitiva criptografica -> fail-closed");
        mock_hmac_fail = false;

        // Un solo uso bajo concurrencia real: 8 hilos con el MISMO nonce y
        // firma valida; exactamente UNO autoriza (consumo atomico).
        {
            anchorCfgNonceIssue(6000, n);
            firma("anchors", n, (const uint8_t*)cuerpo, strlen(cuerpo), mac);
            std::atomic<int> exitos{0};
            std::vector<std::thread> hs;
            for (int i = 0; i < 8; i++)
                hs.emplace_back([&] {
                    if (anchorCfgAuthorize("anchors", n, mac,
                                           (const uint8_t*)cuerpo, strlen(cuerpo), 6001))
                        exitos++;
                });
            for (auto& h : hs) h.join();
            CHECK(exitos == 1, "cfgv4: nonce de un solo uso bajo 8 hilos concurrentes");
        }

        // Challenge idempotente mientras el nonce siga vigente (v5): un GET
        // en bucle NO invalida la operacion legitima en curso.
        {
            char n1[33], n2[33], n3[33];
            anchorCfgNonceIssue(9000, n1);
            anchorCfgNonceIssue(9001, n2);
            CHECK(strcmp(n1, n2) == 0, "cfgv5: challenge repetido dentro del TTL = mismo nonce");
            anchorCfgNonceIssue(9001 + ANCHOR_CFG_NONCE_TTL_MS + 1, n3);
            CHECK(strcmp(n1, n3) != 0, "cfgv5: nonce renueva al caducar");
        }

        // Una peticion SIN autenticar (nonce inventado) NO quema el nonce de
        // la operacion legitima en curso (v5).
        {
            anchorCfgNonceIssue(9500, n);
            CHECK(!anchorCfgAuthorize("install", "00000000000000000000000000000000",
                                      mac, nullptr, 0, 9501),
                  "cfgv5: nonce desconocido no autoriza");
            firma("install", n, nullptr, 0, mac);
            CHECK(anchorCfgAuthorize("install", n, mac, nullptr, 0, 9502),
                  "cfgv5: el nonce legitimo sobrevive a intentos sin autenticar");
        }

        // La firma cubre la ACCION concreta (v6): armar no autoriza
        // desarmar, y el intento cruzado no consume el challenge.
        {
            anchorCfgNonceIssue(9800, n);
            firma("install_arm", n, nullptr, 0, mac);
            CHECK(!anchorCfgAuthorize("install_disarm", n, mac, nullptr, 0, 9801),
                  "cfgv6: firma de armar no autoriza desarmar");
            firma("install_disarm", n, nullptr, 0, mac);
            CHECK(anchorCfgAuthorize("install_disarm", n, mac, nullptr, 0, 9802),
                  "cfgv6: firma de desarmar valida tras el intento cruzado");
        }

        // Una firma INVALIDA no consume el challenge (v6): el reintento con
        // la firma correcta sigue autorizando.
        {
            anchorCfgNonceIssue(9900, n);
            firma("install_arm", n, nullptr, 0, mac);
            char macMala[65];
            strcpy(macMala, mac);
            macMala[0] = (macMala[0] == '0') ? '1' : '0';
            CHECK(!anchorCfgAuthorize("install_arm", n, macMala, nullptr, 0, 9901),
                  "cfgv6: firma invalida no autoriza");
            CHECK(anchorCfgAuthorize("install_arm", n, mac, nullptr, 0, 9902),
                  "cfgv6: el challenge sobrevive a una firma invalida");
        }

        // Carrera armar/desarmar/leer del estado de instalacion: la lock lo
        // mantiene consistente y el desarmado final siempre cierra.
        {
            std::atomic<bool> finC{false};
            std::thread armador([&] {
                for (int i = 0; i < 2000; i++) {
                    anchorCfgInstallArm(7000 + i);
                    if ((i & 3) == 0) anchorCfgInstallDisarm();
                }
                finC = true;
            });
            std::thread lector([&] {
                while (!finC) {
                    (void)anchorCfgInstallActive(7100);
                    std::this_thread::yield();  // 1 CPU: ceder, nunca spin
                }
            });
            armador.join(); lector.join();
            anchorCfgInstallDisarm();
            CHECK(!anchorCfgInstallActive(8000), "cfgv4: desarmado consistente tras carrera");
            anchorCfgInstallArm(8000);
            CHECK(anchorCfgInstallActive(8001), "cfgv4: armado tras carrera abre ventana");
            anchorCfgInstallDisarm();
        }

        // Reinicio real: el estado de arranque se recrea SOLO desde lo
        // persistido en NVS (version, fuente, slot en uso y respaldo).
        auto rebootFromNvs = [&] {
            anchorCfgVersion = 0;
            strcpy(anchorCfgSource, "default");
            anchorCfgRunningSlot = -1;
            anchorCfgBootedFromBackup = false;
            loadAnchorConfig();
        };

        // NVS A/B: save/load, alternancia de slots, cortes por paso.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;  // arranque fresco
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_OK, "cfgv3: save ok");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 1 && fabsf(anchorsPos[0][2] - 1.8f) < 1e-6f,
              "cfgv3: load aplica la config guardada");
        CHECK(saveAnchorConfig(sala, 2, "app") == ANCHOR_CFG_SAVE_OK, "cfgv3: segundo save ok");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 2, "cfgv3: el flip de slot carga la nueva");

        float casa3[NUM_ANCHORS][3]; memcpy(casa3, sala, sizeof casa3); casa3[0][2] = 2.2f;
        mock_pref_fail_put = 1;   // corte en la escritura del slot inactivo
        CHECK(saveAnchorConfig(casa3, 3, "app") == ANCHOR_CFG_SAVE_SLOT_FAIL,
              "cfgv3: corte en slot inactivo -> SLOT_FAIL");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 2, "cfgv3: config previa conservada (indice intacto)");

        mock_pref_fail_getuchar = 2;  // lectura inicial + RELECTURA del indice fallan
        CHECK(saveAnchorConfig(casa3, 3, "app") == ANCHOR_CFG_SAVE_IDX_FAIL,
              "cfgv3: relectura del indice fallida -> IDX_FAIL (no se promete rollback)");
        // el flip pudo escribirse, pero el candidato queda STAGED: tras
        // reiniciar se IGNORA y arranca la v2 confirmada, nunca la v3 (v5)
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 2,
              "cfgv5: candidato STAGED nunca arranca; boot = v2 confirmada");

        // slot activo corrupto (corte a mitad de escritura): cae al respaldo
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;  // arranque fresco
        CHECK(saveAnchorConfig(sala, 4, "app") == ANCHOR_CFG_SAVE_OK, "cfgv3: save v4");
        CHECK(saveAnchorConfig(casa3, 5, "app") == ANCHOR_CFG_SAVE_OK, "cfgv3: save v5 (flip)");
        {
            // corromper el slot activo: v5 esta en cfgA (flip desde cfgB)
            auto& st = mock_pref_store();
            auto it = st.find("anchorcfg/cfgA");
            CHECK(it != st.end(), "cfgv3: slot activo localizado");
            it->second[40] ^= 0xFF;   // crc ya no cuadra
        }
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 4, "cfgv3: slot activo corrupto -> respaldo cargado");

        mock_pref_reset();
        anchorCfgVersion = 0;
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 0, "cfgv3: NVS vacia -> default de fabrica");

        // ---- cfgv4: cortes en el PRIMER guardado y tras arrancar del respaldo ----
        // Primer guardado interrumpido durante el staging: defaults; el
        // reintento confirma.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_fail_put = 1;  // el staging no escribe nada
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_SLOT_FAIL,
              "cfgv4: primer guardado, corte en staging -> SLOT_FAIL");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 0 && anchorCfgRunningSlot == -1,
              "cfgv4: primer guardado interrumpido -> defaults de fabrica");
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_OK,
              "cfgv4: reintento del primer guardado ok");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1 && !anchorCfgBootedFromBackup,
              "cfgv4: primera activacion confirmada en slot B");

        // Primer guardado interrumpido entre staging y activacion (flip no
        // confirmado): estado arrancable; NO se promete la config anterior.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_fail_getuchar = 2;  // lectura inicial + RELECTURA del indice
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_IDX_FAIL,
              "cfgv4: primer guardado, activacion no confirmada -> IDX_FAIL");
        CHECK(anchorCfgRunningSlot == -1,
              "cfgv4: sin activacion confirmada el slot en uso no cambia");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 0,
              "cfgv5: primer guardado interrumpido -> defaults (STAGED no arranca)");

        // Fallo tras arrancar del respaldo: el staging NUNCA pisa el slot en
        // uso y el respaldo sobrevive al fallo.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_OK, "cfgv4: save v1 (slot B)");
        float casa5[NUM_ANCHORS][3]; memcpy(casa5, sala, sizeof casa5); casa5[0][2] = 2.6f;
        CHECK(saveAnchorConfig(casa5, 2, "app") == ANCHOR_CFG_SAVE_OK, "cfgv4: save v2 (slot A)");
        {
            auto& st = mock_pref_store();
            auto it = st.find("anchorcfg/cfgA");
            CHECK(it != st.end(), "cfgv4: slot A localizado");
            it->second[40] ^= 0xFF;  // activo (A) corrupto
        }
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1 && anchorCfgBootedFromBackup,
              "cfgv4: activo corrupto -> arranca del respaldo B (declarado)");
        mock_pref_fail_put = 1;  // el staging (a A) falla
        CHECK(saveAnchorConfig(casa5, 3, "app") == ANCHOR_CFG_SAVE_SLOT_FAIL,
              "cfgv4: fallo de staging con el respaldo en uso");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1,
              "cfgv4: el respaldo en uso sobrevive al fallo de staging");
        CHECK(saveAnchorConfig(casa5, 3, "app") == ANCHOR_CFG_SAVE_OK,
              "cfgv4: reintento confirma en A sin tocar B");
        loadAnchorConfig();
        CHECK(anchorCfgVersion == 3 && anchorCfgRunningSlot == 0 && !anchorCfgBootedFromBackup,
              "cfgv4: activacion confirmada en A; B queda de respaldo");

        // ---- cfgv5: activacion confirmada vs candidato en staging ----
        // Primer guardado, corte EN la escritura del indice (staging ya
        // confirmado): IDX_FAIL y el candidato STAGED nunca arranca.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_fail_put_at = 2;  // 1=staging (ok), 2=flip del indice (corte)
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_IDX_FAIL,
              "cfgv5: corte en la escritura del indice -> IDX_FAIL");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 0 && anchorCfgRunningSlot == -1,
              "cfgv5: primer guardado cortado en el indice -> defaults de fabrica");

        // Primer guardado, corte EN la activacion (indice ya apunta al
        // candidato STAGED): ACT_FAIL; tras reiniciar el candidato se ignora.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_fail_put_at = 3;  // staging + indice ok, activacion no escribe
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_ACT_FAIL,
              "cfgv5: corte en la activacion -> ACT_FAIL");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 0 && anchorCfgRunningSlot == -1,
              "cfgv5: candidato STAGED con el indice apuntandole NO arranca");
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_OK,
              "cfgv5: reintento tras ACT_FAIL confirma");
        rebootFromNvs();
        // El flip del intento cortado SI escribio el indice (apunta a B):
        // el reintento escenifica y activa el otro slot, A.
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 0 && !anchorCfgBootedFromBackup,
              "cfgv5: reintento activado y arrancable en slot A");

        // Primer guardado, activacion escrita A MEDIAS (contenido corrupto):
        // la relectura no confirma y el arranque lo ignora igual.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_corrupt_put_at = 3;
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_ACT_FAIL,
              "cfgv5: activacion corrupta -> ACT_FAIL");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 0 && anchorCfgRunningSlot == -1,
              "cfgv5: activacion corrupta no arranca -> defaults");

        // CONTRAEJEMPLO de la auditoria v6: la activacion se ESCRIBE pero
        // la relectura final falla. El save devuelve ACT_FAIL y, pese al
        // 500, el arranque carga la NUEVA version. Por eso la respuesta es
        // "boot state unknown" y nunca promete conservar la anterior.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        mock_pref_fail_getbytes_at = 2;  // 1=relectura del staging (ok), 2=relectura de activacion
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_ACT_FAIL,
              "cfgv6: relectura de activacion fallida -> ACT_FAIL");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1,
              "cfgv6: la escritura llego: el boot carga la NUEVA version pese al 500");

        // Tras arrancar del respaldo: la matriz de cortes preserva el
        // respaldo en uso y nunca arranca un candidato STAGED.
        mock_pref_reset();
        anchorCfgRunningSlot = -1; anchorCfgBootedFromBackup = false;
        CHECK(saveAnchorConfig(sala, 1, "app") == ANCHOR_CFG_SAVE_OK, "cfgv5: save v1 (slot B)");
        memcpy(casa5, sala, sizeof casa5); casa5[0][2] = 2.9f;
        CHECK(saveAnchorConfig(casa5, 2, "app") == ANCHOR_CFG_SAVE_OK, "cfgv5: save v2 (slot A)");
        mock_pref_store()["anchorcfg/cfgA"][40] ^= 0xFF;  // activo (A) corrupto
        rebootFromNvs();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1 && anchorCfgBootedFromBackup,
              "cfgv5: arranque desde el respaldo B");
        mock_pref_put_count = 0;
        mock_pref_fail_put_at = 3;  // corte en la activacion del save a A
        CHECK(saveAnchorConfig(casa5, 3, "app") == ANCHOR_CFG_SAVE_ACT_FAIL,
              "cfgv5: tras arrancar del respaldo, activacion cortada -> ACT_FAIL");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1,
              "cfgv5: el respaldo B sobrevive intacto; el STAGED de A no arranca");
        CHECK(saveAnchorConfig(casa5, 3, "app") == ANCHOR_CFG_SAVE_OK,
              "cfgv5: reintento activa A");
        rebootFromNvs();
        CHECK(anchorCfgVersion == 3 && anchorCfgRunningSlot == 0,
              "cfgv5: A activado tras reintento");
        mock_pref_store()["anchorcfg/cfgA"][40] ^= 0xFF;  // A corrupto de nuevo
        rebootFromNvs();
        CHECK(anchorCfgVersion == 1 && anchorCfgRunningSlot == 1 && anchorCfgBootedFromBackup,
              "cfgv5: B sigue siendo un respaldo valido tras activar A");

        // El JSON declara el estado de persistencia (slot en uso / respaldo):
        // tras la matriz, el arranque vigente es el respaldo B, declarado.
        buildConfigJson();
        char j3[512]; anchorCfgJsonSnapshot(j3, sizeof j3);
        CHECK(strstr(j3, "\"slot\":\"B\"") != nullptr && strstr(j3, "\"backup\":true") != nullptr,
              "cfgv5: /config declara slot en uso (B) y arranque desde respaldo");
    }

    printf(failures ? "\nTAG TESTS: %d FAILURES\n" : "\nTAG TESTS: ALL PASS\n", failures);
    return failures ? 1 : 0;
}
