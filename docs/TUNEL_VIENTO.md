# Túnel de viento: diseño maestro (software + HIL)

Estado: 2026-12-09, HEAD `22852e00`. Este documento es **DISEÑO**: fija qué
existe, qué se puede simular, qué exige hardware y cómo se decide si un
resultado es evidencia o solo una hipótesis. No hay banco HIL
(hardware-in-the-loop) construido, no hay captura nueva de vivienda y no hay
validación clínica. El TFG 2025 sí midió
un montaje UWB real de 5 anclas + 1 tag en futsal; el HEAD actual (6 anclas/1
tag, firmware de 2 tags, CSI) **no está validado en placa**.

Etiquetas: **MEDIDO** (ejecución o campaña con alcance declarado), **SIMULADO**
(datos o sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente). Un PASS de host no es
una placa, una vivienda ni una validación clínica.

Documentos hermanos: [TFM-PLAN.md](TFM-PLAN.md) (pregunta y experimentos
E1-E6), [PROTOCOLO_Z.md](../Indoor-UWB/docs/PROTOCOLO_Z.md) (campaña de altura),
[PROTOCOLO_CAPTURAS.md](../Indoor-UWB/docs/PROTOCOLO_CAPTURAS.md) (metadatos),
[FIDELIDAD_TUNEL.md](../Indoor-UWB/docs/FIDELIDAD_TUNEL.md) (qué fidelidad hay
y qué no), [AUDITORIA_TUNEL_2026-12.md](AUDITORIA_TUNEL_2026-12.md) (huecos,
re-adquisición, anclas bajas y matriz de la siguiente ronda),
[RESUMEN_VALIDACION.md](../Indoor-UWB/docs/RESUMEN_VALIDACION.md)
(estado del núcleo), [SALUD.md](SALUD.md),
[EMERGENCIAS-112.md](EMERGENCIAS-112.md) y [ROADMAP.md](ROADMAP.md).

## 1. Propósito y límites

El túnel es un banco reproducible para responder preguntas de ingeniería antes
de gastar placas o de prometer un producto:

- ¿Qué error xy y z da una geometría de anclas, una tasa y un canal?
- ¿Qué detector de caída, estancia o inactividad se degrada y cuánto?
- ¿Qué cambia al pasar de simulación a HIL y de HIL a una vivienda real?
- ¿Qué afirmación se puede sostener con la evidencia disponible?

No es:

- una validación clínica ni un ensayo de eficacia;
- una certificación de radio, seguridad eléctrica, IP67 o ciberseguridad;
- un sustituto de una captura real con verdad externa;
- una forma de convertir un resultado SIMULADO en MEDIDO por cambiar la
  etiqueta.

La regla central: **primero se declara la pregunta, la verdad y la métrica;
después se ejecuta; al final se etiqueta**. Si falta verdad, hash de firmware o
geometría, el resultado es **NO PROBADO**, no un número provisional.

## 2. Piezas existentes y huecos

