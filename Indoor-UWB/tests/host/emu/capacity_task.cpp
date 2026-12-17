// Linux host only: one real extracted TaskUWB per tag on the same emulated air.
// Cooperative contexts isolate stacks, globals and clocks. No HW, SPI, MQTT or IMU.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <sys/time.h>
#include <ucontext.h>
#include "net.h"
#include <anchor_node.h>

using std::isnan;
using std::isinf;
namespace {
#include <defaults.inc>
static_assert(NUM_ANCHORS == 6, "update geometry/masks for another layout");
constexpr int MAX_TAGS = 16;
int quantum_us, imu_period_us, imu_busy_us, imu_offset_us;
int64_t now_us = 0;
ucontext_t scheduler;

struct Tag {
    ucontext_t ctx{};
    std::vector<char> stack = std::vector<char>(128 * 1024);
    int64_t wake_us = 0, boot_us = 0, sync_us = 0, offset_us = 0;
    int64_t start_us = 0;
    int attempts = 0, resets = 0, crossed = 0;
    int TAG_ID = 1;
    unsigned long TDMA_SLOT_DURATION_MS = default_slot;
    unsigned long TDMA_CYCLE_MS = default_slot * default_slots;
    uint32_t tx_seq = 0;
    int uwbQueue = 0;
    struct { void println(const char*) {} } Serial;
    static void esp_task_wdt_add(void*) {}
    static void esp_task_wdt_reset() {}
    static void buildConfigJson() {}
    bool anchorCfgApplyMailbox() {
        start_us = now_us;
        return false;
    }
    unsigned long millis() const { return (now_us - boot_us) / 1000; }
    int64_t basis(int64_t at) const {
        return at >= sync_us ? at + offset_us : at - boot_us;
    }
    int gettimeofday(timeval* tv, std::nullptr_t) const {
        // Epoch exactly divisible by cycle; clock error is per tag. Before
        // SNTP the actual sketch will select its millis()-since-boot fallback.
        const int64_t base = 1800000000000LL / TDMA_CYCLE_MS * TDMA_CYCLE_MS;
        const int64_t us = now_us < sync_us ? 0 : base * 1000 + basis(now_us);
        tv->tv_sec = us / 1000000; tv->tv_usec = us % 1000000;
        return 0;
    }
    void suspend(int64_t until) {
        // Optional periodic same-core blackout, not a sensor measurement.
        if (imu_period_us) {
            const int phase = (until + imu_period_us - imu_offset_us) % imu_period_us;
            if (phase < imu_busy_us) until += imu_busy_us - phase;
        }
        wake_us = until;
        if (swapcontext(&ctx, &scheduler) < 0) std::abort();
    }
    void delay(int ms) { suspend(now_us + ms * 1000LL); }
    static int pdMS_TO_TICKS(int ms) { return ms; }
    void vTaskDelay(int ticks) { suspend(boot_us + (millis() + ticks) * 1000LL); }

