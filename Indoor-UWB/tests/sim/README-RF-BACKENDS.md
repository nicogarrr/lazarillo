# Backends RF opcionales para el tunel de viento (evaluacion 31-oct-2026)

Evaluacion practica (clonado + ejecutado en sandbox) de repos externos para el
simulador. Etiquetas: [medido] = ejecutado en el sandbox; [simulado] = salida
de simulacion; [leido] = fuente externa (paper/repo/estandar).

## Que se integra en este PR (todo opcional, nada rompe lo existente)

| Modulo | Fuente | Licencia | Que aporta | Evidencia |
|---|---|---|---|---|
| `ieee802154a.py` + tests | Estandar IEEE 802.15.4a (informe 15-04-0662-02-004a) | texto de estandar, implementacion propia | PDP CM1/CM2 (residencial LOS/NLOS) con dianas publicadas; sesgo leading-edge -> error de ranging NLOS | [simulado] CM1: 5.3/5.0 ns exceso, 5.5/5.0 rms; CM2: 9.5/9.9, 8.4/8.0; sesgo leading-edge CM2 medio 0.31 m, >30 cm en 26 % |
| `noise_heavytail.py` + tests | SUPfeiffer/uwb-simulator | MIT (aviso en cabecera) | ruido de ranging con colas de literatura medida (Cauchy/Gamma) + cadencia por anchor con jitter | [medido] p99/p50: gauss 3.8x vs ht_cauchy ~70x; 36.0 Hz/anchor; vectorizado ~100x mas rapido que el original (12 s -> 0.1 s/100k) |
| `rt_channel_sionna.py` + tests | NVlabs/sionna (sionna-rt) | Apache-2.0 | trazado de rayos fisico en sala (materiales ITU, 6.5 GHz); camino a usar la geometria escaneada (PLY) de scan-room | [medido] sala 5x5x2.6 m, 1M rayos, depth 3: 0.5 s CPU; 57 caminos; LOS 19.162 ns vs 19.16 ns geometrico; |a| LOS = espacio libre <1 % |

## Probado y NO integrado

| Repo | Licencia | Resultado | Por que no |
|---|---|---|---|
| pylayers/pylayers (0.5) | MIT (IETR 2016) | [medido] import base OK; `antprop.channel`/`slab` cargan solo tras: vars de entorno PYLAYERS/BASENAME, stub de mayavi, instalar matplotlib/pandas/seaborn/networkx/shapely/descartes; `signal.waveform` y `simul.link` FALLAN (`from scipy import linspace`, eliminado en scipy>=1.12); `Ctilde.prop2tran` exige estado interno no documentado (FUsignal, nfreq) | Riesgo de resurreccion alto: sin mantenimiento desde dic-2022, dependencias rotas con scipy actual, API interna sin documentar. Su papel (ray tracing UWB) lo cubre sionna-rt mantenido. Solo referencia de conceptos. |
| Legincy/gps-no-simulation | SIN LICENCIA | [leido] solo 2D (x,y), distancia pitagorica + publicacion MQTT imitando al hardware, UI Flask | Sin licencia = no copiar. Ideas citadas abajo. Ademas es menos capaz que dw3000_sim.py actual (sin z, sin NLOS, sin RSSI). |

## Ideas citadas de gps-no-simulation (sin copiar codigo)

- Publicar las medidas simuladas por MQTT en los mismos topics que el hardware
  real, de modo que el pipeline (frontend /ws, grabacion CSV) no distinga sim
  de real: util para probar el pipeline completo sin placas.
- Interfaz web para mover tags/anchors y ver rangos en vivo.
- Ya cubierto en el repo: cadencia por anchor y errores tipicos del DW3000.

## Notas

- `noise_heavytail.py` lleva el aviso MIT de uwb-simulator en su cabecera
  (porciones adaptadas). IEEE 802.15.4a es un estandar publico; la
  implementacion es propia a partir del informe (sin codigo copiado).
- sionna NO se añade a requirements-tests.txt: es opcional y pesa
  (tensorflow CPU). Sus tests usan `importorskip`.
- Decision pendiente (piloto/backend unico del tunel): este PR deja los tres
  modulos como opcionales; no elige backend.

Independent integration audit:11IEEE/heavy-tail tests actually executed with
pytest, not by running test files as scripts (that would collect zero tests).
Ray backend must use requirements-rf-optional.txt in separate environment.
sionna-rt2.2.0 fails on Python3.10 (typing.Self); pinned1.2.2/Mitsuba3.8.0 is
the tested API. Missing optional deps mean SKIP, never a measured pass.
