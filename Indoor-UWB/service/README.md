# Servicio en vivo MQTT/UDP (brecha 2 de docs/PRODUCTO_ESTADO.md)

La MISMA tuberia validada del replay offline (`product/lazarillo.py`, clase
`Product`) alimentada en vivo por adaptadores MQTT y UDP
a traves de **un unico transporte interno**. Solo loopback / broker simulado.
Etiqueta de evidencia de todo lo de este directorio:
**SIMULADO en loopback/proceso; NO PROBADO en hardware; €0.**

```
adaptadores:  MQTT sim (SimBroker) | MQTT TCP loopback (mqtt_client.py) | UDP loopback
                   \______________|______________|______________/
                                  v
                  SingleTransport: UNA cola acotada, UN esquema de item,
                  UN orden; received_s (monotono) y wall_s (epoch) bajo candado
                                  v
                  ServiceCore: sincrono, sin hilos ni reloj propio
                                  v
            Product.step / Product.ingest_udp  (logica ya validada)
```

**Dos relojes**: `received_s` ordena; `wall_s` (epoch, estampado al encolar)
es el unico que usan eldercare para dia/noche y el motor de alertas. Replay
reproduce ambos; un registro antiguo sin `wall_s` avisa y usa `received_s`
como fallback.

**CSI real**: el firmware emite edge-vitals de 32 B por UDP. `handle_udp` ->
`Product.ingest_udp` guarda la observacion y actualiza el hint de estancia
vacia de los `ElderMonitor` de esa zona (solo prioriza alarmas). El topic
MQTT `lazarillo/csi/+/activity` es **LEGACY/TEST-ONLY**: no tiene productor
de firmware.

## Contrato de interfaz

