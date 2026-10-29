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
    DW3000.inject({1, 5, 1, false});
    loop();
    DW3000.rx_timestamp = (1LL << 40) - 5;  // poll received just before wrap
    DW3000.tx_timestamp = 15;               // response sent just after wrap
    loop();                               // stage 1 computes t_replyB
    DW3000.inject({1, 5, 3, false});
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
    DW3000.inject({1, 5, 1, false});
    loop();
    DW3000.rx_timestamp = 2000000;         // rx AFTER tx: delta negativo
    DW3000.tx_timestamp = 1000000;
    loop();                                // stage 1 computes t_replyB -> reject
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

    // ---- Case 13: foreign frame in stage 2 -> cleanup via stage 4 ----
    fresh(1000);
    DW3000.inject({1, 5, 1, false});
    loop(); loop();
    DW3000.inject({1, 3, 3, false});       // final addressed to anchor 3
    loop();                                // stage 2 -> setStage(4)
    CHECK(curr_stage == 4, "foreign2: routed to cleanup");
    loop();                                // stage 4 -> reset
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

    printf(failures ? "\nANCHOR TESTS: %d FAILURES\n" : "\nANCHOR TESTS: ALL PASS\n", failures);
    return failures ? 1 : 0;
}
