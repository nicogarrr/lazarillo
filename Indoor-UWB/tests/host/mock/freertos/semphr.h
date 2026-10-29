#pragma once
#include "FreeRTOS.h"
inline SemaphoreHandle_t xSemaphoreCreateMutex() { return (SemaphoreHandle_t)1; }
inline int xSemaphoreTake(SemaphoreHandle_t, unsigned long) { return pdTRUE; }
inline void xSemaphoreGive(SemaphoreHandle_t) {}
