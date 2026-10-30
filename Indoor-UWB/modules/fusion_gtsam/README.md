# fusion_gtsam - suavizado batch y autocalibracion host con GTSAM (opcional)

[GTSAM](https://github.com/borglab/gtsam) (borglab, licencia BSD, ver
`LICENSE.gtsam`; (c) Georgia Tech Research Corporation) como dependencia pip
OPCIONAL (`pip install gtsam`; ojo: la rueda PyPI 4.2 exige `numpy<2`).
No se copia codigo de GTSAM. Modulo **host de analisis offline**: no va al
firmware y **no compite con el filtro IMU/Kalman del tag** (ese filtro lo
fija el contrato IMU del lote 32; estos resultados son solo insumo).

- `smooth(anchors, cycles)`: factor graph batch sobre la trayectoria:
  rangos UWB con ruido robusto Huber (absorbe sesgo NLOS) + prior de
  movimiento entre ciclos. Interfaz de ciclos `(d, s, r)` de
  `tests/sim/dw3000_sim.py`.
- `autocal(D, M, P0)`: autocalibracion ancla-ancla por factor graph de
  rangos, alternativa al MDS+LM de `tests/sim/anchor_autocal.py`.
- CLI benchmark: `python3 gtsam_smooth.py --sketch <uwb_tag.ino> [--n 1200]`
  reproduce la comparativa contra GN crudo y el EKF del repo
  (`evaluate_alternatives`), mismas semillas y metricas.
- `test_gtsam_smooth.py`: se salta sin gtsam; exige que el suavizado mejore
  z y CEP95 del GN crudo y que la autocalibracion ideal converja (< 0.05 m).

## Medido [sim rangos + medido host tiempos, seed=1, escenario moving_nlos]

| estimador | RMSE x | RMSE y | RMSE z | CEP95 | fix | tiempo |
|---|---|---|---|---|---|---|
| GN crudo (por fix) | 0.111 | 0.126 | 0.650 | 0.326 | 0.996 | 0.62 s |
| EKF del repo | 0.087 | 0.095 | 0.507 | 0.235 | 1.000 | 0.66 s |
| **GTSAM batch** | **0.077** | **0.085** | **0.336** | **0.209** | 1.000 | 39.96 s |

n=1200 ciclos. GTSAM mejora z (-34 % vs EKF) y xy a costa de ~60x tiempo
(callbacks Python + LM batch): **solo offline** (post-analisis de capturas,
refinado de anclas tras un levantamiento). JSON: `evidence/medicion.json`.

Autocalibracion ROOM6 con bias real sin calibrar (mismo banco que
`anchor_autocal.py`): equivalente al pipeline existente (RMSE ancla
~2.10 m en ambos; tag CEP95 0.23 vs 0.187 LM / 0.41 LM+bias). Se incluye
como alternativa; no aporta ganancia medida ahi.

Independent merge audit: GTSAM4.2 + numpy1.26.4 in isolated environment:
synthetic smoothing z0.358<0.676, CEP950.211, ideal autocal RMSE0.010m.
This smaller test is not an independent reproduction of the1200-cycle table.
Install requirements-optional.txt in a separate environment, never downgrade
main test requirements(numpy2). Tests skipped by missing dependencies do not
count as validation.

Independent1200cycle reproduction (moving_nlos seed1,warmup200), current repo
`evaluate_alternatives` generator/EKF/metrics: GN z0.650 CEP950.326 0.62s;
EKF z0.507 CEP950.235 0.66s; GTSAM z0.336 CEP950.209 39.39s.
Measured host runtime, simulated ranges. z improves33.7%, CEP9511.1%, cost59.7x.
See evidence/reproduccion-piloto1200.json. This does not prove hardware accuracy
or generalization beyond this scenario/seed; batch uses future samples.
