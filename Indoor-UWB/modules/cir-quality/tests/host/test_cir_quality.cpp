// test_cir_quality.cpp - tests host de cir_quality.h con vectores CIR SINTETICOS.
// [SIMULADO]: los vectores LOS/NLOS son modelados (ruido gaussiano + picos
// gaussianos), no capturas reales del DW3000. Lo medido aqui es que el
// algoritmo propio detecta y puntua como esta especificado, y su coste.
#include <cstdio>
#include <cmath>
#include <chrono>
#include <random>
#include <vector>
#include "../../src/cir_quality.h"

static int fails = 0;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

// Modelo [SIMULADO]: ruido N(0, sigma_n) + picos gaussianos en muestras dadas.
static std::vector<double> synth_cir(size_t n, double sigma_n,
                                     const std::vector<std::pair<double,double>>& peaks,
                                     unsigned seed) {
    std::mt19937_64 rg(seed);
    std::normal_distribution<double> N(0, 1);
    std::vector<double> v(n);
    for (size_t i = 0; i < n; ++i) v[i] = std::fabs(sigma_n * N(rg));
    for (auto& [mu, amp] : peaks) {
        double w = 1.5;  // anchura tipica del pulso UWB en muestras del acumulador
        for (size_t i = 0; i < n; ++i) {
            double d = (double)i - mu;
            v[i] += amp * std::exp(-d * d / (2 * w * w));
        }
    }
    return v;
}

int main() {
    const size_t N = 1016;  // muestras del acumulador que lee dwt_readaccdata (6097 B / 6)
    // Caso LOS [SIMULADO]: primer camino fuerte y temprano, multicamino debil.
    auto los = synth_cir(N, 5.0, {{748.0, 1000.0}, {770.0, 250.0}, {820.0, 120.0}}, 42);
    // Caso NLOS [SIMULADO]: primer camino atenuado; pico tardio mas fuerte; cola larga.
    auto nlos = synth_cir(N, 5.0, {{748.0, 140.0}, {781.0, 900.0}, {800.0, 700.0}, {850.0, 300.0}}, 43);
    // Caso ruido puro [SIMULADO].
    auto noise = synth_cir(N, 5.0, {}, 44);

    cirq::Features fl = cirq::analyze(los.data(), N);
    cirq::Features fn = cirq::analyze(nlos.data(), N);
    cirq::Features fz = cirq::analyze(noise.data(), N);

    printf("[SIMULADO] LOS : fp=%.0f fp/peak=%.2f rise=%.0f spread=%.1f score=%.3f conf=%d\n",
           fl.fp_index, fl.fp_to_peak, fl.rise, fl.delay_spread, fl.nlos_score, (int)fl.confident);
    printf("[SIMULADO] NLOS: fp=%.0f fp/peak=%.2f rise=%.0f spread=%.1f score=%.3f conf=%d\n",
           fn.fp_index, fn.fp_to_peak, fn.rise, fn.delay_spread, fn.nlos_score, (int)fn.confident);
    printf("[SIMULADO] ruido: confident=%d (esperado 0)\n", (int)fz.confident);

    CHECK(fl.confident, "LOS debe ser confident");
    CHECK(fl.fp_index >= 743.0 && fl.fp_index <= 750.0, "LOS fp_index %.1f fuera de [743,750]", fl.fp_index);
    CHECK(fl.nlos_score < 0.30, "LOS score %.3f debe ser < 0.30", fl.nlos_score);
    CHECK(fn.confident, "NLOS debe ser confident");
    CHECK(fn.fp_index >= 743.0 && fn.fp_index <= 750.0, "NLOS fp_index %.1f fuera de [743,750]", fn.fp_index);
    CHECK(fn.fp_to_peak < 0.5, "NLOS fp/peak %.2f debe ser < 0.5", fn.fp_to_peak);
    CHECK(fn.nlos_score > 0.60, "NLOS score %.3f debe ser > 0.60", fn.nlos_score);
    CHECK(fn.delay_spread > fl.delay_spread, "NLOS spread %.1f debe superar LOS %.1f", fn.delay_spread, fl.delay_spread);
    CHECK(!fz.confident, "ruido puro no debe ser confident");

    // Sugerencia de fp desde registros (ipatovFpIndex>>6) debe respetarse.
    cirq::Features fh = cirq::analyze(nlos.data(), N, 748.0);
    CHECK(std::fabs(fh.fp_index - 748.0) < 0.5, "fp_hint no respetado: %.1f", fh.fp_index);

    // Diag solo-registros [SIMULADO]: LOS simetrico vs NLOS asimetrico.
    cirq::Diag dl{748u << 6, 3000, 3500, 2900, 5000, (749u << 21) | 100000, true};
    cirq::Diag dn{748u << 6, 200, 700, 1200, 5000, (781u << 21) | 100000, true};
    double sl = cirq::score_from_diag(dl), sn = cirq::score_from_diag(dn);
    printf("[SIMULADO] score_from_diag LOS=%.3f NLOS=%.3f\n", sl, sn);
    CHECK(sl < 0.35, "diag LOS %.3f debe ser < 0.35", sl);
    CHECK(sn > 0.65, "diag NLOS %.3f debe ser > 0.65", sn);

    // Coste [MEDIDO en host]: 10k analisis de vectores de 1016 muestras.
    auto t0 = std::chrono::steady_clock::now();
    double acc = 0;
    for (int k = 0; k < 10000; ++k) acc += cirq::analyze(los.data(), N).nlos_score;
    auto t1 = std::chrono::steady_clock::now();
    double us = std::chrono::duration<double, std::micro>(t1 - t0).count() / 10000.0;
    printf("[MEDIDO host] analyze(): %.2f us por vector de %zu muestras (acc=%.1f)\n", us, N, acc);
    CHECK(us < 500.0, "analyze demasiado lento: %.1f us", us);

    if (fails == 0) printf("OK: todos los checks de cir_quality pasan\n");
    return fails ? 1 : 0;
}
// Merge audit range/numeric guards exercised before main by static initializer.
namespace { struct GuardAudit {GuardAudit(){double mag[32]={};
 if(cirq::analyze(mag,32,1000).confident)std::abort();
 mag[0]=NAN;if(cirq::analyze(mag,32).confident)std::abort();
}} guardAudit; }
