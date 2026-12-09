# One integration entry, one configuration (OFFLINE)

From repository root:

```
python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --input Indoor-UWB/product/examples/demo.jsonl
```

This is an executable integration of actual modules, not a second algorithm:
strict UWB status consumer → shared frame/positions → zones/HA simulated broker
+ eldercare state → independent UWB baseline with IMU disabled. CSI advisory
shares the consumer, not identity or alarm authority. A single configuration
contains plan, anchor coordinates, node-zone mapping, frame, solver, age limit
and OFFLINE mode. PLY/scan import still needs manual geometry/anchor registration
review; no automatic scan→installed configuration claim.

Envelopes carry two clocks: `received_s` (ordering; monotonic live / replay)
and `wall_s` (epoch; used ONLY for eldercare day/night and alert timing).
Legacy input without `wall_s` warns and falls back to `received_s`.

Real CSI path: `Product.ingest_udp` consumes the 32-byte edge-vitals packet
(same validated Consumer parser), stores the observation and updates the
`csi_room_empty` hint of the ElderMonitor in that zone. CSI only prioritises
alerts; it never closes or suppresses them. `csi_replay.py` replays JSONL/CSV
packets through that same path (format documented in the module); the MQTT
topic `lazarillo/csi/+/activity` is LEGACY/TEST-ONLY with no firmware producer.

Output JSONL includes offline evidence, mode, advisory, rules and simulated HA
messages. No sockets, cloud, real MQTT publication, messages to caregivers or
clinical claims. The alternative ESPHome firmware is not the primary runtime.
Optional GTSAM/Open3D are offline tools, not automatic steps in this entry.

5tests verify actual module imports, simulated publication, disabled IMU,
stale/frame/retained rejection and per-boot state isolation. Common test runner
includes them. The demo is synthetic, not Nico's house or measured anchors.

Remaining: live MQTT/UDP merged service, secure broker/auth, source freshness,
node/tag association, installer workflow, survey/config approval, wall/zone UI,
real HA end-to-end, clinical/safety validation and release packaging. Missing
or invalid fixes are rejected, not zero-motion evidence; this offline prototype
still needs a scheduler for prolonged no-data alerts without incoming messages.

## Una configuración y una entrada local

`config.sim.json` incluye geometría/instalador, service y alerts. La entrada
`lazarillo.py` sirve para replay y para el piloto vivo local:

```
python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --input Indoor-UWB/product/examples/demo.jsonl
python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --serve --tokens-file /ruta/fuera-del-repo/hashes --duration-s 30
```

El archivo de tokens debe ser regular, fuera del repo y 0600, con líneas
`principal:rol:sha256(token)`. Nunca poner el token en la URL ni en git.
El panel local pide autenticación HTTP Basic (usuario libre, token como
contraseña) o Bearer. Solo loopback. Basic aquí NO es seguridad de una red
real: no hay TLS, no usar este piloto con túneles, proxy ni exposición LAN.

La misma instancia Product pasa los eventos reales de ElderMonitor y el
baseline UWB a MotorAlertas. Sus mensajes quedan en la cola SIMULADA,
con destinatarios simbólicos, nunca personas. El servicio llama tick tanto
con tráfico como en silencio. El HTTP expone `/health`, `/snapshot.json`,
`/alerts` (lectura autorizada) y `/ack` (POST, operador/admin). Ack se
registra como evento de sesión para replay. No hay API de configuración,
provisionado de credenciales ni envío externo. El panel usa datos dinámicos
de esta instancia, no el fixture del prototipo.

MEDIDO host/local: tests de roles 401/403, snapshot caducado, eventos de
estancia → cola, timer de falta de datos, escalado sin mensajes y acuse.
MEDIDO navegador local: render Chrome desktop/390px de snapshot vivo
sintético. SIMULADO: telemetría, personas, ocupación, alertas. NO PROBADO:
hardware, HA real, cuentas reales, auth/TLS MQTT, despliegue multiusuario.
Buffers de visualización acotados no sustituyen un registro de auditoría;
estado por identidad y ventanas de rate-limit aún no tienen cuota global.
