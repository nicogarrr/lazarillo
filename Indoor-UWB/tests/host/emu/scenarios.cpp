// scenarios.cpp - Escenarios realistas en el emulador: anclas + tags con su
// firmware real (ancla: anchor.ino transcrito; tag: secuencia TaskUWB +
// filtros/solver VERBATIM). Escenarios estatico/paseo/futsal, 2 tags TDMA,
// NLOS, ancla caida, deriva por ancla, rafagas de perdida, arranque en frio,
// y barrido multi-tag 6-12. BEFORE = firmware pre-ronda-3, AFTER = actual.
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "net.h"
#include "anchor_node.h"

// Reloj del harness: los cores extraidos usan millis() (p.ej. registerAnchorFailure)
static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }

#include "tagA_core.cpp"
#include "tagB_core.cpp"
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

struct World {
  net::Channel ch;
  std::vector<AnchorNode> anchors;
  double t_ms = 0;
  World(uint64_t seed, int n_anchors) : ch(seed), anchors(n_anchors) {
    for (int i = 0; i < n_anchors; i++) {
      anchors[i].ID_PONG = i + 1;
      anchors[i].radio.x = tagA::anchorsPos[i][0];
      anchors[i].radio.y = tagA::anchorsPos[i][1];
      anchors[i].radio.z = tagA::anchorsPos[i][2];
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

#define NS tagA
#define SUF A
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4
#define NS tagB
#define SUF B
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 0
#include "tag_runner.inc"
#undef NS
#undef SUF
#undef WLSQ_NEEDS_QUALITY
#undef LOOP_BATCH4

// Metricas de una corrida
bool g_blackout = false;
struct Metrics {
  long deact=0, tmo=0; int cyc=0; double recov_s=-1;
  double fix_rate = 0, rmse_x = 0, rmse_y = 0, rmse_z = 0, cep95 = 0,
         z_bias = 0, conv_s = -1, latency_ms = 0;
  long tx = 0, corr = 0, drop = 0;
  int anchor0_success = -1;
};

template <typename TR>
static Metrics analyze(TR& t, double truth[3], World& w, int warmup_cycles) {
  Metrics m;
  m.tx = w.ch.tx_frames; m.corr = w.ch.corrupted_frames; m.drop = w.ch.dropped_frames;
  m.conv_s = t.conv_ms / 1000.0;
  m.fix_rate = t.cycles ? (double)t.fixes / t.cycles : 0;
  std::vector<double> errs;
  double sx = 0, sy = 0, sz = 0, zb = 0; int n = 0;
  double last_t = -1, lat_sum = 0; int lat_n = 0;
  int idx = 0;
  for (auto& f : t.fixes_xyz) {
    if (++idx <= warmup_cycles) { last_t = f[3]; continue; }
    double ex = f[0] - truth[0], ey = f[1] - truth[1], ez = f[2] - truth[2];
    sx += ex * ex; sy += ey * ey; sz += ez * ez; zb += ez; n++;
    errs.push_back(sqrt(ex * ex + ey * ey));
    if (last_t >= 0) { lat_sum += f[3] - last_t; lat_n++; }
    last_t = f[3];
  }
  if (n) {
    m.rmse_x = sqrt(sx / n); m.rmse_y = sqrt(sy / n); m.rmse_z = sqrt(sz / n);
    m.z_bias = zb / n;
    std::sort(errs.begin(), errs.end());
    m.cep95 = errs[(size_t)(0.95 * (errs.size() - 1))];
  }
  if (lat_n) m.latency_ms = lat_sum / lat_n;
  return m;
}

static void print_m(const char* name, Metrics& m) {
  printf("%-34s fix=%.2f RMSE=(%.3f,%.3f,%.3f) CEP95=%.3f zbias=%+.3f conv=%.1fs lat=%.0fms tx=%ld col=%ld drop=%ld\n",
         name, m.fix_rate, m.rmse_x, m.rmse_y, m.rmse_z, m.cep95, m.z_bias,
         m.conv_s, m.latency_ms, m.tx, m.corr, m.drop);
}

// Trayectorias -------------------------------------------------------------
struct Traj { virtual void pos(double t_s, double out[3]) = 0; virtual ~Traj() {} };
struct TrajStatic : Traj {
  double p[3];
  TrajStatic(double x, double y, double z) { p[0] = x; p[1] = y; p[2] = z; }
  void pos(double, double out[3]) override { memcpy(out, p, sizeof(p)); }
};
// paseo: caminata aleatoria suave a ~1.2 m/s dentro de la sala
struct TrajWalk : Traj {
  double speed; uint64_t seed;
  TrajWalk(double s = 1.2, uint64_t sd = 5) : speed(s), seed(sd) {}
  void pos(double t_s, double out[3]) override {
    // curva de Lissajous acotada: suave, deterministico, recorre la sala
    double t = t_s * speed / 10.0;
    out[0] = 5.3 + 4.2 * sin(0.9 * t + 0.3 * seed);
    out[1] = 3.175 + 2.4 * sin(1.3 * t + 1.1);
    out[2] = 1.2 + 0.15 * sin(2.0 * t);
  }
};
// futsal: Lissajous rapida continua, picos ~4.5 m/s y giros cerrados
struct TrajFutsal : Traj {
  void pos(double t_s, double out[3]) override {
    double t = t_s;
    out[0] = 5.3 + 4.0 * sin(1.05 * t);          // |vx| max ~4.2 m/s
    out[1] = 3.175 + 2.3 * sin(1.65 * t + 1.1);  // |vy| max ~3.8 m/s
    out[2] = 1.1 + 0.2 * sin(3.0 * t);
  }
};

// Escenario generico 1-tag BEFORE/AFTER ------------------------------------
template <typename TR>
static Metrics run_1tag(const char* name, uint64_t seed, Traj& traj, double dur_s,
                        int after_code, void (*impair)(World&, double) = nullptr,
                        double truth_eval[3] = nullptr) {
  World w(seed, 6);
  TR tag; tag.reset();
  tag.radio.x = 3.9; tag.radio.y = 2.0; tag.radio.z = 1.2;
  w.ch.addNode(&tag.radio);
  double truth[3]; traj.pos(0, truth);
  if (truth_eval) memcpy(truth, truth_eval, sizeof(truth));
  double p[3];
  while (w.now_ms() < dur_s * 1000) {
    traj.pos(w.now_ms() / 1000.0, p);
    tag.radio.x = p[0]; tag.radio.y = p[1]; tag.radio.z = p[2];
    if (impair) impair(w, w.now_ms() / 1000.0);
    tag.run_cycle(w, truth, 0, after_code);
    w.step(0.5); tag.t_ms += 0.5;
  }
  // error contra posicion real al momento de cada fix: reevaluamos con la
  // trayectoria muestreada en los tiempos de fix (verdadero movimiento)
  Metrics m;
  m.tx = w.ch.tx_frames; m.corr = w.ch.corrupted_frames; m.drop = w.ch.dropped_frames;
  m.conv_s = tag.conv_ms / 1000.0;
  m.deact = tag.deactivations; m.tmo = tag.timeouts; m.cyc = tag.cycles;
  m.fix_rate = tag.cycles ? (double)tag.fixes / tag.cycles : 0;
  double sx = 0, sy = 0, sz = 0, zb = 0; int n = 0;
  std::vector<double> errs;
  int idx = 0;
  for (auto& f : tag.fixes_xyz) {
    if (++idx <= 10) continue; // warmup
    double tp[3]; traj.pos(f[3] / 1000.0, tp);
    double ex = f[0] - tp[0], ey = f[1] - tp[1], ez = f[2] - tp[2];
    sx += ex * ex; sy += ey * ey; sz += ez * ez; zb += ez; n++;
    errs.push_back(sqrt(ex * ex + ey * ey));
  }
  if (n) {
    m.rmse_x = sqrt(sx / n); m.rmse_y = sqrt(sy / n); m.rmse_z = sqrt(sz / n);
    m.z_bias = zb / n;
    std::sort(errs.begin(), errs.end());
    m.cep95 = errs[(size_t)(0.95 * (errs.size() - 1))];
    double lat = 0; int ln = 0;
    for (size_t i = 1; i < tag.fixes_xyz.size(); i++) { lat += tag.fixes_xyz[i][3] - tag.fixes_xyz[i-1][3]; ln++; }
    m.latency_ms = ln ? lat / ln : 0;
  }
  if (g_blackout) {
    for (auto& f : tag.fixes_xyz) if (f[3] > 30000) { m.recov_s = (f[3] - 30000) / 1000.0; break; }
    printf("   -> recuperacion tras apagon: %.2f s\n", m.recov_s);
  }
  print_m(name, m);
  return m;
}


static void imp_nlos(World& w, double t) { // NLOS fisico: afecta a ambos sentidos del enlace
  bool nl = (t > 25 && t < 40);
  for (int i : {3, 4}) { w.ch.links[6][i].nlos = nl; w.ch.links[i][6].nlos = nl; }
}
static void imp_dead(World& w, double t) {
  if (t > 20) { w.ch.links[6][2].off = true; w.ch.links[2][6].off = true; }
}
static const double PPMS[6] = {-12, 8, 80, -5, 15, -3};
static void imp_drift(World& w, double) {
  for (int i = 0; i < 6; i++) w.anchors[i].radio.clk_ppm = PPMS[i];
}
static void imp_burst(World& w, double) {
  for (int i = 0; i < 6; i++) { w.ch.links[6][i].p_enter_bad = 0.05; w.ch.links[6][i].p_stay_bad = 0.9; }
}
static void imp_burst_mild(World& w, double) {
  for (int i = 0; i < 6; i++) { w.ch.links[6][i].p_enter_bad = 0.01; w.ch.links[6][i].p_stay_bad = 0.85; }
}
static void imp_blackout(World& w, double t) { // apagon total 10 s (todos los enlaces cortados)
  bool b = (t >= 20 && t < 30);
  for (int i = 0; i < 6; i++) { w.ch.links[6][i].off = b; w.ch.links[i][6].off = b; }
}

int main() {
  printf("=== EMULADOR FULL-STACK: firmware real ancla+tag, canal simulado ===\n");
  printf("[BEFORE = main actual pre-lote-4 | AFTER = lote 4: backoff + Kalman adaptativo]\n\n");

  printf("--- S1 estatico (arranque en frio incluido), 30 s, sesgos CSV reales ---\n");
  const double csv_bias[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09};
  auto bias_impair = [&](World& w, double) {
    for (int i = 0; i < 6; i++) w.ch.links[w.ch.nodes.size()-1][i].bias_m = csv_bias[i];
  };
  TrajStatic st(3.9, 2.0, 1.2);
  { World* pw = nullptr; (void)pw; }
  auto run_static = [&](auto tag_t, const char* nm, int after) {
    World w(101, 6);
    decltype(tag_t) tag; tag.reset();
    tag.radio.x = 3.9; tag.radio.y = 2.0; tag.radio.z = 1.2;
    w.ch.addNode(&tag.radio);
    double truth[3] = {3.9, 2.0, 1.2};
    for (int i = 0; i < 6; i++) w.ch.links[6][i].bias_m = csv_bias[i];
    while (w.now_ms() < 30000) {
      tag.run_cycle(w, truth);
      w.step(0.5);
    }
    Metrics m = analyze(tag, truth, w, 10);
    if (g_blackout) {
      double rec = -1;
      for (auto& f : tag.fixes_xyz) if (f[3] > 30000) { rec = (f[3] - 30000) / 1000.0; break; }
      printf("   -> recuperacion tras apagon: %.2f s (deact=%ld tmo=%d)\n", rec, tag.deactivations, tag.timeouts);
    }
    print_m(nm, m);
    return m;
  };
  run_static(TagRunner_B{}, "S1 estatico BEFORE", 0);
  run_static(TagRunner_A{}, "S1 estatico AFTER", 1);

  printf("\n--- S2 paseo ~1.2 m/s, 90 s, sesgos CSV ---\n");
  TrajWalk walk(1.2);
  auto run_mov = [&](auto tag_proto, const char* nm, int after, Traj& tr, double dur, uint64_t seed,
                     void (*impair)(World&, double)) {
    World w(seed, 6);
    decltype(tag_proto) tag; tag.reset();
    w.ch.addNode(&tag.radio);
    double truth[3]; tr.pos(0, truth);
    for (int i = 0; i < 6; i++) w.ch.links[6][i].bias_m = csv_bias[i];
    while (w.now_ms() < dur * 1000) {
      double p[3]; tr.pos(w.now_ms() / 1000.0, p);
      tag.radio.x = p[0]; tag.radio.y = p[1]; tag.radio.z = p[2];
      if (impair) impair(w, w.now_ms() / 1000.0);
      tag.run_cycle(w, truth);
      w.step(0.5);
    }
    // metricas contra trayectoria en tiempos de fix
    Metrics m; m.tx = w.ch.tx_frames; m.corr = w.ch.corrupted_frames; m.drop = w.ch.dropped_frames;
    m.conv_s = tag.conv_ms / 1000.0;
  m.deact = tag.deactivations; m.tmo = tag.timeouts; m.cyc = tag.cycles; m.fix_rate = tag.cycles ? (double)tag.fixes / tag.cycles : 0;
    double sx=0, sy=0, sz=0, zb=0; int n=0; std::vector<double> errs; int idx=0;
    for (auto& f : tag.fixes_xyz) {
      if (++idx <= 10) continue;
      double tp[3]; tr.pos(f[3]/1000.0, tp);
      double ex=f[0]-tp[0], ey=f[1]-tp[1], ez=f[2]-tp[2];
      sx+=ex*ex; sy+=ey*ey; sz+=ez*ez; zb+=ez; n++; errs.push_back(sqrt(ex*ex+ey*ey));
    }
    if (n) {
      m.rmse_x=sqrt(sx/n); m.rmse_y=sqrt(sy/n); m.rmse_z=sqrt(sz/n); m.z_bias=zb/n;
      std::sort(errs.begin(), errs.end()); m.cep95=errs[(size_t)(0.95*(errs.size()-1))];
      double lat=0; int ln=0;
      for (size_t i=1;i<tag.fixes_xyz.size();i++){lat+=tag.fixes_xyz[i][3]-tag.fixes_xyz[i-1][3];ln++;}
      m.latency_ms = ln?lat/ln:0;
    }
    if (g_blackout) {
      double rec = -1;
      for (auto& f : tag.fixes_xyz) if (f[3] > 30000) { rec = (f[3] - 30000) / 1000.0; break; }
      printf("   -> recuperacion tras apagon: %.2f s (deact=%ld tmo=%d)\n", rec, tag.deactivations, tag.timeouts);
    }
    print_m(nm, m);
    return m;
  };
  run_mov(TagRunner_B{}, "S2 paseo BEFORE", 0, walk, 90, 102, nullptr);
  run_mov(TagRunner_A{}, "S2 paseo AFTER", 1, walk, 90, 102, nullptr);

  printf("\n--- S3 futsal (sprints + cortes), 90 s ---\n");
  TrajFutsal fut;
  run_mov(TagRunner_B{}, "S3 futsal BEFORE", 0, fut, 90, 103, nullptr);
  run_mov(TagRunner_A{}, "S3 futsal AFTER", 1, fut, 90, 103, nullptr);

  printf("\n--- S4 NLOS repentino en A4/A5 (paso junto a pared), 60 s ---\n");
  run_mov(TagRunner_B{}, "S4 NLOS BEFORE", 0, walk, 60, 104, imp_nlos);
  run_mov(TagRunner_A{}, "S4 NLOS AFTER", 1, walk, 60, 104, imp_nlos);

  printf("\n--- S5 ancla A3 caida a los 20 s, 60 s ---\n");
  run_mov(TagRunner_B{}, "S5 dead-anchor BEFORE", 0, walk, 60, 105, imp_dead);
  run_mov(TagRunner_A{}, "S5 dead-anchor AFTER", 1, walk, 60, 105, imp_dead);

  printf("\n--- S6 deriva de reloj por ancla [-12,+8,+80,-5,+15,-3] ppm, 60 s ---\n");

  run_mov(TagRunner_B{}, "S6 drift BEFORE", 0, walk, 60, 106, imp_drift);
  run_mov(TagRunner_A{}, "S6 drift AFTER", 1, walk, 60, 106, imp_drift);

  printf("\n--- S7 rafagas de perdida (Markov p_bad=0.05, stay 0.9), 60 s ---\n");
  run_mov(TagRunner_B{}, "S7 burst(0.05) BEFORE", 0, walk, 60, 107, imp_burst);
  run_mov(TagRunner_A{}, "S7 burst(0.05) AFTER", 1, walk, 60, 107, imp_burst);
  run_mov(TagRunner_B{}, "S7b burst(0.01) BEFORE", 0, walk, 60, 108, imp_burst_mild);
  run_mov(TagRunner_A{}, "S7b burst(0.01) AFTER", 1, walk, 60, 108, imp_burst_mild);

  printf("\n--- S7c apagon total 10 s (t=20..30), 60 s: latencia de recuperacion ---\n");
  g_blackout = true;
  run_mov(TagRunner_B{}, "S7c blackout BEFORE", 0, walk, 60, 109, imp_blackout);
  run_mov(TagRunner_A{}, "S7c blackout AFTER", 1, walk, 60, 109, imp_blackout);
  g_blackout = false;

  printf("\n=== FIN ===\n");
  return 0;
}
