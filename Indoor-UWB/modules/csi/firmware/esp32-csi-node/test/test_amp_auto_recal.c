/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* test_amp_auto_recal.c — Lote 50: automatic amplitude-threshold recalibration.
 *
 * Scenes are SYNTHETIC (labelled, not hardware): same weak-path interference
 * model as test_amp_presence.c (3 static paths + weak human path, gain ratio
 * 0.064 at 2.5 m, per the repo simulator csi_channel.py).
 *
 * What is pinned (EDGE_AMP_AUTO_RECAL=1, the default):
 *   S1a: empty room after calibration -> 0 false presence frames.
 *   S1b: breathing person after empty calibration -> >= 85% detected.
 *   S2 : BOOT WITH PERSON during calibration (baseline inflated), person
 *        leaves, person returns -> the returned person IS detected (>= 85%
 *        of the last 400 frames). With EDGE_AMP_AUTO_RECAL=0 the same scene
 *        detects ~0 (printed as contrast by the A/B binary).
 *   S4 : long empty run -> no recalibration flapping (< 1% false).
 * Characterized, NOT asserted (documented limit):
 *   S3 : noise floor rising x2.5 while empty -> false presence is expected
 *        during/after the ramp; upward adaptation is blocked while presence
 *        is asserted so a real person can never mask themselves. Telling
 *        drift from a person needs the breathing-band discriminator.
 */
#define _USE_MATH_DEFINES
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define TickType_t unsigned
#define portNUM_PROCESSORS 2
#include "../main/edge_processing.c"
#include <assert.h>
#include <stdio.h>

nvs_config_t g_nvs_config;
uint8_t csi_collector_get_node_id(void) { return 1; }

#define N_SC 52
#define FRAME_US 20000  /* 50 Hz */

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
    if (person_mode == 2) d = 0.004f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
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

static void feed(edge_ring_slot_t *slot, int i, int person_mode, float noise_std, float *phase)
{
    fill_frame(slot, (float)i * FRAME_US / 1e6f, person_mode, *phase, noise_std);
    slot->timestamp_us = (uint64_t)(i + 1) * FRAME_US;
    process_frame(slot);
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
    int cnt;

    /* S1a: empty 1700 frames; eval last 400 -> 0 false. */
    s_rng = 9001UL;
    assert(edge_processing_init(&config) == ESP_OK);
    cnt = 0;
    for (int i = 0; i < 1700; i++) {
        feed(&slot, i, 0, base_noise, &phase);
        if (i >= 1300 && edge_get_presence_amp()) cnt++;
    }
    printf("S1a empty post-calib false frames: %d/400 (thr=%.3e floor=%.3e)\n",
           cnt, edge_get_amp_threshold(), edge_get_amp_floor());
    CHECK(cnt == 0, "S1a empty == 0", cnt);

    /* S1b: empty 1300, breathing 400 -> >= 340. */
    s_rng = 9002UL;
    assert(edge_processing_init(&config) == ESP_OK);
    cnt = 0;
    for (int i = 0; i < 1700; i++) {
        feed(&slot, i, i >= 1300 ? 1 : 0, base_noise, &phase);
        if (i >= 1300 && edge_get_presence_amp()) cnt++;
    }
    printf("S1b breathing post-calib: %d/400\n", cnt);
    CHECK(cnt >= 340, "S1b breathing >= 85%%", cnt);

    /* S2: BOOT WITH PERSON through the WHOLE calibration window
     * (0-1200), empty 1200-1850 (13 s quiet gap), person returns 1850-2400,
     * eval last 400. Recalibration must recover the inflated baseline
     * during the quiet gap. */
    s_rng = 9003UL;
    assert(edge_processing_init(&config) == ESP_OK);
    int gap_false = 0, ret_cnt = 0;
    float thr_boot_end = 0.0f, thr_gap_end = 0.0f;
    for (int i = 0; i < 2400; i++) {
        int person = (i < 1200) ? 1 : (i >= 1850 ? 1 : 0);
        feed(&slot, i, person, base_noise, &phase);
        if (i == 1200) thr_boot_end = edge_get_amp_threshold();
        if (i >= 1200 && i < 1850 && edge_get_presence_amp()) gap_false++;
        if (i == 1849) thr_gap_end = edge_get_amp_threshold();
        if (i >= 2000 && edge_get_presence_amp()) ret_cnt++;
    }
    printf("S2 boot-occupied: thr after calib=%.3e -> after quiet gap=%.3e; "
           "gap false=%d/650; returned person %d/400\n",
           thr_boot_end, thr_gap_end, gap_false, ret_cnt);
#if EDGE_AMP_AUTO_RECAL
    CHECK(thr_boot_end > 0.0f && thr_gap_end < thr_boot_end * 0.5f,
          "S2 threshold recovered", (int)(thr_gap_end / (thr_boot_end + 1e-30f) * 100));
    CHECK(ret_cnt >= 340, "S2 returned person >= 85%%", ret_cnt);
#else
    CHECK(thr_gap_end == thr_boot_end && ret_cnt == 0,
          "S2 static threshold remains fixed (A/B contrast)", ret_cnt);
    printf("S2 contrast (EDGE_AMP_AUTO_RECAL=0): returned person %d/400\n", ret_cnt);
#endif

    /* S3: noise floor ramp x2.5 over frames 200-800, empty until 1300,
     * breathing 1300-1700. CHARACTERIZATION ONLY (documented limit). */
    s_rng = 9004UL;
    assert(edge_processing_init(&config) == ESP_OK);
    int drift_false = 0, person_after = 0;
    for (int i = 0; i < 1700; i++) {
        float ramp = 1.0f;
        if (i >= 200 && i < 800) ramp = 1.0f + 1.5f * (float)(i - 200) / 600.0f;
        else if (i >= 800) ramp = 2.5f;
        int person = i >= 1300 ? 1 : 0;
        feed(&slot, i, person, base_noise * ramp, &phase);
        if (i >= 900 && i < 1300 && edge_get_presence_amp()) drift_false++;
        if (i >= 1300 && edge_get_presence_amp()) person_after++;
    }
    printf("S3 drift x2.5 (characterization, no assert): false %d/400 post-ramp empty; "
           "person after drift %d/400\n", drift_false, person_after);

    /* S4: long empty 3000 frames; eval last 1000 -> < 1% false (no flapping). */
    s_rng = 9005UL;
    assert(edge_processing_init(&config) == ESP_OK);
    cnt = 0;
    for (int i = 0; i < 3000; i++) {
        feed(&slot, i, 0, base_noise, &phase);
        if (i >= 2000 && edge_get_presence_amp()) cnt++;
    }
    printf("S4 long empty: %d/1000 false\n", cnt);
    CHECK(cnt <= 10, "S4 long empty <= 1%%", cnt);

    if (fails) { printf("FAILURES: %d\n", fails); return 1; }
    printf("PASS: automatic amplitude-threshold recalibration behaves as designed\n");
    return 0;
}
