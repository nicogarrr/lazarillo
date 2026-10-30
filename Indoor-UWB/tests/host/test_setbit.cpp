// read8bit()/setBit() read-modify-write must touch the SAME byte. read() returns the 4 octets
// little-endian (first octet = LSB, as sendBytes assembles them; DEV_ID 0xDECA0302 has 0x02 as
// first octet). Functions extracted verbatim from DW3000.cpp (bit_real.inc).
// [lectura de codigo + modelo de registros simulado en host]; NO hardware.
#include <cstdio>
#include <cstdint>
#include <map>
#define bitSet(v, b) ((v) |= (1UL << (b)))
#define bitClear(v, b) ((v) &= ~(1UL << (b)))
static std::map<int,uint8_t> MEM;
static uint32_t read(int base, int sub) { uint32_t v = 0; for (int i = 0; i < 4; i++) v |= (uint32_t)MEM[(base << 8) | (sub + i)] << (8 * i); return v; }
static uint32_t write(int base, int sub, uint32_t data) { // size from value, min 1 byte (lib rule)
    int n = 1; for (uint32_t d = data >> 8; d; d >>= 8) n++;
    for (int i = 0; i < n; i++) MEM[(base << 8) | (sub + i)] = (data >> (8 * i)) & 0xFF; return 0; }
static uint8_t read8bit(int base, int sub);
static void setBit(int, int, int, bool);
#include "bit_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    MEM[0x0000] = 0x02; MEM[0x0001] = 0x03; MEM[0x0002] = 0xCA; MEM[0x0003] = 0xDE; // DEV_ID 0xDECA0302
    CHECK(read8bit(0x00, 0x00) == 0x02, "read8bit(DEV_ID) = primer octeto 0x02 (no 0xDE)");
    MEM[0x0010] = 0x01; MEM[0x0011] = 0x00; MEM[0x0012] = 0x00; MEM[0x0013] = 0xAA;
    setBit(0x00, 0x10, 4, true);
    CHECK(MEM[0x0010] == 0x11, "setBit alto bit 4: byte 0 pasa de 0x01 a 0x11 (conserva los demas bits)");
    CHECK(MEM[0x0013] == 0xAA, "setBit no toca el byte sub+3");
    setBit(0x00, 0x10, 0, false);
    CHECK(MEM[0x0010] == 0x10, "setBit bajo bit 0: 0x11 -> 0x10");
    printf(failures ? "SETBIT: FAIL\n" : "SETBIT: ALL PASS\n");
    return failures ? 1 : 0;
}
