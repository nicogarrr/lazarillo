# Lazarillo: state and path to one product

State at consolidation PR171 (2026-10-31). One repo/product source tree,
not a finished installation. No new hardware tested or bought; cost €0.

## Evidence map

| Module | Evidence | What is actually connected | Not proved / remaining |
|---|---|---|---|
| UWB firmware/DW3000 | MEDIDO host/sketch-mocks, historical CSV replay, ESP32 compile from earlier batches | MQTT status schema producer tested from real sketch | NO PROBADO hardware on current changes; SPI/radio timing, chip revision RSSI, installations |
| CSI firmware/DSP | MEDIDO core host tests; SIMULADO discrimination; historical external data reports |32byte UDP edge packet parser; activity advisory | release artifacts missing; capture age/boot/auth absent; source evidence phase/amplitude UNKNOWN on packet; no person identity |
| Scan-room | MEDIDO Chrome/local parsing incl real FARO Redwood file; registered anchors in demos SIMULADO | PLY→viewer/manual walls/anchor review JSON | not iPhone/Nico; scale/control/anchor antenna centers need survey; export is review-only |
| Open3D | MEDIDO host tests on SIMULADO room and ICP; realRedwood candidate report | same geometry schema | candidate planes not walls/doors/RF calibration; manual confirmation |
| Range fusion | MEDIDO Rust18+host consumer6; SIMULADO ranges | typed UWB and associated prior → actual Rust solver IPC | live status lacks per-range age/sigma and surveyed frame; live remains UWB_ONLY+CSI_ADVISORY |
| GTSAM | SIMULADO moving_nlos1200seed1; MEDIDO host runtime | offline analysis only; z0.507→0.336, time0.66→39.39s | batch uses future, single scenario; not live filter or hardware gain |
| Kalman | SIMULADO noise, MEDIDO C++11/17 | portable optional library, not default estimator | tune from physical IMU/range data; no new radio or IMU validation |
| CIR/anchor-matrix | MEDIDO host; SIMULADO vectors/ranges; score weights SUPUESTO | callable standalone modules in quick bank | no CIR accessor/live radio matrix protocol; matrix still has gauge/scale/control and bias issues |
| Home Assistant | SIMULADO broker/discovery, actual shared zones | UWB status→zones→HA simulated messages | no real HA/broker setup, ACL, credentials or installation tested |
| Elder care | SIMULADO24tests/day routine; thresholds SUPUESTO | zones/dwell/immobility rules; UNKNOWN/no-data semantics | no medical validation, human workflow/contact/escalation not set |
| IMU | CONTRATO+SIMULADO34tests | independent UWB baseline, IMUadvisory off by default | no sensor/driver; no alarm suppression; CSI room breathing not confirmed |
| ESPHome | MEDIDO96host tests and author compile evidence | optional separate Apache2firmware | WGS84/local mapping, integration/hardware not tested; not second primary runtime |
| RF backends | SIMULADO11IEEE/heavytail+5raytests, measured host time | isolated optional analysis env | not calibrated RF truth; never substitute models for device measurements |

## One executable chain and configuration

`python3 Indoor-UWB/product/lazarillo.py --config CONFIG --input REPLAY`

`CONFIG` owns one metric frame, plan/zones, manual anchors, node-zone map,
freshness, solver and disabled network/IMU. It directly calls the current
consumer, shared zone bridge, simulated broker, eldercare and independent UWB
baseline. This is the integrated OFFLINE baseline, not a second demo that
reimplements those algorithms. Five end-to-end tests prove the calls exist.

Scan → user-reviewed scale/frame/anchor geometry → configuration → strict UWB
status and CSI advisory → position/zone → dwell/independent UWB baseline →
HA simulated state and review output. No human receives an alert from this run.
No automatic scan calibration, hidden defaults, cloud or tag-to-person guess.

## Ordered product gaps

1. Installer contract: accept/reject measured geometry, anchor IDs/centers,
   frame/units, independent controls, scale residuals and config version.
   Prevent review-only scan output from silently becoming firmware settings.
