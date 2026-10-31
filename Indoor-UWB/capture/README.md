# Captura con verdad de terreno (brecha 4, sin hardware)

Protocolo y herramientas para medir el sistema UWB contra una verdad externa
cuando Nico tenga las placas ESP32. **Nada de este directorio ejecuta hardware
ni certifica precision.** Cada cifra producida se etiqueta MEDIDO (declarado),
SIMULADO, SUPUESTO o NO PROBADO.

Relacion con lo existente: `Indoor-UWB/scripts/capture_session.py` verifica una
captura estatica individual en CSV con pose de cinta declarada. Este paquete
cubre el nivel siguiente: sesiones con **linea temporal de verdad** (estatica y
en movimiento), anotacion de esa verdad, evaluacion de error contra ella y la
plantilla de la campaña completa de `docs/PRODUCTO_ESTADO.md` (brecha 4).

## Formato de sesion (`lazarillo-capture/1`)

Una sesion es un directorio con tres ficheros:

| fichero | contenido |
|---|---|
| `session.json` | marco (unidades m), anclas levantadas `xyz_m` + fuente + tolerancia, tags, escenario (`static`/`waypoints`/`free`), condicion (`los`/`nlos`/`mixed`/`unknown`), `samples_origin` (`hardware`/`simulator`/`replay`/`unknown`), hardware (placa, revision de chip, firmware_sha) y declaracion del operador. |
| `samples.jsonl` | una muestra por linea: `t` (ISO 8601 con zona), `tag_id`, `seq`, `boot_id`, `xyz_m` si hay fix, `anchors` con `dist_m`/`raw_m`/`rssi_dbm`/`fp_dbm`/`nlos` por ancla, `t_device_ms` opcional. |
| `truth.jsonl` | verdad muestreada: `t`, `xyz_m`, `source` (`tape`/`survey`/`mocap`/`external_vision`/`other_external`), `tolerance_m`, `condition` y `event` opcionales. |

Reglas duras (las impone el validador, no la confianza):

- La verdad **nunca** sale del propio sistema: `source` = `solver`/`uwb`/`self`
  /`fusion` se rechaza. Comparar el solver consigo mismo no mide nada.
- Tolerancia obligatoria en cada punto de verdad y en cada ancla.
- Timestamps con zona horaria; monotonia exigida en samples y truth.
- Anclas y tags referenciados deben estar declarados en `session.json`.

## Herramientas (stdlib, Python 3.8+, €0)

```
python3 Indoor-UWB/capture/session.py init SESION_DIR        # plantilla con TODOs
python3 Indoor-UWB/capture/session.py validate SESION_DIR    # FORMATO + EVIDENCIA
python3 Indoor-UWB/capture/annotate.py waypoints PLAN.json -o truth.jsonl
python3 Indoor-UWB/capture/annotate.py events MARCADORES.jsonl -o truth.jsonl
python3 Indoor-UWB/capture/evaluate.py SESION_DIR --md eval.md --json eval.json
python3 Indoor-UWB/capture/campaign.py init CAMPANA_DIR      # 9 sesiones plantilla
```

`validate` da dos veredictos separados (rc 0/1/2, igual que
`capture_session.py`): FORMATO (esquema, finitos, monotonia) y EVIDENCIA (lo
sostenible sobre el origen fisico; la herramienta no prueba hardware, solo que
la declaracion existe y la verdad es externa). Las plantillas `init` llevan
TODO y son rechazadas hasta rellenarlas: una plantilla nunca pasa por medicion.

`evaluate.py` interpola la verdad al timestamp de cada muestra (huecos de
verdad > `--max-bracket-s`, 10 s por defecto, excluyen la muestra y se
cuentan), y reporta bias/MAE/RMSE/std por eje, p50/p68/p95 del error 2D y 3D,
disponibilidad (fix/muestras) y desglose por condicion LOS/NLOS. Sin muestras
alineables no hay metricas: nunca se inventa un numero.

`campaign.py` genera las 9 sesiones de la brecha 4: estatica LOS, NLOS cuerpo
y mobiliario, waypoints con cinta, movimiento con referencia externa
independiente, ancla tapada rotando todas, reloj/boot, inyeccion de fallos y
sala/persona **held-out** (s09 no se usa para ajustar nada).

## Ejemplo

`examples/demo_sim/` es una sesion sintetica (SIMULADO) con offset conocido:
`evaluate.py` debe medir exactamente ese offset. Sirve de prueba de humo y de
modelo de ficheros; no es una medicion.

## Tests

```
python3 Indoor-UWB/capture/test_capture.py
```

unittest stdlib: validador (valida, TODO rechazado, verdad del solver
rechazada, no finitos, monotonia, ancla no declarada), annotate (waypoints,
eventos, fuente prohibida), evaluate (offset conocido, alineacion en
movimiento, exclusion por hueco, desglose LOS/NLOS, etiquetas) y campaign
(esqueleto completo, plantillas rechazadas por validate).

## Limites declarados

- La procedencia real de la verdad (que la cinta se midio bien, que el mocap
  estaba calibrado) es responsabilidad del operador; el formato la exige
  declarada, no la puede probar.
- Tolerancias y tasas del plan son SUPUESTAS y revisables.
- Ningun resultado aqui es evidencia de fidelidad global, sensibilidad clinica
  ni deteccion de caidas. CSI nunca entra en estas metricas.
