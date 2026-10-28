// Minimal Arduino shim for host-testing the sketches. NOT the real Arduino API.
#pragma once
#include <cstdio>
#include <cstdarg>
#include <cstring>
#include <cstdint>
#include <cmath>

static unsigned long mock_millis = 0;
inline unsigned long millis() { return mock_millis; }
inline void delay(unsigned long ms) { mock_millis += ms; }
inline void delayMicroseconds(unsigned int) {}

struct MockSerial {
    void print(const char* s) { fputs(s, stdout); }
    void print(int n) { printf("%d", n); }
    void println(const char* s = "") { fputs(s, stdout); fputc('\n', stdout); }
    void println(int n) { printf("%d\n", n); }
    void printf(const char* fmt, ...) {
        va_list ap; va_start(ap, fmt); vprintf(fmt, ap); va_end(ap);
    }
    void begin(unsigned long) {}
};
static MockSerial Serial;

struct MockESP {
    bool restarted = false;
    void restart() { restarted = true; printf("[MOCK] ESP.restart() CALLED\n"); }
};
static MockESP ESP;

struct MockSPI {
    long frequency = 1000000; // ESP32 Arduino default
    void begin() {}
    void setFrequency(long f) { frequency = f; }
};
static MockSPI SPI;
