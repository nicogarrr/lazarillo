# Integración de LazarilloOS en Lazarillo

Contenido añadido por la PR de integración (rama `integracion/lazarilloos`).
No borra ni mueve nada de lo existente: solo añade `apps/`, `supabase/` y
`docs/` nuevos.

## Estado a 2026-12-09 (HEAD `22852e00`)

Resumen ejecutivo del árbol fusionado. Documentos hermanos:
[ESTADO-2026-12.md](docs/ESTADO-2026-12.md), [ROADMAP.md](docs/ROADMAP.md),
[MERCADO.md](docs/MERCADO.md) (no se duplica aquí),
[PRODUCTO_ESTADO.md](docs/PRODUCTO_ESTADO.md) (mapa de evidencia y huecos
P0/P1/P2) y [SEGURIDAD.md](docs/SEGURIDAD.md) (modelo de amenazas y nube).
Arquitectura: [ARQUITECTURA-LAZARILLOOS.md](docs/ARQUITECTURA-LAZARILLOOS.md).

Conteos actuales: **274 `@Test` Java** (228 app del mayor + 46 Familia
Android), **6 XCTest iOS** escritos y no ejecutados, **635 funciones test
Python**, **131 `#[test]` Rust** (22 solver + 109 vitals), **12 ficheros SQL**
y migraciones **001-016**. Son conteos/estado: no se afirma que las suites
nuevas pasen.

| Novedad | Estado |
|---|---|
| 011 device por mayor | `lazarillo_is_elder_device`; MEDIDO en Postgres local, con huecos P0 de identidad |
| 012 invitaciones | Código 32 hex/90 días, cuotas, rate limit, salir/borrar familia; rate limit solo cuenta completados |
| 013 fotos de contacto | Bucket privado 512 KB; DISEÑO + esquema Storage simulado, no probado en Supabase real |
| 014 bus EMTUSA | Paradas por elder + Edge Function; SIMULADO si faltan secrets, no desplegado |
| SOS con cancelación | Doble toque y guarda de llamada; MEDIDO tests host, sin móvil real |
| Caídas / teleasistencia / llamada-alarma / fence | CANDIDATO, etiqueta simbólica y aviso local; SIMULADO |
| iOS | 5 pestañas, avisos, Keychain y descubrimiento; **SIN COMPILAR** aquí |
| CI | 4 workflows definidos, Actions con `startup_failure`/BuildFailed desde el 8-dic |
| Visión v2 (8-dic) | Tres piezas: móvil (código), pastilla y casa (solo **DISEÑO**, sin hardware) |

## Visión de producto y límites

La propuesta Lazarillo + LazarilloOS v2 (8-dic-2026) describe tres piezas. Este
repo implementa la 1; la 2 y la 3 son solo **DISEÑO**, sin hardware.

| Pieza | Qué es | Estado |
|---|---|---|
| 1. Móvil Android kiosco LazarilloOS | Perfiles Esencial/Medio/Avanzado, AYUDA/SOS y familia | Implementado en código; **NO PROBADO** en móvil real |
| 2. Pastilla colgante | SOS, LSM6DSOX, BMP390, DW3000, vibración/pitido, carga magnética; caída por impacto + pérdida de altura > 60 cm + posición tumbada; pre-alarma 25 s cancelable | **DISEÑO**; sin hardware |
| 3. Casa | 3-5 balizas UWB, radar de presencia en baño/dormitorio, sensores de puerta, tablet de 10 pulgadas fija/hub y altavoz opcional | **DISEÑO**; sin hardware |

La app Familia es transversal: hoy lee avisos **SIMULADOS**; la cascada con
«Me encargo» (acuse y resolución) es **DISEÑO** y no hay canal real ni push.

| Fase | Alcance |
|---|---|
| 0 | Medir la placa |
| 1 | Alcance/estancia |
| 2 | 3D + barómetro |
| 3 | Pastilla y fiabilidad |
| 4 | Piloto familiar |
| 5 | Exterior; 112 automático en Fase 6 |

Hasta la Fase 4 no hay nada instalable en una casa con un mayor; el 112
automático está apagado hasta la Fase 6.

**Límites declarados**: no es producto sanitario, no es central de 24 h, no
sustituye al 112, no promete ahorro ni autonomía concreta, no detecta todas
las caídas, no hace llamada automática al 112 antes de la Fase 6, no es para
demencia sin supervisión, no está disponible, no tiene precio de venta y no se
ha probado con mayores.

Estado de software a HEAD `22852e00`: **274 `@Test` Java** (228 app del mayor
+ 46 Familia Android), **6 XCTest iOS** escritos y no ejecutados, migraciones
**001-016** con RLS, device por mayor, invitaciones, fotos y bus EMTUSA;
avisos **SIMULADOS** sin push, iOS **SIN COMPILAR** y CI en
`startup_failure`. Detalle y arquitectura:
[ARQUITECTURA-LAZARILLOOS.md](docs/ARQUITECTURA-LAZARILLOOS.md). Contexto:
[MERCADO.md](docs/MERCADO.md), [ROADMAP.md](docs/ROADMAP.md) y
[ESTADO-2026-12.md](docs/ESTADO-2026-12.md).

## Artefactos de hardware, simulación y salud (2026-12)

