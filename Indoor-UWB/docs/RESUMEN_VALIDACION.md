# Estado de validación y archivo de resultados

## Estado 2026-12 (HEAD 22852e00)

Resumen vigente a 2026-12-09. No reescribe ni sustituye los resultados
históricos de las secciones siguientes: las etiquetas y límites de este
apartado son los que deben citarse como estado actual.

| Área | Estado | Qué hay y qué límite tiene |
|---|---|---|
| Cadena UWB/CSI | MEDIDO en host/emu/sim/replay; NO PROBADO en hardware de esta evolución | Banco host con mocks, emulador de canal, simulador y replay de CSV. No prueba radio, SPI, Wi-Fi ni temporización en placa; el TFG 2025 sí midió 5/1 sin CSI (abajo) |
| Altura `z` | SIMULADO | Solo emulador (z RMSE 0,32-0,48 m en la geometría actual). No existe `z_true` ni captura real con verdad de altura |
| Fusión Rust UWB+CSI | SIMULADO | El solver solo se ejecuta con `experiment_ranges` y `evidence=SIMULATED`; el firmware no emite esos campos |
| Consumidor en vivo | SIMULADO / NO PROBADO | Sin `experiment_ranges`, el modo es `UWB_ONLY_CSI_ADVISORY`; no hay refinado real |
| CSI | SIMULADO + datasets públicos reales offline | Es advisory: no asocia persona-CSI y no suprime alarmas. No hay CSI real en la misma sala que el UWB |
| Cadencia | Diseño/emulador y CSV históricos | 2 tags x 33 ms ≈ 15 Hz/tag de diseño/emulador; los CSV históricos dan 18,5-19,2 Hz. No reproducido en esta revisión |
| MQTT | NO PROBADO en seguridad | Tag anónimo contra broker fijo; servicio local loopback/QoS0. Sin auth/TLS; Mosquitto/TLS/ACL son ejemplos no probados |
| Tests | MEDIDO como recuento, no como cobertura | 635 funciones Python; 131 `#[test]` Rust = 22 del solver + 109 del crate vendorizado `vitals`; 12 ficheros SQL de pruebas. Los tests de `tools/test_z_analysis.py` y `tools/test_calibrate_anchor_bias.py` no están en ningún runner |
| TFM | Pregunta abierta | No hay resultado positivo de `z` fiable ni de fusión UWB+CSI real; faltan E1/E3c, E2, E4 y E5 |

### Huecos que impiden afirmar "z fiable + UWB+CSI"

| Hueco | Efecto |
|---|---|
| `z_clamped=True` en el consumidor | RESUELTO en software 2026-12: acepta x/y, marca `z_valid=false`/`z_clamped=true` y no usa z en baseline/reglas; falta validarlo en hardware |
| Frescura por hora de recepción y `at_ns=now` para todos los rangos | No hay edad ni incertidumbre por rango; la fusión no puede ponderar ni detectar rangos viejos |
| Vitales CSI a 1 Hz frente a la ventana UWB | RESUELTO en software 2026-12: `csi_max_age_ms=2000` independiente de `max_age_ms=500`; CSI sigue sin boot_id |
| Warmup del baseline con `t > 15` en tiempo absoluto | No descarta el arranque si la sesión no empieza en 0; el baseline puede usar datos de warmup |
| Dos validadores de zonas (`zones_plan.py` y `scan-room/zones.py`) | Uno aplica prioridad y franja `z_min`/`z_max`; el otro exige frescura de 500 ms y devuelve `UNKNOWN` en solape. Una zona puede cambiar según la ruta |
| TDMA/SNTP frágil | Sin SNTP sincronizado el slot cae a `millis()` y las fases no están alineadas; 15 Hz es diseño/emulador, no garantía en placa |
| `ANCHOR_BIAS_M` desconectada del firmware | El sketch usa 12 entradas indexadas por `anchor_id`; la herramienta emite un array del tamaño de las anclas identificadas. Aplicarla a mano puede desplazar el índice |
| Solver sin timeout | Una llamada colgada bloquea el consumidor |
| `Product` muta estado antes de las alertas | Un fallo en el motor de alertas deja estado ya actualizado |
| Ejemplo de producto sin `cargo build` | En checkout limpio el binario del solver no existe y el instalador rechaza la configuración (`solver: no existe ...`); el ejemplo no arranca |

### Qué se puede defender en el TFM

