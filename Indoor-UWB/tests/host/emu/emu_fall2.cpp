// emu_fall2.cpp - CASA CON 2 RESIDENTES (lote 41): un tag cae y el otro pasea.
// Mide: (1) el tag que cae se detecta igual con TDMA compartido; (2) el tag
// que pasea NO genera FP. Firmware real x2 (tagT1, tagT2), 6 anclas, TDMA 2
// slots 33 ms como el despliegue actual. Imprime fixes "nombre seed t x y z".
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "net.h"
#include "anchor_node.h"
// Reloj del harness: los cores extraidos usan millis() (backoff por ancla)
static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }
#include "tagT1_core.cpp"
#include "tagT2_core.cpp"

struct World {
  net::Channel ch;
  std::vector<AnchorNode> anchors;
  double t_ms = 0;
  World(uint64_t seed, int n_anchors) : ch(seed), anchors(n_anchors) {
    for (int i = 0; i < n_anchors; i++) {
      anchors[i].ID_PONG = i + 1;
      anchors[i].radio.x = tagT1::anchorsPos[i][0];
      anchors[i].radio.y = tagT1::anchorsPos[i][1];
      anchors[i].radio.z = tagT1::anchorsPos[i][2];
      ch.addNode(&anchors[i].radio);
    }
  }
  double now_ms() { return t_ms; }
  void step(double dt_ms) {
    t_ms += dt_ms;
    ch.deliverUntil(t_ms * 1e-3 / net::DTU_S);
    for (auto& a : anchors) { a.t_ms += dt_ms; a.step(); }
  }
};

#define NS tagT1
#define SUF T1
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4
#define NS tagT2
#define SUF T2
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4

static double lerp(double a, double b, double u) { return a + (b - a) * (0.5 - 0.5 * cos(3.14159265 * u)); }
static void walkxy(double t, double out[3], double seed) {
  out[0] = 5.3 + 3.5 * sin(0.25 * t + 0.3 * seed);
  out[1] = 3.175 + 2.0 * sin(0.36 * t + 1.1);
}
// residente 1: cae a los 20 s (como TrajFall de emu_fall)
struct TrajFall2 {
  double seed; TrajFall2(double s) : seed(s) {}
  void pos(double t, double out[3]) {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 20.6) out[2] = lerp(1.1, 0.25, (t - 20) / 0.6);
    else out[2] = 0.25 + 0.004 * sin(2 * 3.14159265 * 0.25 * t);
  }
};
// residente 2: pasea por la casa todo el rato (nunca baja de 1.0 m)
struct TrajWalk2 {
  double seed; TrajWalk2(double s) : seed(s) {}
  void pos(double t, double out[3]) {
    out[0] = 5.3 + 3.8 * sin(0.21 * t + 1.9 * seed);
    out[1] = 3.175 + 2.2 * sin(0.32 * t + 0.9);
    out[2] = 1.15 + 0.05 * sin(2.0 * t);
  }
};

// [lote 48f] ruido por enlace calibrado del CSV real (mismos params que 48e)
static double g_noise[6][4]; static bool g_noise_on = false;  // [3]=frac_pos (opcional, def 1.0 = NLOS positivo)

int main(int argc, char** argv) {
  if (argc > 1) {
    FILE* f = fopen(argv[1], "r");
    if (f) { int i = 0; char line[256];
             while (i < 6 && fgets(line, sizeof(line), f)) {
               double a, b, c, d = 1.0;
               if (sscanf(line, "%lf %lf %lf %lf", &a, &b, &c, &d) < 3) continue;
               g_noise[i][0] = a; g_noise[i][1] = b; g_noise[i][2] = c; g_noise[i][3] = d; i++;
             }
             fclose(f); g_noise_on = (i == 6);
             fprintf(stderr, "ruido calibrado: %s\n", g_noise_on ? "ON" : "FORMATO MALO"); }
  }
  for (uint64_t s = 1; s <= 6; s++) {
    World w(s, 6);
    TagRunner_T1 t1; t1.reset();
    TagRunner_T2 t2; t2.reset();
    // TDMA del despliegue actual: ciclo 66 ms, slot 33 ms, alineados
    t1.set_tdma(1, 66, 33, 0.0);
    t2.set_tdma(2, 66, 33, 0.0);
    int n1 = w.ch.addNode(t1.rad());
    int n2 = w.ch.addNode(t2.rad());
    if (g_noise_on) // [lote 48f] ambos tags, ambas direcciones
      for (int t = 0; t < 2; t++) {
        int tn = t ? n2 : n1;
        for (int i = 0; i < (int)w.anchors.size() && i < 6; i++)
          for (int dir = 0; dir < 2; dir++) {
            net::Link& L = dir ? w.ch.links[i][tn] : w.ch.links[tn][i];
            L.p_outlier = g_noise[i][0]; L.outlier_sigma_m = g_noise[i][1]; L.p_zero = g_noise[i][2]; L.outlier_p_pos = g_noise[i][3];
          }
      }
    TrajFall2 f1((double)s); TrajWalk2 w2((double)s);
    double p1[3], p2[3];
    while (w.now_ms() < 45000) {
      double t = w.now_ms() / 1000.0;
      f1.pos(t, p1); w2.pos(t, p2);
      t1.set_pos(p1[0], p1[1], p1[2]);
      t2.set_pos(p2[0], p2[1], p2[2]);
      t1.cycle_if(w, p1);
      t2.cycle_if(w, p2);
      w.step(0.5); t1.advance(0.5); t2.advance(0.5);
    }
    for (auto& f : t1.fxyz())
      printf("t1fall %lu %.3f %.4f %.4f %.4f\n", (unsigned long)s, f[3] / 1000.0, f[0], f[1], f[2]);
    for (auto& f : t2.fxyz())
      printf("t2walk %lu %.3f %.4f %.4f %.4f\n", (unsigned long)s, f[3] / 1000.0, f[0], f[1], f[2]);
    fprintf(stderr, "seed %lu: t1 fixes=%d/%d t2 fixes=%d/%d col=%ld drop=%ld\n",
            (unsigned long)s, t1.n_fixes(), t1.n_cycles(), t2.n_fixes(), t2.n_cycles(),
            w.ch.corrupted_frames, w.ch.dropped_frames);
  }
  return 0;
}
