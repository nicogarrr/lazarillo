#pragma once
#include "FreeRTOS.h"
struct MockQueue { std::vector<char> buf; bool has = false; size_t elem; };
inline QueueHandle_t xQueueCreate(unsigned long, size_t elem) { MockQueue* mq = new MockQueue{{}, false, elem}; mq->buf.resize(elem); return mq; }
inline int xQueueOverwrite(QueueHandle_t q, const void* item) {
    MockQueue* mq = (MockQueue*)q; memcpy(mq->buf.data(), item, mq->elem); mq->has = true; return pdTRUE;
}
inline int xQueueReceive(QueueHandle_t q, void* out, unsigned long ticks) {
    MockQueue* mq = (MockQueue*)q;
    unsigned long deadline = mock_millis + ticks;
    while (!mq->has) {
        if (!mock_run.load()) throw MockYield{};
        if (mock_millis >= deadline) return pdFALSE;
        std::this_thread::sleep_for(std::chrono::microseconds(100));
    }
    memcpy(out, mq->buf.data(), mq->elem); mq->has = false; return pdTRUE;
}
