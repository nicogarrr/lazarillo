# Auditoria de huecos del tunel UWB (SIMULADO)

> **SIMULADO (SIMULATED): casas sinteticas + RangeSim + solver LS; no es firmware, ni placa, ni vivienda real, ni verdad externa**

Generado por `Indoor-UWB/tests/sim/wind_tunnel_audit.py`. Casas sinteticas CC0, canal `RangeSim` y solver LS; no hay firmware, TDMA, radio, placa ni verdad externa.

## Matriz

- Casas: es_t2_65, es_t2_78, es_t3_88
- Trayectorias: static, walk, fall
- Tasa: 5.0 Hz
- Semillas: 11, 22, 33
- Perfiles: nominal, stress
- Huecos: none, burst_all, burst_low, low_missing
- Ventanas de hueco total por trayectoria (s): {'static': [[7.5, 9.5], [18.0, 20.0]], 'walk': [[7.5, 9.5], [18.0, 20.0]], 'fall': [[3.0, 5.0], [7.2, 9.2]]}

## Resultados por perfil y hueco

| perfil/hueco | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |
|---|---|---|---|---|---|---|---|---|---|---|
| nominal/none | 0.965 | 0.224 | 0.340 | 0.461 | -0.022 | 0.644 | 0.001 | n/d | 2.051 | 0.133 |
| nominal/burst_all | 0.780 | 0.284 | 0.306 | 0.424 | -0.031 | 0.653 | 0.001 | 2.000 | 1.993 | 0.133 |
| nominal/burst_low | 0.944 | 0.228 | 0.356 | 0.447 | -0.015 | 0.655 | 0.005 | 2.000 | 2.143 | 0.133 |
| nominal/low_missing | 0.907 | 0.200 | 0.335 | 0.352 | -0.026 | 0.661 | 0.002 | n/d | 2.402 | 0.289 |
| stress/none | 0.804 | 0.408 | 0.631 | 0.809 | -0.040 | 1.232 | 0.028 | n/d | 2.390 | 1.200 |
| stress/burst_all | 0.656 | 0.467 | 0.637 | 0.783 | -0.040 | 1.219 | 0.026 | 2.049 | 2.374 | 1.667 |
| stress/burst_low | 0.788 | 0.413 | 0.627 | 0.834 | -0.036 | 1.219 | 0.031 | 2.063 | 2.524 | 1.222 |
| stress/low_missing | 0.731 | 0.494 | 0.614 | 0.968 | -0.056 | 1.350 | 0.055 | n/d | 2.667 | 0.200 |

## Por trayectoria (todos los perfiles y huecos)

| trayectoria | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |
|---|---|---|---|---|---|---|---|---|---|---|
| static | 0.883 | 0.325 | 0.482 | 0.641 | -0.083 | 0.964 | 0.017 | 2.000 | 2.400 | n/d |
| walk | 0.898 | 0.373 | 0.455 | 0.627 | -0.118 | 0.942 | 0.017 | 2.016 | 2.251 | n/d |
| fall | 0.684 | 0.321 | 0.506 | 0.637 | 0.101 | 0.956 | 0.022 | 2.069 | 2.302 | 0.622 |

## Por casa (todos los perfiles y huecos)

| casa | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |
|---|---|---|---|---|---|---|---|---|---|---|
| es_t2_65 | 0.830 | 0.353 | 0.464 | 0.650 | -0.026 | 0.921 | 0.021 | 2.026 | 2.162 | 0.617 |
| es_t2_78 | 0.820 | 0.342 | 0.487 | 0.639 | -0.032 | 0.955 | 0.019 | 2.026 | 2.369 | 0.633 |
| es_t3_88 | 0.816 | 0.324 | 0.492 | 0.615 | -0.041 | 0.986 | 0.016 | 2.032 | 2.423 | 0.617 |

## Limites

- Todo es SIMULADO: no hay SPI, radio, antena, firmware, placas ni capturas nuevas.
- Un solo tag por ejecucion; no se modela TDMA ni colisiones. La capacidad multi-tag se mide en `tests/host/emu` (requiere g++).
- `dw3000_sim` no traza paredes ni muebles; el NLOS y los huecos son parametros declarados, no medidas de una vivienda.
- Las casas son tipologias sinteticas, no planos reales.
- La re-adquisicion se mide contra ventanas inyectadas de 2 s; no sustituye al jitter real de los CSV ni a una placa.
- Sin verdad externa (mocap/vision/cinta) no hay validacion de exactitud en hardware.