| Capa | Pieza | Ruta | Estado | Hueco |
|---|---|---|---|---|
| Orquestador software | `wind_tunnel.py`, `test_wind_tunnel.py` | `Indoor-UWB/tests/sim/` | **SIMULADO**: casa + trayectoria + `RangeSim` + solver LS + métricas; tasas 1/2/5/10/15 Hz | No emula firmware ni HIL; carga los JSON de `houses/` y usa `example_house()` como smoke test |
| Emulador con firmware real | `net.h`, `scenarios.cpp`, `emu_fall`, `multitag`, `slot_capacity`, `crosstalk`, `wander` | `Indoor-UWB/tests/host/emu/` | **MEDIDO** en host; radio/SPI no emulados | No hay HIL ni placa; el jitter interno no está descompuesto |
| Simulador de rangos y casas | `dw3000_sim.py`, `anchor_house.py`, `scenario_bench.py`, `anchor_sweep*.py` | `Indoor-UWB/tests/sim/` | **SIMULADO** con modelo calibrado de CSV | Pared, cuerpo y muebles son modelos gruesos; no son una sala medida |
| Backends RF | `ieee802154a.py` (CM1/CM2), `noise_heavytail.py`, `rt_channel_sionna.py` | `Indoor-UWB/tests/sim/` | **SIMULADO**; Sionna opcional | No calibrados contra la sala real; CM1/CM2 no son esta vivienda |
| Firmware y solver reales en host | `montecarlo.py`, `evaluate_alternatives.py`, `battery_z.py`, `firmware_filter_ref.py` | `Indoor-UWB/tests/sim/` | **MEDIDO** en host | No prueban SPI, radio, FreeRTOS ni Wi-Fi |
| Calibración | `calibrate_from_csv.py`, `z_bias_analysis.py`, `antenna_delay_cal.py`, `anchor_autocal.py` | `Indoor-UWB/tests/sim/` | **SIMULADO** + CSV real; `antenna_delay_cal` solo `--selftest` | No hay retardo de antena medido ni sesgos aplicados al firmware |
| Holdout y fidelidad | `validate_holdout*.py`, `FIDELIDAD_TUNEL.md` | `Indoor-UWB/tests/sim/`, `Indoor-UWB/docs/` | **SIMULADO** vs CSV real | No hay fidelidad global ni capturas nuevas; brechas declaradas |
| Casas sintéticas | 3 pisos españoles sintéticos, CC0, schema y validador | [`Indoor-UWB/tests/sim/houses/`](../Indoor-UWB/tests/sim/houses/) | **DISEÑO**; 3 layouts CC0, schema, validador y tests locales | No son viviendas reales; falta validar contra capturas |
| Hardware 3D | CAD paramétrico, BOM, impresión, montaje, antena, IP67, certificación | [`hardware/`](../hardware/) | **DISEÑO**; CAD, BOM y guía; sin prototipo impreso | Sin prototipo construido, sin IP67/CE ni antena medidas |
| Detectores | Caída UWB/IMU, zonas, estancia, inactividad, baño, eldercare | `Indoor-UWB/tests/host/emu/`, `Indoor-UWB/eldercare/`, `Indoor-UWB/product/` | **SIMULADO**; reglas con umbrales supuestos | Sin caídas reales, sin mayores, sin validación clínica |
| Producto y servicio | `lazarillo.py`, `service.py`, panel loopback | `Indoor-UWB/product/`, `Indoor-UWB/service/` | **MEDIDO** en host/loopback | No desplegado; sin MQTT/TLS real ni hardware |
| HIL | Orquestador, placas, conmutación, verdad externa | No existe | **DISEÑO** | Todo el banco físico |

El detalle de fidelidad y sus brechas está en
[FIDELIDAD_TUNEL.md](../Indoor-UWB/docs/FIDELIDAD_TUNEL.md); no se repite aquí.
La conclusión vigente es que no hay un porcentaje global de fidelidad y que el
núcleo del ruido real medido en CSV es aproximadamente 1,4-2,5 cm con outliers
raros y ceros, no un gaussiano limpio de 5 cm. La
[AUDITORIA_TUNEL_2026-12.md](AUDITORIA_TUNEL_2026-12.md) añade la medición SIL
de re-adquisición, pérdida de anclas bajas y DOP vertical, y prioriza la
matriz de la siguiente ronda; no cambia este diseño ni valida hardware.

Hay dos caminos SIL y no son intercambiables:

| Camino | Qué ejecuta | Sirve para | No sirve para |
|---|---|---|---|
| `wind_tunnel.py` | Casa + trayectoria + `RangeSim` + solver LS + métricas | Barridos rápidos de geometría, tasa y canal | Validar el firmware real ni su jitter |
| `tests/host/emu` | Código del firmware extraído + `net.h` | Probar filtros, TDMA, caída y fallos con lógica real | Radio, SPI, Wi-Fi ni antena reales |

El orquestador rapido ya modela el barrido secuencial de anclas dentro del
slot TDMA (`--sweep-ms`, 33 ms = slot del firmware): medido en
`Indoor-UWB/tests/results/wind_tunnel_sweep.md`, el skew a 1 m/s es ~1 cm de
RMSE xy y no mueve las metricas con el canal del banco, asi que no es la
brecha dominante frente a placa.

