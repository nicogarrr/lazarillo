// pipeline.cpp - driver de host para el nucleo extraido VERBATIM de uwb_tag.ino.
//
// Modos:
//   pipeline selftest   Tests unitarios y property-based del nucleo.
//   pipeline run        Lee ciclos de ranging por stdin, escribe posiciones.
//
// Protocolo de `run` (una linea por ciclo de ranging, CSV sin cabecera):
//   RESET                           -> reinicia todo el estado (como un boot)
//   BIAS,b0..b5                     -> override de ANCHOR_BIAS_M en runtime
//                                      (harness; el sketch lo lleva compilado)
//   dt_ms,d0..d5,s0..s5,r0..r5      -> 19 campos: delta ms desde el ciclo
//                                      anterior, distancias (m), RSSI (dBm),
//                                      respondio (0/1) por anchor 1..6
// Salida por ciclo: x,y,z,fix_valid,z_clamped,sigma_x,sigma_y,sigma_z,n_resp
//
// Lo VERBATIM del sketch vive en tag_core.cpp (generado por extract_core.py).
// Lo que sigue es el "pegamento" que en el sketch esta inline en TaskUWB y no
// se puede extraer como funcion. Esta portado linea a linea y CITADO:
//   - dynamic anchor skipping: TaskUWB, bucle de anchors
//     (comprobacion de anchor_is_active / MAX_FAILURES / backoff por ancla
//      anchor_backoff_ms: 250 ms x2 hasta RETRY_INTERVAL)
//   - process_cycle(): TaskUWB, desde "End Anchor Loop" hasta packet
//     (responding_anchors, WLSQ, smooth limits, kalman posicion, floor fix,
//      fallback de 2 s, sigma). Referencia: main tras #8/#9.
//   - plausibilidad de distancias (isPlausibleDistance) y contador de fallos
//     (registerAnchorFailure) se extraen VERBATIM; el harness no tiene CIR,
//     asi que g_quality es 1.0 para todos (limitacion declarada: la
//     penalizacion NLOS por calidad no se ejercita aqui).
// Si cambia TaskUWB hay que revisar este archivo. Es el UNICO sitio con logica
// no verbatim, y es deliberadamente fino para que cualquier divergencia sea
// visible en una revision.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <random>
#include <iostream>
#include <string>
#include <vector>

// Reloj del harness: el codigo extraido usa millis() (p.ej. registerAnchorFailure)
static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }

#include "tag_core.cpp"

using namespace tag;

// ---------- Port del estado de "dynamic anchor skipping" (TaskUWB) ----------
// Las variables anchor_is_active / anchor_fail_count / anchor_inactive_ts /
// MAX_FAILURES / RETRY_INTERVAL se extraen verbatim (estan en tag_core.cpp).

static void reset_skip_state() {
  for (int i = 0; i < NUM_ANCHORS; i++) {
    anchor_is_active[i] = true;
    anchor_fail_count[i] = 0;
    anchor_inactive_ts[i] = 0;
    anchor_backoff_ms[i] = 0;
  }
}

// ---------- Port del calculo de slot TDMA (TaskUWB) ----------
static bool tdma_is_my_slot(unsigned long ms, int tag_id) {
  unsigned long time_in_cycle = ms % TDMA_CYCLE_MS;
  unsigned long assigned_slot_start = (unsigned long)(tag_id - 1) * TDMA_SLOT_DURATION_MS;
  unsigned long assigned_slot_end = assigned_slot_start + TDMA_SLOT_DURATION_MS;
  return (time_in_cycle >= assigned_slot_start && time_in_cycle < assigned_slot_end);
}

// ---------- Salida de un ciclo ----------
struct CycleOut {
  float x, y, z;
  bool fix_valid;
  bool z_clamped;
  float sigma[3];
  int n_resp;
};

// ---------- process_cycle: port del bloque de TaskUWB posterior al ranging ----------
static float g_quality[NUM_ANCHORS];  // 1.0 = plena confianza (el sim no modela fp_dbm)

