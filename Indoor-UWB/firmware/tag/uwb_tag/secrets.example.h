// Copy to secrets.h (gitignored) and fill in. Never commit secrets.h.
#pragma once
#define AP_SSID  "UWB_TAG_AP"
#define AP_PASS  "change-me-min-8-chars"
#define STA_SSID "your-wifi-ssid"
#define STA_PASS "your-wifi-password"
// Only needed if you compile with -DENABLE_OTA=true
#define OTA_PASS "change-me-ota-password"
