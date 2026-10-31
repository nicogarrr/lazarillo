# tuning/ — comparativa y afinado de estimadores (brecha 7)

Cubre la brecha 7 de `docs/PRODUCTO_ESTADO.md` ("solo entonces afinar
IMU/CIR/Kalman/GTSAM y matriz de radio contra verdad-terreno retenida") con lo
que se puede hacer SIN hardware: una comparativa **reproducible** de
estimadores alternativos sobre el banco de escenarios de despliegue
(`tests/sim/scenario_bench.py`), sin tocar el firmware ni convertir ninguna
alternativa en default.

**TODO [SIMULADO]**: mismos escenarios, geometrias, canales y semillas del
banco existente; las mismas lineas de rangos (redondeadas) que consume el
pipeline del firmware alimentan las alternativas. No es evidencia en hardware
(ver `docs/FIDELIDAD_TUNEL.md`); la verdad-terreno retenida de captura fisica
es la brecha 4.

## Piezas

| Fichero | Qué es |
|---|---|
| `compare_scenarios.py` | Comparativa + afinado (`--tune`); escribe `results/tuning_compare.json`. |
| `lkalman_runner.cpp` | Runner host de LazarilloKalman (KALMAN<6,3>) sobre fixes GN; mismo modelo/params que el EKF numpy. |
| `gtsam_offline.py` | Helper aislado para GTSAM (la rueda PyPI 4.2 exige numpy<2, distinto del entorno del banco): JSON in/out, proceso aparte. |
| `test_tuning_bench.py` | Guarda: reproducibilidad bit a bit, coherencia con el baseline del banco, port C++ == referencia numpy, sanidad, gtsam opcional. |
| `results/tuning_compare.json` | Informe comprometido de la última ejecución (con `--tune` y gtsam, 1200 ciclos/escenario). |

## Comandos

```bash
# test (desde Indoor-UWB/tests/): ~20 s sin gtsam
python3 host/tuning/test_tuning_bench.py
# con gtsam (opcional): python3 host/tuning/test_tuning_bench.py --gtsam-python <python con gtsam>

# comparativa completa con afinado (~4-8 min; gtsam opcional)
python3 host/tuning/compare_scenarios.py --sketch ../firmware/tag/uwb_tag/uwb_tag.ino \
    --workdir /tmp/tune --tune [--gtsam-python <python con gtsam>] \
    --out host/tuning/results/tuning_compare.json
```

## Alternativas y convención de fix

- `firmware`: pipeline host del sketch real (baseline; su propia semántica de fix).
- `ekf`: EKF posición+velocidad (numpy, port de `sim/evaluate_alternatives.py`)
  sobre fixes Gauss-Newton de los rangos crudos.
- `lkalman`: LazarilloKalman (C++) sobre los mismos fixes, mismos parámetros.
- `gtsam`: suavizado batch OFFLINE (`modules/fusion_gtsam`); opcional, limitado
  a `--gtsam-max-cycles` (coste medido ~44 s/1200 ciclos en casa, ~20 s en pista).

Fix de las alternativas online: el ciclo es fix si el GN sobre rangos crudos da
solución (>=4 anclas, RMS<1 m). La métrica es EXACTAMENTE
`scenario_bench.compute_metrics` (mismo warmup descartado).

Afinado: rejilla fija q_pos × q_vel × r_meas, criterio min `cep95_xy` con
desempate `rmse_z`; `lkalman` hereda los parámetros ganadores de `ekf` (mismo
modelo; el test valida que ambos filtros coinciden <2 cm en mediana).

## Resultados [SIMULADO] (results/tuning_compare.json, 2026-10-31)

| escenario | firmware CEP95/z | ekf afinado CEP95/z | gtsam CEP95/z |
|---|---|---|---|
| casa_ha | 0.540 / 0.291 | **0.508 / 0.260** | 0.542 / 0.264 |
| casa_nlos | 0.660 / 0.393 | **0.610 / 0.372** | 0.669 / 0.358 |
| casa_ancianos | **0.500 / 0.238** | 0.501 / 0.235 | 0.526 / 0.240 |
| pista | 0.494 / **0.166** | 0.260 / 0.257 | **0.165 / 0.127** |
| pista_nlos | 0.611 / 0.415 | 0.419 / 0.556 | **0.367 / 0.405** |

Comparación con cautela: GTSAM usa solo los primeros 1200 ciclos, mientras
firmware/EKF usan la trayectoria completa. Estas columnas no son una
comparación controlada a igual ventana; no seleccionar un ganador entre
GTSAM y los filtros online a partir de esta tabla. El test GTSAM local
solo verifica 300 ciclos y métricas finitas, no reproduce toda la tabla.

Lectura (solo simulación): en casa el EKF afinado raspa unos puntos al
firmware; en pista (movimiento rápido) un filtro pos+vel sobre GN gana mucho
en xy pero PIERDE en z (el firmware conserva z mejor con sus límites y
prefiltros); GTSAM offline es el mejor en pista pero cuesta ~60x y no es un
filtro online. Ninguna alternativa domina: el firmware queda como default y
cualquier cambio de estimador necesita la verdad-terreno de la brecha 4.
Parámetros afinados por escenario en el JSON (`ekf_params`); no hay un único
juego óptimo para casa y pista (r_meas 0.09 vs 0.0225, q_vel 0.5 vs 2.0).

## Qué NO acredita

Sin hardware, sin SPI/radio, sin personas reales; los modelos de pared/cuerpo
son gruesos; gtsam corre sobre una ventana truncada (1200 ciclos), no sobre la
trayectoria completa; el afinado se hace sobre los MISMOS escenarios que la
evaluación (sin conjunto retenido: riesgo de sobreajuste a la semilla, otra
razón para no adoptar parámetros sin la brecha 4).

## Mezcla de estimadores (blend/, 2026-10-31)

A la pregunta "podemos crear una mezcla?": evaluada en `blend/` con
protocolo afinado/retenido por semillas y variantes de escenario. Resultado
[SIMULADO]: la mezcla ganadora del afinado (XY ponderada EKF/firmware por
innovacion + Z del firmware) mejora el cep95_xy un 23.9% medio contra
firmware en el retenido y gana al EKF en los 6 escenarios, pero NO GANA la
regla pre-declarada: el fallback solo-EKF importa volcados de Z
catastroficos en ~0.1% de ciclos de pista y rmse_z empeora >2%. El firmware
queda como default. Detalle: `blend/README.md` y
`blend/results/blend_compare.json`.
