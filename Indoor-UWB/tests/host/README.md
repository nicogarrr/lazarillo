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

## Cobertura
- anchor: intercambio DS-TWR completo, tramas ajenas no cuentan en stats,
  recuperacion de etapa colgada sin reiniciar, 30 s de silencio con radio
  sana no reinicia, radio muerta (SPI) si reinicia, fallo de TX aborta.
- tag: matriz de aceptacion de tramas (stage/destino/error), distancias
  plausibles, slots TDMA disjuntos, base de tiempo TDMA por reloj de pared,
  y demostracion de por que la base millis() sin sincronizar colisiona.

## Capacidad TDMA: tarea completa y canal compartido

Desde `Indoor-UWB/tests/host`, Linux con glibc (`ucontext`), Python 3 y g++17:

```bash
python3 -B emu/capacity_task.py --check
python3 -B emu/capacity_task.py                       # 1 tag, 2 slots de 33 ms
python3 -B emu/capacity_task.py --tags 8 --slots 8
python3 -B emu/capacity_task.py --slot-ms 10 --tags 2 --slots 2
python3 -B emu/capacity_task.py --mask 27              # solo A1, A2, A4 y A5
python3 -B emu/capacity_task.py --matrix > /tmp/uwb-matrix.csv
# Opcional: reproducir el reloj de las publicaciones en onData de la web (Node 18+).
python3 -B emu/capacity_task.py --trace --tags 16 --slots 16 | node emu/capacity_web.mjs
```

`--check` también corre en `run_tests.sh` con los sketches por defecto y glibc.
No se modifica el firmware al cambiar opciones. **No es una medida de placa.**
La referencia de `slot_capacity.cpp` mide otro planificador; este banco usa
`TaskUWB` extraída del sketch, incluida la reserva de 4 ms antes del POLL,
el orden rotado, los reintentos, el backoff, los filtros y el solver.
Cada tag tiene su pila, estado y reloj; seis anclas extraídas de `anchor.ino`
comparten un solo `net::Channel` con todos los tags. Las tramas ajenas y los
solapes cuentan. El cálculo de tiempo de vuelo sale de `DW3000.cpp`.
El test atraviesa el wrap de 40 bits y detecta POLL de un barrido viejo tras
cambiar de ciclo o pasar de tiempo desde arranque a SNTP.

- `--trace`: eventos de `xQueueOverwrite`, no entregas MQTT. Para reproducir
  66 s, filtrar `6600000 <= t_us < 72600000`. Identificar por `tag_id` y
  `seq`. `resp_mask` usa bit 0 para A1. Las anclas inactivas se simulan
  cortando los enlaces en ambos sentidos, no reescribiendo la geometría.
- `--matrix`: una fila por tag/ejecución y una ventana común por perfil,
  redondeada **hacia arriba a ciclos completos** tras 6,6 s de calentamiento.
  Las tasas dividen por todo ese tiempo, también si hubo silencio.
  `attempts_hz` = POLL, `ranges_hz` = distancias aceptadas, `queue_hz` = paquetes,
  `six_hz` = barridos 6/6, `solver_hz` = fix válido, `fresh_hz` excluye Z retenida.
  `timely_hz` y `timely_six_hz` exigen además acabar dentro del slot local.
  `gap_*` compara posiciones 3D frescas consecutivas; `jitter_p95_us` mide
  |intervalo − ciclo|. Un hueco sin pares queda vacío, no a cero.
  `stale_pct` es el tiempo sin una posición 3D nueva en los últimos 500 ms;
  no es la tasa de avisos de la UI. `margin_min_us` incluye recuperaciones,
  por lo que un valor negativo no demuestra por sí solo colisión en radio.
  `overlap_total` es el contador global del canal hasta el último paquete
  (incluye calentamiento y varios receptores por solape); **no sumar por tag**.
- `offset` alterna ±`skew_ms` entre vecinos: el desfase relativo es el doble.
  `cold`: arranques independientes en un ciclo, sin SNTP, cinco semillas.
  `resync`: arranques escalonados, reloj común a partir de t=25 s.
  `combined`: ±3 ms, 2 % de pérdida de REPORT por receptor, 300±100 µs
  añadidos por TX y bloqueo hipotético del tag de 500 µs cada 5 ms.
  El bloqueo retrasa la reanudación del tag, no simula un driver IMU.

### Lectura de referencia (simulación, no recomendación de despliegue)

Semilla 7 salvo arranques, g++ 14.2, punto fijo (3,9; 2; 1,2) m, posiciones
de fábrica, ruido de `net.h`, 250 µs/trama y paso de 100 µs. Sin deriva de
oscilador, tráfico de mantenimiento A2A ni Wi-Fi, coste real de SPI, solver o
FreeRTOS. La espera de recuperación completa se aproxima a 300 ms.

| Tags activos = slots | Hz 3D por tag a 33 ms | Hueco ideal | Hz 3D por tag a 16 ms |
| ---: | ---: | ---: | ---: |
| 1 | 30,30 | 33 ms | 62,50 |
| 2 | 15,15 | 66 ms | 31,25 |
| 4 | 7,58 | 132 ms | 15,63 |
| 6 | 5,05 | 198 ms | 10,42 |
| 8 | 3,79 | 264 ms | 7,81 |
| 12 | 2,53 | 396 ms | 5,21 |
| 16 | 1,89 | 528 ms | 3,91 |

El sketch reserva **dos** slots incluso si solo transmite un tag: 15,15 Hz
y 90,91 distancias/s en el caso ideal. Las otras filas son perfiles de banco.
Con 1–3 anclas no hay 3D; de los 15 subconjuntos de cuatro, las máscaras 27 y
45 no resuelven y la 54 llega a 90,6 cm de error 3D p95 frente a 9,3 cm con
las seis en este punto. Aumentar Hz no corrige una mala geometría.

El primer slot entero con 6/6 en todos los barridos ideales fue 10 ms
(7,8 ms ocupados; 100 Hz con un tag, 50 Hz con dos). Al añadir 100±50 µs
por TX o al duplicar el paso a 200 µs, ya **no** completa 6/6 a 10 ms.
Con 300±100 µs por TX y un solo tag, 16 ms da 62,45 barridos 6/6 por
segundo de 62,50; a 20 ms da los 50 de 50. No extrapolar a hardware.

El ancla acepta IDs 1–16, pero eso no certifica concurrencia. Con 16×33 ms,
en 20 de 80 series tag×semilla de `cold` no hubo ni un fix 3D fresco.
Incluso alineados, 528 ms supera el corte de 500 ms de la web. El replay
opcional inyecta Z baja constante en `onData`, con temporizador de 2 s,
sin retardo de transporte: 15×33 llega a disparar el temporizador con solo
5 ms de margen; 16×33 lo reinicia en cada mensaje. Es una prueba de tiempos
de la interfaz, **no** de detección de caídas. No se toca el umbral.

Antes de habilitar perfiles mayores hace falta controlar pérdida de sincronía
y arranque, reservar mantenimiento fuera del tráfico de tags y validar en placa
los tiempos p95/p99, huecos, seis respuestas, consumo y entrega al consumidor.
