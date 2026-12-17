# Tests host del firmware UWB (sin hardware)

Compilan el sketch real del anchor con un DW3000 simulado scriptable
(mock/DW3000.h + mock/Arduino.h) y extraen TAL CUAL los bloques
`// BEGIN/END HOST-TESTABLE` de uwb_tag.ino para probarlos en host.

## Requisitos
Solo g++ (C++17). Nada de Arduino ni ESP32.

## Ejecutar
    ./run_tests.sh

Para probar otra copia del anchor (p.ej. la original de main):
    SKETCH=/ruta/a/anchor.ino ./run_tests.sh

Banco de capacidad: [TaskUWB, múltiples tags y seis anclas](emu/CAPACITY.md).
Incluye los perfiles de reloj, tasas de posiciones nuevas y límites de la web.

## Cobertura
- anchor: intercambio DS-TWR completo, tramas ajenas no cuentan en stats,
  recuperacion de etapa colgada sin reiniciar, 30 s de silencio con radio
  sana no reinicia, radio muerta (SPI) si reinicia, fallo de TX aborta.
- tag: matriz de aceptacion de tramas (stage/destino/error), distancias
  plausibles, slots TDMA disjuntos, base de tiempo TDMA por reloj de pared,
  y demostracion de por que la base millis() sin sincronizar colisiona.

### Orden de la telemetría del tag

Con Node.js 20 o posterior, `node --test webui/test_packet_order.mjs`
ejecuta el manejador JS real del sketch con datos sintéticos, sin dispositivo.
Comprueba duplicados, retrasos, rollover de `seq`, reinicios y un caso
positivo de aviso con muestras frescas. `run_tests.sh` lo ejecuta si hay Node.