Se añaden artefactos que no cambian el estado del producto: siguen sin
hardware construido, sin certificación, sin validación clínica y con el 112
automático apagado. [hardware/](hardware/) reúne CAD 3D paramétrico, BOM,
impresión, montaje, pruebas, antena, IP67 y certificación (**DISEÑO**);
[Indoor-UWB/tests/sim/houses/](Indoor-UWB/tests/sim/houses/) contiene pisos
españoles sintéticos CC0 para el túnel (**SIMULADO**); y
[TUNEL_VIENTO.md](docs/TUNEL_VIENTO.md), [SALUD.md](docs/SALUD.md) y
[EMERGENCIAS-112.md](docs/EMERGENCIAS-112.md) describen la validación
simulada, la frontera bienestar/MDR y los límites del 112 (**DISEÑO**). El kit
3D y el producto montado, con sus costes y obligaciones, se detallan en
[MERCADO.md](docs/MERCADO.md) §8; no se duplican aquí. La app normal solo
puede abrir el marcador del 112: la llamada automática exige OEM/sistema,
certificación y Fase 6.

## Contenido

- `apps/lazarilloos/` — app Android del móvil del mayor (con tests Robolectric),
  más `scripts/` de aprovisionamiento y `.env.example` (plantilla sin secretos).
- `apps/familia-android/` — app Android de la familia (con tests).
- `apps/familia-ios/` — app iPhone de la familia.
- `supabase/migrations/` + `supabase/tests/` — esquema multi-familia 001-016
  (device por mayor, invitaciones, fotos y bus) y su banco de pruebas con
  Postgres local.
- `supabase/functions/emtusa-bus/` — Edge Function de paradas EMTUSA.
- `docs/ARQUITECTURA-LAZARILLOOS.md` — cómo encaja con Indoor-UWB.
- `docs/PERFILES-SIMPLIFICACION.md` — perfiles Esencial/Medio/Avanzado (v2.5).
- `docs/MARCA.md` — decisión de marca LazarilloOS y su única fuente.
- `docs/MAPEO-CONTRATOS-ALERTAS.md` — correspondencia policy.py ↔ AlertEngine.
- `LICENSE.apps` — licencia MIT del repositorio de origen; hay que conservarla.

## Origen y licencia

Copiado del repositorio de origen (MIT; atribución completa en NOTICE) con las mejoras
1-6 pedidas por Nico (botón AYUDA siempre visible, Auth+RLS, esquema de
pulsera + tele, módulo BLE + simulador, escalado de alertas, pantalla de
estado familia, subida del log de alertas, perfil 112 simultáneo opt-in y
reglas de bienestar de baño). El historial de las mejoras se conserva en el
repo `lazarillo` (bundle git entregado aparte).

**No se incluyen** (decisión reversible): el sitio web de promoción del repo
de origen (`docs/` de repositorio de origen: index.html, vídeo, badges), sus
plantillas de issues, su `backend/waitlist/` y los keystores locales de firma
(que el repo de origen tiene en .gitignore; cada quien genera los suyos con
build.sh).

## Apps de la familia dentro del kiosk (9 dic 2026)

La lista del kiosk LockTask ya NO es fija: `KioskPackages.resolve()` la calcula
como base del sistema + `extra_apps` de la familia (profile_overrides) -
DENIED. Con eso:

- **Facebook arreglado**: estaba en `extra_apps` del perfil Avanzado pero fuera
  del kiosk y oculta como bloatware, así que su fila de "Más apps" no la
  abría. Ahora lo que la familia permite se desoculta y se abre
  (`reconcileHiddenApps`), y lo que la familia quita se vuelve a ocultar.
- **Play Store y las puertas de escape nunca entran en el kiosk**
  (`KioskPackages.DENIED`: com.android.vending, Ajustes, instaladores de APK y
  launchers OEM), aunque la familia las añada por error: con la tienda o los
  ajustes abiertos el blindaje deja de valer. "Más apps" es para apps del día
  a día, no para el sistema.
- El móvil aplica la lista nueva en cuanto sincroniza (`FamilySyncClient`
  llama a `enforceKioskShield` tras aplicar overrides).

## Cuenta Google y apps de España (Cl@ve, tarjeta sanitaria)

Diseño (9 dic 2026, petición de Nico y del hilo del autor de LazarilloOS):

- `dpm set-device-owner` exige **0 cuentas** en el móvil [leído:
  github.com/googlesamples/android-testdpc/issues/48 y documentación de
  Android Enterprise]. La cuenta se añade **después** de aprovisionar, lo que
  Android permite si el DPC no aplica `DISALLOW_MODIFY_ACCOUNTS` (LazarilloOS no
  la aplica, y hay test que lo garantiza) [leído:
  android.googlesource.com b6c0ce4 y docs de UserManager].
- Flujo acotado e implementado: ventana de mantenimiento (4 s sobre la hora)
  + `scripts/add_google_account.sh` (comprueba Device Owner y la restricción
  y abre Ajustes > Añadir cuenta) + instalar las apps desde Play Store dentro
  de la ventana + permitir sus paquetes en `extra_apps` desde LazarilloOS
  Familia. Override opcional por perfil: `"google_account": true` documenta en
  elders.profile_overrides que la familia activó este flujo.
- Play Store sigue FUERA del kiosk siempre (ver sección anterior) y
  `DISALLOW_INSTALL_UNKNOWN_SOURCES` sigue activa: fuera de Play Store no se
  instala nada salvo por cable con `provision_phone.sh`.
- Riesgos aceptados al añadir la cuenta: sincronización de contactos/fotos de
  Google si se activa, y avisos de Google en la ventana de mantenimiento. Se
  recomienda una cuenta dedicada del mayor gestionada por la familia.
