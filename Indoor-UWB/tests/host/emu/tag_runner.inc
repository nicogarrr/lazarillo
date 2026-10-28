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

#define _CAT2(a,b) a##b
#define _CAT(a,b) _CAT2(a,b)
#define TRUNNER _CAT(TagRunner_, SUF)

#ifndef ID_PONG_ARR_DEFINED
#define ID_PONG_ARR_DEFINED
static const int ID_PONG_ARR[6] = {1, 2, 3, 4, 5, 6}; // ID_PONG del sketch
#endif

struct TRUNNER {
  net::EmuRadio radio;
  double t_ms = 0;            // millis locales del tag (desde su boot)
  int tag_id = 1;
  double slot_offset_ms = 0;  // fase TDMA (SNTP alineado: 0 en ambos tags)
  long cycle_ms = -1, slot_ms = -1; // -1 = constantes del sketch (TDMA_NUM_TAGS=2)
  bool lowPowerMode = false;
  int consecutive_timeouts = 0;
  float local_anchor_distance[NUM_ANCHORS] = {0};
  float local_pot_sig[NUM_ANCHORS] = {0};
  float local_quality[NUM_ANCHORS] = {0};
  bool local_responded[NUM_ANCHORS] = {false};
  unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};
  bool anchor_is_active[NUM_ANCHORS];
  int anchor_fail_count[NUM_ANCHORS] = {0};
  // metricas
  int cycles = 0, fixes = 0, timeouts = 0, skipped_slots = 0;
  double conv_ms = -1;        // arranque en frio: ms hasta |err|<0.3
  std::vector<std::array<double,4>> fixes_xyz; // x,y,z,t
  double last_fix_ms = -1e9;
  long last_slot_idx = -1; // un barrido por slot (updateInterval del sketch)

  void reset() { // arranque en frio = boot del sketch
    for (int i = 0; i < NUM_ANCHORS; i++) {
      anchor_is_active[i] = true; anchor_fail_count[i] = 0; anchor_inactive_ts[i] = 0;
      NS::median_init[i] = false;
      for (int j = 0; j < NS::MEDIAN_WINDOW_SIZE; j++) NS::median_buffer[i][j] = 0;
      NS::kalman_dist[i][0] = 0; NS::kalman_dist[i][1] = 0;
    }
    NS::kalman_x = 0; NS::kalman_y = 0; NS::kalman_z = 0;
    NS::kalman_p_x = 1; NS::kalman_p_y = 1; NS::kalman_p_z = 1;
    local_quality_fills();
    cycles = fixes = timeouts = 0; conv_ms = -1; fixes_xyz.clear();
  }
  void local_quality_fills() {
    for (int i = 0; i < NUM_ANCHORS; i++) { local_anchor_distance[i] = 0; local_pot_sig[i] = -120; local_quality[i] = 1.0f; local_responded[i] = false; }
  }

  // --- citadas del sketch (funciones puras, no extraidas) ---
  static bool isPlausibleDistance(float d) { return d > 0.2f && d < 30.0f; } // uwb_tag.ino
  bool tdma_my_slot() { // uwb_tag.ino tdmaIsMySlot sobre epoch compartido
    unsigned long cyc = cycle_ms > 0 ? (unsigned long)cycle_ms : NS::TDMA_CYCLE_MS;
    unsigned long slot = slot_ms > 0 ? (unsigned long)slot_ms : NS::TDMA_SLOT_DURATION_MS;
    unsigned long epoch = (unsigned long)(t_ms + slot_offset_ms);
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
  // world_step avanza el canal y los anclas.
  template <typename WORLD>
  double exchange(WORLD& world, int anchor_idx) {
    const unsigned long RESPONSE_TIMEOUT = 3; // sketch
    radio.setDestinationID(ID_PONG_ARR[anchor_idx]); // {1..6} como el sketch
    // case 0
    radio.ds_sendFrame(1);
    unsigned long long tx = radio.readTXTimestamp();
    double t0 = world.now_ms();
    bool got = false;
    while (world.now_ms() - t0 < RESPONSE_TIMEOUT) {
      world.step(0.1); t_ms += 0.1;
      if (radio.receivedFrameSucc()) {
        radio.clearSystemStatus();
        if (radio.ds_getStage() == 2 && radio.getDestinationID() == ID_PONG_ARR[anchor_idx]
            && !radio.ds_isErrorFrame()) { got = true; break; }
      }
    }
    if (!got) return -1.0;
    // case 2
    unsigned long long rx = radio.readRXTimestamp();
    radio.ds_sendFrame(3);
    long long t_roundA = (long long)(rx - tx);
    tx = radio.readTXTimestamp();
    long long t_replyA = (long long)(tx - rx);
    // case 3
    t0 = world.now_ms(); got = false;
    while (world.now_ms() - t0 < RESPONSE_TIMEOUT) {
      world.step(0.1); t_ms += 0.1;
      if (radio.receivedFrameSucc()) {
        radio.clearSystemStatus();
        if (radio.ds_getStage() == 4 && !radio.ds_isErrorFrame()) { got = true; break; }
      }
    }
    if (!got) return -1.0;
    // case 4
    int clock_offset = radio.getRawClockOffset();
    double ranging_time = radio.ds_processRTInfo(t_roundA, t_replyA,
        radio.read(0x12, 0x04), radio.read(0x12, 0x08), clock_offset);
    float d = radio.convertToCM(ranging_time) / 100.0f;
    local_pot_sig[anchor_idx] = radio.getSignalStrength();
    return d;
  }

  // Un ciclo de ranging completo (todos los anclas) + fix. Refleja TaskUWB.
  template <typename WORLD>
  void run_cycle(WORLD& world, double truth[3]) {
    { // un barrido por slot TDMA (guarda updateInterval del sketch)
      long cyc = cycle_ms > 0 ? cycle_ms : (long)NS::TDMA_CYCLE_MS;
      long slot_idx = (long)((t_ms + slot_offset_ms) / cyc);
      if (slot_idx == last_slot_idx) { world.step(1.0); t_ms += 1.0; return; }
      if (!tdma_my_slot()) { world.step(1.0); t_ms += 1.0; skipped_slots++; return; }
      last_slot_idx = slot_idx;
    }
    cycles++;
    for (int k = 0; k < NUM_ANCHORS; k++) local_responded[k] = false;
    for (int ii = 0; ii < NUM_ANCHORS; ii++) {
      if (!anchor_is_active[ii]) {
        if ((unsigned long)t_ms - anchor_inactive_ts[ii] < 2000) { // RETRY_INTERVAL
          local_anchor_distance[ii] = 0; local_pot_sig[ii] = -120.0f; continue;
        }
      }
      if (!tdma_my_slot()) break; // fin de slot: el sketch abandona el barrido
      double d = exchange(world, ii);
      if (d < 0) { // timeout
        timeouts++;
        anchor_fail_count[ii]++;
        consecutive_timeouts++;
        if (anchor_fail_count[ii] >= 3) { // MAX_FAILURES
          anchor_is_active[ii] = false; anchor_inactive_ts[ii] = (unsigned long)t_ms;
          anchor_fail_count[ii] = 0;
        }
        local_anchor_distance[ii] = 0; local_pot_sig[ii] = -120.0f;
        continue;
      }
      consecutive_timeouts = 0;
      if (isPlausibleDistance((float)d)) {
        local_responded[ii] = true;
        anchor_is_active[ii] = true; anchor_fail_count[ii] = 0;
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
        if (anchor_fail_count[ii] >= 3) { anchor_is_active[ii] = false; anchor_inactive_ts[ii] = (unsigned long)t_ms; anchor_fail_count[ii] = 0; }
      }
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
      if (ok) {
        // smooth limits + kalman posicion + floor fix (TaskUWB)
        if (x < 0.0f) x = x * 0.1f; else if (x > 10.6f) x = 10.6f + (x - 10.6f) * 0.1f;
        if (y < 0.0f) y = y * 0.1f; else if (y > 6.40f) y = 6.40f + (y - 6.40f) * 0.1f;
        if (z < 0.0f) z = z * 0.1f; else if (z > 3.0f) z = 3.0f + (z - 3.0f) * 0.1f;
        NS::kalmanFilterPosition3D(x, y, z);
        if (NS::kalman_z < 0.0 || NS::kalman_z > 2.5) NS::kalman_z = 1.0;
        fixes++;
        fixes_xyz.push_back({(double)NS::kalman_x, (double)NS::kalman_y, (double)NS::kalman_z, t_ms});
        if (conv_ms < 0) {
          double ex = NS::kalman_x - truth[0], ey = NS::kalman_y - truth[1];
          if (sqrt(ex * ex + ey * ey) < 0.3) conv_ms = t_ms;
        }
        last_fix_ms = t_ms;
      }
    }
  }
};
#undef TRUNNER
#undef _CAT2
#undef _CAT
