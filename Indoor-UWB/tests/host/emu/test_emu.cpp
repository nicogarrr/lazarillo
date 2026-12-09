// test_emu.cpp - Pruebas del firmware real del tag contra el DW3000 emulado.
//
// El intercambio de ranging por anchor se conduce con LA MISMA secuencia de
// llamadas a la libreria que usa TaskUWB en uwb_tag.ino (rama main actual):
//   case 0: ds_sendFrame(1); tx = readTXTimestamp();
//   case 1: receivedFrameSucc + clearSystemStatus + esperar stage 2 / dest
//   case 2: rx = readRXTimestamp(); ds_sendFrame(3);
//           t_roundA = rx - tx; tx = readTXTimestamp(); t_replyA = tx - rx;
//   case 3: receivedFrameSucc, esperar stage 4 DEL ANCLA ESPERADA
//           (getSenderID()==anchor_id, bug cross-tag); clock_offset=getRawClockOffset()
//   case 4: ds_processRTInfo(t_roundA, t_replyA, read(0x12,0x04),
//           read(0x12,0x08), clock_offset); convertToCM(...)/100
// Es una TRADUCCION linea a linea del switch de TaskUWB (no verbatim: el
// sketch lo lleva inline). Los filtros y el solver SI son verbatim
// (tag_core.cpp generado por extract_core.py).
#include <cstdio>
#include <cmath>
#include <vector>
#include <numeric>
#include <algorithm>
#include "../emu/dw3000_emu.h"

// Reloj del harness: el codigo extraido usa millis() (p.ej. registerAnchorFailure)
static unsigned long g_now_ms = 0;
static unsigned long millis() { return g_now_ms; }

#include "tag_core.cpp"

using namespace tag;

static const unsigned long RESPONSE_TIMEOUT_MS = 3; // = RESPONSE_TIMEOUT del sketch

// Devuelve distancia en m, o -1 si timeout (el camino de fallo del sketch).
static double range_one_anchor(emu::DW3000Emu& radio, int anchor_id) {
  radio.setDestinationID(anchor_id);
  // case 0: Poll
  radio.ds_sendFrame(1);
  unsigned long long tx = radio.readTXTimestamp();
  // case 1: Wait for Response (con timeout como el sketch)
  unsigned long waited = 0;
  while (true) {
    if (radio.receivedFrameSucc()) {
      radio.clearSystemStatus();
      if (radio.ds_getStage() == 2 && radio.getDestinationID() == anchor_id) break;
    }
    radio.advance_ms(0.5); waited++;
    if (waited * 0.5 >= RESPONSE_TIMEOUT_MS) return -1.0;
  }
  // case 2: Send Final
  unsigned long long rx = radio.readRXTimestamp();
  radio.ds_sendFrame(3);
  long long t_roundA = (long long)(rx - tx);
  tx = radio.readTXTimestamp();
  long long t_replyA = (long long)(tx - rx);
  // case 3: Wait for Report
  waited = 0;
  while (true) {
    if (radio.receivedFrameSucc()) {
      radio.clearSystemStatus();
      if (radio.ds_getStage() == 4 && radio.getSenderID() == anchor_id) break;
    }
    radio.advance_ms(0.5); waited++;
    if (waited * 0.5 >= RESPONSE_TIMEOUT_MS) return -1.0;
  }
  int clock_offset = radio.getRawClockOffset();
  // case 4: Calculate
  double ranging_time = radio.ds_processRTInfo(
      t_roundA, t_replyA, radio.read(0x12, 0x04), radio.read(0x12, 0x08), clock_offset);
  return radio.convertToCM(ranging_time) / 100.0;
}

static int failures = 0;
#define CHECK(cond, msg) do { if (!(cond)) { printf("FALLO [%s] %s\n", test, msg); failures++; } } while (0)

static double mean(const std::vector<double>& v) {
  return std::accumulate(v.begin(), v.end(), 0.0) / v.size();
}
static double stdev(const std::vector<double>& v) {
  double m = mean(v), s = 0;
  for (double x : v) s += (x - m) * (x - m);
  return sqrt(s / v.size());
}

