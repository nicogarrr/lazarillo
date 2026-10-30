# Lazarillo -> Home Assistant por MQTT (SIMULADO)

Capa de integración Home Assistant/MQTT de Lazarillo: esquema de tópicos,
auto-discovery, plan de zonas y pruebas contra un **broker simulado en
proceso**. Sin red, sin broker real, sin hardware, a 0 EUR.

**Estado de evidencia de este módulo:** todo `[simulado]` salvo lo marcado
`[leído]`. Nada de aquí se ha probado contra un Home Assistant en marcha ni
contra un broker real `[no comprobado]`; ese paso necesita el broker y el
hardware que aún no están.

## Piezas

| Fichero | Qué es |
|---|---|
| `lazarillo_topics.py` | Tópicos: builders, parseo y comodines MQTT (`+`, `#`). Sin conexiones |
| `zones_plan.py` | Plan de zonas: validación y `zone_at(x, y, z)`. Compatible con `tools/scan-room/zones.py` |
| `sim_broker.py` | Broker MQTT simulado en proceso: comodines, retained, entrega síncrona |
| `ha_discovery.py` | Mensajes de auto-discovery de HA (payloads JSON) |
| `bridge.py` | Puente UWB -> zonas -> HA. Acepta cualquier cliente con `publish`/`subscribe` |
| `examples/zones_*.json` | Los tres usos: hogar domótico, ancianos, pista. Todos SINTÉTICOS `[supuesto]` |
| `../tests/mqtt/` | Banco de pruebas: `bash run_mqtt_tests.sh` (solo stdlib) |

## Tópicos

### Existentes: los publica el firmware del tag `[leído de firmware/tag/uwb_tag/uwb_tag.ino]`

| Tópico | Contenido | Frecuencia |
|---|---|---|
| `uwb/tag/<id>/status` | JSON: `position{x,y,z}`, `sigma_m[3]`, `fix_valid`, `fix_age_ms`, `z_clamped`, `seq`, `boot_id`, `utc_s` (null sin NTP), mapas por ancla (`anchor_distances/nlos/rssi/fp`), `units:"m"` | un mensaje por ciclo de ranging |
| `uwb/tag/<id>/diag` | crudo por ancla; solo compilando con `UWB_DIAG_RAW` | igual |

### Nuevos: los publica el puente `[diseño; simulado]`

| Tópico | Payload | Retain | Cuándo |
|---|---|---|---|
| `lazarillo/bridge/availability` | `online` / `offline` | sí | al arrancar/parar; con broker real será también el LWT |
| `lazarillo/tag/<id>/state` | `{"x","y","z","zone","fix_valid","seq"}` | no | como mucho a `state_hz` (1 Hz por defecto); inmediato si cambia la zona |
| `lazarillo/tag/<id>/zone` | id de zona o `UNKNOWN` | sí | solo al cambiar |
| `lazarillo/zone/<z>/occupied` | `ON` / `OFF` | sí | al cambiar |
| `lazarillo/zone/<z>/occupancy` | `{"count": n, "tags": [...]}` | sí | al cambiar |
| `homeassistant/<comp>/<nodo>/<obj>/config` | discovery JSON | sí | zonas al arrancar; cada tag al aparecer |

Sin fix válido o posición null el puente publica `zone=UNKNOWN` y
`x/y/z=null`: **nunca inventa un 0,0** (regla del propio firmware). Mensajes
que no son JSON objeto se ignoran por completo.

El estrangulado a 1 Hz aplica la lección medida por RuView `[leído de
Indoor-UWB/modules/csi/docs/integrations/home-assistant.md]`: publicar presencia por
frame CSI daba 37,9 msg/s con un solo nodo.

### Lo que NO se anuncia (a propósito)

