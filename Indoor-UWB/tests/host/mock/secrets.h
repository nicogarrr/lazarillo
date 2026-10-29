// Mock de secrets.h SOLO para tests host/CI (valores de mentira, sin uso real).
// El sketch entero (test_tag_full) incluye secrets.h, que esta gitignored.
// OJO: .gitignore ignora "secrets.h" globalmente; la excepcion de arriba
// (!tests/host/mock/secrets.h) es lo que permite commitear este fichero.
#pragma once
#define AP_SSID  "UWB_TAG_AP"
#define AP_PASS  "mock-ap-pass"
#define STA_SSID "mock-ssid"
#define STA_PASS "mock-pass"
#define OTA_PASS "mock-ota-pass"
