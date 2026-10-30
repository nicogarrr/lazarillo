// SIMULADO: channel tick 0.1ms, RF/timing no validados en hardware.
// Limitacion: deliverUntil puede pisar r.cur con dos tramas en el mismo tick.
// slot_capacity.cpp: cronologia REPORT de 1 tag y offsets/deriva de T1/T2.
// No valida capacidad real ni recomienda cambiar el slot del firmware.
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>
#include <map>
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


// ==========================================================================
// slot_capacity.cpp [carril 5, v2] - Capacidad fisica del slot TDMA de 16 ms
// con 6 rangings, tras el airtime corregido (#124). SIMULADO: emulador host,
// sin hardware; timing/RF no validados. net.h NO se toca: las entregas se
// leen de la cola publica del canal antes de deliverUntil.
//   A) cronologia del intercambio de 6 rangings dentro del slot (1 tag).
//      Un slot solo cuenta COMPLETO si el tag oye (dst=tag) un REPORT
//      (stage 4) valido y no corrupto de CADA una de las 6 anclas; el resto
//      se declara incompleto. Estadisticas: media, p95 y max.
//   B) colisiones/starvation al desplazar la fase de un 2o tag (offset
//      fijo), peor caso de 5 semillas.
//   C) lo mismo con deriva del reloj TDMA (offset creciente; ppm), peor
//      caso de 5 semillas.
// Sin cambios de firmware ni de TDMA: solo observacion desde el harness.
// Usa 2 de los 14 cores de tag (T1 y T2).

struct Deliv { double t_ms; int src, dst, stage, dest; bool corrupted; };

// Adelanta lo que el proximo step() entregara (lectura, sin mutar).
static void scan_pending(World& w, double horizon_ms, std::vector<Deliv>& out) {
  double h = horizon_ms * 1e-3 / net::DTU_S;
  for (auto& e : w.ch.queue)
    if (e.t_deliver <= h)
      out.push_back({e.t_deliver * net::DTU_S * 1e3, e.f.src, e.dst_node,
                     e.f.stage, e.f.dest, e.f.corrupted});
}

static double p95(std::vector<double> v) {
  if (v.empty()) return 0;
  std::sort(v.begin(), v.end());
  return v[(size_t)(0.95 * (v.size() - 1))];
}

// --- A) cronologia del barrido de 6 rangings dentro de un slot de 16 ms ---
static void expA(uint64_t seed) {
  printf("--- A) ocupacion del slot de 16 ms con 6 rangings (1 tag, airtime=%.0f us) ---\n",
         net::FRAME_AIRTIME_DTU * net::DTU_S * 1e6);
  World w(seed, 6);
  ITagNode* t = make_tag(0);
  t->set_interleave(true);
  t->set_tdma(1, 16, 16, 0.0); // tag 1: slot [0,16) de un ciclo de 16 ms
  w.ch.addNode(t->rad());
  const double csv_bias[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09};
  for (int a = 0; a < 6; a++) w.ch.links[6][a].bias_m = csv_bias[a];
  TrajM traj(0, 0.0);
  std::vector<Deliv> log;
  double p[3];
  while (w.now_ms() < 3000) {
    traj.pos(w.now_ms() / 1000.0, p);
    t->set_pos(p[0], p[1], p[2]);
    t->cycle_if(w, p);
    scan_pending(w, w.now_ms() + 0.1, log);
    w.step(0.1);
  }
  // agrupa entregas por slot del tag ([0,16), [16,32), ...)
  std::map<long, std::vector<Deliv>> by_slot;
  for (auto& d : log) by_slot[(long)floor(d.t_ms / 16.0)].push_back(d);
  std::vector<double> ends, durs, starts;
  double end_a_sum[6] = {0};
  long corrupt = 0, incomplete = 0, missing_reports[6] = {0};
  const long full_slots = (long)floor(w.now_ms() / 16.0 + 1e-8);
  const bool censored = w.now_ms() - full_slots * 16.0 > 1e-6;
  for (long slot = 2; slot < full_slots; ++slot) {
    auto& v = by_slot[slot]; // incluye slots vacios en el denominador
    double slot_start = slot * 16.0;
    double t0 = 1e18, rep_t[6];
    for (int a = 0; a < 6; a++) rep_t[a] = -1;
    for (auto& d : v) {
      t0 = std::min(t0, d.t_ms);
      if (d.corrupted) corrupt++;
      // REPORT valido: stage 4, emitido por el ancla (src 0..5), oido por
      // el tag (dst nodo 6) y no corrupto. POLL/RESP NO cierran el ranging.
      if (!d.corrupted && d.stage == 4 && d.dst == 6 && d.src >= 0 && d.src < 6)
        rep_t[d.src] = std::max(rep_t[d.src], d.t_ms);
    }
    int n_rep = 0;
    for (int a = 0; a < 6; a++) {
      if (rep_t[a] >= 0) n_rep++;
      else missing_reports[a]++;
    }
    if (n_rep < 6) { incomplete++; continue; } // slot INCOMPLETO: declarado, no usado
    double end = -1;
    for (int a = 0; a < 6; a++) { end = std::max(end, rep_t[a]); end_a_sum[a] += rep_t[a] - slot_start; }
    starts.push_back(t0 - slot_start);
    ends.push_back(end - slot_start);
    durs.push_back(end - t0);
  }
  int n_slots = (int)ends.size();
  if (!n_slots) { printf("FAIL: sin slots completos\n"); exit(2); }
  double mean_start = 0, mean_end = 0, mean_dur = 0;
  for (double x : starts) mean_start += x; mean_start /= n_slots;
  for (double x : ends) mean_end += x; mean_end /= n_slots;
  for (double x : durs) mean_dur += x; mean_dur /= n_slots;
  double max_end = *std::max_element(ends.begin(), ends.end());
  printf("ventana:2 slots de arranque excluidos; %ld slots enteros evaluados; %d final censurado excluido\n",
         full_slots - 2, censored ? 1 : 0);
  if (n_slots + incomplete != full_slots - 2) { printf("FAIL: denominador inconsistente\n"); exit(2); }
  printf("slots completos: %d   incompletos (declarados): %ld   colisiones: %ld\n",
         n_slots, incomplete, corrupt);
  if (incomplete) {
    printf("REPORTs ausentes por ancla (ID_PONG 1..6):");
    for (int a = 0; a < 6; a++) printf(" %d:%ld", a + 1, missing_reports[a]);
    printf("\n");
  }
  printf("inicio del barrido en el slot: media %.2f ms\n", mean_start);
  printf("fin del ranging por ancla (media, ms desde inicio de slot):");
  for (int a = 0; a < 6; a++) printf(" %d:%.2f", a + 1, end_a_sum[a] / n_slots);
  printf("\nfin del intercambio completo: media %.2f  p95 %.2f  max %.2f ms (duracion media %.2f ms)\n",
         mean_end, p95(ends), max_end, mean_dur);
  printf("ocupacion del slot: media %.1f%%  p95 %.1f%%   margen peor caso: %.2f ms\n",
         100.0 * mean_end / 16.0, 100.0 * p95(ends) / 16.0, 16.0 - max_end);
  delete t;
  // NOTA: no se extrapolan "rangings que caben" — el firmware barre 6
  // anclas fijas y medir mas rangings exigiria cambiarlo (fuera de alcance).
}

