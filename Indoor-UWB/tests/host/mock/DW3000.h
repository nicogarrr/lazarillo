// Scriptable DW3000 mock: the test queues the frames the radio "receives" and
// inspects what the sketch sent. Models the real library semantics used by the
// sketches: receivedFrameSucc() keeps returning the current frame until
// clearSystemStatus() consumes it; ds_sendFrame/RTInfo record their arguments.
#pragma once
#include "Arduino.h"
#include <vector>

struct MockFrame {
    int status;   // 0 = nothing, 1 = ok, 2 = rx error
    int dest;     // destination ID byte
    int stage;    // ds stage bits
    bool error;   // mode == 7 (error frame)
};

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
    void init() { init_calls++; }
    void setupGPIO() {}
    void configureAsTX() {}
    bool idle_ok = true;
    bool checkForIDLE() { return idle_ok; }
    bool checkSPI() { return spi_ok; }
    void setChannel(uint8_t c) { channel_set = c; }
    void setPreambleCode(uint8_t p) { preamble_set = p; }
    void setDestinationID(int) {}

    void clearSystemStatus() { clearStatus_calls++; pending = 0; }
    void standardRX() { standardRX_calls++; }
    int receivedFrameSucc() { return pending; }
    bool ds_isErrorFrame() { return current.error; }
    int ds_getStage() { return current.stage; }
    int getDestinationID() { return current.dest; }
    int getSenderID() { return 0; }
    void ds_sendErrorFrame() { errorFrames_sent++; }
    bool ds_sendFrame(int stage) { sendFrame_calls++; last_sent_stage = stage; return send_ok; }
    bool ds_sendRTInfo(int a, int b) { sendRTInfo_called = true; last_t_roundB = a; last_t_replyB = b; return sendRTInfo_ok; }
    unsigned long long readRXTimestamp() { return (unsigned long long)rx_timestamp; }
    unsigned long long readTXTimestamp() { return (unsigned long long)tx_timestamp; }

    void reset() { *this = MockDW3000Class(); }
};
static MockDW3000Class DW3000;
typedef uint8_t uint8_t_alias; // no-op
#define CHANNEL_5 0x0
#define CHANNEL_9 0x1
