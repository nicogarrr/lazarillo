# Aviso GPLv3 — firmware que enlaza DW3000

El firmware principal de `Indoor-UWB/firmware/` (anclas, tag y single_board)
compila y enlaza la librería `Indoor-UWB/DW3000/`, que está bajo **GNU GPL
v3** (© 2023 Philipp Hafkemeyer; upstream `Fhilb/DW3000_Arduino` base
`cba0d0d`, con parches locales documentados en
`Indoor-UWB/DW3000/PROVENANCE.md`). El texto completo de la licencia está en
`Indoor-UWB/DW3000/license.md`.

## Qué implica

Al formar un único programa combinado con código GPLv3, **el firmware
distribuido se rige por GPLv3 en su conjunto**. Quien distribuya un binario
(por ejemplo un `.bin` de ESP32) debe cumplir GPLv3, en particular:

- entregar o poner a disposición el **código fuente correspondiente** de la
  misma versión que generó ese binario, incluidos los scripts de build,
  parches locales y las dependencias necesarias para recompilarlo;
- conservar los avisos de copyright y de licencia;
- indicar qué se modificó respecto al upstream;
- si el binario se instala en un producto de usuario, facilitar la
  información de instalación que exige GPLv3 §6 cuando aplique.

## Cómo obtener el código fuente

El código fuente correspondiente es este repositorio, en el commit exacto con
el que se construyó el binario:

- Repositorio: <https://github.com/nicogarrr/lazarillo>
- Ruta del firmware: `Indoor-UWB/firmware/`
- Driver GPLv3: `Indoor-UWB/DW3000/`
- Procedencia y parches del driver: `Indoor-UWB/DW3000/PROVENANCE.md`
- Toolchain y versiones fijadas: `Indoor-UWB/tests/build/setup_esp32_toolchain.sh`
  (arduino-cli 1.5.2-rc.1, core `esp32:esp32` 2.0.17, ArduinoJson 6.21.5,
  PubSubClient 2.8.0, Async TCP 3.5.0, ESP Async WebServer 3.12.1).

Anota el hash del commit en la release o entrega. Si el binario se distribuye
sin el árbol de fuentes, GPLv3 §6 permite alternativamente una oferta escrita
válida durante al menos tres años, o acceso equivalente por red sin coste.

## Qué acompañar a un binario

1. El binario y una copia de `Indoor-UWB/DW3000/license.md` (GPLv3).
2. El código fuente correspondiente (o la oferta/URL de acceso indicada).
3. Los avisos de copyright y la nota de modificaciones locales.
4. La información de instalación aplicable si es un producto de usuario.

## Ruta ESPHome (separada)

`Indoor-UWB/modules/esphome-uwb/` es una copia Apache-2.0 de
`realzoulou/esphome-uwb-dw3000` y **no** forma parte del firmware principal ni
se enlaza con el driver GPLv3 de `Indoor-UWB/DW3000/`. Sus obligaciones son las
de Apache-2.0 y se describen en su `NOTICE`.

Este documento es un resumen técnico, no asesoramiento legal.
