// SPI transaction framing of the vendored lib: readOrWriteFullAddress/sendBytes/countBits are
// extracted VERBATIM from DW3000.cpp (spi_real.inc). A write must clock out exactly
// header_size + payload bytes. The lib used `sendBytes(payload, 2 + payload_bytes, 0)` even when the
// header is ONE byte (sub-address 0), so it clocked out a stray byte read past the end of the
// payload array (undefined stack content) into the NEXT register address.
// [lectura de codigo + modelo SPI simulado en host]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <vector>
#define LOW 0
#define HIGH 1
#define CHIP_SELECT_PIN 5
static std::vector<int> BUS; static bool CS = false;
struct { int transfer(int b) { if (CS) BUS.push_back(b & 0xFF); return 0; } } SPI;
static void digitalWrite(int, int v) { CS = (v == LOW); }
struct { void println(const char*) {} } Serial; // guard de sub-address en la lib
static unsigned int countBits(unsigned int number);
static uint32_t sendBytes(int b[], int lenB, int recLen);
#include "spi_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    BUS.clear(); readOrWriteFullAddress(0x0E, 0x00, 0x0010, 2, 1);
    CHECK(BUS.size() == 1 + 2, "write sub=0 (RXANTD): 1 byte de cabecera + 2 de datos, nada mas");
    CHECK(BUS.size() >= 3 && BUS[1] == 0x10 && BUS[2] == 0x00, "write sub=0: payload 10 00 en orden");
    BUS.clear(); readOrWriteFullAddress(0x01, 0x04, 0x3FCA, 2, 1);
    CHECK(BUS.size() == 2 + 2 && BUS[2] == 0xCA && BUS[3] == 0x3F, "write sub>0 (TX_ANTD): 2 de cabecera + 2 de datos");
    BUS.clear(); readOrWriteFullAddress(0x00, 0x00, 0x1, 0, 1);
    CHECK(BUS.size() == 1 + 1, "write sub=0 sin longitud (valor 1): 1 + 1 byte");
    BUS.clear(); readOrWriteFullAddress(0x12, 0x00, 0x12345678, 0, 1);
    CHECK(BUS.size() == 1 + 4, "write sub=0 de 4 bytes: 1 + 4");
    BUS.clear(); readOrWriteFullAddress(0x0E, 0x02, 0x01, 0, 1);
    CHECK(BUS.size() == 2 + 1, "write sub>0 (CIA_CONF byte 2): 2 + 1");
    // Sub-address > 0x7F no cabe en la cabecera de 2 bytes: antes truncaba
    // en silencio y golpeaba otro registro (init escribia PLL_CAL en
    // 0x09:0x80 y caia sobre PLL_CFG 0x09:0x00). Ahora se rechaza sin
    // trafico en el bus.
    BUS.clear(); uint32_t r = readOrWriteFullAddress(0x09, 0x80, 0x81, 0, 1);
    CHECK(r == 0 && BUS.empty(), "write sub=0x80: rechazado, cero bytes en el bus");
    BUS.clear(); r = readOrWriteFullAddress(0x09, 0xFF, 0, 0, 0);
    CHECK(r == 0 && BUS.empty(), "read sub=0xFF: rechazado, cero bytes en el bus");
    BUS.clear(); readOrWriteFullAddress(0x09, 0x7F, 0x81, 0, 1);
    CHECK(BUS.size() == 2 + 1, "write sub=0x7F (maximo valido): pasa");
    printf(failures ? "SPI FRAMES: FAIL\n" : "SPI FRAMES: ALL PASS\n");
    return failures ? 1 : 0;
}
