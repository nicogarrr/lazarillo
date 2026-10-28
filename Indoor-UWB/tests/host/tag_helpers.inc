// BEGIN HOST-TESTABLE
// Sanity bounds for one ranging result. The room diagonal is ~12.4 m, so
// 30 m is generous. Values outside (0.2, 30) m - including the 0.0 that a
// failed/garbage exchange produced - are radio/protocol garbage. Feeding
// them into the filters was bad enough; worse, calculateWLSQPosition gives
// d=0 the HIGHEST weight (1/(d^2+0.1) = 10) and such anchors still counted
// as 'responded', so one corrupt ranging dragged the whole fix.
static bool isPlausibleDistance(float d) {
    return d > 0.2f && d < 30.0f;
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
