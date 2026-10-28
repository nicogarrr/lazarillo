// Host mock of Arduino's SPI header (the sketch includes <SPI.h>).
#pragma once
#include "Arduino.h"

struct MockSPI {
    long frequency = 1000000; // ESP32 Arduino default
    void begin() {}
    void setFrequency(long f) { frequency = f; }
};
static MockSPI SPI;