// Override en runtime de ANCHOR_BIAS_M (linea BIAS del protocolo run): el
// binario lleva los sesgos compilados del sketch; para la bateria de
// calibracion (E9) se corrige igual que el sketch pero sin recompilar.
// El sketch resta el sesgo dentro de kalmanFilterDistance, tras la mediana;
// al ser constante por ancla es identico restarlo antes de la mediana
// (nota en el propio sketch), y eso es lo que hace el harness.
static float g_bias_override[NUM_ANCHORS] = {0};

static CycleOut process_cycle(const float* dist, const float* rssi, const bool* responded,
                              unsigned long now_ms) {
  for (int k = 0; k < NUM_ANCHORS; k++) g_quality[k] = 1.0f;
  int responding_anchors = 0;
  int responded_idx[NUM_ANCHORS];
  for (int k = 0; k < NUM_ANCHORS; k++) {
    if (responded[k]) responded_idx[responding_anchors++] = k;
  }


  bool fix_ok = false;
  bool z_clamped = false;
  if (responding_anchors >= 4) {
    float x, y, z;
    // Port del cambio del sketch: fallo de GN => fix saltado (no se conserva
    // el punto WLSQ; ver comentario en TaskUWB).
    if (calculateWLSQPosition(responded_idx, responding_anchors, &x, &y, &z,
                              (float*)dist, (float*)rssi, g_quality)
        && refineGaussNewton(responded_idx, responding_anchors, &x, &y, &z,
                             (float*)dist, (float*)rssi, g_quality, 1)) {
      // Smooth Limits (verbatim del sketch via extract_core; se derivan de anchorsPos)
      applySoftLimits(x, y, z);

      // Floor fix r4 (verbatim del sketch via extract_core; ya no hay espejo a mano)
      float p_z_before = kalman_p_z;
      float z_input = selectKalmanZInput(z, z_clamped);
      kalmanFilterPosition3D(x, y, z_input);
      if (z_clamped) floorFixRestorePz(p_z_before);

      last_wlsq_time = now_ms;
      fix_ok = true;
      last_valid_position_3d[0] = kalman_x;
      last_valid_position_3d[1] = kalman_y;
      last_valid_position_3d[2] = kalman_z;
    }
  } else {
    if ((long)(now_ms - last_wlsq_time) < 2000) {
      kalman_x = last_valid_position_3d[0];
      kalman_y = last_valid_position_3d[1];
      kalman_z = last_valid_position_3d[2];
    }
  }

  CycleOut out;
  out.x = kalman_x; out.y = kalman_y; out.z = kalman_z;
  out.fix_valid = fix_ok;
  out.z_clamped = z_clamped;
  out.sigma[0] = sqrtf(kalman_p_x);
  out.sigma[1] = sqrtf(kalman_p_y);
  out.sigma[2] = sqrtf(kalman_p_z);
  out.n_resp = responding_anchors;
  return out;
}

// ---------- Un ciclo completo: skipping + filtros de distancia + process_cycle ----------
static CycleOut run_cycle(const float* raw_dist, const float* raw_rssi, const int* resp,
                          unsigned long now_ms) {
  float dist[NUM_ANCHORS], rssi[NUM_ANCHORS];
  bool responded[NUM_ANCHORS];
  for (int ii = 0; ii < NUM_ANCHORS; ii++) {
    responded[ii] = false;
    // Dynamic Skipping Check
    if (!anchor_is_active[ii] && (long)(now_ms - anchor_inactive_ts[ii]) < (long)anchor_backoff_ms[ii]) {
      dist[ii] = 0; rssi[ii] = -120.0f;
      continue;
    }
    if (resp[ii] && isPlausibleDistance(raw_dist[ii])) {
      // Exito de ranging plausible: el sketch resetea fails y reactiva
      anchor_is_active[ii] = true;
      anchor_fail_count[ii] = 0;
      anchor_backoff_ms[ii] = 0;
      responded[ii] = true;
      float median_dist = calculateMedian(raw_dist[ii] - g_bias_override[ii], ii);
      dist[ii] = kalmanFilterDistance(median_dist, ii);
      rssi[ii] = raw_rssi[ii];
    } else {
      // Timeout, trama erronea o distancia implausible (p.ej. d=0): mismo
      // camino que el sketch (registerAnchorFailure, extraido verbatim)
      g_now_ms = now_ms;
      registerAnchorFailure(ii);
      dist[ii] = 0; rssi[ii] = -120.0f;
    }
  }
  return process_cycle(dist, rssi, responded, now_ms);
}

