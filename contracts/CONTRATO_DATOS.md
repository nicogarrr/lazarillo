# Contrato unico de datos UWB + CSI (v1)

Un solo lugar donde esta definido QUE mensajes cruzan la frontera entre los
modulos del sistema fusionado y QUE significa cada campo. Los modulos
integrados (firmware UWB, adaptador CSI, capa de fusion) se escriben contra
estos schemas; las pruebas de `contracts/tests/` comprueban que los bytes
reales los cumplen.

Etiquetas de evidencia (regla del repo): [verificado firmware] = leido del
codigo del sketch y confirmado con bytes reales emitidos por el harness host;
[verificado wire] = formato binario del nodo CSI leido de su cabecera;
[contrato nuevo] = mensaje definido por este documento, sin productor real
todavia; [pendiente] = falta una decision o una medida.

## Mensajes

| Mensaje | Schema | Topic / via | Productor | Consumidor |
|---|---|---|---|---|
| `uwb.tag.status` v1 | `schemas/uwb-tag-status.schema.json` | MQTT `uwb/tag/<tag_id>/status` | tag UWB (ESP32+DW3000) | colector, fusion, HA |
| `uwb.tag.ws` v1 | `schemas/uwb-tag-ws.schema.json` | HTTP `/data` y WS `/ws` del tag | tag UWB | web UI |
| `csi.observation` v1 | `schemas/csi-observation.schema.json` | JSON canonico host (adaptador desde el paquete edge por UDP) [contrato nuevo] | adaptador CSI en host | fusion |
| `fusion.fall_alert` v1 | `schemas/fusion-fall-alert.schema.json` | salida de la fusion [contrato nuevo] | capa de fusion | notificaciones, HA |

`uwb.tag.status` y `uwb.tag.ws` son [verificado firmware]
(`Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino`, TaskComms y getDataJson;
bytes reales en `contracts/tests/emit_uwb_messages.cpp`). No llevan campo
`schema` autodescriptivo: el tipo lo da el topic/endpoint. Los dos mensajes
nuevos SI lo llevan.

## Reglas semanticas que el schema no puede expresar solo

Las comprueba `tests/validate_contract.py`:

1. **Unidades.** MQTT: TODO en metros (`units == "m"`). `/ws` y `/data`:
   `position` en m pero `anchors[].dist` en **cm** (legado de la web UI,
   declarado en `units`). Un consumidor que mezcle las dos vias sin leer
   `units` introduce un error x100 en la fusion. [verificado firmware]
2. **`fix_valid` es por ciclo.** `false` significa "este ciclo no hubo fix
   nuevo"; `position` y `sigma_m` son retenidos. Un consumidor debe mirar
   `fix_valid` y `fix_age_ms` antes de usar la posicion; `fix_age_ms == null`
   = nunca hubo fix en este boot. [verificado firmware]
3. **`z_clamped == true`** => una z fuera de rango fue rechazada este ciclo y
   se retuvo la anterior: no fiarse de `position.z` este ciclo.
   [verificado firmware]
4. **Relojes.** `timestamp_ms` es uptime del tag, NO hora de pared.
   `utc_s == null` = SNTP aun no sincronizo; `utc_ms` solo existe con
   `utc_s` entero. `boot_id` cambia en cada reinicio: `seq` solo es
   monotono dentro de un mismo `boot_id`. [verificado firmware]
5. **Los 4 mapas por ancla** (`anchor_distances`, `anchor_nlos`,
   `anchor_rssi`, `anchor_fp`) llevan las MISMAS claves: solo las anclas que
   respondieron ese ciclo (puede venir recortado por la ranura TDMA).
   [verificado firmware]
6. **`evidence_path` es obligatorio** en `csi.observation`: la via de fase
   esta medida como rota en capturas ESP32 reales (fase incoherente paquete
   a paquete, `Indoor-UWB/modules/csi/README.md`). Un mensaje que no declara su via de
   evidencia no entra en la fusion. [contrato nuevo, motivo medido]
7. **El cable CSI no trae boot_id ni tiempo de captura validado.** La
   trama UDP ADR-018 (magic `0xC5110001`) lleva `node_id`, `seq`, rssi y el
   payload I/Q; el paquete de vitales (`0xC5110002`) lleva ademas un
   `timestamp_ms` que es uptime del nodo. El instante de recepcion lo asigna
   el agregador host. Por eso `ts_ms` y `seq` son OPCIONALES en
   `csi.observation`, y un reinicio del nodo reinicia `seq` sin senal: los
   consumidores tratan las observaciones CSI como evidencia ordenada por
   llegada, nunca como eventos fechados. [verificado wire ADR-018]
8. **El CSI nunca suprime alarmas.** `fusion.fall_alert.priority` solo admite
   `confirmada` / `por_verificar` (regla de decision de
   `Indoor-UWB/docs/ARQUITECTURA_FUSION.md`: en real la confirmacion CSI es
   priorizadora, vacia 66-78% / persona 66-84% [medido real lotes 37/43]).
   Un valor tipo "descartada" es invalido por contrato.

