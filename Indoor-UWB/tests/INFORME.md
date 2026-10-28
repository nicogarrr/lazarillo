# Banco de pruebas verificable del firmware del tag UWB

**Pregunta de partida** (Nico): "¿Cómo puedes testear que funciona el código?
Era lo más difícil en el TFG: no sabía si funcionaba hasta meterlo en anclas y
tag. Piensa formas de hacer una simulación 100% verificable."

**Respuesta corta**: toda la lógica matemática y de estado del sketch es
verificable al 100% en host, ejecutando **el propio código extraído verbatim
del `.ino`** contra un simulador de rangos con límites teóricos conocidos
(CRLB). Lo que no es verificable sin hardware es lo físico: el DW3000 real (SPI,
tiempos de radio), el canal RF (multitrayecto, NLOS reales), el TDMA en el aire
y la convivencia WiFi+UWB en dos núcleos. Esa brecha se cierra con 8 pruebas
físicas mínimas (checklist al final).

Todo lo que sigue está etiquetado: **[medido]** = ejecutado en el sandbox con
el código real; **[teoría]** = cálculo analítico verificable; **[opinión]** =
criterio mío.

---

## 1. Cómo está construido (y por qué es verificable)

```
uwb_tag.ino (main o PR #5)
   │  host/extract_core.py   ← extrae VERBATIM: WLSQ, invertMatrix4x4,
   ▼                          Kalman distancia/posición, mediana, anchorsPos,
generated/tag_core.cpp         TDMA, estado global y constantes. Si no
   │                           encuentra un fragmento, falla: nunca testa una copia.
   ▼  g++ + host/pipeline.cpp (driver: selftest + run; el pegamento inline de
pipeline                     TaskUWB está portado línea a línea y MARCADO como
   │                           no verbatim — es el único sitio así)
   ├── selftest: T1..T9 (unitarios + property-based + fuzz 20 000 ciclos)
   └── run: ciclos de ranging por stdin ◄── sim/dw3000_sim.py (LOS/NLOS/dropout)
                                            ◄── replay/replay_csv.py (CSVs reales)
        sim/crlb.py: CRLB + covarianza teórica del estimador exacto del firmware
        sim/montecarlo.py / sim/evaluate_alternatives.py
```

Propiedad clave: el binario ejecuta el texto del sketch, no una reescritura.
Contra `main` los tests T2/T7/T8 **fallan reproduciendo los bugs** que la PR #5
corrige; contra `fix/uwb-tag-firmware-hardening` pasan todos. Eso es la prueba
de que el banco detecta diferencias reales de comportamiento.

## 2. Resultados medidos

### 2.1 Selftest [medido] — `results/selftest_{pr5,main}.txt`

| Test | PR #5 | main |
|---|---|---|
| T1 WLSQ exacto (6 anchors, 200 posiciones) | PASS, error máx 0.75 mm | PASS |
| T2 15 subsets de 4 anchors exactos | PASS (coplanar {1,2,4,5} rechazado 50/50) | FAIL (coplanar aceptado 1/50) |
| T3 caída A3+A6 y recuperación | PASS, sin NaN, recupera a 0.0000 m | PASS (no siempre: ver S3/T8) |
| T4 mediana | PASS | PASS |
| T5 Kalman distancia (estacionario teórico p=0.0371) | PASS (0.0371) | PASS |
| T6 smooth limits (x=-2 → -0.2) | PASS | PASS |
| T7 TDMA | PASS (tag2 con turno, ciclo 66 ms) | **BUG detectado**: ciclo=slot=33 ms → tag 2 nunca tiene turno |
| T8 fuzz 20 000 ciclos aleatorios | PASS, 0 salidas malas | **FAIL: 294 ciclos con salida fuera de cota** |
| T9 anchor responde d=0 | INFO: sesgo xy de 0.515 m (ver §4) | igual |

### 2.2 Cotas teóricas para z [teoría] — `results/crlb.txt`

Con anchors solo a 0.8 m y 1.8 m, σ_ranging = 10 cm, en el centro (5.3, 3.2, 1.2):

| | σx | σy | σz | z/x |
|---|---|---|---|---|
| CRLB (óptimo) | 0.058 | 0.061 | **0.387** | 6.7× |
| Estimador exacto del firmware (teoría) | 0.058 | 0.062 | **0.392** | 6.7× |

