# Fidelidad del túnel de viento (emulador) — auditoría y plan de calibración (lote 48)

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