int main() {
  // Mundo: los 6 anchors en sus posiciones del sketch (tag_core: anchorsPos)
  const char* test = "";
  {
    test = "E1 exactitud del emulador (sin ruido/bias/deriva)";
    emu::DW3000Emu radio(7);
    for (int i = 0; i < NUM_ANCHORS; i++) {
      emu::AnchorSim a; a.x = anchorsPos[i][0]; a.y = anchorsPos[i][1]; a.z = anchorsPos[i][2];
      a.sigma_m = 0.0; radio.anchors.push_back(a);
    }
    radio.setTagPos(3.9, 2.0, 1.2);
    for (int i = 0; i < NUM_ANCHORS; i++) {
      double d = range_one_anchor(radio, i + 1);
      double truth = emu::DW3000Emu::dist3(radio.anchors[i], 3.9, 2.0, 1.2);
      CHECK(d > 0 && fabs(d - truth) < 0.01, "distancia != geometria (tol 1 cm)");
    }
    printf("%s: OK (max |err| < 1 cm en %d anchors)\n", test, NUM_ANCHORS);
  }
  {
    test = "E2 inyeccion de ruido sigma=5cm";
    emu::DW3000Emu radio(11);
    emu::AnchorSim a; a.x = anchorsPos[0][0]; a.y = anchorsPos[0][1]; a.z = anchorsPos[0][2]; a.sigma_m = 0.05;
    radio.anchors.push_back(a);
    radio.setTagPos(3.9, 2.0, 1.2);
    std::vector<double> ds;
    for (int k = 0; k < 300; k++) { double d = range_one_anchor(radio, 1); if (d > 0) ds.push_back(d); radio.advance_ms(30); }
    double truth = emu::DW3000Emu::dist3(a, 3.9, 2.0, 1.2);
    double sd = stdev(ds);
    CHECK(fabs(mean(ds) - truth) < 0.01, "media sesgada >1cm");
    CHECK(sd > 0.03 && sd < 0.08, "sigma medido fuera de [3,8] cm");
    printf("%s: OK (media err %.1f mm, sigma %.1f cm, n=%zu)\n", test, (mean(ds)-truth)*1000, sd*100, ds.size());
  }
  {
    test = "E3 bias sistematico +30cm solo en A3";
    emu::DW3000Emu radio(13);
    for (int i = 0; i < NUM_ANCHORS; i++) {
      emu::AnchorSim a; a.x = anchorsPos[i][0]; a.y = anchorsPos[i][1]; a.z = anchorsPos[i][2];
      a.sigma_m = 0.02; if (i == 2) a.bias_m = 0.30;
      radio.anchors.push_back(a);
    }
    radio.setTagPos(3.9, 2.0, 1.2);
    for (int i = 0; i < NUM_ANCHORS; i++) {
      std::vector<double> ds;
      for (int k = 0; k < 50; k++) { double d = range_one_anchor(radio, i + 1); if (d > 0) ds.push_back(d); radio.advance_ms(30); }
      double truth = emu::DW3000Emu::dist3(radio.anchors[i], 3.9, 2.0, 1.2);
      double bias_meas = mean(ds) - truth;
      if (i == 2) CHECK(fabs(bias_meas - 0.30) < 0.02, "bias inyectado no recuperado");
      else CHECK(fabs(bias_meas) < 0.02, "bias contaminado en otro anchor");
    }
    printf("%s: OK\n", test);
  }
  {
    test = "E4 deriva de reloj 80 ppm y correccion por clock_offset";
    emu::DW3000Emu radio(17);
    emu::AnchorSim a; a.x = anchorsPos[1][0]; a.y = anchorsPos[1][1]; a.z = anchorsPos[1][2];
    a.sigma_m = 0.0; a.drift_ppm = 80.0;
    radio.anchors.push_back(a);
    radio.setTagPos(3.9, 2.0, 1.2);
    double d_corr = range_one_anchor(radio, 1);
    // sin corregir: misma cuenta con offset 0
    double tof_raw = radio.ds_processRTInfo(1000, 500, (int)llround(radio.t_roundB), (int)llround(radio.t_replyB), 0);
    (void)tof_raw;
    double truth = emu::DW3000Emu::dist3(a, 3.9, 2.0, 1.2);
    CHECK(d_corr > 0 && fabs(d_corr - truth) < 0.02, "correccion no recupera distancia con 80 ppm");
    printf("%s: OK (err corregido %.2f cm)\n", test, (d_corr - truth) * 100);
  }
  {
    test = "E5 dropout p=0.3 -> timeouts ~30%";
    emu::DW3000Emu radio(23);
    emu::AnchorSim a; a.x = anchorsPos[3][0]; a.y = anchorsPos[3][1]; a.z = anchorsPos[3][2]; a.drop_prob = 0.3;
    radio.anchors.push_back(a);
    radio.setTagPos(3.9, 2.0, 1.2);
    int to = 0, n = 400;
    for (int k = 0; k < n; k++) { if (range_one_anchor(radio, 1) < 0) to++; radio.advance_ms(30); }
    double rate = (double)to / n;
    CHECK(rate > 0.22 && rate < 0.38, "tasa de dropout fuera de [22%,38%]");
    printf("%s: OK (tasa %.1f%%)\n", test, rate * 100);
  }
  {
    test = "E6 extremo a extremo: filtros VERBATIM + solver VERBATIM sobre radio emulada";
    emu::DW3000Emu radio(29);
    // Sesgos por anchor tomados del ajuste a CSV reales (calibracion_csv.txt,
    // captura estatica 124316: +-0.10..0.19 m, NO correlados con altura).
    const double csv_bias[6] = {0.12, -0.08, 0.15, -0.05, -0.13, 0.09};
    for (int i = 0; i < NUM_ANCHORS; i++) {
      emu::AnchorSim a; a.x = anchorsPos[i][0]; a.y = anchorsPos[i][1]; a.z = anchorsPos[i][2];
      a.sigma_m = 0.06; a.bias_m = csv_bias[i];
      radio.anchors.push_back(a);
    }
    double px = 3.9, py = 2.0, pz = 1.2;
    radio.setTagPos(px, py, pz);
    double ex = 0, ey = 0, ez = 0; int fixes = 0;
    const int WARMUP = 30; // transitorio de arranque de los filtros median/Kalman
                           // (en realidad el tag arranca una vez y corre horas)
    for (int cycle = 0; cycle < 150; cycle++) {
      float dist[NUM_ANCHORS], rssi[NUM_ANCHORS], qual[NUM_ANCHORS];
      int responded_idx[NUM_ANCHORS]; int nresp = 0;
      for (int i = 0; i < NUM_ANCHORS; i++) qual[i] = 1.0f;
      for (int i = 0; i < NUM_ANCHORS; i++) {
        double d = range_one_anchor(radio, i + 1);
        radio.advance_ms(4); // el sketch tarda ~4 ms por anchor
        if (d > 0 && d > 0.2 && d < 30.0) { // isPlausibleDistance del sketch
          dist[i] = kalmanFilterDistance(calculateMedian((float)d, i), i);
          rssi[i] = radio.getSignalStrength();
          responded_idx[nresp++] = i;
        } else { dist[i] = 0; rssi[i] = -120; }
      }
      if (nresp >= 4) {
        float x, y, z;
        if (calculateWLSQPosition(responded_idx, nresp, &x, &y, &z, dist, rssi, qual)) {
          kalmanFilterPosition3D(x, y, z);
          if (cycle >= WARMUP) {
            ex += (kalman_x - px) * (kalman_x - px);
            ey += (kalman_y - py) * (kalman_y - py);
            ez += (kalman_z - pz) * (kalman_z - pz);
            fixes++;
          }
        }
      }
      radio.advance_ms(26);
    }
    double rx_ = sqrt(ex / fixes), ry_ = sqrt(ey / fixes), rz_ = sqrt(ez / fixes);
    // prediccion del simulador Python (modelo calibrado, sesgos +-10cm, sigma 6cm,
    // geometria actual): RMSEz ~ 0.20-0.25 m, RMSExy ~ 0.04-0.06 m. Tolerancia x1.6.
    CHECK(fixes > 110, "fix rate < 92% post-warmup");
    CHECK(rx_ < 0.10 && ry_ < 0.10, "RMSE xy excede prediccion del simulador x1.6");
    CHECK(rz_ > 0.05 && rz_ < 0.45, "RMSE z fuera de lo predicho (filtros calientes)");
    printf("%s: OK (fixes %d/150, RMSE x=%.3f y=%.3f z=%.3f m)\n", test, fixes, rx_, ry_, rz_);
  }
  {
    test = "E7 report de ancla equivocada se rechaza";
    emu::DW3000Emu radio(31);
    for (int i = 0; i < NUM_ANCHORS; i++) {
      emu::AnchorSim a; a.x = anchorsPos[i][0]; a.y = anchorsPos[i][1]; a.z = anchorsPos[i][2];
      a.sigma_m = 0.0; radio.anchors.push_back(a);
    }
    radio.setTagPos(3.9, 2.0, 1.2);
    double d_control = range_one_anchor(radio, 1);
    double truth = emu::DW3000Emu::dist3(radio.anchors[0], 3.9, 2.0, 1.2);
    CHECK(d_control > 0 && fabs(d_control - truth) < 0.01, "control con sender correcto no mide");
    radio.wrong_report_sender_next = true; // el report stage-4 dira ser de otra ancla
    double d_wrong = range_one_anchor(radio, 1);
    CHECK(d_wrong < 0, "report de otra ancla ACEPTADO como propio (bug cross-tag)");
    double d_recover = range_one_anchor(radio, 1); // el report ajeno no debe envenenar el estado
    CHECK(d_recover > 0 && fabs(d_recover - truth) < 0.01, "no se recupera tras rechazar el report ajeno");
    printf("%s: OK (control %.3f m, report ajeno -> timeout, siguiente %.3f m)\n",
           test, d_control, d_recover);
  }
  if (failures == 0) printf("EMU TESTS: TODOS OK\n");
  else printf("EMU TESTS: %d FALLOS\n", failures);
  return failures ? 1 : 0;
}
