# Mapeo de contratos: Indoor-UWB (Python) ↔ LazarilloOS (Java)

Cómo se corresponden las dos implementaciones del motor de alertas. Si una
cambia, la otra debe cambiar a la vez. Estado a `22852e00` (2026-12-09)
[leído de `Indoor-UWB/alerts/policy.py`, `textos.py`, `cola.py`,
`mqtt/lazarillo_topics.py`, `apps/lazarilloos/.../AlertEngine.java` y las
migraciones 001-016; reportado 2026-12-09 con las suites Java 274 `@Test`
(228 app del mayor + 46 Familia Android) y los 12 tests SQL locales, 001-016].

## Semántica del motor (policy.py MotorAlertas ↔ apps/lazarilloos AlertEngine.java)

| Regla | policy.py | AlertEngine.java |
|---|---|---|
| Niveles | INFO / VIGILANCIA / AVISO / CRITICO | mismas constantes |
| Certezas | NOT_INFERRED / CANDIDATO / OBSERVADO, solo declaradas por la fuente | idéntico; el motor nunca infiere |
| Escalado | `tras_s` cuenta desde el disparo del paso anterior | `Step.trasS`, misma regla [medido] |
| Cooldown | solo VIGILANCIA/INFO tras resolverse | `cooldownWatchS`, AVISO/CRITICO nunca se enfrían |
| Rate limit | por clave y global; AVISO/CRITICO entran pero no se limitan | idéntico (`sinFreno`) |
| Ack | acuse explícito frena el escalado de esa alerta; vive en memoria | `ack(alertaId, t, quien)`; también en memoria. No se persiste ni se propaga a la nube |
| TTL | fuente callada > ttl_s → EXPIRADA, mensaje de dispositivo, nunca "está bien" | idéntico (salvo reglas de baño, que se cierran por zona) |
| Frescura | evidencia vieja o futura se rechaza | `maxEvidenceAgeS`, contador `stale` |
| Identidad | nunca adivinada: "persona sin identificar (tag X)" | idéntico |
| CSI | solo anota prioridad; nunca cierra ni baja avisos | `prioridadCsi` en el mensaje |
| Persistencia | historial en memoria; `ColaSimulada(ruta)` puede volcar JSONL local | cola en memoria; `FamilySyncClient` sube el log a `elder_alert_messages` (006) cuando hay nube y sincroniza |

## Contrato de textos (textos.py ↔ AlertEngine)

| Contrato | textos.py | AlertEngine.java |
|---|---|---|
| Marca | `MARCA = "[Lazarillo SIMULADO]"` | `AlertEngine.MARCA`, idéntica |
| Etiqueta | `ETIQUETA` de evidencia | `AlertEngine.ETIQUETA`, idéntica |
| Anti claims | `PROHIBIDAS` + `validar_texto` (sin tildes, minúsculas) | `PROHIBIDAS` + `validarTexto`, misma lista [medido] |

## Contrato de canal (cola.py ↔ AlertEngine/AlertCenter)

| Contrato | cola.py | Java |
|---|---|---|
| Canal | `canal='sim_queue'`: cola local hasta que Nico autorice uno real | `SimulatedQueue` en memoria + subida del log a Supabase 006 |
| Destinatarios | solo slugs `es_simbolico`; rechaza teléfonos, emails, URLs | misma regex `^[a-z][a-z0-9-]{0,63}$`, validada en el constructor [medido] |
| Fallo | en voz alta, nunca silencioso | excepciones en `validate()`/`destinatarios()` |
| Entrega real | ninguna: no hay socket, MQTT, HA ni llamada | ninguna: no hay push, SMS ni WhatsApp; como mucho, notificación local de la app Familia al refrescar |

**No hay ack ni resolución en la nube.** `elder_alert_messages` (006) es
append-only: el `device` inserta y la familia lee; no hay política de update
ni delete para la familia ni una tabla de acuses/resoluciones. El `ack` de
ambos motores frena el escalado en memoria, pero no se guarda en Supabase ni
la app Familia puede acusar un aviso desde la nube. El motor persiste el log
y tickea escalados/caducidad, pero no tiene canal real de salida.

## Eventos de entrada (MQTT / band ↔ AlertEngine.Event)

