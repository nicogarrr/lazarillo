#include <SPI.h>
#include "DW3000.h"

// ===== CONFIGURATION OF ANCHOR =====
static int ID_PONG = 5; // Unique ID of the anchor (Cambiar esta linea en las 6 anclas)

// ===== COMMUNICATION VARIABLES =====
static int rx_status;

// DW3000 timestamps are 40-bit: they wrap every 2^40 * 15.65 ps ~= 4.8 h.
// A plain rx-tx across the wrap yields a huge negative delta; masking to 40
// bits yields the true small delta. The result must still fit the 32-bit
// wire format of ds_sendRTInfo (~33 ms); beyond that the exchange is broken.
static bool deltaTs40(long long rx_ts, long long tx_ts, int* out) {
  long long d = (rx_ts - tx_ts) & 0xFFFFFFFFFFLL;
  if (d < 0 || d > 0x7FFFFFFFLL) return false;
  *out = (int)d;
  return true;
}

// States of the double-sided ranging protocol
static int curr_stage = 0;
static unsigned long stage_entered_ms = 0; // when the current stage began (for STAGE_TIMEOUT_MS)
static int t_roundB = 0;
static int t_replyB = 0;
static long long rx = 0;
static long long tx = 0;

// ===== ACTIVITY / RECOVERY MANAGEMENT =====
unsigned long lastSuccessfulActivityTime = 0;
unsigned long lastDebugOutput = 0;
const unsigned long ANCHOR_RECOVER_TIMEOUT_MS = 30000; // re-arm the receiver after 30 s of silence
const unsigned long DEBUG_INTERVAL_MS = 10000; // Debug every 10 seconds
// Longest the anchor stays in stages 1-3 waiting for the next frame of an
// exchange. The tag abandons an exchange 3 ms after its last frame, so 25 ms
// of silence means the rest of the exchange is never coming: go back to
// listening instead of waiting for the 30 s MCU restart.
const unsigned long STAGE_TIMEOUT_MS = 25;

// Deaf-chip watchdog (issue #16 scenario): repeated 30 s silences with a LIVE
// SPI mean the chip stopped hearing (lockup), not that the tag is quiet.
// Re-arming the receiver alone does not clear that state; after
// SILENCE_REARM_LIMIT consecutive silences, re-init the radio (softReset +
// full config). If the bounded init still reports no IDLE, the MCU reboot is
// the last resort - same policy as setup's init failure. A completed exchange
// resets the ladder.
const int SILENCE_REARM_LIMIT = 3;
static int consecutive_silences = 0;

// ===== PERFORMANCE STATISTICS =====
struct AnchorStats {
  unsigned long total_requests = 0;
  unsigned long successful_responses = 0;
  unsigned long error_frames = 0;
  unsigned long timeouts = 0;
  unsigned long uptime_start = 0;
} stats;

// ===== OPTIMIZED CONFIGURATIONS =====
const unsigned long RESPONSE_DELAY_US = 50; // Minimum delay between responses

// ===== MAINTENANCE MODE: anchor-to-anchor ranging (autocalibration) =====
// A technician starts a session over Serial with "MAINT" (or "MAINT <rounds>",
// "MAINTSTOP" aborts). During a session every anchor takes initiator turns by
// ID: slot s of a round belongs to anchor s+1, which ranges all the other IDs
// with the same double-sided exchange the tag uses and prints one JSON line
// per attempt. The autocal pipeline (Indoor-UWB/tests/sim/house_setup.py)
// ingests that dump. Sessions are NOT clock-synchronized between anchors
// (each starts when its own command arrives): overlapping turns collide and
// fail, and later rounds fill the gaps, so run enough rounds that every pair
// lands at least once. Tags are not expected during a session; normal
// responder duty continues whenever this anchor is not mid-exchange.
#define MAINT_NUM_IDS 6                          // valid anchor IDs: 1..6
const unsigned long MAINT_SLOT_MS = 250;         // one initiator turn per slot
const unsigned long MAINT_STAGE_TIMEOUT_MS = 8;  // the tag gives up after 3 ms; 8 ms is generous
const int MAINT_DEFAULT_ROUNDS = 10;
const int MAINT_MAX_ROUNDS = 100;

