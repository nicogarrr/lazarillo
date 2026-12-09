# Protocolo de captura E1/E3c para altura (z) y calibración

Estado 2026-12 (HEAD 22852e00): **protocolo propuesto, no ejecutado**. Nada de
este documento ni de las herramientas asociadas se ha validado con hardware
nuevo. No existe captura real con verdad de altura (`z_true`); la `z` solo se
ha evaluado en emulador. Las cifras de aceptación son umbrales propuestos y
revisables, no resultados, y siguen pendientes de datos reales.

Checklist antes de usar `z_analysis.py` sobre una captura real:

* filtrar las filas con `fix_valid=False` y con `z_clamped=True` (hoy la
  herramienta no lo hace);
* agrupar por punto y repetición antes de agregar métricas (hoy no lo hace);
* calcular el GDOP vertical en cada punto, no solo en un punto de referencia;
* conservar `z_true` como columna obligatoria; sin verdad externa no hay
  métricas de exactitud.

Los tests sinteticos existen y son ejecutables a mano. `ANCHOR_BIAS_M` del
firmware tiene ahora exactamente `NUM_ANCHORS` entradas y se indexa por la
posicion interna 0-based (`ii`, la fila de `anchorsPos[ii]`/`ID_PONG[ii]`), NO
por el ID fisico del ancla (con IDs 1..6, el ancla 3 usa el indice 2).
`tools/check_firmware_config.py` compara `anchorsPos`, `ID_PONG`,
`ANCHOR_BIAS_M` y un JSON de configuracion/instalador; falla si cambian la
geometria, el orden o las longitudes. La calibracion real sigue pendiente de
una campana medida.

Objetivo: medir la componente vertical sin auto-engaño y obtener sesgos por
ancla que se puedan revisar antes de tocar el firmware. Los valores de sesgo y
de retardo de antena **no se inventan**: si no hay captura, `ANCHOR_BIAS_M` se
queda a cero.

Herramientas:

```
python3 Indoor-UWB/tools/z_analysis.py POSITIONS.csv \
    --metadata z_capture_metadata.json --json z_metrics.json --md z_metrics.md

python3 Indoor-UWB/tools/calibrate_anchor_bias.py RANGES.csv \
    --anchors z_capture_metadata.json --json bias.json
```

`z_analysis.py` mide error de `z` y, si hay verdad xy, error xy (si no,
dispersión); calcula GDOP vertical si hay geometría.
`calibrate_anchor_bias.py` estima sesgos por ancla por mínimos cuadrados y
falla con aviso si el sistema está subdeterminado. Ninguna de las dos escribe
en el firmware.

Tests sintéticos (stdlib, sin hardware):

```
python3 Indoor-UWB/tools/test_z_analysis.py
python3 Indoor-UWB/tools/test_calibrate_anchor_bias.py
```

Verificacion sketch <-> config (sintetica o real, sin flashear):

```
python3 Indoor-UWB/tools/check_firmware_config.py \
    --sketch Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino \
    --config /ruta/a/config.json
```

## 1. Geometría de anclas

- Mínimo 6 anclas, **al menos dos alturas distintas** (ejemplo: 0.3 m y 2.2 m;
  no es una receta, medir la altura real). Evitar que todas queden coplanares:
  una geometría coplanar da GDOP vertical enorme o infinito.
- Medir cada ancla con cinta o láser (x, y, z) y anotar la tolerancia. No usar
  el plano del despliegue como si fuera la verdad física.
- Comprobar la geometría con distancias cruzadas ancla-ancla (cinta/láser) y
  compararlas con las coordenadas declaradas. Una discrepancia > 2 cm invalida
  la sesión.
- Registrar la orientación de la antena del tag y de cada ancla; no cambiarla
  a mitad de campaña.
- Calcular el GDOP vertical en cada punto de la rejilla antes de capturar. Si
  es degenerado, la captura no puede demostrar una mejora de z.

## 2. Rejilla de puntos y repeticiones

- **≥ 20 puntos** (x, y) que cubran la sala, incluyendo centro, bordes y
  esquinas. Añadir puntos a varias alturas de tag (ejemplo: 0.5, 1.2, 1.8 m)
  si se quiere separar sesgo de geometría.
- **3 repeticiones por punto**, en días u horas distintas si es posible, para
  separar repetibilidad de deriva lenta.
- Estático: ≥ 60 s por repetición, tag inmóvil y sin personas moviéndose en la
  línea de visión. Anotar la hora exacta de cada repetición.
- En movimiento (si aplica): trayectoria con referencia externa independiente
  (mocap, visión o marcadores), nunca x/y del propio solver.

## 3. Verdad de altura y de posición

