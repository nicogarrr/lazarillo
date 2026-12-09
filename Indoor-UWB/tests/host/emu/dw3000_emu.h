// dw3000_emu.h - Emulador del DW3000 orientado al CANAL (no scriptable).
//
// A diferencia del mock scriptable (tests/host/mock/DW3000.h, donde el test
// inyecta cada trama a mano), aqui el test solo define el MUNDO: posiciones de
// anchors, bias sistematico por anchor (calibracion/NLOS), ruido, deriva de
// reloj (ppm) y probabilidad de dropout. El emulador genera las tramas
// POLL->RESP->FINAL->REPORT con timestamps coherentes de 40 bits tal como los
// produciria el chip real, de modo que la aritmetica DS-TWR del sketch
// (t_roundA/t_replyA/t_roundB/t_replyB, correccion de clock offset) recupera
// la distancia simulada. El codigo del tag bajo prueba NO sabe que no habla
// con una radio.
//
// Fisica/modelo:
//   - Unidad de timestamp (DTU) = 15.65 ps (499.2 MHz * 128), como el DW3000.
//   - ToF = (distancia + bias + N(0,sigma)) / c. Bias y NLOS entran aqui.
//   - Deriva del anchor: las duraciones medidas POR el anchor se escalan por
//     (1 + ppm*1e-6); el tag es la referencia. El REPORT lleva t_roundB /
//     t_replyB en ticks del anchor y getRawClockOffset() devuelve los ppm,
//     como hace el integrador de portadora del chip.
//   - Dropout: la RESP (y por tanto todo el intercambio) no llega nunca; el
//     sketch lo ve como timeout, exactamente el camino real de fallo.
//   - Timestamps envueltos a 40 bits como el registro real del DW3000.
//   - RSSI: modelo log-distancia (-60 - 20*log10(d) + penalizacion NLOS).
//
// La secuencia de metodos replica la interfaz de la libreria DW3000 usada por
// uwb_tag.ino (ds_sendFrame/receivedFrameSucc/readTXTimestamp/readRXTimestamp/
// read(0x12,0x04|0x08)/ds_processRTInfo/convertToCM/getRawClockOffset/
// getSignalStrength/clearSystemStatus/standardRX/setDestinationID).
// ds_processRTInfo implementa la formula DS-TWR asimetrica documentada por
// Decawave/Qorvo (APS013) con correccion de clock offset.
#pragma once
#include <cstdint>
#include <cmath>
#include <random>
#include <vector>

namespace emu {

constexpr double DTU_S = 1.0 / (499.2e6 * 128.0);   // 15.65 ps
constexpr double C_M_S = 299792458.0;
constexpr uint64_t TS_MASK = (1ULL << 40) - 1;      // registros de 40 bits

struct AnchorSim {
  double x = 0, y = 0, z = 0;     // m
  double bias_m = 0.0;            // bias sistematico (calibracion/NLOS)
  double sigma_m = 0.05;          // ruido de ranging (1 sigma)
  double drift_ppm = 0.0;         // deriva de reloj del anchor
  double drop_prob = 0.0;         // probabilidad de no responder
  double reply1_us = 350.0;       // retardo POLL->RESP (medido por el anchor)
  double reply2_us = 650.0;       // retardo FINAL->REPORT (medido por el anchor)
};

class DW3000Emu {
 public:
  // Reloj del tag en DTU (40 bits). El harness lo avanza con advance_ms().
  uint64_t tag_clock = 0;         // DTU, dominio tag
  double tag_x = 0, tag_y = 0, tag_z = 1.2;
  std::vector<AnchorSim> anchors;
  std::mt19937_64 rng;

  explicit DW3000Emu(uint64_t seed = 42) : rng(seed) {}

  void advance_ms(double ms) {
    tag_clock = (tag_clock + (uint64_t)llround(ms * 1e-3 / DTU_S)) & TS_MASK;
  }
  void setTagPos(double x, double y, double z) { tag_x = x; tag_y = y; tag_z = z; }