El primer orquestador incluye `example_house()` y un parser de casa; el schema
autoritativo debe ser el de `houses/` y el ejemplo queda como smoke test, no
como una segunda fuente de datos.

## 3. Arquitectura del túnel

El túnel tiene dos caminos SIL que comparten escenario y métricas: el
orquestador rápido (`wind_tunnel.py`, solver LS, sin firmware) y el emulador con
firmware real (`tests/host/emu`). HIL sustituye el canal simulado por placas y
verdad externa, pero mantiene el mismo contrato de informe.

```
casas (houses/) + hardware/ + trayectoria + verdad externa
        |
        v
canal UWB: LOS/NLOS, bias por ancla, antenna delay, outliers,
           reloj, cadencia, dropouts, multi-tag
        |
        v
firmware real extraído + solver + filtros
        |
        +--> IMU/wearable (colocación, 50-100 Hz) --> detector de caída
        |
        +--> zonas/estancia/inactividad/baño --> eldercare
        |
        v
métricas + informe (JSON/MD) con etiqueta, hash y semilla
```

| Etapa | Entrada | Salida | Interfaz |
|---|---|---|---|
| Escenario | Casa, anclas, trayectoria, semilla | Verdad de posición y eventos | JSON versionado; `houses/` manda |
| Canal UWB | Perfil LOS/NLOS, bias, antenna, outliers, reloj | Rangos por ancla y ciclo | Parámetros + semilla reproducible |
| Wearable | Colocación, tasa IMU, caída/ADL | Aceleración y eventos | Traza paramétrica o captura HIL |
| Firmware y detectores | Rangos/IMU | Fix, zonas, alertas candidatas | Código real extraído, no una reimplementación |
| Métricas | Verdad + estimación | RMSE, CEP95, fix rate, latencia, FPR, estancia | Informe con n, IC y etiqueta |
| HIL | Placas + verdad + fallos inyectados | Rangos y tiempos reales | Misma interfaz; etiqueta **MEDIDO-HIL** |

Reglas de interfaz:

- Cada registro lleva `source` (`SIMULADO`, `MEDIDO-HIL`, `MEDIDO-CAMPO`),
  `firmware_sha256`, `boot_id`, geometría, configuración y semilla.
- La verdad externa es obligatoria para exactitud. Sin verdad solo hay
  dispersión, no error.
- Un experimento se reproduce con una orden y semilla fija; el informe guarda
  el hash del firmware y de la configuración.
- Los datos de una casa o una persona declarados held-out no se usan para
  calibrar ni ajustar umbrales.
- HIL no es campo: mide radio, SPI, temporización y fallos controlados en un
  banco, no usabilidad, aceptación ni adherencia.

## 4. Datasets de casas

Las casas viven en
[`Indoor-UWB/tests/sim/houses/`](../Indoor-UWB/tests/sim/houses/): **3 pisos
españoles sintéticos CC0**, con schema y validador. Este documento no duplica
el schema ni los planos; solo fija el contrato de consumo del túnel.

| Requisito de importación | Para qué |
|---|---|
| Versión, licencia CC0 y procedencia | Reproducibilidad y atribución |
| Geometría de paredes, huecos, puertas y habitaciones | Traza de rayos, NLOS y zonas |
| Candidatos de ancla y restricciones de montaje | Optimización de geometría |
| Trayectorias y rutinas ADL | Estancia, inactividad, baño, sueño y caída |
| Materiales y mobiliario | Sionna RT y atenuación; si no hay, modelo declarado |
| Metadatos y validador | Rechazo de casas incompletas o inventadas |

Uso previsto: smoke test, LOS/NLOS, estancia, baño, sueño, caída y comparación
entre tipologías. Una casa completa se reserva como held-out antes de mirar
resultados. Si el schema de `houses/` cambia, se adapta el importador; no se
crea una segunda copia de los datos. `wind_tunnel.example_house()` es un smoke
local: no sustituye al schema ni a las 3 casas CC0.

Una vivienda real no entra por esta vía: exige consentimiento, minimización,
DPIA si procede y un protocolo de captura separado. Los datos CC0 sintéticos y
los datos de una persona no se mezclan.

