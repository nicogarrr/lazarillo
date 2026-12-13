// Host mock of FreeRTOS: cooperative threads driven by the harness clock.
#pragma once
#include <atomic>
#include <thread>
#include <chrono>
#include <vector>
#include <string>
#include <cstring>
#include <utility>
typedef void* QueueHandle_t;
typedef void* SemaphoreHandle_t;
typedef void* TaskHandle_t;
typedef void (*TaskFunction_t)(void*);
typedef long BaseType_t;
#define pdPASS 1
#define pdFAIL 0
#define pdMS_TO_TICKS(ms) (ms)
#define pdTRUE 1
#define pdFALSE 0
// The harness flips this to make vTaskDelay throw MockYield out of task loops.
static std::atomic<bool> mock_run{true};
struct MockYield {};
// portMUX con exclusion REAL en host (std::mutex): los tests de concurrencia
// ejercitan la misma seccion critica que el spinlock del dispositivo.
#include <mutex>
struct portMUX_TYPE { std::mutex m; };
#define portMUX_INITIALIZER_UNLOCKED {}
inline void portENTER_CRITICAL(portMUX_TYPE* mux) { mux->m.lock(); }
inline void portEXIT_CRITICAL(portMUX_TYPE* mux) { mux->m.unlock(); }
