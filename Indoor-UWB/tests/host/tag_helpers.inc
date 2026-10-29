// BEGIN HOST-TESTABLE
// Se derivan de las coordenadas de las anclas: un despliegue nuevo (p. ej.
// casa entera con anclas por habitacion) solo cambia anchorsPos y los
// limites le siguen. Con la sala actual (10.6 x 6.35 m) reproducen
// EXACTAMENTE los valores cableados originales:
//   x: [min ax, max ax]                     -> [0, 10.6]
//   y: [min ay, max ay + SOFT_LIMIT_MARGIN_Y] -> [0, 6.35 + 0.05 = 6.40]
//   z: [SOFT_LIMIT_Z_MIN, SOFT_LIMIT_Z_MAX] -> [0, 2.5] (las anclas no acotan el techo;
//     tope 2.5: toda z>2.5 queda >2.5 y el floor fix r4 la rechaza; con tope 3.0
//     una basura de 5 m se comprimia a 2.7 m y ENTRABA al Kalman)
// Fuera de los limites la posicion se comprime con factor SOFT_LIMIT_DAMP
// (como antes), nunca se descarta: el fix sigue siendo usable.
constexpr float SOFT_LIMIT_MARGIN_Y = 0.05f;
constexpr float SOFT_LIMIT_Z_MIN = 0.0f;
constexpr float SOFT_LIMIT_Z_MAX = 2.5f;
constexpr float SOFT_LIMIT_DAMP = 0.1f;

// Floor fix r4: una z fuera de [FLOOR_FIX_Z_MIN, FLOOR_FIX_Z_MAX] no es
// fisica en el despliegue (geometria z degradada) y NO se integra al
// Kalman: se mantiene la anterior y se marca z_clamped. Config por
// despliegue como los soft limits; defaults = banda legacy de la sala.
constexpr float FLOOR_FIX_Z_MIN = 0.0f;
constexpr float FLOOR_FIX_Z_MAX = 2.5f;
// Crecimiento de la covarianza de z por ciclo con z retenida (no medida):
// la persona puede haberse movido; sin esto sigma_z decae a ~0.13 m sobre
// un valor congelado [medido pipeline T12] y la fusion confia la z.
constexpr float FLOOR_FIX_PZ_GROW = 0.005f;

void applySoftLimits(float &x, float &y, float &z) {
  float xmin = anchorsPos[0][0], xmax = anchorsPos[0][0];
  float ymin = anchorsPos[0][1], ymax = anchorsPos[0][1];
  for (int i = 1; i < NUM_ANCHORS; i++) {
    if (anchorsPos[i][0] < xmin) xmin = anchorsPos[i][0];
    if (anchorsPos[i][0] > xmax) xmax = anchorsPos[i][0];
    if (anchorsPos[i][1] < ymin) ymin = anchorsPos[i][1];
    if (anchorsPos[i][1] > ymax) ymax = anchorsPos[i][1];
  }
  ymax += SOFT_LIMIT_MARGIN_Y;
  if (x < xmin) x = xmin + (x - xmin) * SOFT_LIMIT_DAMP;
  else if (x > xmax) x = xmax + (x - xmax) * SOFT_LIMIT_DAMP;
  if (y < ymin) y = ymin + (y - ymin) * SOFT_LIMIT_DAMP;
  else if (y > ymax) y = ymax + (y - ymax) * SOFT_LIMIT_DAMP;
  if (z < SOFT_LIMIT_Z_MIN) z = SOFT_LIMIT_Z_MIN + (z - SOFT_LIMIT_Z_MIN) * SOFT_LIMIT_DAMP;
  else if (z > SOFT_LIMIT_Z_MAX) z = SOFT_LIMIT_Z_MAX + (z - SOFT_LIMIT_Z_MAX) * SOFT_LIMIT_DAMP;
}

// Floor fix r4 (politica C, fijada por A/B del reviewer en ronda 4): una z
// fuera de [FLOOR_FIX_Z_MIN, FLOOR_FIX_Z_MAX] no es fisica en el despliegue
// (geometria z degradada) y NO se integra al Kalman: se retiene la anterior
// y se marca z_clamped. Funcion aparte para que los tests de host la usen
// VERBATIM (un espejo a mano divergio del sketch en lote 35).
float selectKalmanZInput(float z_measured, bool &z_clamped) {
  if (z_measured < FLOOR_FIX_Z_MIN || z_measured > FLOOR_FIX_Z_MAX) { z_clamped = true; return kalman_z; }
  return z_measured;
}

// Con z retenida, kalmanFilterPosition3D recibe kalman_z como "medida" y su
// paso de covarianza REDUCE p_z (p*(1-k)) como si hubieramos medido. Restaurar
// la p_z previa y crecer despacio: z retenida = prediccion, no observacion.
void floorFixRestorePz(float p_z_before) {
  kalman_p_z = p_z_before + FLOOR_FIX_PZ_GROW;
}
// END HOST-TESTABLE
// BEGIN HOST-TESTABLE
// Sanity bounds for one ranging result. The room diagonal is ~12.4 m, so
// 30 m is generous. Values outside (0.2, 30) m - including the 0.0 that a
// failed/garbage exchange produced - are radio/protocol garbage. Feeding
// them into the filters was bad enough; worse, calculateWLSQPosition gives
// d=0 the HIGHEST weight (1/(d^2+0.1) = 10) and such anchors still counted
// as 'responded', so one corrupt ranging dragged the whole fix.
static bool isPlausibleDistance(float d) {
    return d > 0.2f && d < 60.0f;  // [medido] 30 m rechazaba rangings VALIDOS en
    // campo 40x20 (esquina-ancla ~45 m). 60 m sigue rechazando basura.
}

