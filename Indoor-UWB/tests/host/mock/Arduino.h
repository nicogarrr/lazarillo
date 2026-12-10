// Minimal Arduino shim for host-testing the sketches. NOT the real Arduino API.
#pragma once
#include <cstdio>
#include <cstdarg>
#include <cstring>
#include <cstdint>
#include <cstdlib>
#include <cmath>
#include <string>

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
    // Input side for sketch serial commands: tests queue bytes with
    // injectInput(); available()/read() drain them like the real UART.
    std::string input;
    void injectInput(const std::string& s) { input += s; }
    int available() { return (int)input.size(); }
    int read() {
        if (input.empty()) return -1;
        char c = input.front();
        input.erase(0, 1);
        return (unsigned char)c;
    }
};
static MockSerial Serial;

struct MockESP {
    bool restarted = false;
    void restart() { restarted = true; printf("[MOCK] ESP.restart() CALLED\n"); }
};
static MockESP ESP;

#include <atomic>
// Minimal Arduino String for the tag sketch (anchor tests do not use it).
class String : public std::string {
public:
    String() : std::string() {}
    String(const char* p) : std::string(p) {}
    String(int n) : std::string(std::to_string(n)) {}
    String(unsigned int n) : std::string(std::to_string(n)) {}
    String(long n) : std::string(std::to_string(n)) {}
    String(unsigned long n) : std::string(std::to_string(n)) {}
    String(const std::string& s) : std::string(s) {}
};
#define PROGMEM
inline uint32_t esp_random() { return 0xC0FFEE01; }
inline void configTime(long, long, const char*, const char* = nullptr) {}

using std::isnan;
using std::isinf;

// GPIO mock: setup() lee BOOT (GPIO0) para la ceremonia de aprovisionamiento.
// Sin pulsar (con pull-up) la linea lee HIGH; mockDigitalWrite baja el nivel
// para ejercitar la ceremonia.
#include <map>
#define INPUT_PULLUP 0x2
#define LOW 0
#define HIGH 1
static std::map<int, int> mock_pin_levels;
inline void pinMode(int, int) {}
inline int digitalRead(int pin) {
    auto it = mock_pin_levels.find(pin);
    return it == mock_pin_levels.end() ? HIGH : it->second;
}
inline void mockDigitalWrite(int pin, int level) { mock_pin_levels[pin] = level; }
