// link_noise_io.h - lector ESTRICTO del fichero de ruido por enlace
// (UWB_LINK_NOISE / argumentos de emu_fall y emu_fall2). Sustituye a tres
// copias de sscanf que aceptaban nan/inf, rangos absurdos, lineas basura y
// ficheros de 3 columnas sin avisar.
//
// CONTRATO
//   * Lineas vacias y las que empiezan por '#' se ignoran.
//   * Exactamente 6 lineas de datos (una por ancla). Mas o menos => error.
//   * Cada linea: 3 o 4 numeros completos (strtod sin basura detras), finitos:
//       p_outlier in [0,1], sigma_outlier_m in [0,10], p_cero in [0,1],
//       frac_pos in [0,1] (4a col).
//   * 3 columnas = formato antiguo SIN frac_pos. Se acepta, pero frac_pos=1.0
//     ([SUPUESTO] todo-positivo, NO calibrado; ver tests/results/trace_inventory.txt)
//     y se avisa en stderr. Mezclar lineas de 3 y 4 columnas => error.
//     UWB_LINK_NOISE_REQUIRE_4COL=1 rechaza el formato de 3 columnas.
//   * Lineas > 511 caracteres, NUL y CR interior => error.
//   * Cualquier error: parse_link_noise devuelve false y escribe el motivo con
//     numero de linea; los llamadores abortan (exit 2) en vez de seguir sin ruido.
#pragma once
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <fstream>
#include <string>

namespace linknoise {

static inline bool parse_link_noise(const char* path, double nz[6][4], char* err, size_t errn,
                                    int* ncols_out = nullptr, bool require4 = false) {
  std::ifstream f(path, std::ios::binary);
  if (!f) { snprintf(err, errn, "no se puede abrir %s", path); return false; }
  std::string row; int ln = 0, i = 0, cols_seen = 0;
  bool ok = true;
  while (ok && std::getline(f, row)) {
    ln++;
    if (row.size() > 511 || row.find('\0') != std::string::npos) {
      snprintf(err, errn, "linea %d demasiado larga o con NUL", ln); ok = false; break;
    }
    if (!row.empty() && row.back() == '\r') row.pop_back();
    if (row.find('\r') != std::string::npos) {
      snprintf(err, errn, "linea %d: CR interior invalido", ln); ok = false; break;
    }
    const char* line = row.c_str();
    const char* s = line; while (*s == ' ' || *s == '\t') s++;
    if (*s == '#' || *s == '\n' || *s == '\r' || *s == '\0') continue;
    double v[5]; int n = 0; char* e;
    while (true) {
      while (*s == ' ' || *s == '\t') s++;
      if (*s == '\n' || *s == '\r' || *s == '\0') break;
      if (n == 5) { n = 6; break; }
      v[n] = strtod(s, &e);
      if (e == s || !(*e == ' ' || *e == '\t' || *e == '\n' || *e == '\r' || *e == '\0')) { snprintf(err, errn, "linea %d: valor no numerico", ln); ok = false; break; }
      if (!std::isfinite(v[n])) { snprintf(err, errn, "linea %d: valor no finito", ln); ok = false; break; }
      n++; s = e;
    }
    if (!ok) break;
    if (n != 3 && n != 4) { snprintf(err, errn, "linea %d: %d columnas (se admiten 3 o 4)", ln, n > 5 ? 5 : n); ok = false; break; }
    if (i >= 6) { snprintf(err, errn, "linea %d: mas de 6 lineas de datos", ln); ok = false; break; }
    if (cols_seen && cols_seen != n) { snprintf(err, errn, "linea %d: mezcla de 3 y 4 columnas", ln); ok = false; break; }
    cols_seen = n;
    if (n == 3 && require4) { snprintf(err, errn, "linea %d: 3 columnas rechazadas (UWB_LINK_NOISE_REQUIRE_4COL=1)", ln); ok = false; break; }
    double fp = n == 4 ? v[3] : 1.0;
    if (v[0] < 0 || v[0] > 1 || v[2] < 0 || v[2] > 1 || fp < 0 || fp > 1 || v[1] < 0 || v[1] > 10) {
      snprintf(err, errn, "linea %d: valor fuera de rango (p in [0,1], sigma in [0,10] m, frac_pos in [0,1])", ln); ok = false; break;
    }
    nz[i][0] = v[0]; nz[i][1] = v[1]; nz[i][2] = v[2]; nz[i][3] = fp; i++;
  }
  if (f.bad()) { snprintf(err, errn, "error de lectura"); ok = false; }
  if (ok && i != 6) { snprintf(err, errn, "%d lineas de datos (se esperan 6)", i); ok = false; }
  if (ok) {
    if (ncols_out) *ncols_out = cols_seen;
    if (cols_seen == 3)
      fprintf(stderr, "[UWB_LINK_NOISE] AVISO: %s tiene 3 columnas: frac_pos=1.0 es SUPUESTO todo-positivo, NO calibrado\n", path);
  }
  return ok;
}

// Atajo para los llamadores: aborta con exit(2) si el fichero no es valido.
static inline void load_or_die(const char* path, double nz[6][4], const char* who) {
  char err[160];
  const char* r4 = getenv("UWB_LINK_NOISE_REQUIRE_4COL");
  if (!parse_link_noise(path, nz, err, sizeof(err), nullptr, r4 && r4[0] == '1')) {
    fprintf(stderr, "[%s] FICHERO DE RUIDO INVALIDO (%s): %s\n", who, path, err);
    exit(2);
  }
}

}  // namespace linknoise