// A frame may only advance the exchange if it is exactly the stage we are
// waiting for. With 2 tags in the air, frames from the OTHER tag's exchange
// (its polls carry the same destination anchor ID, its finals arrive while we
// wait for a report) used to be accepted as ours: stage 1 accepted any
// non-error frame with matching destination (another tag's POLL qualifies!)
// and stage 3 accepted any non-error frame at all (another tag's FINAL
// qualifies, and ds_processRTInfo then read t_roundB/t_replyB out of a
// 4-byte frame). That mixed two exchanges and fed garbage timestamps into
// the median/Kalman filters.
static bool isExpectedRangingFrame(int rx_status, int expected_stage, int expected_dest) {
    if (rx_status != 1) return false; // 0 = no frame yet, 2 = RX error
    if (DW3000.ds_isErrorFrame()) return false;
    if (DW3000.ds_getStage() != expected_stage) return false;
    if (expected_dest >= 0 && DW3000.getDestinationID() != expected_dest) return false;
    return true;
}
// DW3000 timestamps are 40-bit: they wrap every 2^40 * 15.65 ps ~= 4.8 h.
// Masking the delta to 40 bits survives the wrap; the result must still fit
// the 32-bit ints the ranging math uses (~33 ms at 15.65 ps/unit).
static bool deltaTs40(long long rx_ts, long long tx_ts, int* out) {
    long long d = (rx_ts - tx_ts) & 0xFFFFFFFFFFLL;
    if (d < 0 || d > 0x7FFFFFFFLL) return false;
    *out = (int)d;
    return true;
}
// END HOST-TESTABLE
// BEGIN HOST-TESTABLE
// Slot position inside the TDMA cycle. When SNTP has synced the wall clock,
// derive it from epoch milliseconds: two tags then share the cycle phase no
// matter when each one booted. With the old millis() basis the phase came
// from each boot instant - nothing aligns two boots, and crystal drift
// (~20-50 ppm, i.e. ~2-6 ms/hour on a 33 ms slot) walks the slots into each
// other. While unsynced it falls back to millis() (documented as NOT
// synchronized between tags). SNTP accuracy on a LAN (order of ms) is far
// below the 33 ms slot width, so sync jitter cannot flip a slot.
static unsigned long tdmaTimeInCycle(unsigned long fallback_millis) {
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    if (tv.tv_sec > 1700000000L) { // same "synced" criterion as utc_s
        uint64_t epoch_ms = (uint64_t)tv.tv_sec * 1000ULL + (uint64_t)(tv.tv_usec / 1000);
        return (unsigned long)(epoch_ms % TDMA_CYCLE_MS);
    }
    return fallback_millis % TDMA_CYCLE_MS;
}

static bool tdmaIsMySlot(unsigned long time_in_cycle, int tag_id) {
    unsigned long slot_start = (unsigned long)(tag_id - 1) * TDMA_SLOT_DURATION_MS;
    return time_in_cycle >= slot_start && time_in_cycle < slot_start + TDMA_SLOT_DURATION_MS;
}
// END HOST-TESTABLE
// BEGIN HOST-TESTABLE
// NLOS heuristic: when the first path is much weaker than the total received
// power, the direct ray was attenuated (person/wall in between) and the
// ranging tends to read LONG. Margin is a Decawave-style rule of thumb to be
// calibrated against measured data; the factor only DOWNWEIGHTS the anchor
// in the solver, it never discards it (geometry still beats no geometry).
#define NLOS_MARGIN_DB 6.0f
#define NLOS_WEIGHT_FACTOR 0.25f
static bool isLikelyNLOS(float total_dbm, float first_path_dbm) {
    return (total_dbm - first_path_dbm) > NLOS_MARGIN_DB;
}
static float rangingQuality(float total_dbm, float first_path_dbm) {
    return isLikelyNLOS(total_dbm, first_path_dbm) ? NLOS_WEIGHT_FACTOR : 1.0f;
}
// END HOST-TESTABLE
// BEGIN HOST-TESTABLE
// Enter low power after 5 min without ANY anchor answering (e.g. anchors off
// or all out of range), probe at ~1 Hz while in it, and leave as soon as one
// anchor responds. The old code could never enter (it counted "having a TDMA
// slot" as activity, and the slot always exists) and could never leave (it
// stopped ranging altogether in low power, so no anchor could ever answer).
static bool lowPowerShouldEnter(unsigned long ms_since_any_response) {
    return ms_since_any_response >= 300000UL;
}
static bool lowPowerShouldExit(bool any_anchor_responded) {
    return any_anchor_responded;
}
// END HOST-TESTABLE