  // ---- estado interno del intercambio en curso ----
  int current_anchor = -1;
  bool will_respond = false;
  double tof_dtu = 0.0;           // ToF simulado ESTE intercambio
  double tof_uncorrected_dtu = 0.0;
  uint64_t t_poll_tx = 0, t_resp_rx = 0, t_final_tx = 0, t_report_rx = 0;
  double t_poll_rx_anchor = 0, t_resp_tx_anchor = 0; // dominio anchor
  double t_roundB = 0, t_replyB = 0;
  double rssi_dbm = -100.0;
  // trama pendiente: arrival_time (tag domain) + stage + dest
  bool frame_pending = false;
  uint64_t frame_arrival = 0;
  int frame_stage = 0, frame_dest = 0;
  int frame_sender = 0;       // byte 0x12:0x01 (getSenderID): RT report -> anchor ID
  bool wrong_report_sender_next = false; // test hook: next report claims another anchor
  // observabilidad para tests
  int polls_sent = 0, finals_sent = 0, timeouts_forced = 0;

  void setDestinationID(int id) {
    // el sketch usa IDs 1..N; anchors[] es 0-index
    current_anchor = id - 1;
  }

  static double dist3(const AnchorSim& a, double x, double y, double z) {
    double dx = a.x - x, dy = a.y - y, dz = a.z - z;
    return sqrt(dx * dx + dy * dy + dz * dz);
  }

  bool ds_sendFrame(int stage) {
    if (current_anchor < 0 || current_anchor >= (int)anchors.size()) return false;
    AnchorSim& a = anchors[current_anchor];
    if (stage == 1) { // POLL
      polls_sent++;
      t_poll_tx = tag_clock; last_tx = tag_clock;
      frame_pending = false;
      frame_sender = 0; // RESP/FINAL carry sender 0 in the DS-TWR stage byte layout
      std::uniform_real_distribution<double> u(0.0, 1.0);
      will_respond = u(rng) >= a.drop_prob;
      if (!will_respond) { timeouts_forced++; return true; }
      std::normal_distribution<double> n(0.0, a.sigma_m);
      double d_meas_m = dist3(a, tag_x, tag_y, tag_z) + a.bias_m + n(rng);
      if (d_meas_m < 0.05) d_meas_m = 0.05;
      tof_dtu = d_meas_m / C_M_S / DTU_S;
      double ppm = a.drift_ppm * 1e-6;
      // RESP: el anchor recibe el POLL tof despues, espera reply1 (SU reloj,
      // duracion escalada por 1+ppm) y transmite; llega al tag tof despues.
      t_poll_rx_anchor = (double)t_poll_tx + tof_dtu;
      double reply1_dtu = a.reply1_us * 1e-6 / DTU_S;
      t_resp_tx_anchor = t_poll_rx_anchor + reply1_dtu / (1.0 + ppm); // linea temporal tag-equivalente
      // llegada al tag: duracion anchor->tag convertida al dominio tag
      double resp_delay_tag = reply1_dtu / (1.0 + ppm);
      t_resp_rx = (uint64_t)llround((double)t_poll_tx + tof_dtu + resp_delay_tag + tof_dtu) & TS_MASK;
      frame_pending = true;
      frame_arrival = t_resp_rx;
      frame_stage = 2;            // stage que espera el sketch en case 1
      frame_dest = current_anchor + 1;
      // RSSI log-distancia; el bias NLOS suele venir con atenuacion
      double d_true = dist3(a, tag_x, tag_y, tag_z);
      rssi_dbm = -60.0 - 20.0 * log10(d_true > 0.1 ? d_true : 0.1)
                 - (a.bias_m > 0.15 ? 6.0 : 0.0);
    } else if (stage == 3) { // FINAL
      finals_sent++;
      if (!will_respond) return true;
      AnchorSim& a2 = anchors[current_anchor];
      double ppm = a2.drift_ppm * 1e-6;
      t_final_tx = tag_clock; last_tx = tag_clock;
      // DS-TWR estandar (Decawave APS013): el REPORT lleva
      //   t_roundB = final_rx - resp_tx   (medido por el anchor)
      //   t_replyB = resp_tx - poll_rx    (medido por el anchor)
      // Las duraciones que mide el anchor se escalan por (1+ppm).
      double t_final_rx_anchor = (double)t_final_tx + tof_dtu;
      t_roundB = (t_final_rx_anchor - t_resp_tx_anchor) * (1.0 + ppm);
      t_replyB = (t_resp_tx_anchor - t_poll_rx_anchor) * (1.0 + ppm);
      double report_delay_tag = (a2.reply2_us * 1e-6 / DTU_S) / (1.0 + ppm);
      t_report_rx = (uint64_t)llround((double)t_final_tx + tof_dtu + report_delay_tag + tof_dtu) & TS_MASK;
      frame_pending = true;
      frame_arrival = t_report_rx;
      frame_stage = 4;            // REPORT
      frame_dest = 0;             // la libreria publica REPORT con destino 0
      // ds_sendRTInfo escribe el ID del ancla (su variable destination) en el
      // byte que el tag lee como getSenderID(); el report de OTRA ancla debe
      // ser rechazado por el firmware (bug cross-tag).
      frame_sender = current_anchor + 1;
      if (wrong_report_sender_next) {
        frame_sender = (current_anchor + 2 <= (int)anchors.size()) ? current_anchor + 2 : 1;
        wrong_report_sender_next = false;
      }
    }
    return true;
  }