La defensa honesta es una **pregunta abierta**: la arquitectura está
propuesta, el emulador y los datasets permiten explorar el problema, pero no
hay evidencia de hardware de esta evolución ni de fusión real. La línea base
medida del TFG 2025 es 5/1, sin z válida ni CSI (ver sección siguiente).
Faltan, como mínimo:

* **E1/E3c**: `z` con verdad externa, anclas a dos alturas y GDOP vertical.
* **E2**: NLOS medido y etiquetado.
* **E4**: CSI real en la misma sala que el UWB.
* **E5**: fusión UWB+CSI real, no solo con rangos sintéticos.

Sin esas campañas no se puede afirmar "z fiable" ni "UWB+CSI" como resultado.
Los criterios de aceptación de [`PROTOCOLO_Z.md`](PROTOCOLO_Z.md) siguen
pendientes de datos reales.

Simulaciones software disponibles, etiquetadas **SIMULATED** y sin hardware:
Indoor-UWB/tests/sim/run_e3c_sim.py (dos alturas vs coplanar) y
Indoor-UWB/tests/sim/run_e4e5_sim.py (UWB + CSI sintetico en la misma
sala/timeline, sin suprimir avisos). No sustituyen las campanas reales E1/E3c,
E4 ni E5.

## Línea base TFG 2025 (medida)

El TFG original (2025) sí midió hardware real: 5 anclas MakerFabs + 1 tag
ESP32-UWB-DW3000 en una pista de futsal. Es la referencia histórica de este
repo; no describe el HEAD actual (6 anclas + 1 tag, firmware TDMA de 2 tags),
que no está validado en placa. Etiquetas: MEDIDO (campaña real), NO PROBADO
(sin medida), CALCULADO (aritmética) y LEÍDO (fuentes externas).

| Métrica | Valor | Etiqueta |
|---|---|---|
| Hardware | 5 anclas + 1 tag; anclas a 1,8-2,0 m | MEDIDO |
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
| Coste | ~70 €/tag; pista 8 anclas + 5 tags = 1.094 € (218,80 €/jugador; 132 €/jugador con 12 tags) | CALCULADO |
| Comparativa EPTS | Kinexon 1.000-1.500 €/jugador + licencia; Catapult 600 €/jugador/año; Second Spectrum >25.000 €/pista | LEÍDO (fuentes externas) |

Límites: un tag, 5 anclas, futsal, sin `z` validada (Nico la reporta poco
fiable), sin CSI y sin multi-tag. No es una instalación de vivienda ni una
validación clínica. Por tanto esta línea base **no cubre** la pregunta actual
del TFM (z fiable + fusión UWB+CSI) ni debe citarse como evidencia del HEAD
`22852e00`. No confundir cadencias: el TFG 2025 midió 13-18 Hz MQTT con un
tag y slot de 40 ms; este HEAD diseña 2 tags x 33 ms (~15 Hz/tag) y los CSV
históricos dan 18,5-19,2 Hz con `NUM_TAGS=2`; el 15 Hz es diseño/emulador.

## Estado 2026-10 (histórico): main f4026fc, 2026-10-30

No hay hardware nuevo de esta evolución ni validación clínica; la línea base
medida de hardware real sigue siendo el TFG 2025 (5/1, arriba). El banco host
ejecuta código del firmware con mocks; el emulador usa un canal simulado.
Compilar ESP32 no verifica radio, SPI, coexistencia WiFi ni comportamiento
temporal en placa.
GitHub CI se informa por separado del banco local. La UI sigue en PR118
pendiente de aprobación, fuera de main.

Fuentes actuales dentro del repositorio:

