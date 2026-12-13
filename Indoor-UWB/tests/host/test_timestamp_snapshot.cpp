// readRXTimestamp()/readTXTimestamp() leian el registro de 40 bits en dos
// transacciones SPI (low, luego high): una trama que cayera entre ambas
// empalmaba el low de un timestamp con el high del siguiente. Ahora es
// high-low-high con reintento acotado. Funciones extraidas verbatim de
// DW3000.cpp (ts_real.inc) con un modelo de registros guionizado [host].
#include <cstdio>
#include <cstdint>
#include <deque>
#include <map>
static std::map<int, std::deque<uint32_t>> SCRIPT;
static uint32_t read(int base, int sub) {
    auto& q = SCRIPT[(base << 8) | sub];
    if (q.empty()) return 0;
    uint32_t v = q.front();
    if (q.size() > 1) q.pop_front(); // last value sticks
    return v;
}
static unsigned long long readRXTimestamp();
static unsigned long long readTXTimestamp();
#include "ts_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    // Stable register: plain value, high byte masked to 8 bits.
    SCRIPT.clear();
    SCRIPT[(0x0C << 8) | 0x04] = {0x1AB};        // high (bits above 8 are junk)
    SCRIPT[(0x0C << 8) | 0x00] = {0xDEADBEEF};   // low
    CHECK(readRXTimestamp() == ((0xABULL << 32) | 0xDEADBEEFULL), "rx: stable snapshot");
    // Splice: high changes between the two reads (new frame landed).
    // Old low-then-high code returned (2<<32)|0x11111111, a timestamp that
    // never existed; the retry must return the new frame's pair.
    SCRIPT.clear();
    SCRIPT[(0x0C << 8) | 0x04] = {1, 2, 2};      // high: 1, then 2
    SCRIPT[(0x0C << 8) | 0x00] = {0x11111111, 0x22222222};
    CHECK(readRXTimestamp() == ((2ULL << 32) | 0x22222222ULL), "rx: splice retried, no mixed timestamp");
    // TX register pair, same hazard.
    SCRIPT.clear();
    SCRIPT[(0x00 << 8) | 0x78] = {7, 8, 8};
    SCRIPT[(0x00 << 8) | 0x74] = {0xAAAA0001, 0xBBBB0002};
    CHECK(readTXTimestamp() == ((8ULL << 32) | 0xBBBB0002ULL), "tx: splice retried, no mixed timestamp");
    // Register that never settles: bounded, returns the freshest pair
    // (callers' delta bound rejects it) instead of looping forever.
    SCRIPT.clear();
    SCRIPT[(0x0C << 8) | 0x04] = {1, 2, 3, 4, 5, 6, 7, 8};
    SCRIPT[(0x0C << 8) | 0x00] = {10, 20, 30, 40};
    unsigned long long v = readRXTimestamp();
    CHECK(v == ((4ULL << 32) | 40ULL), "rx: unsettled register bounded to freshest pair");
    printf(failures ? "TIMESTAMP_SNAPSHOT: FAIL\n" : "TIMESTAMP_SNAPSHOT: ALL PASS\n");
    return failures ? 1 : 0;
}
