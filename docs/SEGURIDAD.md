# Seguridad de Lazarillo: amenazas, auth, secretos y nube

Estado a 2026-12-13. Cubre dos superficies: el pipeline
local/indoor (`Indoor-UWB/`) y la nube LazarilloOS (`supabase/` + apps). Lo
local es €0 y no toca sistemas reales de Nico; la nube no está desplegada en
un proyecto real.

Etiquetas: **MEDIDO** (tests o ejecución local con alcance declarado),
**SIMULADO** (sin sistema real detrás), **DISEÑO** (escrito, no ejecutado
contra el sistema real), **NO PROBADO** (sin evidencia suficiente).

## Invariantes que la seguridad no puede romper

- La CSI nunca suprime ni silencia una alarma; es solo aviso (CSI_ADVISORY).
- La caída es NOT_INFERRED: ningún rol, token o configuración puede marcar
  una caída como confirmada o descartada. El acelerómetro solo declara
  CANDIDATO.
- IMU experimental desactivado por defecto.
- Sin claims clínicos ni validación médica.
- Ninguna alerta sale hacia personas reales sin autorización de Nico; el
  producto offline no notifica a nadie y el canal de LazarilloOS sigue
  tras flag apagado por defecto (sin push/FCM reales, 112 y
  teleasistencia como etiquetas guiadas por una persona).
- Sin egreso de red por defecto en el pipeline indoor; el servicio y el
  broker solo loopback. Las apps LazarilloOS sí hablan con Supabase cuando se
  configuran: ahí la frontera es Auth + RLS.
- Los secretos no viven en el repo. Nunca. La clave `anon` de Supabase es
  pública por diseño; `service_role` no vive en ninguna app.

## Correcciones respecto a la versión anterior

- **El servicio local ya existe**: `Indoor-UWB/service/service.py` implementa
  un servicio en loopback/SIMULADO con MQTT/UDP, probado en host. Lo que
  sigue sin existir es su despliegue real con auth/TLS y hardware.
- **El escáner de secretos ya está en CI**: `ci.yml` tiene el job
  `secret-scan` (y el smoke de Windows lo repite). No hay que “añadirlo”;
  lo que falta es que GitHub Actions vuelva a arrancar: desde el 8-dic los
  workflows dan `startup_failure`/BuildFailed y no hay checks. Evidencia:
  MEDIDO en local (0 hallazgos); CI DISEÑO/NO EJECUTADO.

## Modelo de amenazas (local/indoor)

| Componente | Amenaza | Impacto | Mitigación actual | Estado |
|---|---|---|---|---|
| Servicio local | Escucha en red expuesta a la LAN | Cualquiera en la wifi lee posiciones de una persona en su casa | `require_loopback` fail-closed; solo 127.0.0.1/::1/localhost | MEDIDO el guardarraíl y el servicio SIMULADO; despliegue NO PROBADO |
| Servicio local | Token robado o en claro en disco | Suplantación de operador | En disco solo SHA-256 del token; comparación en tiempo constante; fichero 0600 fuera del repo | MEDIDO en tests host |
| Servicio local | Acción destructiva por rol bajo | Cambio de config por un dispositivo o lector | Matriz rol→acción, deny-by-default, acción desconocida denegada | MEDIDO en tests host |
| Broker MQTT | Cliente anónimo publica telemetría falsa o lee zonas | Posiciones falsas → zonas falsas → reglas eldercare engañadas | `allow_anonymous false` + password_file + ACL por principal; tag solo escribe sus tópicos; el servicio ya sabe autenticarse (`mqtt.auth`, principal `servicio` solo-lectura) | Cliente MEDIDO en loopback (broker de prueba); Mosquitto real NO PROBADO |
| Broker MQTT | Tráfico espiado en LAN | Lectura de presencia/hábitos | TLS en el listener y cliente del servicio con verificación completa (`mqtt.tls`, sin modo inseguro; auth sin TLS rechazada salvo opt-in explícito loopback) | Cliente MEDIDO con CA local de ensayo; broker real NO PROBADO |
| UDP CSI | Paquetes falsos inyectados | Avisos CSI inventados (nunca supresión de alarmas) | IP de nodo conocido + auth HMAC-SHA256 por nodo opt-in (`udp.auth`): con claves, solo entra el sobre firmado de 48B de ese nodo; la CSI no tiene autoridad de alarma por diseño | Host MEDIDO en tests; firmware firmante compilado y probado en host (vector dorado compartido), placa NO PROBADA |
| Repo / releases | Secreto comiteado (precedente real: contraseña wifi en historial) | Compromiso de credenciales del hogar | Escáner `secretos.py` + política de secretos fuera del repo + rotación cuando hay hallazgo | MEDIDO el escáner local (heurístico, 0 hallazgos); CI NO EJECUTADO |
| Repo / releases | Artefacto de release manipulado o sin procedencia | Instalar algo que no es lo auditado | Tags firmados + SHA256SUMS firmados + SBOM por release | DISEÑO; ceremonia NO ENSAYADA |
| Dependencias | Vulnerabilidad en paho/numpy/crates | Riesgo heredado | SBOM por release; versiones declaradas, no resueltas | SBOM GENERADO; análisis de CVEs NO HECHO |

