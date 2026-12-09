// Copy to secrets.h (gitignored) and fill in. Never commit secrets.h.
#pragma once
#define AP_SSID  "UWB_TAG_AP"
#define AP_PASS  "change-me-min-8-chars"
#define STA_SSID "your-wifi-ssid"
#define STA_PASS "your-wifi-password"
// Only needed if you compile with -DENABLE_OTA=true
#define OTA_PASS "change-me-ota-password"
// Optional MQTT auth/TLS (defaults: anonymous plaintext 1883). Uncomment
// only with a broker that supports them; TLS needs a real CA PEM and a
// TLS-enabled broker (typically port 8883). Never commit real secrets.h.
// #define MQTT_USER "lazarillo-tag"
// #define MQTT_PASS "change-me"
// #define MQTT_USE_TLS true
// #define MQTT_PORT 8883
// #define MQTT_CA_CERT R"EOF(<PEM REAL DEL BROKER, obtenido y verificado>)EOF"
