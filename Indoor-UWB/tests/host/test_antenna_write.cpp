// setTX/RXAntennaDelay must write the full 16-bit register whatever the value.
// Functions extracted verbatim from DW3000.cpp (antdelay_real.inc) and run on a
// byte-accurate model of write(): the lib's real sizing rule when dataLen==0
// (bytes needed by the value, min 1) is copied from readOrWriteFullAddress.
// [lectura de codigo + modelo de registros simulado en host]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <map>
static std::map<int,uint8_t> MEM; // key = base<<8 | sub+byte
static int antenna_delay = 0x3FCA;
static uint32_t write(int base, int sub, uint32_t data, int dataLen) {
    int n = dataLen;
    if (n == 0) { n = 1; if (data > 0) { int bits = 0; for (uint32_t d = data; d; d >>= 1) bits++; n = (bits + 7) / 8; } }
    for (int i = 0; i < n; i++) MEM[(base << 8) | (sub + i)] = (data >> (8 * i)) & 0xFF;
    return 0;
}
static uint32_t write(int base, int sub, uint32_t data) { return write(base, sub, data, 0); }
#include "antdelay_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
static unsigned rd16(int base, int sub) { return MEM[(base << 8) | sub] | (MEM[(base << 8) | (sub + 1)] << 8); }
int main() {
    setTXAntennaDelay(0x3FCA); setTXAntennaDelay(0x0040);
    CHECK(rd16(0x01, 0x04) == 0x0040, "TX_ANTD: 0x3FCA luego 0x0040 -> 0x0040 (sin byte alto residual)");
    setRXAntennaDelay(0x4000); setRXAntennaDelay(0x0010);
    CHECK(rd16(0x0E, 0x00) == 0x0010, "RXANTD: 0x4000 luego 0x0010 -> 0x0010");
    setRXAntennaDelay(0); CHECK(rd16(0x0E, 0x00) == 0, "RXANTD: 0 limpia los 16 bit");
    setTXAntennaDelay(0x3FCA); CHECK(rd16(0x01, 0x04) == 0x3FCA && antenna_delay == 0x3FCA, "TX_ANTD: valor por defecto 0x3FCA intacto");
    setTXAntennaDelay(0x12345); CHECK(rd16(0x01, 0x04) == 0x2345 && MEM.count((0x01 << 8) | 0x06) == 0, "TX_ANTD: >16 bit se enmascara y no pisa el registro siguiente");
    printf(failures ? "ANTENNA WRITE: FAIL\n" : "ANTENNA WRITE: ALL PASS\n");
    return failures ? 1 : 0;
}
