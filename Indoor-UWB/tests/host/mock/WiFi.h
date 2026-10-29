// Host mock of Arduino WiFi.h (tag sketch). Scriptable link state.
#pragma once
#include "Arduino.h"
enum wifi_mode_t { WIFI_OFF, WIFI_STA, WIFI_AP, WIFI_AP_STA };
#define WL_CONNECTED 3
#define WL_DISCONNECTED 6
#define WL_IDLE_STATUS 0
#define WIFI_POWER_19_5dBm 78
struct WiFiClient {};
struct MockWiFiClass {
    bool connected = true;
    int begin_calls = 0;
    int disconnect_calls = 0;
    void mode(wifi_mode_t) {}
    void softAP(const char*, const char*) {}
    void begin(const char*, const char*) { begin_calls++; }
    int status() { return connected ? WL_CONNECTED : WL_DISCONNECTED; }
    void setTxPower(int) {}
    String macAddress() { return String("AA:BB:CC:DD:EE:FF"); }
    void disconnect() { disconnect_calls++; }
    void reconnect() { begin_calls++; }
};
static MockWiFiClass WiFi;
