// test_link_noise_io.cpp - pruebas (incl. mutacionales) del lector estricto. [simulado/host]
#include "link_noise_io.h"
#include <string>
#include <unistd.h>
#include <vector>
static int fails = 0, runs = 0;
static std::string tmpf(const std::string& body) {
  static int k = 0; char nm[64]; snprintf(nm, sizeof nm, "/tmp/lnio_%d_%d.txt", (int)getpid(), k++);
  FILE* f = fopen(nm, "w"); fwrite(body.data(), 1, body.size(), f); fclose(f); return nm;
}
static const char* GOOD4 = "0.0014 0.45 0.0 1.0\n0.0035 0.39 0.0028 1.0\n0.0119 0.69 0.0042 0.294\n0.007 0.39 0.0028 1.0\n0.0007 0.31 0.0021 1.0\n0.0035 0.37 0.0014 1.0\n";
static const char* GOOD3 = "0.0014 0.45 0.0\n0.0035 0.39 0.0028\n0.0119 0.69 0.0042\n0.007 0.39 0.0028\n0.0007 0.31 0.0021\n0.0035 0.37 0.0014\n";
static bool run(const std::string& body, std::string* why = nullptr, int* nc = nullptr, bool r4 = false, double out[6][4] = nullptr) {
  double nz[6][4]; char err[160] = ""; std::string p = tmpf(body);
  bool ok = linknoise::parse_link_noise(p.c_str(), nz, err, sizeof err, nc, r4);
  if (out && ok) memcpy(out, nz, sizeof nz);
  if (why) { *why = err; }
  remove(p.c_str());
  return ok;
}
#define EXPECT(c, msg) do { runs++; if (!(c)) { fails++; printf("FAIL: %s\n", msg); } } while (0)
static std::string repl(std::string s, const std::string& a, const std::string& b) { size_t i = s.find(a); if (i != std::string::npos) s.replace(i, a.size(), b); return s; }
int main() {
  std::string w; int nc = 0; double o[6][4];
  EXPECT(run(GOOD4, &w, &nc, false, o) && nc == 4 && o[2][3] == 0.294, "4col valido");
  EXPECT(run(GOOD3, &w, &nc, false, o) && nc == 3 && o[2][3] == 1.0, "3col valido -> frac_pos 1.0 (SUPUESTO)");
  EXPECT(!run(GOOD3, &w, nullptr, true) && w.find("REQUIRE_4COL") != std::string::npos, "3col rechazado con REQUIRE_4COL");
  EXPECT(run(std::string("# comentario\n\n") + GOOD4 + "\n# fin\n"), "comentarios y lineas vacias");
  EXPECT(run(repl(GOOD4, "0.0014", "  0.0014"), &w), "espacios iniciales");
  EXPECT(!run(repl(GOOD4, "0.45", std::string("0.45\0junk",9))), "NUL interior rechazado");
  EXPECT(!run(repl(GOOD4, "0.45", "0.45\rjunk")), "CR interior rechazado");
  // mutaciones: cada una DEBE fallar
  struct M { const char* name; std::string body; const char* frag; };
  std::vector<M> ms = {
    {"nan", repl(GOOD4, "0.45", "nan"), "no finito"},
    {"inf", repl(GOOD4, "0.45", "inf"), "no finito"},
    {"-inf", repl(GOOD4, "0.39", "-inf"), "no finito"},
    {"NaN mayusculas", repl(GOOD4, "0.0042", "NaN"), "no finito"},
    {"basura detras", repl(GOOD4, "0.45", "0.45abc"), "no numerico"},
    {"texto", repl(GOOD4, "0.45", "abc"), "no numerico"},
    {"hex", repl(GOOD4, "0.45", "0x1p-1"), "no"},   // strtod acepta hex: finito 0.5 -> debe ser aceptado, ver abajo
    {"p>1", repl(GOOD4, "0.0014", "1.5"), "fuera de rango"},
    {"p negativa", repl(GOOD4, "0.0014", "-0.1"), "fuera de rango"},
    {"p_cero>1", repl(GOOD4, "0.0042", "2"), "fuera de rango"},
    {"frac_pos>1", repl(GOOD4, "0.294", "1.2"), "fuera de rango"},
    {"frac_pos<0", repl(GOOD4, "0.294", "-0.2"), "fuera de rango"},
    {"sigma enorme", repl(GOOD4, "0.45", "99"), "fuera de rango"},
    {"5 columnas", repl(GOOD4, "0.0014 0.45 0.0 1.0", "0.0014 0.45 0.0 1.0 7"), "columnas"},
    {"2 columnas", repl(GOOD4, "0.0014 0.45 0.0 1.0", "0.0014 0.45"), "columnas"},
    {"mezcla 3/4", repl(GOOD4, "0.0035 0.39 0.0028 1.0", "0.0035 0.39 0.0028"), "mezcla"},
    {"7 lineas", std::string(GOOD4) + "0.1 0.1 0.1 1.0\n", "mas de 6"},
    {"5 lineas", "0.1 0.1 0.1 1\n0.1 0.1 0.1 1\n0.1 0.1 0.1 1\n0.1 0.1 0.1 1\n0.1 0.1 0.1 1\n", "se esperan 6"},
    {"vacio", "", "se esperan 6"},
    {"solo comentarios", "# nada\n", "se esperan 6"},
    {"linea larga", std::string(600, '1') + "\n", "larga"},
    {"coma decimal", repl(GOOD4, "0.45", "0,45"), "no numerico"},
  };
  for (auto& m : ms) {
    bool ok = run(m.body, &w);
    if (std::string(m.name) == "hex") { EXPECT(ok, "hex finito 0x1p-1=0.5 es un numero valido (aceptado)"); continue; }
    EXPECT(!ok, m.name);
    if (!ok) { EXPECT(w.find(m.frag) != std::string::npos, (std::string(m.name) + ": motivo '" + w + "' sin '" + m.frag + "'").c_str()); }
  }
  { double nz[6][4]; char err[160]; EXPECT(!linknoise::parse_link_noise("/tmp/no_existe_lnio.txt", nz, err, sizeof err), "fichero ausente"); }
  // los traces reales del repo deben parsear
  const char* real[] = {"host/emu/traces/link_noise_bias_diag_x1_4col.txt", "host/emu/traces/link_noise_bias_diag_x10_positive.txt",
                        "host/emu/traces/link_noise_casa_real_s8.txt", "host/emu/traces/link_noise_csv_20251125_120726.txt"};
  for (auto* p : real) { double nz[6][4]; char err[160] = ""; int c = 0;
    bool ok = linknoise::parse_link_noise(p, nz, err, sizeof err, &c); EXPECT(ok, (std::string("trace real ") + p + ": " + err).c_str()); }
  printf("%s: %d comprobaciones, %d fallos\n", fails ? "FAIL" : "OK", runs, fails);
  return fails ? 1 : 0;
}