struct MaintRange { bool ok; float d_m; float rssi; float fp; };
static bool maint_active = false;
static int maint_rounds = 0;
static unsigned long maint_start_ms = 0;
static int maint_target = 0;             // target of the in-flight exchange (1..MAINT_NUM_IDS, != ID_PONG)
static int maint_stage = 0;              // 0 idle, 1 wait response, 2 send final, 3 wait report
static unsigned long maint_stage_ms = 0; // when the current initiator stage began
static int maint_last_round = -1;        // round whose turn already started (one turn per round)
static int maint_ok = 0;
static int maint_fail = 0;
static int maint_abort = 0;                    // turnos abortados (slot overrun / respondedor ocupado)
static bool maint_in_my_slot = false;          // flanco de entrada a mi turno
static unsigned long maint_slot_start_ms = 0;  // inicio de mi turno (para el jitter)
static long long maint_rx = 0;
static long long maint_tx = 0;
static int maint_t_roundA = 0;
static int maint_t_replyA = 0;
static MaintRange maint_last[MAINT_NUM_IDS + 1]; // last attempt per target ID (for tests/diagnostics)
static char maint_cmd[17];
static int maint_cmd_len = 0;

void setup() {
  Serial.begin(115200); // Standard speed for stability
  
  // Initialize statistics
  stats.uptime_start = millis();
  
  initializeDW3000();
  
  Serial.printf("> ANCHOR %d - Double-sided PONG v2.1 <\n", ID_PONG);
  Serial.println("[INFO] Setup completed. Ready for ranging.");
  
  lastSuccessfulActivityTime = millis();
  lastDebugOutput = millis();
}

void initializeDW3000() {
  DW3000.begin();
  // Match the tag's SPI speed (it sets 8 MHz). The anchor polls the status
  // register in a tight loop; at the ~1 MHz default each poll costs ~50 us
  // vs ~7 us, and that latency lands directly in t_replyB jitter.
  SPI.setFrequency(8000000);
  DW3000.hardReset();
  delay(10); // Reduced for faster startup (was 100ms)

  // Verification with retries
  int retries = 0;
  while (!DW3000.checkForIDLE() && retries < 5) {
    Serial.printf("[WARNING] IDLE check failed, retry %d/5\n", ++retries);
    delay(10); // Reduced retry delay
  }

  if (retries >= 5) {
    // Dead radio: the old code restarted instantly, looping the boot every
    // <1 s forever. Back off so the serial log stays readable and the
    // power supply is not hammered; the reboot itself is unchanged.
    Serial.println("[ERROR] DW3000 initialization failed! Restarting in 10 s...");
    delay(10000);
    ESP.restart();
  }
  
  DW3000.softReset();
  delay(10); // Reduced (was 100ms)

  if (!DW3000.checkForIDLE()) {
    Serial.println("[ERROR] DW3000 soft reset failed! Restarting in 10 s...");
    delay(10000);
    ESP.restart();
  }

  // Explicit radio config: the tag FORCES channel 5 + preamble code 9, the
  // anchor used to rely on the library defaults (which today coincide).
  // If the library default ever changes, anchors and tag go radio-deaf with
  // no error anywhere. Cheap to say it out loud.
  DW3000.setChannel(CHANNEL_5);
  DW3000.setPreambleCode(9);

  // Antenna delay: see the note in uwb_tag.ino setup(). Do NOT set values
  // here without a calibration run - and keep TX/RX policy identical across
  // all 6 anchors and the tags.

  if (!DW3000.init()) {
    // Bounded init reported no IDLE: same recovery policy as the other radio
    // faults in this function (back off, then reboot).
    Serial.println("[ERROR] DW3000 init: IDLE nunca alcanzado. Restarting in 10 s...");
    delay(10000);
    ESP.restart();
  }
  DW3000.setupGPIO();
  DW3000.configureAsTX();
  DW3000.clearSystemStatus();
  DW3000.standardRX();
  
  Serial.println("[INFO] DW3000 initialized correctly");
}

