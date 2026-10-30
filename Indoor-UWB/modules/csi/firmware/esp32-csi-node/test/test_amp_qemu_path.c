/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* test_amp_qemu_path.c — Lote 53: weak-path mock through the QEMU
 * injection path: edge_enqueue_csi() -> SPSC ring -> ring_pop() ->
 * process_frame(), exactly the route the mock timer callback takes on the
 * device (mock_csi.c -> edge_enqueue_csi, main/mock_csi.c:644).
 *
 * test_mock_weak_path.c (lote 49) feeds process_frame() DIRECTLY; this
 * test proves no data is lost or mangled across the public enqueue API and
 * the ring (length clamp to EDGE_MAX_IQ_BYTES, memcpy, SPSC indices), and
 * that timestamps stamped by ring_push() from esp_timer_get_time() drive
 * the sample-rate inference.
 *
 * Frames are SYNTHETIC (weak-path mock generator, MOCK_WEAK_PATH_MODEL=1;
 * labelled, not hardware). 20 Hz to match MOCK_CSI_INTERVAL_MS=50 ms.
 *
 * Test-local stubs: esp_timer_get_time() reads a test-driven clock
 * (g_clock_us) advanced explicitly per frame, so the extra esp_timer calls
 * inside process_frame() (vitals/fall bookkeeping) do not jitter the
 * inferred frame rate. All other stubs mirror stubs/esp_stubs.c.
 */
#define _USE_MATH_DEFINES
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define TickType_t unsigned
#define portNUM_PROCESSORS 2
#define CONFIG_CSI_MOCK_ENABLED 1
#define MOCK_WEAK_PATH_MODEL 1
#define ESP_ERR_INVALID_STATE 0x103
#define TAG MOCK_TAG
#include "../main/mock_csi.h"
#include "../main/mock_csi.c"
#undef TAG
#include "../main/edge_processing.c"
#include <assert.h>
#include <stdio.h>

/* ---- test-local ESP stubs (mirror stubs/esp_stubs.c, controllable clock) ---- */
static int64_t g_clock_us = 0;
int64_t esp_timer_get_time(void) { return g_clock_us; }
int stream_sender_send(const uint8_t *data, size_t len) { (void)data; return (int)len; }
int stream_sender_init(void) { return 0; }
int stream_sender_init_with(const char *ip, uint16_t port) { (void)ip; (void)port; return 0; }
void stream_sender_deinit(void) {}
void wasm_runtime_on_frame(const float *phases, const float *amplitudes,
                           const float *variances, uint16_t n_sc,
                           const edge_vitals_pkt_t *vitals)
{ (void)phases; (void)amplitudes; (void)variances; (void)n_sc; (void)vitals; }
esp_err_t wasm_runtime_init(void) { return ESP_OK; }
esp_err_t wasm_runtime_load(const uint8_t *d, uint32_t l, uint8_t *id) { (void)d; (void)l; (void)id; return ESP_OK; }
esp_err_t wasm_runtime_start(uint8_t id) { (void)id; return ESP_OK; }
esp_err_t wasm_runtime_stop(uint8_t id) { (void)id; return ESP_OK; }
esp_err_t wasm_runtime_unload(uint8_t id) { (void)id; return ESP_OK; }
void wasm_runtime_on_timer(void) {}
void wasm_runtime_get_info(wasm_module_info_t *info, uint8_t *count) { (void)info; if (count) *count = 0; }
esp_err_t wasm_runtime_set_manifest(uint8_t id, const char *n, uint32_t c, uint32_t m)
{ (void)id; (void)n; (void)c; (void)m; return ESP_OK; }
static mmwave_state_t s_stub_mmwave;
esp_err_t mmwave_sensor_init(int tx, int rx) { (void)tx; (void)rx; return ESP_ERR_NOT_FOUND; }
bool mmwave_sensor_get_state(mmwave_state_t *s) { if (s) *s = s_stub_mmwave; return false; }

nvs_config_t g_nvs_config;
uint8_t csi_collector_get_node_id(void) { return 1; }

#define FRAME_STEP_US 50000  /* 20 Hz, matches MOCK_CSI_INTERVAL_MS */

static int fails = 0;
#define CHECK(cond, name, val) do { \
    if (!(cond)) { fails++; printf("FAIL %s: %d\n", name, val); } \
    else printf("ok   %s: %d\n", name, val); } while (0)

/* Push one mock frame through the public API and drain the ring like the
 * edge task does (minus the watchdog yields). */
static void pump(const uint8_t *iq)
{
    g_clock_us += FRAME_STEP_US;
    assert(edge_enqueue_csi(iq, MOCK_IQ_LEN, -45, 6));
    edge_ring_slot_t slot;
    while (ring_pop(&slot)) {
        process_frame(&slot);
    }
}

int main(void)
{
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    static uint8_t iq[MOCK_IQ_LEN];

    /* Scene Q1: empty 0-1299 (calibration), breathing person 1300-2599.
     * Eval on frames 1600-2599 (person settled): presence_amp >= 85%. */
    int pres = 0, conf = 0;
    for (int i = 0; i < 2600; i++) {
        int person = i >= 1300;
        float breathing = 2.0f * M_PI * 0.25f * 0.05f * (float)i; /* 0.25 Hz @20 Hz */
        generate_person_iq(iq, 2.5f, breathing, person, LAMBDA_CH6);
        pump(iq);
        if (i >= 1600) {
            if (edge_get_presence_amp()) pres++;
            if (edge_get_presence_confirmed()) conf++;
        }
    }
    printf("Q1 qemu-path weak mock: presence_amp %d/1000 confirmed %d/1000 "
           "snr=%.2f inferred_fs=%.2f Hz ring_drops=%lu\n",
           pres, conf, edge_get_amp_band_snr(), edge_get_sample_rate_hz(),
           (unsigned long)s_ring_drops);
    CHECK(s_ring_drops == 0, "Q1 no ring drops", (int)s_ring_drops);
    CHECK(pres >= 850, "Q1 presence >= 85%%", pres);
    CHECK(conf >= 850, "Q1 confirmed >= 85%%", conf);
    float fs = edge_get_sample_rate_hz();
    CHECK(fs > 15.0f && fs < 25.0f, "Q1 inferred fs ~20 Hz", (int)fs);

    /* Scene Q2: empty all the way -> no false presence through the ring. */
    assert(edge_processing_init(&config) == ESP_OK);
    g_clock_us = 0;
    int false_frames = 0;
    for (int i = 0; i < 2600; i++) {
        generate_person_iq(iq, 0.0f, 0.0f, false, LAMBDA_CH6);
        pump(iq);
        if (i >= 1600 && edge_get_presence_amp()) false_frames++;
    }
    printf("Q2 empty via ring: false %d/1000 drops=%lu\n",
           false_frames, (unsigned long)s_ring_drops);
    CHECK(false_frames == 0, "Q2 empty == 0", false_frames);

    if (fails) { printf("FAILURES: %d\n", fails); return 1; }
    printf("PASS: weak-path mock through edge_enqueue_csi -> ring -> DSP\n");
    return 0;
}
