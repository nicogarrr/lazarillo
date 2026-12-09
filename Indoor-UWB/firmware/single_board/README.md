# single_board: test de una placa (Makerfabs ESP32 UWB v1.0)

Diagnostico sin ranging ni RF. Pinout verificado por doc Makerfabs, no por medicion.
Pines: SCK18 MISO19 MOSI23 CS4 RST27 IRQ34 (el driver no usa IRQ).
Arduino IDE: placa "ESP32 Dev Module"; driver: Indoor-UWB/DW3000 (GPLv3, sin cambios).
Copiar secrets.example.h a secrets.h (solo local). Por defecto ENABLE_UWB=0 y ENABLE_CSI=0;
activar con -DENABLE_UWB=1 / -DENABLE_CSI=1. Con UWB activo debe salir
REG,DEV_ID,0xDECA0302 o 0xDECA0312; otro valor: parar (chip distinto, p. ej. DW1000).
No medido en hardware real. Tampoco compilado en este parche.
