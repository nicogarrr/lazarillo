# TFG-UWB: plataforma de seguimiento UWB en interiores (firmware y herramientas)

## Introducción

### Hardware UWB (Makerfabs)
Este proyecto está pensado para las placas **Makerfabs ESP32 UWB**.

#### Hardware utilizado
* 7x **[ESP32 UWB DW3000](https://www.makerfabs.com/esp32-uwb-dw3000.html)** (6 anclas + 1 tag). Esta es la configuración del HEAD actual; el TFG 2025 midió 5 anclas + 1 tag.


Programación del firmware
-------------------------
1. Instalar Arduino IDE 2.x y añadir el paquete de placas **ESP32**.
2. Seleccionar la placa **ESP32 WROVER Module** con PSRAM habilitada.
3. Compilar y subir el firmware:
   * `firmware/anchors/anchor/anchor.ino` — firmware único para todas las anclas; fijar el ID de cada ancla en la línea `static int ID_PONG = 5;` (1-6) antes de subirla.
   * `firmware/tag/uwb_tag/uwb_tag.ino` para el tag móvil.
4. Configurar los parámetros de la red Wi-Fi en cada fichero y, si hace falta, el identificador de ancla (`ID_PONG`).

Uso del sistema
---------------
1. Colocar las anclas alrededor de la zona según la geometría prevista.
2. Arrancar el script de captura:
   ```bash
   python mqtt/uwb_data_collector.py
   ```
   Los CSV se generan en la carpeta `uwb_data/`.
3. Tras la sesión, reproducir los datos con:
   ```bash
   python replay/movement_replay.py path/to/file.csv
   ```
   (`csv_file` es un argumento posicional; sin argumentos abre la selección interactiva de fichero). El reproductor permite pausar, ajustar la velocidad y aplicar filtros en tiempo real.

4. **Analizar datos**:
   ```bash
   python analyze_performance.py uwb_data/uwb_positions_XXXXXXXX_XXXXXX.csv --gt-x 3.9 --gt-y 2.0
   ```
   Calcula métricas estadísticas (jitter, frecuencia y error de posición frente a un punto de verdad) y escribe `analysis_report.txt`.

5. **Comparar datasets**:
   ```bash
   python scripts/precision_analysis.py before.csv after.csv
   ```
   Compara dos CSV lado a lado para evaluar mejoras o cambios de configuración.

### Producto offline (prototipo)

El producto offline usa la misma tubería que el replay, pero necesita el solver Rust compilado. En un checkout limpio, compilarlo **antes** de lanzar el ejemplo:

```bash
# desde Indoor-UWB/
cargo build --manifest-path modules/csi/fusion/range-constraint/Cargo.toml --bin lazarillo_refine
python3 product/lazarillo.py --config product/config.sim.json --input product/examples/demo.jsonl
```

Sin ese `cargo build`, `product/config.sim.json` apunta a un binario que no existe: el instalador rechaza la configuración (`solver: no existe ...`) y el ejemplo no arranca. El ejemplo es sintético y offline: no prueba hardware, ni MQTT real, ni personas reales.

Arquitectura técnica (firmware)
--------------------------------
El firmware (`uwb_tag.ino`) se apoya en una arquitectura **Dual-Core FreeRTOS** para maximizar rendimiento y estabilidad.

### 1. Distribución dual-core
El ESP32 tiene dos núcleos (Core 0 y Core 1). Se usan ambos para desacoplar tareas críticas:
*   **Core 1 (física en tiempo real)**: dedicado en exclusiva al ranging UWB y al cálculo de posición. Ejecuta el bucle `TaskUWB` sin interrupciones de Wi-Fi ni del jitter de red.
*   **Core 0 (comunicaciones)**: gestiona Wi-Fi, MQTT y el servidor web (`TaskComms`). Así la latencia de red no bloquea la medición UWB.

### 2. Implementación FreeRTOS
*   **TaskUWB**: prioridad alta. Gestiona el chip DW3000, la máquina de estados DS-TWR y calcula la posición con WLSQ + filtro de Kalman.
*   **TaskComms**: prioridad más baja. Lee las posiciones calculadas de una cola y las publica por MQTT y WebSockets.
*   **Comunicación entre tareas**:
    *   **Cola (`uwbQueue`)**: pasa estructuras `TagDataPacket` del Core 1 al Core 0 de forma segura.
    *   **Mutex (`dataMutex`)**: protege variables globales compartidas para evitar condiciones de carrera al leer/escribir estado.

### 3. Protocolo DS-TWR (medición de distancia)
Se implementa **Double-Sided Two-Way Ranging (DS-TWR)**. A diferencia de
Single-Sided TWR, cancela la deriva de reloj de primer orden entre tag y ancla.
No es por sí solo una garantía de precisión: las cifras disponibles y sus
límites están en la sección de estado.
*   **Paso 1 (Poll)**: el tag envía un mensaje Poll.
*   **Paso 2 (Response)**: el ancla responde con un mensaje Response.
*   **Paso 3 (Final)**: el tag envía un mensaje Final con marcas de tiempo.
*   **Paso 4 (Report)**: el ancla calcula el tiempo de vuelo y devuelve al tag un Report con la distancia. El tag solo acepta el report si `getSenderID()` coincide con el ancla que está midiendo (un report de otra ancla se ignora).

Formato de datos
----------------
* Ranging: `uwb_ranging_YYYYMMDD_HHMMSS.csv`
  * Columnas: `Tag_ID,Timestamp_ms,Anchor_ID,Raw_Distance_m,Filtered_Distance_m,Signal_Power_dBm,Anchor_Status`
* Posiciones: `uwb_positions_YYYYMMDD_HHMMSS.csv`
  * Columnas: `timestamp,tag_id,x,y,z,anchor_1_dist,anchor_2_dist,anchor_3_dist,anchor_4_dist,anchor_5_dist,anchor_6_dist,device_timestamp`
  (las capturas antiguas pueden no tener `z` y/o `device_timestamp`).

Estado y evidencia (2026-12)
----------------------------
HEAD de referencia: `22852e00` (2026-12-09). El TFG 2025 **sí midió hardware
real**: 5 anclas + 1 tag, futsal, con los resultados de la tabla siguiente.
Este HEAD es una evolución posterior (6 anclas + 1 tag, firmware TDMA de 2
tags a 33 ms) y **no está validado en placa**: su cadena UWB/CSI solo está
probada en host, emulador, simulador y replay. No hay captura real con verdad
de altura (`z_true`) ni datos de una vivienda instrumentada. El detalle y el
archivo histórico están en
[`docs/RESUMEN_VALIDACION.md`](docs/RESUMEN_VALIDACION.md); el protocolo de
captura de altura, todavía no ejecutado, está en
[`docs/PROTOCOLO_Z.md`](docs/PROTOCOLO_Z.md).

### Línea base medida del TFG 2025

Resultados del TFG original (2025), medidos con hardware real. No describen
este HEAD: aquí se evoluciona a 6 anclas + 1 tag y a un firmware TDMA de 2
tags, todavía no probado en placa. Etiquetas: MEDIDO (campaña real), NO
PROBADO (sin medida), CALCULADO (aritmética) y LEÍDO (fuentes externas).

| Métrica | Valor | Etiqueta |
|---|---|---|
| Hardware | 5 anclas + 1 tag MakerFabs ESP32-UWB-DW3000; anclas a 1,8-2,0 m | MEDIDO |
| Escenario | Pista de futsal; un solo tag | MEDIDO |
| TDMA | Slot de 40 ms, monotag (25 Hz de slot) | MEDIDO |
| MQTT | 13-18 Hz | MEDIDO |
| Latencia extremo a extremo | 98 ms media / P95 112 ms | MEDIDO |
| Precisión global (x/y) | P95 27,6 cm | MEDIDO |
| Disponibilidad | 97 % | MEDIDO |
| Pérdida | <2 %; 92 % de gaps <50 ms | MEDIDO |
| GDOP | <2,1 | MEDIDO |
| Tolerancia a fallos | Pierde 2 anclas con <20 % de pérdida de precisión | MEDIDO |
| Algoritmo | Trilateración adaptativa + doble Kalman | MEDIDO |
| Autonomía | 9-11 h | NO PROBADO (teórica) |
| Coste | ~70 €/tag; pista completa 8 anclas + 5 tags = 1.094 € (218,80 €/jugador; 132 €/jugador con 12 tags) | CALCULADO |
| Comparativa EPTS | Kinexon 1.000-1.500 €/jugador + licencia; Catapult 600 €/jugador/año; Second Spectrum >25.000 €/pista | LEÍDO (fuentes externas) |
| z | No validada; Nico la reporta poco fiable | NO PROBADO |
| CSI, multi-tag, vivienda, clínica | Fuera del alcance del TFG 2025 | NO PROBADO |

Límites del TFG 2025: un tag, 5 anclas, futsal, sin `z` validada (Nico la
reporta poco fiable), sin CSI y sin multi-tag; no es vivienda ni validación
clínica. No confundir las dos líneas base: el TFG 2025 midió 5 anclas + 1 tag
con slot TDMA de 40 ms y 13-18 Hz MQTT; este HEAD configura 6 anclas + 1 tag y
un firmware TDMA de 2 tags (33 ms por slot, ~15 Hz/tag de diseño, no medido en
placa). Los CSV históricos de este repo dan 18,5-19,2 Hz con `NUM_TAGS=2`; el
15 Hz es diseño/emulador, no una medida.

### Estado del HEAD 22852e00

No validado en placa. La tabla siguiente resume la evidencia de este árbol:

| Elemento | Estado | Evidencia y límite |
|---|---|---|
| Cadena UWB/CSI en host/emu/sim/replay | MEDIDO en host | Código del firmware con mocks, emulador de canal y replay de CSV; no equivale a radio, SPI ni Wi-Fi reales |
| Altura `z` | SIMULADO | Solo emulador; no hay `z_true` ni captura real con verdad de altura |
| Fusión Rust UWB+CSI | SIMULADO | Solo se ejecuta con `experiment_ranges` y `evidence=SIMULATED`; el firmware no emite esos campos |
| Consumidor en vivo | SIMULADO / NO PROBADO | Sin `experiment_ranges`, el modo queda en `UWB_ONLY_CSI_ADVISORY`; no hay refinado real |
| CSI | SIMULADO + datasets públicos reales offline | Es advisory: no asocia persona-CSI y no suprime alarmas |
| MQTT del tag | NO PROBADO en seguridad | Tag anónimo contra un broker fijo; sin auth/TLS; Mosquitto/TLS/ACL son ejemplos no probados |
| Hardware de este HEAD, casa real, z real, fusión real | NO PROBADO | El TFG 2025 sí midió 5/1 en pista; este HEAD (6 anclas + 1 tag, firmware TDMA de 2 tags) + CSI no tiene despliegue físico ni verdad externa |

En vivo, el firmware publica el fix UWB ya calculado, pero no publica rangos
por ancla con edad e incertidumbre. Por eso el consumidor no invoca el solver
de fusión y se queda en `UWB_ONLY_CSI_ADVISORY`. CSI se usa como observación
de presencia por habitación/nodo, nunca como identidad de la persona ni como
autoridad de alarma.

### Rendimiento y límites

| Métrica | Valor | Etiqueta |
|---|---|---|
| Cadencia nominal, 2 tags x 33 ms | ~15 Hz/tag (ciclo de 66 ms) | Diseño/emulador |
| Cadencia en CSV históricos | 18,5-19,2 Hz con `NUM_TAGS=2` | MEDIDO en capturas antiguas, no reproducido en esta revisión |
| 4 tags con slot de 33 ms | ~7,6 Hz/tag (ciclo de 132 ms) | Diseño/emulador; precisión degradada en sprint |
| Estático, 6 anclas a 0,8/1,8 m | xy CEP95 ~0,05 m; z RMSE 0,32-0,48 m | SIMULADO (emulador); `z` es el eje débil de esta geometría |
| Paseo | xy CEP95 ~0,19 m; z RMSE ~0,22 m | SIMULADO (emulador) |
| Precisión en hardware de este HEAD | Sin cifra | NO PROBADO; el TFG 2025 midió P95 27,6 cm con 5/1 |
| Latencia sub-25 ms de este HEAD, más de 2 tags reales, coexistencia Wi-Fi/SPI, calibración de retardo de antena | Sin cifra | NO PROBADO; el TFG 2025 midió 98 ms con 5/1 |

No se deben citar como medidos los valores de este HEAD que no coincidan con
esta tabla. La línea base de hardware real de referencia es la del TFG 2025
(5/1, P95 27,6 cm, 13-18 Hz); no incluye `z` válida, CSI ni multi-tag. La
altura de este HEAD solo está evaluada en el emulador: no se puede afirmar
una `z` fiable en una instalación real.

### Fusión UWB+CSI

La fusión real UWB+CSI **no se ha ejecutado**. El solver Rust
(`modules/csi/fusion/range-constraint`) existe y tiene tests, pero el
consumidor solo lo llama si el mensaje trae `experiment_ranges` y
`evidence=SIMULATED`; el firmware actual no emite ninguno de los dos. En vivo
no hay asociación persona-CSI: CSI aporta presencia/actividad por nodo y
habitación, es advisory y no suprime alarmas. El fallback UWB-only existe en
el solver y el consumidor etiqueta el fallo
(`UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED`), pero no se ejercita en vivo porque el
solver no se invoca. Ver
[`docs/ARQUITECTURA_FUSION.md`](docs/ARQUITECTURA_FUSION.md).

### Pruebas

| Banco | Cantidad | Nota |
|---|---|---|
| Funciones de test Python | 635 | Repartidas por el repo; no todas se ejecutan en un único runner |
| `#[test]` Rust | 131 | 22 del solver de fusión + 109 del crate vendorizado `vitals` |
| Ficheros SQL de pruebas | 11 | `supabase/tests/` |
| Tests de `tools/test_z_analysis.py` y `tools/test_calibrate_anchor_bias.py` | 2 ficheros | Existen, pero no están incluidos en ningún runner; hay que lanzarlos a mano |

Un recuento de `#[test]` no es un recuento de tests del solver: 109 de los 131
pertenecen al crate vendorizado `vitals`, no a la fusión.

### MQTT y seguridad

* El tag publica en `uwb/tag/<TAG_ID>/status` contra `10.42.0.1:1883` por
  defecto, sin usuario, password ni TLS (comportamiento actual intacto).
  El sketch admite auth/TLS OPCIONAL en compilaci��n: `MQTT_USER`/`MQTT_PASS`,
  `MQTT_USE_TLS`, `MQTT_CA_CERT` y `MQTT_PORT` (ver el comentario del sketch).
  TLS real exige broker TLS y una CA verificada; sin CA el tag no conecta
  (fail closed, no usa `setInsecure`). No hay certificados inventados.
* El servicio local usa MQTT 3.1.1 QoS0 solo en loopback, tambiǸn sin
  auth/TLS/ACL. No se debe exponer a una red real.
* Las configuraciones de Mosquitto, TLS y ACL del repo son ejemplos: no estǭn
  probadas contra hardware ni contra un broker real.

### Huecos conocidos (2026-12)

Estos puntos limitan lo que se puede afirmar y deben resolverse antes de un
despliegue o de una defensa como resultado positivo:

* (Resuelto 2026-12, software) `z_clamped=True` ya NO rechaza el fix: el
  consumidor acepta `x`/`y`, marca `z_valid=false`/`z_clamped=true` y `Product`
  no usa esa `z` en baseline/reglas. Sigue faltando validarlo con hardware.
* La frescura usa la hora de recepción y `at_ns=now` para todos los rangos; no
  hay edad ni incertidumbre por rango.
* (Resuelto 2026-12) La frescura CSI ya es independiente (`csi_max_age_ms`,
  2000 ms por defecto); `max_age_ms` UWB sigue en 500 ms. CSI sigue sin
  `boot_id` ni identidad de sesión.
* El warmup del baseline usa `t > 15` en tiempo absoluto, no relativo al
  inicio de la sesión.
* (Resuelto 2026-12) Los tres consumidores de zonas (`mqtt/zones_plan.py`,
  `tools/scan-room/zones.py`, `eldercare/rules.py`) delegan en una sola
  fuente, `mqtt/zones_core.py`; tests de paridad cubren prioridad,
  `z_min`/`z_max` y borde.
* TDMA/SNTP es frágil: sin SNTP sincronizado el slot cae a `millis()` y las
  fases de dos tags no están alineadas; 15 Hz es diseño/emulador, no una
  garantía en placa.
* (Resuelto 2026-12, software) `ANCHOR_BIAS_M` tiene `NUM_ANCHORS` entradas
  indexadas por posición interna 0-based (fila `anchorsPos[ii]`), no por ID
  físico; `tools/check_firmware_config.py` compara sketch y JSON. La
  calibración real sigue pendiente de medición.
* (Resuelto 2026-12) El solver tiene `timeout` configurable
  (`solver_timeout_s`, 2 s por defecto) y un timeout devuelve UWB-only con
  error, sin bloquear el pipeline.
* `Product` muta estado antes de procesar las alertas; un fallo en alertas
  deja estado ya actualizado.
* El ejemplo de producto necesita `cargo build` del solver en un checkout
  limpio (ver arriba).

Recursos técnicos
-----------------

### Documentación y soporte de Makerfabs
* **[ESP32 UWB DW3000 Wiki](https://wiki.makerfabs.com/)** - Documentación y tutoriales oficiales
* **[Repositorio GitHub](https://github.com/Makerfabs/Makerfabs-ESP32-UWB-DW3000)** - Ejemplos oficiales de firmware
* **[Datasheet DW3000](https://www.makerfabs.com/)** - Especificaciones técnicas de Qorvo/DecaWave
* **[Pruebas UWB indoor](https://www.makerfabs.com/)** - Benchmarks y guías de calibración

Licencia
--------
Este proyecto se distribuye con fines académicos para el Trabajo de Fin de Grado de la Universidad de Oviedo. El uso comercial está prohibido sin autorización expresa del autor.

Contacto
--------
Autor: Nicolás Iglesias García
Email: nicoiglesiasgarcia10@gmail.com  / uo288336@uniovi.es
Escuela Politécnica de Ingeniería de Gijón, Universidad de Oviedo