// --- B/C) 2 tags, slot=16 ms: fase fija desplazada o deriva de reloj ------
struct BCRes { double fix1, fix2; long col; };
// drift_ppm != 0: el offset del tag 2 crece linealmente (reloj TDMA rapido/
// lento); off_ms fija la fase si drift_ppm == 0.
static BCRes expBC(uint64_t seed, double off_ms, double drift_ppm, double dur_s) {
  World w(seed, 6);
  ITagNode* t1 = make_tag(0);
  ITagNode* t2 = make_tag(1);
  t1->set_interleave(true); t2->set_interleave(true);
  t1->set_tdma(1, 32, 16, 0.0);
  t2->set_tdma(2, 32, 16, off_ms);
  w.ch.addNode(t1->rad()); w.ch.addNode(t2->rad());
  const double csv_bias[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09};
  for (int a = 0; a < 6; a++) { w.ch.links[6][a].bias_m = csv_bias[a]; w.ch.links[7][a].bias_m = csv_bias[a]; }
  TrajM tr1(0, 0.0), tr2(0, 3.7);
  double p[3];
  while (w.now_ms() < dur_s * 1000) {
    if (drift_ppm != 0.0) // reloj TDMA del tag 2 deriva: fase = deriva * t
      t2->set_tdma(2, 32, 16, off_ms + drift_ppm * 1e-6 * w.now_ms());
    tr1.pos(w.now_ms() / 1000.0, p); t1->set_pos(p[0], p[1], p[2]); t1->cycle_if(w, p);
    tr2.pos(w.now_ms() / 1000.0, p); t2->set_pos(p[0], p[1], p[2]); t2->cycle_if(w, p);
    w.step(0.1);
  }
  BCRes r;
  r.fix1 = t1->n_cycles() ? (double)t1->n_fixes() / t1->n_cycles() : 0;
  r.fix2 = t2->n_cycles() ? (double)t2->n_fixes() / t2->n_cycles() : 0;
  r.col = w.ch.corrupted_frames;
  delete t1; delete t2;
  return r;
}

int main() {
  printf("=== CAPACIDAD DEL SLOT DE 16 ms CON 6 RANGINGS [carril 5 v2, SIMULADO] ===\n");
  printf("Modelo: airtime250us corregido #124. Peor caso de5semillas en B/C; no hardware.\n\n");
  expA(7);
  const uint64_t seeds[5] = {7, 11, 23, 37, 49};
  printf("\n--- B) 2 tags, slot=16 ms, fase del tag 2 desplazada (30 s x offset x 5 semillas) ---\n");
  for (double o = 0; o <= 15.0; o += 1.0) {
    double w1 = 1, w2 = 1; long col = 0;
    for (uint64_t s : seeds) {
      BCRes r = expBC(s, o, 0.0, 30.0);
      w1 = std::min(w1, r.fix1); w2 = std::min(w2, r.fix2); col += r.col;
    }
    printf("offset=%5.1f ms  fix_peor[tag1/tag2]=%.2f/%.2f  col_total5semillas=%ld\n", o, w1, w2, col);
  }
  printf("\n--- C) 2 tags, slot=16 ms, reloj TDMA del tag 2 con deriva (60 s x 5 semillas) ---\n");
  for (double ppm : {20.0, -20.0, 100.0, -100.0, 200.0, -200.0, 500.0, -500.0}) {
    double w1 = 1, w2 = 1; long col = 0;
    for (uint64_t s : seeds) {
      BCRes r = expBC(s, 0.0, ppm, 60.0);
      w1 = std::min(w1, r.fix1); w2 = std::min(w2, r.fix2); col += r.col;
    }
    printf("deriva=%+6.0f ppm  fix_peor[tag1/tag2]=%.2f/%.2f  col_total5semillas=%ld  (desfase final %.1f ms)\n",
           ppm, w1, w2, col, ppm * 1e-6 * 60.0 * 1000);
  }
  return 0;
}
