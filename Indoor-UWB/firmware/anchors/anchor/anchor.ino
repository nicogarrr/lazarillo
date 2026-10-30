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
  
  // Improved periodic debug
  if (millis() - lastDebugOutput > DEBUG_INTERVAL_MS) {
    printPerformanceStats();
    lastDebugOutput = millis();
  }
  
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
