// Host mock de Preferences (NVS) con inyeccion de cortes para las pruebas de
// recuperacion. Almacen en memoria compartido entre instancias (la NVS es
// una sola); los contadores simulan cortes de alimentacion por paso:
//   mock_pref_fail_put      - los proximos N putBytes/putUChar devuelven 0 SIN escribir
//   mock_pref_fail_getbytes - los proximos N getBytes devuelven 0 (no leido)
//   mock_pref_fail_getuchar - los proximos N getUChar devuelven el default
//   mock_pref_begin_ok      - si false, begin() falla (NVS no disponible)
#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
#include <vector>

static int mock_pref_fail_put = 0;
static int mock_pref_fail_getbytes = 0;
static int mock_pref_fail_getuchar = 0;
static bool mock_pref_begin_ok = true;

inline std::map<std::string, std::vector<uint8_t>>& mock_pref_store() {
  static std::map<std::string, std::vector<uint8_t>> s;
  return s;
}
inline void mock_pref_reset() {
  mock_pref_store().clear();
  mock_pref_fail_put = mock_pref_fail_getbytes = mock_pref_fail_getuchar = 0;
  mock_pref_begin_ok = true;
}

class Preferences {
public:
  bool begin(const char* ns, bool readOnly) {
    (void)readOnly;
    if (!mock_pref_begin_ok) return false;
    _ns = ns ? ns : "";
    _ns += "/";
    return true;
  }
  void end() {}
  size_t putBytes(const char* key, const void* value, size_t len) {
    if (mock_pref_fail_put > 0) { mock_pref_fail_put--; return 0; }  // corte: nada escrito
    mock_pref_store()[_ns + key] =
        std::vector<uint8_t>((const uint8_t*)value, (const uint8_t*)value + len);
    return len;
  }
  size_t getBytes(const char* key, void* buf, size_t maxLen) {
    if (mock_pref_fail_getbytes > 0) { mock_pref_fail_getbytes--; return 0; }
    auto it = mock_pref_store().find(_ns + key);
    if (it == mock_pref_store().end() || it->second.size() > maxLen) return 0;
    memcpy(buf, it->second.data(), it->second.size());
    return it->second.size();
  }
  size_t getBytesLen(const char* key) {
    auto it = mock_pref_store().find(_ns + key);
    return it == mock_pref_store().end() ? 0 : it->second.size();
  }
  size_t putUChar(const char* key, uint8_t value) { return putBytes(key, &value, 1); }
  uint8_t getUChar(const char* key, uint8_t def = 0) {
    if (mock_pref_fail_getuchar > 0) { mock_pref_fail_getuchar--; return def; }
    auto it = mock_pref_store().find(_ns + key);
    if (it == mock_pref_store().end() || it->second.size() != 1) return def;
    return it->second[0];
  }
private:
  std::string _ns;
};
