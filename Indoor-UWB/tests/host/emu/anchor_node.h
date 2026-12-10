// GENERADO por gen_anchor_node.py desde anchor.ino. NO EDITAR A MANO.
// Transcripcion mecanica (ver cabecera del generador): la logica del ancla
// real corre dentro del emulador.
#pragma once
#include <cstdarg>
#include "net.h"
struct AnchorNode {
  net::EmuRadio radio;
  double t_ms = 0;             // reloj local del nodo (millis emulado)
  bool restarted = false;
  struct Ser {
    void printf(const char*, ...) {}
    void println(const char* = "") {}
  } ser;
  void on_restart() { restarted = true; }
  void advance_us(unsigned long us) { t_ms += us / 1000.0; }

  // ===== estado global del sketch (VERBATIM, extraido; miembros) =====
  int rx_status = 0;  // = 0: zero-init de global en el sketch
  int ID_PONG = 5; // Unique ID of the anchor (Cambiar esta linea en las 6 anclas)
  int curr_stage = 0;
  unsigned long stage_entered_ms = 0; // when the current stage began (for STAGE_TIMEOUT_MS)
  int t_roundB = 0;
  int t_replyB = 0;
  long long rx = 0;
  long long tx = 0;
  unsigned long lastSuccessfulActivityTime = 0;
  unsigned long lastDebugOutput = 0;
  const unsigned long ANCHOR_RECOVER_TIMEOUT_MS = 30000; // re-arm the receiver after 30 s of silence
  const unsigned long DEBUG_INTERVAL_MS = 10000; // Debug every 10 seconds
  const unsigned long STAGE_TIMEOUT_MS = 25;
  const unsigned long RESPONSE_DELAY_US = 50; // Minimum delay between responses
  const int SILENCE_REARM_LIMIT = 3;
  int consecutive_silences = 0;
  int maint_stage = 0;              // 0 idle, 1 wait response, 2 send final, 3 wait report
  struct AnchorStats {
    unsigned long total_requests = 0;
    unsigned long successful_responses = 0;
    unsigned long error_frames = 0;
    unsigned long timeouts = 0;
    unsigned long uptime_start = 0;
  } stats;