## 5. Hardware físico y 3D

El CAD, el BOM, la impresión, el montaje, los ensayos, la antena, la IP67 y la
certificación viven en [`hardware/`](../hardware/). El túnel necesita que el
hardware real y el simulado compartan:

- envolvente, soporte y orientación de antena del tag y del ancla;
- altura y geometría de montaje, con tolerancia declarada;
- colocación del tag: pulsera, colgante, pecho, cintura o tobillo;
- alimentación, carga, consumo y temperatura;
- interfaz serie/USB para HIL y registro de rangos crudos.

El túnel no diseña la antena ni arregla un montaje: mide su efecto. Un cambio de
soporte, de carcasa o de orientación invalida una calibración anterior y exige
repetir la campaña de antenna delay y bias. La IP67 y la certificación no se
declaran por diseño; necesitan ensayo y organismo, y quedan fuera del túnel.

## 6. Salud y 112 dentro del túnel

Salud: el túnel mide detección de caída (FPR, latencia, misses), inactividad,
ADL, estancia, baño y sueño como **bienestar**. No mide diagnósticos ni signos
vitales: la pastilla v2 no lleva PPG/ECG y no mide FC, SpO2, PA ni apnea. La
respiración/FC por UWB o CSI queda en laboratorio y reposo, sin diagnóstico.
Los criterios y el mapa regulatorio están en [SALUD.md](SALUD.md).

112: el túnel solo valida la cadena detección -> pre-alarma -> cascada familiar
-> botón manual que abre el marcador. Una app Android normal no puede llamar
automáticamente al 112; el auto-112 exige sistema/OEM, acuerdo, certificación,
legal y seguro, y se etiqueta Fase 6. El flujo, los límites de Android y el
guion están en [EMERGENCIAS-112.md](EMERGENCIAS-112.md).

La salud y el 112 no son experimentos de rendimiento aislados: una caída con
FPR alto o un botón que promete una llamada que no existe son fallos de
producto, no solo métricas malas. Por eso sus criterios de salida incluyen
revisión legal/clínica y no se cierran solo con un PASS de simulación.

## 7. Matriz de experimentos

### 7.1 Resultados de partida

| Evidencia | Valor | Etiqueta | Límite |
|---|---|---|---|
| TFG 2025, 5 anclas + 1 tag, futsal | P95 27,6 cm xy; 97 % disponibilidad; 13-18 Hz; 98 ms media / P95 112 ms | **MEDIDO** hardware real | No es el HEAD, no es vivienda, sin z válida ni CSI |
| HEAD 6 anclas + 1 tag + firmware 2 tags | Sin captura en placa | **NO PROBADO** | Radio, SPI, temporización y cadencia real sin medir |
| z en la geometría actual | RMSE z 0,32-0,48 m en emulador | **SIMULADO** | Sin `z_true`; la tasa no arregla el sesgo |
| Caída, detector vigente en emulador | 6/6 a 7,8 Hz en un escenario; 0,70-0,82 s | **SIMULADO** con firmware real | No son caídas reales ni mayores |
| Caída, modelo paramétrico | 25/30 caídas lentas; colas de hasta 23,31 s; rápidas con máximo 13,95 s en una semilla | **SIMULADO** | Umbrales circulares; no es ROC clínica |
| Vitales CSI | BPM exacto en sintético; 19-26 BPM en amplitud real sin ground truth | **SIMULADO** / laboratorio | No es diagnóstico ni monitorización validada |

### 7.2 Matriz principal

