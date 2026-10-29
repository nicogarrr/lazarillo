# Banco de pruebas del sistema UWB - informe de verificacion

**Pregunta de partida** (Nico): "como puedes testear que funciona el codigo?
Era lo mas dificil en el TFG: no sabia si funcionaba hasta meterlo en anclas y
tag."

**Respuesta corta, a fecha de hoy**: el sistema tiene 5 capas de verificacion
sin hardware, todas ejecutadas en sandbox con numeros medidos:

1. **Pipeline host** (`host/`): la logica del `.ino` extraida VERBATIM
   (selftest T1-T9, fuzz 20 000 ciclos, replay de CSVs reales).
2. **Simulador de rangos calibrado** (`sim/`): ruido y bias ajustados a
   capturas reales; cotas teoricas CRLB.
3. **Emulador full-stack** (`host/emu/`): anclas + tags ejecutando el firmware
   real extraido, TDMA por slots, escenarios BEFORE/AFTER (E1-E6, S1-S7b).
4. **Optimizador de anclas** (`sim/anchor_optimize.py`): CRLB vectorizado +
   evaluacion con el solver real del firmware + validacion en el emulador.
5. **Tunel de viento CSI** (`csi_sim/`): lo que RuView no puede medir sin
   hardware (presencia tras pared, caidas, vitales, conteo).

Etiquetas: **[medido]** = ejecutado aqui; **[teoria]** = calculo analitico;
**[hipotesis]** = plausible pero sin medir; **[opinion]** = criterio mio.
Nada de esto es "100% realista": las secciones 8 y 9 dicen que supuestos
mandan en cada numero.
---
## 1. Estado del firmware verificado
Main actual: solver WLSQ cuadratico + refinamiento Gauss-Newton amortiguado
(`refineGaussNewton`), WLSQ de 8 argumentos con `local_quality`,
MAX_FAILURES=2 con reintento a 2 s, TDMA corregido, telemetria
seq/boot_id/utc/fix_valid. Encima, en pila de PRs (lotes 4-6): backoff
exponencial ante fallo sostenido, gracia ante trama ajena, Kalman de posicion
adaptativo continuo, cache de getDataJson en mutex, anchor_rssi por MQTT.
Contra el `main` anterior a la ronda 3 los tests T2/T7/T8 fallaban
reproduciendo bugs reales; contra el main actual todo pasa.
## 2. El problema de la z: bias, no (solo) geometria
[medido] Calibracion contra captura real 124316 (tag estatico, 6 anclas):
- Ruido de ranging tras quitar bias: **sigma ~ 5-6 cm** (el sim usaba 10 cm:
  era pesimista x2).
- **Bias por ancla de ±0.10-0.19 m** (en otros CSVs hasta ±0.45 m). Ejemplo
  calibrado: {+0.12, -0.08, +0.15, -0.05, -0.13, +0.09} m.
- Con la geometria actual (anclas a 0.8/1.8 m), los bias se proyectan a z
  **~4.5 veces mas que a xy**: un bias de 0.15 m aparece como ~0.7 m de error
  en z. Esto explica la z mala en campo mejor que el ruido.
[medido] CRLB + Monte Carlo (sigma=10 cm, geometria vieja): sigma_z >= 0.39 m
en el centro, z/x = 6.7x, y el estimador del firmware toca la CRLB (0.392 vs
0.387): el solver no era el cuello de botella.
**Consecuencia**: la z se arregla (a) quitando bias (calibracion por ancla o
correccion tipo antenna-delay) y (b) mejorando la geometria vertical (seccion 3).
Nico tenia razon empiricamente: subir anclas a 2.2 m sin quitar bias no
arreglo la z en campo; el sim calibrado reproduce exactamente eso.
## 3. Posiciones de ancla: barrido y optimizacion
### 3.1 Barrido altura x situacion [medido, sim calibrado + solver real]

6 anclas, mismas x/y, variando alturas: a 0.1/2.5 m la z empeora a 0.14-0.20 m
de RMSE en TODAS las situaciones frente a 0.35-0.47 con 0.8/1.8 m. Mas
separacion vertical siempre gana; el techo no estaba en la geometria sino en
el bias (seccion 2) y en donde caen las anclas (seccion 3.2).

### 3.2 Optimizacion de posiciones [medido] - `results/optimizacion_anclas.txt`

