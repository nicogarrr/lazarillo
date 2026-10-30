/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* SYNTHETIC host characterization: presence detection (production
 * edge_processing.c) on an empty room vs a breathing person, with and
 * without per-packet phase rotation (CFO-style, ESP32 phase is not
 * calibrated). Mirrors the simulator scenarios of
 * Indoor-UWB/tests/csi_sim/fusion_csi_confirm.py section I so sim and
 * firmware numbers are directly comparable.
 *
 * Lazarillo lote 47: the simulator replication of the phase-variance
 * presence chain did not separate empty from person; this test runs the
 * REAL production DSP on the equivalent synthetic I/Q to confirm or
 * refute that divergence. It asserts only structural invariants and
 * PRINTS the measured presence-frame rates: the numbers are the result.
 *
 * Model (same as csi_channel.py): H_k(t) = sum_p g_p exp(-j 2pi f_k tau_p)
 * exp(-j 4 pi d_p(t)/lambda) + thermal noise; 52 subcarriers, 312.5 kHz
 * spacing, fc 2.437 GHz, SNR 25 dB, 50 pkt/s. Person: breathing 7 mm at
 * 0.25 Hz on a path at 2.5 m (gain ratio 0.064 vs LOS, as the sim).
 * Phase noise: per-frame common rotation, random walk with step sigma.
 */
#define _USE_MATH_DEFINES
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define TickType_t unsigned
#define portNUM_PROCESSORS 2
#include "../main/edge_processing.c"
#include <assert.h>
#include <math.h>
#include <stdio.h>

nvs_config_t g_nvs_config;
uint8_t csi_collector_get_node_id(void) { return 1; }

#define N_SC        52
#define CALIB_FRAMES 1300   /* firmware calibrates on the first 1200 */
#define EVAL_FRAMES   400
#define FRAME_US    20000   /* 50 Hz */

static unsigned long s_rng = 12345;
static float frandn(void)  /* Box-Muller, mean 0 var 1 */
{
    float u1 = ((s_rng = s_rng * 6364136223846793005UL + 1442695040888963407UL) >> 33) / (float)(1UL << 31);
    float u2 = ((s_rng = s_rng * 6364136223846793005UL + 1442695040888963407UL) >> 33) / (float)(1UL << 31);
    if (u1 < 1e-9f) u1 = 1e-9f;
    return sqrtf(-2.0f * logf(u1)) * cosf(2.0f * (float)M_PI * u2);
}

/* Scene: 3 static paths + optional breathing path. Gains in int8 scale. */
/* person_mode: 0=none, 1=breathing 7mm@0.25Hz (weak-path interference),
 * 2=fidget 15mm@0.4Hz, 3=walking 1 m/s + bob 30mm@1.8Hz,
 * 4=MOCK-COMPAT: mock_csi.c model (direct additive 0.3 rad phase swing,
 * gaussian spatial profile, A_PERSON/A_BASE=50% amplitude bump) */
static void fill_frame(edge_ring_slot_t *slot, float t_s, int person_mode,
                       float phase_off, float noise_std)
{
    const float fc = 2.437e9f, lam = 3e8f / 2.437e9f, df = 312.5e3f;
    const float g[3] = {40.0f, 15.0f, 8.0f};
    const float tau[3] = {0.0f, 5e-9f, 11e-9f};
    const float g_h = 40.0f * 0.064f, tau_h = 2.5f / 3e8f;
    float d = 0.0f;
    if (person_mode == 1) d = 0.007f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
    if (person_mode == 2) d = 0.015f * (sinf(2.0f * (float)M_PI * 0.4f * t_s)
                                        + 0.5f * sinf(2.0f * (float)M_PI * 1.08f * t_s));
    if (person_mode == 3) d = 1.0f * t_s + 0.030f * sinf(2.0f * (float)M_PI * 1.8f * t_s);
    float mock_ph = (person_mode == 4) ? 0.3f * sinf(2.0f * (float)M_PI * 0.25f * t_s) : 0.0f;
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
        if (person_mode == 4) {
            float dx = (float)(k - N_SC / 2);
            float gauss = expf(-dx * dx / (2.0f * 8.0f * 8.0f));
            re *= 1.0f + 0.5f * gauss; im *= 1.0f + 0.5f * gauss;
            float ph0 = atan2f(im, re) + mock_ph * gauss;
            float a = hypotf(re, im);
            re = a * cosf(ph0); im = a * sinf(ph0);
        }
        /* per-frame common phase rotation (uncalibrated CFO) */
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

/* Run one scenario; return presence-asserted frame count in eval window. */
static int run_scenario(int person_mode, float phase_step_std, unsigned long seed)
{
    s_rng = seed;
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    edge_ring_slot_t slot = {0};
    /* thermal noise: signal rms ~46 -> 25 dB SNR -> std per component ~1.8 */
    float noise_std = 46.0f / 17.78f / 1.414f;
    float phase = 0.0f;
    int total = CALIB_FRAMES + EVAL_FRAMES;
    int presence_frames = 0;
    for (int i = 0; i < total; i++) {
        float t_s = (float)i * FRAME_US / 1e6f;
        phase += phase_step_std * frandn();
        /* calibration always on empty room (deployment requirement) */
        int person_now = (i >= CALIB_FRAMES) ? person_mode : 0;
        fill_frame(&slot, t_s, person_now, phase, noise_std);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        if (i >= CALIB_FRAMES && s_presence_detected) presence_frames++;
    }
    assert(s_frame_count == (uint32_t)total);
    assert(s_calibrated);
    return presence_frames;
}

int main(void)
{
    int r[7];
    r[0] = run_scenario(0, 0.0f, 7001);   /* empty, clean phase */
    r[1] = run_scenario(1, 0.0f, 7002);   /* breathing, clean phase */
    r[2] = run_scenario(0, 0.05f, 7003);  /* empty, CFO walk 0.05 rad/frame */
    r[3] = run_scenario(1, 0.05f, 7004);  /* breathing, CFO walk 0.05 */
    r[4] = run_scenario(2, 0.0f, 7005);   /* fidget 15 mm, clean (control) */
    r[5] = run_scenario(3, 0.0f, 7006);   /* walking, clean (control) */
    r[6] = run_scenario(4, 0.0f, 7007);   /* mock_csi.c model (cross-check) */
    printf("presence frames in eval (%d): empty=%d breathing=%d fidget=%d walking=%d "
           "mockmodel=%d empty/cfo=%d breathing/cfo=%d\n",
           EVAL_FRAMES, r[0], r[1], r[4], r[5], r[6], r[2], r[3]);
    /* Structural invariants only: the separation numbers above ARE the
     * characterization result (see fusion_firmware_vs_sim.txt point 5). */
    puts("PASS: phase-noise presence characterization ran on production DSP");
    return 0;
}
