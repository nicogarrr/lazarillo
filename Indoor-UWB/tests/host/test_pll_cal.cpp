// PLL_CFG/PLL_CAL writes de init() extraidas verbatim (pll_real.inc).
// PLL_CAL vive en FS_CTRL (0x09) offset 0x08. El codigo escribia 0x09:0x80,
// que no cabe en la sub-address de 7 bits: truncaba a 0x09:0x00 y pisaba el
// byte bajo de PLL_CFG (0x3C -> 0x81) justo despues de configurarlo, y
// PLL_CAL quedaba con el valor que hubiera dejado writeSysConfig.
// [lectura de codigo + modelo de registros en host]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <map>
#include <cstring>
#include "pll_constants.inc"
static std::map<int,uint8_t> MEM;
static uint32_t write(int base, int sub, uint32_t data) {
    // regla real de la cabecera: sub-address de 7 bits, truncada
    int eff = sub & 0x7F;
    int n = 1; for (uint32_t d = data >> 8; d; d >>= 8) n++;
    for (int i = 0; i < n; i++) MEM[(base << 8) | (eff + i)] = (data >> (8 * i)) & 0xFF;
    return 0;
}
static void pll_part() {
#include "pll_real.inc"
}

// Exercise writeSysConfig itself, not just a copy of the CP_LOCK predicate.
// Model only SYS_STATUS (write-one-to-clear), DEV_ID and the IDLE request.
// This checks a diagnostic event, not final PLL state or RF operation.
namespace lock_test {
static int config[] = {CHANNEL_5, PREAMBLE_128, 9, PAC8, DATARATE_6_8MB, PHR_MODE_STANDARD, PHR_RATE_850KB};
static int antenna_delay;
static void setTXAntennaDelay(int) {}
static void delay(int) {}
static uint32_t device, status;
static int lock_at, polls, id_reads, info, warning;
static bool idle_requested, ordered;
static struct {
    void println(const char *msg) {
        if (!std::strstr(msg, "PLL")) return;
        if (std::strstr(msg, "[INFO]")) ++info; else ++warning;
    }
} Serial;
static void write(int base, int sub, uint32_t data, int = 0) {
    if (base == 0x00 && sub == 0x44) {
        ordered &= !idle_requested && data == 0x02;
        status &= ~data;
    }
    if (base == 0x11 && sub == 0x08) {
        ordered &= status == 0x80; // old CP_LOCK cleared, unrelated TXFRS intact
        idle_requested = true;
    }
}
static uint32_t read(int base, int sub) {
    if (base == 0x00 && sub == 0x00) { ++id_reads; return device; }
    if (base == 0x00 && sub == 0x44) {
        ordered &= idle_requested;
        if (++polls == lock_at) status |= 0x02;
        return status;
    }
    return base == 0x04 && sub == 0x20 ? 1 : 0; // PGF calibration completes
}
#include "pll_lock_real.inc"
static bool check(uint32_t id, int at) {
    device = id;
    status = 0x82; // stale CP_LOCK plus unrelated TXFRS
    lock_at = at;
    polls = id_reads = info = warning = 0;
    idle_requested = false;
    ordered = true;
    writeSysConfig();
    bool expected = at > 0 && at <= 100;
    return ordered && idle_requested && id_reads == 0 && polls == (expected ? at : 100)
        && info == int(expected) && warning == int(!expected);
}
}

static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    pll_part();
    CHECK(MEM[(0x09 << 8) | 0x00] == 0x3C && MEM[(0x09 << 8) | 0x01] == 0x1F,
          "PLL_CFG = 0x1F3C intacto (canal 5)");
    CHECK(MEM[(0x09 << 8) | 0x08] == 0x81, "PLL_CAL (0x09:0x08) = 0x81");
    CHECK(lock_test::check(0xDECA0302, 0), "DEV_ID 0302 and stale CP_LOCK cannot fake lock");
    CHECK(lock_test::check(0xDECA0312, 0), "DEV_ID 0312 and stale CP_LOCK cannot fake lock");
    CHECK(lock_test::check(0xDECA0302, 1), "fresh CP_LOCK on first read");
    CHECK(lock_test::check(0xDECA0312, 4), "fresh CP_LOCK after unrelated status");
    CHECK(lock_test::check(0xDECA0302, 100), "fresh CP_LOCK on last permitted read");
    CHECK(lock_test::check(0xDECA0312, 101), "no CP_LOCK before poll budget expires");
    printf(failures ? "PLL_CAL: FAIL\n" : "PLL_CAL: ALL PASS\n");
    return failures ? 1 : 0;
}
