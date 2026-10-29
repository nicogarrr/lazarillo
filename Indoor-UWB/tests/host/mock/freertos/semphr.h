#pragma once
#include "FreeRTOS.h"
static bool mock_sem_fail = false; // harness: simulate a contended mutex
inline SemaphoreHandle_t xSemaphoreCreateMutex() { return (SemaphoreHandle_t)1; }
inline int xSemaphoreTake(SemaphoreHandle_t, unsigned long) { return mock_sem_fail ? pdFALSE : pdTRUE; }
inline void xSemaphoreGive(SemaphoreHandle_t) {}