Metodo: criba CRLB vectorizada (11 ms/candidato) + refinamiento local +
evaluacion con el SOLVER REAL del firmware (WLSQ+GN via adapt_pipeline) por
situacion (futsal/residencia/tienda), con NLOS y robustez "peor caso perdiendo
1 ancla". Seleccion del ganador SOLO entre finalistas con robustez evaluada.

| config | score | z futsal | peor caso -1 ancla (z) |
|---|---|---|---|
| actual (instalada, N=6) | 1.405 | 0.476 | 1.262 |
| **optimizada N=6** | **0.449** | ~0.10 | ~0.2 |
| optimizada N=8 | 0.233 | - | 0.106 (sweet spot) |
| optimizada N=12 | 0.200 | - | mejora marginal |
| optimizada N=4 | fragil | - | fix 0.88; con 1 ancla fuera colapsa |

Coordenadas ganadoras N=6 (x,y,z en metros, sala 10.6x6.35):
A1(1.47,3.99,1.58) A2(3.23,2.38,0.19) A3(8.22,1.31,0.54)
A4(3.64,1.36,2.32) A5(10.18,4.13,2.19) A6(4.00,0.18,2.36)

Validacion del layout N=6 en el EMULADOR full-stack [medido]:
| escenario | RMSEz antes | RMSEz despues |
| S1 estatico | 0.228 | **0.013** (zbias -0.209 -> -0.005) |
| S2 | 0.218 | 0.090 |
| S3 movimiento | 0.224 | 0.110 (CEP95 xy igual: el lag es del TDMA, no de la geometria) |
| S4 NLOS | 0.198 | 0.139 (fix 0.94 -> 0.97) |

**[hipotesis] abierta para Nico**: las posiciones optimas son INTERIORES
(hacen falta techo/tripodes, no solo paredes). Si la restriccion real es
"solo pared", el optimizador se re-ejecuta con el perimetro como dominio
(cambio de una linea) y los numeros seran peores: decision de montaje suya.

## 4. Emulador full-stack [medido] - `host/emu/`

Anclas y tags compilan el firmware real (nucleo extraido verbatim;
`firmware_pre_r3` congelado para A/B) y ejecutan TDMA por slots con tiempo de
mundo unico. E1-E6 unitarios OK; escenarios S1-S7b BEFORE/AFTER.

Resultados clave de la pila actual (lotes 4-6):
- Backoff exponencial: S7 fix 0.01 -> 0.20; S7b 0.45 -> 0.90.
- Kalman adaptativo continuo (pos+dist): S3 futsal CEP95 1.120 -> 0.843;
  S2 0.246 -> 0.185; S1 sin cambio.
- Multitag: barrido 1-12 tags, puntos dulces medidos (tabla en
  `results/emulador_multitag.txt`).

Lecciones de diseno del emulador (documentadas en `host/emu/README`):
el tiempo de mundo solo lo avanza el bucle de simulacion (si los nodos lo
avanzan, todo se corrompe); los cambios de firmware a nivel de bucle solo se
ven en el A/B si el runner los transcribe con guarda (LOOP_BATCH4).

### 4.1 Reconciliacion GN: mis numeros vs los del otro agente

Mi comparativa E2 (pipeline host, sim): GN+prefiltro CEP95 0.119 vs firmware
0.247 (-52%). El otro agente midio GN amortiguado en su harness: -14%
(peor). Los dos son ciertos y no se contradicen: **parte de mi ganancia venia
del prefiltro (mediana + plausibilidad), no del GN en si**; y el GN sin
amortiguar puede empeorar con geometrias malas. Conclusion honesta: el GN
amortiguado del main actual es una mejora modesta y segura; el salto grande lo
dan el prefiltro y la calidad local (local_quality) alimentando los pesos.

## 5. Tunel de viento CSI (RuView) [medido en simulador] - `csi_sim/`

SIMULADO != REAL. Modelo: OFDM 802.11n (52 subportadoras, 20 MHz, 2.4 GHz),
multicamino + ruido termico, humano = reflector puntual. Metricas de amplitud
(como ESP32-CSI real). Tabla completa y supuestos en `results/csi_sim.txt`.

