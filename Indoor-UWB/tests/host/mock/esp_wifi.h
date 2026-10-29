#pragma once
enum wifi_ps_type_t { WIFI_PS_NONE, WIFI_PS_MIN_MODEM, WIFI_PS_MAX_MODEM };
inline void esp_wifi_set_ps(wifi_ps_type_t) {}
