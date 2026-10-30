// emu_fall.cpp - FUSION UWB+CSI, lado UWB: firma de caida en el stream de
// fixes del firmware REAL. Trayectorias: caida, sentarse rapido, agacharse,
// tumbarse, soltar el tag. Imprime fixes (t,x,y,z) para analisis en Python.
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
#include "tagA_core.cpp"

struct World {
  net::Channel ch;
  std::vector<AnchorNode> anchors;
  double t_ms = 0;
  World(uint64_t seed, int n_anchors, int drop_idx = -1) : ch(seed) {
    int total = drop_idx >= 0 ? n_anchors + 1 : n_anchors;
    anchors.reserve(n_anchors);
    for (int i = 0; i < total; i++) {
      if (i == drop_idx) continue;  // esta ancla esta apagada
      anchors.emplace_back();
      auto& a = anchors.back();
      a.ID_PONG = i + 1;
      a.radio.x = tagA::anchorsPos[i][0];
      a.radio.y = tagA::anchorsPos[i][1];
      a.radio.z = tagA::anchorsPos[i][2];
      ch.addNode(&a.radio);
    }
  }
  double now_ms() { return t_ms; }
  void step(double dt_ms) {
    t_ms += dt_ms;
    ch.deliverUntil(t_ms * 1e-3 / net::DTU_S);
    for (auto& a : anchors) { a.t_ms += dt_ms; a.step(); }
  }
};

// [lote 48e] ruido por enlace calibrado del CSV real (p_outlier sigma_m p_zero)
static double g_noise[6][4]; static bool g_noise_on = false;  // [3]=frac_pos (opcional, def 1.0 = NLOS positivo)

#define NS tagA
#define SUF A
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4

struct Traj { virtual void pos(double t_s, double out[3]) = 0; virtual ~Traj() {} };
static double lerp(double a, double b, double u) { return a + (b - a) * (0.5 - 0.5 * cos(3.14159265 * u)); }
static void walkxy(double t, double out[3], double seed) {
  out[0] = 5.3 + 3.5 * sin(0.25 * t + 0.3 * seed);
  out[1] = 3.175 + 2.0 * sin(0.36 * t + 1.1);
}
// caida a los 20 s: z 1.1 -> 0.25 en 0.6 s, luego quieto en el suelo
struct TrajFall : Traj {
  double seed; TrajFall(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 20.6) out[2] = lerp(1.1, 0.25, (t - 20) / 0.6);
    else out[2] = 0.25 + 0.004 * sin(2 * 3.14159265 * 0.25 * t); // respiracion
  }
};
// sentarse rapido a los 20 s: z 1.1 -> 0.45 en 1.2 s
struct TrajSitFast : Traj {
  double seed; TrajSitFast(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 21.2) out[2] = lerp(1.1, 0.45, (t - 20) / 1.2);
    else out[2] = 0.45 + 0.02 * sin(0.8 * t);
  }
};
// agacharse a recoger algo: baja a 0.3, 2 s abajo, sube
struct TrajPick : Traj {
  double seed; TrajPick(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(t, out, seed);
    if (t < 20 || t >= 24) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 21) out[2] = lerp(1.1, 0.3, t - 20);
    else if (t < 23) out[2] = 0.3;
    else out[2] = lerp(0.3, 1.1, t - 23);
  }
};
// tumbarse en el sofa: baja lento a 0.35 en 2.5 s
struct TrajLie : Traj {
  double seed; TrajLie(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 22.5) out[2] = lerp(1.1, 0.35, (t - 20) / 2.5);
    else out[2] = 0.35 + 0.004 * sin(2 * 3.14159265 * 0.25 * t);
  }
};
// caida LENTA (arrastre/desmayo): z 1.1 -> 0.25 en 3.5 s, vz max ~-0.24 m/s
// -> la regla rapida (vz<-0.65) NO la ve; la cubre la regla lenta (lote 36)
struct TrajSlowFall : Traj {
  double seed; TrajSlowFall(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 23.5) out[2] = lerp(1.1, 0.25, (t - 20) / 3.5);
    else out[2] = 0.25 + 0.004 * sin(2 * 3.14159265 * 0.25 * t); // respiracion
  }
};
// dormir en el suelo / colchon bajo: baja lento (4 s) a z=0.15 y se queda
// quieto durmiendo. NO es una caida: es el no-evento de larga duracion que
// estresa la regla lenta (lote 36b) - firma identica: z baja sostenida+quietud
struct TrajSleepFloor : Traj {
  double seed; TrajSleepFloor(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed);
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 24) out[2] = lerp(1.1, 0.15, (t - 20) / 4.0);
    else out[2] = 0.15 + 0.004 * sin(2 * 3.14159265 * 0.25 * t); // respiracion
  }
};
// soltar el tag (se cae el dispositivo, la persona sigue andando)
struct TrajDropTag : Traj {
  double seed; TrajDropTag(double s) : seed(s) {}
  void pos(double t, double out[3]) override {
    walkxy(fmin(t, 20.0), out, seed); // el tag se queda donde cayo
    if (t < 20) out[2] = 1.1 + 0.08 * sin(2.2 * t);
    else if (t < 20.4) out[2] = lerp(1.1, 0.05, (t - 20) / 0.4);
    else out[2] = 0.05; // suelo, SIN respiracion
  }
};

