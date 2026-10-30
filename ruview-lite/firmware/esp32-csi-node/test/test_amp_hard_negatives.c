#undef NDEBUG /* Host assertions must remain active. */
/* test_amp_hard_negatives.c — Lote 54: hard negatives for the amplitude
 * presence metric (steps 3b/9b) and the breathing-band confirmation (9d).
 *
 * Scenes are SYNTHETIC (labelled, not hardware): same weak-path interference
 * model and noise level as test_amp_band_confirm.c (lote 51) so the numbers
 * are directly comparable. The pilot asked for negatives harder than the
 * lote-51 fan/empty/drift set:
 *   N0: on-path breathing person -> REGRESSION: published presence must stay
 *       intact (presence_amp and confirmed >= 85% of eval frames).
 *   N1: resting cat (0.5 Hz, 2.5 mm chest) -> the rate sits ONE Goertzel
 *       neighbour (0.55 Hz) above the human band edge (0.45 Hz): hardest
 *       pet case for the band discriminator.
 *   N2: small dog (0.7 Hz, 2 mm) -> clearly above the band.
 *   N3: pet walk bursts (3 s walking at 0.3 m/s every 10 s, otherwise
 *       still) -> real motion, no sustained breathing periodicity.
 *   N4: static breathing person OFF the link path (gain x0.16, ~5 m
 *       equivalent, like the lote-25 4-6 m LOS edge) -> confirmation must
 *       not claim a person the UWB link cannot see.
 *   N5: geometry change mid-scene (a clutter path changes: furniture/door
 *       moved, NO person) -> transient motion is real at the step, but
 *       confirmed must stay 0 and auto-recal must absorb the new floor.
 *   N6: geometry change WITH the person present -> published presence must
 *       survive a furniture move (no permanent loss of confirmation).
 *
 * Timing identical to lote 51: 50 pkt/s -> decim 5 -> 10 Hz ring;
 * 256 samples = 25.6 s; eval after 1300 calibration + 1500 warmup frames.
 * Nothing here changes firmware logic or defaults: EDGE_AMP_RECAL_BAND_GATE
 * stays 0 (lote 52 opt-in untouched).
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

/* scene_mode: 0 empty, 1 breathing 7mm 0.25 Hz (person, on-path),
 *             6 cat 0.5 Hz 2.5 mm, 7 small dog 0.7 Hz 2 mm,
 *             8 walk bursts 0.3 m/s 3s-on/7s-off, 9 off-path breathing
 * geo_step:   0 none, 1 clutter change active (applied from a frame on) */