## Mapeo entre modulos

### uwb.tag.status -> RangeConstraint (crate `Indoor-UWB/modules/csi/fusion/range-constraint`)

La frontera real de la fusion (`.../range-constraint/src/lazarillo.rs`,
mergeado en #151) clavea cada observacion por `FrameKey{tag_id, boot_id,
frame_id}`: identidad, boot y MARCO metrico replanteado. Exige ademas valores
finitos, frescura (`max_age_ns`) y >= 4 rangos por refinamiento, y la
ausencia de CSI nunca inhibe la salida de alarma. El IMU NO se acepta en la
frontera hasta que exista un contrato propio probado de forma independiente
(components.json: `OPTIONAL_DESIGN_ONLY_NO_DRIVER_NO_LIVE_FUSION`).

| Campo RangeConstraint / FrameKey | Origen en uwb.tag.status | Estado |
|---|---|---|
| `tag_id` | `tag_id` | [verificado firmware] |
| `boot_id` | `boot_id` | [verificado firmware] |
| `frame_id` | registro de anclas/marco, FUERA del mensaje | [pendiente: registro de anclas del piloto] |
| `anchor_id` | clave de `anchor_distances` | [verificado firmware] |
| `measured_range_m` | `anchor_distances[aid]` (m) | [verificado firmware] |
| `anchor_pos` | replanteo de anclas, FUERA del mensaje | [pendiente: registro de anclas del piloto] |
| `uncertainty_m` | no viaja: calibracion del adaptador | [pendiente: calibrar con CSV reales] |
| `signal_quality` | derivada de `anchor_nlos[aid]` y margen `anchor_rssi - anchor_fp` | [contrato nuevo: insumos verificados, formula del adaptador pendiente] |
| `at_ns` | `timestamp_ms` x 1e6 (reloj uptime; con `boot_id` + `utc_s` cuando haya sync) | [verificado firmware] |

Nota: la frontera exige >= 4 rangos por refinamiento; el mensaje aporta los
rangos del ciclo (hasta 6 con la configuracion actual), y la frescura se
decide en el adaptador con `max_age_ns`.

`validate_contract.py` comprueba sobre el mensaje REAL que todos los insumos
marcados [verificado firmware] estan presentes por ancla.

### edge_vitals_pkt_t -> csi.observation

El nodo CSI emite por UDP un paquete binario de 32 bytes (magic
`0xC5110002`, `Indoor-UWB/modules/csi/firmware/esp32-csi-node/main/edge_processing.h`)
[verificado wire]. El adaptador host lo convierte:

| csi.observation | edge_vitals_pkt_t |
|---|---|
| `node_id` | `node_id` |
| `presence` / `fall` / `motion` | `flags` bits 0/1/2 |
| `breathing_bpm` | `breathing_rate` / 100 (null si sin estima calibrada) |
| `heartrate_bpm` | `heartrate` / 10000 (idem) |
| `rssi_dbm` | `rssi` |
| `n_persons` | `n_persons` |
| `motion_energy`, `presence_score` | mismos nombres |
| `ts_ms` | `timestamp_ms` |
| `presence_confirmed` | `edge_get_presence_confirmed()` (presencia + banda respiratoria, lote 51) |
| `room_id` | asignacion nodo->habitacion, fuera del nodo [pendiente] |
| `evidence_path` | via que produjo los flags: `amplitude` (util) / `phase` / `fused` |

Productor real de `csi.observation`: [pendiente] — llega con la integracion
del piloto; hasta entonces el contrato se fija con ejemplos dorados.

### Regla de decision -> fusion.fall_alert

Segun `Indoor-UWB/docs/ARQUITECTURA_FUSION.md` y la frontera mergeada en
#151: candidato rapido SOLO por UWB (`uwb_z_fast` 0.71 s [medido emu lote
36]; `uwb_z_sustained` para caidas lentas, 8.2 s [medido emu lote 36b]).
El IMU (~0.5 s [sim lote 32]) se audita como experimento separado y
desactivado por defecto: NO es una ruta de alarmas de este contrato, y el
baseline UWB no es suprimible por IMU ni por CSI,
despues confirmacion CSI de respiracion en la habitacion asignada
(~200 paquetes, <= 30 s cota conservadora [medido real lote 37]) que solo
PRIORIZA. `csi_confirmation.state`: `pending` (escuchando), `confirmed`,
`not_detected`, `unavailable` (sin nodo CSI en esa habitacion), `timeout`.

## Versionado

El `$id` lleva la version (`.../1`). Cambios incompatibles (quitar campos,
cambiar unidades o semanticas) => nueva version de schema y nota aqui.
Anadir campos opcionales es compatible en los mensajes nuevos; en
`uwb.tag.status`/`uwb.tag.ws` el firmware manda y cualquier cambio lo
detectan las pruebas de productor real.