| caso | resultado |
|---|---|
| Presencia tras pladur (respirando) | 30/30, FA vacio <=1/30 |
| Presencia tras ladrillo (solo respiracion) | **NO detectable** a SNR 25 dB (1/30): hallazgo |
| Ladrillo + caminar | 15/15 (detector Doppler coherente) |
| Caidas | 20/20, latencia media 2.89 s, **0 FA en 24 h** simuladas |
| Respiracion (rpm) | error 0.008 Hz (~0.5 rpm) a SNR 15-35 dB |
| Pulso | fuera de alcance declarado (1-2 mm << ruido) |
| Conteo 1 vs >1 | 15/15 y 15/15 (caso duro: sincronizadas/ladrillo no probado) |

Leccion de diseno clave: promediar amplitudes entre subportadoras ANTES de la
varianza (el ruido cae x7 y la senal humana sobrevive, porque la modulacion es
coherente entre subportadoras y el ruido no); y NUNCA suavizar para detectar
caidas (la caida aliasa a ~13 Hz a 50 pkt/s y el suavizado la borra).

## 6. Comparativa de estimadores (historica, pipeline host) [medido]

E1 estatico LOS: firmware real RMSE x/y/z = 0.021/0.023/0.158, CEP95 0.054.
E2 movimiento+NLOS: GN+prefiltro CEP95 0.119 vs firmware 0.247 (ver 4.1).
EKF pierde contra GN+prefiltro en los 3 escenarios: NO meter EKF/UKF/
particulas [medido + opinion]. Rechazo por residuo tal como estaba: sin
diferencia medible (D2 ~ D). Edge d=0 (anchor respondiendo distancia 0) sesga
0.5 m: tratar como no-respuesta.

## 7. Nota por pieza

Movida y mantenida en `NOTAS.md` (escala 0-10 con evidencia por pieza).

## 8. Realismo: que supuestos mandan

1. **Bias por ancla** (seccion 2): domina la z. Hasta que se calibre en
   hardware, TODOS los numeros de z del sim llevan ese bias modelado.
2. **Atenuacion de paredes** (CSI): tabla ITU-R P.2040 [teoria]; la real
   varia x2 -> los casos "pared" son los menos fiables.
3. **Humano puntual** (CSI): sin extremidades ni absorcion.
4. **NLOS del sim UWB**: modelo +0.3-0.8 m sesgado; el NLOS real por material
   solo se calibra con la prueba fisica 7.
5. **TDMA en el aire**: el emulador usa slots perfectos sin deriva de reloj
   ni colisiones de airtime (tick 1 ms > airtime 250 us: los solapes reales
   NO se reproducen; la gracia por trama ajena es [teoria]).

## 9. Fuentes y licencias

- Capturas reales `uwb_data/` (Nico): base de la calibracion sigma/bias.
- ITU-R P.2040 (atenuacion de materiales) [teoria citada].
- Qorvo DW3000 datasheet + app notes (antenna delay, Two-Way Ranging).
- NIST TN 2076 (UWB en interiores) [citado].
- arXiv:2210.05888 (Shalaby et al., bias dependiente de potencia) [citado].
- Zenodo 8280736 (dataset UWB publico, CC-BY-4.0) [citado, no redistribuido].
- Todo el codigo del banco es original del proyecto; no se copia codigo de
  terceros. Renode/Wokwi/QEMU referenciados como herramientas, no incluidos.

## 10. Lo que sigue sin ser verificable sin hardware

| # | Pendiente | Prueba minima |
| 1 | sigma/bias reales por ancla | Tag a 1/2/5 m con cinta: recalibrar sim y pesos |
| 2 | TDMA real 2 tags | 10 min en broker: ~15 Hz c/u, sin solapes en seq |
| 3 | Caida real de anclas | Desenchufar A3+A6: fix_valid=false sin NaN; reconectar |
| 4 | z real | 0.5/1.0/1.5 m en el centro, 5 min: contra prediccion |
| 5 | NLOS real | Chapa entre tag y ancla: comparar bias con el modelo |
| 6 | CSI real (ESP32) | 5 min respirando a 1 m: confirmar que 0.5 rpm se sostiene |
| 7 | Soak 24 h | seq sin huecos, boot_id estable, memoria |
## 11. Como ejecutar
./run_all.sh                                   # pipeline host + sim + replay
host/emu/build_emu.sh && host/emu/emu_tests    # emulador E1-E6
python3 sim/anchor_optimize.py                 # optimizador de anclas
python3 csi_sim/test_csi_scenarios.py          # tunel de viento CSI
