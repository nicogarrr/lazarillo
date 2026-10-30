// getSignalStrength()/getFirstPathSignalStrength() con PAC=0 devolvian +inf (division por 0): 6 de 14354
// filas de los CSV REALES uwb_ranging_*.csv traen "Signal_Power_dBm=inf" [MEDIDO en CSV real]. Que la causa sea PAC=0
// es HIPOTESIS (no hay hardware). Aqui, funciones extraidas verbatim de DW3000.cpp (rssi_real.inc) con un modelo
// de registros [SIMULADO host]. No cambia la escala del RSSI (la escala por revision de chip sigue diferida).
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <map>
static std::map<int,uint8_t> MEM;
static uint32_t read(int base, int sub) { uint32_t v = 0; for (int i = 0; i < 4; i++) v |= (uint32_t)MEM[(base << 8) | (sub + i)] << (8 * i); return v; }
static void put(int base, int sub, uint32_t v) { for (int i = 0; i < 4; i++) MEM[(base << 8) | (sub + i)] = (v >> (8 * i)) & 0xFF; }
static double getSignalStrength(); static double getFirstPathSignalStrength();
#include "rssi_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
int main() {
    put(0x0C, 0x2C, 200); put(0x0C, 0x30, 4000); put(0x0C, 0x34, 3000); put(0x0C, 0x38, 2000); put(0x03, 0x60, 2u << 28);
    put(0x0C, 0x58, 0);
    double t = getSignalStrength(), f = getFirstPathSignalStrength();
    CHECK(std::isfinite(t) && t == -120.0, "PAC=0: getSignalStrength finito = -120 (centinela)");
    CHECK(std::isfinite(f) && f == -120.0, "PAC=0: getFirstPathSignalStrength finito = -120");
    put(0x0C, 0x58, 100);
    double e = 10 * log10((200.0 * (1 << 21)) / 10000.0) + 12 - 121.7;
    CHECK(std::fabs(getSignalStrength() - e) < 1e-9, "PAC=100: valor identico a la formula original (sin cambio de escala)");
    double f1 = (4000 >> 2), f2 = (3000 >> 2), f3 = (2000 >> 2);
    double ef = 10 * log10((f1*f1 + f2*f2 + f3*f3) / 10000.0) + 12 - 121.7;
    CHECK(std::fabs(getFirstPathSignalStrength() - ef) < 1e-9, "PAC=100: primer camino identico a la formula original");
    printf(failures ? "RSSI_INF: FAIL\n" : "RSSI_INF: ALL PASS\n");
    return failures ? 1 : 0;
}
