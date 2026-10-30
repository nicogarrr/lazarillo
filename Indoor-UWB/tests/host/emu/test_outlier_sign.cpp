// [lote z2] Verifica que la cola impulsiva de net.h respeta outlier_p_pos.
// Defecto corregido: el emulador inyectaba outliers NLOS con signo 50/50,
// pero en los CSV reales 20251125 los outliers de ranging son casi todos
// POSITIVOS (29/34; 100% fuera de A3): el camino reflejado es mas largo.
// El signo importa: solo los errores positivos sistematicos alimentan el
// sesgo que la geometria de anclas proyecta en z.
// Banco: 2 radios, 1 enlace con p_outlier alto; clasifica residuos >0.2 m.
#include <cstdio>
#include <cmath>
#include "net.h"
using namespace net;

static void measure(double p_pos, double& frac_pos, int& n_out) {
  Channel ch(42);
  EmuRadio a, b;
  a.x = 0; a.y = 0; a.z = 2.5;
  b.x = 5; b.y = 0; b.z = 1.0;
  ch.addNode(&a); ch.addNode(&b);
  Link& L = ch.links[0][1];
  L.p_outlier = 0.5; L.outlier_sigma_m = 0.4; L.outlier_p_pos = p_pos;
  const double d = sqrt(25.0 + 2.25);
  const double tof = d / C_M_S / DTU_S;
  int pos = 0, neg = 0;
  // avance pequeno por iteracion: localNow envuelve a 40 bit (TS_MASK), hay
  // que quedarse muy por debajo de 2^40 DTU en toda la corrida
  for (int i = 0; i < 6000; i++) {
    ch.deliverUntil(ch.now + FRAME_AIRTIME_DTU + 1e6);  // drena y avanza el reloj del canal
    double t_tx = ch.now;
    Frame f; f.src = 0; f.dest = 1; f.stage = 0;
    ch.transmit(0, f, 0.0);
    ch.deliverUntil(t_tx + tof + FRAME_AIRTIME_DTU + 1e5);
    if (!b.has_frame) continue;
    double resid_m = ((double)b.t_rx_local - (t_tx + tof)) * DTU_S * C_M_S;
    if (fabs(resid_m) > 0.15) { resid_m > 0 ? pos++ : neg++; }
    b.has_frame = false;
  }
  n_out = pos + neg;
  frac_pos = n_out ? (double)pos / n_out : 0.0;
}

int main() {
  double fp; int n;
  bool ok = true;
  measure(1.0, fp, n);
  printf("p_pos=1.0 -> frac_pos=%.3f (n=%d)  esperado ~1.0 (NLOS real)\n", fp, n);
  ok &= (n > 500) && (fp > 0.95);
  measure(0.5, fp, n);
  printf("p_pos=0.5 -> frac_pos=%.3f (n=%d)  esperado ~0.5 (comportamiento anterior)\n", fp, n);
  ok &= (n > 500) && (fp > 0.35 && fp < 0.65);
  measure(0.0, fp, n);
  printf("p_pos=0.0 -> frac_pos=%.3f (n=%d)  esperado ~0.0\n", fp, n);
  ok &= (n > 500) && (fp < 0.05);
  printf("%s\n", ok ? "PASS" : "FAIL");
  return ok ? 0 : 1;
}
