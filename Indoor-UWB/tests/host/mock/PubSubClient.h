// Host mock of PubSubClient: captures every publish for assertions.
#pragma once
#include "Arduino.h"
#include "WiFi.h"
#include <vector>
#include <utility>
#include <mutex>
class PubSubClient {
public:
    PubSubClient(WiFiClient&) {}
    bool connected_flag = true;
    int connect_calls = 0;
    // TaskComms publica desde su hilo mientras el hilo del test lee: las
    // lecturas deben ir bajo published_mtx (snapshot_consistente).
    std::vector<std::pair<std::string, std::string>> published;
    std::mutex published_mtx;
    void setServer(const char*, int) {}
    void setSocketTimeout(int) {}
    bool connect(const char*) { connect_calls++; return connected_flag; }
    bool connect(const char*, const char*, const char*) { connect_calls++; return connected_flag; }
    bool connected() { return connected_flag && WiFi.connected; }
    void loop() {}
    bool publish(const char* t, const char* p, unsigned int n) {
        std::lock_guard<std::mutex> lk(published_mtx);
        published.emplace_back(t, std::string(p, n));
        return true;
    }
    bool publish(const char* t, const char* p) {
        std::lock_guard<std::mutex> lk(published_mtx);
        published.emplace_back(t, p);
        return true;
    }
    // Copia bajo cerrojo para aserciones sin carrera con el hilo que publica.
    std::vector<std::pair<std::string, std::string>> published_snapshot() {
        std::lock_guard<std::mutex> lk(published_mtx);
        return published;
    }
};
