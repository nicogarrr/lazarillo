// tag_runner.inc - runner del tag para un namespace de core dado (NS).
// Se incluye varias veces con distinto NS/SUF. La secuencia de ranging
// refleja TaskUWB (citada en test_emu.cpp); filtros y solver son VERBATIM.
// Funciones auxiliares puras (isPlausibleDistance, tdmaIsMySlot,
// rangingQuality...) no las extrae extract_core.py: van citadas del sketch.
#ifndef NS
#error "define NS y SUF antes de incluir"
#endif
// WLSQ_NEEDS_QUALITY: 1 si el solver de este firmware toma local_quality (8 args)
#include <cstring>
#include <array>
#include <vector>

#define _CAT2(a,b) a##b
#define _CAT(a,b) _CAT2(a,b)
#define TRUNNER _CAT(TagRunner_, SUF)

#ifndef ITAGNODE_DEFINED
#define ITAGNODE_DEFINED
// [lote 48c] traza de cadencia real compartida por el harness (una TU por harness)
std::vector<long> g_cadence_trace_ms;
size_t g_cadence_idx = 0;
// [lote 48d] replay de distancias reales (CSV) por el pipeline del firmware:
// una fila = un ciclo; distancias <=0.01 cuentan como ranging fallido.
std::vector<std::array<double,6>> g_replay_rows;
size_t g_replay_idx = 0;
// [carril 3] contadores de cross-talk de REPORT (stage 4) medidos en bancos con solape real.
// g_check_report_sender=1 = firmware actual: exige getSenderID()==ancla en el report.
// 0 = comportamiento ANTIGUO (aceptaba cualquier report stage-4), solo para el A/B de crosstalk.
int g_check_report_sender = 1;
struct XtStats { long reports = 0, wrong_anchor = 0, wrong_tag = 0, wrong_plausible_big = 0, rejected_by_check = 0; double worst_err_m = 0; };
XtStats g_xt;


// [lote z10] Diagnostico AISLADO de estimabilidad online de sesgos por
// ancla: solo emulador, no toca firmware ni defaults y no aplica ninguna
// correccion en runtime. UWB_BIAS_DIAG=<fichero> vuelca por fix: t,
// posicion cruda del solver, verdad y distancias medidas por ancla
// respondida. Def off = cero coste y comportamiento bit-identico.
static FILE* g_bias_diag = nullptr;
static int g_bias_diag_init = 0;
static bool g_bias_diag_anchors = false;   // cabecera ANCHOR una vez por fichero
static FILE* bias_diag_file() {
  if (!g_bias_diag_init) {
    g_bias_diag_init = 1;
    const char* dp = getenv("UWB_BIAS_DIAG");
    if (dp) {
      g_bias_diag = fopen(dp, "w");   // trunca: no acumula entre corridas
      if (!g_bias_diag) {             // fail-closed: diagnostico sin datos no vale
        fprintf(stderr, "FAIL: UWB_BIAS_DIAG no se puede abrir: %s\n", dp);
        exit(2);
      }
    }
  }
  return g_bias_diag;
}
static void diag_scen(const char* name) {
  FILE* f = bias_diag_file();
  if (f) { fprintf(f, "SCEN %s\n", name); fflush(f); }
  const char* tp = getenv("UWB_TVBIAS_TRUTH"); // [diag z, carril 8] delimita el escenario en el sidecar de verdad
  if (tp && *tp) {
    FILE* t = fopen(tp, "a");
    if (!t || fprintf(t, "#SCEN %s\n", name) < 0 || fclose(t) != 0) {
      fprintf(stderr, "FAIL: no se puede escribir marcador UWB_TVBIAS_TRUTH\n"); exit(2);
    }
  }
}

