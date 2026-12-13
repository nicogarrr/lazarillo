#pragma once
#include "FreeRTOS.h"
inline void vTaskDelay(unsigned long ticks) {
    if (!mock_run.load()) throw MockYield{};
    if (ticks) std::this_thread::sleep_for(std::chrono::microseconds(150 * ticks));
}
struct MockTaskReg { std::string name; TaskFunction_t fn; };
static std::vector<MockTaskReg> mock_tasks;
inline BaseType_t xTaskCreatePinnedToCore(TaskFunction_t fn, const char* name, uint32_t, void* param, uint32_t, void*, uint32_t) {
    mock_tasks.push_back({name, fn});
    return pdPASS;
}
inline unsigned long uxTaskGetStackHighWaterMark(void*) { return 4096; }
inline void vTaskDelete(void*) {}
