// SIMULADO: channel tick 0.1ms, RF/timing no validados en hardware.
// Limitacion: deliverUntil puede pisar r.cur con dos tramas en el mismo tick.
// multitag.cpp - Barrido multi-tag (6-12) x slot TDMA x frecuencia, con
// escenarios de despliegue: equipo de futsal (chalecos), residencia
// (paseo lento), tienda (paseo medio). Mide por tag: fix rate, latencia,
// CEP95; y del aire: colisiones, utilizacion de airtime, drops.
#include <cstdio>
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
#include "tagT3_core.cpp"
#include "tagT4_core.cpp"
#include "tagT5_core.cpp"
#include "tagT6_core.cpp"
#include "tagT7_core.cpp"
#include "tagT8_core.cpp"
#include "tagT9_core.cpp"
#include "tagT10_core.cpp"
#include "tagT11_core.cpp"
#include "tagT12_core.cpp"
#include "tagT13_core.cpp"
#include "tagT14_core.cpp"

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
    g_now_ms = (unsigned long)t_ms;
    ch.deliverUntil(t_ms * 1e-3 / net::DTU_S);
    for (auto& a : anchors) { a.t_ms += dt_ms; a.step(); }
  }
};

#define NS tagT1
#define SUF T1
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT2
#define SUF T2
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT3
#define SUF T3
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT4
#define SUF T4
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT5
#define SUF T5
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT6
#define SUF T6
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT7
#define SUF T7
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT8
#define SUF T8
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT9
#define SUF T9
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT10
#define SUF T10
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT11
#define SUF T11
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#define NS tagT12
#define SUF T12
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY

#define NS tagT13
#define SUF T13
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY

#define NS tagT14
#define SUF T14
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef LOOP_BATCH4
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY

static ITagNode* make_tag(int i) {
  switch (i) {
    case 0: return new TagRunner_T1();  case 1: return new TagRunner_T2();
    case 2: return new TagRunner_T3();  case 3: return new TagRunner_T4();
    case 4: return new TagRunner_T5();  case 5: return new TagRunner_T6();
    case 6: return new TagRunner_T7();  case 7: return new TagRunner_T8();
    case 8: return new TagRunner_T9();  case 9: return new TagRunner_T10();
    case 10: return new TagRunner_T11(); case 11: return new TagRunner_T12();
    case 12: return new TagRunner_T13(); case 13: return new TagRunner_T14();
    default: std::abort();
  }
}

// Trayectorias con fase por tag -------------------------------------------
struct TrajM {
  int kind; double phase;
  TrajM(int k, double ph) : kind(k), phase(ph) {}
  // kind 0=futsal ~4.5m/s, 1=residencia ~0.6m/s, 2=tienda ~1.0m/s
  void pos(double t, double out[3]) {
    double tp = t + phase;
    if (kind == 0) {
      out[0] = 5.3 + 4.0 * sin(1.05 * tp);
      out[1] = 3.175 + 2.3 * sin(1.65 * tp + 1.1);
      out[2] = 1.1 + 0.2 * sin(3.0 * tp);
    } else if (kind == 1) {
      out[0] = 5.3 + 3.5 * sin(0.11 * tp);
      out[1] = 3.175 + 2.0 * sin(0.17 * tp + 0.7);
      out[2] = 1.2;
    } else {
      out[0] = 5.3 + 3.8 * sin(0.21 * tp);
      out[1] = 3.175 + 2.2 * sin(0.32 * tp + 0.9);
      out[2] = 1.2;
    }
  }
};

struct Row {
  const char* scen; int n_tags; long slot_ms; int aligned;
  double fix_min, fix_mean, lat_p95, cep95_mean, airtime_pct;
  long collisions, drops;
};