| Tema | Evidencia vigente | Límite |
|---|---|---|
| Banco local | host, web y run_all en cada head integrado hasta137 | No equivale a hardware o CI remota verde |
| Caídas, 30 semillas | `tests/results/fall_current_30seed_stress.txt` | Laboratorio calibrado y perfil S8 hipotético, no vivienda medida |
| Caída lenta S8 |25/30 detectadas, p90 condicional19.31s y máximo23.31s |5 misses; no porcentaje de cobertura real |
| Caída rápida S8 |30/30, mediana0.69s, máximo13.95s | No resumir toda la distribución como latencia menor de1s |
| Cadencia | `tests/results/fall_vs_ntags*.txt` | Un tag a periodo N*slot, no prueba capacidad multitag o slot16ms |
| Colisiones | `tests/results/crosstalk_collision_corrected.txt` y `emulador_multitag.txt` | Airtime corregido; offsets pueden causar starvation. No recomendación de despliegue |
| Sesgo online | `tests/results/bias_online_diag*.txt` | LS batch no es online; EWMA puede perjudicar estático; proxy z no es precisión corregida |
| Holdout | `tests/results/holdout_validation.txt`, `holdout_replay_validation.txt`, `holdout_burst_validation.txt` | Brechas por métrica; replay condicionado a trayectoria del test; filtros históricos desconocidos |
| Report cross-tag | `firmware/tag/uwb_tag/uwb_tag.ino` exige `getSenderID()==ancla` en stage 3; `tests/host/test_tag.cpp` y `tests/host/emu/test_emu.cpp` E7 | Banco host/emulador; no probado con RF real |
| CSI | Tests de amplitud/banda y `Indoor-UWB/modules/csi/README.md` | Resultados sintéticos; no sustituyen presencia publicada ni justifican suprimir alarmas |
| Entrega CSI lite | `Indoor-UWB/modules/csi/README.md` | cJSON1.7.19 permite config_recovery; faltan snapshot y workflow propios. Suite completa no verde |
| Capturas futuras | `docs/PROTOCOLO_CAPTURAS.md` | Protocolo/verificador de formato, no captura realizada ni prueba de exactitud |

La fidelidad global no está medida como95%. El error relativo de desviación
estándar en el holdout no condicionado fue0.47/0.61 frente a0.10/0.19 de la
comparación real-real en ese informe. Son métricas específicas, no un índice
global de realismo. Ver `FIDELIDAD_TUNEL.md`.

Los perfiles de ruido NO son intercambiables. El trace antiguo de3 columnas
asume signos positivos; el x1 de4 columnas de137 incluye `frac_pos` ajustada.
El x10 de ese diagnóstico fuerza todos los signos positivos además de
multiplicar probabilidad. S8 es un supuesto de estrés. Cambiar de perfil exige
rerun y nueva etiqueta, no reinterpretar un informe anterior.

## Archivo histórico, no estado actual ni recomendaciones de despliegue

Lo siguiente conserva resultados de lotes anteriores para trazabilidad.
Las cifras no reejecutadas después de cambios de airtime/filtros/canal no
son evidencia vigente. Los apartados de repos, datasets, precios, versiones,
licencias y normas son apuntes de investigación fechados, no verificación
actual. No usar los veredictos históricos para compras o despliegues.

### Resumen histórico de lotes9-26

Documento único para el TFG. Etiquetas:
**[medido emu]** = emulador full-stack con el firmware real de tag y anclas (canal simulado calibrado con CSVs reales de Nico).
**[medido real]** = datos reales (CSVs UWB de Nico / dataset WiFall ESP32-CSI real).
**[medido sim]** = simulador de canal CSI/OFDM (modelo, no datos).
**[leído]** = fuente externa verificada (datasheet, repo, paper) sin ejecución propia.
**[calculado]** = aritmética sobre los anteriores. **Sin hardware nuevo en esos lotes: nada de este archivo histórico se midió en banco físico; la línea base de hardware real es la del TFG 2025, arriba.**

Fuentes de ruido/bias UWB: CSVs reales de Nico (bias por ancla ±0.10-0.45 m, σ≈5-6 cm tras quitar bias) [medido real, tests/results/calibracion_csv.txt].

## 1. UWB — localización