| ID | Pregunta | Variables | Escenario / dato | Métricas | Herramienta | Etiqueta | Fase |
|---|---|---|---|---|---|---|---|
| TE-01 | ¿Qué geometría hace usable la z? | Alturas 0,1/2,5 m, coplanar vs diversa, 4/6/8/12 anclas | Casa sintética + rejilla | RMSE xy/z, GDOP vertical, fix rate, sesgo | `wind_tunnel.py`, `z_bias_analysis.py`, `anchor_optimize.py`, `anchor_sweep.py`, `battery_z.py` | **SIMULADO** | P0 |
| TE-02 | ¿Qué tasa basta para posición, caída y estancia? | 1, 2, 5, 10 y 15 Hz | Casa + trayectorias + caída/ADL | Fix rate, RMSE z, latencia, FPR, disponibilidad | `wind_tunnel.py`, `sensor_fusion_value.py`, `tag_comfort.py`, `emu_fall` | **SIMULADO** | P1 |
| TE-03 | ¿Pulsera, colgante, pecho, cintura o tobillo? | Colocación y orientación | Cuerpo cilíndrico + sala | Fracción LOS, sesgo z, detección de caída, FP por agitación | `tag_positions.py`, `tag_comfort.py` | **SIMULADO** | P1 |
| TE-04 | ¿Cuánto degradan NLOS, cuerpo y pared? | LOS/NLOS, persona, pared, mueble | Casa y pista | RMSE, outliers, disponibilidad, rechazos | `wind_tunnel.py`, `scenario_bench.py`, `anchor_house.py`, `ieee802154a.py` | **SIMULADO** | P0/P1 |
| TE-05 | ¿Se puede separar bias de antenna delay? | Bias por ancla, delay común/diferencial, calibración | Distancias conocidas + CSV | Sesgo residual, RMSE z/xy, transferencia | `z_bias_analysis.py`, `calibrate_from_csv.py`, `antenna_delay_cal.py` | **SIMULADO** / HIL | P0 |
| TE-06 | ¿Qué FPR y latencia tiene la caída? | IMU 50/100 Hz, UWB 1-15 Hz, colocación | Caída, sentarse, agacharse, sofá, tag soltado | Sensibilidad, FPR/día, latencia, misses | `sensor_fusion_value.py`, `imu_fall_rules_sim.py`, `imu_shimfall_explore.py`, `emu_fall` | **SIMULADO** | P1 |
| TE-07 | ¿Se distingue estancia, inactividad, baño y sueño? | Zona, permanencia, transición, puerta | Casa sintética + rutina ADL | Exactitud de zona, error de tiempo, latencia, UNKNOWN | `wind_tunnel.py`, `anchor_house.py`, `scenario_bench.py`, `eldercare/` | **SIMULADO** | P1 |
| TE-08 | ¿Aguanta el TDMA con 2 tags y más? | 2 tags HEAD, 6-12 tags, slots | Emulador con firmware real | Cadencia, colisiones, starvation, fix rate | `multitag.cpp`, `slot_capacity.cpp`, `crosstalk.cpp`, `emu_fall2.cpp` | **SIMULADO** host | P1 |
| TE-09 | ¿Qué pasa con reloj, wander y dropouts? | ±ppm, wander, pérdida en ráfaga, ceros | Canal + trazas | Disponibilidad, recuperación, outliers, gaps | `net.h`, `noise_heavytail.py`, `run_wander_tests.sh`, `trace_inventory.py` | **SIMULADO** | P1 |
| TE-10 | ¿La calibración transfiere entre días y casas? | Sesión, día, casa, persona | CSV real + sintético held-out | Error de transferencia, deriva, sesgo | `validate_holdout*.py`, `calibrate_from_csv.py` | **SIMULADO** / CSV | P1 |
| TE-11 | ¿Cuánto cuesta en batería y confort? | Tasa, potencia, peso, volumen | Wearable | Autonomía, ciclos, temperatura, confort | `tag_comfort.py`, `battery_z.py` | **SIMULADO** / **DISEÑO** | P2 |
| TE-12 | ¿La cadena de producto etiqueta bien? | Zonas, eldercare, alertas | Producto offline | Etiqueta, cola, idempotencia, no-112 | `product/`, `service/` | **MEDIDO** host | P0 |
| TE-13 | ¿Qué cambia en placa? | Radio, SPI, FreeRTOS, Wi-Fi, antena | HIL estático y dinámico | Rango crudo, jitter, latencia, bias, fix rate | HIL (no existe) | **DISEÑO** | P0 |
| TE-14 | ¿Cómo falla el sistema? | Ancla apagada, obstrucción, reboot, 2 tags | HIL con fallos inyectados | Recuperación, disponibilidad, falsos fixes | HIL (no existe) | **DISEÑO** | P1 |
| TE-15 | ¿Funciona en una vivienda real? | Instalación, muebles, personas, rutina | Piso real con consentimiento | Cobertura, error, usabilidad, privacidad | Protocolo de campo | **DISEÑO** | P2 |
| TE-16 | ¿El 112 manual y la cascada son seguros? | Botón, dialer, guion, acuse, timeout | App + simulacro | Se abre el dialer, no se llama solo, acuse, tiempo | Tests app + simulacro | **DISEÑO** / **SIMULADO** | P0/P1 |

