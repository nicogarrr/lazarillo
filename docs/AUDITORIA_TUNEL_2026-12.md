# Auditoría del túnel de viento UWB: huecos y matriz de la siguiente ronda

Estado: 2026-12-10. Base `main` `37de5937`. Rama `audit/windtunnel-next`.
Esta auditoría **no** fusiona ni modifica la rama/PR `audit/uwb-windtunnel`
(PR #207); la usa como evidencia y para no repetir trabajo.

Etiquetas usadas: **MEDIDO** (ejecución con alcance declarado), **SIMULADO**
(datos o sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente). Un resultado
SIMULADO no se convierte en MEDIDO por cambiar la etiqueta.

## 1. Resumen ejecutivo

- El túnel rápido (`wind_tunnel.py`) mide posición xy/z con un solver LS y un
  canal declarado, pero **no mide firmware, TDMA, multi-tag, SPI, radio,
  antena, jitter real ni verdad externa**. El banco con firmware real
  (`tests/host/emu`) y el de escenarios (`scenario_bench.py`) requieren g++ y
  no se ejecutaron en esta auditoría; se citan resultados ya committed.
- PR #207 ya cubre, en SIL y con las 3 casas, el baseline por pisos y una
  comparativa de solvers robustos y geometrías. **No se duplica aquí**: esta
  rama añade la medición de huecos que faltaba (re-adquisición, caída de
  anclas bajas, DOP vertical, asentamiento de caída bajo huecos) en
  `Indoor-UWB/tests/sim/wind_tunnel_audit.py`.
- Los huecos mayores para la siguiente ronda son, por orden: fidelidad del
  canal/cadencia antes de optimizar; z y calibración de bias; caída de anclas
  bajas/geometría; asentamiento de caída y re-adquisición bajo huecos;
  multi-tag/TDMA; antenna delay real; fusión UWB+CSI con datos reales; HIL y
  verdad externa.
- La auditoría SIL nueva muestra que, en este solver:
  - un hueco total de 2 s cuesta **~15-19 puntos de fix rate**, pero el solver
    vuelve a fijar en la primera muestra tras el hueco (re-adquisición p95
    0-0,05 s): el coste es la indisponibilidad, no una histéresis del solver;
  - perder **un ancla baja** cuesta 6-7 puntos de fix, sube el p95 de |z| en
    baja altura un **23-25 %** y el DOP vertical p95 un **12-17 %**; perder las
    dos anclas bajas deja la z inobservable y el solver rechaza el fix;
  - el asentamiento tras caída pasa de **0,13 s** (nominal) a **1,20 s**
    (estrés NLOS/dropouts) y **1,67 s** con huecos totales; el p95 de |z| en
    baja altura pasa de **0,45 m** a **1,26 m**;
  - DOP vertical > 2 es más frecuente con estrés (5,4 %→12,4 %) y al perder
    un ancla baja (22-26 %), pero la cola de z condicionada a DOP > 2 **no**
    es peor que la cola global: el sesgo/NLOS domina la z, no solo la
    geometría.
- Bloqueos de esta ejecución: no hay g++ (no se regeneran emulador ni
  `scenario_bench`), no hay placa ni captura nueva, no hay verdad externa
  (mocap/visión/cinta) ni banco HIL. No se inventan cifras de hardware.

## 2. Evidencia usada

| Evidencia | Ruta | Etiqueta | Qué aporta | Límite |
|---|---|---|---|---|
| Orquestador SIL | `Indoor-UWB/tests/sim/wind_tunnel.py` | SIMULADO | Casas, trayectorias, `RangeSim`, solver LS, métricas xy/z/fix | No firmware, TDMA, jitter ni placa |
| Casas sintéticas | `Indoor-UWB/tests/sim/houses/layouts/` | SIMULADO | 3 tipologías CC0, 5-6 anclas, 2 bajas a 0.35 m | No son viviendas reales |
| Banco por pisos y variantes (PR #207) | `origin/audit/uwb-windtunnel`, `Indoor-UWB/tests/sim/wind_tunnel_bench.py` | SIMULADO | 3 casas × 5 trayectorias × 2/5/10 Hz × 3 semillas; robustos y geometrías | Abierto, no fusionado; sin g++ en esta ejecución |
| Banco con firmware real | `Indoor-UWB/tests/sim/scenario_bench.py` + `tests/host/emu` | SIMULADO (host) | Código del sketch extraído, cadencia, TDMA, caída, multi-tag | Requiere g++; no es placa |
| Multi-tag / slot | `Indoor-UWB/tests/results/emulador_multitag.txt`, `slot_capacity.txt`, `fall_vs_ntags.txt` | SIMULADO (host) | Capacidad, colisiones, cadencia por tag, caída con N tags | No modela radio/SPI real; `fall_vs_ntags` usa cadencia constante en un tag |
| Caída 30 semillas | `Indoor-UWB/tests/results/fall_current_30seed_stress.txt` | SIMULADO | Colas de detección laboratorio/S8 | Umbrales y escenarios hipotéticos; no clínica |
| Fusión UWB+CSI | `Indoor-UWB/tests/results/fusion_uwb_csi.txt` | SIMULADO + CSV real | Detector UWB en emulador; CSI sim y CSI-Bench | CSI de respiración no debe suprimir alarmas; datos reales limitados |
| Calibración/bias | `Indoor-UWB/tests/results/calibracion_csv.txt`, `z_bias_analysis.txt`, `antenna_delay_cal.py` | SIMULADO + CSV real | Bias por ancla medido en CSV; CRLB y proyección a z; `--selftest` de delay | No hay antenna delay medido ni verdad de altura |
| Holdout de fidelidad | `Indoor-UWB/tests/results/holdout_validation.txt` | SIMULADO vs CSV real | Brechas de sd/outliers/lag entre sim y test real | No es una fidelidad global; sin capturas nuevas |
| Estado y límites | `docs/TUNEL_VIENTO.md`, `Indoor-UWB/docs/FIDELIDAD_TUNEL.md`, `PROTOCOLO_Z.md` | DISEÑO / NO PROBADO | Qué existe, qué falta y criterios propuestos | Los criterios no son resultados |
| Auditoría nueva | `Indoor-UWB/tests/sim/wind_tunnel_audit.py`, `results/wind_tunnel_audit.{json,md}` | SIMULADO | Re-adquisición, anclas bajas, DOP vertical, caída bajo huecos | Un tag, sin firmware/TDMA/verdad externa |

## 3. Lo que ya cubre PR #207 (no repetir)

PR #207 (`audit/uwb-windtunnel`, commit `e5623cf3`) añade
`wind_tunnel_bench.py` y un baseline committed con 135 ejecuciones
(3 casas × static/walk/fall/lie/sit × 2/5/10 Hz × semillas 11/22/33). En su
canal declarado (no medido) obtiene, en global:

| Métrica (PR #207) | Baseline | Límite |
|---|---|---|
| fix rate | 0.959 | SIMULADO |
| RMSE xy (hold-last) | 0.218 m | SIMULADO |
| RMSE z (hold-last) | 0.330 m | SIMULADO |
| CEP95 xy | 0.426 m | SIMULADO |
| bias z | -0.017 m | SIMULADO |
| p95 |z| con z<0.5 m | 0.444 m | SIMULADO |
| asentamiento de caída | 0.252 s | SIMULADO |

Variantes medidas allí (mismas semillas y matriz):

- `robust_cauchy`, `robust_gated`, `robust_ransac` y `rssi_weighted` mejoran
  RMSE xy/z entre ~20 % y ~33 %, pero **aumentan outliers xy>1 m** (salvo
  `robust_gated`, que los baja un 73,6 % en el canal del banco y no generaliza
  en el estrés).
- `geometry_low_corners` mejora xy (-17,5 %) pero empeora z (+4,0 %) y se
  descarta; `geometry_low_raised` empeora z (+31,5 %); `geometry_high_only` es
  el control negativo (sin span z, fix 0).
- `bias_online` y `smoothing` son neutras.
- Bajo estrés NLOS/outliers, `robust_gated` pierde generalización entre casas;
  `robust_cauchy` y `rssi_weighted` mejoran RMSE pero con más outliers.

**Consecuencia:** la siguiente ronda no debe volver a medir “¿mejora Cauchy?”
sin añadir una hipótesis nueva (cola de outliers, puerta temporal, selección
de anclas, coste de fix) ni sin verdad externa. Tampoco debe importar el
benchmark de #207 en esta rama: se mantiene aislado.

### 3.1 Control de observabilidad de las variantes (2026-12-14, SIMULADO)

En `5545a9b5`, al perder la única ancla fuera del plano inclinado
`z = 1 + x/4`, seis rangos seguían disponibles. Cauchy, Cauchy con puerta
y RSSI aceptaban la posición reflejada: **90 de 90** muestras ambiguas
(RMSE z ≈ 1,22 m). Al exigir rango 3D también en el subconjunto que
se refina, aceptan **0 de 90**. Con la séptima ancla operativa conservan
**90 de 90**. RANSAC ya rechazaba el plano completo. El ensayo usa 1 s a
5 Hz, σ LOS de 0 y 0,01 m y semillas 11/22/33. Se reproduce desde
`Indoor-UWB/tests/sim/` con:

```sh
python3 -m unittest -v test_wind_tunnel_bench.BenchGeometryTest
```

El control también mantiene un rango antiguo con el bit de respuesta apagado,
prueba la recuperación y distingue anclas disponibles de las que usa el
ajuste final. Si no hay fix, `n_used` es cero; la posición retenida sigue
contando solo en las métricas que incluyen las muestras sin solución.

**Coste en disponibilidad**, sin recalibrar el baseline de #207. Fixes antes
→ después, sobre 2.340 muestras por columna y variante. Se usó
`run_matrix` con las tres casas, `static/walk/fall`, 5 Hz, semillas
11/22/33 y los perfiles del banco. Esta comparación no mide el rendimiento
de una placa ni la precisión en una vivienda.

| Variante | BENCH_PROFILE | STRESS_PROFILE |
|---|---:|---:|
| LS (control) | 2.280 → 2.280 | 1.941 → 1.941 |
| Cauchy | 2.331 → 2.329 | 2.216 → 2.167 |
| Cauchy con puerta | 2.299 → 2.298 | 2.067 → 2.035 |
| RANSAC | 2.327 → 2.325 | 2.197 → 2.190 |
| RSSI | 2.324 → 2.324 | 2.145 → 2.106 |

## 4. Mapa de huecos

| Hueco | Estado y evidencia | Qué falta | Dónde se mide | Prioridad |
|---|---|---|---|---|
| Multi-tag / TDMA | Host/emu: N=4-14, slots 8/16/33 ms, colisiones y CEP95 (`emulador_multitag.txt`, `slot_capacity.txt`); `fall_vs_ntags` usa cadencia constante, no colisiones | Matriz multi-tag con firmware real, offsets y drift; efecto en caída y fix por tag | EMU (g++) y HIL 2 tags | P0/P1 |
| z: bias y p95 | `z_bias_analysis`: CRLB σz 0.387 m (actual) vs 0.167 m (diversidad 0.1/2.5); bias común +10 cm proyecta -0.166 m; firmware con bias +15 cm: RMSEz 0.446 vs 0.164 sin sesgo; CSV reales con bias ±0.10-0.45 m | Verdad de altura y calibración aplicada; separar bias común, delay y geometría | SIL + EMU + PLACA | P0 |
| NLOS / outliers | PR #207: robustos mejoran RMSE pero suben outliers; estrés con `robust_gated` no generaliza | Trade-off explícito outliers/fix/latencia y generalización entre casas | SIL (nuevas hipótesis) + EMU | P0/P1 |
| Geometría / alturas | PR #207: variantes de geometría; auditoría nueva: perder 1 ancla baja sube p95 |z| bajo 23-25 % y DOP p95 12-17 %; 2 bajas fuera = sin fix | Optimización de colocación con coste de fix y caída; no solo RMSE | SIL + EMU + PLACA | P0 |
| Asentamiento de caída | PR #207: 0.252 s nominal, 1.189 s estrés; auditoría nueva: 0.133 s nominal, 1.20 s estrés, 1.67 s con huecos; 30 semillas: colas de 13.95 s (rápida) y 23.31 s (lenta) en S8 | Medir con firmware/cadencia real y verdad de evento; separar retardo de filtro de z y de detector | SIL + EMU + PLACA | P0 |
| Re-adquisición | Auditoría nueva: tras hueco total de 2 s el solver fija en la primera muestra (p95 0-0.05 s); huecos naturales en estrés p95 0.72 s; CSV reales p99 de ciclo 470-508 ms (`FIDELIDAD_TUNEL.md`) | Cadencia real trace-driven, firmware y caída; no confundir solver LS con firmware | EMU (g++) + HIL | P0/P1 |
| Antenna delay | `antenna_delay_cal.py` solo `--selftest`; bias por ancla de CSV no separa delay común | Medición por unidad con distancias conocidas y verdad; transferencia entre días/casas | PLACA / captura | P1 |
| Fusión UWB+CSI | `fusion_uwb_csi.txt`: UWB emulado + CSI sim/CSI-Bench; el CSI no debe suprimir alarmas (prioriza); errores correlacionados | Integración en el túnel con sesiones reales y criterio de no-supresión medido | DATASET + EMU + PLACA | P1 |
| Verdad externa / HIL | No existe banco HIL; protocolo y criterios en `docs/TUNEL_VIENTO.md` y `PROTOCOLO_Z.md` | Placas, conmutación, verdad externa, hash/boot_id y registro | PLACA / CAMPO | P0 para afirmar hardware |
| Fidelidad del canal | Holdout: error relativo sim vs test real sd 0.47/0.61, outliers 0.47/0.56, lag1 0.56/0.47; baseline real-real 0.10/0.19, 0.30/0.12, 0.30/0.34 | Reducir brecha antes de afirmar mejoras de algoritmo | SIL + CSV real | P0 |

## 5. Auditoría SIL nueva: re-adquisición, anclas bajas y DOP

`wind_tunnel_audit.py` no cambia el solver ni `wind_tunnel.py`. Añade una
matriz declarada y reproducible:

- Casas: las 3 de `houses/layouts/`.
- Trayectorias: static, walk, fall; 5 Hz; 30 s (fall 12 s).
- Semillas: 11, 22, 33.
- Perfiles: `nominal` (σLOS=0.10 m, pNLOS=0.08, pdrop=0.03, pout=0.01) y
  `stress` (σLOS=0.10, pNLOS=0.30, pdrop=0.08, pout=0.05).
- Huecos: `none`; `burst_all` (todos los enlaces caen 2 s al 25 % y 60 % de
  la trayectoria); `burst_low` (cae un ancla baja por ventana, alternando);
  `low_missing` (un ancla baja muere de forma permanente).
- Métricas: fix, RMSE xy/z (solo fix y hold-last), CEP95, bias z, p95 |z|,
  p95 |z| en z<0.5 m, outliers, DOP vertical p95, fracción DOP>2, hueco total
  hasta el siguiente fix, re-adquisición tras la ventana, recuperación,
  primer error tras hueco y asentamiento de caída.

El informe completo está en
[`Indoor-UWB/tests/results/wind_tunnel_audit.md`](../Indoor-UWB/tests/results/wind_tunnel_audit.md).
Resultados agregados (media de 3 casas × 3 semillas × 3 trayectorias; 216
ejecuciones):

| perfil/hueco | fix | RMSE xy(all) | RMSE z(all) | p95 |z| | p95 |z| z<0.5 | outs>1m | hueco p95 | reacq p95 | DOPz p95 | settle |
|---|---|---|---|---|---|---|---|---|---|---|
| nominal/none | 0.965 | 0.224 | 0.340 | 0.644 | 0.447 | 0.001 | n/d | n/d | 2.051 | 0.133 |
| nominal/burst_all | 0.780 | 0.284 | 0.306 | 0.653 | 0.442 | 0.001 | 2.000 | 0.000 | 1.993 | 0.133 |
| nominal/burst_low | 0.944 | 0.228 | 0.356 | 0.655 | 0.450 | 0.005 | 2.000 | 0.000 | 2.143 | 0.133 |
| nominal/low_missing | 0.907 | 0.200 | 0.335 | 0.661 | 0.551 | 0.002 | n/d | n/d | 2.402 | 0.289 |
| stress/none | 0.804 | 0.408 | 0.631 | 1.232 | 1.260 | 0.028 | n/d | n/d | 2.390 | 1.200 |
| stress/burst_all | 0.656 | 0.467 | 0.637 | 1.219 | 1.257 | 0.026 | 2.049 | 0.049 | 2.374 | 1.667 |
| stress/burst_low | 0.788 | 0.413 | 0.627 | 1.219 | 1.193 | 0.031 | 2.063 | 0.063 | 2.524 | 1.222 |
| stress/low_missing | 0.731 | 0.494 | 0.614 | 1.350 | 1.574 | 0.055 | n/d | n/d | 2.667 | 0.200 |

Deltas frente al mismo perfil sin hueco:

| Cambio | fix | p95 |z| z<0.5 | DOPz p95 | Lectura |
|---|---|---|---|---|
| nominal: perder 1 ancla baja | -5.8 pp | +23 % | +17 % | La geometría vertical se degrada y cuesta disponibilidad |
| stress: perder 1 ancla baja | -7.3 pp | +25 % | +12 % | Se repite la dirección; no es un artefacto de una casa |
| nominal: hueco total 2 s | -18.5 pp | -1.1 % | -2.8 % | El coste es el hueco; el solver re-fija al volver |
| stress: hueco total 2 s | -14.8 pp | -0.2 % | -0.7 % | Bajo NLOS, el coste es sobre todo disponibilidad |
| nominal: 1 baja cae 2 s | -2.1 pp | +0.7 % | +4 % | Un solo hueco de baja es tolerable |
| stress: 1 baja cae 2 s | -1.6 pp | -5 % | +6 % | Igual; el problema es perder las dos bajas |

Lectura de la auditoría:

1. **Re-adquisición:** no es un problema de histéresis del solver LS en SIL.
   Tras un hueco total de 2 s, el primer ciclo con enlaces vuelve a fijar
   (reacq p95 0-0,05 s). El hueco total p95 es ~2,0 s porque dura la ventana;
   en estrés hay además huecos naturales de 0,72 s por dropouts. La pregunta
   abierta es la cadencia/jitter del firmware y el filtro de caída, que exige
   emulador con traza real o placa.
2. **Anclas bajas:** son un punto único de fallo para z. Con una sola baja,
   el fix sigue, pero el p95 de |z| en baja altura sube ~23-25 % y el DOP
   vertical 12-17 %. Con las dos bajas fuera, el solver no tiene span z y
   rechaza el fix. La colocación y la tolerancia a la caída de un ancla baja
   son prioridad P0.
3. **Caída:** el asentamiento nominal (0,13 s) se degrada a 1,20 s con estrés
   y 1,67 s con huecos; el p95 de |z| en baja altura pasa de 0,45 a 1,26 m.
   No se puede prometer un tiempo de asentamiento con el canal nominal.
4. **DOP no lo explica todo:** la fracción DOP>2 sube con estrés y al perder
   una baja, pero el error z condicionado a DOP>2 no es peor que la cola
   global. La geometría importa, pero el sesgo/NLOS domina la z; calibrar y
   separar bias común/diferencial sigue siendo P0.
5. **Límites:** un tag, sin TDMA, sin firmware, sin paredes trazadas, sin
   verdad externa. Estas cifras ordenan hipótesis; no son validación.

## 6. Matriz de experimentos priorizada

Reglas comunes: casas `es_t2_65`, `es_t2_78`, `es_t3_88`; semillas fijas
11/22/33 para comparar con PR #207 y 30 semillas solo para colas; duración
20-30 s (fall 12-30 s); una casa/persona held-out se declara antes de mirar
resultados; los umbrales se congelan antes de ejecutar y no se rebajan después.
“Aceptación” es una propuesta de trabajo, no un resultado.

### P0: antes de optimizar

| ID | Pregunta | Matriz | Métricas | Aceptación propuesta | Tier |
|---|---|---|---|---|---|
| E0 | ¿El simulador representa el ruido/cadencia real? | Holdout real: train `uwb_positions_20251127_152533.csv`; tests `..._154628.csv` y `..._20251128_122723.csv`; sin semillas | sd/MAD/zero/outlier/lag1 de la primera diferencia; baseline real-real | Error relativo sim vs test ≤ baseline real-real en cada estadístico o se declara la brecha; sin E0 no se acepta una mejora de algoritmo como “real” | SIL + CSV |
| E1 | ¿Cuánto cuesta un hueco y cuánto tarda la re-adquisición? | 3 casas × static/walk/fall × 2/5/10 Hz × semillas 11/22/33; ventanas de 2 s; cadencia trace-driven `cadence_csv_20251125_120726.txt` | fix, hueco p95, reacq p95, error del primer fix, outliers post-hueco, settle | reacq p95 ≤ 0,5 s tras el fin del hueco; fix ≥ baseline - 2 pp; outlier post-hueco ≤ baseline + 1 pp | SIL (proxy) + EMU (g++) |
| E2 | ¿Qué geometría/altura hace usable la z y tolera fallos? | 3 casas × configuraciones 2/1/0 anclas bajas × alturas 0.35/1.0/2.4 m × static/walk/fall × semillas 11/22/33 | bias z, RMSE z, p95 |z|, p95 z<0.5, DOP, fix, settle | En HIL: los umbrales de `PROTOCOLO_Z`; en SIL: p95 z<0.5 mejora ≥20 % con fix ≥ baseline - 2 pp y xy no peor | SIL + EMU |
| E3 | ¿Cómo se degrada la caída con NLOS/dropouts y qué cola tiene? | 3 casas × fall × 2/5/10/15 Hz × nominal/stress/burst × 30 semillas | TP, latencia, FP (lie/sit), settle p95, cola máxima | TP ≥ 29/30, latencia p95 ≤ 2 s, settle p95 ≤ 1,5 s en estrés, sin cola > 3 s; FP de ADL declarados | SIL + EMU |
| E4 | ¿Qué variante robusta generaliza sin disparar outliers? | 3 casas × nominal/stress × semillas 11/22/33; Cauchy + puerta temporal, RANSAC + refit, RSSI + consistencia vertical | RMSE xy/z, outliers >1 m/>2 m, fix, settle, generalización por casa | Mejora ≥10 % en xy o z, outliers ≤ baseline + 1 pp, no empeora fix y generaliza en las 3 casas | SIL (partiendo de #207) |
| E5 | ¿La cadencia real cambia la caída y la re-adquisición? | 3 casas × fall/walk × cadencia real + ruido por enlace calibrado (`link_noise_csv_20251125_120726.txt`) × 30 semillas | TP/FP, latencia, settle, huecos, reacq | Reproducir el baseline EMU; si no, corregir el túnel antes de tocar el algoritmo | EMU (g++) |

### P1: capacidad y calibración

| ID | Pregunta | Matriz | Métricas | Aceptación propuesta | Tier |
|---|---|---|---|---|---|
| E6 | ¿Aguanta el TDMA con N tags? | 3 casas + pista × N=2,4,6,8,12 × slot 16/33 ms × offsets 0-15 ms × drift ±20/100/200 ppm × 5 semillas | fix por tag, latencia p95, colisiones, starvation, CEP95, caída | Sin starvation; fix ≥95 % por tag para N≤6 con slot 16 ms; colisiones 0 en el caso nominal; caída TP/latencia dentro de E3 | EMU (g++) + HIL 2 tags |
| E7 | ¿Se puede calibrar antenna delay por unidad? | 1-2 salas × 6 anclas × 2 tags × distancias 2/3/5 m × ≥200 rangos/par × 3 repeticiones | residuo RMS, z bias, RMSE z, transferencia a 2.5/4 m y otro día | Residuo ≤2 cm; |bias z| ≤0.10 m; transferencia ≤3 cm; hash/boot_id registrados | PLACA / captura |
| E8 | ¿La fusión UWB+CSI prioriza sin suprimir? | UWB emulado + sesiones CSI-Bench reales × 20 realizaciones; caída, vacío, tag soltado, dormir | sensibilidad, FP humanos, FP tag-soltado, supresión falsa | Sensibilidad ≥90 %; supresión de alarmas reales ≤10 %; FP tag-soltado baja frente a UWB-only; nunca usar CSI como veto | DATASET + EMU + PLACA |

### P2: verdad externa y campo

| ID | Pregunta | Matriz | Métricas | Aceptación propuesta | Tier |
|---|---|---|---|---|---|
| E9 | ¿Qué cambia en placa? | HIL 6+1 (y 2 tags si E6 lo pide); rejilla ≥20 puntos × 3 alturas × 3 repeticiones; fallos inyectados | rango crudo, jitter, latencia, bias, fix, z | `PROTOCOLO_Z`: GDOP≤3, |bias z|≤0.10, RMSE z≤0.25, p95≤0.40, RMSE xy≤0.15, fix≥95 %, con hash/boot_id/verdad | PLACA |
| E10 | ¿Cómo se comporta en una vivienda real? | Piso con consentimiento, usuarios y muebles held-out; rutina ADL y caída simulada segura | cobertura, error, usabilidad, privacidad, FPR/día | Protocolo de campo y revisión legal/clínica; sin promesas de producto sanitario | CAMPO |
| E11 | ¿Ajusta el modelo de pared/cuerpo/antena? | Sionna RT / CM1 / CM2 + capturas etiquetadas LOS/NLOS | distribución de rangos, sesgo, colas, correlación temporal | Brecha sim vs real declarada y menor que el baseline empírico; no se usa para calibrar y validar con la misma captura | SIL + CSV |

## 7. Decisiones

1. **No duplicar PR #207.** Su baseline y sus variantes robustas/geometría se
   usan como punto de partida; esta rama no importa su benchmark ni cambia
   `wind_tunnel.py`.
2. **Primero fidelidad y verdad, después algoritmo.** E0 y E5 son puertas:
   sin cadencia/ruido realistas y sin verdad externa, una mejora de RMSE en
   SIL no autoriza un cambio de firmware.
3. **La z se ataca con geometría + calibración, no subiendo la tasa.** La
   auditoría nueva y `z_bias_analysis` apuntan a bias/NLOS y a la pérdida de
   anclas bajas; la tasa no corrige un sesgo.
4. **La re-adquisición se mide en el emulador con traza real.** En SIL el
   solver LS vuelve en una muestra; el riesgo está en el firmware, el filtro
   de caída y el jitter, no en el LS.
5. **Multi-tag se mide en el emulador y luego en HIL.** El SIL de un tag no
   puede afirmar capacidad TDMA; los resultados existentes de `host/emu` son
   SIMULADOS y no sustituyen una placa.
6. **La fusión CSI prioriza, no suprime.** Los datos reales de CSI-Bench ya
   muestran supresión peligrosa si se usa como veto.

## 8. Bloqueos y lo que no se puede afirmar

- **g++ ausente en esta ejecución:** no se regeneraron `scenario_bench`,
  emulador, `slot_capacity`, `multitag` ni `fall_vs_ntags`; se citan los
  resultados committed. No se presentan como una ejecución nueva.
- **Sin placa:** no hay HIL, ni antenna delay medido, ni 2 tags reales, ni
  jitter de FreeRTOS/SPI/WiFi. Cualquier cifra de placa sería NO PROBADA.
- **Sin verdad externa:** el túnel SIL tiene verdad sintética, no mocap,
  visión ni cinta en una sala real. No se puede afirmar exactitud en una
  vivienda.
- **Sin capturas nuevas:** los CSV reales existentes son estáticos/antiguos y
  no cubren caída, multi-tag ni z con verdad.
- **PR #207 abierto:** no se fusiona aquí; su benchmark no se importa y sus
  resultados no se reetiquetan como MEDIDOS.
- **Datos personales/clínicos:** no hay campaña con personas; no se afirma
  detección clínica, FPR diario ni seguridad de un sistema de teleasistencia.

## 9. Próximos pasos concretos

1. Ejecutar E0 (`validate_holdout.py`) como puerta y registrar la brecha; no
   tocar umbrales de algoritmo hasta declararla.
2. Ejecutar E1/E5 en un entorno con g++ y trazas reales; si el emulador no
   reproduce el baseline committed, corregir el túnel antes de optimizar.
3. Ejecutar E2/E3 (anclas bajas y caída) en SIL y después con firmware;
   congelar los umbrales de `PROTOCOLO_Z` antes de la captura.
4. Abrir E6 (TDMA) con 2 tags reales solo después de E1/E5; el SIL de un tag
   no responde esa pregunta.
5. Mantener PR #207 como evidencia de solver/geometría y esta rama como
   evidencia de huecos/re-adquisición; no mezclar resultados ni ramas.