  void step() { // = loop() del sketch
    manageActivity();
    switch (curr_stage) {
      case 0: handleStage0_AwaitRanging(); break;
      case 1: handleStage1_SendResponse(); break;
      case 2: handleStage2_AwaitSecondResponse(); break;
      case 3: handleStage3_SendInfo(); break;
      case 4: handleStage4_Cleanup(); break;
      default: handleUnknownStage(); break;
    }
  }

bool deltaTs40(long long rx_ts, long long tx_ts, int* out) {
  long long d = (rx_ts - tx_ts) & 0xFFFFFFFFFFLL;
  if (d < 0 || d > 0x7FFFFFFFLL) return false;
  *out = (int)d;
  return true;
}

void setStage(int stage) {
  curr_stage = stage;
  stage_entered_ms = (unsigned long)t_ms;
}

void manageActivity() {
  // Durante una transaccion A2A de iniciador la radio es del intercambio de
  // mantenimiento (propiedad exclusiva): manageActivity NO la resetea ni
  // rearma; el intercambio tiene su propio timeout por etapa y se abandona
  // solo desde reposo o con su reset explicito.
  if (maint_stage != 0) return;

  unsigned long currentTime = (unsigned long)t_ms;

  // A frame got lost mid-exchange: go back to listening, no reboot needed.
  if (curr_stage != 0 && currentTime - stage_entered_ms > STAGE_TIMEOUT_MS) {
    ser.printf("[RECOVER] Exchange stuck in stage %d for %lu ms, back to listening\n",
                  curr_stage, currentTime - stage_entered_ms);
    stats.timeouts++;
    resetToStage0();
  }

  // Long silence: re-arm the receiver. Only restart the MCU when the radio
  // itself does not answer on SPI (a silent tag is normal, not a fault).
  if (currentTime - lastSuccessfulActivityTime > ANCHOR_RECOVER_TIMEOUT_MS) {
    if (!radio.checkSPI()) {
      ser.println("[ERROR] DW3000 does not answer on SPI. Restarting MCU...");
      printPerformanceStats();
      advance_us((100)*1000);
      on_restart();
    }
    printPerformanceStats();
    lastSuccessfulActivityTime = (unsigned long)t_ms;
    consecutive_silences++;
    if (consecutive_silences >= SILENCE_REARM_LIMIT) {
      consecutive_silences = 0;
      reInitRadio();
    } else {
      ser.println("[RECOVER] 30 s without a completed ranging, re-arming receiver");
      resetToStage0();
    }
  }
}

void handleStage0_AwaitRanging() {
  t_roundB = 0;
  t_replyB = 0;
  
  if ((rx_status = radio.receivedFrameSucc())) {
    radio.clearSystemStatus();

    if (rx_status == 1) {
      if (radio.ds_isErrorFrame()) {
        ser.println("[WARNING] Error frame detected, returning to stage 0");
        stats.error_frames++;
        resetToStage0();
        return;
      }

      if (radio.getDestinationID() != ID_PONG) {
        // Not for this anchor: ignore it completely (do not count it either).
        radio.standardRX();
        return;
      }
      stats.total_requests++; // only frames addressed to THIS anchor
      
      if (radio.ds_getStage() != 1) {
        // Wrong stage for us: just go back to listening. We used to emit an
        // error frame here, but that is extra airtime in someone else's TDMA
        // slot, and the tag resolves a broken exchange with its own 3 ms
        // timeout (it now ignores error frames anyway).
        ser.printf("[WARNING] Incorrect stage received: %d\n", radio.ds_getStage());
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      // Everything is correct, advance to stage 1
      setStage(1);
      
    } else {
      ser.println("[ERROR] Error in stage 0");
      stats.timeouts++;
      radio.clearSystemStatus();
      resetToStage0();
    }
  }
}

void handleStage1_SendResponse() {
  radio.setDestinationID(ID_PONG);
  if (!radio.ds_sendFrame(2)) {
    // TX never completed: without this check the anchor used to read stale
    // timestamps and wait in stage 2 for a frame nobody would send.
    ser.println("[ERROR] Response TX failed, back to listening");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  rx = radio.readRXTimestamp();
  tx = radio.readTXTimestamp();
  if (!deltaTs40(tx, rx, &t_replyB)) {
    // 40-bit wrap or absurd delay: abort instead of sending garbage timings.
    ser.println("[WARNING] t_replyB out of range, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  setStage(2);
}

void handleStage2_AwaitSecondResponse() {
  if ((rx_status = radio.receivedFrameSucc())) {
    radio.clearSystemStatus();
    
    if (rx_status == 1) {
      if (radio.ds_isErrorFrame()) {
        ser.println("[WARNING] Error frame in stage 2");
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      if (radio.getDestinationID() != ID_PONG) {
        ser.println("[DEBUG] Destination different in stage 2, cleaning");
        setStage(4); // Clean and return to stage 0
        return;
      }
      
      if (radio.ds_getStage() != 3) {
        ser.printf("[WARNING] Incorrect stage in stage 2: %d\n", radio.ds_getStage());
        stats.error_frames++;
        resetToStage0();
        return;
      }
      
      setStage(3);
      
    } else {
      ser.println("[ERROR] Error in stage 2");
      stats.timeouts++;
      resetToStage0();
    }
  }
}

void handleStage3_SendInfo() {
  rx = radio.readRXTimestamp();
  if (!deltaTs40(rx, tx, &t_roundB)) {
    ser.println("[WARNING] t_roundB out of range, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }

  // Send timing information. Check the TX like stage 1 does: a failed final
  // TX used to count as a successful response (inflated stats) and refreshed
  // the activity clock, delaying the silence recovery by one exchange.
  if (!radio.ds_sendRTInfo(t_roundB, t_replyB)) {
    ser.println("[ERROR] RTInfo TX failed, dropping exchange");
    stats.error_frames++;
    resetToStage0();
    return;
  }
  
  // Transaction completed successfully
  stats.successful_responses++;
  lastSuccessfulActivityTime = (unsigned long)t_ms;
  consecutive_silences = 0; // a working exchange resets the watchdog ladder
  
  resetToStage0();
}

void handleStage4_Cleanup() {
  // Quick cleanup and return to stage 0
  resetToStage0();
}

void handleUnknownStage() {
  ser.printf("[ERROR] Unknown stage (%d), restarting\n", curr_stage);
  resetToStage0();
}

void resetToStage0() {
  setStage(0);
  radio.standardRX();
  
  // Small delay to stabilize
  advance_us(RESPONSE_DELAY_US);
}

void printPerformanceStats() {
  unsigned long uptime = (unsigned long)t_ms - stats.uptime_start;
  float success_rate = stats.total_requests > 0 ?
    (float)stats.successful_responses / stats.total_requests * 100.0 : 0.0;

  ser.printf("\n=== ANCHOR %d STATISTICS ===\n", ID_PONG);
  ser.printf("Success rate: %.1f%% (%lu/%lu)\n", success_rate,
                stats.successful_responses, stats.total_requests);
  ser.printf("Frames with error: %lu\n", stats.error_frames);
  ser.printf("Timeouts: %lu\n", stats.timeouts);
  ser.printf("Uptime: %lu s\n", uptime / 1000);
  ser.printf("Last activity: %lu ms ago\n", (unsigned long)t_ms - lastSuccessfulActivityTime);
  ser.println("================================\n");
}

void reInitRadio() {
  ser.println("[RECOVER] Deaf radio after repeated silences: softReset + re-init");
  radio.softReset();
  radio.setChannel(CHANNEL_5);
  radio.setPreambleCode(9);
  if (!radio.init()) {
    ser.println("[ERROR] Re-init: IDLE never reached. Restarting MCU...");
    printPerformanceStats();
    advance_us((100)*1000);
    on_restart();
  }
  radio.setupGPIO();
  radio.configureAsTX();
  radio.clearSystemStatus();
  radio.standardRX();
}
};
