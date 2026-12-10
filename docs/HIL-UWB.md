# HIL UWB/CSI: arnes, formatos y matriz de pruebas

Estado: 2026-12-09. Este documento describe el arnes `Indoor-UWB/hil/` y la
matriz HIL que hay que ejecutar cuando existan placas. **No se ha ejecutado
hardware**: no hay captura real, verdad de terreno medida, ni resultados HIL.
Los tests del arnes usan datos sinteticos y no acreditan precision.

## 1. Que valida y que no

El arnes lee ficheros ya capturados y comprueba integridad y coherencia:

| Comprobacion | Que mira | Resultado |
|---|---|---|
| IDs | tag/ancla declarados; nodo CSI; topic `uwb/tag/<id>/status` | FAIL si hay IDs desconocidos |
| Timestamps | parseables, monotonos, unidad declarada (`_ms`, `us`) | FAIL si retroceden o faltan |
| Unidades | columnas `_m`/`_ms`, `units:"m"` en MQTT, `local_timestamp` en us | FAIL si se declara otra unidad |
| Anclas declaradas | anclas del JSON de levantamiento; distancias por ancla | FAIL si falta una declarada o aparece una desconocida |
| Frescura | `fix_age_ms`, cadencia, antiguedad con `--now-s` | FAIL si supera el umbral |
| Huecos | intervalos por tag, por tag-ancla, `seq`, `received_s`, CSI | FAIL por encima del umbral |
| Verdad independiente | `--truth` externa, error 2D/3D y residuo de distancias | FAIL si p95 supera tolerancia |

No valida:

- Que la placa, la antena o el firmware funcionen. Para eso hace falta HIL real.
- La verdad de terreno: que la cinta o el levantamiento esten bien medidos es
  responsabilidad del operador. El arnes exige que la fuente sea externa
  (`tape`, `survey`, `mocap`, `external_vision`, `other_external`) y rechaza
  `solver`, `uwb`, `self`, `fusion` o `kalman`.
- El binario CSI ADR-018 por UDP. Solo valida el CSV exportado que usa el banco
  de medicion (`type,local_timestamp,data`); no parsea la trama binaria.
- Deteccion de personas, caidas, precision clinica ni cobertura global.

Un PASS significa que la captura cumple formato y umbrales configurados. No es
una certificacion ni una promesa de producto.

## 2. Ficheros y uso

```
Indoor-UWB/hil/hil_validate.py       arnes (stdlib, Python 3.8+)
Indoor-UWB/hil/test_hil_validate.py  tests con datos sinteticos (33 casos)
```

Tests:

```bash
python Indoor-UWB/hil/test_hil_validate.py
```

Validacion de una captura UWB:

```bash
python Indoor-UWB/hil/hil_validate.py \
  --anchors captura/anchors.json \
  --ranges captura/uwb_ranging.csv \
  --positions captura/uwb_positions.csv \
  --mqtt captura/status.jsonl \
  --truth captura/truth.jsonl \
  --require-truth --json-out captura/hil-report.json
```

Validacion CSI:

```bash
python Indoor-UWB/hil/hil_validate.py \
  --csi captura/csi_export.csv --csi-node n1 --json-out captura/csi-report.json
```

Codigos de salida: `0` PASS, `1` hallazgo de validacion, `2` uso/IO/entrada
ausente. `--strict` convierte avisos en fallos. Umbrales principales:
`--max-gap-ms 2000`, `--max-fix-age-ms 500`, `--truth-tolerance-m 0.30`,
`--range-tolerance-m 0.50`, `--truth-bracket-s 2.0`, `--min-anchors-fix 3`,
`--max-seq-gaps 0`. Los valores son de partida y deben justificarse por
escenario; no son una recomendacion clinica.

Las capturas reales no se commitean: pueden contener datos personales y pesan
mucho. Guárdalas fuera de `Indoor-UWB/hil/` o en `Indoor-UWB/hil/captures/`
(ignorada por git).

## 3. Formatos

### 3.1 Declaracion de anclas (`--anchors`)

Acepta el formato del producto (`anchors_m`) o una lista:

```json
{
  "units": "m",
  "frame_id": "salon-2026-12",
  "anchors_m": {
    "1": [0.0, 0.0, 2.1],
    "2": [4.0, 0.0, 2.1],
    "3": [0.0, 4.0, 2.1]
  },
  "tags": [1]
}
```

