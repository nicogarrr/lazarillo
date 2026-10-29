// Pins the DS-TWR ranging formula of the vendored DW3000 lib to the official
// asymmetric formula (Decawave/Qorvo APS013 fig.2 p.4,
// https://www.qorvo.com/products/d/da008448).
// History: the upstream Fhilb formula "corrected" the clock offset with a term
// (Da-Db)*clk whose sign was picked from Da>Db - no causal relation to the
// offset sign, so half the offset combinations were anti-corrected. Verbatim
// old code swept on host (+-10/20/40 ppm, replies 300-900 us): mean 600 mm,
// worst 7.2 m. This formula: mean 1.2 mm, worst 6 mm. [medido host]
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <cstring>
#include <string>
#include <initializer_list>

// ---- VERBATIM SNAPSHOT of DW3000Class::ds_processRTInfo (DW3000/src/DW3000.cpp).
// The tripwire check below fails the test if the lib drifts from this snapshot.
static int ds_processRTInfo_snapshot(int t_roundA, int t_replyA, int t_roundB, int t_replyB) {
    if (t_roundA < 0 || t_replyA < 0 || t_roundB < 0 || t_replyB < 0) return 0;
    long long num = (long long)t_roundA * t_roundB - (long long)t_replyA * t_replyB;
    long long den = (long long)t_roundA + t_roundB + t_replyA + t_replyB;
    if (den <= 0) return 0;
    return (int)(num / den);
}
// Independent reference, straight from APS013 (double math, no shared code).
static double aps013(double Ra, double Da, double Rb, double Db) {
    return (Ra * Rb - Da * Db) / (Ra + Rb + Da + Db);
}

static int failures = 0;
#define CHECK(cond, name) do { \
    if (cond) { printf("PASS  %s\n", name); } \
    else { printf("FAIL  %s  [%s:%d]\n", name, __FILE__, __LINE__); failures++; } \
} while (0)

int main() {
    // Tripwire: the vendored lib must still carry this exact formula line.
    {
        FILE* f = fopen("../../DW3000/src/DW3000.cpp", "rb");
        std::string src;
        if (f) { char buf[4096]; size_t n; while ((n = fread(buf, 1, sizeof buf, f)) > 0) src.append(buf, n); fclose(f); }
        CHECK(f != nullptr, "tripwire: lib source readable");
        CHECK(src.find("long long num = (long long)t_roundA * t_roundB - (long long)t_replyA * t_replyB;") != std::string::npos,
              "tripwire: lib ds_processRTInfo still carries the APS013 int64 formula");
    }

    const double TICKS_PER_S = 63.8976e9;
    const double M_PER_TICK = 299792458.0 / TICKS_PER_S;
    double worst = 0, sum = 0; int n = 0;
    bool snapshot_matches_reference = true;
    for (double tof_m : {1.0, 9.0, 30.0}) for (double da_us : {300.0, 600.0, 900.0})
    for (double db_us : {300.0, 600.0, 900.0}) for (double ep : {10e-6, 20e-6, 40e-6})
    for (int sa : {-1, 1}) for (int sb : {-1, 1}) {
        double eA = sa * ep, eB = sb * ep;
        double tof = tof_m / M_PER_TICK;
        double Ra = (2*tof + db_us*1e-6*TICKS_PER_S) * (1+eA);
        double Da = da_us*1e-6*TICKS_PER_S * (1+eA);
        double Rb = (2*tof + da_us*1e-6*TICKS_PER_S) * (1+eB);
        double Db = db_us*1e-6*TICKS_PER_S * (1+eB);
        // 32-bit deltas as the wire carries them (deltaTs40-bounded)
        int rA = (int)llround(Ra), pA = (int)llround(Da), rB = (int)llround(Rb), pB = (int)llround(Db);
        int got = ds_processRTInfo_snapshot(rA, pA, rB, pB);
        double ref = aps013(Ra, Da, Rb, Db);
        if (fabs(got - ref) > 2.0) snapshot_matches_reference = false; // int truncation + input quantization (llround to int32 deltas)
        double err = fabs(got - tof) * M_PER_TICK;
        if (err > worst) worst = err;
        sum += err; n++;
    }
    printf("sweep: n=%d (relojes +-10/20/40 ppm, replies 300/600/900 us, tof 1/9/30 m)\n", n);
    printf("       error medio %.3f mm, peor %.3f mm\n", sum/n*1000, worst*1000);
    CHECK(snapshot_matches_reference, "snapshot == APS013 (salvo truncamiento entero + cuantizacion de entrada, <=2 ticks)");
    CHECK(worst * 1000 < 10.0, "peor caso < 10 mm en el barrido completo");

    // Happy path: identical clocks -> the old (broken) formula and this one
    // gave the same value; the fix must not move distances on healthy radios.
    {
        double tof = 9.0 / M_PER_TICK;
        int rA = (int)llround(2*tof + 600e-6*TICKS_PER_S), pA = (int)llround(300e-6*TICKS_PER_S);
        int rB = (int)llround(2*tof + 300e-6*TICKS_PER_S), pB = (int)llround(600e-6*TICKS_PER_S);
        int got = ds_processRTInfo_snapshot(rA, pA, rB, pB);
        CHECK(fabs(got - tof) < 1.0, "happy path: relojes iguales -> tof exacto (1918 ticks)");
    }
    // Negative-input guards (corrupt/foreign frames can carry bit-31-set deltas)
    CHECK(ds_processRTInfo_snapshot(100, 100, -50, 100) == 0, "guardia: delta negativo -> 0 (implausible, contado como error)");
    CHECK(ds_processRTInfo_snapshot(20000000, 3000000, 19000000, 2500000) == 8370786LL, "guardia: entradas sanas no afectadas (tof = 8.37e6 ticks)");
    {
        FILE* f = fopen("../../DW3000/src/DW3000.cpp", "rb");
        std::string src;
        if (f) { char buf[4096]; size_t n; while ((n = fread(buf, 1, sizeof buf, f)) > 0) src.append(buf, n); fclose(f); }
        CHECK(src.find("if (t_roundA < 0 || t_replyA < 0 || t_roundB < 0 || t_replyB < 0) return 0;") != std::string::npos,
              "tripwire: ds_processRTInfo rechaza deltas negativos");
        CHECK(src.find("if (t_roundB < 0 || t_replyB < 0)") != std::string::npos,
              "tripwire: ds_sendRTInfo rechaza deltas negativos");
    }
    if (failures) { printf("RTINFO FORMULA: %d FAILURES\n", failures); return 1; }
    printf("RTINFO FORMULA: ALL PASS\n");
    return 0;
}