- Instalación por cable alternativa para apps con descarga oficial directa
  (patrón WhatsApp): `provision_phone.sh` generaliza
  `install_verified_apk` (SHA-256 del certificado, sin excepciones: sin
  apksigner no se instala) y lee `vendor/extra_apps.tsv`, configurable por
  familia. El repo NO trae hashes ni paquetes de terceros; ver
  `vendor/extra_apps.example.tsv`.
- **[sin verificar]**: que Cl@ve PIN y la tarjeta sanitaria funcionen sin
  Google Play Services, y el flujo completo de añadir la cuenta con el kiosk
  activo. Solo se prueba en un móvil real.

## Lo que más "se desconfigura" a los mayores (hilo del autor, 9 dic 2026)

- **Volumen de llamadas**: ya estaba [leído]: `Ui.blockVolumeKeys` se traga
  los botones laterales en las pantallas de LazarilloOS y
  `LazarilloCoreService.enforceSafeState` sube todos los canales (incluido voz de
  llamada) al máximo si bajan. Ahora con test (`VolumeKeyBlockTest`).
- **Modo avión**: ya estaba bloqueado (`DISALLOW_AIRPLANE_MODE`). Ahora con
  test (`DeviceAdminPolicyTest`).
- **Datos móviles**: pendiente en upstream; implementado con la restricción
  DPC `DISALLOW_CONFIG_MOBILE_NETWORKS` (el mayor no puede apagar datos ni
  tocar la red móvil; el Device Owner sí). Con test. [sin verificar] en
  móvil real.
- **Segundo toque de confirmación**: nuevo override por perfil
  `"confirm_tap": true` (apagado por defecto): abrir una app desde una ficha
  pide un segundo toque dentro de 5 s, con aviso en pantalla y en voz alta.
  Va ENCIMA del antirrebote (launchDebounceMs 900/600/300 ms según perfil) y
  AYUDA/SOS mantiene su propia confirmación de 30 s. [sin verificar] la
  interacción real en móvil; la lógica de perfil tiene test.

## Enlace familia ⇄ LazarilloOS desde la app (9 dic 2026, migración 008)

Petición de Nico: «que las familias puedan estar enlazadas con LazarilloOS,
ya sea desde Android como desde iPhone». Antes el alta era SQL a mano;
migración 004 ya tenía `lazarillo_create_family()` / `lazarillo_join_family()` pero
ninguna app las llamaba, y la app de iPhone ni siquiera llevaba login (mandaba
la anon key como Bearer: contra una nube con RLS no veía nada).

Flujo resultante, igual en las dos apps (botón «Familia y LazarilloOS» en los
ajustes de la nube):

1. **Cuenta**: crear cuenta (signup de Supabase Auth) o entrar con email y
   contraseña. iPhone gana aquí su `bearerToken()` (login + refresh, espejo
   del `SupabaseAuth` de Android).
2. **Familia**: «Crear mi familia» (quedas admin) o «Unirme con un código»
   (quedas viewer). El código lo ve quien ya está dentro, en cualquiera de
   las dos plataformas.
3. **Alta del mayor** (solo admin): nombre (+ edad) → `lazarillo_add_elder`
   crea la ficha y el SERVIDOR genera el id (nombre normalizado + sufijo
   aleatorio corto; elders.id es PK global y un id elegido por el cliente
   chocaría entre familias, delataría ids ajenos y permitiría reservarlos).
   Ese id va en `LAZARILLO_ELDER_ID` del `.env` al provisionar su LazarilloOS
   por USB (`provision_phone.sh` + `connect_cloud.sh`). En cuanto el móvil
   conecta, aparece en la app.

Backend: migración 008 (`lazarillo_family_state()` + `lazarillo_add_elder()`,
security definer, solo `authenticated`) y su test SQL. Apps: lógica pura
compartida como espejo (`FamilyLinkCore.java` con tests de host /
`FamilyLinkText` en Swift) y las vistas `FamilyLinkDialog` / `FamilyLinkView`.

## Escudo anti-estafa con aviso a la familia (9 dic 2026)

El móvil del mayor ya bloqueaba solo (firewall de llamadas a desconocidos,
anti-smishing de SMS, banco bloqueado durante llamadas). Ahora además:

- **Todo bloqueo del escudo llega a la familia** por `elder_alert_messages`
  (migración 006): SMS con enlace de desconocido tirado, llamada de
  desconocido rechazada e intento de abrir app durante una llamada. Van por
  el AlertEngine como aviso PUNTUAL VIGILANCIA a familia-1 (sin alerta
  abierta: cada bloqueo es una señal que la familia debe poder ver
  repetirse; auditoría 9 dic, D1), con marca `[Lazarillo SIMULADO]` mientras
  el canal no esté autorizado, certeza NOT_INFERRED (el móvil no decide qué
  es estafa: informa de que su escudo actuó) y ventana anti-tormenta de 4 h
  por tipo y persona (`escudoCooldownS`, SUPUESTO a calibrar); los avisos
  silenciados por la ventana se cuentan y el siguiente aviso lleva el
  recuento ("Desde el último aviso de este tipo hubo N más", D1b). El
  nombre en los textos es el del provisionamiento USB (`elder_name`), nunca
  "persona sin identificar" (D3). OJO, cambio de comportamiento declarado
  (D3, 9 dic): ese tag/nombre aplica a TODAS las alertas del móvil —SOS,
  pulsera, bienestar y escudo—, no solo a las del escudo, y
  `setElderProfile` re-aplica la identidad aunque el motor ya estuviera
  creado.
- **Bloqueo de apps en llamada generalizado**: antes solo el banco; ahora
  con una llamada activa no se abre NINGUNA app externa, ni desde Home ni
  desde "Más apps" (pauta típica de la estafa guiada: "abra su app mientras
  hablamos"). Las pantallas internas del kiosk (Llamar, Avisos,
  Recordatorios, Familia) siguen disponibles y AYUDA nunca se bloquea.
