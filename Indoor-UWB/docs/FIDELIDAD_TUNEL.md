# Fidelidad del emulador: estado actual y archivo de calibración

## Lectura actual en HEAD `40ecc354` (hash de estado documentado; ver `git rev-parse HEAD` y el summary del CI). Evidencia de banco local: 2026-10-30

No se ha establecido una fidelidad global de95% ni equivalencia con placas.
El banco local, CSV históricos, simulación y compilación ESP32 son evidencias
distintas. No hay capturas nuevas de hardware. Los filtros y geometrías de
las sesiones antiguas no están identificados con suficiente detalle para
validar una cadena z histórica o una precisión absoluta actual.

- `net.h` ya incluye colas impulsivas, ceros de fallo y signo configurable.
  Por eso los apartados históricos que dicen que no existen no describen
  el código actual. Los perfiles3col/4col y supuestos x10 se distinguen
  en `tests/results/bias_online_diag_lote_z10.txt`.
- El reloj ya tiene wander opcional (`UWB_WANDER=1`), como prueba de
  robustez sintética. No está calibrado contra wander medido en placa.
- El timestamp RX conserva RMARKER y la entrega espera al fin del airtime.
  La duración fija de trama sigue siendo supuesto, no medida de RF.
  Cifras antiguas de colisiones/capacidad deben regenerarse tras este cambio.
- Reproducir timestamps del host no identifica SPI/FreeRTOS/WiFi ni cierra
  por sí solo una brecha de timing interno. El host puede introducir jitter.
- Un ajuste afín por sesión o el uso de trayectoria del test es diagnóstico
  condicionado, no predicción ciega ni prueba de que se recuperó la geometría.
- Holdout: `holdout_validation.txt` conserva brechas de sd0.47/0.61 frente
  a real-real0.10/0.19. Replay y burst tienen informes separados, con sus
  límites; no convertir un ajuste in-sample en validación global.
- Con30 semillas, S8 hipotético produce5 misses de caída lenta y colas
  de23.31s; incluso caída rápida llega a13.95s en una semilla. Ver
  `fall_current_30seed_stress.txt`. Los resultados6semillas no acotan colas.

Siguiente evidencia necesaria: capturas con versión exacta de firmware,
geometría/revisión del chip, timestamps de origen y rangos antes de filtros,
con verdad-terreno. `docs/PROTOCOLO_CAPTURAS.md` es un protocolo pendiente,
no una afirmación de haberlo realizado. No se compra ni se conecta hardware
como parte de este lote.

## Archivo histórico de lote48

Conservado para trazabilidad. Las frases en presente y los resultados de
este archivo se refieren al momento de cada lote, no al estado actual.
Los nombres “full-fidelity” son etiquetas históricas de configuración,
no una certificación de realismo completo. Las hipótesis de placa y compra
no son recomendaciones actuales ni decisiones tomadas.

### Auditoría y plan histórico (lote48)

Objetivo (Nico, 29-oct): que los tests del emulador coincidan con la realidad.
Regla: la fidelidad solo sube con EVIDENCIA por ítem; nada de "%" sin medir.

Método de medida de fidelidad PROPUESTO (validable sin hardware nuevo):
reproducir los CSVs reales por dos caminos — (a) solver real sobre los rangos
reales grabados (replay_csv.py) y (b) emulador en el mismo escenario — y
comparar distribuciones (RMSE, sigma por ancla, tasa de fix, latencias).
La distancia entre ambas distribuciones ES la infidelidad medible hoy.

## 1. Qué modela HOY el emulador (net.h) [medido código]

- Reloj por nodo: offset + ppm CONSTANTE (sin wander térmico ni jitter).
- ToF geométrico + bias fijo por enlace + ruido gaussiano por trama
  (sigma ~5 cm [calibrado con CSVs: anclas limpias miden 4 cm, lote 48]).
- NLOS binario por enlace: bias +0.40 m, RSSI/FP caídas fijas (-8/-1.5 dB).
- Colisiones por solape temporal; ráfagas Markov; airtime fijo 250 µs/trama
  [hipótesis]; ciclo TDMA determinista 66 ms.

## 2. Qué NO modela, con evidencia real de que importa

