// stage_loss.cpp - barrido de perdida aleatoria por etapa del DS-TWR.
// [SIMULADO en emulador, firmware real ancla+tag; sin CSV real, sin hardware]
// Solo core tagA (firmware actual). Los sesgos de enlace son los 6 valores
// del harness existente (scenarios.cpp/multitag.cpp); su origen no es
// trazable a un CSV: se tratan como SUPUESTOS, no como medidas.
#include <cstdio>
#include <cmath>
#include <vector>
#include <array>
#include <algorithm>
#include "net.h"
#include "anchor_node.h"

static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }
#include "tagA_core.cpp"

struct World {
  net::Channel ch;
  std::vector<AnchorNode> anchors;
  double t_ms = 0;
  World(uint64_t seed, int n) : ch(seed), anchors(n) {
    for (int i = 0; i < n; i++) {
      anchors[i].ID_PONG = i + 1;
      anchors[i].radio.x = tagA::anchorsPos[i][0];
      anchors[i].radio.y = tagA::anchorsPos[i][1];
      anchors[i].radio.z = tagA::anchorsPos[i][2];
      ch.addNode(&anchors[i].radio);
    }
  }
  double now_ms() { return t_ms; }
  void step(double dt) {
    t_ms += dt;
    ch.deliverUntil(t_ms * 1e-3 / net::DTU_S);
    for (auto& a : anchors) { a.t_ms += dt; a.step(); }
  }
};
#define NS tagA
#define SUF A
#define WLSQ_NEEDS_QUALITY 1
#define LOOP_BATCH4 1
#include "tag_runner.inc"

static const double ASSUMED_BIAS[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09}; // supuesto
struct Res { double fix_rate, rmse_xy, rmse_z, cep95, interfix_ms; int n; };

static Res run(int stage, double p, uint64_t seed) {
  World w(seed, 6);
  TagRunner_A tag; tag.reset();
  const double truth[3] = {3.9, 2.0, 1.2};
  tag.radio.x = truth[0]; tag.radio.y = truth[1]; tag.radio.z = truth[2];
  w.ch.addNode(&tag.radio);
  for (int i = 0; i < 6; i++) w.ch.links[6][i].bias_m = ASSUMED_BIAS[i];
  w.ch.stage_drop[stage] = p;
  double tr[3] = {truth[0], truth[1], truth[2]};
  while (w.now_ms() < 60000) { tag.run_cycle(w, tr); w.step(0.5); }
  Res r{0, NAN, NAN, NAN, NAN, 0};
  r.fix_rate = tag.cycles ? (double)tag.fixes / tag.cycles : 0;
  double sxy = 0, sz = 0; std::vector<double> e; int idx = 0;
  double inter = 0; int ni = 0, prev = -1;
  for (auto& f : tag.fixes_xyz) {
    if (prev >= 0 && idx > 10) { inter += f[3] - tag.fixes_xyz[prev][3]; ni++; }
    prev = idx++;
    if (idx <= 10) continue;
    double ex = f[0]-truth[0], ey = f[1]-truth[1], ez = f[2]-truth[2];
    sxy += ex*ex + ey*ey; sz += ez*ez; e.push_back(sqrt(ex*ex + ey*ey)); r.n++;
  }
  if (r.n) {
    r.rmse_xy = sqrt(sxy / r.n); r.rmse_z = sqrt(sz / r.n);
    std::sort(e.begin(), e.end()); r.cep95 = e[(size_t)(0.95 * (e.size() - 1))];
  }
  if (ni) r.interfix_ms = inter / ni;
  return r;
}

int main() {
  printf("=== PERDIDA ALEATORIA POR ETAPA [SIMULADO emulador; sesgos de enlace = SUPUESTO] ===\n");
  printf("Tag estatico (3.9,2.0,1.2), 6 anclas, 60 s. Etapas: 1=poll 2=respuesta 3=final 4=report.\n");
  Res base = run(1, 0.0, 300);
  printf("base: fix=%.2f n=%d rmse_xy=%.3f m\n", base.fix_rate, base.n, base.rmse_xy);
  int fails = 0;
  auto check = [&](bool ok, const char* nm, const char* why) { if (!ok) { printf("FAIL  %s: %s\n", nm, why); fails++; } };
  check(base.n >= 100 && std::isfinite(base.rmse_xy), "base", "pocas muestras o NaN");
  const double ps[] = {0.0, 0.05, 0.10, 0.20, 0.30};
  for (int stage : {1, 2, 3, 4}) for (double p : ps) {
    Res r = run(stage, p, 300 + stage);
    char nm[48]; snprintf(nm, sizeof nm, "stage %d p=%.2f", stage, p);
    printf("%-18s fix=%.2f n=%4d rmse_xy=%.3f rmse_z=%.3f cep95=%.3f interfix=%.0fms\n",
           nm, r.fix_rate, r.n, r.rmse_xy, r.rmse_z, r.cep95, r.interfix_ms);
    check(r.n >= 100 && std::isfinite(r.rmse_xy) && std::isfinite(r.interfix_ms), nm, "pocas muestras o NaN");
    if (p <= 0.20) check(r.rmse_xy <= 3 * base.rmse_xy + 0.15, nm, "RMSE xy fuera de 3x base + 0.15 m");
    if (p >= 0.30) {  // con 30 % aun debe haber servicio util y no divergir
      check(r.fix_rate >= 0.25, nm, "fix_rate < 0.25 con p=0.30");
      check(r.rmse_xy <= 0.5 && r.cep95 <= 1.0, nm, "RMSE xy > 0.5 m o CEP95 > 1 m con p=0.30");
    }
  }
  printf(fails ? "STAGE LOSS: %d FAIL\n" : "STAGE LOSS: ALL PASS\n", fails);
  return fails ? 1 : 0;
}
