# Plan del TFM: localización UWB + sensado RF pasivo (RuView / Radio-Vision)

Estado: borrador del asistente, 2026-10-29. Pensado para `docs/TFM-PLAN.md` en nicogarrr/lazarillo.
Este plan no se ha compilado ni ejecutado; las cifras de RuView y Radio-Vision son las que declaran sus propios READMEs, no medidas nuestras. El TFG 2025 sí tiene medidas de hardware (nota en la sección 1).

## 0. Decisiones abiertas de Nico (no tomadas aquí)

| Decisión | Efecto en el plan |
|---|---|
| 6 o 10 anclas | 6 = hardware ya comprado (README de Indoor-UWB: 6 anclas + 1 tag). 10 = rama `10-anclas`, pedir 4+ placas. El plan funciona con 6; con 10 se añade el experimento E3b (cobertura). |
| 2D o altura real | DECIDIDO por Nico (29 oct): no cerrar en 2D. Hacer fiable la z entra en el alcance del TFM, apoyándose en los repos existentes. Exige anclas a distinta altura (geometría no coplanar) y solver 3D; E3c pasa a ser experimento central. |
| Borrar rama 9 | Sin impacto en el plan. Antes de borrar, comprobar que no tenga datos (`uwb_data/`) que no estén en main. |

## 1. Punto de partida

> **Nota de alcance (2026-12): TFG 2025 medido vs. TFM actual abierto.**
> El TFG 2025 se midió con **5 anclas + 1 tag** en una pista de futsal: P95
> 27,6 cm (x/y), disponibilidad 97 %, MQTT 13-18 Hz, latencia extremo a
> extremo 98 ms media / P95 112 ms, GDOP <2,1, tolerancia a perder 2 anclas
> con <20 % de pérdida de precisión y trilateración adaptativa + doble Kalman.
> Sus límites: un tag, 5 anclas, futsal, **z no validada** (Nico la reporta
> poco fiable), sin CSI y sin multi-tag; no es vivienda ni validación clínica.
> El repo actual es una evolución posterior: 6 anclas + 1 tag (7 placas) y
> firmware TDMA de 2 tags a 33 ms (~15 Hz/tag de diseño, **no medido en
> placa**; los CSV históricos dan 18,5-19,2 Hz). Este TFM investiga **z
> fiable + UWB+CSI** con 6 o 10 anclas; no hay `z_true`, ni fusión real, ni
> hardware de esta evolución. Las cifras 5/1 no son evidencia del montaje
> 6/10 ni de la fusión, y la falta de validación del HEAD no borra la medida
> del TFG 2025.

**UWB propio (Indoor-UWB/, evolución del TFG)**
- Repo actual: 7x Makerfabs ESP32 UWB DW3000 (6 anclas + 1 tag), DS-TWR, FreeRTOS dual-core, WLSQ + Kalman, MQTT, CSV, replay y scripts de análisis. El TFG 2025 midió 5 anclas + 1 tag.
- Medido en esa revisión anterior (README, 28 nov 2025; no es la campaña final del TFG 2025): ~36 Hz, jitter estático ±10 cm (x) / ±9 cm (y), RMSE caminando ~0,20 m, latencia <25 ms. La línea base del TFG 2025 es la de la nota superior (5/1, 13-18 Hz MQTT, 98 ms).
- Medido en esa revisión anterior (analysis_report.txt, 10 dic 2025, punto fijo 3,9 / 2,0 m): error medio 0,184 m, RMSE 0,188 m, CEP95 0,242 m, deriva 10 s: 0,6 cm en x, -3,8 cm en y.
- Dato de Nico (WhatsApp, 29 oct, no medido por nosotros): x e y muy bien, pero la altura z no era nada fiable. Es el punto de partida del objetivo z del TFM. Con anclas casi coplanares, z es mal condicionada (GDOP vertical alto), por eso E3c exige anclas a distintas alturas y medir z con verdad-terreno propia.
- Límites de la revisión anterior: un solo punto de verdad-terreno, una sala, un tag, sin NLOS ni múltiples personas medidos, sin IMU (rama `15-implementar-imu` sin integrar). La campaña 5/1 del TFG 2025 amplía a pista de futsal, pero mantiene un tag, sin z validada, sin CSI ni multi-tag.
- Licencia: librería DW3000 bajo GPLv3; el resto sin licencia explícita. Hay que fijar una licencia para el TFM antes de publicar.

