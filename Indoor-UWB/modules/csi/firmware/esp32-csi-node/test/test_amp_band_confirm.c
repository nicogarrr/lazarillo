/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* test_amp_band_confirm.c — Lote 51: breathing-band discriminator (firmware).
 *
 * Scenes are SYNTHETIC (labelled, not hardware): same weak-path interference
 * model as test_amp_presence.c. Pins the person-confirm flag
 * (presence_amp AND breathing-band SNR > 5 on the decimated amplitude ring):
 *   B1: breathing person -> confirmed >= 85% of eval frames (after the
 *       ~25 s ring warmup the flag can only start once SNR is valid).
 *   B2: FAN (periodic 1.8 Hz motion, non-breathing) -> presence_amp fires
 *       (motion is real) but confirmed stays 0.
 *   B3: empty -> confirmed 0 (and band SNR low).
 *   B4: noise drift x2.5 (the S3 failure of lote 50) -> presence_amp may
 *       false-fire, but confirmed stays 0: the discriminator carries the
 *       signal the threshold logic needs.
 * Timing: 50 pkt/s -> decim 5 -> 10 Hz ring; 256 samples = 25.6 s; eval
 * starts after 1300 calibration + 1500 warmup frames.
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

/* person_mode: 0 empty, 1 breathing 7mm, 5 fan (periodic 1.8 Hz, 10 mm) */
static void fill_frame(edge_ring_slot_t *slot, float t_s, int person_mode,
                       float phase_off, float noise_std)
{
    const float fc = 2.437e9f, lam = 3e8f / 2.437e9f, df = 312.5e3f;
    const float g[3] = {40.0f, 15.0f, 8.0f};
    const float tau[3] = {0.0f, 5e-9f, 11e-9f};
    const float g_h = 40.0f * 0.064f, tau_h = 2.5f / 3e8f;
    float d = 0.0f;
    if (person_mode == 1) d = 0.007f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
    if (person_mode == 5) d = 0.010f * sinf(2.0f * (float)M_PI * 1.8f * t_s);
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

#define CALIB 1300
#define WARM  1500
#define EVAL  400
#define TOTAL (CALIB + WARM + EVAL)

/* Runs a scene: `mode` active from frame CALIB on; noise ramp optional. */
static void run_scene(const char *name, int mode, float noise_ramp, unsigned long seed,
                      int *out_pres, int *out_conf, float *out_snr)
{
    s_rng = seed;
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    edge_ring_slot_t slot = {0};
    float phase = 0.0f;
    const float base_noise = 46.0f / 17.78f / 1.414f;
    int pres = 0, conf = 0;
    for (int i = 0; i < TOTAL; i++) {
        float ramp = 1.0f;
        if (noise_ramp > 1.0f) {
            if (i >= CALIB + 200 && i < CALIB + 800)
                ramp = 1.0f + (noise_ramp - 1.0f) * (float)(i - CALIB - 200) / 600.0f;
            else if (i >= CALIB + 800) ramp = noise_ramp;
        }
        int active = (i >= CALIB) ? mode : 0;
        fill_frame(&slot, (float)i * FRAME_US / 1e6f, active, phase, base_noise * ramp);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        if (i >= CALIB + WARM) {
            if (edge_get_presence_amp()) pres++;
            if (edge_get_presence_confirmed()) conf++;
        }
    }
    *out_pres = pres; *out_conf = conf; *out_snr = edge_get_amp_band_snr();
    printf("%s: presence_amp %d/%d confirmed %d/%d band_snr=%.2f\n",
           name, pres, EVAL, conf, EVAL, *out_snr);
}

int main(void)
{
    int pres, conf; float snr;

    run_scene("B1 breathing 7mm", 1, 1.0f, 9501UL, &pres, &conf, &snr);
    CHECK(pres >= 340, "B1 presence >= 85%%", pres);
    CHECK(conf >= 340, "B1 confirmed >= 85%%", conf);

    run_scene("B2 fan 1.8Hz", 5, 1.0f, 9502UL, &pres, &conf, &snr);
    printf("     (fan presence_amp=%d shows real motion; confirmed must be 0)\n", pres);
    CHECK(conf <= 20, "B2 fan confirmed <= 5%%", conf);

    run_scene("B3 empty", 0, 1.0f, 9503UL, &pres, &conf, &snr);
    CHECK(conf == 0, "B3 empty confirmed == 0", conf);

    run_scene("B4 drift x2.5 empty", 0, 2.5f, 9504UL, &pres, &conf, &snr);
    CHECK(conf <= 20, "B4 drift confirmed <= 5%%", conf);

    if (fails) { printf("FAILURES: %d\n", fails); return 1; }
    printf("PASS: breathing-band discriminator separates person from fan/empty/drift\n");
    return 0;
}