- **Config de servicio** (`schema: lazarillo/service/1`, ver
  `examples/service.sim.json`): `mqtt.mode` = `sim` | `tcp` (tcp solo
  loopback, QoS0; auth/TLS opt-in tras configuracion segura, ver
  `examples/service.secure.example.json`), `udp` (bind loopback; auth HMAC
  de nodos CSI opt-in con `udp.auth`),
  `transport.capacity` + `drop_policy: oldest`, `timers.tick_ms /
  no_data_s / csi_expiry_ms` (null = `max_age_ms` del config de producto),
  `mqtt.reconnect.initial_s/max_s` y `mqtt.keepalive_s` (**dentro de
  `mqtt`**, que es donde los lee `validate_service_config`; en modo `sim`
  no se usan pero la forma del config debe ser la misma),
  `history.max_results / max_events`. Todo lo no loopback se rechaza con la guarda
  COMPARTIDA `security.require_loopback` (Indoor-UWB/security, #175).
- **Registro de sesion** (`--record`, JSONL): una linea por item procesado,
  todas con `received_s` (orden) y `wall_s` (epoch):
  `{"kind":"mqtt","received_s","wall_s","frame_id","topic","payload"|"payload_b64","retained"}`,
  `{"kind":"udp","received_s","wall_s","source_ip","packet_b64"}`,
  `{"kind":"tick","received_s"}`, trailer `{"kind":"end"}`.
  Las lineas `kind:"mqtt"` son **entrada valida de `product/lazarillo.py`**.
- **Flujo de resultados**: los dicts EXACTOS de `Product.step`, uno por
  sobre aceptado (paridad byte a byte con la salida de `lazarillo.py`).
- **Flujo de eventos**: `REJECTED_MQTT/UDP`, `TAG_NO_DATA`,
  `TAG_DATA_RESUMED`, `TAG_BOOT_SUPERSEDED`, `CSI_ADVISORY_EXPIRED`,
  `UDP_OBSERVATION`, `BACKPRESSURE_DROP`. `health()` devuelve contadores
  y estado. `external_notifications: NONE` siempre: **ninguna alerta
  llega a personas**; todo queda en flujo JSONL local.
- **Memoria acotada**: resultados y eventos son ring buffers
  (`history.max_results/max_events`, 10000 por defecto) con contadores
  totales (`results_total/events_total` en `health()`): una sesion de
  dias no crece en RAM. Replay y vivo acotan igual, asi la paridad se
  mantiene.

## Paridad replay <-> vivo (probada)

`test_live_replay_offline_parity`: sesion en vivo real (hilos, SimBroker +
UDP loopback) -> registro -> (a) `replay_session` sobre un `Product` nuevo
produce resultados y eventos identicos; (b) `extract_offline_input` +
`product/lazarillo.py` produce **las mismas lineas byte a byte**.
La diferencia deliberada: el replay offline aborta en el primer mensaje
malo (fail-fast batch); el servicio lo rechaza, lo cuenta y sigue
(fail-closed por mensaje).

## Timers sin mensajes nuevos

El nucleo recibe ticks aunque no llegue nada:
- `TAG_NO_DATA` por (tag, boot) tras `no_data_s` sin fix aceptado;
  `TAG_DATA_RESUMED` al volver. Es un aviso de DATOS/dispositivo, **nunca
  de persona**; no suprime nada.
- `CSI_ADVISORY_EXPIRED` por nodo al superar su ventana de frescura
  (`csi_max_age_ms`, 2000 ms por defecto; independiente de `max_age_ms` UWB). CSI solo prioriza; **nunca suprime alarmas**.
- El nucleo **no toca `ElderMonitor`**: quietud/inmovilidad solo avanza con
  muestras reales, exactamente como en el replay (asi la paridad no se rompe
  y la pausa-por-hueco documentada en eldercare se conserva).

**Por que `no_data_s: 10` en el ejemplo:** `examples/service.sim.json`
declara `timers.no_data_s: 10` a proposito para coincidir con la configuracion
de servicio embebida en `product/config.sim.json`
(`service.timers.no_data_s = 10`), que es la que consume `lazarillo.py --serve`.
Antes el ejemplo tenia 900 y existian dos copias divergentes de
`lazarillo/service/1`: el demo en vivo avisaba `TAG_NO_DATA` a los 15 min
mientras la config embebida lo hacia a los 10 s. Alinearlas evita que un mismo
contrato tenga dos significados. El valor 10 es SUPUESTO de demo (no calibrado
en hardware); el default del validador permanece en 900 s para configs que
omitan el campo, por compatibilidad con el comportamiento historico.

## Reboot / seq / freshness por tag

Heredados de `Consumer`/`Product` y probados en vivo: seq estrictamente
creciente por (tag, boot); un `boot_id` nuevo retira el anterior y un sobre
del boot retirado se rechaza (`retired boot replay`); estado de
estancia/inmovilidad separado por boot; `fix_age_ms > max_age_ms` rechazado;
`retained` rechazado (edad de captura no verificable). Ademas, el boot nuevo
**supersede** al viejo en los timers del servicio (`TAG_BOOT_SUPERSEDED`):
el `last_fix` del boot viejo deja de generar `TAG_NO_DATA` en cuanto el tag
vive en el boot nuevo.

## Backpressure y reconexion

- Cola llena -> `drop_oldest` + contador + evento `BACKPRESSURE_DROP`
  (nunca perdida silenciosa; lo viejo es lo menos util para posicionar).
- `mqtt_client.py`: MQTT 3.1.1 QoS0 minimo solo-loopback, reconexion con
  backoff exponencial acotado, resuscripcion automatica, keepalive con
  PINGREQ/PINGRESP. El keepalive se decide por el ultimo paquete ENVIADO
  (`_last_sent`), no por la telemetria entrante (`_last_io`), para que un
  flujo continuo de PUBLISH no impida el PINGREQ. Probado contra un broker
  de prueba escrito en
  `test_mqtt_client.py` (conecta, recibe, propaga `retained`, reconecta
  tras corte y vuelve a recibir, hace ping).

## Limites honestos

- QoS0; auth/TLS MQTT y auth HMAC CSI son opt-in (`mqtt.auth`/`mqtt.tls`/
  `udp.auth`, secretos fuera del repo) y sin configurar nada cambia la
  simulacion. El firmware CSI ya firma el sobre que `udp.auth` verifica
  (clave por USB con `provision.py --csi-auth-key-file`, mismo secreto;
  vector dorado compartido firmware/servicio). El broker real
  (Mosquitto) y el firmante en placa real siguen sin probar: ver
  docs/SEGURIDAD.md.
- El `SimBroker` en proceso **no propaga el bit `retained`** al suscriptor;
  la deteccion de retained solo existe en el cliente TCP.
- `frame_id` lo afirma la configuracion del servicio, no el dispositivo: en
  vivo no hay deteccion de marco ajeno (en replay si, al reejecutar sobres).
- UDP no existe en la entrada offline: su paridad se prueba contra el replay
  del propio servicio (misma instancia y logica de `Consumer.ingest_udp`).
- QoS>0 entrante se consume sin PUBACK; no hay publicacion ni egreso.
- Sin hardware, sin broker real, sin HA real, sin personas reales.

## Comandos

```bash
# tests del carril
bash Indoor-UWB/service/run_service_tests.sh

# demo en vivo simulada (Ctrl-C para parar; registra sesion)
python3 Indoor-UWB/service/service.py \
  --product-config Indoor-UWB/product/config.sim.json \
  --service-config Indoor-UWB/service/examples/service.sim.json \
  --record /tmp/sesion.jsonl --duration-s 10

# replay byte-exacto de la sesion
python3 Indoor-UWB/service/service.py \
  --product-config Indoor-UWB/product/config.sim.json \
  --service-config Indoor-UWB/service/examples/service.sim.json \
  --replay /tmp/sesion.jsonl

# paridad offline: extraer y pasar por la entrada validada
python3 - <<'PY'
import sys; sys.path.insert(0, 'Indoor-UWB/service')
from service import extract_offline_input
extract_offline_input('/tmp/sesion.jsonl', '/tmp/offline.jsonl')
PY
python3 Indoor-UWB/product/lazarillo.py \
  --config Indoor-UWB/product/config.sim.json --input /tmp/offline.jsonl
```
