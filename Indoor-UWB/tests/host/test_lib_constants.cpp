// Verifies vendored-lib constants against the official Qorvo dwt_uwb_driver
// (deca_device_api.h + dw3000_deca_regs.h,
// https://github.com/br101/dw3000-decadriver-source/blob/master/dwt_uwb_driver/deca_device_api.h).
// [medido host - contra fuente oficial documentada]
#include <cstdio>
#include <cmath>
#include "../../DW3000/src/DW3000Constants.h"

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
    CHECK(SYS_STATUS_FRAME_RX_SUCC == 0x2000, "FRAME_RX_SUCC == RXFR oficial (0x2000)");
    CHECK(SYS_STATUS_FRAME_TX_SUCC == 0x80,   "FRAME_TX_SUCC == TXFRS oficial (0x80)");

    if (failures) { printf("LIB CONSTANTS: %d FAILURES\n", failures); return 1; }
    printf("LIB CONSTANTS: ALL PASS\n");
    return 0;
}