- Lógica pura testable en `ScamShieldCore` (`bloquearApertura`); hooks en
  `NoticeCenter`, `LazarilloCallScreeningService`, `HomeActivity` y
  `MoreAppsActivity`. `reportar` NUNCA lanza: un fallo al registrar no
  puede tumbar el filtro que avisa.
- Deuda (D4, declarada): la cola del AlertEngine vive en MEMORIA; los
  avisos llegan a `elder_alert_messages` solo cuando `FamilySyncClient`
  sincroniza (cada pocos minutos con el móvil encendido y nube configurada).
  Si el móvil se apaga antes de sincronizar, los avisos en cola se pierden.
  Aceptado de momento: el bloqueo local (SMS/llamada/app) es inmediato y no
  depende de la nube; el aviso es informativo.
- Deuda: la app de la familia aún no tiene pantalla que lea
  `elder_alert_messages` (lector en construcción, parche aparte); de
  momento el aviso queda en la tabla que ya sube `FamilySyncClient`.

## Lector de avisos en la app de la familia (9 dic 2026, Android)

Nueva pestaña "Avisos" en la app Familia Android: lee `elder_alert_messages`
(migración 006) dentro del `refresh()` habitual (más recientes primero,
límite 50) y los pinta tal cual llegan: nivel con distintivo de color
(INFO gris, VIGILANCIA azul, AVISO ámbar, CRITICO rojo), fecha corta y el
texto con su marca `[Lazarillo SIMULADO]` visible — la familia debe verla
mientras el canal real no esté autorizado. La fecha corta convierte el
`occurred_at` (UTC) a la hora LOCAL del dispositivo de la familia: mostrar
la hora UTC tal cual daría un desfase de 1-2 h en avisos de seguridad
(auditoría 9 dic). Una nube sin la 006 responde 404 y el refresco no se
rompe (mismo criterio que la pulsera con la 005). OJO, comportamiento
correcto que puede sorprender: una llamada ANÓNIMA (sin sesión) a la tabla
da 401/403, no 404; en ese caso el refresco mostrará "HTTP 401 al leer
los avisos". Es lo esperado mientras la app no lleve sesión: la 006 solo
deja leer a la familia autenticada. Parseo puro en `AlertsCore` (tests
JVM). iPhone: el lector está implementado en `AlertsTab.swift` (misma tabla
006) y tiene 6 XCTest escritos, pero aquí no hay Xcode/toolchain Swift:
compilación y ejecución quedan **SIN COMPILAR / NO EJECUTADAS**.

## SOS honesto y llamada real (C1, 9 dic 2026)

