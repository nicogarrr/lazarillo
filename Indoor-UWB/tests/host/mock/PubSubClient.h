// Host mock of PubSubClient: captures every publish for assertions.
#pragma once
#include "Arduino.h"
#include "WiFi.h"
#include <vector>
#include <utility>
class PubSubClient {
public:
    PubSubClient(WiFiClient&) {}
    bool connected_flag = true;
    int connect_calls = 0;
    std::vector<std::pair<std::string, std::string>> published;
    void setServer(const char*, int) {}
    bool connect(const char*) { connect_calls++; return connected_flag; }
    bool connected() { return connected_flag && WiFi.connected; }
    void loop() {}
    bool publish(const char* t, const char* p, unsigned int n) { published.emplace_back(t, std::string(p, n)); return true; }
    bool publish(const char* t, const char* p) { published.emplace_back(t, p); return true; }
};
