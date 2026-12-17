// Host tests for anchor.ino: the REAL sketch compiled with a scripted DW3000
// mock. Build: see run_tests.sh. Prints PASS/FAIL per case, exit 1 on failure.
#include <cstdio>

#define STR_(x) #x
#define STR(x) STR_(x)

// The Arduino builder auto-generates these prototypes for .ino files; on host
// we declare them by hand (same reason the IDE sketches compile out of order).
void initializeDW3000();
void manageActivity();
void printPerformanceStats();
void maintStep();
void pollSerialCommands();
void handleStage0_AwaitRanging();
void handleStage1_SendResponse();
void handleStage2_AwaitSecondResponse();
void handleStage3_SendInfo();
void handleStage4_Cleanup();
void handleUnknownStage();
void resetToStage0();
void reInitRadio();
void setStage(int stage);
void setup();
void loop();

#include STR(SKETCH_FILE)

static int failures = 0;
#define CHECK(cond, name) do { \
    if (cond) { printf("PASS  %s\n", name); } \
    else { printf("FAIL  %s  [%s:%d]\n", name, __FILE__, __LINE__); failures++; } \
} while (0)

static void fresh(unsigned long now) {
    DW3000.reset();
    ESP.restarted = false;
    mock_millis = now;
    curr_stage = 0;
    rx_status = 0;
    stats = AnchorStats();
    maint_active = false;
    maint_stage = 0;
    maint_last_round = -1;
    maint_ok = 0;
    maint_fail = 0;
    maint_abort = 0;
    maint_in_my_slot = false;
    Serial.input.clear();
    maint_cmd_len = 0;
    maint_cmd_invalid = false;
    maint_cmd_saw_cr = false;
    lastSuccessfulActivityTime = now;
    lastDebugOutput = now;
    consecutive_silences = 0;
    setup();
    DW3000.reset();          // ignore setup's own radio chatter
    ESP.restarted = false;
    DW3000.rx_timestamp = 1000000;
    DW3000.tx_timestamp = 2000000;
}