La pantalla AYUDA ya no promete lo que no hay: dice "Esto es una PRUEBA:
todavía NO avisa a nadie" al abrirse, "Perfecto. No hemos avisado a nadie"
al cancelar y "Anotado... NO hemos avisado a nadie. Llama tú ahora" tras
NECESITO AYUDA (voz incluida). Los contentDescription que lee TalkBack
tampoco prometen aviso ("Estoy bien, no necesito ayuda" / "Necesito
ayuda, queda anotado y luego puedes llamar"). Mientras el canal de aviso
real no exista, ninguna pantalla puede decir "avisamos a tu familia".
Comportamiento conocido y aceptado (auditoría 9 dic): la palabra PRUEBA
aparece también cuando el mayor pide ayuda de verdad; desaparecerá cuando
exista el canal real.

Salida real añadida: botones siempre visibles "LLAMAR A MI FAMILIA" (primer
contacto con teléfono; si no hay, lo dice y pide añadirlo desde la app de
familia) y "LLAMAR AL 112". OJO: son llamadas normales que hace el propio
mayor con un toque (como desde su marcador); NO son el aviso automático al
112, que sigue SIMULADO y APAGADO pendiente de verificación legal.

## Alta del usuario device del LazarilloOS (C4, 9 dic 2026, migración 010)

El hueco que quedaba del flujo 008: la 004 exige que el móvil del mayor
entre con un usuario Auth de rol 'device', pero nada creaba ese usuario ni
lo metía en la familia — el provisionado USB no podía conectar (RLS daba
vacío/401) y connect_cloud.sh comprobaba con la clave ANON antes de entrar
y, al fallar, invitaba a parar en la 003 (las políticas abiertas del
piloto: la clave anon leía y escribía TODA la base). Cerrado:

- **Migración 010** (`lazarillo_device_invite` + `lazarillo_claim_device`): el
  admin genera un código de UN SOLO USO (12 hex, caduca a las 24 h) para
  su mayor; el usuario Auth recién creado del móvil lo canjea y entra en
  family_members con rol 'device'. El código vive en
  `public.elder_device_claims`, tabla SIN grants ni policies para
  anon/authenticated: solo la tocan las funciones security definer
  (auditoría 9 dic, D1: en `elders` un viewer lo leía en claro por el
  SELECT de la 004 y se hacía pasar por el móvil — reproducido). Al
  canjear, el device ANTERIOR sale de family_members (R2) y el error es
  GENÉRICO ("código no válido o ya usado": no oráculo de ids ni códigos).
  Sin contador de intentos: el rollback del savepoint de plpgsql lo
  desharía al capturar la excepción [medido]; la defensa es 48 bits + un
  solo uso + caducidad. `lazarillo_family_state` trae `device_linked` por
  mayor y el código pendiente SOLO al admin. Asserts nuevos en el sim de
  Postgres [medido], incluido "viewer no lee el código ni por la tabla".
- **connect_cloud.sh rehecho**: si .env no trae credenciales de device,
  CREA el usuario Auth (signup con la clave anon) y las guarda en .env;
  entra con ESA sesión y comprueba el elder con el token del device, nunca
  con la anon; si el elder no es visible y hay
  LAZARILLO_DEVICE_CLAIM_CODE, canjea el código a través de la Edge Function
  `device-claim` (10 intentos/hora); no llama a la RPC directamente para no
  saltarse ese límite. Los mensajes ya no mencionan la 003: el camino
  soportado es el código de vinculación.
- El código se ve en la app de familia (C4b, 9 dic): el admin lo genera y
  lo muestra para su mayor sin tocar SQL a mano. Ojo: el servidor puede
  devolver un código ya caducado (caduca a las 24 h) y la app lo muestra
  tal cual [leído: migración 010, el listado no filtra por caducidad].
- [sin verificar] contra un Supabase real: el signup del usuario device y
  el canje van ensayados en Postgres local + revisión de la API de GoTrue,
  no contra un proyecto vivo.

## Provisionamiento: un solo .env y rutas reales (C5, 9 dic 2026)

Las rutas de los scripts ya cuadran con el árbol: el APK es
`apps/lazarilloos/lazarilloos.apk` (lo genera `apps/lazarilloos/build.sh`, no un
`android/build.sh` que no existe) y el `.env` canónico es
`apps/lazarilloos/.env` para TODO (firma del APK y nube). Antes build.sh
leía y escribía `apps/.env` y connect_cloud.sh `apps/lazarilloos/.env`:
dos archivos divergentes; si la contraseña de firma estaba en la ruta
antigua, build.sh la migra al `.env` canónico avisando por pantalla. La
sección "Conectar la nube" que los scripts citan ahora existe de verdad
en README.md, y `.env` entra en .gitignore (la contraseña del usuario
device se escribe ahí en claro; auditoría 9 dic, R4).

El flujo real de instalación y las alternativas sin ordenador están en
[docs/INSTALACION-SIN-ORDENADOR.md](docs/INSTALACION-SIN-ORDENADOR.md); el
payload de QR y el DPC que falta, en
[docs/QR-PROVISIONING.md](docs/QR-PROVISIONING.md).

## El motor de alertas avanza siempre y sobrevive al reinicio (C3, 9 dic 2026)

Dos huecos de la revisión, cerrados:

- **Tick en segundo plano**: el AlertEngine solo avanzaba mientras la
  pantalla AYUDA estaba abierta (tick de 1 s); un SOS con la pantalla
  apagada nunca escalaba a familia 2. Ahora `LazarilloCoreService` (que ya
  corre siempre como servicio en primer plano del kiosk) hace
  `AlertCenter.tick` en su ciclo de 30 s: el escalado AVISO/CRITICO y los
  avisos puntuales avanzan aunque el mayor no toque el móvil. Con la
  pantalla abierta, ella sigue con su tick de 1 s (resolución fina del
  countdown); 30 s basta para el escalado. Nunca lanza: un fallo del
  motor no puede tumbar las guardias del kiosk.
- **Persistencia del estado**: `AlertEngine.exportState()/importState()`
  serializan alertas abiertas (con su paso de escalado y próxima hora),
  cooldowns, ventanas de avisos puntuales del escudo (con el recuento de
  silenciados), relojes de bienestar y las ventanas de rate-limit.
  Formato de texto plano con URLEncoder (el motor es Java puro y sus
  tests corren sin Android); import tolerante: una línea corrupta se
  ignora, nunca impide arrancar. AlertCenter restaura al crear el motor
  y guarda tras cada tick y tras cada evento del escudo/SOS
  (LazarilloStore, SharedPreferences). Declarado: no se persisten el
  historial de alertas cerradas ni los contadores de métricas.
- Tests nuevos (`AlertPersistenceTest`, 3): round-trip con escalado que
  SIGUE tras el "reinicio", ventana anti-tormenta del escudo que no se
  reinicia, e import tolerante a basura. 101/101 [medido].

## El motor de alertas siempre avanza, sobrevive al reinicio y no pierde avisos (C3, C3b, C3c y A4-integridad, 9 dic 2026)

Cuatro huecos de la revisión, cerrados en cadena:

- **C3 — tick en segundo plano y persistencia**: el AlertEngine solo
  avanzaba con la pantalla AYUDA abierta; un SOS con la pantalla apagada
  nunca escalaba a familia 2. Ahora `LazarilloCoreService` (siempre vivo en el
  kiosk) hace `AlertCenter.tick` en su ciclo de 30 s, y el estado del motor
  (alertas abiertas con su paso de escalado, cooldowns, ventanas puntuales
  del escudo, relojes de bienestar, rate-limit) se exporta/importa en texto
  plano (`exportState`/`importState`, Java puro sin org.json, import
  tolerante: una línea corrupta nunca impide arrancar). Declarado: no se
  persisten el historial de cerradas ni los contadores de métricas.
- **C3b — reloj y duplicados**: retroceso de hora tolerado (clamp),
  `retag` para que un cambio de identidad mueva alertas y claves
  «tag|regla» sin duplicados, y el catch del servicio con Log.e + contador
  persistente (`LazarilloStore.alertTickErrors`, legible vía adb/prefs; la
  pantalla técnica llega con A1).
- **C3c — reloj monótono**: la hora de pared ya no gobierna los plazos.
  Escalado, TTL, cooldown diferido, ventana del escudo, rate-limit y
  relojes de baño corren en «tiempo motor», derivado del reloj monótono
  inyectado (elapsedRealtime) con un ancla persistida: un salto NTP o un
  ajuste manual no adelanta avisos ni caduca un SOS vivo (el caso del
  auditor: móvil que arranca con la hora atrás y NTP la corrige de golpe),
  y un retroceso de la pared no congela el escalado. Si el terminal se
  reinicia, el tiempo apagado no cuenta (lado seguro: retrasa, nunca
  adelanta) y los estados de versiones anteriores siembran el motor del
  reloj persistido. La pared solo estampa evidencia y textos.
- **A4-integridad — la cola tampoco se pierde**: los mensajes encolados y
  aún no aceptados por la nube vivían solo en memoria; un reinicio los
  perdía para siempre. Ahora `AlertCenter.guardar` persiste el SUFIJO sin
  subir de la cola (desde `alertUploadOffset`, mismo formato de texto
  tolerante) y lo restaura al arrancar. El offset de subida vuelve a cero
  SIEMPRE al crear el motor: la cola restaurada es solo el sufijo, y sin
  cola guardada (móvil actualizado desde una versión anterior) un offset
  viejo k dejaría los k primeros avisos nuevos sin subir jamás [medido por
  el auditor]. La restauración acepta mensajes con texto vacío, igual que
  la cola en memoria [medido por el auditor: se descartaban]. El sufijo
  persistido se acota a 500 mensajes (los más nuevos): con la nube caída
  crecía sin límite y se reescribía entero cada segundo con la pantalla
  SOS abierta; los más antiguos se descartan solo de la persistencia,
  nunca de la memoria. El reintento sigue siendo idempotente por la
  restricción unique de la 006.

Tests: 128/128 [medido por autor]. Reservas documentadas del auditor:
granularidad de 30 s aceptable; hasta 30 s de pérdida de eventos de banda
(la persistencia se escribe en el tick); Doze sin medir; compilación
Android sin medir; el contador de fallos del tick solo se lee vía
adb/prefs hasta A1.

## Sin perfiles de demo y con el nombre del mayor (A2, 9 dic 2026)

- Fuera los 4 perfiles de demo (Carmen/Paco/Manolo/Pilar) de la pantalla
  técnica: elegir uno SOBRESCRIBÍA el elder_id real provisionado por USB.
- El provisionado USB lleva ahora también el NOMBRE (`elder_name`, 2-60
  chars; sin él el config se rechaza con mensaje claro) y
  `CloudConfigReceiver` lo guarda con `setElderProfile` (id + nombre y
  re-aplica la identidad al motor): la app ya no muestra el nombre genérico hasta la
  primera sincronización, y los textos de alerta llevan el nombre real
  ("Carmen"), nunca "persona sin identificar".

## Id de arranque y cola robusta (C3d, 9 dic 2026)

- El motor persiste `Settings.Global.BOOT_COUNT`: un cambio de boot o un
  retroceso del monótono se toma por reinicio y el motor continúa desde lo
  persistido (lado seguro: retrasa, nunca adelanta). Un llamador sin
  BOOT_COUNT pasa -1 y NO se interpreta como reinicio (test añadido en
  M5).
- `tick(t)` y `procesar(ev, t)` quedan `@Deprecated` solo-tests (mono=t);
  el móvil llama a las variantes completas con mono y boot.
- Cola: un mensaje persistido con un escape roto (%ZZ) decodifica a texto
  null; con él el POST de subida fallaba (columna not null) y bloqueaba la
  cola entera hasta el reinicio. Ahora ese mensaje se descarta y la cola
  sigue (el Log.w del descarte llega con M5).

Tests: 133/133 [medido por el autor].

## UX SOS: pedir ayuda es lo grande y sin espera si ya confirmó (M5, 9 dic 2026)

- NECESITO AYUDA es el botón GRANDE (112 dp, el primero); ESTOY BIEN pasa
  a secundario y neutro (gris, 64 dp): ya no es el verde grande, y un toque
  despistado no cierra la ayuda sobre el botón más llamativo.
- Tras NECESITO AYUDA hay confirmación física y visible: vibración de
  400 ms (si el vibrador falla, Log.w y la pantalla sigue) y la cuenta
  atrás se convierte en un check gris con el texto honesto C1 intacto
  ("NO hemos avisado a nadie").
- Si el mayor ya pulsó a propósito, el motor se salta la confirmación en
  pantalla de los 30 s (`Event.confirmadoPorMayor`, SOLO en la regla
  "sos") y la familia llega en su tiempo normal (+930 s). Si la cuenta
  atrás se agota sola, el paso de pantalla sigue existiendo.
- Lleva las dos reservas que C3d dejó para este parche: Log.w al
  descartar el mensaje con escape roto de la cola y el test "boot
  guardado, luego -1 no congela el motor".

Tests: 137/137 [medido por el autor].

## Llamada-alarma en silencio (C, capturas de X, 9 dic 2026)

Una llamada entrante de un contacto de confianza (familia) rompe el
silencio de la zona iglesia/clínica o del modo quiet de 1 h y suena como
alarma: el screening sube el tono al máximo antes de que el móvil empiece
a sonar. Reglas:

- Un desconocido NUNCA rompe el silencio (sería un altavoz gratis para el
  estafador en plena iglesia): la decisión es pura en `LlamadaAlarmaCore`.
- La marca de alarma lleva un margen de ~45 s: Telecom tarda en poner el
  modo de audio RINGTONE tras el screening y, sin ese margen,
  `enforceSafeState` vería modo NORMAL y devolvería el móvil a vibración
  ANTES del primer timbre (auditoría 9 dic, medido). Con la marca viva la
  guardia no toca el tono; la marca se limpia al terminar la llamada (ya
  sonó y el modo vuelve a NORMAL) o al agotarse el margen sin timbre, y
  ahí se restaura lo que toque: vibración si el quiet sigue, 100 % si ya
  expiró. Si la llamada se cuelga antes de sonar, la restauración puede
  tardar hasta ~75 s (margen de 45 s + un tick de 30 s). Sin listeners ni
  permisos nuevos (READ_PHONE_STATE y MODIFY_AUDIO_SETTINGS ya estaban en
  el manifiesto).
- Conocido y aceptado: mientras la marca vive (esos ~45 s como mucho),
  cualquier otra llamada entrante, incluso de un desconocido, suena a
  todo volumen por efecto colateral; la ventana es corta y la alternativa
  (volver a vibración al instante) era el fallo de v1.
- Supuesto declarado (auditoría 9 dic): la confianza va por NÚMERO de
  llamada, suplantable — quien falsee el número de un familiar rompe el
  silencio. Es el mismo supuesto del filtro de llamadas ya existente,
  pero ahora con efecto audible.
- [sin verificar] en móvil real: que el tono suba antes del primer ring
  (el screening corre justo antes de que el sistema empiece a sonar).

Tests: 148/148 [medido por el autor] (9 nuevos de `LlamadaAlarmaTest`:
decisión pura, guardia durante el timbre, restauración al terminar,
margen sin timbre y el caso del auditor "marca puesta y modo aún NORMAL =
no restaurar todavía").

## Caídas por acelerómetro (D, 9 dic 2026)

El acelerómetro del propio móvil es un SEGUNDO detector de caídas, junto
a la pulsera: declara CANDIDATO al AlertEngine y nunca confirma. La regla
dura del motor sigue intacta: el motor solo mapea, no infiere; quien
declara es el detector.

- Máquina de estados pura en `FallDetectorCore`
  (QUIET→CAIENDO→INMOVIL→DECLARADO): caída libre (<0,6 g durante ~120 ms),
  impacto (>3,0 g) e inmovilidad sostenida (~8 s) tras el impacto declaran
  `fall_candidate` como CANDIDATO; si el movimiento se reanuda antes,
  `fall_normal` cierra el baseline. Umbrales por defecto conservadores
  [sin verificar] ajuste con caídas reales.
- El evento entra al motor con source "movil" y el mismo sosTag/bootCount
  que la pulsera: la clave tag|regla dedupea, así que si la pulsera ya
  abrió la caída el móvil no duplica el aviso. Rama "movil" nueva en
  `AlertEngine.map`: `fall_candidate` abre la caída en VIGILANCIA como
  CANDIDATO; `fall_normal` cierra el baseline; tipo desconocido lanza,
  como el resto de fuentes.
- Etiquetas honestas: SIMULADO y SIN VALIDACIÓN CLÍNICA. Un acelerómetro
  de bolsillo no es un detector médico: los falsos positivos (sentarse de
  golpe) y los falsos negativos (caída suave) son esperables, y ninguna
  pantalla promete detección fiable.
- Sensado a ~20 Hz (SENSOR_DELAY_GAME), suficiente para ver la caída
  libre sin cebar la batería [sin verificar] consumo en móvil real. Sin
  acelerómetro (o si el registro falla), el servicio sigue sin detector
  (try/catch con Log.w, nunca tumba las guardias), y el servicio suelta
  el listener en onDestroy (reserva de auditoría).
- 112 sigue OFF y SIMULADO siempre; el escalado lo decide el motor con
  sus tiempos de siempre.

Tests: 157/157 [medido por el autor] (9 nuevos: 6 puros de
`FallDetectorCoreTest` y 3 del motor con source movil en
`AlertEngineTest`).

## Teleasistencia (E, 9 dic 2026)

La familia puede guardar el número del centro de teleasistencia en el
panel técnico (con PIN). Vive en las prefs locales del móvil: SIN
migración ni nube. Dos efectos:

- Acceso directo: una ficha TELEASISTENCIA en el inicio (solo visible si
  hay número) llama al número con el dialer de siempre (TelecomHelper).
  Va antes de AYUDA, que sigue siendo la última ficha siempre; ningún
  perfil la toca.
- Último escalón del AlertEngine: con número guardado, la cadena CRITICO
  añade un paso final (tras 600 s más sin acuse, repite cada 600 s) que
  incluye el rol teleasistencia junto a familia 1+2+3. Medido: la familia
  recibe en los MISMOS instantes con o sin el paso; teleasistencia entra
  ~10 min después del aviso a familia 1+2+3. El motor sigue sin inferir
  nada y los destinatarios son etiquetas simbólicas ("teleasistencia"),
  NUNCA el número; la cola es SIMULADO. Si la familia quita el número, la
  cadena vuelve a la de siempre en caliente (aplicarTeleasistencia).
- Timings SUPUESTO a calibrar, como el resto del escalado. 112 sigue OFF:
  ningún escalado por defecto usa ROL_112.
- El campo NUNCA acepta números de emergencias (112, 061, 091, 092,
  062, 080 y 085, con o sin prefijo 34): 112 OFF y SIMULADO siempre,
  también aquí (reserva de auditoría).
- [sin verificar] en móvil real: la ficha y la llamada saliente con el
  número guardado.

Tests: 166/166 [medido por el autor] (9 nuevos: 4 puros de
`TeleasistenciaCoreTest`, 1 del motor con teleasistencia en
`AlertEngineTest` y 4 Robolectric de número + motor vivo en
`TeleasistenciaTest`).

## Fence del móvil (B, 9 dic 2026)

El móvil vigila TODAS las geocercas que la familia creó y avisa cuando el
mayor sale de una: `FenceCore` decide dentro/fuera con histéresis (fuera
= radio + 40 m, como la zona quieta) y DECLARA al motor (source "movil",
`fence_exit`/`fence_enter`); el motor abre AVISO a familia 1+2 con la
zona en el texto y lo resuelve al volver a una zona conocida. La regla
dura sigue intacta: el motor no infiere nada; quien declara es el fence.

- Interino: TODA zona avisa al salir. El flag 'alarma' por zona sigue
  pendiente; la migración 011 publicada es la de device por mayor, no la del
  flag. Hasta entonces, la familia controla el aviso creando o quitando zonas.
- Cadencia: la del tick de posición (~10 min, FIX_INTERVAL) — NO es un
  fence en tiempo real [medido]; la salida se avisa como tarde en el
  siguiente fix. Sin posición usable no se declara nada: jamás una salida
  falsa por GPS apagado.
- Vía del aviso: la cola SIMULADO de siempre (estructura 006), AVISO sin
  rate-limit, destinatarios como etiquetas simbólicas. 112 OFF siempre.

Tests: 178/178 [medido por el autor] (12 nuevos desde E: 5 puros de
`FenceCoreTest`, 2 del motor con fence, 3 de bordes del detector de
caídas y 2 de teleasistencia — bloqueo de emergencias y rol 112).

## Estado honesto

- **Todo aviso a personas es SIMULADO** (cola local + log en nube); no hay
  canal real autorizado.
- **Sin hardware**: ni pulsera, ni anclas, ni móvil del mayor probados en
  dispositivo real; los tests son host (Robolectric, Postgres local, sim).
- **Perfil 112 simultáneo: APAGADO por defecto** y siempre simulado;
  verificación legal pendiente.
- **Sin validación clínica**: las reglas (caída, bienestar) son hipótesis.

## Verificación (2026-12-09)

| Banco | Conteo / estado | Evidencia |
|---|---|---|
| App del mayor (Android) | 228 `@Test` | conteo estático; última ejecución registrada por el autor: 178/178 el 9 dic, antes de los últimos batches; no re-ejecutada en esta pasada |
| Familia Android | 46 `@Test` | conteo estático; última ejecución registrada: 20/20 el 9 dic; no re-ejecutada aquí |
| Familia iOS | 6 XCTest | escritos; NO EJECUTADOS (sin Xcode/toolchain Swift) |
| Python | 635 funciones `test_` | tools 13 / installer 23 / eldercare 29 / service 27 en verde local; product 16/17 (el fallo es 0600 en Windows) |
| Rust | 131 `#[test]` (22 solver + 109 vitals) | conteo estático; `cargo` no re-verificado en esta pasada |
| SQL/Supabase | 12 ficheros de test | migraciones 001-016 + RLS en Docker local en verde |
| Escáner de secretos | 0 hallazgos | ejecución local; el job `secret-scan` existe en `ci.yml`, pero Actions no arranca |
| CI | 4 workflows | `startup_failure`/BuildFailed desde el 8-dic; no hay checks |

Las cifras 178/178, 20/20 y las anteriores de este documento son el último
registro del autor por lote, no una ejecución de este HEAD. Los tests nuevos
(SOS cancelación, fotos, bus, iOS) no se re-ejecutaron aquí; no se afirma que
pasen.

## Pendiente (bloquea producción, no la integración)

- Canal de aviso real a personas: hoy todo es cola SIMULADA; sin push/FCM,
  sin acuse ni resolución. Ver [PRODUCTO_ESTADO.md](docs/PRODUCTO_ESTADO.md).
- Verificación legal del aviso al 112 (perfil simultáneo, OFF por defecto);
  teleasistencia sigue siendo una etiqueta simbólica.
- Nube: desplegar 001-016 y probar Auth/RLS/Storage/Edge contra un Supabase
  real. Huecos P0/P1: `elders.device_user_id` sin unique/FK, un usuario
  device de varios elders, admin que escribe `device_user_id` sin claim,
  miembro existente que canjea y conserva rol, tokens APNs visibles a
  cualquier miembro, `invite_code` visible a viewer/device y seed `LAZARILLO01`
  sin caducidad.
- Invitaciones: la 012 ya añade cuotas (5 familias/usuario, 20 miembros y 20
  elders por familia), código 32 hex/90 días y rate limit; quedan el seed sin
  caducidad y el rate limit que solo cuenta intentos completados.
- Storage 013: probado solo con esquema simulado; sin limpieza de objetos
  huérfanos. Sin borrado de cuenta ni GDPR (borrar Auth exige `service_role`).
- `Indoor-UWB/security/secretos.py`: ya está leído y conectado a `ci.yml`
  (job `secret-scan` + smoke Windows); el problema es que Actions no arranca.
- App de iPhone: auth + `FamilyLinkView`, 5 pestañas, avisos, Keychain y
  descubrimiento están implementados, pero **SIN COMPILAR** aquí. La
  contraseña se precarga en `CloudSettingsView`; `pendingElderFields` no se
  persiste; no notifica avisos. Pendiente compilar en Xcode y probar en un
  iPhone real.
- Android: la contraseña se precarga en `FamilyLinkDialog`; los avisos solo
  notifican con la app viva; no hay push/FCM.
- CI: 4 workflows definidos pero sin ejecución desde el 8-dic; Android, iOS,
  Rust y CI quedan **NO VERIFICADOS** en este HEAD.