**RuView (ruvnet, MIT)**
- Sensado WiFi CSI con ESP32-S3 (~9 $/nodo; malla de 3-6 nodos ~54 $): presencia, respiración, actividad, pose 17 puntos.
- Aviso del propio README: el modelo de pose on-device es "first-cut" (PCK@20 = 3,0 %, por debajo de su objetivo) y la fusión RF con UWB "es sintética hasta validar con datos reales". Tratar sus claims de precisión como no verificados.
- Relevante para nosotros: ADR-144 (fusión con restricciones de rango UWB sobre anclas del world-graph). Estado "Accepted - partial": hay bloque implementado y testeado, pero "no UWB radio in fleet". Es decir, nadie lo ha probado con UWB real. Ese hueco es nuestra aportación.
- También: ADR-273 (modelo de mundo RF unificado), ADR-276 (mundos RF sintéticos), docs/calibration-guide.md, harness de ablación (ADR-145).
- Nota de procedencia: las rutas `docs/calibration-guide.md`, `Docs/AUDIT.md` y `ADR-*` de esta sección son rutas **de los repositorios upstream** (RuView @ `3686bc77` y Radio-Vision), no archivos locales: el árbol `RuView/` se retiró en `e029756c` y Radio-Vision nunca se copió (sin licencia publicada). Ver `UPSTREAM.md`. Ninguna de estas referencias es evidencia en placa.

**Radio-Vision (mariobro-3)**
- Sondeo activo en ESP32-S3: dos placas, TX con código espectral keyed, RX reconstruye la CIR; detector invariante a la ganancia (AGC) y al CFO. Una sola base de código C (`rv_dsp`) en host y chip.
- Declara AUC 0,53 para CSI estándar bajo 3 dB de saltos de AGC frente a 0,79 del suyo (simulado, no en aire).
- Aviso: el TX raw-IQ no cumple FCC en abierto. Modo `WIFI_CERTIFIED` sí es utilizable sin licencia; `RAW_DAC` solo en banco/carga ficticia. En España/UE habría que revisar ETSI antes de emitir.
- Es simulación + QEMU: validación en aire pendiente. Docs/AUDIT.md critica el demo CSI original (métrica no invariante a AGC).
- Falta confirmar su licencia (no hay fichero visto en el clon).

## 2. Qué se puede reutilizar

| Pieza | Fuente | Uso | Esfuerzo |
|---|---|---|---|
| Detector de movimiento invariante a ganancia (`rv_dsp`) | Radio-Vision | Presencia/movimiento como capa de contexto; comparar contra CSI de RuView | Medio (C, ESP-IDF 5.5) |
| Firmware CSI de nodo ESP32-S3 + agregador UDP | RuView | Capturar CSI real en la misma sala que el UWB | Bajo-medio |
| Calibración y guía de captura | RuView docs/calibration-guide.md | Protocolo de calibración y grabación | Bajo |
| Fusión por restricción de rango (ADR-144) | RuView | Modelo teórico para fusionar rangos UWB con CSI; implementarlo en Python sobre nuestros CSV, no portar el crate Rust entero | Medio |
| Harness de ablación (ADR-145) | RuView | Plantilla de la metodología de experimentos | Bajo |
| Pipeline MQTT/CSV/replay/analyze | Indoor-UWB | Base de adquisición y evaluación; ampliar con verdad-terreno multipunto | Bajo |
| Simulador físico y `validate/` | Radio-Vision | Generar escenarios sintéticos para comprobar el pipeline antes de medir | Bajo-medio |

No reutilizar: pose de 17 puntos de RuView (no validada y fuera del alcance de localización), sondeo `RAW_DAC` (regulatorio).

### Integración en el repo (condicional)

RuView y Radio-Vision se añadirían como submódulo solo si E4/E5 los usan de verdad. No se añaden ahora. Decisión de Nico (29 oct). Criterio: al llegar a S6 (montaje CSI) o antes si se usa código suyo para z, si se va a compilar o ejecutar código suyo, se añade entonces como submódulo fijado a un commit; si solo se toman ideas o ADRs, basta citarlos en la bibliografía.

## 3. Pregunta de investigación sugerida

¿Se puede hacer fiable la altura z de un sistema UWB indoor de bajo coste (hoy x,y bien, z no fiable) y cuánto aporta un sensado RF pasivo barato (CSI ESP32-S3) a la robustez en NLOS/oclusión, comparado con UWB solo?

Hipótesis: UWB da la posición métrica; CSI da presencia/movimiento sin tag y detecta NLOS. La fusión reduce el error en NLOS y permite seguir sin tag.

## 4. Experimentos

