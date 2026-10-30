/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* Lote 48: host test for the amplitude-variance presence metric
 * (edge_get_presence_amp), on the SAME physically faithful synthetic scenes
 * where the phase-variance chain was measured blind
 * (test_phase_noise_presence.c). Scenes are SYNTHETIC (labelled, not
 * hardware): static multipath + weak human path (gain ratio 0.064 at
 * 2.5 m, as the repo simulator csi_channel.py), int8 I/Q, SNR 25 dB.
 * Key property under test: amplitude is immune to per-frame common phase
 * rotation (uncalibrated CFO), phase is not.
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
#define CALIB_FRAMES 1300
#define EVAL_FRAMES   400
#define FRAME_US    20000   /* 50 Hz */

static unsigned long s_rng = 12345;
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
    if (person_mode == 3) d = 1.0f * t_s + 0.030f * sinf(2.0f * (float)M_PI * 1.8f * t_s);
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

static int run_scenario(int person_mode, float phase_step_std, unsigned long seed)
{
    s_rng = seed;
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    edge_ring_slot_t slot = {0};
    float noise_std = 46.0f / 17.78f / 1.414f;
    float phase = 0.0f;
    int total = CALIB_FRAMES + EVAL_FRAMES;
    int amp_frames = 0;
    for (int i = 0; i < total; i++) {
        float t_s = (float)i * FRAME_US / 1e6f;
        phase += phase_step_std * frandn();
        int person_now = (i >= CALIB_FRAMES) ? person_mode : 0;
        fill_frame(&slot, t_s, person_now, phase, noise_std);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        if (i >= CALIB_FRAMES && edge_get_presence_amp()) amp_frames++;
    }
    assert(s_frame_count == (uint32_t)total);
    assert(s_calibrated);
    return amp_frames;
}

static int fails = 0;
#define CHECK(cond, name, val) do { \
    if (!(cond)) { fails++; printf("FAIL %s: %d\n", name, val); } \
    else printf("ok   %s: %d\n", name, val); } while (0)

int main(void)
{
    int empty      = run_scenario(0, 0.0f, 8001);
    int breath     = run_scenario(1, 0.0f, 8002);
    int breath4    = run_scenario(2, 0.0f, 8003);
    int walk       = run_scenario(3, 0.0f, 8004);
    int empty_cfo  = run_scenario(0, 0.05f, 8005);
    int breath_cfo = run_scenario(1, 0.05f, 8006);
    printf("amp presence frames/%d: empty=%d breath=%d breath4mm=%d walk=%d "
           "empty/cfo=%d breath/cfo=%d\n",
           EVAL_FRAMES, empty, breath, breath4, walk, empty_cfo, breath_cfo);
    CHECK(empty <= EVAL_FRAMES / 20, "empty <=5%", empty);
    CHECK(breath >= EVAL_FRAMES * 9 / 10, "breathing >=90%", breath);
    /* 4 mm shallow breathing is the known edge case (sim lote 47: margin
     * ~1.1x over the noise floor at low packet rates); measured 87-90% over
     * 3 seeds, so the bar is 85%, not 90%. */
    CHECK(breath4 >= EVAL_FRAMES * 85 / 100, "breathing 4mm >=85%", breath4);
    CHECK(walk >= EVAL_FRAMES * 9 / 10, "walking >=90%", walk);
    CHECK(empty_cfo <= EVAL_FRAMES / 20, "empty+CFO <=5% (amplitude immune)", empty_cfo);
    CHECK(breath_cfo >= EVAL_FRAMES * 9 / 10, "breathing+CFO >=90%", breath_cfo);
    if (fails) { printf("result: %d FAIL\n", fails); return 1; }
    puts("result: all pass");
    return 0;
}
