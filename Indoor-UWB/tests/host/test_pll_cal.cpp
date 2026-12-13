// PLL_CFG/PLL_CAL writes de init() extraidas verbatim (pll_real.inc).
// PLL_CAL vive en FS_CTRL (0x09) offset 0x08. El codigo escribia 0x09:0x80,
// que no cabe en la sub-address de 7 bits: truncaba a 0x09:0x00 y pisaba el
// byte bajo de PLL_CFG (0x3C -> 0x81) justo despues de configurarlo, y
// PLL_CAL quedaba con el valor que hubiera dejado writeSysConfig.
// [lectura de codigo + modelo de registros en host]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <map>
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
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    pll_part();
    CHECK(MEM[(0x09 << 8) | 0x00] == 0x3C && MEM[(0x09 << 8) | 0x01] == 0x1F,
          "PLL_CFG = 0x1F3C intacto (canal 5)");
    CHECK(MEM[(0x09 << 8) | 0x08] == 0x81, "PLL_CAL (0x09:0x08) = 0x81");
    printf(failures ? "PLL_CAL: FAIL\n" : "PLL_CAL: ALL PASS\n");
    return failures ? 1 : 0;
}