int main() {
    // ---- Case 1: happy path, full double-sided exchange ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});   // poll for anchor 5 arrives
    loop();                              // stage 0: accept, send nothing yet
    loop();                              // stage 1: send response
    DW3000.inject({1, 5, 3, false});   // final from tag arrives
    DW3000.rx_timestamp = 3000000;       // t_roundB = rx - tx = 1e6 > 0
    loop();                              // stage 2: accept final
    loop();                              // stage 3: send RT info
    CHECK(stats.total_requests == 1, "happy: one request counted");
    CHECK(stats.successful_responses == 1, "happy: one success");
    CHECK(DW3000.last_sent_stage == 2, "happy: response was stage 2");
    CHECK(DW3000.sendRTInfo_called, "happy: RT info sent");
    CHECK(DW3000.last_t_replyB == 1000000 && DW3000.last_t_roundB == 1000000, "happy: sane timings");
    CHECK(curr_stage == 0, "happy: back to listening");
    CHECK(!ESP.restarted, "happy: no restart");
    printPerformanceStats();  // con total_requests>0: cubre la rama de rate real

    // ---- Case 2: frame addressed to another anchor must not count ----
    fresh(1000);
    DW3000.inject({1, 3, 1, false});   // poll for anchor 3, we are 5
    loop();
    CHECK(stats.total_requests == 0, "foreign: not counted as request");
    CHECK(curr_stage == 0, "foreign: still listening");

    // ---- Case 3: stuck mid-exchange recovers WITHOUT restart ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();                      // now in stage 2 waiting for the final
    CHECK(curr_stage == 2, "stuck: setup reached stage 2");
    DW3000.inject({0, 0, 0, false});   // the final never comes
    mock_millis += 26;                   // > STAGE_TIMEOUT_MS (25 ms)
    loop();
    CHECK(curr_stage == 0, "stuck: recovered to stage 0");
    CHECK(stats.timeouts == 1, "stuck: counted as timeout");
    CHECK(!ESP.restarted, "stuck: NO MCU restart");

    // ---- Case 4: 30 s of silence with a healthy radio -> no restart ----
    fresh(1000);
    DW3000.inject({0, 0, 0, false});
    mock_millis += 31000;                // tag is simply off
    loop();
    CHECK(!ESP.restarted, "silence: no restart while radio answers SPI");
    CHECK(DW3000.standardRX_calls >= 1, "silence: receiver re-armed");

    // ---- Case 5: dead radio (no SPI) after 30 s -> restart is the fix ----
    fresh(1000);
    DW3000.inject({0, 0, 0, false});
    DW3000.spi_ok = false;
    mock_millis += 31000;
    loop();
    CHECK(ESP.restarted, "dead radio: MCU restart when SPI does not answer");

    // ---- Case 5b: deaf-chip watchdog - repeated silences escalate to re-init ----
    fresh(1000);
    DW3000.inject({0, 0, 0, false});
    mock_millis += 31000; loop();
    CHECK(DW3000.softReset_calls == 0, "watchdog: 1st silence only re-arms");
    mock_millis += 31000; loop();
    CHECK(DW3000.softReset_calls == 0, "watchdog: 2nd silence only re-arms");
    mock_millis += 31000; loop();
    CHECK(DW3000.softReset_calls >= 1, "watchdog: 3rd silence -> softReset + re-init");
    CHECK(DW3000.init_calls >= 1, "watchdog: re-init ran bounded init");
    CHECK(!ESP.restarted, "watchdog: no MCU restart when re-init ok");
    CHECK(DW3000.standardRX_calls >= 1, "watchdog: listening after re-init");

    // ---- Case 5c: a completed exchange resets the ladder ----
    fresh(1000);
    mock_millis += 31000; loop();
    mock_millis += 31000; loop();          // 2 silences
    DW3000.inject({1, 5, 1, false}); loop(); loop();
    DW3000.inject({1, 5, 3, false});
    DW3000.rx_timestamp = 3000000; loop(); loop();
    CHECK(stats.successful_responses == 1, "watchdog: exchange completed");
    mock_millis += 31000; loop();          // 1 silence after success
    mock_millis += 31000; loop();          // 2nd
    CHECK(DW3000.softReset_calls == 0, "watchdog: success reset the ladder");

    // ---- Case 5d: re-init with chip still not IDLE -> MCU restart ----
    fresh(1000);
    mock_millis += 31000; loop();
    mock_millis += 31000; loop();
    DW3000.idle_ok = false;
    mock_millis += 31000; loop();
    CHECK(ESP.restarted, "watchdog: failed re-init -> MCU restart");

    // ---- Case 5e: the silence deadline can fall between POLL and FINAL ----
    for (int silent = 0; silent < SILENCE_REARM_LIMIT; ++silent) {
        fresh(1000);
        for (int i = 0; i < silent; ++i) {
            mock_millis += ANCHOR_RECOVER_TIMEOUT_MS + 1;
            loop();
        }
        mock_millis = lastSuccessfulActivityTime + ANCHOR_RECOVER_TIMEOUT_MS;
        DW3000.inject({1, ID_PONG, 1, false, 2});
        loop();
        CHECK(curr_stage == 2, "watchdog: poll accepted at silence boundary");
        ++mock_millis;
        DW3000.inject({1, ID_PONG, 3, false, 2});
        DW3000.rx_timestamp = 3000000;
        loop();
        CHECK(DW3000.sendRTInfo_called && stats.successful_responses == 1,
              "watchdog: deliver pending final across silence boundary");
        CHECK(!DW3000.softReset_calls && !consecutive_silences && !ESP.restarted,
              "watchdog: live exchange resets ladder without resetting radio");
    }

    // ---- Case 5f: a lost FINAL still triggers recovery, even over millis wrap ----
    fresh(1000);
    consecutive_silences = SILENCE_REARM_LIMIT - 1;
    lastSuccessfulActivityTime = ~0UL - ANCHOR_RECOVER_TIMEOUT_MS;
    mock_millis = ~0UL;
    DW3000.inject({1, ID_PONG, 1, false, 2});
    loop();
    mock_millis += STAGE_TIMEOUT_MS;
    loop();
    CHECK(curr_stage == 2 && DW3000.softReset_calls == 0,
          "watchdog: respect the responder timeout across millis wrap");
    ++mock_millis;
    loop();
    CHECK(curr_stage == 0 && stats.timeouts == 1 && DW3000.softReset_calls == 1,
          "watchdog: re-init after the lost final times out");
    CHECK(!ESP.restarted && !DW3000.sendRTInfo_called,
          "watchdog: no report or reboot after timeout");

    // ---- Case 6: failed response TX aborts the exchange ----
    fresh(1000);
    DW3000.send_ok = false;              // chip never reports TX done
    DW3000.inject({1, 5, 1, false});
    loop(); loop();                      // stage 1 tries to send, fails
    CHECK(curr_stage == 0, "txfail: back to listening instead of waiting stage 2");
    CHECK(!DW3000.sendRTInfo_called, "txfail: no RT info sent");
    CHECK(stats.error_frames == 1, "txfail: counted as error");

    // ---- Case 6c: wrong-stage frame -> back to listening, NOTHING on air ----
    fresh(1000);
    DW3000.inject({1, 5, 3, false});   // a final, while we wait for a poll
    loop();
    CHECK(curr_stage == 0, "noframe: still listening after wrong stage");
    CHECK(stats.error_frames == 1, "noframe: counted");
    CHECK(DW3000.errorFrames_sent == 0, "noframe: no error frame emitted");

    // ---- Case 6b: timings across the 40-bit timestamp wrap ----
    fresh(1000);
    DW3000.rx_timestamp = (1LL << 40) - 5;  // poll received just before wrap
    DW3000.tx_timestamp = 15;               // response sent just after wrap
    DW3000.inject({1, 5, 1, false, 1});     // poll from tag 1
    loop();                               // capture rx + respond, same iteration
    DW3000.inject({1, 5, 3, false, 1});     // final from the same tag 1
    DW3000.rx_timestamp = 25;             // final received after wrap
    loop(); loop();
    CHECK(DW3000.sendRTInfo_called, "wrap: exchange completed across wrap");
    CHECK(DW3000.last_t_replyB == 20, "wrap: t_replyB = 20 units, not negative garbage");
    CHECK(DW3000.last_t_roundB == 10, "wrap: t_roundB = 10 units");

    // ---- Case 7: SPI configured at 8 MHz (same as the tag) ----
    fresh(1000);
    CHECK(SPI.frequency == 8000000, "spi: 8 MHz configured");

    // ---- Case 9: error frame in stage 0 -> counted, back to listening ----
    fresh(1000);
    DW3000.inject({1, 5, 1, true});      // error frame addressed to us
    loop();
    CHECK(stats.error_frames == 1, "err0: counted as error");
    CHECK(stats.total_requests == 0, "err0: not a request");
    CHECK(curr_stage == 0, "err0: back to listening");

    // ---- Case 10: RX error (status 2) in stage 0 -> timeout, listening ----
    fresh(1000);
    DW3000.inject({2, 0, 0, false});
    loop();
    CHECK(stats.timeouts == 1, "rxerr0: counted as timeout");
    CHECK(curr_stage == 0, "rxerr0: back to listening");

    // ---- Case 11: t_replyB out of range (timestamps absurdos) -> drop ----
    fresh(1000);
    DW3000.rx_timestamp = 2000000;         // rx AFTER tx: delta negativo
    DW3000.tx_timestamp = 1000000;
    DW3000.inject({1, 5, 1, false, 1});
    loop();                                // capture + respond -> t_replyB rejected
    CHECK(curr_stage == 0, "badreply: dropped to listening");
    CHECK(stats.error_frames == 1, "badreply: counted as error");
    CHECK(!DW3000.sendRTInfo_called, "badreply: no RT info");

    // ---- Case 12: error frame in stage 2 -> counted, listening ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();                        // into stage 2
    DW3000.inject({1, 5, 3, true});        // error frame while awaiting final
    loop();
    CHECK(stats.error_frames == 1, "err2: counted as error");
    CHECK(curr_stage == 0, "err2: back to listening");

    // ---- Case 13: foreign frame in stage 2 -> straight back to listening ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();
    DW3000.inject({1, 3, 3, false});       // final addressed to anchor 3
    loop();                                // stage 2 -> resetToStage0 (no stage-4 detour)
    CHECK(curr_stage == 0, "foreign2: cleaned back to listening");
    CHECK(stats.error_frames == 0, "foreign2: not an error, just ignored");

    // ---- Case 14: wrong stage in stage 2 -> counted, listening ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();
    DW3000.inject({1, 5, 1, false});       // another POLL while awaiting final
    loop();
    CHECK(stats.error_frames == 1, "wrongst2: counted as error");
    CHECK(curr_stage == 0, "wrongst2: back to listening");

    // ---- Case 15: RX error (status 2) in stage 2 -> timeout, listening ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();
    DW3000.inject({2, 0, 0, false});
    loop();
    CHECK(stats.timeouts == 1, "rxerr2: counted as timeout");
    CHECK(curr_stage == 0, "rxerr2: back to listening");

    // ---- Case 16: t_roundB out of range in stage 3 -> drop, no success ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();                        // stage 1 OK (tx=2000000)
    DW3000.inject({1, 5, 3, false});
    DW3000.rx_timestamp = 500000;          // rx BEFORE tx: delta negativo
    loop(); loop();                        // stage 3 computes t_roundB -> reject
    CHECK(!DW3000.sendRTInfo_called, "badround: no RT info");
    CHECK(stats.successful_responses == 0, "badround: no success");
    CHECK(stats.error_frames == 1, "badround: counted as error");

    // ---- Case 17: unknown stage recovers to listening ----
    fresh(1000);
    setStage(99);
    loop();
    CHECK(curr_stage == 0, "unknown: recovered to listening");

    // ---- Case 8: failed RTInfo TX must NOT count as success ----
    fresh(1000);
    unsigned long act0 = lastSuccessfulActivityTime; // setup() avanza mock_millis via delay()
    DW3000.sendRTInfo_ok = false;        // final TX never completes on air
    DW3000.inject({1, 5, 1, false});
    loop(); loop();                      // stage 1 OK (send_ok still true)
    DW3000.inject({1, 5, 3, false});
    DW3000.rx_timestamp = 3000000;
    loop(); loop();                      // stage 3 tries RTInfo, fails
    CHECK(DW3000.sendRTInfo_called, "rtfail: RT info attempted");
    CHECK(stats.successful_responses == 0, "rtfail: NOT counted as success");
    CHECK(stats.error_frames == 1, "rtfail: counted as error");
    CHECK(curr_stage == 0, "rtfail: back to listening");
    CHECK(lastSuccessfulActivityTime == act0, "rtfail: activity clock not refreshed");

    // ---- Case 8: dead radio at boot backs off 10 s before restarting ----
    DW3000.reset(); ESP.restarted = false; mock_millis = 1000;
    DW3000.idle_ok = false;
    setup();
    CHECK(ESP.restarted, "bootfail: still restarts (only fix for dead radio)");
    CHECK(mock_millis - 1000 >= 10000, "bootfail: backs off >= 10 s instead of a <1 s boot loop");
    DW3000.idle_ok = true;

    // ================= MAINTENANCE MODE (A2A ranging) =================
    // Anchor under test is ID 5; a session is 6 slots of 250 ms per round and
    // our initiator turn is slot 4. All exchanges below happen in that slot.

    // ---- Case M1: serial command starts a session, only our slot initiates ----
    fresh(1000);
    Serial.injectInput("MAINT 2\n");
    loop();
    CHECK(maint_active, "m1: MAINT starts the session");
    CHECK(maint_rounds == 2, "m1: rounds parsed");
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0;                       // slot 0: anchor 1's turn
        int sends0 = DW3000.sendFrame_calls;
        loop();
        CHECK(DW3000.sendFrame_calls == sends0, "m1: not our slot -> no poll");
        mock_millis = t0 + 4 * MAINT_SLOT_MS;   // slot 4: OUR turn
        loop();
        CHECK(DW3000.sendFrame_calls == sends0, "m1: slot start -> jitter, no poll yet");
        mock_millis += maintJitterMs(ID_PONG, 0) + 1;
        loop();
        CHECK(DW3000.sendFrame_calls == sends0 + 1, "m1: after jitter -> poll sent");
        CHECK(DW3000.last_sent_stage == 1, "m1: poll is a stage-1 frame");
        CHECK(DW3000.tx_dest == 1, "m1: first target is anchor 1");
        CHECK(maint_stage == 1, "m1: waiting for the response");
    }

    // ---- Case M2: full initiator exchange yields the scripted distance ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        DW3000.tag_script[0].distance_m = 3.25f; // ds_processRTInfo result (cur_anchor 0 on host)
        loop();                                  // poll to anchor 1 sent
        DW3000.rx_timestamp = 2100000;           // response arrives after the poll
        DW3000.inject({1, 0xA5, 2, false, 1});  // stage 2: sender=anchor 1, dest=maint identity of anchor 5
        DW3000.tx_timestamp = 2200000;           // our final leaves after that
        loop();                                  // accept response
        CHECK(maint_stage == 2, "m2: response accepted");
        loop();                                  // send final
        CHECK(DW3000.last_sent_stage == 3, "m2: final sent");
        CHECK(maint_stage == 3, "m2: waiting for the report");
        DW3000.inject({1, 0xA5, 4, false, 1});  // report: sender=anchor 1, dest=our maint identity
        loop();
        CHECK(maint_last[1].ok, "m2: attempt recorded ok");
        CHECK(maint_last[1].d_m > 3.24f && maint_last[1].d_m < 3.26f, "m2: distance from RTInfo");
        CHECK(maint_ok == 1 && maint_fail == 0, "m2: counters");
        CHECK(maint_stage == 0, "m2: back to idle for the next target");
        CHECK(lastSuccessfulActivityTime >= mock_millis, "m2: success refreshes the activity clock");
    }

    // ---- Case M3: report from another anchor is rejected, timeout fails the attempt ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        loop();                                  // poll to anchor 1
        DW3000.rx_timestamp = 2100000;
        DW3000.inject({1, 0xA5, 2, false, 1});
        DW3000.tx_timestamp = 2200000;
        loop(); loop();                          // final sent, waiting report
        DW3000.inject({1, 0xA5, 4, false, 3});  // report whose sender is anchor 3
        loop();
        CHECK(!maint_last[1].ok, "m3: foreign report not accepted");
        CHECK(maint_stage == 3, "m3: still waiting for OUR report");
        mock_millis += MAINT_STAGE_TIMEOUT_MS + 1;
        loop();
        CHECK(maint_fail == 1, "m3: timeout counted as failure");
        CHECK(maint_stage == 0, "m3: dropped to idle");
        CHECK(maint_target == 2, "m3: moved on to the next target");
    }

    // ---- Case M4: own slot skips our own ID; failed poll TX counts and advances ----
    fresh(1000);
    maintStartSession(1);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        for (int i = 0; i < 4; i++) {            // targets 1..4: answer with timeouts
            loop();
            mock_millis += MAINT_STAGE_TIMEOUT_MS + 1;
            loop();
        }
        CHECK(maint_fail == 4, "m4: four targets failed");
        CHECK(maint_target == 6, "m4: own ID 5 skipped, next is 6");
        DW3000.tx_fail_next = 1;                 // wedged chip on the last poll
        loop();
        CHECK(maint_fail == 5, "m4: failed poll TX counted");
        CHECK(maint_stage == 0, "m4: turn over, back to listening");
        CHECK(maintIsMySlot(), "m4: still inside our slot");
        int sends = DW3000.sendFrame_calls;
        loop();
        CHECK(DW3000.sendFrame_calls == sends, "m4: no more polls this round");
    }

    // ---- Case M5: session ends after its rounds and the responder still works ----
    fresh(1000);
    maintStartSession(1);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 6 * MAINT_SLOT_MS + 1; // round 1 >= rounds(1): session over
        loop();
        CHECK(!maint_active, "m5: session closed after its rounds");
        CHECK(maint_stage == 0, "m5: initiator idle");
        // normal responder duty is intact after the session
        DW3000.inject({1, 5, 1, false});
        loop(); loop();
        DW3000.inject({1, 5, 3, false});
        DW3000.rx_timestamp = 3000000;
        loop(); loop();
        CHECK(stats.successful_responses == 1, "m5: responder exchange works post-session");
    }

    // ---- Case M6: MAINTSTOP aborts mid-exchange without touching the radio ----
    fresh(1000);
    maintStartSession(3);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        loop();                                  // poll sent, stage 1
        Serial.injectInput("MAINTSTOP\n");
        loop();
        CHECK(!maint_active, "m6: MAINTSTOP aborts");
        CHECK(maint_stage == 0, "m6: initiator dropped to idle");
    }

    // ---- Case M7: mid-exchange the responder machine must not eat our frames ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        loop();                                  // poll to anchor 1, stage 1
        DW3000.rx_timestamp = 2100000;
        DW3000.inject({1, 0xA5, 2, false, 1});  // our response, addressed to our maint identity
        DW3000.tx_timestamp = 2200000;
        loop();                                  // maintenance machine consumes it
        CHECK(maint_stage == 2, "m7: our response reached the initiator machine");
        CHECK(stats.total_requests == 0, "m7: responder machine counted nothing");
    }

    // ---- Case M8: implausible distance is dropped, not recorded ----
    fresh(1000);
    maintStartSession(1);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        DW3000.tag_script[0].distance_m = 0.0f;  // garbage ranging
        loop();
        DW3000.rx_timestamp = 2100000;
        DW3000.inject({1, 0xA5, 2, false, 1});
        DW3000.tx_timestamp = 2200000;
        loop(); loop();
        DW3000.inject({1, 0xA5, 4, false, 1});
        loop();
        CHECK(!maint_last[1].ok, "m8: implausible distance not recorded as ok");
        CHECK(maint_fail == 1, "m8: counted as failure");
    }

    // ---- Case M9: cruce de roles - el iniciador NO toma la radio con un
    // intercambio de respondedor en vuelo; la cede solo desde reposo ----
    fresh(1000);
    maintStartSession(1);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 10;
        setStage(2);                             // respondedor a mitad de intercambio
        int sends = DW3000.sendFrame_calls;
        loop();
        CHECK(DW3000.sendFrame_calls == sends, "m9: responder busy -> no poll");
        CHECK(maint_stage == 0, "m9: initiator stays idle while responder owns the radio");
        setStage(0);                             // intercambio terminado: reposo
        loop();
        CHECK(DW3000.sendFrame_calls == sends + 1, "m9: from rest -> poll sent");
        CHECK(maint_stage == 1, "m9: initiator exchange started");
    }

    // ---- Case M10: manageActivity NO resetea la radio durante una
    // transaccion A2A (ni con SPI muerto: el intercambio manda) ----
    fresh(1000);
    maintStartSession(1);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        loop();                                  // poll sent, maint_stage == 1
        CHECK(maint_stage == 1, "m10: A2A exchange in flight");
        lastSuccessfulActivityTime = mock_millis - ANCHOR_RECOVER_TIMEOUT_MS - 1000;
        int silences = consecutive_silences;
        loop();                                  // manageActivity corre, pero cede
        CHECK(!ESP.restarted, "m10: no MCU restart mid-A2A");
        CHECK(consecutive_silences == silences, "m10: no re-arm/re-init mid-A2A");
        CHECK(maint_stage == 1, "m10: exchange still owns the radio");
    }

    // ---- Case M11: secuencias de jitter NO rotacionales ----
    {
        bool en_rango = true;
        for (int r = 0; r < 200; r++) {
            int j = maintJitterMs(ID_PONG, r);
            if (j < 0 || j > (MAINT_JITTER_STEPS - 1) * 25) en_rango = false;
        }
        CHECK(en_rango, "m11: jitter within the slot budget");
        CHECK(maintJitterMs(5, 3) == maintJitterMs(5, 3), "m11: deterministic");
        // Propiedad del auditor, exhaustiva: para TODO par de anclas a != b
        // en 1..6 y TODO desfase de ronda d en 0..63, la diferencia de turno
        // j(a,r) - j(b,r-d) NO es constante en r (64 rondas): ninguna
        // combinacion de fases colisiona en todas las rondas. El caso
        // concreto del auditor era a=1, b=2, d=1 con la forma lineal vieja.
        bool persistente = false;
        for (int a = 1; a <= 6 && !persistente; a++)
            for (int b = 1; b <= 6 && !persistente; b++) {
                if (a == b) continue;
                for (int d = 0; d < 64 && !persistente; d++) {
                    int d0 = maintJitterMs(a, d) - maintJitterMs(b, 0);
                    bool constante = true;
                    for (int r = d + 1; r < d + 64; r++)
                        if (maintJitterMs(a, r) - maintJitterMs(b, r - d) != d0) {
                            constante = false;
                            break;
                        }
                    if (constante) persistente = true;
                }
            }
        CHECK(!persistente, "m11: no anchor pair/phase collides every round");
    }

    // ---- Case M11b: simulacion con fases y rondas independientes ----
    {
        // Dos anclas con epocas INDEPENDIENTES: rejillas de turnos desfasadas
        // E ms (barrido de +-2 ciclos en pasos de 25 ms). Cada una emite su
        // poll en t = r*ciclo + slot*250 + E + jitter(id, r); colision = dos
        // polls a <20 ms. Para TODO E, la fraccion de rondas con colision
        // debe ser baja (mezcla ~1/8, nunca el 100% de la forma lineal).
        const int CICLO = MAINT_NUM_IDS * MAINT_SLOT_MS;
        int peor = 0, E_peor = 0;
        for (int E = -2 * CICLO; E <= 2 * CICLO; E += 25) {
            int colisiones = 0, rondas = 64;
            for (int r = 0; r < rondas; r++) {
                long ta = (long)r * CICLO + 0 * MAINT_SLOT_MS + maintJitterMs(1, r);
                long tb = (long)r * CICLO + 1 * MAINT_SLOT_MS + E + maintJitterMs(2, r);
                if (labs(ta - tb) < 20) colisiones++;
            }
            if (colisiones > peor) { peor = colisiones; E_peor = E; }
        }
        CHECK(peor * 100 <= 30 * 64, "m11b: worst epoch offset collides <=30% of rounds");
        if (peor * 100 > 30 * 64)
            printf("    [m11b] peor E=%d ms con %d/64 colisiones\n", E_peor, peor);
    }

    // ---- Case M12: abortos de fin de turno contabilizados ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS;    // nuestro slot, turno armado
        loop();
        CHECK(maint_target == 1, "m12: turn armed");
        mock_millis = t0 + 5 * MAINT_SLOT_MS + 1; // el slot se acabo sin poll
        loop();
        CHECK(maint_abort == 1, "m12: unstarted turn counted as abort");
        CHECK(maint_target == 0 && maint_stage == 0, "m12: turn closed, radio free");
        // ahora a mitad de intercambio
        mock_millis = t0 + (6 + 4) * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 1) + 1; // ronda 1
        loop();
        CHECK(maint_stage == 1, "m12: round 1 exchange in flight");
        int rx_before_abort = DW3000.standardRX_calls;
        int clears_before_abort = DW3000.clearStatus_calls;
        mock_millis = t0 + (6 + 5) * MAINT_SLOT_MS + 1;  // slot de la ronda 1 acabado
        loop();
        CHECK(maint_abort == 2, "m12: mid-exchange slot overrun counted as abort");
        CHECK(maint_stage == 0, "m12: radio back to listening");
        CHECK(DW3000.standardRX_calls > rx_before_abort &&
              DW3000.clearStatus_calls > clears_before_abort,
              "m12: abandoned initiator exchange still clears and re-arms RX");
    }

    // ---- Case M12b: an armed turn can expire while the responder owns RX ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long end = maint_start_ms + ID_PONG * MAINT_SLOT_MS;
        mock_millis = end - MAINT_SLOT_MS;
        loop();                                  // turn armed, not transmitting
        mock_millis = end - 1;
        DW3000.inject({1, ID_PONG, 1, false, 2});
        handleStage0_AwaitRanging();             // responder accepts a poll
        CHECK(maint_target != 0 && maint_stage == 0 && curr_stage == 2,
              "m12b: turn pending while responder waits for final");
        mock_millis = end;
        DW3000.rx_timestamp = 3000000;
        DW3000.inject({1, ID_PONG, 3, false, 2});
        loop();
        CHECK(maint_abort == 1 && maint_target == 0,
              "m12b: expired turn still counted and closed");
        CHECK(DW3000.sendRTInfo_called && stats.successful_responses == 1,
              "m12b: slot overrun does not consume responder's pending final");
    }

    // ---- Case M13: al vencer la sesion el respondedor en vuelo queda intacto ----
    fresh(1000);
    maintStartSession(1);
    {
        mock_millis += 2 * MAINT_NUM_IDS * MAINT_SLOT_MS;  // rondas agotadas
        setStage(2);                          // respondedor a mitad de intercambio (sin timeout)
        loop();
        CHECK(!maint_active, "m13: session closed");
        CHECK(curr_stage == 2, "m13: responder exchange untouched at session end");
        CHECK(!ESP.restarted, "m13: no restart at session end");
    }


    // ---- Case ID1: coordinated identity echoed in response + RTInfo ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false, 2});       // poll from tag 2
    loop();
    CHECK(DW3000.tx_sender == 5 && DW3000.tx_dest == 2,
          "id1: response sender=anchor, dest=tag");
    DW3000.inject({1, 5, 3, false, 2});       // final from tag 2
    DW3000.rx_timestamp = 3000000;
    loop();
    CHECK(DW3000.sendRTInfo_called && DW3000.rtinfo_byte1 == 5 && DW3000.rtinfo_byte2 == 2,
          "id1: RTInfo byte1=anchor, byte2=tag");

    // ---- Case ID2: unknown sender class is not answered ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false, 0x55});    // neither tag, maint, nor legacy
    loop();
    CHECK(DW3000.sendFrame_calls == 0, "id2: no response to unknown sender");
    CHECK(stats.error_frames == 1 && curr_stage == 0, "id2: counted, listening");

    // ---- Case ID3: final from a different peer than the poll is dropped ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false, 1});       // poll from tag 1
    loop();
    DW3000.inject({1, 5, 3, false, 2});       // final from tag 2
    DW3000.rx_timestamp = 3000000;
    loop();
    CHECK(!DW3000.sendRTInfo_called, "id3: no RTInfo for mixed exchange");
    CHECK(curr_stage == 0 && stats.successful_responses == 0, "id3: dropped");

    // ---- Case ID4: maint foreign frame re-arms RX, real response still lands ----
    fresh(1000);
    maintStartSession(2);
    {
        unsigned long t0 = maint_start_ms;
        mock_millis = t0 + 4 * MAINT_SLOT_MS + maintJitterMs(ID_PONG, 0) + 1;
        loop();                                  // poll to anchor 1
        CHECK(DW3000.tx_sender == 0xA5 && DW3000.tx_dest == 1,
              "id4: maint poll sender=0xA0|own ID");
        int rx0 = DW3000.standardRX_calls;
        DW3000.inject({1, 5, 1, false, 1});      // foreign poll while waiting resp
        loop();
        CHECK(maint_stage == 1, "id4: still waiting after foreign frame");
        CHECK(DW3000.standardRX_calls > rx0, "id4: receiver re-armed");
        DW3000.rx_timestamp = 2100000;
        DW3000.inject({1, 0xA5, 2, false, 1});   // the real response
        loop();
        CHECK(maint_stage == 2, "id4: real response accepted after foreign frame");
    }

    // Serial framing: an oversized record or a NUL cannot become a
    // valid command just because the copied prefix looks valid.
    fresh(1000);
    Serial.injectInput(std::string("MAINT 2") + std::string(40, '1') + "x\n");
    while (Serial.available()) pollSerialCommands();
    CHECK(!maint_active, "serial: oversized frame ignored through newline");
    fresh(1000);
    Serial.injectInput(std::string("MAINT 2\0x\n", 10));
    pollSerialCommands();
    CHECK(!maint_active, "serial: embedded NUL cannot execute truncated prefix");
    fresh(1000);
    Serial.injectInput("MAI\rNT 2\n");
    pollSerialCommands();
    CHECK(!maint_active, "serial: interior CR does not glue a command together");
    fresh(1000);
    Serial.injectInput("MAINT 2\r");
    pollSerialCommands();
    CHECK(!maint_active, "serial: partial CRLF waits for newline");
    Serial.injectInput("\n");
    pollSerialCommands();
    CHECK(maint_active && maint_rounds == 2, "serial: following CRLF command works");
    Serial.injectInput(std::string("MAINTSTOP\0x\n", 12));
    pollSerialCommands();
    CHECK(maint_active, "serial: corrupt stop does not interrupt a session");
    Serial.injectInput("MAINTSTOP\n");
    pollSerialCommands();
    CHECK(!maint_active, "serial: following LF stop works");
    Serial.injectInput("MAINT 0000000002\n");
    pollSerialCommands();
    CHECK(maint_active && maint_rounds == 2, "serial: maximum fitting command works");

    printf(failures ? "\nANCHOR TESTS: %d FAILURES\n" : "\nANCHOR TESTS: ALL PASS\n", failures);
    return failures ? 1 : 0;
}
