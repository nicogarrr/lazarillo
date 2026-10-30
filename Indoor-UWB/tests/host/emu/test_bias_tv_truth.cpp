// test_bias_tv_truth.cpp - igualdad exacta del bias por tiempo, direccion y numero
// de nodos, y de la verdad exportada (UWB_TVBIAS_TRUTH) frente a la especificacion
// cerrada. La fase es 2*pi*tv_anchor/6, estable por enlace/ancla. [simulado/host]
#include "net.h"
#include <cstring>
#include <string>
#include <unistd.h>
using namespace net;
static int fails = 0, runs = 0;
#define EXPECT(c, msg) do { runs++; if (!(c)) { fails++; printf("FAIL: %s\n", msg); } } while (0)

static std::string read_all(const char* p) {
  FILE* f = fopen(p, "r"); if (!f) return "";
  std::string s; char b[512]; size_t n;
  while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n);
  fclose(f); return s;
}
static double spec(double amp, double P, double t, int a) {
  return amp * sin(2.0 * M_PI * t / P + 2.0 * M_PI * a / 6.0);
}
static std::string sline(double t, int a, double bias) {
  char b[96]; snprintf(b, sizeof b, "S %.17g %d %.17g\n", t, a, bias); return b;
}
// 6 anclas + ntag tags; bias estatico y tv_anchor en links[tag0][i] (direccion del bias_m)
static void build(Channel& ch, EmuRadio* r, int ntag) {
  for (int i = 0; i < 6; i++) { r[i].x = 5.0 * (i % 3); r[i].y = 5.0 * (i / 3); r[i].z = 2.5; ch.addNode(&r[i]); }
  for (int t = 0; t < ntag; t++) { EmuRadio& g = r[6 + t]; g.x = 3.9; g.y = 2.0; g.z = 1.2; ch.addNode(&g); }
  for (int i = 0; i < 6; i++) { ch.links[6][i].bias_m = 0.05 * (i - 2); ch.links[6][i].tv_anchor = i; ch.links[6][i].tv_export = true; ch.links[i][6].tv_anchor = i; }
}
static void tx(Channel& ch, int src, double t_s) {
  ch.now = t_s / DTU_S;
  Frame f; f.src = src; f.dest = 7; f.stage = 0;
  ch.transmit(src, f, 0.0);
}
static size_t count_s(const std::string& s) {
  size_t n = 0, p = 0; while ((p = s.find("\nS ", p)) != std::string::npos) { n++; p += 3; }
  if (s.compare(0, 2, "S ") == 0) n++;
  return n;
}
int main() {
  const char* path = "/tmp/tvbias_truth_test.txt";
  remove(path);
  const double amp = 0.15, P = 40.0;

  // 1) OFF por defecto: sin env no hay deriva ni sidecar (bit-identico)
  { Channel ch(7); EmuRadio r[7]; build(ch, r, 1); tx(ch, 6, 30.0); }
  EXPECT(access(path, F_OK) != 0, "OFF: sin env no se crea sidecar");

  // 2) validacion fail-closed de la configuracion
  TvBiasCfg c; char err[200];
  setenv("UWB_TVBIAS_AMP_M", "abc", 1); EXPECT(!tvbias_cfg(&c, err, sizeof err), "amp no numerica rechazada");
  setenv("UWB_TVBIAS_AMP_M", "-0.1", 1); EXPECT(!tvbias_cfg(&c, err, sizeof err), "amp negativa rechazada");
  setenv("UWB_TVBIAS_AMP_M", "0.15", 1); setenv("UWB_TVBIAS_PERIOD_S", "0", 1);
  EXPECT(!tvbias_cfg(&c, err, sizeof err), "periodo 0 rechazado");
  setenv("UWB_TVBIAS_PERIOD_S", "40", 1); setenv("UWB_TVBIAS_TRUTH", "", 1);
  EXPECT(!tvbias_cfg(&c, err, sizeof err), "truth vacio rechazado");
  setenv("UWB_TVBIAS_TRUTH", path, 1);
  EXPECT(tvbias_cfg(&c, err, sizeof err) && c.amp == 0.15 && c.period == 40.0, "config valida aceptada");

  // 3) 7 nodos: muestras por ancla, igualdad exacta con la especificacion cerrada
  Channel ch7(7); EmuRadio r7[7]; build(ch7, r7, 1);
  tx(ch7, 6, 30.0);
  std::string s7_30 = read_all(path);
  EXPECT(s7_30.find("# TVBIAS_TRUTH v1 amp_m=") != std::string::npos, "cabecera de especificacion presente");
  for (int a = 0; a < 6; a++) {
    double b = 0.05 * (a - 2) + spec(amp, P, 30.0, a); // bias_m + deriva, mismo orden de suma que net.h
    EXPECT(s7_30.find(sline(30, a, b)) != std::string::npos, "muestra exacta t=30 ancla");
  }

  // 4) tiempo: misma (ancla, decima de segundo) no se duplica; decima siguiente escribe una vez
  tx(ch7, 6, 30.04);
  EXPECT(count_s(read_all(path)) == 6, "dedup: mismo segundo no duplica muestras");
  tx(ch7, 6, 31.0);
  std::string s7_31 = read_all(path);
  EXPECT(count_s(s7_31) == 12, "segundo siguiente: una muestra por ancla");
  for (int a = 0; a < 6; a++) {
    double b = 0.05 * (a - 2) + spec(amp, P, 31.0, a);
    EXPECT(s7_31.find(sline(31, a, b)) != std::string::npos, "muestra exacta t=31 ancla");
  }

  // Igualdad EXACTA del delta en ambas direcciones, en 6/7/12 nodos y varios tiempos.
  for (int nn : {6, 7, 12}) {
    Channel ch(42); EmuRadio rr[12];
    for (int i = 0; i < nn; ++i) ch.addNode(&rr[i]);
    for (int a = 0; a < 5; ++a) {
      ch.links[nn-1][a].tv_anchor = a; ch.links[a][nn-1].tv_anchor = a;
      for (double t : {0.0, 0.125, 12.5, 30.0, 40.0, 111.125}) {
        double f = tvbias_delta(ch.links[nn-1][a].tv_anchor, t, c);
        double r = tvbias_delta(ch.links[a][nn-1].tv_anchor, t, c);
        EXPECT(f == r, "delta exacto por direccion/nodos/tiempo");
        // Verifica el punto de inyeccion real, no solo la funcion auxiliar.
        ch.queue.clear(); ch.now = t / DTU_S;
        Frame frame; frame.stage = 0;
        ch.transmit(nn-1, frame);
        double expected = (Channel::dist(rr[nn-1], rr[a]) + tvbias_delta(a, ch.now * DTU_S, c)) / C_M_S / DTU_S;
        bool found = false;
        for (auto& ev : ch.queue) if (ev.dst_node == a) {
          EXPECT(ev.t_arrival == ch.now + expected, "ToF exacto tag->ancla"); found = true;
        }
        EXPECT(found, "trama tag->ancla encontrada");
        ch.queue.clear();
        ch.transmit(a, frame);
        found = false;
        for (auto& ev : ch.queue) if (ev.dst_node == nn-1) {
          EXPECT(ev.t_arrival == ch.now + expected, "ToF exacto ancla->tag"); found = true;
        }
        EXPECT(found, "trama ancla->tag encontrada");

        EXPECT(f == spec(amp, P, t, a), "delta exacto frente a especificacion");
      }
    }
  }

  // 5) direccion: la trama ancla->tag inyecta la misma deriva; el sidecar no duplica muestras
  tx(ch7, 2, 31.0);
  EXPECT(count_s(read_all(path)) == 12, "direccion ancla->tag con deriva pero sin exportacion duplicada");

  // 6) numero de nodos: 12 nodos (6 anclas + 6 tags), mismas muestras byte a byte
  Channel ch12(8); EmuRadio r12[12]; build(ch12, r12, 6);
  size_t before = read_all(path).size();
  tx(ch12, 6, 30.0); tx(ch12, 6, 31.0);
  std::string tail = read_all(path).substr(before);
  for (int a = 0; a < 6; a++) {
    double b30 = 0.05 * (a - 2) + spec(amp, P, 30.0, a);
    double b31 = 0.05 * (a - 2) + spec(amp, P, 31.0, a);
    EXPECT(tail.find(sline(30, a, b30)) != std::string::npos, "12 nodos: muestra t=30 identica");
    EXPECT(tail.find(sline(31, a, b31)) != std::string::npos, "12 nodos: muestra t=31 identica");
  }

  unsetenv("UWB_TVBIAS_AMP_M"); unsetenv("UWB_TVBIAS_PERIOD_S"); unsetenv("UWB_TVBIAS_TRUTH");
  remove(path);
  printf("%s (%d/%d checks OK)\n", fails ? "FALLOS" : "TODOS OK", runs - fails, runs);
  return fails ? 1 : 0;
}
