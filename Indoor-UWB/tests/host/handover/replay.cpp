// Deterministic host replay of the actual tag TaskUWB with scripted visibility.
// No RF, MCU timing, interference, IMU, power or accuracy claim.
#include <cstdio>
#include <sys/time.h>
#include <cmath>
#include <cstdint>
#include <ArduinoJson.h>
#include "DW3000.h"
#include "freertos/queue.h"
#include "freertos/task.h"

struct VirtualRadio : MockDW3000Class {
    int attempted = 0, early = 0;
    unsigned long prev_early[9] = {}, previous_since, previous_backoff;
    bool ds_sendFrame(int stage);
    int receivedFrameSucc() {
        // One virtual ms per response or poll while waiting. Missing anchors
        // exercise the real 3 ms timeout, not an instant zero distance.
        ++mock_millis;
        if (!tag_resp_pending) return 0;
        tag_resp_pending = false;
        inject({1, tag_resp_dest, tag_resp_stage, tag_resp_err, cur_anchor});
        return pending;
    }
};
static VirtualRadio radio;
extern "C" int gettimeofday(struct timeval* tv, void*) noexcept {
    tv->tv_sec = 1000; tv->tv_usec = 0; // unsynced: TDMA ticks use mock_millis
    return 0;
}
static void virtualDelay(unsigned long ticks) {
    mock_millis += ticks;
    if (mock_millis > 120000) throw 1;
}
static int capture(void*, const void*);
#define DW3000 radio
#define vTaskDelay virtualDelay
#define xQueueOverwrite capture
void TaskUWB(void*);
void TaskComms(void*);
size_t getDataJson(char*, size_t);
#include "uwb_tag.ino"
#undef xQueueOverwrite
#undef vTaskDelay
#undef DW3000

static_assert(NUM_ANCHORS == 6, "house fixture uses six anchors");
static_assert(TDMA_NUM_TAGS == 2 && TAG_ID == 1 && TDMA_CYCLE_MS == 66, "fixture expects factory TDMA");

// Observe polls on the wire, independently of the flag or scheduler code.
bool VirtualRadio::ds_sendFrame(int stage) {
    if (stage == 1) {
        const int i = tx_dest - 1;
        if (i < 0 || i >= NUM_ANCHORS || early || (attempted & (1 << i))) throw 6;
        attempted |= 1 << i;
        if (!anchor_is_active[i] && millis() - anchor_inactive_ts[i] < anchor_backoff_ms[i]) {
            if (millis() - prev_early[i] < RETRY_BASE_MS ||
                millis() - anchor_inactive_ts[i] < RETRY_BASE_MS ||
                millis() % TDMA_CYCLE_MS > TDMA_SLOT_DURATION_MS - 10) throw 7;
            previous_since = anchor_inactive_ts[i];
            previous_backoff = anchor_backoff_ms[i];
            prev_early[i] = millis();
            early = 1 << i;
        }
    }
    return MockDW3000Class::ds_sendFrame(stage);
}
static void readInput() {
    // one row per sweep; zero means physically invisible in this script
    for (int i = 0; i < NUM_ANCHORS; ++i) {
        float distance;
        if (std::scanf("%f", &distance) != 1) {
            if (i == 0 && std::feof(stdin)) throw MockYield{};
            throw 2;
        }
        auto& link = radio.tag_script[ID_PONG[i]];
        link.respond = distance > 0;
        link.distance_m = distance;
    }
}
static int capture(void*, const void* input) {
    const auto& p = *static_cast<const TagDataPacket*>(input);
    int seen = 0;
    for (int i = 0; i < NUM_ANCHORS; ++i) {
        if (p.anchor_resp[i]) seen |= (1 << i);
        else if (p.anchor_dist[i] != 0) throw 3;
        if (radio.early == (1 << i) && !p.anchor_resp[i] &&
            (anchor_inactive_ts[i] != radio.previous_since ||
             anchor_backoff_ms[i] != radio.previous_backoff)) throw 8;
    }
    std::printf("sample %lu %d %d %d %d %.6f %.6f %.6f %d\n", p.timestamp, seen,
                radio.attempted, int(p.fix_valid), int(p.z_clamped), p.x, p.y, p.z, radio.early);
    radio.early = radio.attempted = 0;
    readInput();
    return pdTRUE;
}
int main() {
    float coords[NUM_ANCHORS][3];
    for (auto& anchor : coords) for (auto& v : anchor)
        if (std::scanf("%f", &v) != 1) return 2;
    if (!anchorConfigValid(coords, NUM_ANCHORS)) return 4;
    for (int i = 0; i < NUM_ANCHORS; i++) if (ID_PONG[i] != i + 1) return 9;
    anchorCfgMailboxPut(coords, 1, "synthetic");
    radio.tag_mode = true;
    try {
        readInput();
        TaskUWB(nullptr);
    } catch (MockYield&) { return 0; }
      catch (int err) { return err; }
    return 5;
}

