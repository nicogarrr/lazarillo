# Barrido secuencial de anclas en el tunel (SIMULADO)

> **SIMULADO**: casas sinteticas + canal RangeSim + solver LS; no es placa.

El firmware no mide las 6 anclas a la vez: las recorre dentro del slot TDMA
de 33 ms (`TDMA_SLOT_DURATION_MS` en `uwb_tag.ino`). El tunel las media todas
en la misma posicion verdadera. Ahora `wind_tunnel.py --sweep-ms` (y
`run_seed/run_wind_tunnel(sweep_ms=...)`) muestrea la verdad de cada ancla en
`t + sweep*i/(n-1)`, interpolada entre muestras. `sweep_ms=0` (defecto)
reproduce el comportamiento historico bit a bit; el baseline committed no
cambia.

## Medido (2026-12-13, esta ejecucion)

3 casas (`es_t2_65`, `es_t2_78`, `es_t3_88`) x semillas 11/22/33, 5 Hz,
canal del banco (sigma_los=0.10, p_nlos=0.08, p_out=0.01, p_drop=0.03):

| trayectoria | sweep | RMSE xy | RMSE z | fix |
|---|---|---|---|---|
| walk 20 s | 0 ms | 0.1986 | 0.3196 | 0.993 |
| walk 20 s | 33 ms | 0.1983 | 0.3195 | 0.993 |
| walk 20 s | 66 ms | 0.1987 | 0.3206 | 0.993 |
| fall 12 s | 0 ms | 0.2295 | 0.3192 | 0.907 |
| fall 12 s | 33 ms | 0.2295 | 0.3199 | 0.907 |
| fall 12 s | 66 ms | 0.2296 | 0.3207 | 0.907 |
| static 20 s | 0/33/66 ms | 0.2080 | 0.3562 | 0.996 |

Skew puro (sigma_los=0, 10 Hz, semilla 11, media de 3 casas): walk a 1 m/s
con 33 ms da RMSE xy 1.05 cm y z 0.85 cm (66 ms: 2.11/1.69 cm; a 0.5 m/s,
la mitad); fall con 33 ms da xy 0.20 cm y z 0.84 cm.

## Lectura

El skew del barrido existe y ahora es medible, pero a 33 ms es ~1 cm frente
a ~20 cm de RMSE del canal declarado: **no es la brecha dominante** del
tunel y no explica la diferencia con placa. Las brechas que mandan siguen
siendo canal/NLOS, bias por ancla y jitter de cadencia (ver
`docs/AUDITORIA_TUNEL_2026-12.md` y `Indoor-UWB/docs/FIDELIDAD_TUNEL.md`).
Sirve como control: quien atribuya un error de decimetros al barrido
secuencial tiene que traer otra evidencia.
