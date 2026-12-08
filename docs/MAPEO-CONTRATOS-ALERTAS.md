# Mapeo de contratos: Indoor-UWB (Python) ↔ LazarilloOS (Java)

Cómo se corresponden las dos implementaciones del motor de alertas. Si una
cambia, la otra debe cambiar a la vez. [leído de Indoor-UWB/alerts/policy.py,
textos.py, cola.py y mqtt/lazarillo_topics.py; medido con la suite Java 61/61
y los tests SQL locales]

## Semántica del motor (policy.py MotorAlertas ↔ apps/abueloos AlertEngine.java)

| Regla | policy.py | AlertEngine.java |
| --- | --- | --- |
| Niveles | INFO / VIGILANCIA / AVISO / CRITICO | mismas constantes |
| Certezas | NOT_INFERRED / CANDIDATO / OBSERVADO, solo declaradas por la fuente | idéntico; el motor nunca infiere |
| Escalado | `tras_s` cuenta desde el disparo del paso anterior | `Step.trasS`, misma regla [medido] |
| Cooldown | solo VIGILANCIA/INFO tras resolverse | `cooldownWatchS`, AVISO/CRITICO nunca se enfrían |
| Rate limit | por clave y global; AVISO/CRITICO entran pero no se limitan | idéntico (`sinFreno`) |
| Ack | acuse explícito frena el escalado de esa alerta | `ack(alertaId, t, quien)` |
| TTL | fuente callada > ttl_s → EXPIRADA, mensaje de dispositivo, nunca "está bien" | idéntico (salvo reglas de baño, que se cierran por zona) |
| Frescura | evidencia vieja o futura se rechaza | `maxEvidenceAgeS`, contador `stale` |
| Identidad | nunca adivinada: "persona sin identificar (tag X)" | idéntico |
| CSI | solo anota prioridad; nunca cierra ni baja avisos | `prioridadCsi` en el mensaje |

## Contrato de textos (textos.py ↔ AlertEngine)

| Contrato | textos.py | AlertEngine.java |
| --- | --- | --- |
| Marca | `MARCA = "[Lazarillo SIMULADO]"` | `AlertEngine.MARCA`, idéntica |
| Etiqueta | `ETIQUETA` de evidencia | `AlertEngine.ETIQUETA`, idéntica |
| Anti claims | `PROHIBIDAS` + `validar_texto` (sin tildes, minúsculas) | `PROHIBIDAS` + `validarTexto`, misma lista [medido] |

## Contrato de canal (cola.py ↔ AlertEngine/AlertCenter)

| Contrato | cola.py | Java |
| --- | --- | --- |
| Canal | `canal='sim_queue'`: cola local hasta que Nico autorice uno real | `SimulatedQueue` en memoria + subida del log a Supabase 006 |
| Destinatarios | solo slugs `es_simbolico`; rechaza teléfonos, emails, URLs | misma regex `^[a-z][a-z0-9-]{0,63}$`, validada en el constructor [medido] |
| Fallo | en voz alta, nunca silencioso | excepciones en `validate()`/`destinatarios()` |

## Eventos de entrada (MQTT / band ↔ AlertEngine.Event)

| Origen | Tipo | Regla del motor | Nivel |
| --- | --- | --- | --- |
| sos | `pulsado` / `cancelado` | `sos` | AVISO / cierre |
| band | `fall_candidate` / `fall_confirmed` / `fall_normal` | `caida` | VIGILANCIA→CRITICO / cierre |
| band | `button` | `boton` | AVISO |
| band | `offline` / `online` | `datos` | INFO / cierre |
| band | `inmovilidad` / `sin_inmovilidad` | `inmovilidad` | VIGILANCIA / cierre |
| band | `zone_enter` / `zone_exit` (zone=`bano`) | reglas de bienestar de baño | AVISO bajo, solo familia |

Los tópicos MQTT del puente Lazarillo (`lazarillo/tag/<id>/zone`,
`lazarillo/zone/<z>/occupied`...) [leído de mqtt/lazarillo_topics.py] son la
fuente prevista de los eventos `zone_enter`/`zone_exit` cuando el puente BLE
del móvil del mayor los sustituya por la vía directa del servidor.

## Esquema Supabase (supabase/migrations 001-006)

| Tabla | De | RLS |
| --- | --- | --- |
| elders, contacts, reminders, geofences, telemetry | 001/002 | 004: por familia, roles admin/viewer/device |
| families, family_members | 004 | Auth JWT; helpers SECURITY DEFINER |
| elder_band_events / elder_band_state | 005 | device escribe, familia lee |
| elder_tv_requests | 005 | familia pide, device procesa |
| elder_alert_messages | 006 | device inserta, familia lee, append-only |

Ensayos: `supabase/tests/run_local_tests.sh` (Postgres local embebido,
sin tocar ningún Supabase real) [medido].
