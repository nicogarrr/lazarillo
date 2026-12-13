// net.h - Canal multi-nodo + radios emuladas para correr firmware REAL de
// tag y anclas juntos. Cada nodo tiene su reloj (offset + ppm), el canal
// propaga tramas con ToF geometrico + bias por enlace + ruido por trama,
// colisiones por solape temporal, perdidas en rafagas (Markov) y NLOS por
// enlace. Unidades: tiempo global en DTU (15.65 ps), distancias en m.
#pragma once
#include <cstdint>
#include <cmath>
#include <cstdio>
#include <vector>
#include <random>
#include <algorithm>

namespace net {
// ---- Extensiones banco A/B (COMPARACION): formula y latencias de respuesta ----
#include <cstdlib>
static inline double envd(const char*k,double d){ const char*v=getenv(k); return v?atof(v):d; }
static inline int envi(const char*k,int d){ const char*v=getenv(k); return v?atoi(v):d; }
// UWB_FORMULA: 0 = asimetrica estandar (comportamiento previo del emulador); 1 = formula Fhilb REAL (ds_processRTInfo verbatim) signo chip +; 2 = idem signo chip -
// UWB_REPLY_US: latencia software RX->TX de cada nodo (tag y anchors), media; UWB_REPLY_JIT_US: jitter uniforme +-
// UWB_PPM_MAX: si >0 cada nodo recibe deriva U(-max,max)/2 (tag-anchor llega a +-max)  UWB_OFFSET_NOISE_PPM: ruido de la lectura de clock offset

constexpr double DTU_S = 1.0 / (499.2e6 * 128.0);
constexpr double C_M_S = 299792458.0;
constexpr uint64_t TS_MASK = (1ULL << 40) - 1;
constexpr double FRAME_AIRTIME_DTU = 250e-6 / DTU_S; // ~250 us por trama corta [hipotesis: DS-TWR frames ~150-300 us]

// ---- Wander de reloj (lote fidelidad, carril 7). OFF por defecto (UWB_WANDER=0): ----
// con OFF el emulador es bit-identico al anterior. Estructura del modelo segun
// Navratil & Krska, "Evaluation and Simulation of UWB Transceiver Timebases",
// Eng. Proc. 2025, 88(1), 40, https://doi.org/10.3390/engproc2025088040 (CC BY 4.0):
// deriva con decaimiento exponencial (warm-up) nu(t)=(nu0-ninf)*exp(-t/tau)+ninf
// + ruido RWFM (paseo aleatorio de la deriva). El paper NO da en el texto los
// niveles de ruido (solo figuras); nu0=-2,ninf=2 ppm, tau=5 min es SU ejemplo.
// Los niveles por defecto aqui son SUPUESTOS etiquetados, no medidos.
// UWB_WANDER=1; UWB_WANDER_NU0_PPM (def 0) ; UWB_WANDER_NUINF_PPM (def 0);
// UWB_WANDER_TAU_S (def 300); UWB_WANDER_T0_S (s ya transcurridos de warm-up, def 0);
// UWB_WANDER_RW_PPM_SQRTS (sigma del paseo aleatorio de la deriva, ppm/sqrt(s), def 0.01 [SUPUESTO]);
// UWB_WANDER_SEED (def 1). FWFM (ruido flicker) NO implementado.
struct ClockWander {
  bool on = false;
  double nu0 = 0, ninf = 0, tau_s = 300, t0_s = 0, rw_sigma = 0.01;
  double rw = 0, phase_dtu = 0, last_dtu = -1, cur_ppm = 0;
  std::mt19937_64 g;
  void init(int node_id) {
    rw = phase_dtu = cur_ppm = 0; last_dtu = -1;
    on = envi("UWB_WANDER", 0) != 0;
    if (!on) return;
    nu0 = envd("UWB_WANDER_NU0_PPM", 0.0); ninf = envd("UWB_WANDER_NUINF_PPM", 0.0);
    tau_s = envd("UWB_WANDER_TAU_S", 300.0); t0_s = envd("UWB_WANDER_T0_S", 0.0);
    rw_sigma = envd("UWB_WANDER_RW_PPM_SQRTS", 0.01);
    if (!std::isfinite(nu0) || !std::isfinite(ninf) || !std::isfinite(tau_s)
        || tau_s <= 0 || !std::isfinite(t0_s) || t0_s < 0
        || !std::isfinite(rw_sigma) || rw_sigma < 0) {
      std::fprintf(stderr, "invalid UWB_WANDER parameters\n"); std::exit(2);
    }
    g.seed(1000003ULL * (uint64_t)(envi("UWB_WANDER_SEED", 1)) + (uint64_t)node_id);
    cur_ppm = ppm_det(0.0);
  }
  double ppm_det(double t_s) const { return (nu0 - ninf) * std::exp(-(t_s + t0_s) / tau_s) + ninf; }
  void advance(double t_dtu) {
    if (!on) return;
    if (last_dtu < 0) { last_dtu = t_dtu; return; }
    if (t_dtu <= last_dtu) return;
    double dt_s = (t_dtu - last_dtu) * DTU_S;
    std::normal_distribution<double> n(0.0, rw_sigma * std::sqrt(dt_s));
    rw += n(g);
    cur_ppm = ppm_det(t_dtu * DTU_S) + rw;
    phase_dtu += cur_ppm * 1e-6 * (t_dtu - last_dtu);
    last_dtu = t_dtu;
  }
};


// ---- Deriva lenta de bias por ancla (diagnostico de z, carril 8). OFF por defecto ----
// UWB_TVBIAS_AMP_M (m, def 0): amplitud de la deriva senoidal; sin amp y sin TRUTH el
// emulador es bit-identico al previo. UWB_TVBIAS_PERIOD_S (s, def 60).
// UWB_TVBIAS_TRUTH (ruta): exporta el sesgo TOTAL aplicado en el punto de inyeccion
// (1 muestra por ancla y decima de segundo), para que el analizador consuma la verdad exportada
// en vez de reimplementar la formula. scenarios.cpp marca cada escenario con #SCEN.
// El sesgo se define POR ENLACE/ANCLA: se inyecta en ambas direcciones de los links con tv_anchor>=0 y su fase es 2*pi*tv_anchor/6, independiente del numero
// de nodos y de la direccion de la trama. Valores invalidos: exit 2 (fail-closed).
struct TvBiasCfg { double amp = 0, period = 60; const char* truth = nullptr; };
static inline bool tvbias_cfg(TvBiasCfg* c, char* err, size_t errn) {
  const char* a = getenv("UWB_TVBIAS_AMP_M");
  const char* p = getenv("UWB_TVBIAS_PERIOD_S");
  c->truth = getenv("UWB_TVBIAS_TRUTH");
  auto num = [](const char* s, double* out) {
    if (!s || !*s) return false;
    char* e = nullptr; double v = strtod(s, &e);
    if (!e || *e || !std::isfinite(v)) return false;
    *out = v; return true;
  };
  if (a && !num(a, &c->amp)) { snprintf(err, errn, "UWB_TVBIAS_AMP_M invalido: %s", a); return false; }
  if (p && !num(p, &c->period)) { snprintf(err, errn, "UWB_TVBIAS_PERIOD_S invalido: %s", p); return false; }
  if (c->amp < 0) { snprintf(err, errn, "UWB_TVBIAS_AMP_M negativo: %g", c->amp); return false; }
  if (!(c->period > 0)) { snprintf(err, errn, "UWB_TVBIAS_PERIOD_S debe ser > 0: %g", c->period); return false; }
  if (c->truth && !*c->truth) { snprintf(err, errn, "UWB_TVBIAS_TRUTH vacio"); return false; }
  return true;
}

static inline double tvbias_delta(int anchor, double t_s, const TvBiasCfg& c) {
  if (anchor < 0) return 0.0;
  if (anchor > 5 || !std::isfinite(t_s) || t_s < 0) {
    fprintf(stderr, "FAIL: tvbias ancla/tiempo invalido\n"); exit(2);
  }
  return c.amp == 0.0 ? 0.0 : c.amp * sin(2.0 * M_PI * t_s / c.period + 2.0 * M_PI * anchor / 6.0);
}

struct Link {
  double bias_m = 0.0;      // bias sistematico del enlace (calibracion)
  bool tv_export = false;    // solo direccion tag->ancla en el sidecar
  int tv_anchor = -1;         // ancla estable del enlace para la deriva de bias; -1 = sin deriva [diag z, carril 8]
  bool nlos = false;        // NLOS: atenua RSSI/FP y añade bias nlos
  double nlos_bias_m = 0.40;
  // perdidas en rafagas: cadena de Markov buena/mala por enlace
  double p_enter_bad = 0.0; // prob de entrar en rafaga mala por trama
  double p_stay_bad = 0.9;  // persistencia de la rafaga
  double p_drop_bad = 0.9;  // perdida dentro de la rafaga
  bool bad = false;
  bool off = false;         // enlace muerto (ancla apagada)
  // Cola impulsiva + ceros calibrada de CSV real (lote 48b, default 0 = off):
  // p_outlier: prob de error impulsivo de magnitud ~U(0.5,1.5)*outlier_sigma_m
  // p_zero:    prob de ranging fallido (la trama se entrega pero mide 0 ->
  //            en realidad el firmware no obtiene distancia: se trata como drop)
  // outlier_p_pos: fraccion de outliers POSITIVOS (lote z2). NLOS real: el
  // camino reflejado es mas largo -> el error es positivo. Medido en los CSV
  // reales 20251125: 29/34 outliers positivos (100% fuera de A3). Antes el
  // emulador los inyectaba 50/50, lo que suaviza el sesgo que la geometria
  // proyecta en z. Default 1.0 = fiel a los datos; 0.5 reproduce el
  // comportamiento anterior.
  double p_outlier = 0.0, outlier_sigma_m = 0.5, p_zero = 0.0;
  double outlier_p_pos = 1.0;
};

struct Frame {
  int src = -1, dest = 0, stage = 0;
  int sender = 0;  // byte1 en el cable (getSenderID); dest = byte2
  double t_tx = 0;          // tiempo global de TX
  int rt_round = 0, rt_reply = 0; // payload del REPORT (wire format int32)
  bool corrupted = false;
  int for_node = -1;        // [carril 3] a que nodo contesta (solo informativo, para medir cross-talk; el cable real no lo lleva)
};

class Channel;
#ifndef CHANNEL_5
#define CHANNEL_5 0 // valor irrelevante en el emulador (setChannel es no-op)
#endif
class EmuRadio {
 public:
  int node_id = -1;
  Channel* ch = nullptr;
  double x = 0, y = 0, z = 1.2; // posicion del nodo
  double clk_ppm = 0.0;         // deriva local
  double clk_off = 0.0;         // offset local en DTU
  // estado RX
  bool has_frame = false;
  Frame cur;
  double t_rx_local = 0;        // timestamp local de RX de la trama actual
  double t_tx_local = 0;        // timestamp local del ultimo TX
  double rssi = -100, fp_rssi = -105;
  bool spi_ok = true;
  int dest_filter = 0;
  int sender_id = 0;  // variable sender de la lib (setSenderID)
  std::mt19937_64* rng = nullptr;

