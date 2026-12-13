// Host mock of ESPAsyncWebServer: handler registry + captured responses.
#pragma once
#include "Arduino.h"
#include <functional>
#include <vector>
#define HTTP_GET 0
#define HTTP_POST 1
typedef int AwsEventType;
struct AsyncWebSocketClient {};
struct AsyncWebHeader {
    String _v;
    AsyncWebHeader(const char* v) : _v(v) {}
    const String& value() const { return _v; }
};
struct AsyncWebServerRequest {
    int code = 0;
    std::string ctype;
    std::string body;
    void* _tempObject = nullptr;  // como la lib real: estado por peticion del handler de body
    std::vector<std::pair<std::string, AsyncWebHeader*>> headers;
    ~AsyncWebServerRequest() { for (auto& h : headers) delete h.second; }
    void send(int c, const char* t, const uint8_t* d, size_t n) { code=c; ctype=t; body.assign((const char*)d, n); }
    void send(int c, const char* t, const char* s) { code=c; ctype=t; body=s; }
    void send_P(int c, const char* t, const char* s) { code=c; ctype=t; body=s; }
    void setHeader(const char* n, const char* v) { headers.emplace_back(n, new AsyncWebHeader(v)); }
    void onDisconnect(std::function<void()>) {}
    bool hasHeader(const char* n) const { for (auto& h : headers) if (h.first == n) return true; return false; }
    const AsyncWebHeader* getHeader(const char* n) const { for (auto& h : headers) if (h.first == n) return h.second; return nullptr; }
};
struct AsyncWebSocket {
    AsyncWebSocket(const char*) {}
    void onEvent(std::function<void(AsyncWebSocket*, AsyncWebSocketClient*, AwsEventType, void*, uint8_t*, size_t)>) {}
    int client_count = 0;
    int count() { return client_count; }
    std::vector<std::string> sent;
    // ESP Async WebServer 3.12.1: el resultado es de encolado, no de entrega.
    enum SendStatus { DISCARDED, ENQUEUED, PARTIALLY_ENQUEUED };
    SendStatus next_status = ENQUEUED;
    SendStatus textAll(const char* s, size_t n) {
        const SendStatus status = next_status;
        next_status = ENQUEUED;
        if (status != DISCARDED) sent.emplace_back(s, n);
        return status;
    }
    SendStatus textAll(const char* s) { return textAll(s, strlen(s)); }
    void cleanupClients() {}
};
struct AsyncWebServer {
    AsyncWebServer(int) {}
    struct Handler { std::string path; int method; std::function<void(AsyncWebServerRequest*)> fn; };
    std::vector<Handler> handlers;
    void on(const char* p, int m, std::function<void(AsyncWebServerRequest*)> f) { handlers.push_back({p, m, f}); }
    // Sobrecarga con handler de body (upload = NULL en el sketch): el mock
    // registra el handler de body para que el harness pueda invocarlo.
    struct BodyHandler { std::string path; std::function<void(AsyncWebServerRequest*, uint8_t*, size_t, size_t, size_t)> fn; };
    std::vector<BodyHandler> bodyHandlers;
    void on(const char* p, int m,
            std::function<void(AsyncWebServerRequest*)> f,
            std::function<void(AsyncWebServerRequest*, const String&, size_t, uint8_t*, size_t, bool)>,
            std::function<void(AsyncWebServerRequest*, uint8_t*, size_t, size_t, size_t)> bodyFn) {
        handlers.push_back({p, m, f});
        if (bodyFn) bodyHandlers.push_back({p, bodyFn});
    }
    void addHandler(AsyncWebSocket*) {}
    void begin() {}
};
