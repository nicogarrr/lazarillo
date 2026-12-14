#include <SPI.h>
#include "DW3000.h"

// arduino-builder genera prototipos de todas las funciones y los inserta
// tras los #include, antes de la definicion de FrameHeader (mas abajo):
// sin esta declaracion anticipada el build real ESP32 muere con
// "'FrameHeader' does not name a type" (verificado con arduino-cli/core
// 2.0.17; el host con mocks no lo ve). El retorno por valor en una
// declaracion es legal con tipo incompleto.
struct FrameHeader;

// ===== CONFIGURATION OF ANCHOR =====
static const int ID_PONG = 5; // Unique ID of the anchor (Cambiar esta linea en las 6 anclas)
static_assert(ID_PONG >= 1 && ID_PONG <= 6, "ID_PONG must be 1..6 (tag TDMA + maint slots)");

// ===== COMMUNICATION VARIABLES =====
static int rx_status;

// BEGIN HOST-TESTABLE
// DW3000 timestamps are 40-bit: they wrap every 2^40 * 15.65 ps ~= 17.2 s
// (not hours). A plain rx-tx across the wrap yields a huge negative delta;
// masking to 40 bits yields the true small delta. The bound is the live
// exchange, not the 32-bit wire format (~33 ms): the tag abandons an
// exchange 3 ms after its last frame and a maint initiator after 8 ms, so
// a reply/round delta beyond 8 ms cannot belong to a live exchange - it is
// a stale/foreign timestamp and must not be reported as timing. Zero is
// likewise impossible for two distinct air events (stale register read).
// If a peer timeout ever grows past 8 ms, raise this with it.
static const long long MAX_DELTA_TS40 = 511182108LL; // 8 ms / 15.65 ps
static bool deltaTs40(long long rx_ts, long long tx_ts, int* out) {
  long long d = (rx_ts - tx_ts) & 0xFFFFFFFFFFLL;
  if (d <= 0 || d > MAX_DELTA_TS40) return false;
  *out = (int)d;
  return true;
}

// One 32-bit RX-buffer read (0x12:0x00) carries the whole frame header:
// byte0 mode, byte1 sender, byte2 destination, byte3 stage. Parsing a
// single snapshot replaces 3-4 separate SPI reads of the same buffer,
// which could mix fields from two frames if the next frame landed
// between reads, and shortens the poll->response path.
struct FrameHeader { int mode; int sender; int dest; int stage; };
static FrameHeader parseFrameHeader(uint32_t w) {
  FrameHeader h;
  h.mode = (int)(w & 0x7u);
  h.sender = (int)((w >> 8) & 0xFFu);
  h.dest = (int)((w >> 16) & 0xFFu);
  h.stage = (int)((w >> 24) & 0x7u);
  return h;
}

// "MAINT" / "MAINT <rounds>" parsing without atoi(): atoi overflow is UB
// and a 16-char line can carry 10 digits (> INT_MAX). Returns rounds
// (0 = default, applied by maintStartSession), or -1 for not-a-command /
// malformed (trailing junk, sign, empty number).
static int parseMaintRounds(const char* cmd) {
  if (cmd[0] != 'M' || cmd[1] != 'A' || cmd[2] != 'I' || cmd[3] != 'N' || cmd[4] != 'T')
    return -1;
  if (cmd[5] == '\0') return 0;
  if (cmd[5] != ' ' || cmd[6] == '\0') return -1;
  long v = 0;
  for (const char* p = cmd + 6; *p != '\0'; p++) {
    if (*p < '0' || *p > '9') return -1;
    v = v * 10 + (*p - '0');
    if (v > 100000) v = 100000; // cap: maintStartSession clamps to MAINT_MAX_ROUNDS
  }
  return (int)v;
}
// Peer identity on the wire (coordinated with uwb_tag.ino; reflash anchors
// and tags TOGETHER - a mixed fleet fails closed, no ranging):
//   tag poll/final:    sender = TAG_ID (1..16),        dest = anchor ID
//   maint poll/final:  sender = 0xA0|anchor ID,        dest = anchor ID
//   anchor response:   sender = anchor ID,             dest = peer sender
//   anchor RTInfo:     byte1 = anchor ID,              byte2 = peer sender
// The 0xA0 base keeps maint initiators out of the tag ID namespace, so a
// tag can never accept a maint response as its own (or vice versa).
// Sender 0 is the legacy peer (pre-identity tag/maint): still answered,
// echoed as 0, but a current tag rejects dest 0 - fail closed on its side.
static const int MAINT_ID_BASE = 0xA0;
static int maintIdentity(int anchor_id) { return MAINT_ID_BASE | anchor_id; }
static bool isValidPeerSender(int sender) {
  if (sender == 0) return true;                       // legacy peer
  if (sender >= 1 && sender <= 16) return true;       // tag IDs
  return sender > MAINT_ID_BASE && sender <= MAINT_ID_BASE + 6; // maint anchors 1..6
}
// END HOST-TESTABLE

