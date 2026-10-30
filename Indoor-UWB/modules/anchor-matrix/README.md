# anchor-matrix: matriz de distancias ancla-ancla y autocalibracion

Modulo propio de Lazarillo: el algoritmo host recibe observaciones entre anclas y construye una
matriz de distancias. NO existe aún protocolo radio implementado para que
cada ancla escuche intercambios ajenos. La reconstrucción tiene libertad de
rotación/traslación/reflexión y necesita marco/controles independientes
(autocalibracion, una de las metas de Nico del 29-oct).

## Procedencia y licencia

- **Idea citada, codigo propio**: [kk9six/dw3000](https://github.com/kk9six/dw3000)
  @`1857deab` (paper UMotion, CVPR 2025) tiene el modo "distance-matrix" donde
  los nodos escuchan intercambios ajenos y construyen la matriz entre todos.
  **El repo NO tiene licencia** (revisado 31-oct-2026, ver
  `docs/referencias/kk9six-dw3000.md`): cero lineas copiadas;
  `src/anchor_matrix.h` es reimplementacion limpia en C++17 sin dependencias
  (ni numpy/scipy: portable a firmware).
- La validacion algoritmica previa con scipy (MDS + LM robusto + Procrustes +
  propagacion al error del tag) esta en `tests/sim/anchor_autocal.py`. Este
  modulo es la version portable para firmware/host, con su propia bateria.

## Piezas (`src/anchor_matrix.h`)

| Pieza | Que hace |
|---|---|
| `Book` | Libro simetrico N×N de distancias con fusion exponencial de observaciones repetidas (alpha 0.3 [SUPUESTO]) y cobertura |
| `mds3` / `mds3_iterative` | MDS clasico a 3D (autovectores por Jacobi propio); variante con imputacion iterativa cuando faltan enlaces |
| `refine` | Descenso de gradiente sobre el stress de las distancias OBSERVADAS (las imputadas no cuentan) |
| `pairwise_rmse` | Metrica invariante a rotacion/traslacion (no necesita Procrustes) |

## Evidencia (tests host, `tests/host/run_tests.sh`, solo g++)

[MEDIDO en host] el 31-oct-2026, todo verde:

- Distancias exactas: pairwise RMSE 1.7e-15 m (reconstruccion exacta).
- Coste: mds3+refine(200 it), N=6: **26 us** por calibracion (x86-64, -O2);
  asumible incluso a bordo del ESP32-S3 de forma ocasional [SUPUESTO].

[SIMULADO] habitacion ROOM6 (misma que `anchor_autocal.py`), ruido gaussiano
en ranging (sigma 0.03-0.10 m; 0.06 m es lo medido en CSVs reales del TFG),
baseline = anclas medidas a mano con error [SUPUESTO] 0.05-0.10 m:

| sigma ranging | sigma manual | matriz (RMSE) | manual (RMSE) | mejora |
|---|---|---|---|---|
| 0.03 | 0.05 | 0.0248 | 0.0732 | 2.95x |
| 0.03 | 0.10 | 0.0248 | 0.1470 | 5.93x |
| 0.06 | 0.05 | 0.0495 | 0.0732 | 1.48x |
| 0.06 | 0.10 | 0.0495 | 0.1470 | 2.97x |
| 0.10 | 0.05 | 0.0822 | 0.0732 | 0.89x |
| 0.10 | 0.10 | 0.0822 | 0.1470 | 1.79x |

Lectura honesta: la matriz por radio gana a la medicion manual salvo cuando
el ruido de ranging (0.10 m) supera a una medicion manual muy cuidada
(0.05 m); con el sigma medido en los CSVs del TFG (0.06 m) gana 1.5-3x.
Con 20% de enlaces caidos y sigma 0.10 degrada a 0.42 m: en despliegue real
hay que repetir rondas hasta cobertura alta antes de calibrar.

## Lo que falta para encenderlo en firmware [LEIDO/SUPUESTO]

1. Ronda de ranging ancla-ancla en el aire (hoy solo tag-ancla): cada ancla
   escucha respuestas ajenas y publica sus mediciones por MQTT; el `Book` se
   alimenta de esos mensajes. Planificacion escalonada estilo kk9six (idea
   citada, respuestas separadas por indice) para no colisionar.
2. Anclaje absoluto: la matriz da posiciones salvo rotacion/traslacion;
   basta fijar 1-2 anclas medidas a mano para alinear (Procrustes, ya
   validado en `anchor_autocal.py`).
3. NLOS entre anclas: sin robustez aun (Huber existe en la version python);
   integrar `cir-quality` como peso cuando este calibrado.
