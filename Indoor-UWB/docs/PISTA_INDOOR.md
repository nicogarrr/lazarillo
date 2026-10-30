# Pista indoor: marco por esquinas/lineas, sesiones, recorridos y mapa de calor

Estado: 2026-10-31. **TODO SIMULADO**: no hay ninguna medida de una pista
real todavia (sin hardware comprado, ver `docs/TFM-PLAN.md`).

Modulos en `Indoor-UWB/tests/sim/`:

| Modulo | Que hace | Etiqueta |
|---|---|---|
| `court_frame.py` | Marco de pista (modelo futsal 40x20 por defecto) y ajuste de la transformacion UWB -> pista por esquinas medidas y/o intersecciones de lineas medidas (bandas, fondos, medio campo). Ajuste cerrado por minimos cuadrados (semejanza 2D: rotacion + traslacion + escala opcional). Residuos por punto de control y residuos angulares de lineas como diagnostico del replanteo. | [SIMULADO] hasta replantear una pista real; dimensiones [leido reglamento futsal 38-42 x 18-22 m, no verificado en la pista de Nico] |
| `court_sessions.py` | `Session`: secuencia de muestras (t, x, y, z, fix_valid) con metadatos; JSON con version de esquema; estadisticas (distancia, velocidades, tercios de pista) [calculado]; `heatmap`: histograma 2D de permanencia por celda (conserva el tiempo total, invariante testado); render PNG opcional con matplotlib. | [SIMULADO] |
| `court_trajectories.py` | Recorridos simulados: `sprint_wing` (sprint por banda y vuelta), `figure_eight` (ocho central), `random_cuts` (cortes aleatorios 1-3 s, determinista por seed), `keeper` (portero). dt=1/36 s [medido TFG README ~36 Hz]; velocidades 1.5-6.5 m/s jugador [supuesto]; z=1.4 m [supuesto chaleco espalda alta, ver `tag_comfort.py`]. | [SIMULADO] |

Tests: `python3 sim/test_court_frame.py` (22 pruebas; registrado en
`run_all.sh` paso 1b). Cubren: recuperacion exacta del marco con
rotacion/traslacion/escala, residuo acotado con ruido, rechazo de control
colineal/insuficiente, intersecciones de lineas como esquinas de control,
roundtrip de sesion JSON, conservacion de permanencia del mapa de calor,
recorridos dentro de la pista y techo de velocidad.

Uso previsto con datos reales (cuando haya pista y placas):

1. Replantear esquinas (y opcionalmente puntos sobre bandas/fondos) midiendo
   su posicion UWB con un tag fijo: `fit_frame(model, points=..., lines=...)`.
2. Capturar sesiones reales via `uwb_data/` y cargarlas como
   `Session(source="REAL")`; el formato JSON ya lo soporta.
3. `heatmap(sesiones, frame, cell=1.0, extent=(0,0,L,W))` para mapas de
   calor de ocupacion por sesion o jugador.

Lo que NO hace: no toca firmware, no publica MQTT, no usa el escaneo
LiDAR (eso es `tools/scan-room/`), no valida precision UWB real (los
residuos del ajuste son calidad del replanteo, no error del sistema).