  int receivedFrameSucc() {
    if (!frame_pending) return 0;
    // llegada circular en 40 bits: la trama cuenta como llegada si el
    // reloj la alcanzo (las simulaciones avanzan en < 2^39 DTU)
    if (tag_clock >= frame_arrival ||
        (frame_arrival > tag_clock && (frame_arrival - tag_clock) > (1ULL << 39)))
      return 1;
    return 0;
  }
  void clearSystemStatus() { if (receivedFrameSucc()) frame_pending = false; }
  void standardRX() {}
  bool ds_isErrorFrame() { return false; }
  int ds_getStage() { return frame_stage; }
  int getDestinationID() { return frame_dest; }
  int getSenderID() { return frame_sender; }
  int getRawClockOffset() {
    if (current_anchor < 0) return 0;
    return (int)llround(anchors[current_anchor].drift_ppm);
  }
  int read(int reg, int off) {
    if (reg == 0x12 && off == 0x04) return (int)llround(t_roundB); // t_roundB
    if (reg == 0x12 && off == 0x08) return (int)llround(t_replyB); // t_replyB
    return 0;
  }
  uint64_t last_tx = 0;
  unsigned long long readTXTimestamp() { return (unsigned long long)last_tx; }
  unsigned long long readRXTimestamp() { return (unsigned long long)t_resp_rx; }

  float getSignalStrength() { return (float)rssi_dbm; }

  // Formula DS-TWR asimetrica (Decawave APS013) con correccion de offset:
  //   tof = (Ra*Rb - Da*Db) / (Ra + Da + Rb + Db)
  // y ratio de reloj ~ 1/(1+ppm) como hace la libreria con el integrador
  // de portadora.
  double ds_processRTInfo(long long tRa, long long tDa, long long tRb,
                          long long tDb, int clock_offset_ppm) {
    double num = (double)tRa * (double)tRb - (double)tDa * (double)tDb;
    double den = (double)tRa + (double)tDa + (double)tRb + (double)tDb;
    if (den == 0.0) return 0.0;
    double tof = num / den;
    double ratio = 1.0 / (1.0 + clock_offset_ppm * 1e-6);
    return tof * ratio;
  }
  float convertToCM(double ranging_time) {
    return (float)(ranging_time * DTU_S * C_M_S * 100.0);
  }
};

} // namespace emu