El estimador del firmware es **casi eficiente** (toca la CRLB) en el centro: la
z mala no es culpa del solver, es de la geometría. Ningún software arregla esto
(ver §4, recomendación 3). En esquinas la z teórica sube a 0.46–0.52 m.

### 2.3 Monte Carlo [medido] — `results/montecarlo_pr5.txt`

- **S1** estático centro, σ=10 cm, 2000 ciclos: std **x=0.023, y=0.023,
  z=0.155** (ratio z/x = 6.7×, igual que la teoría). La cadena completa
  (mediana+Kalman distancia+Kalman posición) baja el ruido ~2.5× respecto a la
  cota de un solo disparo. fix_rate=1.00, NaN=0, z_clamped=0.
- **S2** muerte permanente de A3+A6 (supervivientes coplanares): fix_rate=0.000,
  NaN=0, salida congelada con `fix_valid=false` (comportamiento correcto: la
  telemetría lo dice). En `main` el mismo subset o es rechazado o, peor,
  aceptado con basura (ver S3).
- **S3** los 15 subsets de 4 anchors (σ=10 cm): PR #5 rechaza los dos subsets
  degenerados (sin {2,5} y sin {3,6}, fix_rate=0.00) y el resto queda con
  std x/y ≈ 0.04–0.06 m, z ≈ 0.23–0.55 m. Ojo: **sin {1,4} y sin {2,6} se
  degradan mucho** (x ~0.5 m) aunque se acepten. En `main`, sin {2,5} se
  **acepta con std x=0.512, z=0.997**: posiciones malas marcadas como válidas.
- **S4** movimiento + NLOS 15% + dropout 5%, 5000 ciclos: RMSE_xy=0.181 m,
  fix=0.87, NaN=0 (en `main`: RMSE_xy=0.213 y aparición de z_clamped).

### 2.4 Replay de CSVs reales [medido] — `results/replay_pr5.txt`

4 capturas reales de `uwb_data/` (3 de nov-2025 con 6 anchors, 1 de jul-2025
con 5) pasadas por el pipeline: **todas finitas, acotadas, deterministas bit a
bit**, con golden sha256 guardado para regresión. Plausibilidad |xy replay − xy
grabado| (mediana tras warmup): 0.19 m en captura estática (124316), 0.76 m en
parcialmente móvil (120726), 2.43 m en la muy móvil (134419) — esperable: los
CSV se grabaron con el firmware antiguo y el replay incluye el lag de los
filtros. Los CSV no graban RSSI: se usa el modelo rssi(d) (limitación
declarada; solo afecta a pesos del WLSQ).

### 2.5 Comparativa de estimadores [medido] — `results/alternativas.txt`

Mismos rangos simulados para todos, métricas: RMSE x/y/z, CEP95, fix, excursiones.

**E1 estático LOS (2000 ciclos):**
| estimador | RMSE x | RMSE y | RMSE z | CEP95 | exc máx |
|---|---|---|---|---|---|
| **A firmware real** | **0.021** | **0.023** | **0.158** | **0.054** | 0.52 |
| B Gauss-Newton crudo | 0.058 | 0.062 | 0.359 | 0.149 | 0.97 |
| C GN + prefiltro | 0.027 | 0.029 | 0.182 | 0.068 | 0.57 |
| D WLSQ firm. + prefiltro | 0.027 | 0.029 | 0.183 | 0.069 | 0.62 |
| E EKF pos+vel | 0.044 | 0.046 | 0.270 | 0.112 | 0.85 |
| F z fija (prior) | 0.057 | 0.061 | 0.000 | 0.147 | **0.24** |

**E2 movimiento + NLOS 15% + drop 5% (5000 ciclos):**
| estimador | RMSE x | RMSE y | RMSE z | CEP95 | exc máx |
|---|---|---|---|---|---|
| A firmware real | 0.116 | 0.106 | 0.354 | 0.247 | 2.09 |
| **C GN + prefiltro** | **0.046** | **0.049** | **0.335** | **0.119** | 1.78 |
| D WLSQ firm. + prefiltro | 0.071 | 0.065 | 0.415 | 0.122 | 13.82 ⚠ |
| E EKF | 0.074 | 0.087 | 0.489 | 0.213 | 1.70 |

**E3 estático NLOS 30% + A3 muerto (2000 ciclos):** A gana en z (0.453 vs
0.642 de C); C gana en x. D con/sin rechazo de residuo: **sin diferencia
medible**.