### 2.1 Jitter del ciclo completo (FreeRTOS + SPI + WiFi) — GAP MAYOR [medido real]
CSVs 25-nov: periodo de ciclo mediana 51-54 ms (no 66 ms), std 59-99 ms,
p99 470-508 ms, huecos >100 ms en 2.2-4.2% de ciclos, máx 1.0 s.
El emulador ejecuta run_cycle como un reloj: no hay scheduler, ni tareas, ni
bloqueos. El jitter observado en CSV mezcla: scheduler FreeRTOS, transacciones
SPI al DW3000, stack WiFi/MQTT y el propio logging USB del colector (los
timestamps son del HOST, no del tag) — no separable sin instrumentar el tag.
CALIBRAble SIN hardware: reproducir la SECUENCIA REAL de timestamps de un CSV
como tren de ciclos del emulador (trace-driven timing) — cierra el gap de
timing observado de extremo a extremo sin conocer su descomposición interna.

### 2.2 Ruido de ranging por chip: no gaussiano limpio [medido real]
CSVs: anclas sanas sigma 3.9-4.7 cm (el gaussiano de 5 cm del emu vale AHI);
pero anclas con obstáculo: sigma 13-75 cm con ceros (fallos) y outliers de
varios metros. El emu no tiene outliers impulsivos ni ceros de fallo: su ruido
es gaussiano simétrico. CALIBRAble SIN hardware: modelo por enlace de 2
componentes (gaussiano + cola impulsiva + prob. de cero) estimado por MME
sobre cada serie anchor_N_dist.

### 2.3 Deriva de reloj real 20-40 ppm — PARCIAL [leido datasheet]
El emu tiene ppm por nodo pero CONSTANTE. Los XTAL reales tienen wander
(temperatura) y el DS-TWR lo compensa en parte (por eso el firmware lee
clock_offset del peer). Sin timestamps crudos DW3000 en los CSVs NO se puede
calibrar el wander real. Validable sin hardware: solo coherencia (el firmware
debe tolerar ±40 ppm; el emu ya puede barrer ppm como parámetro — barraje de
robustez, no calibración).

### 2.4 Antenna delay — absorbido, no explícito [leido datasheet]
DW3000 tiene delays de antena TX/RX (~16k DTU) que en real se calibran por
dispositivo. El emu los absorbe en el bias por enlace. Equivalente para
posición, PERO: si la variante Makerfabs/Qorvo cambia el antenna delay por
defecto, el túnel no lo verá como tal (entra como bias). Sin hardware no
separable del bias de canal.

### 2.5 Latencias TX/RX y airtime dependiente de payload [hipótesis declarada]
Airtime fijo 250 µs/trama en el emu; en real depende de preamble length, data
rate (110k/850k/6.8M), PRF y payload (DS-TWR: 3 mensajes + REPORT). Afecta a
colisiones y capacidad (lote multitag). Sin hardware: calculable del estándar
802.15.4z para los parámetros configurados [teoría], pero el firmware actual
no fija esos parámetros en el sketch de forma visible al emulador.

### 2.6 WiFi/UDP/MQTT del tag — NO modelado
El camino de reporte (tag → WiFi → broker → colector) no existe en el emu:
ni latencia, ni pérdida UDP, ni la carga que WiFi mete en el scheduler del
propio tag (es parte del jitter de 2.1). Sin hardware: no validable más allá
del jitter agregado ya visible en los CSVs.

### 2.7 Otros no modelados (menor): multipath real (el emu es single-path +
bias; el CIR real tiene ecos -> errores de first-path), estados de potencia
DW3000 (sleep/wake con recalibración), temperatura/tensión, timestamp wrap
parcial (la máscara de 40 bits sí está).

## 3. Datos reales disponibles para calibrar [medido]

- CSVs /tmp/lazarillo (3 sesiones, 905-1440 filas): x,y + anchor_1..7_dist +
  timestamp de HOST a ~20-50 Hz. Sirven para: sigma por ancla, colas/outliers,
  tasa y patrón de huecos, jitter de ciclo end-to-end, biases (si se conoce la
  pose verdadera del tag en la sesión).
- NO contienen: timestamps crudos DW3000, RSSI/FP, ppm, temperatura, ni nada
  del interior del tag. Todo lo interno (SPI, scheduler, WiFi) solo es visible
  agregado en el jitter de ciclo.

## 4. Qué fidelidad se puede validar SIN hardware nuevo

1. Equivalencia solver: replay CSV real vs emu mismo escenario (método §0).
2. Timing trace-driven: inyectar la secuencia real de timestamps como ciclo.
3. Ruido por enlace 2-componentes calibrado por CSV.
4. Barridos de robustez paramétricos (ppm, airtime, bias) — robustez, no
   calibración.