  mutable ClockWander wander;   // OFF salvo UWB_WANDER=1
  double effective_ppm() const { return clk_ppm + (wander.on ? wander.cur_ppm : 0.0); }
  uint64_t localNow(double t_global) const {
    wander.advance(t_global);
    return (uint64_t)llround(t_global * (1.0 + clk_ppm * 1e-6) + clk_off + wander.phase_dtu) & TS_MASK;
  }
  // --- interfaz de la libreria DW3000 usada por los sketches ---
  void setDestinationID(int d) { dest_filter = d; }
  void setSenderID(int s) { sender_id = s; }
  int receivedFrameSucc() { return has_frame ? (cur.corrupted ? 2 : 1) : 0; }
  void clearSystemStatus() { has_frame = false; }
  void standardRX() {}
  bool ds_isErrorFrame() { return cur.corrupted; }
  int ds_getStage() { return cur.stage; }
  // Layout real de la lib [lectura de codigo, no hardware]: byte1 = sender
  // (en ds_sendRTInfo la lib escribe ahi la variable destination = ID de
  // ancla; ver ds_sendRTInfo), byte2 = dest. Identidad peer: poll/final
  // sender=TAG_ID dest=ancla; respuesta sender=ancla dest=TAG_ID; report
  // byte1=ancla byte2=TAG_ID.
  int getSenderID() { return cur.sender; }
  int last_rx_src = -1;
  int getDestinationID() { return cur.dest; }
  unsigned long long readRXTimestamp() { return (unsigned long long)t_rx_local; }
  unsigned long long readTXTimestamp() { return (unsigned long long)t_tx_local; }
  float getSignalStrength() { return (float)rssi; }
  double getFirstPathSignalStrength() { return fp_rssi; }
  bool checkSPI() { return spi_ok; }
  // Ciclo de vida de radio que el sketch usa en setup y en el watchdog de
  // chip sordo: la radio emulada no tiene estado de lockup, asi que el
  // re-init es un no-op sano (siempre vuelve a IDLE).
  void softReset() {}
  bool init() { return true; }
  void setChannel(int) {}
  void setPreambleCode(int) {}
  void setupGPIO() {}
  void configureAsTX() {}
  bool checkForIDLE() { return true; }
  int read(int reg, int off) {
    // Cabecera RX 0x12:0x00 en una lectura: mode(1, setMode de la lib) |
    // sender<<8 | dest<<16 | stage<<24 (parseFrameHeader del ancla).
    if (reg == 0x12 && off == 0x00)
      return 1 | ((cur.sender & 0xFF) << 8) | ((cur.dest & 0xFF) << 16)
             | ((cur.stage & 0x7) << 24);
    if (reg == 0x12 && off == 0x04) return cur.rt_round;
    if (reg == 0x12 && off == 0x08) return cur.rt_reply;
    return 0;
  }
  bool ds_sendFrame(int stage);      // definida tras Channel
  bool ds_sendRTInfo(int r, int q);  // idem
  int getRawClockOffset() {
    static int F=envi("UWB_FORMULA",0);
    if(F==0) return last_peer_ppm;
    double noise=0; { static double nz=envd("UWB_OFFSET_NOISE_PPM",0.0); if(nz>0&&rng){ std::normal_distribution<double> n(0,nz); noise=n(*rng);} }
    double ratio=(last_peer_ppm_f-effective_ppm()+noise)*1e-6;          // offset del emisor visto por este nodo
    double s_=(F==1)?1.0:-1.0;
    return (int)llround(s_*ratio*1e6/(-0.5731e-3));              // unidades del registro como en DW3000Class::getClockOffset
  }
  int last_peer_ppm = 0; double last_peer_ppm_f = 0;
  // F=0: formula asimetrica estandar. F=1/2: ds_processRTInfo REAL de Fhilb (lineas 413-436 DW3000.cpp) en long double
  double ds_processRTInfo(long long tRa, long long tDa, long long tRb,
                          long long tDb, int clock_offset_ppm) {
    static int F=envi("UWB_FORMULA",0);
    if(F==0){
      double num = (double)tRa * (double)tRb - (double)tDa * (double)tDb;
      double den = (double)tRa + (double)tDa + (double)tRb + (double)tDb;
      if (den == 0.0) return 0.0;
      return num / den / (1.0 + clock_offset_ppm * 1e-6);
    }
    int t_roundA=(int)tRa,t_replyA=(int)tDa,t_roundB=(int)tRb,t_replyB=(int)tDb;
    long double off = (long double)clock_offset_ppm * (-0.5731e-3f) / 1000000;   // getClockOffset(raw)
    int reply_diff = t_replyA - t_replyB;
    long double clock_offset = t_replyA > t_replyB ? 1.0 + off : 1.0 - off;
    int first_rt = t_roundA - t_replyB;
    int second_rt = t_roundB - t_replyA;
    int combined_rt = (first_rt + second_rt - (reply_diff - (reply_diff * clock_offset))) / 2;
    return combined_rt / 2;
  }
  float convertToCM(double rt) { return (float)(rt * DTU_S * C_M_S * 100.0); }
};

class Channel {
 public:
  // t_arrival = frente de onda en el receptor (timestamp RMARKER, como el
  // DW3000 real); t_deliver = fin del airtime (cuando el firmware puede
  // consumirla). Antes habia un solo tiempo (= frente de onda) y la trama se
  // consumia ANTES de acabar de transmitirse: los solapes entre tramas
  // separadas <AIRTIME eran invisibles porque la primera ya salia de la cola
  // (medido: col=0 estructural en solapes reales; barrido multitag, carril 5).
  // OJO: NO timestampar al fin de la trama — el DS-TWR es simetrico salvo
  // por ese desplazamiento y cada ranging sale inflado en +AIRTIME (~75 m a
  // 250 us; medido: S1 fix=0). RMARKER al frente, entrega al final.
  struct Event { double t_arrival; double t_deliver; Frame f; int dst_node; };
  std::vector<EmuRadio*> nodes;
  std::vector<std::vector<Link>> links; // links[src][dst]
  std::vector<Event> queue;
  double now = 0; // DTU global
  long tx_frames = 0, corrupted_frames = 0, dropped_frames = 0; // airtime/colisiones
  double airtime_dtu = 0;
  double stage_drop[8] = {0,0,0,0,0,0,0,0}; // prob. de perder CUALQUIER trama de esa etapa (1=poll,2=resp,3=final,4=report), independiente por receptor
  double frame_sigma_dtu = 0.10 / C_M_S / DTU_S / 2.0; // ruido por trama (~la mitad del ToF) [calibrado: da sigma ranging ~6 cm]
  std::mt19937_64 rng;
  long tv_last_sec[6] = {-1, -1, -1, -1, -1, -1}; // dedup del sidecar de verdad (1 muestra por ancla y decima de segundo)

