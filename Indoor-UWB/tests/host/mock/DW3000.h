// Scriptable DW3000 mock: the test queues the frames the radio "receives" and
// inspects what the sketch sent. Models the real library semantics used by the
// sketches: receivedFrameSucc() keeps returning the current frame until
// clearSystemStatus() consumes it; ds_sendFrame/RTInfo record their arguments.
#pragma once
#include "Arduino.h"
#include <vector>
#include <thread>
#include "freertos/FreeRTOS.h"
#include <chrono>

struct MockFrame {
    int status;   // 0 = nothing, 1 = ok, 2 = rx error
    int dest;     // destination ID byte
    int stage;    // ds stage bits
    bool error;   // mode == 7 (error frame)
    int sender = 0; // byte 0x12:0x01, what getSenderID() reads (RT report: anchor ID)
};

struct DW3000RawDiag { uint32_t ip_diag1_raw; uint16_t pac; uint8_t dgc; uint32_t f1, f2, f3; bool valid; }; // espejo de DW3000.h

struct MockDW3000Class {
    // On the real chip clearSystemStatus() clears the STATUS flags; the
    // received frame bytes stay readable in the RX buffer. So: `pending` is
    // the status flag, `current` is the RX buffer content.
    int pending = 0;
    MockFrame current{0, 0, 0, false};
    void inject(MockFrame f) { current = f; pending = f.status; }

    // observability
    int sendFrame_calls = 0;
    int last_sent_stage = -1;
    bool send_ok = true;            // set false to simulate TX never completing
    bool sendRTInfo_ok = true;        // idem for the final RTInfo frame
    bool sendRTInfo_called = false;
    int last_t_roundB = -1, last_t_replyB = -1;
    int standardRX_calls = 0;
    int clearStatus_calls = 0;
    int softReset_calls = 0;
    int init_calls = 0;
    int errorFrames_sent = 0;
    long long rx_timestamp = 1000000;
    long long tx_timestamp = 2000000;
    bool spi_ok = true;
    int channel_set = -1, preamble_set = -1;

    void begin() {}
    void hardReset() {}
    void softReset() { softReset_calls++; }
    bool init() { init_calls++; return idle_ok; } // mirrors the bounded real init: false when the chip never idles
    void setupGPIO() {}
    void configureAsTX() {}
    bool idle_ok = true;
    bool checkForIDLE() { return idle_ok; }
    bool checkSPI() { return spi_ok; }
    void setChannel(uint8_t c) { channel_set = c; }
    void setPreambleCode(uint8_t p) { preamble_set = p; }
    void setDestinationID(int d) { tx_dest = d; }
    void setSenderID(int d) { tx_sender = d; }

