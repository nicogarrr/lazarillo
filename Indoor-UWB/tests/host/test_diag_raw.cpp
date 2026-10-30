// readRawDiag() (diagnostico crudo opt-in) frente a las funciones REALES getSignalStrength/getFirstPathSignalStrength.
// Extraidas verbatim de DW3000.cpp/.h (diag_real.inc, diag_struct.inc); registros modelados (little-endian, 32 bit).
// [lectura de codigo + modelo simulado en host]; NO hardware. No toca la escala de RSSI ni el ranging.
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <map>
static std::map<int,uint8_t> MEM;
static uint32_t read(int base, int sub) { uint32_t v = 0; for (int i = 0; i < 4; i++) v |= (uint32_t)MEM[(base << 8) | (sub + i)] << (8 * i); return v; }
static void put(int base, int sub, uint32_t v) { for (int i = 0; i < 4; i++) MEM[(base << 8) | (sub + i)] = (v >> (8 * i)) & 0xFF; }
#include "diag_struct.inc"
struct DW3000Class_ {};
static double getSignalStrength(); static double getFirstPathSignalStrength(); static void readRawDiag(DW3000RawDiag*);
#include "diag_real.inc"
static int failures = 0;
#define CHECK(c, n) do { if (c) printf("PASS  %s\n", n); else { printf("FAIL  %s [%d]\n", n, __LINE__); failures++; } } while (0)
// dBm recalculado SOLO desde los campos crudos con la formula original
static double total_from_raw(const DW3000RawDiag& d) { return 10 * log10(((d.ip_diag1_raw & 0x1FF) * (1 << 21)) / pow(d.pac, 2)) + (6 * d.dgc) - 121.7; }
static double fp_from_raw(const DW3000RawDiag& d) { double a = d.f1 >> 2, b = d.f2 >> 2, c = d.f3 >> 2; return 10 * log10((pow(a, 2) + pow(b, 2) + pow(c, 2)) / pow(d.pac, 2)) + (6 * d.dgc) - 121.7; }
int main() {
    // bits basura por encima de cada mascara: deben desaparecer
    put(0x0C, 0x2C, 0xFFFFFE00u | 200); put(0x0C, 0x58, 0xFFFFF000u | 100); put(0x03, 0x60, (0xAu << 28) | 0x0FFFFFFFu);
    put(0x0C, 0x30, 0xFFC00000u | 4000); put(0x0C, 0x34, 0xFFC00000u | 3000); put(0x0C, 0x38, 0xFFC00000u | 2000);
    DW3000RawDiag d; readRawDiag(&d);
    CHECK(d.pac == 100, "mascara: pac = IP_DIAG_12[11:0]");
    CHECK(d.ip_diag1_raw == (0xFFFFFE00u | 200), "ip_diag1: palabra de 32 bits sin enmascarar (el ancho 17/19 bits depende de la revision)");
    CHECK(d.dgc == 2, "mascara: dgc = bits 30:28 (0xA<<28 -> 2)");
    CHECK(d.f1 == 4000 && d.f2 == 3000 && d.f3 == 2000, "mascara: F1/F2/F3 22 bits");
    CHECK(d.valid, "pac>0 -> valid");
    CHECK(std::fabs(total_from_raw(d) - getSignalStrength()) < 1e-9, "dBm total desde crudo == getSignalStrength real (escala intacta)");
    CHECK(std::fabs(fp_from_raw(d) - getFirstPathSignalStrength()) < 1e-9, "dBm first-path desde crudo == funcion real");
    put(0x0C, 0x58, 0); readRawDiag(&d);
    CHECK(!d.valid && d.pac == 0, "pac=0 -> valid=false (el dBm real devuelve -120, aqui se distingue)");
    CHECK(getSignalStrength() == -120.0 && getFirstPathSignalStrength() == -120.0, "pac=0: las funciones dBm siguen devolviendo -120");
    put(0x0C, 0x58, 0xFFF); put(0x0C, 0x2C, 0x1FF); put(0x03, 0x60, 7u << 28); put(0x0C, 0x30, 0x3FFFFF); readRawDiag(&d);
    CHECK(d.pac == 4095 && d.ip_diag1_raw == 0x1FF && d.dgc == 7 && d.f1 == 4194303, "extremos: pac 4095, dgc 7, f1 22 bits sin desbordar los tipos");
    // HALLAZGO (no se cambia): la funcion dBm de la lib enmascara IP_DIAG_1 a 9 bits; los campos de 17/19 bits se truncan.
    put(0x0C, 0x58, 100); put(0x0C, 0x2C, 0x00012345); put(0x03, 0x60, 0); readRawDiag(&d);
    CHECK(d.ip_diag1_raw == 0x12345, "ip_diag1 0x12345 (17 bits): el crudo lo conserva");
    CHECK(std::fabs(getSignalStrength() - (10 * log10(((0x12345 & 0x1FF) * (1 << 21)) / 10000.0) - 121.7)) < 1e-9, "getSignalStrength actual usa solo 0x12345&0x1FF = 0x145 (escala NO modificada; truncado documentado)");
    printf(failures ? "DIAG_RAW: FAIL\n" : "DIAG_RAW: ALL PASS\n"); return failures ? 1 : 0;
}