// States of the double-sided ranging protocol
static int curr_stage = 0;
static unsigned long stage_entered_ms = 0; // when the current stage began (for STAGE_TIMEOUT_MS)
static int t_roundB = 0;
static int t_replyB = 0;
static long long rx = 0;       // poll RX timestamp, captured at acceptance (stage 0)
static long long rx_final = 0; // final-frame RX timestamp, captured at acceptance (stage 2)
static long long tx = 0;
static int peer_sender = 0;    // sender byte of the accepted poll; echoed in response + RTInfo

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
static bool maint_cmd_invalid = false;
static bool maint_cmd_saw_cr = false;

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

  // Verification with retries. (The old while+retries>=5 restarted even
  // when the chip reached IDLE on the check after the 5th retry.)
  bool idle = false;
  for (int retries = 0; retries < 5; retries++) {
    if (DW3000.checkForIDLE()) { idle = true; break; }
    Serial.printf("[WARNING] IDLE check failed, retry %d/5\n", retries + 1);
    delay(10); // Reduced retry delay
  }
  if (!idle) idle = DW3000.checkForIDLE();

  if (!idle) {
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

  // Periodic debug, only while idle: printing ~200 chars at 115200 baud
  // can block for ~17 ms, and landing between a poll (stage 0) and its
  // response (stage 1) - or inside a maint slot - guarantees that
  // exchange misses the tag's 3 ms timeout.
  if (curr_stage == 0 && maint_stage == 0
      && millis() - lastDebugOutput > DEBUG_INTERVAL_MS) {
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
  // Not during a maint session: a 100-round all-failing session lasts
  // 150 s, so the 90 s ladder would re-init (or reboot) mid-session and
  // silently eat rounds. The ladder resumes when the session ends.
  // A poll can arrive just before the silence deadline. Let the responder
  // finish or hit the stage timeout above before disturbing its RX state.
  if (curr_stage == 0 && !maint_active
      && currentTime - lastSuccessfulActivityTime > ANCHOR_RECOVER_TIMEOUT_MS) {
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
      // Single header snapshot + capture the RX timestamp NOW. Reading it
      // after the response TX (the old stage 1) leaves a whole loop
      // iteration plus the TX for another frame to overwrite the RX
      // timestamp register, corrupting t_replyB. No Serial prints on
      // these paths: a line at 115200 baud blocks for milliseconds once
      // the TX buffer fills, so foreign/error traffic could stall the
      // responder; the counters in the periodic stats carry the signal.
      FrameHeader h = parseFrameHeader(DW3000.read(0x12, 0x00));
      if (h.mode == 7) { // error frame
        stats.error_frames++;
        resetToStage0();
        return;
      }
      if (h.dest != ID_PONG) {
        // Not for this anchor: ignore it completely (do not count it either).
        DW3000.standardRX();
        return;
      }
      if (!isValidPeerSender(h.sender)) {
        // Unknown sender class: not a tag, not a maint anchor, not legacy.
        // Answering would let any DW3000 in range drive this responder.
        stats.error_frames++;
        resetToStage0();
        return;
      }
      stats.total_requests++; // only frames addressed to THIS anchor
      if (h.stage != 1) {
        // Wrong stage for us: just go back to listening (no error frame:
        // extra airtime in someone else's TDMA slot; the tag resolves a
        // broken exchange with its own 3 ms timeout).
        stats.error_frames++;
        resetToStage0();
        return;
      }
      peer_sender = h.sender;
      rx = DW3000.readRXTimestamp();
      // Respond in this same iteration: an extra loop pass (serial poll,
      // stats check, maint step) only eats the tag's 3 ms budget.
      setStage(1);
      handleStage1_SendResponse();
    } else {
      stats.timeouts++;
      DW3000.clearSystemStatus();
      resetToStage0();
    }
  }
}