```json
{
  "anchors": [
    {"id": "1", "xyz_m": [0.0, 0.0, 2.1], "source": "tape"},
    {"id": "2", "xyz_m": [4.0, 0.0, 2.1], "source": "tape"}
  ]
}
```

Las coordenadas son metros en un marco declarado. Sin posiciones no se puede
comprobar el residuo de distancias; el arnes lo indica. `units` distinto de `m`
se rechaza.

### 3.2 Ranging CSV (`--ranges`)

Formato del firmware/collector:

```csv
Tag_ID,Timestamp_ms,Anchor_ID,Raw_Distance_m,Filtered_Distance_m,Signal_Power_dBm,Anchor_Status
1,91821,2,5.6113,5.6186,-82.42,1
```

`Timestamp_ms` es uptime en ms, no reloj de pared. Las columnas deben llevar
unidad explicita; `_cm`, `_mm`, `_us` o `_ns` se rechazan. Distancias en
`[0, --max-range-m]`; `Anchor_Status != 1` se cuenta como aviso. Se valida por
tag y por tag-ancla: monotonia, huecos y todas las anclas declaradas.

### 3.3 Positions CSV (`--positions`)

```csv
timestamp,tag_id,x,y,anchor_1_dist,anchor_2_dist,anchor_3_dist
2026-12-09T12:00:00.000+00:00,1,1.02,2.01,2.25,4.47,2.24
```

Las columnas `anchor_<id>_dist` no llevan sufijo de unidad. Para no asumir en
silencio, hay que pasar `--assume-units m` (o usar columnas `*_m`); sin eso el
arnes falla. `0` se interpreta como "sin medida" y se cuenta. Con `--truth` se
compara la posicion 2D y el residuo de cada distancia contra la geometria
ancla-verdad. Un timestamp sin zona se interpreta con `--naive-timezone`
(`utc` por defecto) y se avisa.

### 3.4 Captura MQTT (`--mqtt`)

JSONL con el sobre del colector y el payload real de `uwb/tag/<id>/status`:

```json
{"received_s": 1765000000.1, "topic": "uwb/tag/1/status", "payload": {"tag_id": 1, "timestamp_ms": 91821, "seq": 7, "boot_id": 1, "utc_s": 1765000000, "utc_ms": 100, "units": "m", "fix_valid": true, "fix_age_ms": 120, "z_clamped": false, "position": {"x": 1.02, "y": 2.01, "z": 2.2}, "anchor_distances": {"1": 2.25, "2": 4.47, "3": 2.24}, "anchor_rssi": {"1": -82.4}, "anchor_fp": {"1": -88.1}}}
```

Se exige `units:"m"` (el firmware publica metros en MQTT), `fix_valid`
booleano, `position` finita, `fix_age_ms` no nulo cuando hay fix, `seq`
creciente sin huecos y `anchor_distances` con anclas declaradas. Los topicos
distintos de `uwb/tag/<id>/status` se ignoran con aviso. Para comparar con la
verdad se usa `utc_s`/`utc_ms`; si no hay reloj de pared (`utc_s` nulo y
`received_s` no epoch), no se alinea y se avisa.

### 3.5 CSI CSV (`--csi`)

Export del banco de medicion (no la trama ADR-018):

```csv
type,local_timestamp,data,node_id,seq
CSI_DATA,1765000000000000,"[1,-2,3,-4]",n1,1
```

`local_timestamp` en microsegundos; `data` es un array JSON de I/Q con un
numero par de enteros. Se valida: nodo declarado (`--csi-node`), monotonia,
huecos, `seq`, numero de subportadoras constante por nodo, rango int16 y, con
`--now-s`, antiguedad del ultimo frame. No se valida contenido semantico ni
presencia.

### 3.6 Verdad (`--truth`)

JSONL, una muestra por linea:

```json
{"t": "2026-12-09T12:00:00.000+00:00", "xyz_m": [1.0, 2.0, 0.0], "source": "tape", "tolerance_m": 0.02, "condition": "los"}
```

`t` debe tener zona horaria. `tolerance_m` es obligatoria; si es mayor que
`--truth-tolerance-m`, el arnes falla porque no puede certificar un umbral mas
fino que la propia verdad. La alineacion interpola entre muestras si el hueco
es menor que `--truth-bracket-s`; si no, la muestra queda sin alinear y se
cuenta.

## 4. Matriz de pruebas para hardware real