La seguridad física de tags/ánclas, el hardening del SO anfitrión y el
despliegue real del broker quedan fuera de esta página.

## Nube LazarilloOS: Auth, RLS 001-026 y device por elder

La nube es Supabase (Postgres + Auth + Storage + Edge Functions). La clave
`anon` puede viajar en las apps; no da acceso por sí sola desde la 004. La
autorización vive en RLS y en funciones `security definer`.

### Auth

- Email + contraseña de Supabase Auth. La app Familia crea cuenta o entra;
  el móvil del mayor usa un usuario Auth propio con rol `device`.
- Android cifra contraseña/tokens con AES/GCM del AndroidKeyStore
  (`SecretCrypto`, con fallback en claro si el keystore no está disponible).
  iOS usa Keychain (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`).
- Queda un riesgo de pantalla: `FamilyLinkDialog` (Android) y
  `CloudSettingsView` (iOS) precargan la contraseña en el campo.

### RLS 004-011: aislamiento por familia y device por mayor

| Control | Implementación | Evidencia | Estado |
|---|---|---|---|
| Aislamiento por familia | `lazarillo_my_family_ids`, `lazarillo_has_family_role`, `lazarillo_elder_role`; políticas en familias, miembros, elders, contactos, recordatorios, geocercas, telemetría, pulsera, avisos y TV | tests SQL 004-014 en Docker local | MEDIDO en local; NO PROBADO en proyecto real |
| Roles | `admin` CRUD de su familia; `viewer` lectura; `device` lee su mayor y escribe telemetría/pulsera/avisos/recordatorios confirmados | 004 + 011 | MEDIDO en local |
| Device por elder | `lazarillo_is_elder_device(elder_id)` exige `elders.device_user_id = auth.uid()` y pertenencia `device` a la familia del elder; todas las lecturas/escrituras del device pasan por ahí | 011 + `test_011_device_per_elder.sql` | MEDIDO en local |
| Backfill 011 | Solo asigna `device_user_id` en familias con exactamente 1 elder y 1 device; el resto queda null y debe reclamar con 010 | 011 | DISEÑO conservador; NO PROBADO producción |
| Grants | `anon` sin acceso a tablas; `authenticated` con permisos limitados por políticas; funciones nuevas con `revoke` explícito de `public`/`anon` | 004, 010, 012 | MEDIDO en local |

Huecos de identidad del device (P0):

- `elders.device_user_id` tiene FK a `auth.users` desde la 015 (si valida); sigue sin `unique`.
- Un mismo usuario puede canjear códigos de varios elders y ser device de
  todos; el aislamiento “un móvil, un mayor” no está garantizado.
- ~~Un admin puede escribir `device_user_id` directamente~~: cerrado en la 024 (grants por columna; solo el canje definer lo escribe).
- Si un miembro existente canjea el código, conserva su rol anterior y el
  device anterior ya fue expulsado; no hay transacción que lo corrija.
- ~~`family_members` muestra los tokens APNs a cualquier miembro~~: cerrado
  en la 024 (columnas fuera de select/insert/update; registro propio con
  `lazarillo_set_my_push_tokens`).
- ~~`elders.secret_family_word` legible por toda la familia~~: cerrado en
  la 025. Las 3 apps piden columnas explicitas (ya no hay `select=*` sobre
  elders ni avisos) y la palabra se lee con
  `lazarillo_secret_family_words()` solo si eres admin de la familia o el
  device de ese mayor; un viewer recibe `{}`. Tambien salen del select
  `profile_chosen_by`/`consent_by`. Residual declarado:
  `elders.device_user_id` sigue legible por la familia (uid sin
  credencial; los ensayos de canje lo leen con sesion de usuario).
- ~~El device podia insertar un aviso ya acusado/resuelto o con el
  escalado manipulado~~: cerrado en la 025 (insert por columnas, solo lo
  que produce el motor; acuse/resolucion/escalado los pone la BD o la
  familia). La subida del kiosco pasa a `ignore-duplicates`: la tabla es
  append-only y `merge-duplicates` exigia un UPDATE que no existe, asi que
  el reintento idempotente habria fallado en un Supabase real.
- El escalado ahora arranca en BD (025): un `abrir` CRITICO/AVISO nace con
  `next_escalation_at` a +2/+15 min; resolver del motor o acusar un AVISO
  lo detiene, acusar un CRITICO no (hace falta voy/llamo). Sigue sin haber
  proceso servidor desplegado que reclame vencidos: eso es despliegue.
- `push-dispatch` (tras flag, apagado por defecto): un usuario solo
  dispara avisos si es el device de ese mayor o admin de su familia (un
  viewer ya no puede mandar un CRITICO falso a la familia); nivel/accion
  son enums cerrados, texto/titulo con tope, `data` minimizada y limite
  de 10 envios/min por llamante+mayor. Probado con fetch simulado.
- Privacidad mayor/familia, decisiones de producto declaradas (no
  cerradas por codigo): un viewer ve contactos con telefono, geocercas y
  telemetria con GPS del mayor. Es el sentido de la app Familia, pero
  exige consentimiento informado del mayor (existe `consent_at`) y poder
  revocar el rol viewer; si una familia quiere un viewer sin GPS, hace
  falta un rol nuevo, decision de Nicolas.
- Canal webhook/ntfy del kiosco: el tema ntfy es un secreto de facto en
  un servicio publico. Debe ser largo y aleatorio (no `lazarillo-<nombre>`)
  y el texto del aviso viaja a ese tercero; para datos de salud se
  recomienda webhook propio. Sin configurar, no sale nada.

### Invitaciones, códigos y seed

| Elemento | Estado | Hueco |
|---|---|---|
| Código de familia 001 | 8 hex al crear en 001; la 012/015 lo suben a 32 hex | El seed `LAZARILLO01` lo rota la 015 (32 hex, caduca 90 días) |
| Código nuevo 012 | 32 hex, caduca a 90 días; rotación solo admin | Códigos pre-012 sin caducidad hasta rotar |
| Unión 009/012 | Case-insensitive; cuotas 5 familias/usuario, 20 miembros/familia, 20 elders/familia | ~~Códigos visibles a viewer/device~~: cerrado en la 024 (columna fuera de la API; `family_state` solo lo da a admin) |
| Rate limit 012 + Edge Functions | 20 uniones/h y 10 claims/h; las Edge Functions cuentan también los fallos (015) | Carrera entre peticiones simultáneas: puede saltarse el límite por uno |
| Salvaguardas 012 | Salir de familia y borrar familia; el último admin no puede salir | Carreras posibles entre dos admins o dos claims; no hay bloqueo explícito |
| Borrado/exportación 012+015 | `lazarillo_delete_family`, `lazarillo_export_my_data`, `lazarillo_delete_my_data` | No borra el usuario Auth (exige `service_role` en servidor) |

### Storage 013: fotos de contactos

- Bucket privado `contact-photos`, límite 512 KB, solo `image/jpeg`,
  `image/png` y `image/webp`. Ruta `<elder_id>/<contact_id>-<marca>.jpg`.
- Lectura: cualquier miembro de la familia del elder, incluido `device`
  (el kiosk descarga las fotos). Escritura/update/delete: solo `admin` de esa
  familia. `anon` no tiene políticas.
- El primer segmento de la ruta decide el permiso; la app valida que la ruta
  sea de su propio elder y el kiosk rechaza rutas con `..`, absolutas o de
  otra carpeta.
- **Estado**: DISEÑO + test SQL local con esquema `storage` SIMULADO. NO
  PROBADO contra un Supabase real. Nada en la base liga `photo_url` con el
  objeto real: si se borra el objeto o se guarda una ruta sin subir la foto,
  el kiosk debe tratar la descarga fallida como “sin foto”. Desde la 029 los
  huérfanos (borrar contacto, cambiar foto, borrar familia, objetos sin
  referencia) entran en la cola `elder_photo_orphans`: un admin o
  `service_role` los lista (`lazarillo_photo_orphans()`), los borra por la
  Storage API y confirma (`lazarillo_photo_orphan_done()`). Desde la 030
  el cliente es la Edge Function `retention-worker` (service_role, tras
  flag `PHOTO_ORPHAN_DRAIN`, apagado por defecto): lista, borra por la
  Storage API, confirma, y si Storage falla registra el intento
  (`lazarillo_photo_orphan_failed()`, intentos/error en la cola). La lista
  excluye rutas que un contacto ha vuelto a referenciar. Sin desplegar ni
  programar en un Supabase real todavía.

### Edge Function `emtusa-bus` (014)

- Proxy de la API pública de EMTUSA. Verifica el token de usuario de Supabase
  antes de responder; las credenciales EMTUSA viven en secrets del servidor y
  viajan en el body del login, no en la URL.
- Sin `EMTUSA_USER`/`EMTUSA_PASS`, responde llegadas simuladas con
  `simulado:true`; el kiosk las etiqueta como SIMULADO y nunca las presenta
  como reales.
- Caché de token y caché negativa de login (60 s); no hay prueba contra la
  API real ni despliegue. Coste €0 si se usa el plan gratuito.

### Keystore y Keychain

- Android: `SecretCrypto` usa AES/GCM con clave del AndroidKeyStore. Si el
  keystore no está disponible (tests host o dispositivo sin proveedor),
  devuelve el texto plano como fallback declarado; no se ha probado en un
  móvil real.
- iOS: `Keychain.swift` guarda contraseña y tokens con
  `AfterFirstUnlockThisDeviceOnly`; migra valores antiguos de `UserDefaults`.
  Sin compilar ni ejecutar aquí.
- La contraseña ya no se precarga en los campos de login (Android antes;
  iOS desde la 029, en blanco usa la guardada solo con el mismo email).

### GDPR y borrado

- Exportación y borrado de datos propios existen desde la 015 y la 029 los
  completa: la exportación incluye avisos caducados, confirmaciones, volumen
  y metadatos (nunca el valor) de los tokens push propios; el borrado quita
  los tokens push y encola las fotos de la familia borrada como huérfanos.
  Borrar el usuario Auth sigue exigiendo `service_role` en servidor.
- Viewer sin GPS tras flag (029): `elders.viewer_can_see_gps` (defecto true,
  comportamiento anterior) en false quita telemetría/geocercas al viewer y
  las coordenadas de su exportación. Residual: `band_state.room` (interior)
  sigue visible para viewer.
- Anon cerrado del todo (029): barrido de políticas `pilot_*` de la 002 y de
  grants a `anon`/`public` en todo `public`, defaults revocados.
- Retención definida en la 030 tras flag `DATA_RETENTION_ENABLED`
  (apagado; `RETENTION_DRY_RUN=1` solo cuenta): avisos terminales 365 d
  (un CRÍTICO sin confirmar o con escalado pendiente no caduca), banda,
  caducados, volumen y tokens push sin refrescar 180 d, TV terminal e
  intentos de unión/vinculación 90 d, acuses de agenda 365 d y
  coordenadas de telemetría de más de 180 d limpias. Plazos propuestos:
  aprobarlos y encender el flag es decisión de Nicolás/familia antes de
  usuarios reales.

## Auth del servicio local y del broker

**Servicio (loopback):** tokens `lzr_<hex>` por principal con rol (`admin`,
`operador`, `lectura`, `dispositivo`). El operador recibe el token una vez;
en disco solo su SHA-256. Cada operación pasa por `authorize(token, acción)`.
Implementado en `Indoor-UWB/security/auth.py` y consumido por el servicio
local SIMULADO; el despliegue real sigue pendiente.

**Broker:** Mosquitto local con TLS + `password_file` + `acl_file`
(`Indoor-UWB/security/mosquitto/*.example`, generados por `mqtt_acl.py`).
Denegación por defecto; cada tag solo escribe `uwb/tag/<id>/{status,diag}`;
el puente lee telemetría y escribe `lazarillo/#` y `homeassistant/#`; HA solo
lee `lazarillo/#`; el servicio en vivo usa el principal `servicio` (solo
lectura de su suscripción). Las contraseñas se generan con `auth.mint_token` y se
meten con `mosquitto_passwd` en la máquina destino. **NO PROBADO**: falta
validar la config contra el Mosquitto real con autorización de Nico.

**Cliente MQTT del servicio (opt-in, tras configuración segura):**
`mqtt.auth {username, secret}` + `mqtt.tls {ca_file, server_hostname}` en la
config de servicio (ejemplo: `Indoor-UWB/service/examples/service.secure.example.json`).
La contraseña nunca va en la config: `secret` es el nombre del secreto fuera
del repo (`secretos.load_secret`: env `LAZARILLO_*` o fichero 0600). TLS
verifica CA y hostname siempre (sin modo inseguro); auth sin TLS se rechaza
salvo `allow_plaintext_loopback: true` explícito; en modo `sim` auth/tls se
rechazan para no fingir seguridad sobre un broker en proceso. Sin configurar,
el comportamiento histórico de simulación no cambia. MEDIDO en loopback
contra broker de prueba con CA local de ensayo; contra Mosquitto real, no.

**Nodos CSI UDP (opt-in):** `udp.auth {required: true, node_secrets: {<nodo>:
<nombre-de-secreto>}}`. Con claves configuradas, `Consumer.ingest_udp` solo
acepta el sobre firmado de 48B (trama de 32B + HMAC-SHA256 truncado a 16B,
dominio propio, clave ≥32 caracteres por nodo; `csi_wire.sign/verify_edge_vitals`)
y sigue exigiendo la IP de la allowlist; la trama legacy sin firmar se
rechaza. Sin `udp.auth`, simulación/replay aceptan la trama de 32B como
siempre. El firmware ESP32 CSI ya firma el mismo sobre
(`main/csi_auth.c`, espejo byte a byte de `csi_wire.py` con vector dorado
compartido en ambos tests): la clave se aprovisiona por USB con
`provision.py --csi-auth-key-file` a NVS `security/csi_auth_key` (32–128
caracteres ASCII imprimibles, el mismo secreto que el servicio carga
fuera del repo; nunca se cachea en el estado del provisionador y hay que
re-suministrarla en cada reescritura de NVS o borrarla con
`--clear-csi-auth-key`). Sin clave en el nodo, vitals legacy de 32B;
con clave válida, solo el sobre firmado de 48B (el paquete fusionado
mmWave sin firmar se suprime en ese modo); con clave presente pero
inválida, el nodo **no envía vitals** — nunca degrada en silencio a sin
firmar. Orden de encendido: aprovisionar la clave en el nodo y el mismo
secreto en el servicio, y solo entonces activar `udp.auth`; al revés, el
nodo queda fuera (fail-closed deliberado). Compilado y probado en host;
en placa real, NO PROBADO. La CSI sigue sin autoridad de alarma con o
sin auth.

## Política de secretos

1. Un secreto entra al sistema solo por variable de entorno `LAZARILLO_*` o
   por fichero 0600 en un directorio fuera del repo (p. ej. `/etc/lazarillo/`).
   `secretos.load_secret` rechaza rutas dentro del repo, symlinks y permisos
   más abiertos que 0600.
2. Ningún secreto se commitea. El escáner (`python3
   Indoor-UWB/security/secretos.py [ruta]`) busca claves privadas PEM, tokens
   GitHub/Slack/Google/AWS y asignaciones `password|secret|token|api_key =
   <literal>`. Es **heurístico**: un hallazgo exige rotar o documentar un
   falso positivo en `.lazarillo-secrets-allow` con motivo; “sin hallazgos” no
   prueba ausencia. Ya corre en `ci.yml` (job `secret-scan`) y en el smoke de
   Windows; hoy no hay check verde por el fallo de Actions.
3. Si un secreto toca el repo: se considera comprometido → rotación, no solo
   borrado del commit (el historial lo conserva; ya pasó con la wifi del tag y
   se rotó).
4. Rotación: nuevo token con `mint_token`, retirar la línea vieja del store,
   reiniciar el servicio. Pendiente de ensayar en despliegue real.
5. En la nube: `service_role` nunca en apps ni en el repo; las claves de
   EMTUSA van en secrets de Supabase; la `anon` se considera pública.

## Política de releases y firmas

1. **Versionado:** semver `vX.Y.Z`. El código del producto aún es pre-1.0;
   los tags de release solo se crean cuando el piloto consolida.
2. **Tag firmado:** `git tag -s vX.Y.Z` (GPG o SSH de Nico). Los tags sin
   firma no son releases. Verificación: `git tag -v vX.Y.Z`.
3. **Artefactos:** cada release adjunta `SHA256SUMS` generado con
   `Indoor-UWB/security/checksums.py write` y el fichero de sumas firmado.
4. **SBOM:** cada release adjunta el SBOM regenerado: `python3
   Indoor-UWB/security/sbom.py --revision vX.Y.Z --out
   lazarillo-sbom.cdx.json`. Las versiones son DECLARADAS en manifiestos, no
   resueltas (SIMULADO).
5. **Procedencia de firmware:** ningún binario de firmware se copia de
   terceros sin licencia clara y build propia reproducible.
6. **Rollback:** release anterior verificable por el mismo mecanismo (tag
   firmado + sumas). Sin imágenes rollback guardadas por defecto.

## Pendiente honesto

- Validar Mosquitto real, rotación real y ceremonia de firma real: requiere
  la máquina de Nico y su autorización.
- CI: los workflows existen (incluido `secret-scan` y los bancos Android,
  iOS, Supabase y UWB), pero Actions no arranca desde el 8-dic; no hay
  evidencia de check. No se afirma que los tests nuevos pasen.
- Análisis de CVEs sobre el SBOM: sin red aquí; hacerlo en la máquina con
  acceso cuando exista release.
- Nube real: desplegar 001-030, probar Auth/RLS/Storage/Edge en un proyecto
  real, desplegar/programar `retention-worker` y aprobar los plazos de
  retención de la 030 (tras flag apagado: sin aprobarlos no se borra nada
  por defecto; primer paso, un dry-run y mirar los conteos).
- Aviso real a personas: canal construido tras flag `PUSH_REAL_CHANNEL`
  (apagado) + sondeo Familia; encenderlo para una familia piloto es
  decision de Nicolas con onboarding (docs/CANAL-AVISO-REAL.md). Sin
  movil/Supabase reales sigue sin medirse la entrega.
- Rol SMS del escudo: `provision_phone.sh` lo pide como best effort; sin
  `ROLE_SMS` el filtro puede no ver todos los SMS. Es un P0 de producto, no
  una frontera de la nube.
