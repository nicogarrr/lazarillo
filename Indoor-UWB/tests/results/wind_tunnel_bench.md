# Tunel de viento UWB: baseline y optimizaciones (SIMULADO)

> **SIMULADO (SIMULATED): casas sinteticas + canal RangeSim + solver; no es placa, ni vivienda real, ni validacion en hardware**

Generado por `Indoor-UWB/tests/sim/wind_tunnel_bench.py`. No es una placa ni una vivienda real; las casas son tipologias sinteticas CC0.

## Matriz ejecutada

- Casas: es_t2_65, es_t2_78, es_t3_88
- Trayectorias: static, walk, fall, lie, sit
- Tasas: 2.0, 5.0, 10.0 Hz
- Semillas fijas: 11, 22, 33
- Duracion por trayectoria (s): {'fall': 12.0, 'lie': 12.0, 'sit': 12.0, 'static': 20.0, 'walk': 20.0}
- Canal declarado: sigma_los=0.1 m, p_nlos=0.08, p_out=0.01, p_drop=0.03

## Baseline por casa

| casa | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | p95 |z| z<0.5 | outs>1m | settle caida |
|---|---|---|---|---|---|---|---|---|
| es_t2_65 | 0.968 | 0.222 | 0.311 | 0.432 | -0.015 | 0.427 | 0.001 | 0.244 |
| es_t2_78 | 0.960 | 0.219 | 0.336 | 0.424 | -0.018 | 0.453 | 0.001 | 0.256 |
| es_t3_88 | 0.950 | 0.214 | 0.344 | 0.423 | -0.017 | 0.452 | 0.001 | 0.256 |
| global | 0.959 | 0.218 | 0.330 | 0.426 | -0.017 | 0.444 | 0.001 | 0.252 |

## Baseline por trayectoria

| trayectoria | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | p95 |z| z<0.5 | outs>1m | settle caida |
|---|---|---|---|---|---|---|---|---|
| static | 0.994 | 0.207 | 0.349 | 0.411 | -0.025 | n/d | 0.001 | n/d |
| walk | 0.996 | 0.198 | 0.330 | 0.386 | -0.051 | n/d | 0.000 | n/d |
| fall | 0.910 | 0.227 | 0.294 | 0.455 | 0.007 | 0.443 | 0.001 | 0.252 |
| lie | 0.918 | 0.233 | 0.339 | 0.456 | 0.006 | 0.446 | 0.001 | n/d |
| sit | 0.979 | 0.227 | 0.339 | 0.424 | -0.019 | n/d | 0.001 | n/d |

## Variantes contra el baseline (mismas semillas y matriz)

Deltas globales y por casa. `RMSE xy` y `RMSE z` incluyen hold-last cuando no hay fix.

| variante | veredicto | dRMSE xy | dRMSE z | dCEP95 | dfix | douts>1m | generaliza |
|---|---|---|---|---|---|---|---|
| bias_online | neutra: sin mejora material | -0.3% | -0.6% | -0.7% | +0.4% | +5.0% | si |
| geometry_high_only | descartada: control negativo (sin span z) | +92.6% | +47.5% | n/d | -100.0% | n/d | no |
| geometry_low_corners | descartada: no mejora global (xy/z/fix/settle) | -17.5% | +4.0% | -22.8% | -1.1% | -100.0% | no |
| geometry_low_raised | descartada: no mejora global (xy/z/fix/settle) | -5.6% | +31.5% | -7.9% | -5.5% | -65.4% | no |
| robust_cauchy | recomendada: mejora y generaliza | -32.3% | -32.9% | -43.8% | +3.4% | +376.2% | si |
| robust_gated | recomendada: mejora y generaliza | -32.5% | -31.9% | -44.2% | +3.1% | -73.6% | si |
| robust_ransac | recomendada: mejora y generaliza | -23.9% | -20.7% | -32.2% | +3.3% | +578.3% | si |
| rssi_weighted | recomendada con reserva: outliers | -20.1% | -26.4% | -37.4% | +3.0% | +1028.4% | si |
| smoothing | neutra: sin mejora material | -1.0% | -1.2% | -0.4% | -0.0% | +0.7% | si |

## Decisiones

- Recomendadas: `robust_cauchy`, `robust_gated`, `robust_ransac`, `rssi_weighted`
- `bias_online`: neutra: sin mejora material.
- `geometry_high_only`: descartada: control negativo (sin span z).
- `geometry_low_corners`: descartada: no mejora global (xy/z/fix/settle).
- `geometry_low_raised`: descartada: no mejora global (xy/z/fix/settle).
- `rssi_weighted`: recomendada con reserva: outliers (outliers xy>1m empeoran en es_t2_65; outliers xy>1m empeoran en es_t2_78; outliers xy>1m empeoran en es_t3_88; outliers xy>1m empeoran en el global).
- `smoothing`: neutra: sin mejora material.
- El veredicto de arriba es con el canal del banco; bajo estres NLOS/outliers manda la seccion de estres.

## Limites y bloqueos

- Todo es SIMULADO: no hay SPI, radio, antena, placas ni capturas nuevas.
- No hay g++ en el entorno de esta ejecucion, asi que el banco host/emu (scenario_bench, emulador de firmware) no se usa como evidencia aqui.
- `dw3000_sim` no modela paredes ni trazado de rayos; el NLOS es un parametro declarado.
- Las casas son tipologias sinteticas, no planos ni viviendas reales.
- Un resultado mejor en simulacion no demuestra mejora en una vivienda real.


## Estres NLOS/outliers (evidencia adicional, SIMULADA)

Canal declarado: sigma_los=0.1 m, p_nlos=0.3, p_out=0.05, p_drop=0.08.

| variante | veredicto | RMSE xy | RMSE z | outs>1m | outs>2m | settle caida |
|---|---|---|---|---|---|---|
| baseline | - | 0.430 | 0.609 | 0.047 | 0.001 | 1.189 |
| robust_cauchy | recomendada: mejora y generaliza | 0.357 | 0.584 | 0.026 | 0.003 | 0.400 |
| robust_gated | descartada: no generaliza entre casas | 0.432 | 0.496 | 0.003 | 0.000 | 0.400 |
| robust_ransac | neutra: sin mejora material | 0.425 | 0.603 | 0.041 | 0.005 | 0.372 |
| rssi_weighted | recomendada: mejora y generaliza | 0.338 | 0.544 | 0.024 | 0.000 | 0.400 |

El estres no sustituye a la matriz baseline: solo comprueba si las variantes robustas empeoran bajo mas NLOS/outliers.