static void fill_frame(edge_ring_slot_t *slot, float t_s, int scene_mode,
                       int geo_step, float phase_off, float noise_std)
{
    const float fc = 2.437e9f, lam = 3e8f / 2.437e9f, df = 312.5e3f;
    /* Static clutter: same 3 paths as lote 51; geo_step perturbs path 2
     * (gain 15 -> 19.5, delay 5 -> 7 ns) as a furniture/door change. */
    float g[3] = {40.0f, 15.0f, 8.0f};
    float tau[3] = {0.0f, 5e-9f, 11e-9f};
    if (geo_step) { g[1] = 19.5f; tau[1] = 7e-9f; }
    float g_h = 40.0f * 0.064f, tau_h = 2.5f / 3e8f;
    float d = 0.0f;
    int moving = (scene_mode != 0);
    if (scene_mode == 1) d = 0.007f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
    if (scene_mode == 6) d = 0.0025f * sinf(2.0f * (float)M_PI * 0.50f * t_s);
    if (scene_mode == 7) d = 0.0020f * sinf(2.0f * (float)M_PI * 0.70f * t_s);
    if (scene_mode == 8) {
        /* walk bursts: 3 s moving every 10 s cycle; torso bobs 30 mm 1.8 Hz */
        float cyc = fmodf(t_s, 10.0f);
        if (cyc < 3.0f) {
            float bt = cyc;
            d = 0.30f * bt + 0.030f * sinf(2.0f * (float)M_PI * 1.8f * bt);
        } else {
            d = 0.30f * 3.0f;  /* stays where it stopped until the next burst */
        }
    }
    if (scene_mode == 9) {
        g_h = 40.0f * 0.064f * 0.16f;   /* off-path: ~5 m LOS equivalent gain */
        tau_h = 5.0f / 3e8f;
        d = 0.007f * sinf(2.0f * (float)M_PI * 0.25f * t_s);
    }
    for (int k = 0; k < N_SC; k++) {
        float fk = fc + (k - N_SC / 2) * df;
        float re = 0.0f, im = 0.0f;
        for (int p = 0; p < 3; p++) {
            float ph = -2.0f * (float)M_PI * fk * tau[p];
            re += g[p] * cosf(ph); im += g[p] * sinf(ph);
        }
        if (moving) {
            float ph = -2.0f * (float)M_PI * fk * tau_h - 4.0f * (float)M_PI * d / lam;
            re += g_h * cosf(ph); im += g_h * sinf(ph);
        }
        float re2 = re * cosf(phase_off) - im * sinf(phase_off);
        float im2 = re * sinf(phase_off) + im * cosf(phase_off);
        re2 += noise_std * frandn(); im2 += noise_std * frandn();
        if (re2 > 127) re2 = 127;
        if (re2 < -128) re2 = -128;
        if (im2 > 127) im2 = 127;
        if (im2 < -128) im2 = -128;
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

/* Runs a scene: scene_mode active from frame CALIB on; if geo_at >= 0 the
 * clutter step applies from that frame on. Counts presence/confirmed over
 * the FIRST EVAL frames after warmup and over the LAST EVAL frames of the
 * span (eval_span >= EVAL), so a scene can show both the transient right
 * after a geometry step and the settled state after the 25.6 s band ring
 * (2560 frames) has flushed. */
static void run_scene(const char *name, int mode, int geo_at, unsigned long seed,
                      int eval_span, int *pres_f, int *conf_f, int *pres_l, int *conf_l,
                      float *out_snr)
{
    s_rng = seed;
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    edge_ring_slot_t slot = {0};
    float phase = 0.0f;
    const float base_noise = 46.0f / 17.78f / 1.414f;
    int total = CALIB + WARM + eval_span;
    int pf = 0, cf = 0, pl = 0, cl = 0;
    for (int i = 0; i < total; i++) {
        int active = (i >= CALIB) ? mode : 0;
        int geo = (geo_at >= 0 && i >= geo_at) ? 1 : 0;
        fill_frame(&slot, (float)i * FRAME_US / 1e6f, active, geo, phase, base_noise);
        slot.timestamp_us = (uint64_t)(i + 1) * FRAME_US;
        process_frame(&slot);
        int e = i - (CALIB + WARM);
        if (e >= 0 && e < EVAL) {
            if (edge_get_presence_amp()) pf++;
            if (edge_get_presence_confirmed()) cf++;
        }
        if (e >= eval_span - EVAL) {
            if (edge_get_presence_amp()) pl++;
            if (edge_get_presence_confirmed()) cl++;
        }
    }
    *pres_f = pf; *conf_f = cf; *pres_l = pl; *conf_l = cl;
    *out_snr = edge_get_amp_band_snr();
    printf("%s: first%d presence %d confirmed %d | last%d presence %d confirmed %d | band_snr=%.2f\n",
           name, EVAL, pf, cf, EVAL, pl, cl, *out_snr);
}

int main(void)
{
    int pf, cf, pl, cl; float snr;

    /* N0 regression: on-path breathing person keeps published presence. */
    run_scene("N0 person 7mm 0.25Hz (regression)", 1, -1, 9601UL, EVAL, &pf, &cf, &pl, &cl, &snr);
    CHECK(pf >= 340, "N0 presence >= 85%%", pf);
    CHECK(cf >= 340, "N0 confirmed >= 85%%", cf);

    /* N1 cat at 0.5 Hz: nearest neighbour above the band. Motion is real
     * (presence fires) but the confirmation must not call it a person. */
    run_scene("N1 cat 0.5Hz 2.5mm", 6, -1, 9602UL, EVAL, &pf, &cf, &pl, &cl, &snr);
    CHECK(cf <= 20, "N1 cat confirmed <= 5%%", cf);

    /* N2 small dog at 0.7 Hz: clearly out of band. */
    run_scene("N2 dog 0.7Hz 2mm", 7, -1, 9603UL, EVAL, &pf, &cf, &pl, &cl, &snr);
    CHECK(cf <= 20, "N2 dog confirmed <= 5%%", cf);

    /* N3 walk bursts: real motion, no sustained breathing periodicity. */
    run_scene("N3 walk bursts 0.3m/s", 8, -1, 9604UL, EVAL, &pf, &cf, &pl, &cl, &snr);
    CHECK(cf <= 20, "N3 bursts confirmed <= 5%%", cf);

    /* N4 off-path breathing person (gain x0.16, ~5 m LOS equivalent): the
     * amplitude metric does not even see it (measured presence 0/400) and
     * the band SNR stays under the confirm threshold (measured ~4.7 vs
     * 5.0: thin margin at this noise level, declared). Confirmation must
     * not fire for a person the link cannot see. */
    run_scene("N4 person off-path x0.16", 9, -1, 9605UL, EVAL, &pf, &cf, &pl, &cl, &snr);
    CHECK(pf <= 20, "N4 off-path presence <= 5%%", pf);
    CHECK(cf == 0, "N4 off-path confirmed == 0", cf);

    /* N5 geometry change, NO person: step at eval start. The step is real
     * motion (presence fires transiently, measured 137/400) but there is
     * no breathing periodicity: confirmed must stay 0, and auto-recal
     * absorbs the new floor (late presence back to 0, measured). */
    run_scene("N5 geometry step, empty", 0, CALIB + WARM, 9606UL, 2000, &pf, &cf, &pl, &cl, &snr);
    CHECK(cf == 0, "N5 empty-step confirmed == 0", cf);
    CHECK(cl == 0, "N5 empty-step confirmed late == 0", cl);
    CHECK(pl <= 20, "N5 empty-step presence late <= 10%%", pl);

    /* N6 geometry change WITH the person present. FINDING (measured,
     * declared): the step's broadband transient dominates the band ring
     * and MASKS the confirmation for roughly one ring flush (~25.6 s,
     * 2560 frames): confirmed 39/400 in the first window. presence_amp
     * (the published presence) is NOT affected (400/400 throughout): the
     * confirmation is only the fusion PRIORITIZER, so a masked confirm
     * degrades prioritization, never the alarm. After the ring flushes,
     * confirmation recovers. Span 3600 frames (72 s): the last window
     * starts ~56 s after the step. */
    run_scene("N6 geometry step + person", 1, CALIB + WARM, 9607UL, 3600, &pf, &cf, &pl, &cl, &snr);
    CHECK(pf >= 340, "N6 presence first >= 85%%", pf);
    CHECK(cf <= 100, "N6 confirmed masked <= 25%% first (declarado)", cf);
    CHECK(pl >= 340, "N6 presence last >= 85%%", pl);
    CHECK(cl >= 340, "N6 confirmed recovered >= 85%% last", cl);

    if (fails) { printf("FAILURES: %d\n", fails); return 1; }
    printf("PASS: hard negatives do not confirm; published presence intact\n");
    return 0;
}