void loop() {
  // Improved activity management and auto-restart
  manageActivity();

  // Maintenance session control over Serial ("MAINT", "MAINTSTOP")
  pollSerialCommands();

  // Improved periodic debug
  if (millis() - lastDebugOutput > DEBUG_INTERVAL_MS) {
    printPerformanceStats();
    lastDebugOutput = millis();
  }

  // Maintenance initiator: runs the anchor's own turn when its slot comes.
  // While an initiator exchange is in flight (maint_stage != 0) the responder
  // machine below must NOT touch the radio: it would consume the frames our
  // exchange is waiting for.
  if (maint_active) maintStep();
  if (maint_stage != 0) return;

  // Main state machine
  switch (curr_stage) {
    case 0:
      handleStage0_AwaitRanging();
      break;
      
    case 1:
      handleStage1_SendResponse();
      break;
      
    case 2:
      handleStage2_AwaitSecondResponse();
      break;
      
    case 3:
      handleStage3_SendInfo();
      break;
      
    case 4:
      handleStage4_Cleanup();
      break;
      
    default:
      handleUnknownStage();
      break;
  }
}

void setStage(int stage) {
  curr_stage = stage;
  stage_entered_ms = millis();
}

void manageActivity() {
  // Durante una transaccion A2A de iniciador la radio es del intercambio de
  // mantenimiento (propiedad exclusiva): manageActivity NO la resetea ni
  // rearma; el intercambio tiene su propio timeout por etapa y se abandona
  // solo desde reposo o con su reset explicito.
  if (maint_stage != 0) return;

  unsigned long currentTime = millis();

  // A frame got lost mid-exchange: go back to listening, no reboot needed.
  if (curr_stage != 0 && currentTime - stage_entered_ms > STAGE_TIMEOUT_MS) {
    Serial.printf("[RECOVER] Exchange stuck in stage %d for %lu ms, back to listening\n",
                  curr_stage, currentTime - stage_entered_ms);
    stats.timeouts++;
    resetToStage0();
  }

  // Long silence: re-arm the receiver. Only restart the MCU when the radio
  // itself does not answer on SPI (a silent tag is normal, not a fault).
  if (currentTime - lastSuccessfulActivityTime > ANCHOR_RECOVER_TIMEOUT_MS) {
    if (!DW3000.checkSPI()) {
      Serial.println("[ERROR] DW3000 does not answer on SPI. Restarting MCU...");
      printPerformanceStats();
      delay(100);
      ESP.restart();
    }
    printPerformanceStats();
    lastSuccessfulActivityTime = millis();
    consecutive_silences++;
    if (consecutive_silences >= SILENCE_REARM_LIMIT) {
      consecutive_silences = 0;
      reInitRadio();
    } else {
      Serial.println("[RECOVER] 30 s without a completed ranging, re-arming receiver");
      resetToStage0();
    }
  }
}

// Radio re-init for the deaf-chip watchdog: same config sequence as setup
// (channel 5 + preamble 9 forced), wrapped in softReset. Kept separate from
// setup so the setup path stays bit-identical.
void reInitRadio() {
  Serial.println("[RECOVER] Deaf radio after repeated silences: softReset + re-init");
  DW3000.softReset();
  DW3000.setChannel(CHANNEL_5);
  DW3000.setPreambleCode(9);
  if (!DW3000.init()) {
    Serial.println("[ERROR] Re-init: IDLE never reached. Restarting MCU...");
    printPerformanceStats();
    delay(100);
    ESP.restart();
  }
  DW3000.setupGPIO();
  DW3000.configureAsTX();
  DW3000.clearSystemStatus();
  DW3000.standardRX();
}

