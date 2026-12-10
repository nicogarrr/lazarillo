# eldercare: reglas de estancia e inmovilidad (escenario "ancianos")

Capa lenta de contexto para el caso de una persona mayor que vive sola:
en qué estancia está, cuánto lleva en ella y cuánto lleva quieta, con
avisos de dos niveles (VIGILANCIA / AVISO) por estancia y franja día/noche.

**SIMULADO / DISEÑO. Sin hardware, sin validación clínica. No detecta
caídas y no es monitorización médica.** Complementa (nunca sustituye) la
alarma rápida IMU/UWB-z de `docs/ARQUITECTURA_FUSION.md`.

## Uso

```python
from rules import ElderMonitor

plan = {'version': 1, 'units': 'm', 'zones': [
    {'id': 'salon', 'polygon': [[0,0],[5,0],[5,4],[0,4]]},
    {'id': 'aseo',  'polygon': [[6,0],[9,0],[9,3],[6,3]]},
]}
m = ElderMonitor(plan, utc_offset_min=60)   # plano v1 (mqtt/zones_core)
estado = m.step(t_orden, x, y, fix_valid=True, age_ms=40,
                csi_room_empty=None, tag_worn=None,
                wall_t=epoch_segundos)  # epoch solo para dia/noche; t_orden
                                        # es monotono/received_s en vivo
# estado: OK | VIGILANCIA | AVISO | NO_DATOS | TAG_NO_PUESTO
# eventos: m.events (vigilancia / aviso / resuelto / no_datos / datos_ok)
```

- **Dos relojes**: `t` ordena muestras (monotono en vivo / `received_s` en
  replay); `wall_t` es epoch de pared y es el UNICO que decide dia/noche. Si
  se omite `wall_t` se usa `t` (modo legacy de tests). El servicio vivo pasa
  siempre `wall_t`; usar el monotono como epoch fue el bug H7.
- **Entrada**: muestras de posición como las publica el tag
  (`uwb/tag/<ID>/status`: x, y, fix_valid, fix_age_ms), más dos opcionales:
  `csi_room_empty` (hint CSI de estancia vacía) y `tag_worn` (contrato IMU
  simulado). Solo posición 2D: la z no es fiable hoy.
- **Salida**: estado + `ha_mqtt_preview` (vista previa del topic; este
  módulo **nunca publica MQTT**). La entrega real encaja con el blueprint
  HA `Indoor-UWB/modules/csi/examples/ha-blueprints/04-alert-elderly-inactivity-anomaly.yaml`
  (un `binary_sensor` alimentado por este estado); cablearlo es otro carril.

## Modo noche (Kit Casa)

`night.py` añade reglas puras de **bienestar nocturno** sobre sensores de cama
y puertas, sin duplicar la inmovilidad de `rules.py`: consume sus eventos
(`vigilancia` / `aviso`) y los clasifica por zona. Reglas propias:
`cama_sin_retorno` (20 min), `no_vuelve_cama` (45 min o amanecer),
`bano_prolongado` (20 min) y reenvío de `caida_candidata` externa. El radar 60
GHz no está en el modo noche por defecto. Detalle y límites:
[`docs/KIT-CASA.md`](../../docs/KIT-CASA.md).

```python
from night import NightMonitor

n = NightMonitor(utc_offset_min=60)      # ventana 22:00-08:00
estado = n.step(t_orden, wall_t=epoch, bed_occupied=True,
                in_bathroom=False, zone='dormitorio')
resumen = n.night_summary()              # simulated + confidence (datos)
```

Tests: `python3 tests/host/eldercare/test_eldercare_night.py` (23 casos
sintéticos). No detecta caídas ni es monitorización médica.

## Plan de zonas (fuente unica)