static Row run_config(const char* scen, int kind, int n_tags, long slot_ms,
                      bool aligned, uint64_t seed, double dur_s) {
  World w(seed, 6);
  std::vector<ITagNode*> tags;
  std::vector<TrajM> trajs;
  const double csv_bias[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09};
  long cycle = n_tags * slot_ms;
  for (int i = 0; i < n_tags; i++) {
    ITagNode* t = make_tag(i);
    t->set_interleave(true); // barrido reanudable: los tags comparten el aire (sin esto, 0 colisiones estructurales)
    // fase: alineado = epoch compartido (SNTP); desalineado = fase aleatoria.
    // El hash mezcla seed MULTIPLICATIVAMENTE por tag: con "+ seed" la seed solo
    // desplazaba la epoca global y las fases RELATIVAS nunca cambiaban entre
    // semillas (medido ronda 2: col identicas en las 5 semillas para N=5,8,14).
    uint64_t h = (uint64_t)(i + 1) * 0x9E3779B97F4A7C15ULL ^ (uint64_t)seed * 0xBF58476D1CE4E5B9ULL;
    h ^= h >> 29; h *= 0xBF58476D1CE4E5B9ULL; h ^= h >> 32; // splitmix64 final
    double off = aligned ? 0.0 : (double)(h % (unsigned long)cycle);
    t->set_tdma(i + 1, cycle, slot_ms, off);
    tags.push_back(t);
    trajs.emplace_back(kind, i * 3.7);
    w.ch.addNode(t->rad());
    for (int a = 0; a < 6; a++) w.ch.links[6 + i][a].bias_m = csv_bias[a];
  }
  double p[3];
  while (w.now_ms() < dur_s * 1000) {
    for (int i = 0; i < n_tags; i++) {
      trajs[i].pos(w.now_ms() / 1000.0, p);
      tags[i]->set_pos(p[0], p[1], p[2]);
      tags[i]->cycle_if(w, p);
    }
    w.step(0.1); // tick fino: los intercambios ceden y los tags comparten el aire de verdad
  }
  Row r; r.scen = scen; r.n_tags = n_tags; r.slot_ms = slot_ms; r.aligned = aligned ? 1 : 0;
  r.fix_min = 1; r.fix_mean = 0; r.cep95_mean = 0;
  std::vector<double> lats;
  for (int i = 0; i < n_tags; i++) {
    double fr = tags[i]->n_cycles() ? (double)tags[i]->n_fixes() / tags[i]->n_cycles() : 0;
    if (fr < r.fix_min) r.fix_min = fr;
    r.fix_mean += fr;
    std::vector<double> errs;
    auto& fx = tags[i]->fxyz();
    int idx = 0;
    double last = -1;
    for (auto& f : fx) {
      if (++idx <= 5) { last = f[3]; continue; }
      double tp[3]; trajs[i].pos(f[3] / 1000.0, tp);
      errs.push_back(sqrt((f[0]-tp[0])*(f[0]-tp[0]) + (f[1]-tp[1])*(f[1]-tp[1])));
      if (last >= 0) lats.push_back(f[3] - last);
      last = f[3];
    }
    if (!errs.empty()) {
      std::sort(errs.begin(), errs.end());
      r.cep95_mean += errs[(size_t)(0.95 * (errs.size() - 1))];
    }
  }
  r.fix_mean /= n_tags; r.cep95_mean /= n_tags;
  std::sort(lats.begin(), lats.end());
  r.lat_p95 = lats.empty() ? 0 : lats[(size_t)(0.95 * (lats.size() - 1))];
  r.collisions = w.ch.corrupted_frames; r.drops = w.ch.dropped_frames;
  r.airtime_pct = 100.0 * w.ch.airtime_dtu / (dur_s * 1000 * 1e-3 / net::DTU_S);
  for (auto* t : tags) delete t;
  printf("%-10s N=%2d slot=%2ldms %s fix[min/mean]=%.2f/%.2f latp95=%5.0fms CEP95=%.3f aire=%.1f%% col=%ld drop=%ld\n",
         r.scen, r.n_tags, r.slot_ms, aligned ? "ALI" : "DES", r.fix_min, r.fix_mean,
         r.lat_p95, r.cep95_mean, r.airtime_pct, r.collisions, r.drops);
  return r;
}

int main() {
  printf("=== BARRIDO MULTI-TAG: N x slot x alineamiento (60 s por config) ===\n");
  printf("NOTA: slot=33ms es el firmware actual (TDMA 2 tags). Slots menores o\n");
  printf("N>2 requieren cambiar TDMA_NUM_TAGS/SLOT en el sketch [hipotesis de despliegue].\n\n");
  const char* names[3] = {"futsal", "residencia", "tienda"};
  for (int kind = 0; kind < 3; kind++) {
    printf("--- %s ---\n", names[kind]);
    for (int n : {4, 5, 6, 7, 8, 10, 12, 14}) {
      for (long slot : {8, 16, 33}) {
        run_config(names[kind], kind, n, slot, true, 500 + kind * 100 + n * 10 + slot, 60);
      }
    }
    // desalineado: peor caso (fases al azar, p.ej. sin SNTP). Tallas de
    // despliegue real (futsal 4-5, casa 1-2) y estres (12-14). MULTI-SEMILLA:
    // una sola terna de fases media suerte, no robustez (medido ronda 1: N=4
    // y N=6 salian limpios solo porque sus fases no solapaban).
    for (int n : {4, 5, 6, 8, 12, 14}) {
      const int K = 5;
      double worst_fixmin = 1, sum_fixmin = 0, sum_fixmean = 0;
      long sum_col = 0, max_col = 0; int starved = 0;
      for (int s = 0; s < K; s++) {
        Row r = run_config(names[kind], kind, n, 33, false, 970 + n * 100 + s, 60);
        if (r.fix_min < worst_fixmin) worst_fixmin = r.fix_min;
        sum_fixmin += r.fix_min; sum_fixmean += r.fix_mean;
        sum_col += r.collisions; if (r.collisions > max_col) max_col = r.collisions;
        if (r.fix_min < 0.5) starved++;
      }
      printf("%-10s N=%2d DESx%d RESUMEN fix_min[worst/mean]=%.2f/%.2f fix_mean=%.2f col[mean/max]=%ld/%ld configs_con_inanicion=%d/%d\n",
             names[kind], n, K, worst_fixmin, sum_fixmin / K, sum_fixmean / K,
             sum_col / K, max_col, starved, K);
    }
    printf("\n");
  }
  printf("=== FIN BARRIDO ===\n");
  return 0;
}