struct ITagNode { // interfaz para barridos multi-tag heterogeneos
  virtual ~ITagNode() {}
  virtual void cycle_if(World& w, double truth[3]) = 0;
  virtual net::EmuRadio* rad() = 0;
  virtual void set_tdma(int id, long cyc, long slot, double off) = 0;
  virtual void set_interleave(bool v) = 0;
  virtual void advance(double dt) = 0;
  virtual double now() = 0;
  virtual int n_fixes() = 0;
  virtual int n_cycles() = 0;
  virtual const std::vector<std::array<double,4>>& fxyz() = 0;
  virtual void set_pos(double x, double y, double z) = 0;
};
#endif

#ifndef ID_PONG_ARR_DEFINED
#define ID_PONG_ARR_DEFINED
static const int ID_PONG_ARR[6] = {1, 2, 3, 4, 5, 6}; // ID_PONG del sketch
#endif

struct TRUNNER : ITagNode {
  // ITagNode
  void cycle_if(World& w, double truth[3]) override { run_cycle(w, truth); }
  net::EmuRadio* rad() override { return &radio; }
  void set_tdma(int id, long cyc, long slot, double off) override {
    tag_id = id; cycle_ms = cyc; slot_ms = slot; slot_offset_ms = off;
  }
  void set_interleave(bool v) override { interleave = v; }
  void advance(double) override {} // el tiempo lo lleva el mundo (epoch compartido)
  double now() override { return t_ms; }
  int n_fixes() override { return fixes; }
  int n_cycles() override { return cycles; }
  const std::vector<std::array<double,4>>& fxyz() override { return fixes_xyz; }
  void set_pos(double x, double y, double z) override { radio.x = x; radio.y = y; radio.z = z; }