## 3. Nota por pieza (criterio explícito)

Escala 0–10. Criterio: corrección verificada (tests), eficiencia estadística
(vs CRLB), robustez medida (fuzz/NLOS/caídas), coste que introduce.

| Pieza | Nota | Evidencia |
|---|---|---|
| Inversión 4×4 + rechazo no-finito (PR #5) | **9** [medido] | T2/T3/T8: 0 salidas malas en 20 000 fuzz; coplanar rechazado 100%. No es 10: el umbral relativo 1e-5 no está calibrado contra la CRLB del subset (acepta sin{1,4} degradado, S3). |
| Solver WLSQ cuadrático | **7** [medido] | Casi eficiente en estático (toca CRLB). Pierde frente a Gauss-Newton con NLOS/movimiento (E2: z 0.415 vs 0.335) y admite una excursión de 13.8 m que GN no produce. Edge d=0 (T9). |
| Mediana (ventana 5) | **8** [medido+opinión] | T4: elimina picos. Coste [opinión]: 2 ciclos de lag por anchor y suaviza NLOS largos que deberían rechazarse, no mediatizarse. |
| Kalman de distancia | **8** [medido] | T5: converge al estacionario teórico 0.0371; ÷2.5 el ruido (B vs C en E1). [opinión] q=r=0.06 sin justificar físicamente; debería salir del σ real medido (checklist físico 2). |
| Kalman de posición adaptativo | **5** [medido] | Gana en estático (E1: 0.021 vs 0.027; E3 z: 0.453 vs 0.642) pero **pierde 2.5× en movimiento** (E2 CEP95 0.247 vs 0.119): los umbrales de q reaccionan tarde. |
| Geometría de anchors | **4** (z) / **8** (xy) [teoría] | CRLB: z/x = 6.7× en toda la sala; σz ≥ 0.39 m en el centro, 0.5 m en esquinas. xy es buena (0.06 m). |
| Dynamic anchor skipping | **7** [medido+opinión] | S2/S4: funciona y recupera. [opinión] 2 fallos consecutivos con timeout de 3 ms es nervioso para radio real; sin histéresis temporal más allá de 2 s. |
| TDMA (PR #5) | **9** [medido] | T7: aritmética de slots verificada, static_assert correcto; bug de main reproducido. [opinión] deriva de reloj entre tags no modelada: en el aire hará falta margen de guarda (checklist 3). |
| Smooth limits | **6** [medido+opinión] | T6 verificado. [opinión] comprimir ×0.1 en vez de rechazar esconde problemas de geometría y crea posiciones "plausibles pero inventadas". |
| Floor fix z=1.0 + flag z_clamped (PR #5) | **7** [medido] | z_clamped=0.00–0.01 en todos los escenarios: rara vez interviene, y ahora se declara. Bien. |
| Telemetría (seq/boot_id/utc/fix_valid) | **8** [medido parcial] | fix_valid/fix_age verificados en S2 (congelado y declarado). utc/SNTP no verificable en host → checklist físico 4. |

## 4. Recomendaciones (solo las que ganan con evidencia)

1. **Añadir 1–2 iteraciones de Gauss-Newton tras el WLSQ** (el WLSQ cuadrático
   como inicialización). [medido] E2: z 0.415→0.335, CEP95 0.122→0.119, y
   elimina la excursión de 13.8 m. Coste: ~20 líneas, negligible en ESP32.
2. **Hacer el Kalman de posición sensible a la innovación, no a la distancia
   al estado anterior**: si |medida − estado| > 0.3 m, subir q de inmediato
   (hoy tarda ciclos porque compara con el estado ya filtrado). [medido] E2:
   CEP95 0.247→0.119 potencial. Alternativa más simple: quitar el filtro de
   posición y depender del prefiltro de distancias (C), a costa de peor z en
   estático (0.18 vs 0.16). Yo haría la innovación.
3. **La z no la arregla software**: con anchors a 0.8/1.8 m, σz ≥ 0.39 m
   [teoría+medido]. Subir un anchor por encima de 2.2 m (o al suelo) o fusionar
   barómetro/ToF. F muestra el techo si la altura se conociera (exc máx 0.24).
4. **NO añadir EKF/UKF/filtro de partículas** [medido]: el EKF pierde contra
   GN+prefiltro en los 3 escenarios; UKF/partículas no van a ganar donde un EKF
   bien puesto no gana [opinión fundamentada en E].
5. **NO añadir rechazo por residuo tal como está** [medido]: D2 ≈ D en todo.
6. **Fix barato real — tratar d≤0 como no-respuesta** [medido, T9]: hoy un
   anchor que responde con distancia 0 entra al WLSQ como "tag en el anchor" y
   sesga 0.5 m la posición. Es un `if` en `TaskUWB`.

## 5. Emulación del ESP32: hasta dónde se puede llegar

[opinión informada; no ejecutado en este sandbox — no hay toolchain ESP32]

- **QEMU (fork espressif/qemu)**: ejecuta el binario real con FreeRTOS y ambos
  núcleos; WiFi solo con red simulada limitada. Sirve para: arranque, tareas,
  colas/mutex, JSON, lógica MQTT contra un broker local. NO sirve para: DW3000
  (no hay modelo del chip; el SPI leería basura), tiempos de radio, TDMA real.
- **Renode**: buen soporte ESP32 reciente, periféricos básicos; igual: sin
  modelo DW3000 no hay ranging. Se podría escribir un modelo SPI del DW3000 que
  devuelva timestamps sintéticos (semanas de trabajo; solo merece si se quiere
  testear la máquina de estados de ranging, no la precisión).
- **Wokwi**: simulador web ESP32 con chips custom (API pública). Igual que
  Renode: habría que modelar el DW3000 como custom chip. Útil para demo, no
  para verificación.
- **arduino-cli build** (ya hecho en la PR #5): verifica compilación, tamaños y
  buffers. Es el nivel de emulación con mejor retorno/esfuerzo y ya está hecho.

**Lo que NINGÚN emulador da hoy**: el comportamiento RF del DW3000 (timestamps
de 15.65 ps, clock offset, CIR), el canal interior con multitrayecto, la
interacción TDMA de 2 tags + 6 anchors en el aire, la convivencia WiFi 2.4 GHz
+ UWB, consumo y watchdogs bajo carga real, y la deriva de reloj entre nodos.

## 6. Qué queda verificable al 100% y qué no

**Verificable al 100% en host (hecho aquí)**: solver y sus casos degenerados,
filtros (mediana, ambos Kalman), smooth limits, floor fix, máquina de estados
de skipping, aritmética TDMA, serialización de la lógica de posición,
invariantes globales (nunca NaN, siempre acotado), regresión sobre CSV reales.

**Solo validable en hardware** + prueba física mínima:

| # | No verificable en host | Prueba mínima |
|---|---|---|
| 1 | Build + wiring SPI del DW3000 real | Flashear 1 tag + 1 anchor: arranca y publica MQTT con seq/boot_id |
| 2 | σ y bias reales del ranging (el sim asume 10 cm LOS) | Tag a 1/2/5 m medidos con cinta: comparar; recalibrar `sigma_los` y `kalman_dist_q/r` con lo medido |
| 3 | TDMA en el aire con 2 tags | 2 tags publicando: cada uno ~15 Hz, sin solapes (mirar seq y timestamp_ms en el broker durante 10 min) |
| 4 | SNTP contra el broker (sin internet) | `utc_s` null hasta sync; verificar comportamiento documentado con broker local |
| 5 | Caída real de anchors | Desenchufar A3+A6: fix_valid=false, sin NaN, última posición 2 s; reconectar y ver recuperación (valida T3/S2 en vivo) |
| 6 | z real contra cinta métrica | Tag a 0.5/1.0/1.5 m en el centro, 5 min cada una: σz medido vs 0.39 predicho → calibra el sim |
| 7 | NLOS real (metal, pared) | Interponer chapa entre tag y un anchor: comparar bias/salida con el modelo NLOS del sim |
| 8 | Estabilidad dual-core + WiFi + MQTT | Soak 24 h: huecos en `seq`, resets de `boot_id`, memoria libre |

Con 1–6 hechos, el simulador queda calibrado con parámetros medidos y el banco
pasa de "verificable con supuestos" a "verificable con parámetros reales".

## 7. Cómo ejecutar

```bash
cd Indoor-UWB/tests
./run_all.sh        # extrae, compila, selftest, Monte Carlo, CRLB, replay
```

Contra `main` fallan T2/T7/T8 a propósito (reproducen los bugs de la PR #5).
Contra `fix/uwb-tag-firmware-hardening` todo pasa. Salidas crudas en `results/`.
