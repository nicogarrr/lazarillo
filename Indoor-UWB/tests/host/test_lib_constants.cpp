// Verifies vendored-lib constants against the official Qorvo dwt_uwb_driver
// (deca_device_api.h + dw3000_deca_regs.h,
// https://github.com/br101/dw3000-decadriver-source/blob/master/dwt_uwb_driver/deca_device_api.h).
// [medido host - contra fuente oficial documentada]
#include <cstdio>
#include <cmath>
#include <cstdint>
#include "../../DW3000/src/DW3000Constants.h"

// Exercise the real polling and clearing functions with a single-buffer,
// write-one-to-clear SYS_STATUS. No simulated timings or RF assumptions.
namespace rx {
static uint32_t status;
static int reads, writes;
static bool address_ok;
static uint32_t read(int base, int sub) {
    ++reads;
    address_ok &= base == 0x00 && sub == 0x44;
    return status;
}
static void write(int base, int sub, uint32_t data) {
    ++writes;
    address_ok &= base == 0x00 && sub == 0x44;
    status &= ~data;
}
#include "rx_status_real.inc"
static bool poll(uint32_t flags, int expected) {
    status = flags;
    reads = writes = 0;
    address_ok = true;
    int result = receivedFrameSucc();
    // Like the tag, responder and maintenance initiator, only clear a
    // terminal event. RXFR alone must leave the pending event untouched.
    if (result != 0) clearSystemStatus();
    return result == expected && address_ok && reads == 1
        && writes == (expected != 0) && status == (expected ? 0U : flags);
}
}

static int failures = 0;
#define CHECK(cond, name) do { \
    if (cond) { printf("PASS  %s\n", name); } \
    else { printf("FAIL  %s  [%s:%d]\n", name, __FILE__, __LINE__); failures++; } \
} while (0)

int main() {
    const double FOM = 998.4e6 / 2.0 / 1024.0 / 131072.0; // 3.7193 Hz/LSB (official)
    const double ch5 = FOM * (-1.0e6 / 6489.6e6);
    const double ch9 = FOM * (-1.0e6 / 7987.2e6);
    CHECK(fabs(CLOCK_OFFSET_CHAN_5_CONSTANT - ch5) < 1e-7, "ch5 constante == FOM x H2P5 oficial (-5.7312e-4)");
    CHECK(fabs(CLOCK_OFFSET_CHAN_9_CONSTANT - ch9) < 1e-7, "ch9 constante == FOM x H2P9 oficial (-4.6566e-4)");
    CHECK(fabs(CLOCK_OFFSET_CHAN_9_CONSTANT - (-1.0e-6 / 7.9872)) > 1e-8,
          "regresion: ch9 ya NO es el valor upstream erroneo (-1.252e-4, sin FOM)");

    // SYS_STATUS bit composition, official DWT_INT_*_BIT_MASK values
    const long RXPHE=0x1000, RXFCE=0x8000, RXFSL=0x10000, RXFTO=0x20000,
               CIAERR=0x40000, RXPTO=0x200000, RXSTO=0x4000000,
               CPERR=0x10000000, ARFE=0x20000000;
    CHECK(SYS_STATUS_RX_ERR == (RXPHE|RXFCE|RXFSL|RXFTO|CIAERR|RXPTO|RXSTO|CPERR|ARFE),
          "SYS_STATUS_RX_ERR = bits oficiales + CPERR + ARFE");
    CHECK((SYS_STATUS_RX_ERR & ~(RXPHE|RXFCE|RXFSL|RXFTO|CIAERR|RXPTO|RXSTO|CPERR|ARFE)) == 0,
          "SYS_STATUS_RX_ERR no contiene bits fuera del mapa oficial");
    // Qorvo DW3000: payload with FCS enabled (DIS_FCE=0), no STS no-data mode.
    const uint32_t RXFR = 0x2000, RXFCG = 0x4000;
    CHECK((STDRD_SYS_CONFIG & (0x04 | 0x3000)) == 0, "RX: default profile checks FCS and uses payload");
    CHECK(SYS_STATUS_FRAME_RX_SUCC == RXFCG, "RX: success requires RXFCG");
    CHECK(rx::poll(0, 0) && rx::poll(0x80, 0), "RX: silence and TXFRS are not reception");
    CHECK(rx::poll(RXFR, 0) && rx::poll(rx::status | RXFCG, 1),
          "RX: wait on RXFR, then accept the same frame with good FCS");
    CHECK(rx::poll(RXFCG, 1), "RX: RXFCG alone is a good frame");
    CHECK(rx::poll(RXFR | RXFCE, 2), "RX: bad FCS is not a successful frame");
    CHECK(rx::poll(RXFCG | RXFCE, 2), "RX: conflicting FCS flags fail closed");
    bool errors_win = true;
    for (uint32_t bit = 1; bit; bit <<= 1) {
        if (SYS_STATUS_RX_ERR & bit)
            errors_win &= rx::poll(bit, 2) && rx::poll(RXFR | RXFCG | bit, 2);
    }
    CHECK(errors_win, "RX: all configured RX errors take precedence over frame flags");
    CHECK(SYS_STATUS_FRAME_TX_SUCC == 0x80,   "FRAME_TX_SUCC == TXFRS oficial (0x80)");

    if (failures) { printf("LIB CONSTANTS: %d FAILURES\n", failures); return 1; }
    printf("LIB CONSTANTS: ALL PASS\n");
    return 0;
}