  net::EmuRadio radio;
  double t_ms = 0;            // millis locales del tag (desde su boot)
  int tag_id = 1;
  double slot_offset_ms = 0;  // fase TDMA (SNTP alineado: 0 en ambos tags)
  long cycle_ms = -1, slot_ms = -1; // -1 = constantes del sketch (TDMA_NUM_TAGS=2)
  // [lote 48c] traza de cadencia real (periodo entre ciclos, ms, del CSV via
  // extract_cadence.py). Cuando la global no esta vacia sustituye a la puerta
  // TDMA ideal: modela la cadencia end-to-end observada (slot+SPI+FreeRTOS+host).
  bool cadence_started = false;
  double last_cadence_run_ms = 0;
  bool lowPowerMode = false;
  int consecutive_timeouts = 0;
  float local_anchor_distance[NUM_ANCHORS] = {0};
  float local_pot_sig[NUM_ANCHORS] = {0};
  float local_quality[NUM_ANCHORS] = {0};
  bool local_responded[NUM_ANCHORS] = {false};
  unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};
  bool anchor_is_active[NUM_ANCHORS];
  int anchor_fail_count[NUM_ANCHORS] = {0};
  unsigned long anchor_backoff_ms[NUM_ANCHORS] = {0};
  // metricas
  int cycles = 0, fixes = 0, timeouts = 0, skipped_slots = 0;
  long deactivations = 0;
  double conv_ms = -1;        // arranque en frio: ms hasta |err|<0.3
  std::vector<std::array<double,4>> fixes_xyz; // x,y,z,t
  double last_fix_ms = -1e9;
  long last_slot_idx = -1; // un barrido por slot (updateInterval del sketch)

  void reset() { // arranque en frio = boot del sketch
    for (int i = 0; i < NUM_ANCHORS; i++) {
      anchor_is_active[i] = true; anchor_fail_count[i] = 0; anchor_inactive_ts[i] = 0; anchor_backoff_ms[i] = 0;
      NS::median_init[i] = false;
      for (int j = 0; j < NS::MEDIAN_WINDOW_SIZE; j++) NS::median_buffer[i][j] = 0;
      NS::kalman_dist[i][0] = 0; NS::kalman_dist[i][1] = 0;
    }
    NS::kalman_x = 0; NS::kalman_y = 0; NS::kalman_z = 0;
    NS::kalman_p_x = 1; NS::kalman_p_y = 1; NS::kalman_p_z = 1;
    local_quality_fills();
    cycles = fixes = timeouts = 0; deactivations = 0; conv_ms = -1; fixes_xyz.clear();
  }
  void local_quality_fills() {
    for (int i = 0; i < NUM_ANCHORS; i++) { local_anchor_distance[i] = 0; local_pot_sig[i] = -120; local_quality[i] = 1.0f; local_responded[i] = false; }
  }

  // --- citadas del sketch (funciones puras, no extraidas) ---
  static bool isPlausibleDistance(float d) { return d > 0.2f && d < 60.0f; } // uwb_tag.ino (60 m: 30 rechazaba rangings validos en campo 40x20)
  bool tdma_my_slot(double now_ms) { // uwb_tag.ino tdmaIsMySlot sobre epoch compartido (mundo)
    unsigned long cyc = cycle_ms > 0 ? (unsigned long)cycle_ms : NS::TDMA_CYCLE_MS;
    unsigned long slot = slot_ms > 0 ? (unsigned long)slot_ms : NS::TDMA_SLOT_DURATION_MS;
    unsigned long epoch = (unsigned long)(now_ms + slot_offset_ms);
    unsigned long tic = epoch % cyc;
    unsigned long start = (unsigned long)(tag_id - 1) * slot;
    return tic >= start && tic < start + slot;
  }
  // VERBATIM de uwb_tag.ino (ronda 3; en BEFORE no existen):
  //   isLikelyNLOS: (total - first_path) > NLOS_MARGIN_DB (6.0)
  //   rangingQuality: NLOS ? NLOS_WEIGHT_FACTOR (0.25) : 1.0
  static float rangingQuality_R3(float total_dbm, float fp_dbm) {
    return (total_dbm - fp_dbm) > 6.0f ? 0.25f : 1.0f;
  }

  // Un intercambio DS-TWR completo con un ancla, con anclas reales corriendo
  // su state machine en el mundo. Devuelve distancia o -1 (timeout).
  //
  // [interleave] Maquina de estados REANUDABLE (ex_phase): cada llamada a
  // exchange_step es un quantum; quien espera una trama devuelve false y
  // cede. Asi, en bancos multi-tag, otros tags transmiten MIENTRAS este
  // espera: el canal ve los solapes y cuenta colisiones reales. La version
  // bloqueante exchange() (suites mono-tag) es un bucle sobre exchange_step
  // con world.step(0.1), misma semantica que el codigo original.
  int ex_phase = 0; // 0 = libre, 1 = respuesta (stage 2) pendiente, 2 = report (stage 4) pendiente
  double ex_t0 = 0;
  unsigned long long ex_tx = 0, ex_rx = 0;
  long long ex_t_roundA = 0, ex_t_replyA = 0;
  double ex_result = -1.0;

  // Un quantum del intercambio. true = terminado (resultado en ex_result).
  template <typename WORLD>
  bool exchange_step(WORLD& world, int anchor_idx) {
    const unsigned long RESPONSE_TIMEOUT = 3; // sketch
    if (ex_phase == 0) {
      // case 0: Send Poll
      radio.setSenderID(tag_id); // TAG_ID: identidad peer (uwb_tag.ino)
      radio.setDestinationID(ID_PONG_ARR[anchor_idx]); // {1..6} como el sketch
      radio.ds_sendFrame(1);
      ex_tx = radio.readTXTimestamp();
      ex_t0 = world.now_ms();
      ex_phase = 1;
      return false;
    }
    if (ex_phase == 1) {
      // case 1: Wait for Response
      if (radio.receivedFrameSucc()) {
        radio.clearSystemStatus();
        if (radio.ds_getStage() == 2 && radio.getSenderID() == ID_PONG_ARR[anchor_idx]
            && radio.getDestinationID() == tag_id
            && !radio.ds_isErrorFrame()) {
          // case 2: Send Final
          ex_rx = radio.readRXTimestamp();
          radio.setSenderID(tag_id); // restate, como el sketch
          radio.setDestinationID(ID_PONG_ARR[anchor_idx]);
          radio.ds_sendFrame(3);
          ex_t_roundA = (long long)(ex_rx - ex_tx);
          ex_tx = radio.readTXTimestamp();
          ex_t_replyA = (long long)(ex_tx - ex_rx);
          ex_t0 = world.now_ms();
          ex_phase = 2;
          return false;
        }
      }
      if (world.now_ms() - ex_t0 >= RESPONSE_TIMEOUT) { ex_result = -1.0; ex_phase = 0; return true; }
      return false;
    }
    // ex_phase == 2: case 3: Wait for Report
    if (radio.receivedFrameSucc()) {
      radio.clearSystemStatus();
      if (radio.ds_getStage() == 4 && !radio.ds_isErrorFrame()
          && (!g_check_report_sender
              || (radio.getSenderID() == ID_PONG_ARR[anchor_idx]
                  && radio.getDestinationID() == tag_id)
              || (g_xt.rejected_by_check++, false))) {
        // case 4: Calculate
        int clock_offset = radio.getRawClockOffset();
        double ranging_time = radio.ds_processRTInfo(ex_t_roundA, ex_t_replyA,
            radio.read(0x12, 0x04), radio.read(0x12, 0x08), clock_offset);
        float d = radio.convertToCM(ranging_time) / 100.0f;
        local_pot_sig[anchor_idx] = radio.getSignalStrength();
        { // [carril 3] medicion de cross-talk: origen del report aceptado y error de la distancia
          g_xt.reports++;
          bool wa = radio.cur.src != anchor_idx;
          bool wt = !wa && radio.cur.for_node != radio.node_id;
          if (wa) g_xt.wrong_anchor++; else if (wt) g_xt.wrong_tag++;
          if (wa || wt) {
            double dx = radio.x - NS::anchorsPos[anchor_idx][0], dy = radio.y - NS::anchorsPos[anchor_idx][1], dz = radio.z - NS::anchorsPos[anchor_idx][2];
            double err = fabs((double)d - sqrt(dx*dx + dy*dy + dz*dz));
            if (err > g_xt.worst_err_m) g_xt.worst_err_m = err;
            if (err > 0.5 && isPlausibleDistance(d)) g_xt.wrong_plausible_big++;
          }
        }
        ex_result = d;
        ex_phase = 0;
        return true;
      }
    }
    if (world.now_ms() - ex_t0 >= RESPONSE_TIMEOUT) { ex_result = -1.0; ex_phase = 0; return true; }
    return false;
  }

  // Version bloqueante (suites mono-tag): identica al codigo original.
  template <typename WORLD>
  double exchange(WORLD& world, int anchor_idx) {
    ex_phase = 0;
    exchange_step(world, anchor_idx); // envia el poll
    while (true) {
      world.step(0.1); t_ms = world.now_ms();
      if (exchange_step(world, anchor_idx)) return ex_result;
    }
  }

