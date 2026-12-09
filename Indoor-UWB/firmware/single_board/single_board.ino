// Lazarillo single-board diagnostic, prepared 2026-11-18.
// Uses the project's GPLv3 DW3000 driver unchanged.
// No ranging, RF transmission, MQTT, OTA, fall detection or position output.
#include <Arduino.h>
#include <SPI.h>
#include <DW3000.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include "secrets.h"
#ifndef ENABLE_UWB
#define ENABLE_UWB 0
#endif
#ifndef ENABLE_CSI
#define ENABLE_CSI 0
#endif
// Pinout verificado por doc Makerfabs, no por medicion. Placa: Makerfabs
// ESP32 UWB v1.0 (ESP32 + DW3000). ESP32 VSPI: SCK18, MISO19, MOSI23;
// DW3000 CS4, RST27, IRQ34 (el driver no usa IRQ). Fuentes: esquema oficial
// Makerfabs ESP32 UWB v1.0 y ejemplos Makerfabs-ESP32-UWB-DW3000.
// ENABLE_UWB=0 por defecto: lo activa el usuario (-DENABLE_UWB=1) tras
// leer DEV_ID. Placa en Arduino IDE: ESP32 Dev Module (wiki Makerfabs).
// The imported driver hardcodes CS/RST. spiSelect() does NOT remap CS.
static_assert(CHIP_SELECT_PIN == 4 && RST_PIN == 27, "Pinout CS4/RST27 distinto del verificado para Makerfabs ESP32 UWB v1.0");
static bool uwbReady = false;
static bool csiReady = false;
static uint32_t spiFailures = 0;
static uint32_t bootMs;
struct Sample { uint32_t us; int8_t rssi; uint16_t len; bool invalid; int8_t data[384]; };
static QueueHandle_t samples;
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static uint32_t csiPackets=0, csiDropped=0, csiOversize=0;
static uint8_t apMac[6];
static void csiCallback(void*, wifi_csi_info_t* info) {
  if (!info || !info->buf || !info->len || memcmp(info->mac, apMac, 6)) return;
  static uint32_t lastUs = 0;
  uint32_t now = micros();
  portENTER_CRITICAL(&lock); ++csiPackets; portEXIT_CRITICAL(&lock);
  if ((uint32_t)(now-lastUs) < 200000) return; // raw serial capped at 5 Hz
  lastUs=now;
  if (info->len > sizeof(Sample::data)) {
    portENTER_CRITICAL(&lock); ++csiOversize; portEXIT_CRITICAL(&lock); return;
  }
  Sample s{}; s.us=now; s.rssi=info->rx_ctrl.rssi; s.len=info->len;
  s.invalid=info->first_word_invalid; memcpy(s.data,info->buf,s.len);
  if (xQueueSend(samples,&s,0)!=pdTRUE) {
    portENTER_CRITICAL(&lock); ++csiDropped; portEXIT_CRITICAL(&lock);
  }
}
static void reportEsp(const char* step, esp_err_t e) {
  Serial.printf("CHECK,%s,%s,%s\n",step,e==ESP_OK?"PASS":"FAIL",esp_err_to_name(e));
}
void setup() {
  Serial.begin(115200); delay(700); bootMs=millis();
  Serial.printf("BOOT,reset_reason,%d,heap,%u,uwb,%d,csi,%d\n",(int)esp_reset_reason(),ESP.getFreeHeap(),ENABLE_UWB,ENABLE_CSI);
  Serial.println("EVIDENCE,hardware measurements start only in this serial session");
#if ENABLE_UWB
  DW3000.begin(); // default VSPI pins, CS4. No hardReset: primera prueba conservadora.
  uint32_t id=DW3000.read(0,0);
  Serial.printf("REG,DEV_ID,0x%08lX\n",(unsigned long)id);
  if (id==0xDECA0302 || id==0xDECA0312) {
    uint32_t start=millis(); uwbReady=DW3000.init();
    Serial.printf("CHECK,DW3000_INIT,%s,elapsed_ms,%lu\n",uwbReady?"PASS":"FAIL",(unsigned long)(millis()-start));
    if (uwbReady) {
      // Readback only: record, do not claim RF calibration/accuracy from registers.
      Serial.printf("REG,XTAL_TRIM,0x%08lX\n",(unsigned long)DW3000.read(FS_CTRL_REG,0x14));
      Serial.printf("REG,CHAN_CTRL,0x%08lX\n",(unsigned long)DW3000.read(GEN_CFG_AES_HIGH_REG,0x14));
      Serial.printf("REG,TX_FCTRL_LOW32,0x%08lX\n",(unsigned long)DW3000.read(GEN_CFG_AES_LOW_REG,0x24));
    }
  } else Serial.println("CHECK,DW3000_ID,FAIL,stop UWB checks and verify wiring/power");
#else
  Serial.println("CHECK,UWB,SKIP,UWB desactivado por defecto (ENABLE_UWB=0)");
#endif
#if ENABLE_CSI
  if (!WIFI_SSID[0]) { Serial.println("CHECK,CSI,SKIP,local WiFi credentials absent"); return; }
  samples=xQueueCreate(8,sizeof(Sample));
  if (!samples) { Serial.println("CHECK,CSI_QUEUE,FAIL"); return; }
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID,WIFI_PASS);
  uint32_t start=millis();
  while (WiFi.status()!=WL_CONNECTED && millis()-start<20000) delay(100);
  if (WiFi.status()!=WL_CONNECTED) { Serial.println("CHECK,WIFI,FAIL,association timeout"); return; }
  memcpy(apMac,WiFi.BSSID(),6);
  Serial.printf("CHECK,WIFI,PASS,ip,%s,channel,%d\n",WiFi.localIP().toString().c_str(),WiFi.channel());
  // Disable power save only for a repeatable acquisition diagnostic, not battery claims.
  esp_err_t ps=esp_wifi_set_ps(WIFI_PS_NONE); reportEsp("WIFI_PS_NONE",ps);
  wifi_csi_config_t cfg{};
  cfg.lltf_en=true; cfg.htltf_en=true; cfg.stbc_htltf2_en=true;
  cfg.ltf_merge_en=true; cfg.channel_filter_en=false; cfg.manu_scale=false; cfg.shift=0;
  esp_err_t a=esp_wifi_set_csi_config(&cfg); reportEsp("CSI_CONFIG",a);
  esp_err_t b=esp_wifi_set_csi_rx_cb(csiCallback,nullptr); reportEsp("CSI_CALLBACK",b);
  if (a==ESP_OK && b==ESP_OK) { esp_err_t c=esp_wifi_set_csi(true); reportEsp("CSI_ENABLE",c); csiReady=c==ESP_OK; }
  Serial.println("FORMAT,CSI,timestamp_us,rssi,length,first_word_invalid,imag_real_bytes...");