    struct Radio : net::EmuRadio {
        Tag* owner;
#include <math.inc>
        bool ds_sendFrame(int stage) {
            if (stage == 1) {
                ++owner->attempts;
                const auto started = owner->start_us;
                const auto elapsed = now_us - started;
                const int64_t cycle_us = owner->TDMA_CYCLE_MS * 1000LL;
                const int64_t phase = (owner->basis(started) % cycle_us + cycle_us) % cycle_us;
                if ((started < owner->sync_us && now_us >= owner->sync_us) ||
                    phase + elapsed >= cycle_us) ++owner->crossed;
            }
            const bool sent = net::EmuRadio::ds_sendFrame(stage);
            // TX time is LOCAL and wraps every ~17.2 s. Only use its delta.
            // No oscillator drift in this experiment (scheduling offsets only).
            const auto dt = (uint64_t(t_tx_local) - localNow(ch->now)) & net::TS_MASK;
            owner->suspend(now_us + llround((dt + net::FRAME_AIRTIME_DTU) * net::DTU_S * 1e6));
            return sent;
        }
        int receivedFrameSucc() {
            if (!has_frame) owner->suspend(now_us + quantum_us);
            return net::EmuRadio::receivedFrameSucc();
        }
        void softReset() {
            ++owner->resets;
            owner->suspend(now_us + 300000); // approximate full recovery cost per sketch
        }
    } DW3000;

#include <core.inc>
#include <task.inc>
    void xQueueOverwrite(int, const TagDataPacket* p) {
        unsigned mask = 0;
        for (int i = 0; i < NUM_ANCHORS; i++) if (p->anchor_resp[i]) mask |= 1U << i;
        const int64_t cycle_us = TDMA_CYCLE_MS * 1000LL;
        const int64_t start_phase = (basis(start_us) % cycle_us + cycle_us) % cycle_us;
        const int64_t end = TAG_ID * TDMA_SLOT_DURATION_MS * 1000LL;
        const int64_t margin = end - start_phase - (now_us - start_us);
        printf("%lld,%u,%d,%d,%lu,%d,%.7f,%.7f,%.7f,%u,%lld,%d,%d,%d,%lld,%ld,%d\n",
               (long long)now_us, p->seq, int(p->fix_valid), int(p->z_clamped), p->fix_age_ms,
               __builtin_popcount(mask), p->x, p->y, p->z, mask, (long long)start_us,
               attempts, resets, TAG_ID, (long long)margin, DW3000.ch->corrupted_frames, crossed);
        attempts = resets = crossed = 0;
    }
};

Tag* active;
void run_tag() { active->TaskUWB(nullptr); }

int run(int argc, char** argv) {
    AnchorNode anchors[NUM_ANCHORS];
    for (int i = 1; i <= MAX_TAGS; ++i) if (!anchors[0].isValidPeerSender(i)) return 3;
    if (anchors[0].isValidPeerSender(MAX_TAGS + 1)) return 3;
    if (argc == 2 && !strcmp(argv[1], "--defaults")) {
        printf("%lu %d %d %d\n", default_slot, default_slots, NUM_ANCHORS, MAX_TAGS);
        return 0;
    }
    if (argc != 15) return 2;
    const unsigned seed = unsigned(std::atoi(argv[1]));
    const int mask = std::atoi(argv[2]);
    const int slot = std::atoi(argv[3]), slots = std::atoi(argv[4]);
    const int64_t stop_us = std::atoll(argv[5]);
    quantum_us = std::atoi(argv[6]);
    imu_period_us = std::atoi(argv[7]);
    imu_busy_us = std::atoi(argv[8]);
    imu_offset_us = std::atoi(argv[9]);
    const double drop = std::atof(argv[10]);
    const int n = std::atoi(argv[11]);
    const int64_t sync_us = std::atoll(argv[12]);
    const int skew_ms = std::atoi(argv[13]), stagger = std::atoi(argv[14]);
    if (slot < 1 || slot > 1000 || n < 1 || slots < n || slots > MAX_TAGS ||
        mask < 0 || mask >= (1 << NUM_ANCHORS) || stop_us <= 0 ||
        quantum_us <= 0 || imu_period_us < 0 || imu_offset_us < 0 || imu_busy_us < 0 ||
        (imu_period_us && (imu_busy_us >= imu_period_us || imu_offset_us >= imu_period_us)) ||
        (!imu_period_us && (imu_busy_us || imu_offset_us)) ||
        !std::isfinite(drop) || drop < 0 || drop > 1 || skew_ms < 0 || skew_ms > 1000 ||
        (stagger != 0 && stagger != 1)) return 2;
    net::Channel ch(seed);
    ch.stage_drop[4] = drop;
    std::vector<Tag> tags(n);
    for (int i = 0; i < NUM_ANCHORS; i++) {
        auto& a = anchors[i];
        a.ID_PONG = i + 1;
        const auto& xyz = tags[0].anchorsPosDefault[i];
        a.radio.x = xyz[0]; a.radio.y = xyz[1]; a.radio.z = xyz[2];
        ch.addNode(&a.radio);
    }
    std::mt19937_64 boots(seed);
    for (int i = 0; i < n; ++i) {
        auto& t = tags[i];
        std::memcpy(t.anchorsPos, t.anchorsPosDefault, sizeof t.anchorsPos);
        t.TAG_ID = i + 1;
        t.TDMA_SLOT_DURATION_MS = slot;
        t.TDMA_CYCLE_MS = slots * slot;
        t.sync_us = sync_us;
        t.offset_us = (i % 2 ? 1LL : -1LL) * skew_ms * 1000;
        if (stagger) t.boot_us = std::uniform_int_distribution<int>(0, slots * slot - 1)(boots) * 1000LL;
        t.wake_us = t.boot_us;
        t.DW3000.owner = &t;
        t.DW3000.x = 3.9; t.DW3000.y = 2.; t.DW3000.z = 1.2;
        const int id = ch.addNode(&t.DW3000);
        for (int j = 0; j < NUM_ANCHORS; j++) {
            const bool offline = !(mask & (1 << j));
            ch.links[id][j].off = ch.links[j][id].off = offline;
        }
        if (getcontext(&t.ctx) < 0) return 3;
        t.ctx.uc_link = &scheduler;
        t.ctx.uc_stack.ss_sp = t.stack.data();
        t.ctx.uc_stack.ss_size = t.stack.size();
        makecontext(&t.ctx, run_tag, 0);
    }
    printf("t_us,seq,fix_valid,z_clamped,fix_age_ms,n_resp,x,y,z,resp_mask,start_us,"
           "attempts,resets,tag_id,margin_us,overlap_total,cross_cycle_polls\n");
    while (now_us < stop_us) {
        int64_t next_us = stop_us;
        for (auto& t : tags) {
            if (t.wake_us <= now_us) {
                active = &t;
                if (swapcontext(&scheduler, &t.ctx) < 0 || t.wake_us <= now_us) return 3;
            }
            next_us = std::min(next_us, t.wake_us);
        }
        while (now_us < next_us) {
            const auto step = std::min<int64_t>(quantum_us, next_us - now_us);
            now_us += step;
            ch.deliverUntil(now_us * 1e-6 / net::DTU_S);
            for (auto& a : anchors) { a.t_ms += step * .001; a.step(); }
        }
    }
    return 0;
}
}
int main(int argc, char** argv) { return run(argc, argv); }