// Un ciclo de ranging completo (todos los anclas) + fix. Refleja TaskUWB.
  // Modo interleave (bancos multi-tag, p.ej. emu_multitag): el ciclo es
  // REANUDABLE, un intercambio de ancla por llamada, para que varios tags
  // compartan el aire de verdad y el canal vea solapes y colisiones. Sin
  // esto run_cycle corria el barrido de 6 anclas atomico: ningun tag
  // transmitia mientras otro estaba activo y las colisiones salian siempre 0
  // incluso con TDMA desalineado (medido en el barrido N x slot).
  bool interleave = false; // multitag lo activa; las suites mono-tag no cambian
  int pending_anchor = 0;
  bool cycle_open = false;

  template <typename WORLD>
  void run_cycle(WORLD& world, double truth[3]) {
    if (!cycle_open) {
      if (!g_cadence_trace_ms.empty()) { // [lote 48c] cadencia trace-driven
        if (!cadence_started) { cadence_started = true; last_cadence_run_ms = world.now_ms(); }
        else if (world.now_ms() - last_cadence_run_ms < g_cadence_trace_ms[g_cadence_idx]) return;
        last_cadence_run_ms = world.now_ms();
        g_cadence_idx = (g_cadence_idx + 1) % g_cadence_trace_ms.size();
      } else { // un barrido por slot TDMA (guarda updateInterval del sketch)
        long cyc = cycle_ms > 0 ? cycle_ms : (long)NS::TDMA_CYCLE_MS;
        long slot_idx = (long)((world.now_ms() + slot_offset_ms) / cyc);
        if (slot_idx == last_slot_idx) return;           // ya barri en este slot
        if (!tdma_my_slot(world.now_ms())) { skipped_slots++; return; } // no es mi slot: el sketch espera
        last_slot_idx = slot_idx;
      }
      cycles++;
      t_ms = world.now_ms();
      for (int k = 0; k < NUM_ANCHORS; k++) local_responded[k] = false;
      pending_anchor = 0;
      cycle_open = true;
    }
    for (int ii = pending_anchor; ii < NUM_ANCHORS; ii++) {
      bool skipped_inactive = false;
      if (!anchor_is_active[ii]) {
#if LOOP_BATCH4
        unsigned long retry_ms = anchor_backoff_ms[ii];
#else
        unsigned long retry_ms = 2000; // legado: penalizacion fija RETRY_INTERVAL
#endif
        if ((unsigned long)world.now_ms() - anchor_inactive_ts[ii] < retry_ms) {
          local_anchor_distance[ii] = 0; local_pot_sig[ii] = -120.0f;
          skipped_inactive = true;
        }
      }
      if (!skipped_inactive) {
        if (g_cadence_trace_ms.empty() && !tdma_my_slot(world.now_ms()) && ex_phase == 0) break; // fin de slot: el sketch abandona el barrido (no a medio intercambio)
        double d;
        if (!g_replay_rows.empty()) {           // [lote 48d] replay CSV
          if (g_replay_idx >= g_replay_rows.size()) { cycle_open = false; return; } // sesion agotada
          d = g_replay_rows[g_replay_idx][ii];
          if (d <= 0.01) d = -1.0;              // el CSV graba 0 = ranging fallido
          radio.rssi = -65.0; radio.fp_rssi = -66.5; // sin RSSI en el CSV: LOS nominal -> quality 1.0
        } else if (interleave) {
          if (!exchange_step(world, ii)) return;  // intercambio en curso: cede hasta el proximo tick
          d = ex_result;
        } else d = exchange(world, ii);
        if (d < 0) { // timeout
          timeouts++;
          anchor_fail_count[ii]++;
          consecutive_timeouts++;
          if (anchor_fail_count[ii] >= NS::MAX_FAILURES) {
            anchor_is_active[ii] = false; anchor_inactive_ts[ii] = (unsigned long)world.now_ms();
            anchor_fail_count[ii] = 0; deactivations++;
#if LOOP_BATCH4
            anchor_backoff_ms[ii] = anchor_backoff_ms[ii]
              ? (anchor_backoff_ms[ii] * 2 > 2000 ? 2000 : anchor_backoff_ms[ii] * 2) : 250;
#endif
          }
          local_anchor_distance[ii] = 0; local_pot_sig[ii] = -120.0f;
        } else {
          consecutive_timeouts = 0;
          if (isPlausibleDistance((float)d)) {
            local_responded[ii] = true;
            anchor_is_active[ii] = true; anchor_fail_count[ii] = 0;
#if LOOP_BATCH4
            anchor_backoff_ms[ii] = 0;
#endif
            float fp = (float)radio.getFirstPathSignalStrength();
#if WLSQ_NEEDS_QUALITY
            local_quality[ii] = rangingQuality_R3(local_pot_sig[ii], fp);
#else
            (void)fp; local_quality[ii] = 1.0f;
#endif
            float median_dist = NS::calculateMedian((float)d, ii);
            local_anchor_distance[ii] = NS::kalmanFilterDistance(median_dist, ii);
          } else {
            local_responded[ii] = false;
            local_anchor_distance[ii] = 0;
            anchor_fail_count[ii]++;
            if (anchor_fail_count[ii] >= NS::MAX_FAILURES) { anchor_is_active[ii] = false; anchor_inactive_ts[ii] = (unsigned long)world.now_ms(); anchor_fail_count[ii] = 0;
#if LOOP_BATCH4
              anchor_backoff_ms[ii] = anchor_backoff_ms[ii] ? (anchor_backoff_ms[ii] * 2 > 2000 ? 2000 : anchor_backoff_ms[ii] * 2) : 250;
#endif
            }
          }
        }
      }
      if (interleave) { pending_anchor = ii + 1; return; } // un ancla por llamada
    }
    int responded_idx[NUM_ANCHORS]; int nresp = 0;
    for (int k = 0; k < NUM_ANCHORS; k++)
      if (local_responded[k]) responded_idx[nresp++] = k;
    if (nresp >= 4) {
      float x, y, z; bool ok;
#if WLSQ_NEEDS_QUALITY
      ok = NS::calculateWLSQPosition(responded_idx, nresp, &x, &y, &z,
                                     local_anchor_distance, local_pot_sig, local_quality);
#else
      ok = NS::calculateWLSQPosition(responded_idx, nresp, &x, &y, &z,
                                     local_anchor_distance, local_pot_sig);
#endif
#if WLSQ_NEEDS_QUALITY
      if (ok) ok = NS::refineGaussNewton(responded_idx, nresp, &x, &y, &z,
                              local_anchor_distance, local_pot_sig, local_quality, 1);
#endif
      if (ok) {
        { FILE* f = bias_diag_file();   // [lote z10] volcado diagnostico
          if (f) {
            if (!g_bias_diag_anchors) { g_bias_diag_anchors = true;
              for (int i = 0; i < NUM_ANCHORS; i++)
                fprintf(f, "ANCHOR %d %.4f %.4f %.4f\n", i,
                        (double)NS::anchorsPos[i][0], (double)NS::anchorsPos[i][1],
                        (double)NS::anchorsPos[i][2]); }
            fprintf(f, "FIX %ld %.4f %.4f %.4f %.4f %.4f %.4f", (long)t_ms,
                    (double)x, (double)y, (double)z, radio.x, radio.y, radio.z); // verdad viva del ciclo, no parametro inicial congelado
            for (int k = 0; k < nresp; k++)
              fprintf(f, " %d:%.4f", responded_idx[k],
                      (double)local_anchor_distance[responded_idx[k]]);
            fprintf(f, "\n");
          } }
        // smooth limits + kalman posicion + floor fix (TaskUWB)
        if (x < 0.0f) x = x * 0.1f; else if (x > 10.6f) x = 10.6f + (x - 10.6f) * 0.1f;
        if (y < 0.0f) y = y * 0.1f; else if (y > 6.40f) y = 6.40f + (y - 6.40f) * 0.1f;
        if (z < 0.0f) z = z * 0.1f; else if (z > 2.5f) z = 2.5f + (z - 2.5f) * 0.1f; // espejo uwb_tag.ino (tope z 2.5, r4)
        // floor fix r4: z fuera de [0,2.5] = geometria degradada -> no integrar
        // (medido test_floorfix: RMSE 0.42->0.17 m, caida visible 45->66%)
        { float z_in = (z < 0.0f || z > 2.5f) ? NS::kalman_z : z;
          NS::kalmanFilterPosition3D(x, y, z_in); }
        fixes++;
        fixes_xyz.push_back({(double)NS::kalman_x, (double)NS::kalman_y, (double)NS::kalman_z, t_ms});
        if (conv_ms < 0) {
          double ex = NS::kalman_x - truth[0], ey = NS::kalman_y - truth[1];
          if (sqrt(ex * ex + ey * ey) < 0.3) conv_ms = t_ms;
        }
        last_fix_ms = t_ms;
      }
    }
    cycle_open = false;
    if (!g_replay_rows.empty()) g_replay_idx++;
  }
};
#undef LOOP_BATCH4_AUX
#undef TRUNNER
#undef _CAT2
#undef _CAT
