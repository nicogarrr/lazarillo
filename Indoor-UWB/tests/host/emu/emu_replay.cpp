// emu_replay.cpp - [lote 48d] Equivalencia solver: rejuega las distancias por
// ancla de un CSV REAL por el pipeline COMPLETO del firmware (median + kalman
// distancia + plausibilidad + WLSQ + quality + Gauss-Newton + smooth + kalman
// posicion + floor fix) y compara el fix resultante con el x,y que el sistema
// real grabo ese mismo ciclo. Cuantifica cuanto se desvia el firmware actual
// (emulado) del comportamiento que produjo el CSV.
// Uso: emu_replay CSV [cadencia_trace.txt]
// Salida: "row t_ms x_emu y_emu z_emu x_csv y_csv" por fila con fix.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "net.h"
#include "anchor_node.h"
// Reloj del harness: los cores extraidos usan millis() (backoff por ancla).
// [adaptacion publicacion: shim como en emu_fall.cpp; el envio no compilaba sin el]
static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }
#include "tagA_core.cpp"

struct World {                 // mundo minimo: solo reloj (replay no usa radio)
  double t_ms = 0;
  double now_ms() { return t_ms; }
  void step(double dt_ms) { t_ms += dt_ms; }
};

#define NS tagA
#define SUF A
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4

int main(int argc, char** argv) {
  if (argc < 2) { fprintf(stderr, "uso: emu_replay CSV [trace]\n"); return 1; }
  FILE* f = fopen(argv[1], "r");
  if (!f) { fprintf(stderr, "no abro %s\n", argv[1]); return 1; }
  // cabecera -> indices de columnas anchor_*_dist y x,y
  char line[4096];
  if (!fgets(line, sizeof line, f)) return 1;
  int acol[6]; int na = 0; int xcol = -1, ycol = -1, col = 0;
  for (char* tok = strtok(line, ",\n"); tok; tok = strtok(nullptr, ",\n"), col++) {
    if (strstr(tok, "anchor") && strstr(tok, "dist") && na < 6) acol[na++] = col;
    else if (strcmp(tok, "x") == 0) xcol = col;
    else if (strcmp(tok, "y") == 0) ycol = col;
  }
  std::vector<std::array<double,2>> csv_xy;
  while (fgets(line, sizeof line, f)) {
    std::array<double,6> row{}; std::array<double,2> xy{};
    int c = 0, ai = 0;
    for (char* tok = strtok(line, ",\n"); tok; tok = strtok(nullptr, ",\n"), c++) {
      for (int k = 0; k < na; k++) if (c == acol[k]) row[k] = atof(tok);
      if (c == xcol) xy[0] = atof(tok);
      if (c == ycol) xy[1] = atof(tok);
    }
    for (int k = na; k < 6; k++) row[k] = 0; // anclas ausentes en el CSV = fallidas
    g_replay_rows.push_back(row);
    csv_xy.push_back(xy);
  }
  fclose(f);
  if (argc > 2) {
    FILE* ft = fopen(argv[2], "r");
    if (ft) { double v; while (fscanf(ft, "%lf", &v) == 1) g_cadence_trace_ms.push_back((long)llround(v)); fclose(ft); }
  }
  fprintf(stderr, "replay: %zu filas, %d anclas, traza=%zu\n",
          g_replay_rows.size(), na, g_cadence_trace_ms.size());

  World w;
  TagRunner_A tag;
  tag.reset(); tag.tag_id = 1;  // tag 1, constantes del sketch
  double truth[3] = {0, 0, 0};
  size_t last_fixes = 0;
  while (g_replay_idx < g_replay_rows.size()) {
    tag.run_cycle(w, truth);
    if (tag.fixes_xyz.size() > last_fixes) {  // fix nuevo: fila consumida
      last_fixes = tag.fixes_xyz.size();
      auto& fx = tag.fixes_xyz.back();
      size_t row = g_replay_idx - 1;
      printf("%zu %.0f %.4f %.4f %.4f %.6f %.6f\n", row, fx[3],
             fx[0], fx[1], fx[2], csv_xy[row][0], csv_xy[row][1]);
    }
    w.step(0.5);
    if (w.now_ms() > 3e6) break; // seguro anti-bucle
  }
  fprintf(stderr, "fixes: %d de %zu filas\n", tag.fixes, g_replay_rows.size());
  return 0;
}