Las filas TE-01 a TE-12 se pueden ejecutar hoy en host con el código y los CSV
existentes, con las limitaciones de cada herramienta. TE-13 a TE-16 no se pueden
cerrar sin placa, app en móvil real o revisión legal.

### 7.3 Matriz de tasa

Hipótesis de trabajo, no recomendación: UWB a 1-5 Hz para posición, estancia y
contexto; IMU a 50-100 Hz para caída. La z no se arregla subiendo la tasa: exige
apertura vertical real (anclas arriba y abajo) y calibración.

| Tasa UWB | Uso a evaluar | Qué debe medir el túnel | Riesgo |
|---|---|---|---|
| 1 Hz | Presencia, estancia, tendencia | Fix rate, transiciones, latencia de zona | Caída y cambios rápidos fuera de alcance |
| 2 Hz | Estancia y rutina lenta | Error de permanencia, UNKNOWN | Poca evidencia para caída |
| 5 Hz | Estancia + candidato de caída | Latencia, FPR, z en movimiento | Compromiso a validar |
| 10 Hz | Caída y trayectoria | Latencia, z, disponibilidad | Batería y aire UWB |
| 15 Hz | Diseño/emulador del HEAD | Cadencia real, colisiones, jitter | No es garantía en placa |

La tasa de 15 Hz del HEAD es diseño/emulador; los CSV históricos dan 18,5-19,2
Hz y el TFG 2025 midió 13-18 Hz con 5/1. No se traslada una cifra de una línea a
otra.

### 7.4 Matriz de colocación y caída

| Colocación | Ventaja | Límite | Qué medir |
|---|---|---|---|
| Pulsera | Uso cómodo, pulso/brazo | Agitación, FP, sombra de cuerpo | FPR por agitación, LOS, latencia |
| Colgante | Cerca del pecho, visible | Balanceo, contacto con ropa | Sesgo z, falsos impactos |
| Pecho/arnés | Mejor caída y z | Menos aceptación | Sensibilidad, confort |
| Cintura/clip | Compromiso | Se puede soltar | Tag soltado vs caída |
| Tobillo | Marcha y z baja | FP permanente con regla z baja | Marcha, FP, comodidad |

Ninguna colocación se declara ganadora sin HIL y campo. La simulación solo
ordena hipótesis y evita combinaciones absurdas.

## 8. Banco físico mínimo

| Elemento | Uso | Estado |
|---|---|---|
| 7 placas actuales (6 anclas + 1 tag) | Baseline del HEAD | Existen según el repo; **NO PROBADAS** en esta evolución |
| Segundo tag | Validar el firmware TDMA de 2 tags | Necesario; no consta que exista |
| Soportes a dos alturas (p. ej. 0,3 m y 2,2 m) | z no coplanar | **DISEÑO** |
| Cinta métrica o láser | Verdad de posición y distancias | **DISEÑO** |
| Trípodes y montajes rígidos | Repetibilidad y orientación | **DISEÑO** |
| Router 2,4 GHz dedicado | Coexistencia Wi-Fi/UWB | **DISEÑO** |
| PC con USB y registro serie | Orquestador HIL | **DISEÑO** |
| 2-3 ESP32-S3 | CSI en la misma sala (E4/E5) | Opcional; no integrado |
| Panel o persona para NLOS | NLOS controlado | **DISEÑO** |
| Móvil Android real | App, SOS, dialer, kiosk | La app existe; **NO PROBADA** en móvil real |
| Cargas y conmutación de alimentación | Fallos de ancla y reboot | **DISEÑO** |