void handleStage1_SendResponse() {
  // Response identity: sender = this anchor, destination = the peer that
  // polled. The old frame carried sender 0 / dest ID_PONG, so any tag in
  // range could accept another tag's response as its own.
  DW3000.setSenderID(ID_PONG);
  DW3000.setDestinationID(peer_sender);
  if (!DW3000.ds_sendFrame(2)) {
    // TX never completed: without this check the anchor used to read stale
    // timestamps and wait in stage 2 for a frame nobody would send.
    Serial.println("[ERROR] Response TX failed, back to listening");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  // rx was captured in stage 0 at poll acceptance.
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
      FrameHeader h = parseFrameHeader(DW3000.read(0x12, 0x00));
      if (h.mode == 7) { // error frame (no hot-path print, see stage 0)
        stats.error_frames++;
        resetToStage0();
        return;
      }
      if (h.dest != ID_PONG) {
        resetToStage0(); // was stage 4 next iteration: re-arm now
        return;
      }
      if (h.stage != 3) {
        stats.error_frames++;
        resetToStage0();
        return;
      }
      if (h.sender != peer_sender) {
        // Final from a different peer than the poll: mixing two exchanges
        // would report timings that belong to neither.
        stats.error_frames++;
        resetToStage0();
        return;
      }
      rx_final = DW3000.readRXTimestamp(); // capture at acceptance, see stage 0
      setStage(3);
      handleStage3_SendInfo();
    } else {
      stats.timeouts++;
      resetToStage0();
    }
  }
}