  explicit Channel(uint64_t seed = 1) : rng(seed) {
    TvBiasCfg c; char err[200] = "";
    if (!tvbias_cfg(&c, err, sizeof err)) { fprintf(stderr, "FAIL: %s\n", err); exit(2); }
  }

  int addNode(EmuRadio* r) {
    r->node_id = nodes.size(); r->ch = this; r->rng = &rng;
    { static double PM=envd("UWB_PPM_MAX",0.0); if(PM>0){ std::uniform_real_distribution<double> u(-PM/2,PM/2); r->clk_ppm=u(rng);} }
    r->wander.init(r->node_id);
    nodes.push_back(r);
    for (auto& row : links) row.resize(nodes.size());
    links.resize(nodes.size());
    for (auto& row : links) row.resize(nodes.size());
    return r->node_id;
  }
  static double dist(const EmuRadio& a, const EmuRadio& b) {
    double dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return sqrt(dx * dx + dy * dy + dz * dz);
  }
  void transmit(int src, Frame f, double lat_dtu = 0.0) {
    EmuRadio& s = *nodes[src];
    const double now0 = now; (void)now0; const double tnow = now + lat_dtu;
    f.t_tx = tnow;
    tx_frames++; airtime_dtu += FRAME_AIRTIME_DTU;
    // ventana de solape para colisiones
    for (auto& e : queue)
      if (fabs(e.t_arrival - (tnow)) < FRAME_AIRTIME_DTU && e.f.src != src) {
        e.f.corrupted = true; corrupted_frames++; // la trama en vuelo se corrompe
      }
    for (size_t j = 0; j < nodes.size(); j++) {
      if ((int)j == src) continue;
      Link& L = links[src][j];
      if (L.off) { dropped_frames++; continue; }
      std::uniform_real_distribution<double> u(0.0, 1.0);
      // Markov de rafagas
      if (L.bad) { if (u(rng) > L.p_stay_bad) L.bad = false; }
      else if (u(rng) < L.p_enter_bad) L.bad = true;
      if (L.bad && u(rng) < L.p_drop_bad) { dropped_frames++; continue; }
      if (f.stage >= 0 && f.stage < 8 && stage_drop[f.stage] > 0 && u(rng) < stage_drop[f.stage]) { dropped_frames++; continue; }
      if (L.p_zero > 0 && u(rng) < L.p_zero) { dropped_frames++; continue; } // ranging fallido (CSV: dist=0)
      double d = dist(s, *nodes[j]);
      double bias = L.bias_m + (L.nlos ? L.nlos_bias_m : 0.0);
      if (L.tv_anchor >= 0) { // deriva de bias por ancla [diag z, carril 8]
        if (L.tv_anchor > 5) { fprintf(stderr, "FAIL: tv_anchor fuera de [0,5]: %d\n", L.tv_anchor); exit(2); }
        TvBiasCfg c; char terr[200] = "";
        if (!tvbias_cfg(&c, terr, sizeof terr)) { fprintf(stderr, "FAIL: %s\n", terr); exit(2); }
        if (c.amp != 0.0 || c.truth) {
          bias += tvbias_delta(L.tv_anchor, tnow * DTU_S, c);
          if (c.truth && L.tv_export) {
            static FILE* tvf = nullptr; static bool tv_hdr = false; // proceso: un sidecar por corrida
            if (!tvf) {
              tvf = fopen(c.truth, "a");
              if (!tvf) { fprintf(stderr, "FAIL: no se puede abrir UWB_TVBIAS_TRUTH=%s\n", c.truth); exit(2); }
            }
            if (!tv_hdr) {
              if (fprintf(tvf, "# TVBIAS_TRUTH v1 amp_m=%.17g period_s=%.17g fase=2*pi*ancla/6\n", c.amp, c.period) < 0) {
                fprintf(stderr, "FAIL: truth header write\n"); exit(2);
              }
              tv_hdr = true;
            }
            // dedup a 0.1 s: interp. lineal entre muestras deja error <= amp*(2pi/P)^2*(0.05)^2/2
            // (cota solo si las tramas cubren cada decima; el parser limita huecos) [SIM]
            long ds = (long)floor(tnow * DTU_S * 10.0);
            if (tv_last_sec[L.tv_anchor] != ds) {
              tv_last_sec[L.tv_anchor] = ds;
              if (fprintf(tvf, "S %.17g %d %.17g\n", tnow * DTU_S, L.tv_anchor, bias) < 0 || fflush(tvf) != 0) {
                fprintf(stderr, "FAIL: truth sample write\n"); exit(2);
              }
            }
          }
        }
      }
      double tof = (d + bias) / C_M_S / DTU_S;
      // colision: otra TX activa del mismo aire en esta RX
      bool coll = false;
      for (auto& e : queue)
        if (e.dst_node == (int)j && fabs(e.t_arrival - (tnow + tof)) < FRAME_AIRTIME_DTU) { coll = true; e.f.corrupted = true; }
      Frame fj = f;
      fj.corrupted = fj.corrupted || coll;
      queue.push_back({tnow + tof, tnow + tof + FRAME_AIRTIME_DTU, fj, (int)j});
    }
  }
  void deliverUntil(double t) { // entrega eventos hasta tiempo t
    std::sort(queue.begin(), queue.end(), [](const Event& a, const Event& b) { return a.t_deliver < b.t_deliver; });
    while (!queue.empty() && queue.front().t_deliver <= t) {
      Event e = queue.front(); queue.erase(queue.begin());
      EmuRadio& r = *nodes[e.dst_node];
      Link& L = links[e.f.src][e.dst_node];
      std::normal_distribution<double> n(0.0, frame_sigma_dtu);
      r.cur = e.f; r.last_rx_src = e.f.src;
      double err = n(rng);
      if (L.p_outlier > 0) {   // cola impulsiva calibrada de CSV (lote 48b)
        std::uniform_real_distribution<double> u(0.0, 1.0);
        if (u(rng) < L.p_outlier) {
          double mag = (0.5 + u(rng)) * L.outlier_sigma_m / C_M_S / DTU_S;
          err += (u(rng) < L.outlier_p_pos ? mag : -mag);
        }
      }
      r.t_rx_local = (double)r.localNow(e.t_arrival) + err;
      r.has_frame = true;
      double d = dist(*nodes[e.f.src], r);
      r.rssi = -60.0 - 20.0 * log10(d > 0.1 ? d : 0.1) - (L.nlos ? 8.0 : 0.0);
      r.fp_rssi = r.rssi - (L.nlos ? 8.0 : 1.5); // NLOS: FP cae mas que el total
      r.last_peer_ppm = (int)llround(nodes[e.f.src]->effective_ppm()); r.last_peer_ppm_f = nodes[e.f.src]->effective_ppm();
    }
    now = t;
  }
};

static inline double reply_lat_dtu(std::mt19937_64* rng,int node_id=0){
  static double L=envd("UWB_REPLY_US",0.0), J=envd("UWB_REPLY_JIT_US",0.0), LT=envd("UWB_TAG_REPLY_US",-1.0);
  double us=(node_id>=6&&LT>=0)?LT:L; if(J>0&&rng){ std::uniform_real_distribution<double> u(-J,J); us+=u(*rng);} if(us<0) us=0; return us*1e-6/DTU_S; }
inline bool EmuRadio::ds_sendFrame(int stage) {
  double lat=reply_lat_dtu(rng,node_id);
  t_tx_local = (double)localNow(ch->now+lat);
  Frame f; f.src = node_id; f.sender = sender_id; f.dest = dest_filter; f.stage = stage; f.for_node = last_rx_src;
  ch->transmit(node_id, f, lat);
  return true;
}
inline bool EmuRadio::ds_sendRTInfo(int r, int q) {
  double lat=reply_lat_dtu(rng,node_id);
  t_tx_local = (double)localNow(ch->now+lat);
  // ds_sendRTInfo de la lib: byte1 = variable destination, byte2 = sender.
  Frame f; f.src = node_id; f.sender = dest_filter; f.dest = sender_id; f.stage = 4; f.rt_round = r; f.rt_reply = q; f.for_node = last_rx_src;
  ch->transmit(node_id, f, lat);
  return true; // el emulador no modela fallo de TX-done; la perdida la decide el canal
}

} // namespace net