void handleStage0_AwaitRanging() {
  t_roundB = 0;
  t_replyB = 0;
  
  if ((rx_status = DW3000.receivedFrameSucc())) {
    DW3000.clearSystemStatus();

    if (rx_status == 1) {
      if (DW3000.ds_isErrorFrame()) {
        Serial.println("[WARNING] Error frame detected, returning to stage 0");
        stats.error_frames++;
        resetToStage0();
        return;
      }

      if (DW3000.getDestinationID() != ID_PONG) {
        // Not for this anchor: ignore it completely (do not count it either).
        DW3000.standardRX();
        return;
      }
      stats.total_requests++; // only frames addressed to THIS anchor
      
      if (DW3000.ds_getStage() != 1) {
        // Wrong stage for us: just go back to listening. We used to emit an
        // error frame here, but that is extra airtime in someone else's TDMA
        // slot, and the tag resolves a broken exchange with its own 3 ms
        // timeout (it now ignores error frames anyway).
        Serial.printf("[WARNING] Incorrect stage received: %d\n", DW3000.ds_getStage());
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      // Everything is correct, advance to stage 1
      setStage(1);
      
    } else {
      Serial.println("[ERROR] Error in stage 0");
      stats.timeouts++;
      DW3000.clearSystemStatus();
      resetToStage0();
    }
  }
}

void handleStage1_SendResponse() {
  DW3000.setDestinationID(ID_PONG);
  if (!DW3000.ds_sendFrame(2)) {
    // TX never completed: without this check the anchor used to read stale
    // timestamps and wait in stage 2 for a frame nobody would send.
    Serial.println("[ERROR] Response TX failed, back to listening");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  rx = DW3000.readRXTimestamp();
  tx = DW3000.readTXTimestamp();
  if (!deltaTs40(tx, rx, &t_replyB)) {
    // 40-bit wrap or absurd delay: abort instead of sending garbage timings.
    Serial.println("[WARNING] t_replyB out of range, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  setStage(2);
}

void handleStage2_AwaitSecondResponse() {
  if ((rx_status = DW3000.receivedFrameSucc())) {
    DW3000.clearSystemStatus();
    
    if (rx_status == 1) {
      if (DW3000.ds_isErrorFrame()) {
        Serial.println("[WARNING] Error frame in stage 2");
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      if (DW3000.getDestinationID() != ID_PONG) {
        Serial.println("[DEBUG] Destination different in stage 2, cleaning");
        setStage(4); // Clean and return to stage 0
        return;
      }
      
      if (DW3000.ds_getStage() != 3) {
        Serial.printf("[WARNING] Incorrect stage in stage 2: %d\n", DW3000.ds_getStage());
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      setStage(3);
      
    } else {
      Serial.println("[ERROR] Error in stage 2");
      stats.timeouts++;
      resetToStage0();
    }
  }
}

void handleStage3_SendInfo() {
  rx = DW3000.readRXTimestamp();
  if (!deltaTs40(rx, tx, &t_roundB)) {
    Serial.println("[WARNING] t_roundB out of range, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  // Send timing information. Check the TX like stage 1 does: a failed final
  // TX used to count as a successful response (inflated stats) and refreshed
  // the activity clock, delaying the silence recovery by one exchange.
  if (!DW3000.ds_sendRTInfo(t_roundB, t_replyB)) {
    Serial.println("[ERROR] RTInfo TX failed, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }
  
  // Transaction completed successfully
  stats.successful_responses++;
  lastSuccessfulActivityTime = millis();
  consecutive_silences = 0; // a working exchange resets the watchdog ladder
  
  resetToStage0();
}

void handleStage4_Cleanup() {
  // Quick cleanup and return to stage 0
  resetToStage0();
}

void handleUnknownStage() {
  Serial.printf("[ERROR] Unknown stage (%d), restarting\n", curr_stage);
  resetToStage0();
}

void resetToStage0() {
  setStage(0);
  DW3000.standardRX();
  
  // Small delay to stabilize
  delayMicroseconds(RESPONSE_DELAY_US);
}

void printPerformanceStats() {
  unsigned long uptime = millis() - stats.uptime_start;
  float success_rate = stats.total_requests > 0 ?
    (float)stats.successful_responses / stats.total_requests * 100.0 : 0.0;

  Serial.printf("\n=== ANCHOR %d STATISTICS ===\n", ID_PONG);
  Serial.printf("Success rate: %.1f%% (%lu/%lu)\n", success_rate,
                stats.successful_responses, stats.total_requests);
  Serial.printf("Frames with error: %lu\n", stats.error_frames);
  Serial.printf("Timeouts: %lu\n", stats.timeouts);
  Serial.printf("Uptime: %lu s\n", uptime / 1000);
  Serial.printf("Last activity: %lu ms ago\n", millis() - lastSuccessfulActivityTime);
  Serial.println("================================\n");
}

// ===== MAINTENANCE MODE IMPLEMENTATION =====
// Session scheduling and the initiator state machine. The responder side of
// the A2A exchange needs NOTHING new: a poll from another anchor is the same
// stage-1 frame the tag sends, so the existing state machine answers it.

int maintCurrentRound() {
  return (int)((millis() - maint_start_ms) / (MAINT_SLOT_MS * MAINT_NUM_IDS));
}

// Recuperacion de colision definida, SIN epoca compartida: las anclas
// arrancan en instantes arbitrarios, asi que sus rejillas de turnos de 250
// ms tienen una fase fija entre si; con el turno a offset fijo dentro del
// slot, dos anclas cuyos turnos se solapan colisionarian TODAS las rondas
// (misma fase -> mismo solape). El turno empieza con un jitter que cambia
// en CADA ronda de forma determinista: la diferencia de fase entre los
// turnos de dos anclas ya no es constante y un par que colisiona en una
// ronda no colisiona en la siguiente; las demas rondas rellenan los huecos.
// 8 valores x 25 ms = 0..175 ms; peor turno = 175 + 5 blancos x 8 ms = 215
// ms < 250 ms de slot.
//
// Las secuencias por ancla NO son rotaciones entre si: una forma lineal
// (id*K1 + round*K2) mod 8 hace que 37 == 13 (mod 8), asi la ancla 1 en la
// ronda r y la 2 en la ronda r-1 tenian el MISMO offset en las 8 rondas y
// colisionaban para siempre (contraejemplo de auditoria). Aqui cada
// (id, round) pasa por una mezcla multiplicativa de 32 bits (Fibonacci
// hashing) con xorshift: la diferencia de turnos de cualquier par de
// anclas 1..6 es no constante en la ronda para CUALQUIER desfase de ronda
// 0..63 (propiedad verificada exhaustivamente en test_anchor.cpp, M11, y
// por la simulacion de fases independientes M11b).
#define MAINT_JITTER_STEPS 8
int maintJitterMs(int id, int round) {
  uint32_t x = (uint32_t)id * 0x9E3779B1u + (uint32_t)round * 0x9E3779B9u;
  x ^= x >> 16;
  x *= 0x85EBCA6Bu;
  x ^= x >> 13;
  return (int)(x % (uint32_t)MAINT_JITTER_STEPS) * 25;
}

bool maintIsMySlot() {
  unsigned long slot = (millis() - maint_start_ms) / MAINT_SLOT_MS;
  return (int)(slot % MAINT_NUM_IDS) == (ID_PONG - 1);
}

void maintSetStage(int stage) {
  maint_stage = stage;
  maint_stage_ms = millis();
}

// Advance to the next target that is not this anchor. Returns false when the
// turn is over (all targets attempted): maint_target stays 0 ("turn done")
// until the next round re-arms it, and the receiver goes back to listening.
bool maintAdvanceTarget() {
  do {
    maint_target++;
  } while (maint_target == ID_PONG && maint_target <= MAINT_NUM_IDS);
  if (maint_target > MAINT_NUM_IDS) {
    maint_target = 0;
    maintSetStage(0);
    DW3000.standardRX();
    return false;
  }
  return true;
}

void maintRecordAbort(const char* reason) {
  // Fin de turno sin completar: contabilizado (el ensayo no es ciego a las
  // colisiones) y volcado; el turno se da por cerrado y la radio escucha.
  maint_abort++;
  Serial.printf("{\"type\":\"a2a_session\",\"event\":\"turn_abort\",\"anchor\":%d,\"reason\":\"%s\",\"round\":%d}\n",
                ID_PONG, reason, maintCurrentRound());
  maint_target = 0;
  maintSetStage(0);
  DW3000.clearSystemStatus();
  DW3000.standardRX();
}

void maintRecordFail(const char* reason) {
  maint_fail++;
  maint_last[maint_target].ok = false;
  Serial.printf("{\"type\":\"a2a_fail\",\"from\":%d,\"to\":%d,\"reason\":\"%s\",\"round\":%d}\n",
                ID_PONG, maint_target, reason, maintCurrentRound());
  DW3000.clearSystemStatus();
  DW3000.standardRX();
  maintSetStage(0);
  maintAdvanceTarget();
}

void maintRecordOk(float d_m, float rssi, float fp) {
  maint_ok++;
  maint_last[maint_target].ok = true;
  maint_last[maint_target].d_m = d_m;
  maint_last[maint_target].rssi = rssi;
  maint_last[maint_target].fp = fp;
  Serial.printf("{\"type\":\"a2a_range\",\"from\":%d,\"to\":%d,\"d_m\":%.3f,\"rssi_dbm\":%.1f,\"fp_dbm\":%.1f,\"round\":%d}\n",
                ID_PONG, maint_target, d_m, rssi, fp, maintCurrentRound());
  // A completed exchange is activity: same effect on the watchdogs as a
  // completed tag exchange.
  lastSuccessfulActivityTime = millis();
  consecutive_silences = 0;
  DW3000.standardRX();
  maintSetStage(0);
  maintAdvanceTarget();
}

void maintStep() {
  int round = maintCurrentRound();
  if (round >= maint_rounds) {
    // Session over: summary line and back to pure responder duty.
    maint_active = false;
    maintSetStage(0);
    Serial.printf("{\"type\":\"a2a_session\",\"event\":\"done\",\"rounds\":%d,\"ok\":%d,\"fail\":%d,\"abort\":%d}\n",
                  maint_rounds, maint_ok, maint_fail, maint_abort);
    // La radio se cede intacta: si el RESPONDEDOR tiene una transaccion en
    // vuelo (curr_stage != 0), el cierre de sesion NO la toca; su propio
    // timeout de etapa lo recupera. Solo rearmamos desde reposo.
    if (curr_stage == 0) resetToStage0();
    return;
  }
  bool my_slot = maintIsMySlot();
  if (my_slot) {
    // Inicio del turno calculado de la REJILLA (no del primer maintStep que
    // lo detecta): el jitter cuenta desde la frontera teorica del slot.
    unsigned long slot_idx = (millis() - maint_start_ms) / MAINT_SLOT_MS;
    maint_slot_start_ms = maint_start_ms + slot_idx * MAINT_SLOT_MS;
    maint_in_my_slot = true;
  }
  if (!my_slot) {
    if (maint_in_my_slot) {
      maint_in_my_slot = false;
      // El turno no se completo dentro del slot: aborto CONTABILIZADO (mid-
      // exchange o turno que nunca pudo empezar por respondedor ocupado).
      if (maint_target != 0 || maint_stage != 0) maintRecordAbort("slot_overrun");
    }
    if (maint_stage != 0) {
      // The slot ended mid-exchange: drop it (the other endpoint recovers
      // with its own stage timeout) and go back to listening.
      maintSetStage(0);
      DW3000.standardRX();
    }
    return;
  }
  if (round != maint_last_round) {
    maint_last_round = round;
    maint_target = 0;
    maintSetStage(0);
    maintAdvanceTarget();
  }
  if (maint_target == 0) return; // turn done, waiting for the next round's slot
  if (maint_stage == 0) {
    // Propiedad exclusiva del radio: el iniciador solo la toma desde el
    // reposo. Con un intercambio de respondedor en vuelo (curr_stage != 0)
    // la radio es de ese intercambio hasta que termine o lo expire su
    // timeout; nuestro turno lo reintenta en la siguiente pasada del loop y,
    // si el slot se acaba antes, cuenta como aborto (arriba).
    if (curr_stage != 0) return;
    // Jitter de inicio de turno (recuperacion de colision, ver maintJitterMs):
    // mientras tanto la radio sigue escuchando como respondedora.
    if (millis() - maint_slot_start_ms < (unsigned long)maintJitterMs(ID_PONG, round)) return;
  }
  if (maint_stage != 0 && millis() - maint_stage_ms > MAINT_STAGE_TIMEOUT_MS) {
    maintRecordFail("timeout");
    return;
  }

  switch (maint_stage) {
    case 0: {
      // Send the poll (stage 1) to the current target, exactly like the tag.
      if (maint_target == 0) break; // turn done (slot not over yet)
      DW3000.setDestinationID(maint_target);
      if (!DW3000.ds_sendFrame(1)) {
        maintRecordFail("tx");
        return;
      }
      maint_tx = DW3000.readTXTimestamp();
      maintSetStage(1);
      break;
    }
    case 1: {
      // Wait for the response (stage 2). Protocol quirk, same as the tag's:
      // the responder sets the destination byte to its OWN ID, so the frame
      // we want arrives with destination == maint_target.
      if ((rx_status = DW3000.receivedFrameSucc())) {
        DW3000.clearSystemStatus();
        if (rx_status == 1 && !DW3000.ds_isErrorFrame()
            && DW3000.ds_getStage() == 2 && DW3000.getDestinationID() == maint_target) {
          maintSetStage(2);
        }
        // Anything else (foreign traffic, an error frame, a late frame from
        // another exchange) is ignored: the stage timeout fails the attempt.
      }
      break;
    }
    case 2: {
      maint_rx = DW3000.readRXTimestamp();
      if (!DW3000.ds_sendFrame(3)) {
        maintRecordFail("tx");
        return;
      }
      long long tx_prev = maint_tx;
      maint_tx = DW3000.readTXTimestamp();
      if (!deltaTs40(maint_rx, tx_prev, &maint_t_roundA)
          || !deltaTs40(maint_tx, maint_rx, &maint_t_replyA)) {
        // 40-bit wrap or absurd delay: drop the attempt instead of feeding
        // the ranging math garbage (same policy as the tag).
        maintRecordFail("wrap");
        return;
      }
      maintSetStage(3);
      break;
    }
    case 3: {
      // Wait for the timing report. The report's destination byte is 0 by
      // library design; its sender byte carries the responder's own ID, so
      // getSenderID() == maint_target rejects another anchor's report.
      if ((rx_status = DW3000.receivedFrameSucc())) {
        DW3000.clearSystemStatus();
        if (rx_status == 1 && !DW3000.ds_isErrorFrame()
            && DW3000.ds_getStage() == 4 && DW3000.getSenderID() == maint_target) {
          int clock_offset = DW3000.getRawClockOffset();
          int ranging_time = DW3000.ds_processRTInfo(maint_t_roundA, maint_t_replyA,
                                                     DW3000.read(0x12, 0x04),
                                                     DW3000.read(0x12, 0x08),
                                                     clock_offset);
          float d_m = DW3000.convertToCM(ranging_time) / 100.0f;
          if (!(d_m > 0.05f && d_m < 100.0f)) {
            maintRecordFail("implausible");
            return;
          }
          maintRecordOk(d_m, DW3000.getSignalStrength(), DW3000.getFirstPathSignalStrength());
        }
      }
      break;
    }
    default:
      maintSetStage(0);
      break;
  }
}

void maintStartSession(int rounds) {
  if (rounds <= 0) rounds = MAINT_DEFAULT_ROUNDS;
  if (rounds > MAINT_MAX_ROUNDS) rounds = MAINT_MAX_ROUNDS;
  maint_rounds = rounds;
  maint_start_ms = millis();
  maint_last_round = -1;
  maint_target = 0;
  maintSetStage(0);
  maint_ok = 0;
  maint_fail = 0;
  maint_abort = 0;
  maint_in_my_slot = false;
  for (int i = 0; i <= MAINT_NUM_IDS; i++) maint_last[i].ok = false;
  maint_active = true;
  Serial.printf("{\"type\":\"a2a_session\",\"event\":\"start\",\"anchor\":%d,\"rounds\":%d,\"ids\":%d}\n",
                ID_PONG, maint_rounds, MAINT_NUM_IDS);
}

void maintStopSession() {
  if (!maint_active) return;
  maint_active = false;
  maintSetStage(0);
  Serial.printf("{\"type\":\"a2a_session\",\"event\":\"aborted\",\"round\":%d,\"ok\":%d,\"fail\":%d}\n",
                maintCurrentRound(), maint_ok, maint_fail);
  // Igual que al agotar rondas: no resetear al respondedor en vuelo.
  if (curr_stage == 0) resetToStage0();
}

void handleMaintCommand(char* cmd) {
  if (strcmp(cmd, "MAINTSTOP") == 0) {
    maintStopSession();
    return;
  }
  if (strncmp(cmd, "MAINT", 5) == 0) {
    int rounds = 0;
    if (cmd[5] == ' ') rounds = atoi(cmd + 6);
    else if (cmd[5] != 0) return; // unknown command: ignore
    maintStartSession(rounds);
  }
}

void pollSerialCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      maint_cmd[maint_cmd_len] = '\0';
      handleMaintCommand(maint_cmd);
      maint_cmd_len = 0;
    } else if (maint_cmd_len < (int)sizeof(maint_cmd) - 1) {
      maint_cmd[maint_cmd_len++] = c;
    } // a longer line is truncated and harmlessly ignored
  }
}
