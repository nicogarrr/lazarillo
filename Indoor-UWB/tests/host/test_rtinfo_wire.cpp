// Exercise the real RTInfo serializer down to the SPI bytes. Model a persistent
// TX buffer: writing a short integer does not clear the following bytes.
// Host only; no radio, timestamps or chip timing are simulated here.
#include <cstdint>
#include <cstdio>
#include <vector>
#include <cmath>
#include "DW3000Constants.h"

#define LOW 0
#define HIGH 1
static std::vector<uint8_t> bus;
static uint8_t tx[12];
static int frame_len, transmissions;
static bool bad_write;
struct { int transfer(int b) { bus.push_back(uint8_t(b)); return 0; } } SPI;
static void digitalWrite(int, int level) {
    if (level == LOW) { bus.clear(); return; }
    if (bus.empty() || (bus[0] & 0xBE) != (0x80 | TX_BUFFER_REG << 1)) return;
    const size_t header = (bus[0] & 0x40) ? 2 : 1;
    if (bus.size() <= header) { bad_write = true; return; }
    const size_t offset = header == 2 ? ((bus[0] & 1) << 6) | (bus[1] >> 2) : 0;
    for (size_t i = header; i < bus.size(); ++i) {
        if (offset + i - header >= sizeof(tx)) { bad_write = true; return; }
        tx[offset + i - header] = bus[i];
    }
}
struct { void println(const char*) {} } Serial;
static unsigned int countBits(unsigned int);
static uint32_t sendBytes(int[], int, int);
#include "spi_real.inc"

static int destination = 5, sender = 0xA3;
static void setMode(int);
static uint32_t write(int, int, uint32_t);
static uint32_t write(int, int, uint32_t, int);
static void setFrameLength(int len) { frame_len = len; }
static void TXInstantRX() { ++transmissions; }
static bool waitTxDone() { return true; }
#include "rtinfo_real.inc"

static uint32_t word(size_t pos) {
    return uint32_t(tx[pos]) | uint32_t(tx[pos+1]) << 8 |
           uint32_t(tx[pos+2]) << 16 | uint32_t(tx[pos+3]) << 24;
}
static int failures;
static void check(int round, int reply) {
    const int before = transmissions;
    frame_len = 0;
    const bool ok = ds_sendRTInfo(round, reply) && transmissions == before + 1 &&
        !bad_write && frame_len == 12 && tx[0] == 1 && tx[1] == destination &&
        tx[2] == sender && tx[3] == 4 && word(4) == uint32_t(round) &&
        word(8) == uint32_t(reply);
    std::printf("%s RTInfo expected %08x/%08x, got %08x/%08x\n",
                ok ? "PASS" : "FAIL", unsigned(round), unsigned(reply), word(4), word(8));
    if (!ok) ++failures;
}
int main() {
    check(0x01000000, 0x01234567);
    check(0x00FFFFFF, 0x01234567); // only round drops to 3 bytes
    check(0x01234567, 0x01000000);
    check(0x01234567, 0x00FFFFFF); // only reply drops to 3 bytes
    check(0x1234, 0x56);
    check(0x01020304, 0x05060708);
    check(0, 0); // driver serialization only; sketches reject stale (zero) deltas
    const int before = transmissions;
    if (ds_sendRTInfo(-1, 1) || ds_sendRTInfo(1, -1) || transmissions != before)
        ++failures;
    return failures ? 1 : 0;
}