template <typename TR, typename TJ>
static void run(const char* name, uint64_t seed, TJ& traj, int n_anchors, int drop_idx) {
  World w(seed, n_anchors, drop_idx);
  TR tag; tag.reset();
  tag.radio.x = 3.9; tag.radio.y = 2.0; tag.radio.z = 1.1;
  int tag_node = w.ch.addNode(&tag.radio);
  if (g_noise_on)   // [lote 48e] aplica a ambas direcciones de cada enlace
    for (int i = 0; i < (int)w.anchors.size() && i < 6; i++) {
      for (int dir = 0; dir < 2; dir++) {
        net::Link& L = dir ? w.ch.links[i][tag_node] : w.ch.links[tag_node][i];
        L.p_outlier = g_noise[i][0]; L.outlier_sigma_m = g_noise[i][1]; L.p_zero = g_noise[i][2]; L.outlier_p_pos = g_noise[i][3];
      }
    }
  double truth[3]; traj.pos(0, truth);
  double p[3];
  while (w.now_ms() < 45000) {
    traj.pos(w.now_ms() / 1000.0, p);
    tag.radio.x = p[0]; tag.radio.y = p[1]; tag.radio.z = p[2];
    tag.run_cycle(w, truth);
    w.step(0.5); tag.t_ms += 0.5;
  }
  for (auto& f : tag.fixes_xyz)
    printf("%s %lu %.3f %.4f %.4f %.4f\n", name, (unsigned long)seed, f[3] / 1000.0, f[0], f[1], f[2]);
}

int main(int argc, char** argv) {
  int na = argc > 1 ? atoi(argv[1]) : 6;      // anclas activas (5 = una caida)
  int di = argc > 2 ? atoi(argv[2]) : -1;     // indice de la ancla apagada
  if (argc > 3) {                             // [lote 48c] traza de cadencia real (ms/ciclo)
    FILE* f = fopen(argv[3], "r");
    if (f) { double v; while (fscanf(f, "%lf", &v) == 1) g_cadence_trace_ms.push_back((long)llround(v)); fclose(f);
             fprintf(stderr, "cadencia trace: %zu periodos\n", g_cadence_trace_ms.size()); }
    else fprintf(stderr, "AVISO: no se pudo abrir %s\n", argv[3]);
  }
  if (argc > 4) {                             // [lote 48e] ruido por enlace calibrado
    FILE* f = fopen(argv[4], "r");
    if (f) { int i = 0; char line[256];
             while (i < 6 && fgets(line, sizeof(line), f)) {
               double a, b, c, d = 1.0;
               if (sscanf(line, "%lf %lf %lf %lf", &a, &b, &c, &d) < 3) continue;
               g_noise[i][0] = a; g_noise[i][1] = b; g_noise[i][2] = c; g_noise[i][3] = d; i++;
             }
             fclose(f); g_noise_on = (i == 6);
             fprintf(stderr, "ruido calibrado: %s\n", g_noise_on ? "ON (6 enlaces)" : "FORMATO MALO"); }
  }
  const char* pfx = na == 6 ? "" : "_a5";
  char nm[32];
  // Bounded seed controls for repeatable synthetic sensitivity tests.
  auto positive = [](const char* text, uint64_t limit, uint64_t* out) {
    if (!text || !*text) return false;
    uint64_t v = 0;
    for (const char* p = text; *p; ++p) {
      if (*p < '0' || *p > '9' || v > (limit - (uint64_t)(*p - '0')) / 10) return false;
      v = v * 10 + (uint64_t)(*p - '0');
    }
    if (!v || v > limit) return false;
    *out = v; return true;
  };
  uint64_t nseeds = 6, seed0 = 1;
  if ((argc > 5 && !positive(argv[5], 1000, &nseeds)) ||
      (argc > 6 && !positive(argv[6], 1000000, &seed0)) || argc > 7) {
    fprintf(stderr, "FAIL: seed count 1..1000, first seed 1..1000000\n");
    return 2;
  }
  for (uint64_t s = seed0; s < seed0 + (uint64_t)nseeds; s++) {
    TrajFall f((double)s);  snprintf(nm, 32, "fall%s", pfx);       run<TagRunner_A>(nm, s, f, na, di);
    TrajSlowFall slf((double)s); snprintf(nm, 32, "slowfall%s", pfx); run<TagRunner_A>(nm, s, slf, na, di);
    TrajSleepFloor sl((double)s); snprintf(nm, 32, "sleepfloor%s", pfx); run<TagRunner_A>(nm, s, sl, na, di);
    TrajSitFast sf((double)s); snprintf(nm, 32, "sitfast%s", pfx); run<TagRunner_A>(nm, s, sf, na, di);
    TrajPick pk((double)s);   snprintf(nm, 32, "pick%s", pfx);     run<TagRunner_A>(nm, s, pk, na, di);
    TrajLie li((double)s);    snprintf(nm, 32, "lie%s", pfx);      run<TagRunner_A>(nm, s, li, na, di);
    TrajDropTag dt((double)s); snprintf(nm, 32, "droptag%s", pfx); run<TagRunner_A>(nm, s, dt, na, di);
  }
  return 0;
}