// =============================== SELFTEST ===============================

static int g_failures = 0;
static void check(bool ok, const char* name, const std::string& detail) {
  printf("TEST %-34s %s  %s\n", name, ok ? "PASS" : "FAIL", detail.c_str());
  if (!ok) g_failures++;
}

static double dist3(const float a[3], double x, double y, double z) {
  return sqrt((a[0]-x)*(a[0]-x) + (a[1]-y)*(a[1]-y) + (a[2]-z)*(a[2]-z));
}

static void exact_ranges(double px, double py, double pz, const std::vector<int>& subset,
                         float* d, float* s, int* r) {
  for (int i = 0; i < NUM_ANCHORS; i++) { d[i] = 0; s[i] = -120.0f; r[i] = 0; }
  for (int idx : subset) {
    d[idx] = (float)dist3(anchorsPos[idx], px, py, pz);
    s[idx] = -60.0f;
    r[idx] = 1;
  }
}

int selftest() {
  std::mt19937 rng(42);
  std::uniform_real_distribution<double> ux(0.3, 10.3), uy(0.3, 6.0), uz(0.3, 2.3);
  // anchorsPos ya no es const (config runtime de la casa): su valor de boot
  // es el default de fabrica via loadAnchorConfig() en el sketch; aqui lo
  // reproduce reset_state(). Sin esto T1/T2/T10 resuelven contra ceros.
  reset_state();

  // T1: WLSQ exacto con distancias exactas (sin filtros, llamada directa)
  {
    double worst = 0;
    for (int t = 0; t < 200; t++) {
      double px = ux(rng), py = uy(rng), pz = uz(rng);
      int all[6] = {0,1,2,3,4,5};
      float d[6], s[6];
      for (int i = 0; i < 6; i++) { d[i] = (float)dist3(anchorsPos[i], px, py, pz); s[i] = -60.0f; }
      float x, y, z; float q1[6] = {1,1,1,1,1,1};
      if (!calculateWLSQPosition(all, 6, &x, &y, &z, d, s, q1)) { worst = 1e9; break; }
      double e = sqrt((x-px)*(x-px) + (y-py)*(y-py) + (z-pz)*(z-pz));
      if (e > worst) worst = e;
    }
    char buf[64]; snprintf(buf, 64, "error max = %.6f m en 200 posiciones", worst);
    check(worst < 1e-3, "T1 WLSQ exacto (6 anchors)", buf);
  }

  // T2: los 15 subsets de 4 anchors con distancias exactas
  {
    int coplanar_accepted = 0, nonfinite = 0;
    for (int a = 0; a < 6; a++) for (int b = a+1; b < 6; b++) {
      std::vector<int> subset;
      for (int i = 0; i < 6; i++) if (i != a && i != b) subset.push_back(i);
      int acc = 0, rej = 0; double worst_e = 0;
      for (int t = 0; t < 50; t++) {
        double px = ux(rng), py = uy(rng), pz = uz(rng);
        float d[6], s[6];
        for (int i = 0; i < 6; i++) { d[i] = (float)dist3(anchorsPos[i], px, py, pz); s[i] = -60.0f; }
        float x, y, z; float q2[6] = {1,1,1,1,1,1};
        bool ok = calculateWLSQPosition(subset.data(), 4, &x, &y, &z, d, s, q2);
        bool coplanar = (subset == std::vector<int>{0,1,3,4}); // {A1,A2,A4,A5}
        if (!ok) { rej++; continue; }
        acc++;
        if (coplanar) coplanar_accepted++;
        if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) { nonfinite++; continue; }
        double e = sqrt((x-px)*(x-px)+(y-py)*(y-py)+(z-pz)*(z-pz));
        if (e > worst_e) worst_e = e;
      }
      printf("  T2 subset sin {%d,%d}: aceptado %d/50, rechazado %d/50, error max %.4f m\n",
             a+1, b+1, acc, rej, worst_e);
    }
    char buf[128];
    snprintf(buf, 128, "subset coplanar {1,2,4,5} aceptado %d veces, no-finitos %d",
             coplanar_accepted, nonfinite);
    check(coplanar_accepted == 0 && nonfinite == 0, "T2 subsets de 4 anchors (exactos)", buf);
  }

  // T3: envenenamiento NaN - caida de anchors 3 y 6 (subset coplanar) y recuperacion
  {
    reset_state(); reset_skip_state();
    unsigned long now = 0;
    float d[6]; float s[6]; int r[6];
    exact_ranges(5.3, 3.2, 1.2, {0,1,2,3,4,5}, d, s, r);
    for (int c = 0; c < 60; c++) { now += 33; run_cycle(d, s, r, now); }  // warmup
    exact_ranges(5.3, 3.2, 1.2, {0,1,3,4}, d, s, r);  // caen A3 y A6 -> coplanar
    // ruido determinista: con distancias exactas la singularidad es exacta y
    // cualquier umbral la detecta; con ruido la matriz es CASI singular y es
    // donde la inversion antigua (main) devuelve basura/NaN.
    std::mt19937 nrng(7);
    std::normal_distribution<float> nn(0.0f, 0.05f);
    bool any_nan = false, any_fix = false, any_huge = false;
    for (int c = 0; c < 10; c++) {
      now += 33;
      float dn[6];
      for (int i = 0; i < 6; i++) dn[i] = d[i] > 0 ? d[i] + nn(nrng) : 0.0f;
      CycleOut o = run_cycle(dn, s, r, now);
      if (!std::isfinite(o.x) || !std::isfinite(o.y) || !std::isfinite(o.z)) any_nan = true;
      if (fabs(o.x) > 20.0f || fabs(o.y) > 20.0f || fabs(o.z) > 20.0f) any_huge = true;
      if (o.fix_valid) any_fix = true;
    }
    // recuperacion: vuelven los 6 anchors
    exact_ranges(5.3, 3.2, 1.2, {0,1,2,3,4,5}, d, s, r);
    CycleOut last{};
    for (int c = 0; c < 60; c++) { now += 33; last = run_cycle(d, s, r, now); }
    double e = sqrt((last.x-5.3)*(last.x-5.3) + (last.y-3.2)*(last.y-3.2) + (last.z-1.2)*(last.z-1.2));
    char buf[160];
    snprintf(buf, 160, "NaN=%d excursion=%d fix_coplanar=%d error_tras_recuperar=%.4f", any_nan, any_huge, any_fix, e);
    check(!any_nan && !any_huge && !any_fix && std::isfinite(last.x) && e < 0.02, "T3 caida A3+A6 (coplanar) y recuperacion", buf);
  }

  // T4: filtro de mediana
  {
    reset_state();
    for (int i = 0; i < 5; i++) calculateMedian(3.0f, 0);
    float m1 = calculateMedian(3.0f, 0);
    reset_state();
    float seq[5] = {3.0f, 3.0f, 9.0f, 3.0f, 3.0f}; float m2 = 0;
    for (float v : seq) m2 = calculateMedian(v, 1);
    char buf[64]; snprintf(buf, 64, "constante=%.3f, con_pico=%.3f", m1, m2);
    check(fabs(m1 - 3.0f) < 1e-6 && fabs(m2 - 3.0f) < 1e-6, "T4 mediana (constante y pico)", buf);
  }

  // T5: Kalman de distancia converge y la varianza baja
  {
    reset_state();
    float est = 0;
    for (int i = 0; i < 200; i++) est = kalmanFilterDistance(5.0f, 2);
    float p_early, p_late;
    reset_state();
    kalmanFilterDistance(5.0f, 3);
    p_early = kalman_dist[3][1];
    for (int i = 0; i < 199; i++) kalmanFilterDistance(5.0f, 3);
    p_late = kalman_dist[3][1];
    // estado estacionario teorico: resolver p=(1-k)(p+q),
    // k=(p+q)/(p+q+r) -> p^2 + q*p - q*r = 0 (calculado de las constantes
    // REALES extraidas, no hardcodeado: si se recalibra q/r el test sigue)
    // arranca en 0 (p_1 = q*(r/(q+r))^2... = 0.030) y SUBE al estacionario.
    float q_ = kalman_dist_q, r_ = kalman_dist_r;
    double p_teo = (-q_ + sqrt((double)q_*q_ + 4.0*q_*r_)) / 2.0;
    char buf[96]; snprintf(buf, 96, "est=%.4f p_1=%.4f p_200=%.4f (teorico %.4f)", est, p_early, p_late, p_teo);
    check(fabs(est - 5.0f) < 0.01 && fabs(p_late - p_teo) < 0.002f, "T5 Kalman distancia", buf);
  }

  // T6: smooth limits comprimen posiciones fuera de la sala
  {
    reset_state(); reset_skip_state();
    unsigned long now = 0;
    float d[6]; float s[6]; int r[6];
    exact_ranges(-2.0, 3.0, 1.0, {0,1,2,3,4,5}, d, s, r);  // tag fuera: x=-2 -> x*0.1
    CycleOut o{};
    for (int c = 0; c < 80; c++) { now += 33; o = run_cycle(d, s, r, now); }
    char buf[80]; snprintf(buf, 80, "x=%.4f (esperado -0.2)", o.x);
    check(fabs(o.x - (-0.2f)) < 0.02, "T6 smooth limits (x=-2 -> -0.2)", buf);
  }

  // T7: TDMA - slots y el bug de main (TAG_ID >= 2 sin turno)
  {
    bool t1_slot0 = tdma_is_my_slot(0, 1);
    bool t1_edge = tdma_is_my_slot(TDMA_SLOT_DURATION_MS - 1, 1);
    bool t1_out = tdma_is_my_slot(TDMA_SLOT_DURATION_MS, 1);
#if HOST_HAS_TDMA_NUM_TAGS
    bool t2_has_slot = false;
    for (unsigned long ms = 0; ms < 10 * TDMA_CYCLE_MS; ms++)
      if (tdma_is_my_slot(ms, 2)) { t2_has_slot = true; break; }
    char buf[96];
    snprintf(buf, 96, "cycle=%lums slot=%lums tags=%d: tag2_con_turno=%d",
             TDMA_CYCLE_MS, TDMA_SLOT_DURATION_MS, (int)TDMA_NUM_TAGS, t2_has_slot);
    check(t1_slot0 && t1_edge && !t1_out && t2_has_slot, "T7 TDMA slots", buf);
#else
    // Rama main: cycle == slot == 33 ms -> TAG_ID 2 nunca tiene turno (bug corregido en PR #5)
    bool t2_has_slot = false;
    for (unsigned long ms = 0; ms < 10000; ms++)
      if (tdma_is_my_slot(ms, 2)) { t2_has_slot = true; break; }
    char buf[96];
    snprintf(buf, 96, "cycle=%lums slot=%lums (sin TDMA_NUM_TAGS): tag2_con_turno=%d -> BUG presente=%d",
             TDMA_CYCLE_MS, TDMA_SLOT_DURATION_MS, t2_has_slot, !t2_has_slot);
    check(!t2_has_slot, "T7 TDMA: bug de main detectado (tag 2 nunca tiene turno)", buf);
#endif
  }

  // T8: fuzz property-based - 20000 ciclos aleatorios, salida siempre finita y acotada
  {
    reset_state(); reset_skip_state();
    std::mt19937 frng(1234);
    std::uniform_real_distribution<float> fd(-0.5f, 25.0f), fs(-115.0f, -40.0f);
    std::bernoulli_distribution fb(0.75);
    unsigned long now = 0;
    int bad = 0, bad_nan = 0;
    for (int c = 0; c < 20000; c++) {
      now += 33;
      float d[6], s[6]; int r[6];
      for (int i = 0; i < 6; i++) { d[i] = fd(frng); s[i] = fs(frng); r[i] = fb(frng) ? 1 : 0; }
      CycleOut o = run_cycle(d, s, r, now);
      bool finite = std::isfinite(o.x) && std::isfinite(o.y) && std::isfinite(o.z)
                 && std::isfinite(o.sigma[0]) && std::isfinite(o.sigma[1]) && std::isfinite(o.sigma[2]);
      bool bounded = fabs(o.x) < 15.0f && fabs(o.y) < 15.0f && o.z > -0.01f && o.z < 15.0f;
      if (!finite) bad_nan++;
      else if (!bounded) bad++;
    }
    char buf[96]; snprintf(buf, 96, "%d fuera de cota + %d no finitas en 20000 ciclos", bad, bad_nan);
    check(bad == 0 && bad_nan == 0, "T8 fuzz 20000 ciclos (finito y acotado)", buf);
  }

  // T10: refinamiento Gauss-Newton - con rangos exactos converge a la
  // posicion real desde el punto WLSQ y nunca devuelve no-finito
  {
    double worst = 0; int fails = 0;
    for (int t = 0; t < 200; t++) {
      double px = ux(rng), py = uy(rng), pz = uz(rng);
      int all[6] = {0,1,2,3,4,5};
      float d[6], ss[6], qq[6];
      for (int i = 0; i < 6; i++) { d[i] = (float)dist3(anchorsPos[i], px, py, pz); ss[i] = -60.0f; qq[i] = 1.0f; }
      float x, y, z;
      if (!calculateWLSQPosition(all, 6, &x, &y, &z, d, ss, qq)) { fails++; continue; }
      double e0 = sqrt((x-px)*(x-px) + (y-py)*(y-py) + (z-pz)*(z-pz));
      if (!refineGaussNewton(all, 6, &x, &y, &z, d, ss, qq, 2)) { fails++; continue; }
      if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) { fails++; continue; }
      double e1 = sqrt((x-px)*(x-px) + (y-py)*(y-py) + (z-pz)*(z-pz));
      if (e1 > worst) worst = e1;
      (void)e0;
    }
    char buf[80]; snprintf(buf, 80, "error max tras GN = %.6f m, fallos=%d", worst, fails);
    check(worst < 1e-3 && fails == 0, "T10 Gauss-Newton (rangos exactos)", buf);
  }

  // T9: anchor que responde con distancia 0 NO debe entrar al solver
  // (isPlausibleDistance lo trata como no-respuesta; fix con los 5 restantes)
  {
    reset_state(); reset_skip_state();
    unsigned long now = 0;
    float d[6]; float s[6]; int r[6];
    exact_ranges(5.3, 3.2, 1.2, {0,1,2,3,4,5}, d, s, r);
    for (int c = 0; c < 60; c++) { now += 33; run_cycle(d, s, r, now); }
    d[5] = 0.0f;  // anchor 6 responde con distancia 0 (implausible)
    CycleOut o{};
    for (int c = 0; c < 40; c++) { now += 33; o = run_cycle(d, s, r, now); }
    double e = sqrt((o.x-5.3)*(o.x-5.3) + (o.y-3.2)*(o.y-3.2));
    char buf[128];
    snprintf(buf, 128, "error_xy=%.4f m con A6 en d=0 (excluido del solver)", e);
    check(e < 0.05 && o.fix_valid, "T9 anchor responde d=0 (excluido)", buf);
  }

  // T10: soft limits derivados de anchorsPos == valores legacy de la sala
  {
    float x, y, z;
    x = 5.0f; y = 3.0f; z = 1.2f; applySoftLimits(x, y, z);
    bool inside = (x == 5.0f && y == 3.0f && z == 1.2f);
    x = 10.6f; y = 6.40f; z = 2.5f; applySoftLimits(x, y, z);
    bool edge = (x == 10.6f && y == 6.40f && z == 2.5f);
    x = -2.0f; y = 3.0f; z = 1.0f; applySoftLimits(x, y, z);
    bool comp = fabsf(x - (-0.2f)) < 1e-6f;
    x = 11.6f; y = 7.40f; z = 4.0f; applySoftLimits(x, y, z);
    bool out = fabsf(x - 10.7f) < 1e-5f && fabsf(y - 6.5f) < 1e-5f && fabsf(z - 2.65f) < 1e-5f;
    char buf[96];
    snprintf(buf, 96, "inside=%d edge=%d comp=%d out=%d", (int)inside, (int)edge, (int)comp, (int)out);
    check(inside && edge && comp && out, "T10 soft limits derivados (0/10.6/6.40/2.5; tope z P4)", buf);
  }

  // T11: floor fix r4 con banda configurable (defaults == legacy [0,2.5])
  {
    bool consts = (FLOOR_FIX_Z_MIN == 0.0f && FLOOR_FIX_Z_MAX == 2.5f);
    reset_state(); reset_skip_state();
    unsigned long now = 0;
    float d[6]; float s[6]; int r[6];
    // Fase 1: z=1.2 en banda -> el Kalman asienta sin clamps
    exact_ranges(5.3, 3.2, 1.2, {0,1,2,3,4,5}, d, s, r);
    CycleOut o{};
    for (int c = 0; c < 60; c++) { now += 33; o = run_cycle(d, s, r, now); }
    float z_settled = o.z;
    bool settled = fabsf(z_settled - 1.2f) < 0.05f && !o.z_clamped;
    // Fase 2: z real 5 m -> soft limits (tope 2.5) la dejan en 2.75 -> OOB ->
    // r4 NO la integra: z se mantiene en el valor asentado, z_clamped cada
    // ciclo y NUNCA teleport a 1.0 (comportamiento pre-r4).
    exact_ranges(5.3, 3.2, 5.0, {0,1,2,3,4,5}, d, s, r);
    int clamps = 0, unclamped_late = 0; float z_min_seen = 1e9f, z_max_seen = -1e9f;
    for (int c = 0; c < 120; c++) {
      now += 33; o = run_cycle(d, s, r, now);
      // Los 2 primeros ciclos la mediana por ancla (ventana 5) aun mezcla
      // distancias de la fase 1: z cae dentro de banda y no hay clamp.
      if (c >= 3 && !o.z_clamped) unclamped_late++;
      clamps += o.z_clamped ? 1 : 0;
      if (o.z < z_min_seen) z_min_seen = o.z;
      if (o.z > z_max_seen) z_max_seen = o.z;
    }
    char buf[192];
    snprintf(buf, 192, "consts=%d settled=%d(z=%.3f) clamps=%d/120 (tarde sin clamp: %d) z en [%.3f, %.3f] (sin teleport)",
             (int)consts, (int)settled, z_settled, clamps, unclamped_late, z_min_seen, z_max_seen);
    check(consts && settled && unclamped_late == 0 &&
          z_min_seen > z_settled - 0.05f && z_max_seen < z_settled + 0.05f,
          "T11 floor fix r4: z OOB no se integra, z_clamped tras la mediana, sin teleport", buf);
  }

  // T12: con z retenida (OOB), sigma_z CRECE (prediccion), no decae
  {
    reset_state(); reset_skip_state();
    unsigned long now = 0;
    float d[6]; float s[6]; int r[6];
    exact_ranges(5.3, 3.2, 1.2, {0,1,2,3,4,5}, d, s, r);
    CycleOut o{};
    for (int c = 0; c < 60; c++) { now += 33; o = run_cycle(d, s, r, now); }
    float sigma_settled = o.sigma[2];
    exact_ranges(5.3, 3.2, 5.0, {0,1,2,3,4,5}, d, s, r);  // z OOB -> retenida
    for (int c = 0; c < 120; c++) { now += 33; o = run_cycle(d, s, r, now); }
    float sigma_after = o.sigma[2];
    // Reentrada: la persona se tumba de verdad (z=0.25). Con p_z honesta la
    // readquisicion es casi inmediata (k ~ 0.9); con la p_z artificialmente
    // pequena de antes tardaba ~11 ciclos Kalman (k=0.24) mas la mediana
    // (~13 total, calculado). Los primeros ~3 ciclos los come la mediana
    // por ancla (ventana 5) al cambiar las distancias.
    exact_ranges(5.3, 3.2, 0.25, {0,1,2,3,4,5}, d, s, r);
    int conv = -1;
    for (int c = 0; c < 30; c++) { now += 33; o = run_cycle(d, s, r, now); if (conv < 0 && fabsf(o.z - 0.25f) < 0.05f) conv = c; }
    char buf[224];
    snprintf(buf, 224, "sigma_z settle=%.4f -> tras 120 OOB=%.4f (sin el fix decae a %.4f); readquisicion z=0.25 en %d ciclos",
             sigma_settled, sigma_after, sqrtf(0.005f * 0.05f), conv);
    check(sigma_after > sigma_settled && conv >= 0 && conv <= 5,
          "T12 z retenida: sigma_z crece (prediccion) + reentrada rapida", buf);
  }

  printf("SELFTEST: %s\n", g_failures == 0 ? "TODO PASS" : "HAY FALLOS");
  return g_failures == 0 ? 0 : 1;
}

