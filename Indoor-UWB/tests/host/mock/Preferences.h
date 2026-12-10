// Host mock de Preferences (NVS) con inyeccion de cortes para las pruebas de
// recuperacion. Almacen en memoria compartido entre instancias (la NVS es
// una sola); los contadores simulan cortes de alimentacion por paso:
//   mock_pref_fail_put      - los proximos N putBytes/putUChar devuelven 0 SIN escribir
//   mock_pref_fail_getbytes - los proximos N getBytes devuelven 0 (no leido)
//   mock_pref_fail_getuchar - los proximos N getUChar devuelven el default
//   mock_pref_begin_ok      - si false, begin() falla (NVS no disponible)
//   mock_pref_fail_put_at   - el N-esimo put (1-based desde el reset) devuelve 0 SIN escribir;
//                             permite cortar en un put concreto (1=staging, 2=indice, 3=activacion)
//   mock_pref_corrupt_put_at- el N-esimo put escribe con bytes cambiados (corte a mitad de
//                             escritura: el tamaño cuadra, el contenido no)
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
static int mock_pref_fail_put_at = 0;
static int mock_pref_corrupt_put_at = 0;
static int mock_pref_put_count = 0;
static int mock_pref_fail_getbytes_at = 0;  // el N-esimo getBytes (1-based) devuelve 0
static int mock_pref_getbytes_count = 0;

inline std::map<std::string, std::vector<uint8_t>>& mock_pref_store() {
  static std::map<std::string, std::vector<uint8_t>> s;
  return s;
}
inline void mock_pref_reset() {
  mock_pref_store().clear();
  mock_pref_fail_put = mock_pref_fail_getbytes = mock_pref_fail_getuchar = 0;
  mock_pref_begin_ok = true;
  mock_pref_fail_put_at = mock_pref_corrupt_put_at = mock_pref_put_count = 0;
  mock_pref_fail_getbytes_at = mock_pref_getbytes_count = 0;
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
    ++mock_pref_put_count;
    if (mock_pref_fail_put > 0) { mock_pref_fail_put--; return 0; }  // corte: nada escrito
    if (mock_pref_fail_put_at > 0 && mock_pref_put_count == mock_pref_fail_put_at) return 0;
    std::vector<uint8_t> v((const uint8_t*)value, (const uint8_t*)value + len);
    if (mock_pref_corrupt_put_at > 0 && mock_pref_put_count == mock_pref_corrupt_put_at && !v.empty())
      v[v.size() / 2] ^= 0xFF;  // corte a mitad: tamaño OK, contenido no
    mock_pref_store()[_ns + key] = std::move(v);
    return len;
  }
  size_t getBytes(const char* key, void* buf, size_t maxLen) {
    ++mock_pref_getbytes_count;
    if (mock_pref_fail_getbytes > 0) { mock_pref_fail_getbytes--; return 0; }
    if (mock_pref_fail_getbytes_at > 0 && mock_pref_getbytes_count == mock_pref_fail_getbytes_at)
      return 0;  // corte en la relectura: la escritura SI llego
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