NO validable sin hardware: descomposición interna del jitter (SPI/FreeRTOS/
WiFi), wander de reloj, antenna delay separado del bias, airtime real de la
config radio elegida, comportamiento de la VARIANTE Makerfabs/Qorvo en su
hardware (su port corre en el túnel [lote 47] pero la fidelidad de SU timing
es hipótesis hasta tener la placa).

## 5. Nota de placa (decisión de compra pendiente de Nico)

El candidato natural es ESP32-S3 + DW3000 (p.ej. Makerfabs ESP32 UWB
[leido: existe como placa maker con DW3000, sin verificar stock/precio]).
Para el túnel, lo que cambia entre placas ESP32 es: velocidad de CPU/SPI
(-> timing de ciclo), y si el logging es USB-CDC o UART (-> jitter del
colector). Mientras no haya placa, el túnel se calibra contra los CSVs del
hardware actual de Nico y se declara qué parámetros son de ESE hardware.

---

## Lote 48b: ruido por enlace calibrado del CSV real [medido]

Analisis robusto (MAD sobre residuo tras detrend MA-21) de
`csv_20251125_120726.csv` (1438 muestras, 6 anclas), script reproducible:
`tests/host/emu/calibrate_link_noise.py`:

| ancla | sigma_core | p_outlier | mag. outlier | p_cero (ranging fallido) |
|-------|-----------|-----------|--------------|--------------------------|
| 1 | 1.4 cm | 0.1% | 0.45 m | 0.0% |
| 2 | 1.7 cm | 0.3% | 0.39 m | 0.3% |
| 3 | 2.5 cm | 1.2% | 0.69 m | 0.4% |
| 4 | 1.9 cm | 0.7% | 0.39 m | 0.3% |
| 5 | 1.8 cm | 0.1% | 0.31 m | 0.2% |
| 6 | 1.7 cm | 0.3% | 0.37 m | 0.1% |

(Tabla corregida en la v2 de este lote: la v1 contaba la columna y como
"ancla 1" por un off-by-one de columnas; los valores de anclas 1-6 eran
correctos pero iban desplazados una fila. La ancla peor es la 3, no la 4.)

Conclusiones [medido]:
1. El nucleo del ruido real es ~1.3-2.5 cm, mejor que el gaussiano de 5 cm del
   emu: el emu es **conservador** en el nucleo (bien para validar algoritmos).
2. Lo que el emu NO tenia: la **cola impulsiva** (0.1-1.2% de medidas con error
   0.3-0.7 m) y los **rangings fallidos** (0-0.4%, el CSV graba 0). Mi lectura
   anterior de "std 13-75 cm" mezclaba esas colas con el nucleo; la
   descomposicion correcta es: nucleo ~2 cm + impulsos raros + ceros raros.
3. Ancla 3 es la peor en las 3 metricas (2.5 cm, 1.2% outliers, 0.4% ceros):
   candidata a peor ubicacion/obstruccion [hipotesis].

Implementacion (net.h, default 0 = comportamiento identico al anterior):
- `Link.p_outlier` / `outlier_sigma_m`: error impulsivo ±U(0.5,1.5)*sigma.
- `Link.p_zero`: ranging fallido -> la trama no se entrega (equivale a lo que
  ve el firmware real cuando el CSV graba dist=0).
Verificado: `emu_tests` y escenarios S1-S7c identicos con defaults;
con params de ancla 4 en un enlace de prueba: sigma_core intacto 4.9 cm,
outliers 2.6% en deltas (≈2x p_outlier por trama, esperado), drops 0.37%
≈ p_zero 0.42% [medido emu].

---

## Lote 48c: cadencia real trace-driven [medido emu con trazas reales]

Se reproduce una parte del timing agregado del host, sin demostrar equivalencia del timing interno: la traza de periodos entre ciclos se extrae de los deltas de
host-timestamp de un CSV real (`extract_cadence.py`) y el harness la puede
rejugar (`emu_fall 6 -1 host/emu/traces/cadence_<sesion>.txt`). Cuando la
traza esta activa sustituye a la puerta TDMA ideal del tag-runner; por defecto
(vacia) el comportamiento es identico al anterior [verificado: emu_tests OK,
S1-S7c OK, baseline de fall identico].

Distribucion real de la cadencia (3 sesiones): mediana 52-54 ms, p95 70-85 ms,
p99 429-510 ms, max ~1000 ms. Bimodal: ciclo nominal ~54 ms + stalls raros de
300-1000 ms. El TDMA ideal del emu era 66 ms fijos (15.2 Hz); el real es
~18-19 Hz con jitter.