| Origen | Tipo | Regla del motor | Nivel |
|---|---|---|---|
| sos | `pulsado` / `cancelado` | `sos` | AVISO / cierre |
| band | `fall_candidate` / `fall_confirmed` / `fall_normal` | `caida` | VIGILANCIA→CRITICO / cierre |
| band | `button` | `boton` | AVISO |
| band | `offline` / `online` | `datos` | INFO / cierre |
| band | `inmovilidad` / `sin_inmovilidad` | `inmovilidad` | VIGILANCIA / cierre |
| band | `zone_enter` / `zone_exit` (zone=`bano`) | reglas de bienestar de baño | AVISO bajo, solo familia |

Los tópicos MQTT del puente Lazarillo (`lazarillo/tag/<id>/zone`,
`lazarillo/zone/<z>/occupied`...) [leído de `mqtt/lazarillo_topics.py`] son la
fuente prevista de los eventos `zone_enter`/`zone_exit` cuando el puente BLE
del móvil del mayor los sustituya por la vía directa del servidor. Hoy el
puente solo se prueba contra el broker simulado.

## Teleasistencia y 112 (simbólicos)

- **Teleasistencia:** el número se guarda a mano en las prefs locales del
  móvil, sin migración ni nube. La ficha del inicio llama con el dialer
  normal y el motor añade el rol simbólico `teleasistencia` como último
  escalón de CRITICO. El destinatario es la etiqueta, nunca el número; la
  cola sigue siendo simulada [leído: `TeleasistenciaCore.java`].
- **112:** opt-in, apagado por defecto y simulado. Ningún escalado por
  defecto usa el rol 112. Los botones "LLAMAR A MI FAMILIA" y "LLAMAR AL 112"
  de la pantalla SOS son llamadas normales que hace el propio mayor con un
  toque, no el aviso automático al 112. La verificación legal sigue pendiente
  [leído: `SosActivity.java`, `TeleasistenciaCore.java`].
- La app Familia Android lee `elder_alert_messages` y muestra la marca
  `[Lazarillo SIMULADO]`; iOS tiene la misma intención, pero no se ha
  compilado aquí.

## Esquema Supabase (migraciones 001-016)

| Migración | Contenido | RLS / notas |
|---|---|---|
| 001 | `elders`, `contacts`, `reminders`, `geofences`, `telemetry` | Base multi-familia |
| 002 | Políticas anónimas del piloto | Histórico; la 004 las sustituye por Auth+RLS |
| 003 | WhatsApp por defecto | Ajuste de producto |
| 004 | `families`, `family_members`, Auth JWT, helpers SECURITY DEFINER | RLS por familia y roles admin/viewer/device |
| 005 | `elder_band_events`, `elder_band_state`, `elder_tv_requests` | device escribe; familia lee |
| 006 | `elder_alert_messages` | device inserta; familia lee; append-only; sin update/delete |
| 007 | Perfiles Esencial/Medio/Avanzado y `profile_overrides` | Backfill y versión de perfil |
| 008 | Enlace familia-app: `lazarillo_family_state`, `lazarillo_add_elder` | Solo `authenticated`; el servidor genera el id del elder |
| 009 | `lazarillo_join_family` insensible a mayúsculas | Comparación en ambos lados |
| 010 | Código de vinculación del device: `lazarillo_device_invite`, `lazarillo_claim_device` | Tabla privada sin grants; 12 hex, un uso, 24 h |
| 011 | Device por elder (`device_user_id`, `lazarillo_is_elder_device`) | El device solo ve/escribe su mayor; backfill conservador |
| 012 | Endurecimiento de invitaciones, cuotas, rate limit, salir/borrar familia | 128 bits, caducidad, 5 familias/usuario y 20 miembros/elders |
| 013 | Fotos de contactos: bucket privado `contact-photos` | Lectura familia/device; escritura solo admin; 512 KB; jpeg/png/webp |
| 014 | `elder_bus_stops` (BUS/EMTUSA) | Hasta 4 paradas; lectura familia/device; escritura solo admin |

Ensayos: `supabase/tests/run_local_tests.sh` aplica las 16 migraciones y los
12 tests SQL en un PostgreSQL local; la 013 usa un stub SIMULADO de
`storage`. No se toca ningún Supabase real [leído/medido]. El resultado local
001-016 está verde [reportado 2026-12-09], pero no hay despliegue ni
credenciales reales verificadas.
