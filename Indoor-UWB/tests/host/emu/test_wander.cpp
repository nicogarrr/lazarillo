// test_wander.cpp - pruebas del wander de reloj (net.h ClockWander). [simulado/host]
// Cubre: OFF=sin efecto, decaimiento exponencial, integral de fase, varianza del
// paseo aleatorio, cableado en EmuRadio::localNow/effective_ppm.
// NO cubre: ajuste a hardware real (no hay), ruido flicker (no implementado).
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include "net.h"
using namespace net;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FALLO: " __VA_ARGS__); printf("\n"); } else { printf("OK: " __VA_ARGS__); printf("\n"); } } while (0)

static void setenv_(const char* k, const char* v) { setenv(k, v, 1); }

int main() {
  // 1) OFF por defecto
  unsetenv("UWB_WANDER");
  { ClockWander w; w.init(1); w.advance(1e9); w.advance(2e12);
    CHECK(!w.on && w.phase_dtu == 0 && w.cur_ppm == 0, "OFF: sin fase ni deriva"); }
  // 2) exponencial
  setenv_("UWB_WANDER", "1"); setenv_("UWB_WANDER_NU0_PPM", "-2"); setenv_("UWB_WANDER_NUINF_PPM", "2");
  setenv_("UWB_WANDER_TAU_S", "300"); setenv_("UWB_WANDER_RW_PPM_SQRTS", "0");
  { ClockWander w; w.init(1);
    double v0 = w.ppm_det(0), vt = w.ppm_det(300), vinf = w.ppm_det(1e6);
    CHECK(std::fabs(v0 + 2) < 1e-12 && std::fabs(vinf - 2) < 1e-6, "nu(0)=-2, nu(inf)=2 ppm");
    CHECK(std::fabs(vt - (2 + (-4) * std::exp(-1.0))) < 1e-12, "nu(tau)=ninf+(nu0-ninf)/e");
    // 3) integral de fase vs analitica, RW=0
    double T = 600, step = 1e-3 / DTU_S, t = 0;
    for (int i = 0; i <= 600000; i++) { w.advance(t); t += step; }
    double ana_ppm_s = 2.0 * T + (-4.0) * 300.0 * (1 - std::exp(-T / 300.0)); // int ppm dt (ppm*s)
    double got = w.phase_dtu * DTU_S / 1e-6;                                   // ppm*s
    CHECK(std::fabs(got - ana_ppm_s) / std::fabs(ana_ppm_s) < 0.01, "fase integrada %.2f vs analitica %.2f ppm*s", got, ana_ppm_s); }
  // 4) varianza RW: Var(rw(T)) = sigma^2 T
  setenv_("UWB_WANDER_NU0_PPM", "0"); setenv_("UWB_WANDER_NUINF_PPM", "0"); setenv_("UWB_WANDER_RW_PPM_SQRTS", "0.5");
  { const int N = 400; double s2 = 0, T = 60;
    for (int n = 0; n < N; n++) { ClockWander w; w.init(n + 10); double t = 0, step = 5e-3 / DTU_S;
      for (int i = 0; i <= 12000; i++) { w.advance(t); t += step; } s2 += w.rw * w.rw; }
    double var = s2 / N, exp_var = 0.25 * T;
    CHECK(std::fabs(var / exp_var - 1) < 0.25, "var RW %.2f vs sigma^2*T %.2f (N=%d)", var, exp_var, N); }
  // 5) cableado en EmuRadio
  setenv_("UWB_WANDER_NU0_PPM", "10"); setenv_("UWB_WANDER_NUINF_PPM", "10"); setenv_("UWB_WANDER_RW_PPM_SQRTS", "0");
  { Channel ch(1); EmuRadio a; ch.addNode(&a);
    double t1 = 0.5 / DTU_S, t2 = 1.5 / DTU_S;
    a.localNow(t1); uint64_t l2 = a.localNow(t2);
    double expect = t2 + 10e-6 * (t2 - t1);      // fase de 10 ppm durante 1 s
    CHECK(std::fabs((double)l2 - expect) / (t2 * 1e-6) < 0.05, "localNow incluye fase de wander (diff %.0f DTU, esperada ~%.0f)", (double)l2 - t2, 10e-6 * (t2 - t1));
    CHECK(std::fabs(a.effective_ppm() - 10.0) < 1e-9, "effective_ppm=clk_ppm+deriva (%.3f)", a.effective_ppm()); }
  unsetenv("UWB_WANDER");
  { Channel ch(1); EmuRadio a; ch.addNode(&a); a.localNow(1e9); uint64_t l = a.localNow(2e9);
    CHECK(l == (uint64_t)llround(2e9) && a.effective_ppm() == 0.0, "OFF en EmuRadio: localNow identico al modelo previo"); }
  printf(fails ? "WANDER TESTS: %d FALLOS\n" : "WANDER TESTS: TODOS OK\n", fails);
  return fails ? 1 : 0;
}
