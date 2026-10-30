/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* test_amp_drift_recal.c — Lote 52 (OPT-IN, EDGE_AMP_RECAL_BAND_GATE=1):
 * drift recovery using the breathing-band discriminator.
 *
 * Scene SYNTHETIC (labelled, not hardware), same weak-path model as
 * test_amp_presence.c. The lote-50 S3 limit: noise floor rising x2.5 with
 * an empty room false-fires presence_amp forever, because a threshold
 * RAISE is blocked while presence is asserted. With the band gate the
 * raise is allowed when the (valid) band SNR says "not a person".
 *
 *   D1: empty calib, drift x2.5 ramp, long empty -> presence_amp must
 *       CLEAR (<= 20% false in the last eval window) and the threshold
 *       must have risen.
 *   D2: breathing 7mm person throughout eval -> confirmed stays high and
 *       the threshold must NOT ratchet against the person (band SNR high).
 * Timing: 50 pkt/s; band SNR valid after ~25 s of decimated ring, so the
 * drift ramp starts at frame 1300 and eval runs late (frames 3600-4000).
 */
#define _USE_MATH_DEFINES
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define TickType_t unsigned
#define portNUM_PROCESSORS 2
#define EDGE_AMP_RECAL_BAND_GATE 1
#include "../main/edge_processing.c"
#include <assert.h>
#include <stdio.h>

nvs_config_t g_nvs_config;
uint8_t csi_collector_get_node_id(void) { return 1; }

#define N_SC 52
#define FRAME_US 20000

static unsigned long s_rng = 42;
static float frandn(void)
{
    float u1 = ((s_rng = s_rng * 6364136223846793005UL + 1442695040888963407UL) >> 33) / (float)(1UL << 31);
    float u2 = ((s_rng = s_rng * 6364136223846793005UL + 1442695040888963407UL) >> 33) / (float)(1UL << 31);
    if (u1 < 1e-9f) u1 = 1e-9f;
    return sqrtf(-2.0f * logf(u1)) * cosf(2.0f * (float)M_PI * u2);
}

static void fill_frame(edge_ring_slot_t *slot, float t_s, int person_mode,
                       float phase_off, float noise_std)
{
    const float fc = 2.437e9f, lam = 3e8f / 2.437e9f, df = 312.5e3f;
    const float g[3] = {40.0f, 15.0f, 8.0f};
    const float tau[3] = {0.0f, 5e-9f, 11e-9f};
    const float g_h = 40.0f * 0.064f, tau_h = 2.5f / 3e8f;
    float d = 0.0f;
    if (person_mode == 1) d = 0.007f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
    for (int k = 0; k < N_SC; k++) {
        float fk = fc + (k - N_SC / 2) * df;
        float re = 0.0f, im = 0.0f;
        for (int p = 0; p < 3; p++) {
            float ph = -2.0f * (float)M_PI * fk * tau[p];
            re += g[p] * cosf(ph); im += g[p] * sinf(ph);
        }
        if (person_mode) {
            float ph = -2.0f * (float)M_PI * fk * tau_h - 4.0f * (float)M_PI * d / lam;
            re += g_h * cosf(ph); im += g_h * sinf(ph);
        }
        float re2 = re * cosf(phase_off) - im * sinf(phase_off);
        float im2 = re * sinf(phase_off) + im * cosf(phase_off);
        re2 += noise_std * frandn(); im2 += noise_std * frandn();
        if (re2 > 127) re2 = 127; if (re2 < -128) re2 = -128;
        if (im2 > 127) im2 = 127; if (im2 < -128) im2 = -128;
        slot->iq_data[k * 2] = (uint8_t)(int8_t)re2;
        slot->iq_data[k * 2 + 1] = (uint8_t)(int8_t)im2;
    }
    slot->iq_len = N_SC * 2;
    slot->rssi = -45;
}

static int fails = 0;
#define CHECK(cond, name, val) do { \
    if (!(cond)) { fails++; printf("FAIL %s: %d\n", name, val); } \
    else printf("ok   %s: %d\n", name, val); } while (0)

int main(void)
{
    const float base_noise = 46.0f / 17.78f / 1.414f;
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    edge_ring_slot_t slot = {0};
    float phase = 0.0f;
    const int TOTAL = 5200, EVAL0 = 4800;

    /* D1: empty + drift x2.5 (ramp frames 1500-2100, after band is valid). */
    s_rng = 9701UL;
    assert(edge_processing_init(&config) == ESP_OK);
    int late_false = 0;
    float thr_pre = 0.0f, thr_late = 0.0f;
    for (int i = 0; i < TOTAL; i++) {
        float ramp = 1.0f;
        if (i >= 1500 && i < 2100) ramp = 1.0f + 1.5f * (float)(i - 1500) / 600.0f;
        else if (i >= 2100) ramp = 2.5f;
        fill_frame(&slot, (float)i * FRAME_US / 1e6f, 0, phase, base_noise * ramp);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        if (i == 1499) thr_pre = edge_get_amp_threshold();
        if (i >= EVAL0) { if (edge_get_presence_amp()) late_false++; thr_late = edge_get_amp_threshold(); }
    }
    printf("D1 drift x2.5 empty: thr %.3e -> %.3e; late false %d/%d; snr=%.2f\n",
           thr_pre, thr_late, late_false, TOTAL - EVAL0, edge_get_amp_band_snr());
    CHECK(thr_late > thr_pre * 1.5f, "D1 threshold rose", (int)(thr_late / (thr_pre + 1e-30f) * 100));
    CHECK(late_false <= (TOTAL - EVAL0) / 5, "D1 late false <= 20%%", late_false);

    /* D2: breathing person from frame 1300 on; threshold must not ratchet
     * up against them (band SNR stays high). */
    s_rng = 9702UL;
    assert(edge_processing_init(&config) == ESP_OK);
    int pres = 0, conf = 0;
    float thr_p0 = 0.0f, thr_p1 = 0.0f;
    for (int i = 0; i < TOTAL; i++) {
        int person = i >= 1300 ? 1 : 0;
        fill_frame(&slot, (float)i * FRAME_US / 1e6f, person, phase, base_noise);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        if (i == 1499) thr_p0 = edge_get_amp_threshold();
        if (i >= EVAL0) {
            if (edge_get_presence_amp()) pres++;
            if (edge_get_presence_confirmed()) conf++;
            thr_p1 = edge_get_amp_threshold();
        }
    }
    printf("D2 breathing person: presence %d/%d confirmed %d/%d thr %.3e -> %.3e snr=%.2f\n",
           pres, TOTAL - EVAL0, conf, TOTAL - EVAL0, thr_p0, thr_p1,
           edge_get_amp_band_snr());
    CHECK(pres >= (TOTAL - EVAL0) * 85 / 100, "D2 presence >= 85%%", pres);
    CHECK(conf >= (TOTAL - EVAL0) * 85 / 100, "D2 confirmed >= 85%%", conf);
    CHECK(thr_p1 < thr_p0 * 3.0f, "D2 no ratchet against person", (int)(thr_p1 / (thr_p0 + 1e-30f) * 100));

    if (fails) { printf("FAILURES: %d\n", fails); return 1; }
    printf("PASS: band-gated raise recovers from drift and never masks a person\n");
    return 0;
}