`ElderMonitor` valida y localiza con `mqtt/zones_core.py`, la misma fuente que
`mqtt/zones_plan.py` (producto/HA/instalador) y `tools/scan-room/zones.py`.
Semantica: borde excluido; solape sin prioridad -> UNKNOWN; `priority` maxima
desempata zonas anidadas; `z_min`/`z_max` solo filtrarian con z finita, pero
estas reglas son 2D y NUNCA usan z. Por eso un fix con `z_clamped=true` sigue
aportando x/y validos a estancia/inmovilidad.

## Reglas duras (de lo medido en el repo)

1. El hint CSI **prioriza, nunca suprime**: en datos reales la confirmación
   CSI acierta ~78 % estancia vacía / ~70 % persona (lote 43). Con
   `csi_room_empty=True` el aviso sale igual, con prioridad
   `POR_VERIFICAR`; con `False`, `CONFIRMADA_PRESENCIA`.
2. **Sin datos no hay aviso de persona**: un hueco pausa la quietud (no la
   reinicia) y si supera `no_data_s` se emite `no_datos` (aviso de
   dispositivo/datos), distinto de VIGILANCIA/AVISO.
3. **UNKNOWN con fix válido cuenta**: quieta en un marco de puerta (borde =
   UNKNOWN en el plano) se evalúa con el perfil `UNKNOWN` (centinela común
   de `mqtt/lazarillo_topics.py`, antes `_unknown`), 20/45 min por defecto;
   no se ignora y nunca significa "persona ausente". La geometría es la de
   `mqtt/zones_plan.py` en modo `unique` (sin prioridades).
4. Un tag = una persona. Multi-persona con un tag no se distingue.

## Umbrales por defecto [supuesto, calibrar por vivienda]

| Estancia | Día (vig/alerta) | Noche 22:00-08:00 (vig/alerta) |
|---|---|---|
| aseo/baño | 15 / 25 min | 15 / 25 min |
| pasillo/entrada | 10 / 15 min | 10 / 15 min |
| dormitorio | 2 h / 3 h | sin aviso (dormir) |
| salón (y defecto) | 90 min / 3 h | 45 / 90 min |
| cocina | 60 min / 2 h | 30 / 60 min |
| `UNKNOWN` | 20 / 45 min | 20 / 45 min |

La ventana VIGILANCIA→AVISO es la confirmación anti falsos positivos.
`cooldown_watch_s` (por defecto 0 = desactivado) suprime solo la re-entrada
en VIGILANCIA tras resolverse una; **el AVISO nunca se enfría**.

## Antifalsos positivos y casos límite

- Histeresis de zona (`zone_confirm_s`): una muestra aislada en otra
  estancia no cambia la zona confirmada.
- Quietud = segundos **con evidencia** (fix válido y sin movimiento >
  `radius_m`); huecos y fixes inválidos no suman ni reinician.
- Reloj no creciente o no finito: muestra rechazada (`m.rejected`), el
  flujo no se rompe. NaN: muestra inválida.
- `tag_worn=False` (contrato IMU **experimental, desactivado por
  defecto**): con el valor por defecto NO suprime nada — el baseline UWB
  sigue avisando y solo se anota `TAG_NO_PUESTO_SOSPECHA` en la salida. La
  supresión (estado `TAG_NO_PUESTO`, resuelve avisos de persona) es opt-in
  con `tag_worn_suppresses=True` y está etiquetada como experimental.
- Ventana de noche configurable (`night_windows`, minutos locales;
  `utc_offset_min` fijo, sin DST — simplificación documentada).

## Tests

```
python3 Indoor-UWB/tests/host/eldercare/test_eldercare_rules.py
```

24 casos fail-closed + un "día tipo" determinista de 48 h (rutina normal =
0 avisos; 40 min quieto en el aseo = 1 VIGILANCIA + 1 AVISO resueltos) en
`Indoor-UWB/tests/results/eldercare_dia_tipo.txt`. Diseño y límites:
`Indoor-UWB/docs/ELDERCARE_REGLAS.md`.
