// Hallazgos 2 y 3 de DW3000.cpp. Funciones/trozos extraidos verbatim (xtrim_real.inc, framelen_real.inc) y
// registros modelados byte a byte con la regla REAL de write() (sin longitud: bytes que pide el valor, min 1).
// [lectura de codigo + modelo simulado en host]; NO hardware. Que el OTP 0x1E traiga bits altos
// es HIPOTESIS (Qorvo enmascara & 0x3F; MayFly-AI/mayfly uwb/dw_device.cpp lo hace igual).
#include <cstdio>
#include <cstdint>
#include <map>
static std::map<int,uint8_t> MEM; static uint32_t OTP_1E = 0;
static const int FS_CTRL_REG = 0x09, GEN_CFG_AES_LOW_REG = 0x00, FCS_LEN = 2;
static uint32_t write(int base, int sub, uint32_t data, int dataLen) {
    int n = dataLen; if (n == 0) { n = 1; for (uint32_t d = data >> 8; d; d >>= 8) n++; }
    for (int i = 0; i < n; i++) MEM[(base << 8) | (sub + i)] = (data >> (8 * i)) & 0xFF; return 0; }
static uint32_t write(int base, int sub, uint32_t data) { return write(base, sub, data, 0); }
static uint32_t read(int base, int sub) { uint32_t v = 0; for (int i = 0; i < 4; i++) v |= (uint32_t)MEM[(base << 8) | (sub + i)] << (8 * i); return v; }
static uint32_t readOTP(uint8_t) { return OTP_1E; }
struct S { static void Serial_println(const char*) {} };
#define Serial_ERR
struct { void println(const char*) {} } Serial;
static void xtrim_part() {
#include "xtrim_real.inc"
}
static void setFrameLength(int frameLen);
#include "framelen_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    // hallazgo 2
    for (int i = 0x10; i < 0x18; i++) MEM[(0x09 << 8) | i] = 0;
    OTP_1E = 0x2E; xtrim_part();
    CHECK(MEM[(0x09 << 8) | 0x14] == 0x2E && MEM[(0x09 << 8) | 0x15] == 0, "OTP=0x2E: xtrim 0x2E, un solo byte");
    MEM.clear(); OTP_1E = 0; xtrim_part();
    CHECK(MEM[(0x09 << 8) | 0x14] == 0x2E, "OTP=0: por defecto 0x2E");
    MEM.clear(); OTP_1E = 0x00A5002B; xtrim_part();
    CHECK(MEM[(0x09 << 8) | 0x14] == 0x2B, "OTP=0x00A5002B: xtrim = 0x2B (6 bits)");
    CHECK(MEM.find((0x09 << 8) | 0x15) == MEM.end() && MEM.find((0x09 << 8) | 0x16) == MEM.end(), "OTP con bits altos: no escribe 0x15/0x16 (registros vecinos)");
    // hallazgo 3: TX_FCTRL con bits >=10 a cero (peor caso: tras un frame largo)
    MEM.clear(); write(0x00, 0x24, 0x0000, 4); // limpio
    setFrameLength(300);
    CHECK((read(0x00, 0x24) & 0x3FF) == 302, "frame 300 B: TXFLEN = 302");
    setFrameLength(4);
    CHECK((read(0x00, 0x24) & 0x3FF) == 6, "tras 300 B, frame de 4 B: TXFLEN = 6 (sin bits 8-9 residuales)");
    // caso realista: bits altos de TX_FCTRL ya configurados (preambulo/baudrate)
    MEM.clear(); write(0x00, 0x24, (5u << 12) | (1u << 10) | 300, 4);
    setFrameLength(12);
    CHECK((read(0x00, 0x24) & 0x3FF) == 14 && (read(0x00, 0x24) >> 10) == ((5u << 2) | 1), "con bits altos: TXFLEN=14 y TXBR/TXPSR conservados");
    printf(failures ? "INIT_FRAMELEN: FAIL\n" : "INIT_FRAMELEN: ALL PASS\n"); return failures ? 1 : 0;
}