Resultado [medido emu, tests/results/fall_cadence_trace.txt]: con las 3
trazas reales el detector de caidas se mantiene: fall 6/6 @0.62-0.95 s,
slowfall 6/6 @7.2-8.1 s, lie/pick/sitfast 0 FP. La cadencia real NO degrada
la deteccion.

Hallazgo accidental [medido emu]: durante la depuracion, una cadencia
constante degradada de ~420 ms (2.4 Hz, mas lenta que el p99 real) rompio la
regla lenta: lie 4/6 FP. Hipotesis: la regla "z<0.35 sostenida >=5 s" asume
densidad de fixes; con fixes muy dispersos la ventana se vuelve inestable.
Relevancia: si el fix rate cae de forma SOSTENIDA (perdida severa de anclas,
no stalls de 1 ciclo), la regla lenta puede dar FP en personas tumbadas.
Mitigacion candidata: exigir un minimo de fixes dentro de la ventana de 5 s.
Pendiente decidir si vale la complejidad [hipotesis].

Incidencia corregida: build_emu.sh no compilaba emu_fall/emu_fall2 (se
compilaban a mano); un binario stale me dio una lectura falsa durante este
lote. Ahora build_emu.sh los incluye.

---

## Lote 48d: equivalencia del solver por replay de CSV real [medido]

Nuevo harness `emu_replay` (build_emu.sh lo compila): inyecta las distancias
por ancla de un CSV real en el pipeline completo del firmware emulado y compara
con el x,y grabado. Resultados completos en
`tests/results/replay_equivalencia_solver.txt`:

- Autoconsistencia [medido emu]: geometria conocida + ruido 2 cm -> replay
  med 5.9 cm p95 7.3 cm (suelo: lag de kalman en movimiento). Harness correcto.
- Solver equivalente [medido real]: absorbida una correccion afin por sesion,
  residuos 1.7-3.6 cm en dos sesiones. La matematica del pipeline no es la
  fuente de error.
- La GEOMETRIA domina [medido real]: la anchorsPos actual no coincide con
  ninguna de las 3 sesiones (raw 0.17-2.4 m); cada sesion tiene su mapa afin
  (anclas movidas o x,y del CSV calculado en host con otras coordenadas
  [hipotesis]). csv_20251120 ni siquiera encaja afin (33 cm) [hipotesis:
  layout muy distinto o anclas caidas no registradas].
- Consecuencia: comparar posiciones contra CSVs viejos sin la geometria del
  dia engaña hasta en metros; la autocalibracion geometrica (lote 15) es
  prerequisito de validacion real. La cadena z no es validable con estos
  CSVs (no graban z).

---

## Lote 48e: detector de caidas a maxima fidelidad + FP encontrado y corregido [medido]

Con cadencia real (48c) + ruido 2-componentes calibrado (48b) activos a la vez
(config "full"), el ruido impulsivo real revelo un FP que el ruido idealizado
escondia: lie 1/6 @2.17 s por vz aparente -0.66 sostenido (lag/recuperacion de
kalman, no un pico; medianas de z no lo quitaban). Mitigacion medida: puerta
drop>0.55 m en la ventana de vz (caidas 0.65-0.77, el FP 0.48). Resultado:
fall 6/6 @0.74 s, slowfall 6/6 @8.15 s, lie/sitfast/pick 0/6 en las 3
configuraciones, sin cambiar vz_th=-0.65. Detalle:
tests/results/fall_full_fidelity.txt.

---

## Lote 48f: 2 residentes con ruido calibrado [medido]

emu_fall2 acepta ahora el fichero de ruido por enlace (48b) y lo aplica a los
dos tags en ambas direcciones. Con ruido real: caida 6/6 @0.73 s (0.70 sin
ruido), el otro residente andando 0/6 FP. La cadencia trace-driven NO aplica a
multi-tag (la cadencia real multi-tag la domina el TDMA, que el emu ya modela);
aqui solo se activa el ruido.

---

## Lote 48g: A/B de variante a full-fidelity [medido emu]

compare_variant.sh corre ahora la suite de caidas en DOS condiciones por lado:
ideal (como antes) y full-fidelity (cadencia real trace-driven 48c + ruido por
enlace calibrado 48b). Probado con firmware_pre_r3 como variante:
full-fidelity fall stock 6/6 @0.74 s vs variante 6/6 @0.78 s, 0 FP en
lie/sitfast/pick en ambos lados, slowfall 6/6 ambos. Cuando el puerto
Makerfabs/Qorvo (agente COMPARACION) tenga directorio, el mismo comando da su
A/B realista: `bash host/emu/compare_variant.sh <dir_variante>`.