void handleStage3_SendInfo() {
  // rx_final was captured in stage 2 at final-frame acceptance.
  if (!deltaTs40(rx_final, tx, &t_roundB)) {
    Serial.println("[WARNING] t_roundB out of range, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  // RTInfo wire identity: ds_sendRTInfo writes the destination variable
  // into byte1 and sender into byte2, so set destination = this anchor
  // and sender = the peer (see isValidPeerSender contract above).
  DW3000.setDestinationID(ID_PONG);
  DW3000.setSenderID(peer_sender);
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
// Session scheduling and the initiator state machine. The responder side
// answers a maint poll like a tag poll, except the initiator identifies as
// 0xA0|anchor ID (isValidPeerSender) so its response/report can never be
// mistaken for a tag's.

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
  // Un turno pendiente no es propietario de la radio: borrar el estado
  // aqui podria consumir la trama final de un intercambio del respondedor.
  if (maint_stage != 0) {
    maintSetStage(0);
    DW3000.clearSystemStatus();
    DW3000.standardRX();
  }
}

void maintRecordFail(const char* reason) {
  maint_fail++;
  if (maint_target >= 1 && maint_target <= MAINT_NUM_IDS)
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
  if (maint_target >= 1 && maint_target <= MAINT_NUM_IDS) {
    maint_last[maint_target].ok = true;
    maint_last[maint_target].d_m = d_m;
    maint_last[maint_target].rssi = rssi;
    maint_last[maint_target].fp = fp;
  }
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
      DW3000.setSenderID(maintIdentity(ID_PONG));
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
      // Wait for the response (stage 2): sender = target anchor,
      // destination = our maint identity (0xA0|ID_PONG).
      if ((rx_status = DW3000.receivedFrameSucc())) {
        DW3000.clearSystemStatus();
        FrameHeader h = parseFrameHeader(DW3000.read(0x12, 0x00));
        if (rx_status == 1 && h.mode != 7
            && h.stage == 2 && h.sender == maint_target
            && h.dest == maintIdentity(ID_PONG)) {
          maint_rx = DW3000.readRXTimestamp(); // capture at acceptance
          maintSetStage(2);
        } else {
          // Foreign/error frame: without RXAUTR the chip has left RX, so
          // re-arm or the real response arriving right behind it is lost
          // with the receiver off (same bug the tag had). The stage
          // timeout still bounds the attempt.
          DW3000.standardRX();
        }
      }
      break;
    }
    case 2: {
      // maint_rx was captured in stage 1 at response acceptance. Restate
      // identity: responder duty between poll and final must not leak its
      // sender/destination into this frame.
      DW3000.setSenderID(maintIdentity(ID_PONG));
      DW3000.setDestinationID(maint_target);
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
      // Wait for the timing report: byte1 (sender) = responder anchor,
      // byte2 (destination) = our maint identity.
      if ((rx_status = DW3000.receivedFrameSucc())) {
        DW3000.clearSystemStatus();
        FrameHeader h = parseFrameHeader(DW3000.read(0x12, 0x00));
        if (rx_status == 1 && h.mode != 7
            && h.stage == 4 && h.sender == maint_target
            && h.dest == maintIdentity(ID_PONG)) {
          int clock_offset = DW3000.getRawClockOffset();
          int t_roundB_wire = (int)DW3000.read(0x12, 0x04);
          int t_replyB_wire = (int)DW3000.read(0x12, 0x08);
          // Same live-exchange bound as deltaTs40: a report claiming a
          // >8 ms round/reply is stale or spoofed; feeding it to the
          // ranging math can still land inside the plausibility window
          // and poison the autocal dump with a wrong-but-plausible range.
          if (t_roundB_wire <= 0 || t_roundB_wire > MAX_DELTA_TS40
              || t_replyB_wire <= 0 || t_replyB_wire > MAX_DELTA_TS40) {
            maintRecordFail("implausible");
            return;
          }
          int ranging_time = DW3000.ds_processRTInfo(maint_t_roundA, maint_t_replyA,
                                                     t_roundB_wire,
                                                     t_replyB_wire,
                                                     clock_offset);
          float d_m = DW3000.convertToCM(ranging_time) / 100.0f;
          if (!(d_m > 0.05f && d_m < 100.0f)) {
            maintRecordFail("implausible");
            return;
          }
          maintRecordOk(d_m, DW3000.getSignalStrength(), DW3000.getFirstPathSignalStrength());
        } else {
          DW3000.standardRX(); // re-arm after foreign/error frame, see stage 1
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
  if (maint_active) {
    // A repeated MAINT (technician retry, serial noise) must not silently
    // reset the counters/start of the session being collected.
    Serial.printf("{\"type\":\"a2a_session\",\"event\":\"busy\",\"anchor\":%d}\n", ID_PONG);
    return;
  }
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
  int rounds = parseMaintRounds(cmd);
  if (rounds >= 0) maintStartSession(rounds);
}

void pollSerialCommands() {
  // Bounded drain: an unbounded while() lets a serial flood (or a pasted
  // blob) starve the responder indefinitely - manageActivity and the
  // stage timeouts never run while this loop is fed at line rate.
  for (int budget = 32; budget > 0 && Serial.available() > 0; budget--) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (!maint_cmd_invalid) {
        maint_cmd[maint_cmd_len] = '\0';
        handleMaintCommand(maint_cmd);
      }
      maint_cmd_len = 0;
      maint_cmd_invalid = false;
      maint_cmd_saw_cr = false;
    } else if (!maint_cmd_invalid) {
      // Reject the whole malformed line, not just its tail: a truncated
      // prefix or an embedded NUL can otherwise become a valid command.
      if (maint_cmd_saw_cr || c == '\0') {
        maint_cmd_invalid = true;
      } else if (c == '\r') {
        maint_cmd_saw_cr = true; // CR is valid only immediately before LF.
      } else if (maint_cmd_len == (int)sizeof(maint_cmd) - 1) {
        maint_cmd_invalid = true;
      } else {
        maint_cmd[maint_cmd_len++] = c;
      }
    }
  }
}