Procedimiento mínimo de calibración: mismo firmware, canal, preamble y
orientación; LOS limpio; distancias conocidas de 2, 3 y 5 m; al menos 200
rangos válidos por par; mediana; leer el delay actual antes de escribir; aplicar
la corrección a todas las unidades de la red. Sin ese procedimiento, el bias y
el antenna delay no son identificables por separado.

### 8.1 Diseño HIL mínimo

| Pieza HIL | Función | Interfaz |
|---|---|---|
| Orquestador PC | Flashea, arranca y para; lanza escenarios; recoge serie; alinea verdad y tiempo | CLI + JSON de resultado |
| Placas reales | Tag y anclas con el firmware del HEAD; 6+1 y, si se valida TDMA, 2 tags | Serie/USB; `boot_id`, versión y hash |
| Conmutación de alimentación | Apagar, reiniciar o dejar sin respuesta un ancla | Relé/USB con registro |
| Verdad externa | Rejilla de cinta/láser; mocap o visión si está disponible | CSV/JSON con tolerancia |
| Reloj | SNTP o marca de host; registrar desfase y reinicios | `timestamp`, `boot_id` |
| Fallos | Ancla caída, obstrucción, cuerpo, pérdida de tramas, 2 tags | Escenario reproducible |
| Salida | Rangos crudos, estados, fixes y tiempos | Mismo contrato que SIL, `source=MEDIDO-HIL` |

HIL sirve para validar radio, SPI, temporización, antenna delay y fallos
controlados; no demuestra usabilidad, aceptación, adherencia ni seguridad
clínica. Un resultado HIL favorable no autoriza a saltarse la campaña de
vivienda ni la revisión legal.

No se compra ni se instala hardware como parte de este documento. El banco HIL
es un diseño hasta que exista una campaña con placas, verdad externa y registro
de rangos crudos.

## 9. Qué se puede simular y qué no

| Se puede simular | No se puede simular (con la evidencia actual) | Cómo se cierra |
|---|---|---|
| Geometría, alturas, número de anclas | Radio real, SPI, FreeRTOS, Wi-Fi y su jitter | HIL y placa instrumentada |
| LOS/NLOS, bias, outliers, dropouts, reloj | Airtime real de la configuración de radio | HIL + parámetros del estándar |
| Solver y filtros del firmware real | Antenna delay separado del bias de canal | Campaña de calibración por unidad |
| Trayectorias, casa, zonas, estancia | Paredes, cuerpo y muebles reales | Sionna RT calibrado + captura |
| IMU paramétrica y reglas de caída | Caídas reales, ADL y aceptación de mayores | HIL + campo con consentimiento |
| Métricas y comparación antes/después | Fidelidad global, certificación, clínica | Campañas y revisión externa |

Lo que ya se sabe: el emulador es conservador en el núcleo del ruido (5 cm
frente a 1,4-2,5 cm medidos en CSV), pero durante mucho tiempo no tuvo la cola
impulsiva ni los ceros; `net.h` ya los admite. IEEE 802.15.4a CM1/CM2 reproduce
PDP residenciales y el sesgo leading-edge de CM2 (medio 0,31 m en el modelo,
>30 cm en 26 %), pero no es esta vivienda. Sionna RT da coherencia geométrica
(LOS 19,162 ns frente a 19,16 ns en la sala de prueba), no verdad RF calibrada.
Los modelos de pared y cuerpo de `anchor_house`/`scenario_bench` son gruesos y
cualitativos. No existe un porcentaje único de fidelidad.

## 10. Fases y criterios de salida