#else
  Serial.println("CHECK,CSI,SKIP,disabled");
#endif
}
void loop() {
  if (csiReady) {
    Sample s;
    if (xQueueReceive(samples,&s,0)==pdTRUE) {
      Serial.printf("CSI,%lu,%d,%u,%d",(unsigned long)s.us,s.rssi,s.len,s.invalid);
      for (uint16_t i=0;i<s.len;++i) Serial.printf(",%d",s.data[i]);
      Serial.println();
    }
  }
  static uint32_t last=0;
  if (millis()-last>=1000) {
    last=millis();
    if (uwbReady && !DW3000.checkSPI()) ++spiFailures;
    uint32_t packets,dropped,oversize;
    portENTER_CRITICAL(&lock); packets=csiPackets; dropped=csiDropped; oversize=csiOversize; portEXIT_CRITICAL(&lock);
    Serial.printf("HEALTH,uptime_ms,%lu,heap,%u,spi_failures,%lu,csi_packets,%lu,csi_queue_drops,%lu,csi_oversize,%lu,wifi,%d\n",(unsigned long)(millis()-bootMs),ESP.getFreeHeap(),(unsigned long)spiFailures,(unsigned long)packets,(unsigned long)dropped,(unsigned long)oversize,(int)WiFi.status());
  }
  delay(1);
}
