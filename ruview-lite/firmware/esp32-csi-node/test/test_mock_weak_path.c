/* Los checks de este test usan assert(): con -DNDEBUG se compilarian fuera (y las
   llamadas con efectos dentro de assert tambien). Se fuerzan siempre activos. */
#undef NDEBUG

/* test_mock_weak_path.c — End-to-end: weak-path mock frames -> production DSP.
 *
 * mock_csi.c (ADR-061) ships two frame models under MOCK_WEAK_PATH_MODEL:
 *   0 (default): optimistic amplitude-bump model (person adds 50% amplitude).
 *   1: interference model matching the repo's physics (csi_channel.py):
 *      3 static paths + one weak human path (gain ratio 0.064 at 2.5 m)
 *      whose displacement modulates only its own phase.
 * This test compiles BOTH production files in mode 1, feeds 1300 empty +
 * 400 breathing-person frames through process_frame(), and asserts the
 * amplitude-variance presence metric fires on the person segment. It also
 * records that the phase-variance chain stays silent on this realistic
 * scene (characterization of the lote-48 finding, not a failure here).
 *
 * Frames are SYNTHETIC (mock generator, not hardware, not CSI-Bench).
 *
 * Include trick: both .c files in one translation unit. mock_csi.c is
 * guarded by CONFIG_CSI_MOCK_ENABLED (off for production builds), needs
 * ESP_ERR_INVALID_STATE which the host stubs do not define, and shares
 * the static TAG name with edge_processing.c — renamed via macro.
 * -ffunction-sections/--gc-sections (via Makefile) drop the unused
 * esp_timer init path from the link.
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

nvs_config_t g_nvs_config;
uint8_t csi_collector_get_node_id(void) { return 1; }

int main(void)
{
    edge_config_t config = {.top_k_count = EDGE_TOP_K, .vital_interval_ms = 1};
    assert(edge_processing_init(&config) == ESP_OK);
    edge_ring_slot_t slot = {0};
    int amp_frames = 0, eval = 0;
    const int total = 1700;   /* 1200 calibration + 100 warm + 400 person */

    for (int i = 0; i < total; i++) {
        int person = i >= 1300;
        /* Same parameters as gen_static_person: 50 Hz, 0.25 Hz breathing. */
        float breathing = 2.0f * M_PI * 0.25f * 0.02f * (float)i;
        generate_person_iq(slot.iq_data, 2.5f, breathing, person, LAMBDA_CH6);
        slot.iq_len = MOCK_IQ_LEN;
        slot.rssi = -45;
        slot.timestamp_us = (uint64_t)(i + 1) * 20000;
        process_frame(&slot);
        if (i >= 1300) {
            eval++;
            if (edge_get_presence_amp()) amp_frames++;
        }
    }

    printf("weak-path mock -> DSP: amp presence %d/%d on person segment, "
           "phase presence %s\n",
           amp_frames, eval, s_presence_detected ? "on" : "off");

    /* Amplitude chain must detect the breathing person (>=85% of frames;
     * margin absorbs LFSR-noise draws near calibration end). */
    assert(amp_frames >= 340);
    /* No false presence during empty/calibration is asserted by
     * edge_get_presence_amp() staying low until the person segment in
     * test_amp_presence.c (which runs this scene with empty eval). */
    printf("PASS: weak-path mock drives the amplitude presence metric\n");
    return 0;
}