// =============================== RUN ===============================

int run_mode() {
  std::string line;
  unsigned long now = 0;
  reset_state(); reset_skip_state();
  while (std::getline(std::cin, line)) {
    if (line.empty()) continue;
    if (line == "RESET") { reset_state(); reset_skip_state(); now = 0;
      for (int i = 0; i < NUM_ANCHORS; i++) g_bias_override[i] = 0.0f;
      printf("RESET_OK\n"); continue; }
    if (line.rfind("BIAS,", 0) == 0) {
      int n = sscanf(line.c_str(), "BIAS,%f,%f,%f,%f,%f,%f",
                     &g_bias_override[0], &g_bias_override[1], &g_bias_override[2],
                     &g_bias_override[3], &g_bias_override[4], &g_bias_override[5]);
      if (n != NUM_ANCHORS) { fprintf(stderr, "BIAS malformada: %s\n", line.c_str()); return 2; }
      printf("BIAS_OK\n"); continue;
    }
    float vals[12]; int resp[6]; unsigned long dt;
    int n = sscanf(line.c_str(), "%lu,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f,%f,%d,%d,%d,%d,%d,%d",
                   &dt, &vals[0], &vals[1], &vals[2], &vals[3], &vals[4], &vals[5],
                   &vals[6], &vals[7], &vals[8], &vals[9], &vals[10], &vals[11],
                   &resp[0], &resp[1], &resp[2], &resp[3], &resp[4], &resp[5]);
    if (n != 19) { fprintf(stderr, "linea malformada: %s\n", line.c_str()); return 2; }
    now += dt;
    CycleOut o = run_cycle(vals, vals + 6, resp, now);
    printf("%.6f,%.6f,%.6f,%d,%d,%.6f,%.6f,%.6f,%d\n",
           o.x, o.y, o.z, o.fix_valid ? 1 : 0, o.z_clamped ? 1 : 0,
           o.sigma[0], o.sigma[1], o.sigma[2], o.n_resp);
  }
  return 0;
}

int main(int argc, char** argv) {
  if (argc < 2) { fprintf(stderr, "uso: %s selftest|run\n", argv[0]); return 2; }
  if (!strcmp(argv[1], "selftest")) return selftest();
  if (!strcmp(argv[1], "run")) return run_mode();
  fprintf(stderr, "modo desconocido: %s\n", argv[1]);
  return 2;
}