    void clearSystemStatus() { clearStatus_calls++; pending = 0; }
    void standardRX() { standardRX_calls++; }
    int receivedFrameSucc() {
        if (tag_mode) {
            if (!mock_run.load()) throw MockYield{}; // let the harness stop a mid-exchange task
            std::this_thread::sleep_for(std::chrono::microseconds(50)); // no busy-spin on the radio
        }
        if (tag_mode && tag_resp_pending && mock_millis >= tag_resp_at) {
            tag_resp_pending = false; delivered++;
            current.status = 1; current.dest = tag_resp_dest; current.stage = tag_resp_stage; current.error = tag_resp_err;
            // Coordinated identity (anchor.ino + uwb_tag.ino): both the
            // stage-2 response and the stage-4 report carry sender = anchor
            // ID and destination = the peer that polled (this tag).
            current.sender = cur_anchor;
            pending = 1;
        }
        return pending;
    }
    bool ds_isErrorFrame() { return current.error; }
    int ds_getStage() { return current.stage; }
    int getDestinationID() { return current.dest; }
    int getSenderID() { return current.sender; }
    void ds_sendErrorFrame() { errorFrames_sent++; }
    bool ds_sendFrame(int stage) {
        sendFrame_calls++; last_sent_stage = stage;
        if (tx_fail_next > 0) { tx_fail_next--; tx_fails_simulated++; return false; } // chip wedged: TX never completes (issue #16)
        if (stage == 3 && fail_next_final) { fail_next_final = false; tx_fails_simulated++; return false; }
        if (tag_mode && send_ok) {
            if (stage == 1) { // poll -> anchor response addressed back to this tag
                cur_anchor = tx_dest; polls[cur_anchor]++;
                TagAnchor& a = tag_script[cur_anchor];
                if (a.respond) tag_schedule(2, tx_sender, a.err, 0);
            } else if (stage == 3) { // final -> RT info addressed back to this tag
                TagAnchor& a = tag_script[cur_anchor];
                if (a.respond) tag_schedule(4, tx_sender, a.err || a.err_rtinfo, 0);
            }
        }
        return send_ok;
    }
    bool ds_sendRTInfo(int a, int b) {
        sendRTInfo_called = true; last_t_roundB = a; last_t_replyB = b;
        // Wire bytes ds_sendRTInfo writes: 0x01 = destination var (anchor ID),
        // 0x02 = sender var (peer ID). Recorded so tests can assert identity.
        rtinfo_byte1 = tx_dest; rtinfo_byte2 = tx_sender;
        return sendRTInfo_ok;
    }
    unsigned long long readRXTimestamp() { if (tag_mode) { tag_ts += tag_ts_absurd ? -5000000 : 100000; return (unsigned long long)tag_ts; } return (unsigned long long)rx_timestamp; }
    unsigned long long readTXTimestamp() { if (tag_mode) { tag_ts += 100000; return (unsigned long long)tag_ts; } return (unsigned long long)tx_timestamp; }
    // tag-only API surface
    void setDestinationID_tagmode() {}
    // RX buffer model: anchor.ino reads the whole header in ONE 32-bit read
    // of 0x12:0x00 (byte0 mode, byte1 sender, byte2 dest, byte3 stage) and
    // the RTInfo deltas at 0x12:0x04/0x08. Returning a constant here (the
    // old mock) made every injected frame parse as garbage and broke 34
    // anchor host checks when the single-read header landed.
    int rtinfo_wire_roundB = 50000, rtinfo_wire_replyB = 50000;
    int rtinfo_byte1 = -1, rtinfo_byte2 = -1;
    int read(int base, int sub) {
        if (base != 0x12) return 50000;
        if (sub == 0x00) {
            int mode = current.error ? 7 : 1;
            return (int)(((uint32_t)(current.stage & 0x7) << 24)
                       | ((uint32_t)(current.dest & 0xFF) << 16)
                       | ((uint32_t)(current.sender & 0xFF) << 8)
                       | (uint32_t)mode);
        }
        if (sub == 0x01) return current.sender & 0xFF;
        if (sub == 0x02) return current.dest & 0xFF;
        if (sub == 0x03) return current.stage & 0x7;
        if (sub == 0x04) return rtinfo_wire_roundB;
        if (sub == 0x08) return rtinfo_wire_replyB;
        return 50000;
    }
    int getRawClockOffset() { return 0; }
    int ds_processRTInfo(int, int, int, int, int) { return (int)(tag_script[cur_anchor].distance_m * 100.0f); }
    float convertToCM(int x) { return (float)x; } // distance = value/100 m (tag mode)
    float getSignalStrength() { return tag_script[cur_anchor].rssi; }
    float getFirstPathSignalStrength() { return tag_script[cur_anchor].fp; }
    void readRawDiag(DW3000RawDiag* d) { const TagAnchor& a = tag_script[cur_anchor]; d->ip_diag1_raw = a.cir; d->pac = a.pac; d->dgc = a.dgc; d->f1 = a.f1; d->f2 = a.f2; d->f3 = a.f3; d->valid = a.pac != 0; }


    // ---- tag-side scripting (full-sketch harness; anchor tests untouched) ----
    bool tag_mode = false;
    struct TagAnchor { bool respond = true; float distance_m = 2.0f; float rssi = -60.0f; float fp = -63.0f; bool err = false; bool err_rtinfo = false; uint32_t cir = 200, pac = 100; uint8_t dgc = 2; uint32_t f1 = 4000, f2 = 3000, f3 = 2000; };
    TagAnchor tag_script[9];       // indexed by anchor ID (1..NUM_ANCHORS)
    int tx_dest = -1;              // setDestinationID records here
    int tx_sender = 0;             // setSenderID records here
    int cur_anchor = 0;            // anchor of the in-flight exchange
    bool tag_resp_pending = false;
    unsigned long tag_resp_at = 0;
    int tag_resp_stage = 0, tag_resp_dest = 0; bool tag_resp_err = false;
    long long tag_ts = 0;          // monotonic timestamp source (tag mode)
    int tx_fail_next = 0;          // next N ds_sendFrame calls fail (wedged chip, issue #16)
    bool fail_next_final = false;  // the next stage-3 (FINAL) TX fails
    int tx_fails_simulated = 0;
    bool tag_ts_absurd = false;    // next timestamps go backwards (deltaTs40 must drop the exchange)
    int polls[9] = {0}; int delivered = 0;
    void tag_schedule(int stage, int dest, bool err, unsigned long delay_ms) {
        tag_resp_pending = true; tag_resp_at = mock_millis + delay_ms;
        tag_resp_stage = stage; tag_resp_dest = dest; tag_resp_err = err;
    }
    void reset() { *this = MockDW3000Class(); }
};
static MockDW3000Class DW3000;
typedef uint8_t uint8_t_alias; // no-op
#define CHANNEL_5 0x0
#define CHANNEL_9 0x1