| Resultado | Cifra | Etiqueta |
|---|---|---|
| Exactitud del emulador (sin ruido) | error <1 cm; ruido inyectado σ=5.2 cm recuperado; bias/deriva/dropout correctos | [medido emu] emulador_dw3000.txt |
| Estático (6 anclas, config Nico) | CEP95 0.050 m, z RMSE 0.223 m (zbias -0.21) | [medido emu] emulador_escenarios.txt |
| Paseo 1.2 m/s | CEP95 0.185 m, z RMSE 0.218 m | [medido emu] |
| Config actual (6 anclas 0.8/1.8 paredes) | z RMSE 0.32-0.48 m; perder 1 ancla → z se desploma a 1.26 m (peor caso rejilla) | [medido emu] optimizacion_anclas.txt |
| Pérdida de 1 ancla (cualquiera de las 6) | fall 6/6 (0.68-0.75 s) y 0/18 FP en las 6; regla lenta 8.1 s salvo ancla #2 (15.2 s, 5/6, lie FP 1/6 en el árbol canónico). Rango entre árboles (merge firmware): slowfall 5-6/6, lie FP 0-1/6 | [medido emu] fall_anchor_loss.txt |
| Casa con 2 residentes (TDMA 2×33 ms) | tag que cae TP 6/6 (0.68 s), tag que pasea 0/6 FP, 0 colisiones | [medido emu] fall_2residentes.txt |
| Pérdida aleatoria de fixes hasta 50% (~7.6 Hz) | fall 6/6 (0.78 s), FP 0/18 | [medido emu + muestreo] fall_dropout.txt |
| Ráfaga sorda 1-3 s durante la caída (tag tapado) | regla rápida pierde el descenso; regla lenta rescata 6/6 (6.1-8.1 s) | [medido emu + muestreo] fall_dropout.txt |
| Layout optimizado N=6 | z RMSE 0.13-0.19 m, fix 0.96-1.00, peor-1-ancla 0.31 m | [medido emu] |
| Layout optimizado N=8 | z RMSE 0.05-0.18 m, peor-1-ancla 0.11 m (coordenadas en optimizacion_anclas.txt) | [medido emu] |
| N=4 anclas | NO recomendable: fix 0.88 y perder 1 = sin fix | [medido emu] |
| Autocalibración ancla-ancla (MDS+LM) | con retardo de antena calibrado: RMSE anclas 0.056 m (MEJOR que medir a mano ±0.05→0.197 m CEP95); sin calibrar antena: 2.10 m inservible | [medido sim] anchor_autocal.txt |
| Calibración retardo de antena (método OLS tipo ALADIn) | RMSE 0.0014 m con N≥3 posiciones conocidas | [medido sim] (método [leído] github.com/ds-kiel/aladin-uwb, MIT) |
| Bias domina z | sesgos ±0.1-0.45 m se proyectan a z ~4.5× más que a xy en la geometría actual | [medido real+sim] z_bias_analysis.txt |
| Casa entera + roaming (12 anclas, 4 hab) | límites de suavizado estaban cableados a la sala (bias silencioso 0.54 m) → corregido derivándolos de anchorsPos (applySoftLimits, PR #22: cero config por despliegue, idénticos en la sala actual); el colapso de fixes cerca de ancla era causado por el peso 1/d², ya inexistente en main (pesos uniformes desde #17): medido neutro con/sin exclusión <1 m (anchor_house.txt addendum), no aplicado | [medido sim] anchor_house.txt (modelo de pared [teoría], pendiente medir en casa real) |

## 2. TDMA multi-tag [medido emu] emulador_multitag.txt

Ciclo = N_tags × slot. Firmware actual: slot 33 ms, NUM_TAGS=2.

| Caso | Config | Hz/tag | CEP95 sprint | Veredicto |
|---|---|---|---|---|
| Casa-mayores | 5 tags, 33 ms | 6.1 Hz | 1.93 m (solo en sprints; casa no hay sprints) | Retirado: no establece idoneidad para mayores |
| Deporte 1 equipo | 4-6 tags, 16 ms | 10.4-15.6 Hz | 0.82-1.17 m | Retirado: capacidad de slot16ms no validada |
| Deporte mínimo | 4-6 tags, 33 ms | 5.1-7.6 Hz | 1.57-2.30 m | Sin recomendación vigente |
| 10+ tags, 33 ms | 3.3 Hz | 3.7-4.7 m | inservible en sprints |
| Slot 8 ms | 20-31 Hz | 0.48-0.82 m | aire 75% ocupado: justo en HW real [hipótesis despliegue] |

## 3. WiFi CSI (tipo RuView) — vitales

Simulador propio (OFDM 52 SC, humano = reflector puntual, SOLO ruido térmico → optimista para señales ~1 mm) [medido sim] csi_vitals.txt:

| Función | Sim dice | Validación con datos REALES (WiFall, 928 clips ESP32, 10 personas) |
|---|---|---|
| Respiración | útil hasta ~5 m LOS/pladur | NO EVALUABLE en WiFall (clips 3 s); en CSI-Bench real: detección OK con ~200 paquetes (~2-20 s según tasa), NO hacen falta 30 s [medido real lotes 31/37]; la ESTIMACIÓN DE RITMO sí necesita ventanas largas |
| Presencia estática | LOS 10/10 a 1-3 m | sin clips de habitación vacía en WiFall |
| Caída (umbrales) | LOS 10/10 a 1 m, 6/10 a 3 m | 0/15: umbrales del sim NO transfieren a CSI real [medido real] csi_real_wifall.txt |
| Pulso / tras-pared lejano / fases de sueño | sim dice posible | RECHAZADO para producción: modelo demasiado optimista (sin ruido de fase/AGC/jitter ESP32) |

Separación real caída-vs-resto (LOSO 10 personas, archivo completo) [medido real] ml_fall_wifall.txt:
- Umbrales del sim: 0/15.
- kNN (52 varianzas): balanced-acc 72.6%.
- RandomForest (features archivo): sens 78.0% / espec 73.1% (balanced 75.5%) ← mejor módulo propio.
- CNN pequeña (ventanas 1-s): 48.7% (etiquetas de ventana ruidosas).
- KNN-MMD (paper WiFall, ~95%) [leído, NO reproducido]: su pipeline (ResNet18+MK-MMD few-shot) ejecutado parcialmente en sandbox; entrenamiento completo ~25 min CPU, pendiente de VM.

## 4. Fusión UWB+CSI — caídas [medido emu UWB + medido sim CSI] fusion_uwb_csi.txt

Detector UWB (vz<-0.65 m/s + z_post<0.35 m + quietud xy 3 s; lote 36), firmware real:
- Caída: TP 6/6, latencia 0.71 s (límite: suavizado Kalman de z).
- Caída lenta (arrastre/desmayo, vz max -0.24 m/s): regla lenta z<0.35 m sostenido ≥5 s + quietud xy → TP 6/6, latencia 8.2 s (margen: tumbarse en sofá aguanta máx 3.1 s bajo 0.35 m). **FP conocido [medido emu]: dormir en suelo/colchón bajo da firma idéntica (6/6 FP) y el CSI no lo salva (respira) → la regla lenta requiere zonas inhibidas o alarma suave con escalado.**
- Confusores humanos (sentarse rápido, agacharse, tumbarse): 0/18 FP.
- Tag soltado: 6/6 FP ← punto ciego adicional a dormir en el suelo y otros límites.
Fusión: CSI confirma respiración en la habitación que UWB indica (SIM: 20/20 persona en suelo, 0/20 habitación vacía → FP tag-soltado 6/6 → 0/6). **Con datos reales (lote 43/46, CSI-Bench): la confirmación acierta vacía 66-78% / persona 66-84% (rango por ventana/semilla/submuestra) → usar como priorizador, NUNCA para suprimir alarmas.**
Alarma rápida UWB (~1 s), confirmación definitiva CSI: ventana medida suficiente ~200 paquetes (≤30 s es cota conservadora) [medido real lote 37]. Pendiente: presencia-CSI-en-suelo con datos reales.

## 5. Autonomía y carga [calculado: aire UWB medido emu + corrientes [leído] Espressif/Qorvo] power_light_sleep.txt

- Actual (modem-sleep): ~21.7 mA → LiPo 1000 mAh ≈ 46 h.
- Light-sleep DTIM10: ~8.7 mA → ~4.8 días [hipótesis firmware].
- TDoA blink (sin WiFi en tag): ~0.3 mA → 4-6 meses [hipótesis arquitectura].
- Carga RF (Powercast 3 W EIRP → 40 µW @10 m [leído]): 1750× insuficiente; en España 868 MHz ≤25 mW ERP (ERC/REC 70-03 [leído]) → INVIABLE.
- Qi: no es "a distancia", pero SÍ es la solución práctica (dock petos/pulseras).

## 6. Repos: qué nos vale (URLs verificadas 2026-10-29)

| Repo | Aporta | Probado | Veredicto (licencia) |
|---|---|---|---|
| huggingface.co/datasets/RS2002/WiFall | CSI ESP32 real etiquetado (caídas, 10 personas) | descargado y ejecutado contra nuestros detectores | COGER (dataset validación) |
| github.com/espressif/esp-csi (1724★, Apache-2.0, activo) | SDK oficial captura CSI + ejemplos radar | API verificada | COGER (Apache-2.0, copiable) |
| github.com/StevenMHernandez/ESP32-CSI-Tool (578★, MIT) | toolkit captura CSI estándar (formato CSV que usa WiFall) | repo verificado | COGER/IDEA (MIT) |
| github.com/ds-kiel/aladin-uwb (1★, MIT) | OLS retardo de antena sin geometría | método ejecutado en nuestro sim (RMSE 0.0014 m) | COGER método (MIT) |
| github.com/decargroup/uwb_calibration (32★, MIT) | splines potencia→bias | código leído a fondo | IDEA adoptada (MIT) |
| github.com/RS2002/KNN-MMD (16★, SIN LICENCIA) | ~95% caídas cross-persona (paper TMC 2025) | pipeline ejecutado hasta preproceso; entrenamiento pendiente VM | IDEA, NO copiable (sin licencia) |
| github.com/Makerfabs/Makerfabs-ESP32-UWB-DW3000 (177★, SIN LICENCIA) | librería del hardware de Nico | inspeccionada | IDEA/dependencia, NO copiable |
| github.com/realzoulou/esphome-uwb-dw3000 (25★, Apache-2.0) | puente ESPHome/Home Assistant | repo verificado | IDEA (Apache-2.0) |
| github.com/ruvnet/RuView (101k★, MIT) | arquitectura pipeline vitales CSI | auditado: principio real, cifras sin validar | IDEA arquitectura; números NO citables |
| github.com/thotro/arduino-dw1000 (575★, Apache-2.0, parado 2024) | driver DW1000 clásico | verificado | DESCARTAR (DW1000≠DW3000) |

## 7. Lo que NO está validado (honesto)

1. Todo lo medido en emu/sim depende del canal simulado: calibrado con CSVs reales de UWB, pero no sustituye banco físico.
2. Respiración CSI real: evaluada en CSI-Bench (lote 31: CV5 74.5%, LOSO colapsa → in-situ; lote 37: ~200 paquetes bastan para el techo). Sin validar: presencia de persona EN EL SUELO con datos reales (WiFall no tiene habitación vacía ni clips largos).
3. Modelo de paredes UWB (casa entera): teoría +0.25 m/pared, pendiente medir en casa real.
4. Consumo real del tag: calculado sobre datasheets, no medido en banco.
5. KNN-MMD ~95%: leído del paper, no reproducido (falta VM/cómputo).

## 8. Datasets CSI reales (verificados 2026-10-29, todos descargados salvo indicado)

| Dataset | Hardware | Contenido | Acceso | Estado | Uso para nosotros |
|---|---|---|---|---|---|
| WiFall (HF RS2002/WiFall) | ESP32, 104 SC, 83 pkt/s | caidas+4 actividades, 10 personas, clips 3 s | publico HF | descargado, en uso (lotes 22-24) | LOSO caídas; sin respiración (clips cortos) |
| NTU-Fi_HAR (via SenseFi Drive) | ESP32, 114 SC x3 ant, 200 Hz | 6 actividades (fall incl.), 1200 tomas 10 s | publico Drive | descargado, evaluado (lote 28) | caídas ESP32; split oficial sin IDs persona (no LOSO) |
| NTU-Fi-HumanID (SenseFi) | ESP32 | 14 personas, identificación | publico Drive | descargado | identificación persona (futuro) |
| UT_HAR (SenseFi) | Intel 5300, 90 SC | 7 actividades (fall), 1 s | publico Drive | descargado, evaluado (lote 29) | referencia cruzada hardware |
| Widar 3.0 (SenseFi) | Intel 5300 | 22 gestos | publico Drive | descargado | gestos (baja prioridad) |
| CSI-Bench (NeurIPS 2025) | ESP32+otros | FallDetection + BREATHING clips largos | Kaggle (descarga por ficheros, sin login) | descargado (1036 h5), evaluado (lote 31: caídas CV5 84%, LOSO 77%; respiración CV5 bal 74%, LOSO ~50%) | caídas+respiración reales; LOSO respiración colapsa -> solo in-situ |
| FallDeFi | Intel 5300 | caídas | Mega.nz | no descargado | redundante (Intel) |

Transferencia cruzada medida [medido real]: WiFall<->NTU-Fi (ambos ESP32, distinto
entorno): sensibilidad caída 2-4% -> entrenar in-situ o adaptación de dominio.
CSI-Bench<->WiFall (xfer_csibench.txt, mismas features RF que separan 85-86%
intra-CV5 en cada dataset): balanced 0.37 / 0.48 cruzado, en torno al azar ->
confirma que la transferencia entre datasets de caída CSI falla incluso con el
mismo hardware; detector CSI = entrenar in-situ o adaptación de dominio.