- Verdad de z con cinta/láser (o mocap/visión externa), tolerancia declarada
  ≤ 1 cm en z y ≤ 2 cm en xy; si no se alcanza, declararlo y bajar la
  afirmación que se puede hacer.
- Medir la altura del tag en el mismo punto físico donde está la antena, no la
  altura del trípode ni la del suelo.
- Aproximar al punto desde arriba y desde abajo (histéresis mecánica) y anotar
  la diferencia; si supera la tolerancia, revisar el montaje.
- La verdad se escribe en el CSV/JSON antes de mirar los resultados del
  solver. Prohibido corregir la verdad después de ver el error.

## 4. LOS / NLOS y held-out

- Sesiones separadas y etiquetadas: LOS despejado, NLOS cuerpo (persona entre
  tag y ancla) y NLOS mobiliario/pared. No mezclar sin etiqueta.
- Personas y salas **held-out**: se declaran antes de la campaña y no se usan
  para calibrar sesgos ni ajustar umbrales. El análisis de held-out se hace
  una sola vez, al final.
- Registrar quién está en la sala, dónde y durante qué intervalos.

## 5. Reloj, firmware y chip

- Hash SHA-256 del firmware de tag y de ancla compilados; versión de filtros.
- `boot_id` al inicio y al final; cualquier reinicio invalida o parte la
  sesión. Registrar si SNTP está sincronizado y si el reloj es `millis` o
  `epoch`; anotar el desfase UTC.
- Revisión del chip DW3000 y de la placa; no mezclar revisiones sin declararlo.
- Antes de cada bloque: encender, esperar estabilización, comprobar que las 6
  anclas responden y que la tasa de fixes es la esperada. Los ~15 Hz/tag con
  2 tags y slot de 33 ms son diseño/emulador; los CSV históricos dan
  18,5-19,2 Hz. Anotar la tasa observada, no asumir la nominal.
- Inyección de fallos (opcional y etiquetada): apagar un ancla, bloquearla,
  forzar pérdida de etapa o NLOS. Se analiza por separado; no se usa para
  calibrar el caso nominal.

## 6. Criterios de aceptación (propuesta revisable)

Estos criterios **siguen pendientes de datos reales**: no se han cumplido ni
refutado con una captura de hardware. Para poder afirmar una mejora de `z` en
LOS estático, con la verdad externa y tras la calibración revisada:

| Métrica | Umbral propuesto |
|---|---|
| GDOP vertical en los puntos usados | ≤ 3 (declarar los que lo superen) |
| Sesgo de z | \|bias\| ≤ 0.10 m |
| RMSE de z | ≤ 0.25 m |
| MAE de z | ≤ 0.20 m |
| p95 de \|error z\| | ≤ 0.40 m |
| RMSE xy (si hay verdad xy) | ≤ 0.15 m |
| Repetibilidad: std de z por punto | ≤ 0.05 m |
| Disponibilidad de fix | ≥ 95 % de las muestras |

Son umbrales de trabajo, no promesas: si la campaña no los cumple, el
resultado es "no cumple", no se rebaja el umbral después de ver los datos.
Cualquier cambio de umbral se documenta antes de la siguiente campaña.

## 7. Qué invalida la captura

- Verdad tomada del solver, de la fusión o de cualquier salida que use UWB.
- Anclas movidas, geometría no medida o alturas coplanares no declaradas.
- Firmware/hash distinto entre tag y anclas, o hash que no coincide con el CSV.
- Reinicios, cambios de `TAG_ID`, de posición o de orientación no registrados.
- Mezclar LOS/NLOS, calibrar con held-out, o repetir análisis hasta que salga
  el número deseado.
- Menos de 3 repeticiones o menos de 20 puntos para una afirmación de z.
- Aplicar `ANCHOR_BIAS_M` al firmware sin revisión humana y sin volver a medir.

## 8. Flujo de análisis

1. Rellenar `docs/z_capture_metadata.template.json` y validar que no quedan
   `TODO`.
2. Capturar posiciones y rangos crudos con los metadatos y hashes.
3. `z_analysis.py` sobre posiciones: bias/RMSE/MAE/p95 de z y xy, GDOP. Antes
   de agregar, filtrar `fix_valid=False`/`z_clamped=True` y agrupar por punto
   y repetición; si la herramienta todavía no lo hace, hacerlo en un paso
   previo documentado.
4. `calibrate_anchor_bias.py` sobre rangos + verdad: sesgos por ancla,
   observaciones por ancla, condición del sistema y aviso de subdeterminado.
5. Revisar a mano los sesgos. Si el sistema está subdeterminado o el GDOP es
   alto, **no** aplicar nada: repetir captura o cambiar geometría.
6. Solo entonces, y como cambio separado, editar `ANCHOR_BIAS_M` en el sketch
   y volver a medir con la misma campaña.