Ni caída (`fall`), ni vitales, ni pose: no las publica este puente, y anunciar
entidades sin fuente solo crea entidades clavadas en `unknown` (sección "Not
announced" de la doc de RuView `[leído]`). Cuando el módulo de caídas (otro
agente) exista, añadirá su propia entidad con su propio tópico. El plan de
zonas ya lleva `inhibits_fall` para ese módulo: tumbarse en cama/sofá da la
misma firma que una caída lenta `[medido en emulador, ver
../docs/RESUMEN_VALIDACION.md]`.

## Auto-discovery de Home Assistant

Forma de los payloads `[leído: doc MQTT discovery de HA]` con nombres largos
de claves; corroborada en conjunto por la doc de integración de RuView
`[leído]`. Probada estructuralmente en tests `[simulado]`, no contra un HA
real `[no comprobado]`.

- **Un dispositivo por tag** (`lazarillo_tag_<id>`): sensores `x/y/z` en m
  (`distance`, `measurement`) sobre `.../state` con `value_template`, y sensor
  `zone` de texto plano.
- **Un dispositivo por zona** (`lazarillo_zone_<id>`): `binary_sensor`
  `occupied` (`occupancy`, ON/OFF) y sensor `tag_count` con la lista de tags
  como atributo JSON.
- Todas las entidades llevan `availability_topic =
  lazarillo/bridge/availability`: si el puente muere, HA las marca no
  disponibles en vez de mostrar el último valor congelado.
- Los mensajes de discovery van retained: un HA que arranca después los
  recibe igual (probado en `test_bridge.py` con suscriptor tardío).

## Plan de zonas

Formato compatible con el plan compartido de `tools/scan-room/zones.py`
(version 1, metros, polígonos simples validados contra auto-intersección y
vértices duplicados; los fixtures de scan-room validan aquí sin cambios, lo
fija `test_zones_plan.py`). Ampliaciones opcionales:

| Campo | Sentido |
|---|---|
| `name` | nombre legible para HA |
| `kind` | `room` / `furniture` / `track` / `other` (informativo) |
| `priority` | desempata zonas anidadas (cama dentro de dormitorio); empate a la máxima -> `UNKNOWN` |
| `z_min`/`z_max` | franja vertical; solo filtra si el mensaje trae z finita. EXPERIMENTAL `[supuesto]`: la z del TFG no era fiable |
| `inhibits_fall` | la regla lenta de caídas no debe saltar aquí (lo consume el módulo de caídas, no este puente) |

Reglas de localización: borde excluido (un dintel compartido no es de nadie),
varias candidatas sin prioridad -> `UNKNOWN`, coordenadas no finitas -> sin
zona. Polígonos los define el usuario; no hay inferencia automática de zonas.

## Los tres usos (`examples/`)

Todos los polígonos son SINTÉTICOS `[supuesto]`, ninguno es una vivienda o
pista real:

1. **Hogar domótico** (`zones_hogar_ha.json`): salón/cocina/pasillo/dormitorio,
   automatizaciones HA genéricas.
2. **Ancianos** (`zones_ancianos.json`): añade `cama` y `sofa` anidados con
   `priority` + `inhibits_fall` + franja z (tumbado != de pie junto a la cama).
3. **Pista** (`zones_pista.json`): fútbol sala 40x20 m `[supuesto: medida
   reglamentaria típica, NO verificada]`, banquillo y grada; un equipo con
   tags, `pista` = en juego.

## Probar

```bash
bash Indoor-UWB/tests/mqtt/run_mqtt_tests.sh   # 5 ficheros, solo stdlib
```

## Enchufar un broker real (pendiente, fuera de este PR)

`bridge.Bridge` solo necesita un objeto con `publish(topic, payload,
retain=False)` y `subscribe(filtro, callback)`: un adaptador paho de ~20
líneas (suscripción a `uwb/tag/+/status`, LWT en
`lazarillo/bridge/availability`, TLS si el broker no es localhost) lo conecta
a Mosquitto de verdad. No se incluye aquí: publicar en un broker real está
fuera del alcance acordado de esta tarea.