Nada de esta tabla se ha ejecutado. Los criterios son el punto de partida para
un HIL reproducible; quedan pendientes de revisar con las placas y el entorno.

Hardware minimo por fila: 1 tag DW3000 + 3 anclas (5 para 3D), alimentacion,
Wi-Fi/AP, broker MQTT, host de captura, cinta metalica o laser, tripode y
soporte para marcar puntos. Para CSI: 2 nodos ESP32 CSI como minimo y el
colector UDP.

| ID | Escenario | Procedimiento | Criterio de PASS | Evidencia |
|---|---|---|---|---|
| HIL-UWB-01 | 3 anclas LOS, tag estatico | Levanta anclas con cinta (tol. <=2 cm); tag en 5 puntos medidos, 60 s por punto | IDs/anclas declaradas OK; sin huecos >2 s; p95 2D <=0.30 m; residuo distancias p95 <=0.50 m | CSV ranges/positions + truth + report.json |
| HIL-UWB-02 | Unidades | Repite HIL-01 y captura una version deliberada en cm (`*_cm`) | El arnes rechaza la version cm; la version m pasa | Dos reportes |
| HIL-UWB-03 | 5 anclas con z | Anclas a dos alturas; puntos con z medido | Sin anclas desconocidas/faltantes; p95 3D <=0.40 m (supuesto) | truth con z |
| HIL-UWB-04 | NLOS cuerpo/mueble | Persona entre tag y ancla en 3 puntos | Sin fallo de formato; error queda registrado; no se declara PASS de precision si p95 >0.30 m | report + condicion `nlos` |
| HIL-UWB-05 | Ancla caida | Apaga un ancla a mitad de captura | El arnes marca hueco/ancla declarada sin respuesta; no lo oculta | CSV + report |
| HIL-UWB-06 | Reinicio de tag | Reinicia el tag; deja que cambie `boot_id` y `seq` | Acepta reinicio sin tratar el reset como hueco; `timestamp_ms` no retrocede dentro del mismo boot | JSONL + report |
| HIL-UWB-07 | Multi-tag | 2 tags en la misma sala | IDs/tags declarados OK; huecos medidos por tag; sin mezclar posiciones | JSONL |
| HIL-UWB-08 | Broker/Wi-Fi | Corta el broker 10 s y recupera | Huecos de `received_s` >5 s se detectan; no se inventan muestras | JSONL + log |
| HIL-UWB-09 | Reloj | Sincroniza UTC (`utc_s`) y repite HIL-01 | Verdad alineada; sin `utc_s` nulo con fix valido | report |
| HIL-CSI-01 | Captura CSI | 2 nodos, 5 min quieto/andando, export CSV | Nodos declarados; subportadoras constantes; sin huecos >2 s; seq sin saltos | CSV + report |
| HIL-CSI-02 | Frescura CSI | Para el emisor 10 s | `--now-s` marca captura vieja; no se interpreta como presencia | CSV + report |

Antes de ejecutar cualquier fila: fija firmware y `firmware_sha`, version de
filtro, IDs, disposicion de anclas, hora/zona y version del arnes. Registra
tambien temperatura, material y si la carcasa esta puesta: cambian el rango.

## 5. Que falta (bloqueos reales)

- **Placas**: no hay tag/anclas DW3000 conectadas en este entorno. Los CSV de
  `Indoor-UWB/uwb_data/` son historicos y no sustituyen una captura HIL nueva.
- **Firmware**: no se ha flasheado nada en esta sesion; no hay `firmware_sha`
  de la sesion HIL.
- **Captura**: no hay broker MQTT real ni colector corriendo; el arnes se ha
  probado solo con JSONL/CSV sinteticos.
- **Verdad**: no hay cinta/laser/mocap ni puntos levantados. La matriz exige
  una fuente externa y una tolerancia declarada.
- **CSI**: no hay nodos ESP32 ni export CSV real; el formato validado es el del
  banco de medicion, no la trama ADR-018.
- **Calibracion**: antenna delay, sesgo por ancla y orientacion no estan
  medidos para una unidad concreta.
- **Etica/privacidad**: una captura real puede identificar a personas; define
  consentimiento, retencion y acceso antes de grabar.

Hasta cerrar esos bloqueos, cualquier frase del tipo "HIL superado", "precision
medida" o "listo para produccion" es falsa. Los unicos resultados disponibles
hoy son los tests sinteticos del arnes.