| ID | Experimento | Medida | Hardware |
|---|---|---|---|
| E1 | Línea base UWB multipunto: rejilla de ≥20 puntos con cinta/láser, 3 repeticiones, 6 anclas | RMSE, CEP95, sesgo por zona | Actual |
| E2 | Robustez UWB: LOS vs persona bloqueando vs mueble/pared | Error, outliers, % rangos rechazados | Actual |
| E3a | Efecto de geometría con 6 anclas (subconjuntos de 4/5/6 anclas) | Error vs nº de anclas, GDOP | Actual |
| E3b | (si 10 anclas) mismas pruebas con 10 | Ganancia marginal 6→10 | +4 placas |
| E3c (núcleo) | Solver 3D con anclas a ≥2 alturas (p. ej. a 0,3 m y 2,2 m), comparar con la geometría coplanar actual y diagnosticar la z mala (GDOP vertical, sesgo de antena, calibración de delays) | Error z y xy, GDOP | Re-montaje + soportes |
| E3d | Mejoras de z: restricción de altura conocida del tag, IMU/barómetro, fusión con CSI (ADR-144 como modelo) | Error z | Opcional IMU/barómetro |
| E4 | CSI solo: detección presencia/movimiento en la misma sala con 2-3 nodos ESP32-S3 (RuView) y con un detector propio que reimplementa la detección de Radio-Vision (ver nota) | AUC/F1 presencia, latencia | +3 ESP32-S3 |
| E5 | Fusión UWB+CSI: usar CSI para marcar NLOS/oclusión y ajustar la covarianza del Kalman; ADR-144 como referencia | Reducción de error en E2 | Lo anterior |
| E6 | Opcional: IMU (rama 15) en el tag para continuidad cuando faltan rangos | Error en tramos con pérdida | IMU en tag |

Nota (decisión de Nico, 29 oct): en E4/E5 el detector de Radio-Vision se reimplementa con código propio (detección invariante a AGC, calibración de sala vacía), citando el repo sin copiar código, porque Radio-Vision no tiene licencia publicada. Su aportación se validará con medidas reales; no se asume que sea mejor que el CSI estándar.

Protocolo común: mismo cuarto, misma disposición, verdad-terreno marcada, CSVs con versión y hash de firmware, scripts `analyze_csv.py` ampliados. Todo reproducible desde el repo.

## 5. Hardware que falta (estimación; precios a confirmar)

- 3x ESP32-S3 para nodos CSI (RuView indica ~9 $/unidad; ya hay S3 en uso según la conversación del 2 oct, confirmar cuántos hay libres).
- Para z: soportes/trípodes a dos alturas (necesario). Opcional según decisión: 4x Makerfabs ESP32 UWB DW3000 (para 10 anclas).
- Metro láser o cinta, trípodes/soportes para anclas a altura fija, router dedicado 2,4 GHz.
- Opcional: IMU para el tag (MPU6050/BNO055).
- Para Radio-Vision RAW_DAC: nada que emita en abierto; solo banco con carga ficticia, o usar `WIFI_CERTIFIED`.

## 6. Riesgos

| Riesgo | Prob. | Mitigación |
|---|---|---|
| Resultados de RuView/Radio-Vision no reproducen en nuestra sala (ellos mismos lo advierten) | Alta | Presentar CSI como experimento comparativo, no como premisa; plan B: TFM centrado en UWB + robustez, CSI como apartado exploratorio |
| Verdad-terreno insuficiente (hoy solo un punto) | Alta | E1 primero; sin E1 no se avanza |
| Cumplimiento radio (FCC/ETSI) con el TX raw | Media | Solo `WIFI_CERTIFIED` o banco |
| Licencias: GPLv3 en DW3000, repo sin licencia, Radio-Vision sin confirmar | Media | Decidir licencia del TFM y registrar atribuciones; el README ya separa los directorios |
| Dependencias ESP-IDF/toolchains distintas (Arduino IDE vs IDF 5.5) | Media | Dos toolchains separados, sin mezclar firmware |
| Tiempo: demasiados frentes | Alta | Orden fijo: E1, E2, E3 (incluida z) antes de tocar CSI |
| Reparto de tiempo con GerarAI | Media | Bloques fijos de trabajo; ver calendario |

## 7. Calendario (relativo; falta la fecha de entrega/defensa)

Se asume ~12 semanas desde S1. Ajustar cuando se confirme la fecha real.

| Semanas | Hito |
|---|---|
| S1 | Decisiones abiertas cerradas, licencia, plan de sala, pedido de hardware |
| S2-S3 | E1 línea base UWB multipunto + análisis |
| S4 | E2 y E3a (NLOS, subconjuntos de anclas); diagnóstico de por qué z falla hoy |
| S4-S6 | E3c/E3d: z fiable (prioridad alta, antes que CSI) |
| S6 | Montaje CSI: 3 nodos S3, captura real, calibración |
| S7 | E4 presencia/movimiento con RuView y Radio-Vision (modo certificado) |
| S8-S9 | E5 fusión (y E3b/E6 si se decidieron) |
| S10 | Análisis estadístico, figuras, comparación final |
| S11-S12 | Redacción, revisión con tutor, defensa |

Puntos de corte: si en S7 el CSI no da resultados útiles, pasar a plan B (UWB 3D fiable + robustez) y cerrar el CSI como trabajo exploratorio.

## 8. Siguiente paso inmediato

1. Nico decide anclas (6/10) y rama 9. (2D/3D ya decidido: z entra.)
2. Ejecutar E1 y subir los CSV a `Indoor-UWB/uwb_data/` con metadatos.
3. Confirmar fecha de entrega y tutor.