2. One live service using the offline entry's validated pipeline, MQTT and UDP
   adapters; record/replay parity, per-tag reboot/seq/freshness, expired/no-data
   timers even without new messages, graceful reconnect/backpressure.
3. Secure local deployment: broker identity/ACL/auth/TLS, UDP authentication or
   trust restriction, no egress by default; versioned package, system service,
   installation/rollback/release artifacts. CSI delivery must become green
   honestly, not copying arbitrary firmware binaries/workflow names.
4. Physical capture protocol before tuning: surveyed xyz/anchor config, ground
   truth, LOS/NLOS and held-out people/rooms, chip revision, CSI per-node
   coverage, clock/boot metadata and failure injection. Compile is not this.
5. Actual HA commissioning and operator UI: config validation, rooms, review,
   device health, empty data vs stillness, simulation marker always visible.
6. Alarm policy and human handoff: independent baseline preserved, candidate
   vs observed event, unknown identity/context, acknowledged escalations,
   approved recipients/words/channel; safety/clinical review before claims.
7. Only then tune optional IMU/CIR/Kalman/GTSAM and radio matrix against
   held-out truth. No pile of alternatives should become competing defaults.

UI118 remains explicitly gated. Test PASS means local evidence with stated
scope, not global fidelity95%, release completeness or a medical guarantee.

## Integración de los siete carriles (2026-10-31)

Los módulos ya no son solo carpetas: Product valida con installer, usa
Consumer → Bridge/ElderMonitor/baseline → MotorAlertas; ServiceCore llama
el mismo Product y sus ticks; snapshot alimenta el panel HTTP loopback con
roles de security. La config sim única incluye service + alerts. Captura
valida metadatos/verdad y mantiene el protocolo para medidas futuras, no
inventa hardware. El runner quick incluye todos estos bancos y Chrome.

Esto cierra cableado local, no valida el producto en vivienda. Permanecen:
1. Capturas sincronizadas reales con verdad independiente y permiso.
2. Firmware/radio reales: edades/sigma/frame y protocolo entre anclas.
3. MQTT auth/TLS y despliegue con cuotas/durabilidad: el piloto es loopback.
4. Home Assistant real y aceptación visual de la UI #118, aún bloqueada.
5. Contactos/canal/textos de alertas aprobados, hoy solo cola simbólica.
6. Calibración y evaluación fuera de muestra; umbrales SUPUESTOS.

La evidencia es MEDIDO en host/navegador/TCP local, SIMULADO para datos y
alarmas, NO PROBADO para hardware, vivienda, HA real y aviso a personas.

## Apps del mayor y de la familia, LazarilloOS (2026-12-08)

`apps/` (móvil del mayor, Familia Android, Familia iOS) y `supabase/` están
integrados desde la copia MIT de htsecurity/movil-abuelos (ver
[INTEGRACION.md](../INTEGRACION.md) y [arquitectura](ARQUITECTURA-LAZARILLOOS.md)).
Marca: [MARCA.md](MARCA.md). Perfiles de simplificación Esencial/Medio/Avanzado:
[PERFILES-SIMPLIFICACION.md](PERFILES-SIMPLIFICACION.md).

| Módulo | Evidencia | Conectado | No probado / pendiente |
|---|---|---|---|
| App del mayor (Android) | MEDIDO 74 tests Robolectric, capturas de los 3 perfiles | sincroniza perfil/contactos/avisos con Supabase (versión de perfil) | sin dispositivo real; avisos a personas SIMULADO |
| App Familia (Android) | MEDIDO 7 tests Robolectric, capturas del alta y personalización | elige perfil, overrides por ficha, espejo show_* | sin dispositivo real |
| App Familia (iOS) | SIN COMPILAR en este entorno (sin toolchain Swift) | mismas capacidades que Android por diseño | compilación y tests pendientes |
| Supabase (multi-familia) | MEDIDO migraciones 001-007 + RLS en Postgres local | Auth, RLS, pulsera/TV, log de alertas, perfiles | sin despliegue real ni canal de aviso autorizado |