| Fase | Objetivo | Incluye | Criterio de salida |
|---|---|---|---|
| P0 | Túnel software v1 + casas v1 + HIL mínimo | Importador de casas, baseline reproducible, etiquetas y hashes; 7 placas, serie, calibración estática, dos alturas y verdad externa | Una orden reproduce el baseline con semilla fija y escribe informe con etiqueta; el informe declara si el número viene de `wind_tunnel.py` o del emulador con firmware; el validador de `houses/` acepta las 3 casas; HIL inventory/flash/log funciona; al menos un tag y tres anclas tienen antenna delay medido; la z estática con dos alturas se compara con verdad y se etiqueta **MEDIDO-HIL** o **NO PROBADO**. Sin estos datos no se afirma z ni cadencia |
| P1 | Campaña de la matriz en software + HIL | TE-02 a TE-10 y TE-13/TE-14; tasa, colocación, LOS/NLOS, caída, estancia, multi-tag, reloj, calibración y fallos | Cada celda de la matriz tiene informe con n, IC o dispersión, semilla y límite; thresholds de caída congelados antes del held-out; una casa/persona held-out no usada para calibrar; HIL reproduce al menos un escenario y sus fallos; las diferencias con el emulador se documentan, no se ocultan |
| P2 | Campo y pre-certificación | TE-15/TE-16; piso real, instalación, usabilidad, privacidad, IP67/antena, pre-ensayo EMC/RF, salud y 112 con revisión externa | Captura real con verdad y consentimiento; instalación repetible; informe de cobertura y límites; revisión legal/clínica; pre-ensayo de radio/seguridad; ninguna promesa de producto sanitario, teleasistencia o auto-112 sin acuerdo y certificación |

Para la z se usan los umbrales propuestos de
[PROTOCOLO_Z.md](../Indoor-UWB/docs/PROTOCOLO_Z.md) como criterio de trabajo:
GDOP vertical ≤ 3, |sesgo z| ≤ 0,10 m, RMSE z ≤ 0,25 m, p95 |error z| ≤ 0,40 m,
RMSE xy ≤ 0,15 m y fix ≥ 95 %. Son una propuesta revisable, no resultados; se
congelan antes de la campaña y no se rebajan después de ver los datos.

Reglas de parada:

- Si la z no mejora con anclas a dos alturas y calibración, no se declara z
  fiable; se mantiene `z` como estimación o se retira del producto.
- Si HIL no reproduce la temporización del emulador, se corrige el túnel antes
  de tocar el algoritmo.
- Si el FPR de caída no es aceptable con ADL, no se activa auto-112 ni se
  promete detección.
- Si no hay acuerdo legal con el 112, el flujo se queda en botón manual.
- Si una métrica no tiene verdad externa, se etiqueta **NO PROBADO**.

## 11. Relación con otros documentos

| Documento | Qué aporta | Qué no se duplica aquí |
|---|---|---|
| [TFM-PLAN.md](TFM-PLAN.md) | Pregunta, E1-E6, hardware que falta | Experimentos académicos y calendario |
| [PROTOCOLO_Z.md](../Indoor-UWB/docs/PROTOCOLO_Z.md) | Rejilla, alturas, verdad y criterios de z | Procedimiento de campaña de altura |
| [PROTOCOLO_CAPTURAS.md](../Indoor-UWB/docs/PROTOCOLO_CAPTURAS.md) | Metadatos, hash, boot_id, invalidación | Contrato de captura |
| [FIDELIDAD_TUNEL.md](../Indoor-UWB/docs/FIDELIDAD_TUNEL.md) | Qué modela el emulador y qué falta | Brechas de fidelidad y archivo histórico |
| [RESUMEN_VALIDACION.md](../Indoor-UWB/docs/RESUMEN_VALIDACION.md) | Estado medido/simulado del núcleo | Cifras del TFG y huecos |
| [SALUD.md](SALUD.md) | Métricas, evidencia y MDR | Mapa de salud |
| [EMERGENCIAS-112.md](EMERGENCIAS-112.md) | 112, Android, cascada y Fase 6 | Flujo de emergencia |
| [ROADMAP.md](ROADMAP.md) | Prioridades P0/P1/P2 y workstreams | Orden y criterios de producto |
| [hardware/](../hardware/) | CAD, BOM, montaje, antena, IP67 | Diseño físico |
| [houses/](../Indoor-UWB/tests/sim/houses/) | Pisos sintéticos, schema y validador | Datos de casa |

La regla final: el túnel sirve para **decidir con evidencia**, no para llenar
una tabla. Un resultado sin verdad, sin hash o sin etiqueta no es un resultado.
