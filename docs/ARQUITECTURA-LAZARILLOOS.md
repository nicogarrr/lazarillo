# Arquitectura: LazarilloOS dentro de Lazarillo

Estado a 2026-12-09, HEAD `22852e00`. Integración local en curso, no producto
terminado. Las apps Android se compilan y tienen tests host; iOS está escrito
pero **SIN COMPILAR** aquí. Nada de lo descrito avisa a personas reales
mientras el canal siga siendo la cola local simulada y no exista push/FCM.
Etiquetas: **MEDIDO**, **SIMULADO**, **DISEÑO**, **NO PROBADO**, **SIN
COMPILAR**.

## Visión de producto v2 (8-dic-2026)

La propuesta Lazarillo + LazarilloOS v2 describe tres piezas que se complementan.
**Este repo implementa hoy la pieza 1** (móvil Android, apps de familia y nube
Supabase); la pastilla y la casa son solo **DISEÑO** y no tienen hardware.
Contexto de mercado y prioridades: [MERCADO.md](MERCADO.md),
[ROADMAP.md](ROADMAP.md) y [ESTADO-2026-12.md](ESTADO-2026-12.md).

### Las tres piezas

| Pieza | Qué es |
|---|---|
| 1. Móvil Android kiosco LazarilloOS | Perfiles Esencial/Medio/Avanzado, botón AYUDA/SOS y enlace con la familia. Implementado en código; **NO PROBADO** en móvil real |
| 2. Pastilla wearable/colgante | SOS, LSM6DSOX (IMU), BMP390 (barómetro), DW3000 (UWB), vibración y pitido, carga magnética. Caída por impacto + pérdida de altura > 60 cm + posición tumbada, con pre-alarma de 25 s cancelable. Solo **DISEÑO**; sin hardware |
| 3. Casa | 3-5 balizas UWB, sensores de puerta, sensor de cama, ambiente y tablet de 10 pulgadas fija/hub; radar 60 GHz **opcional y no por defecto**, solo fallback si UWB/CSI no cubren baño/dormitorio. Solo **DISEÑO**; sin hardware. Ver [KIT-CASA.md](KIT-CASA.md) |

La app Familia es transversal: hoy lee los avisos del móvil; la **cascada** de
avisos con «Me encargo» (acuse y resolución) es **DISEÑO** y no existe canal
real ni push. Lo que hay hoy es lectura de avisos **SIMULADOS**.

Los perfiles **Esencial/Medio/Avanzado solo cambian la UI y las apps**. El kit
físico, los sensores y el modo noche son **idénticos** en los tres perfiles:
mismos umbrales, mismas reglas y mismos límites. Ningún perfil desbloquea
hardware distinto ni claims médicos.

### Diagrama textual

```text
   [3] CASA (DISEÑO, sin hardware)
       3-5 balizas UWB · puertas · cama · ambiente
       radar 60 GHz opcional (solo fallback; no por defecto)
       tablet de 10" fija/hub · altavoz opcional
                 │ UWB: posición/estancia; trazas locales, solo resumen diario
                 ▼
   [2] PASTILLA colgante (DISEÑO, sin hardware)
       SOS · LSM6DSOX · BMP390 · DW3000 · vibración/pitido · carga magnética
       caída = impacto + pérdida de altura > 60 cm + posición tumbada
       pre-alarma 25 s cancelable
                 │ BLE (hoy: puente compilable, no instanciado)
                 ▼
   [1] MÓVIL ANDROID kiosco LazarilloOS (implementado en código; NO PROBADO)
       perfiles Esencial/Medio/Avanzado · AYUDA/SOS · motor de alertas local
                 │ sync
                 ▼
   NUBE Supabase (RLS 001-016) ──► App Familia
                                   hoy: lectura de avisos SIMULADOS
                                   diseño: cascada + «Me encargo» (acuse/resolución)
```

Las flechas son de diseño: ni la pastilla ni la casa existen como hardware, y
el puente BLE del móvil no se instancia por defecto. El móvil y la nube sí
existen como código.

### Implementado, diseño y no probado

| Pieza | Implementado hoy | Diseño | No probado |
|---|---|---|---|
| 1. Móvil Android | Código en `apps/lazarilloos/`: kiosk/Device Owner, perfiles, AYUDA/SOS con cancelación, motor de alertas, escudo, geocerca, fotos y bus; nube y apps de familia en `supabase/` y `apps/familia-*` | — | Móvil real, Device Owner/OEM, Doze y flujo completo con un mayor; avisos **SIMULADOS** sin push |
| 2. Pastilla | Nada | SOS, LSM6DSOX, BMP390, DW3000, vibración/pitido, carga magnética, caída por impacto + pérdida de altura > 60 cm + posición tumbada y pre-alarma 25 s cancelable | Todo: prototipo, caídas reales, batería, carga y adherencia |
| 3. Casa | Nada | 3-5 balizas UWB, sensores de puerta, cama y ambiente, tablet/hub; radar 60 GHz opcional solo como fallback de cobertura en baño/dormitorio, nunca por defecto ni para signos vitales | Todo: instalación, cobertura, convivencia de radios y despliegue en una casa |
| App Familia | Lectura de avisos en Android; iOS escrito y **SIN COMPILAR** | Cascada de avisos y «Me encargo» con acuse y resolución | Canal real, push, acuse y resolución: hoy solo lectura de avisos **SIMULADOS** |

### Fases 0-5 (plan DISEÑO)

| Fase | Alcance |
|---|---|
| 0 | Medir la placa |
| 1 | Alcance/estancia |
| 2 | 3D + barómetro |
| 3 | Pastilla y fiabilidad |
| 4 | Piloto familiar |
| 5 | Exterior; 112 automático en Fase 6 |

Hasta la Fase 4 no hay nada instalable en una casa con un mayor. El 112
automático está apagado hasta la Fase 6; la app normal solo abre el marcador y
la llamada automática exige OEM/sistema y certificación. Las fases son el plan de la propuesta
v2: a este HEAD el repo solo contiene software (pieza 1); ningún hardware de
las piezas 2-3 está construido ni probado.

### Privacidad decidida

Decisiones de producto v2 (**DISEÑO**; no todas implementadas en este HEAD):

- Sin zonas privadas y sin pausa de la supervisión.
- Sin registro de quién consulta (no hay auditoría de accesos de la familia).
- Consentimiento solo en el alta.
- Local-first: el dato se procesa en el móvil o en la casa; la nube es resumen.
- Las trazas UWB no suben a la nube; solo un resumen diario.
- Sin analítica.

### Lo que no promete

- No es producto sanitario ni central de 24 h; no sustituye al 112.
- No promete ahorro ni autonomía concreta.
- No detecta todas las caídas.
- No hace llamada automática al 112 antes de la Fase 6; la app normal solo abre el marcador.
- No es para demencia sin supervisión.
- No está disponible, no tiene precio de venta y no se ha probado con mayores.

### Estado actual frente a la propuesta

La propuesta del 8-dic-2026 hablaba de 61/61 tests y de perfiles «en diseño».
El HEAD `22852e00` supera esas cifras en software: **274 `@Test` Java** (228
app del mayor + 46 Familia Android), **6 XCTest iOS** escritos y no
ejecutados, **16 migraciones 001-016** con RLS, device por mayor,
invitaciones, fotos y bus EMTUSA, más SOS con cancelación, caídas candidatas,
teleasistencia como etiqueta, geocerca y Keystore/Keychain. Siguen los
límites: avisos **SIMULADOS** sin push, iOS **SIN COMPILAR** y CI en
`startup_failure`.

## Producto físico, túnel y salud

Los artefactos de 2026-12 no cambian el estado: siguen sin hardware
construido, sin certificación y sin validación clínica. La tabla de las tres
piezas (móvil kiosco, pastilla y casa) está arriba y no se repite.

| Artefacto | Qué aporta | Estado | Enlace |
|---|---|---|---|
| CAD 3D y hardware | Diseño paramétrico, BOM, impresión, montaje, pruebas, antena, IP67 y certificación | **DISEÑO**; sin prototipo físico, sin IP67 ni antena medidas, sin CE/RED | [hardware/](../hardware/) |
| Kit Casa y modo noche | Anclas, puertas, cama, ambiente, radar opcional (solo fallback) y reglas nocturnas puras | **DISEÑO + SIMULADO**; sin kit ni vivienda instrumentada, sin validación clínica | [KIT-CASA.md](KIT-CASA.md) |
| Casas sintéticas | Pisos españoles sintéticos CC0 para el túnel y el replay | **SIMULADO**; no son viviendas reales | [houses/](../Indoor-UWB/tests/sim/houses/) |
| Túnel de viento | Metodología y escenarios de simulación UWB/CSI | **DISEÑO / NO PROBADO**; la fidelidad global no está medida | [TUNEL_VIENTO.md](TUNEL_VIENTO.md) |
| Salud | Frontera entre bienestar de bajo riesgo y MDR | **DISEÑO**; sin revisión legal ni validación clínica | [SALUD.md](SALUD.md) |
| 112 | Límites de la app y requisitos de la llamada automática | **DISEÑO**; solo marcador en la app normal; auto-112 es Fase 6 y exige OEM/sistema y certificación | [EMERGENCIAS-112.md](EMERGENCIAS-112.md) |

**Implementado, diseño y no probado:**

| Elemento | Implementado | Diseño | No probado |
|---|---|---|---|
| Móvil kiosco, apps y nube | Código y migraciones 001-016 | — | Móvil real, avisos reales, push y Supabase real |
| Pastilla y casa | Nada | SOS, IMU, barómetro, UWB, vibración/pitido y carga; anclas, puertas, cama, ambiente, tablet/hub, altavoz y radar opcional (solo fallback) | Todo: prototipo, caídas, batería, carga, instalación y convivencia de radios |
| CAD 3D y hardware | Nada | CAD paramétrico, BOM, impresión, montaje, pruebas, antena, IP67 y certificación | Todo: pieza física, medidas, conformidad y certificación |
| Casas sintéticas y túnel | Datos sintéticos y documento de método | Escenarios de validación | Fidelidad contra viviendas reales y captura en placa |
| Salud y 112 | Nada | Clasificación bienestar/MDR y límites del 112 | Revisión legal, validación clínica y llamada automática |

**Lectura:** caídas, inactividad, ADL, sueño, baño, marcha y adherencia se
tratan como bienestar de bajo riesgo si no hay claims médicos; FC, SpO2, PA,
ECG y apnea se tratan como MDR. La pastilla v2 no lleva PPG/ECG; UWB/CSI de
respiración o FC solo es laboratorio/reposo. Una app normal no puede
auto-llamar al 112: solo abre el marcador. La llamada automática exige
OEM/sistema, certificación y Fase 6. El kit 3D no evita la responsabilidad si
se vende electrónica o radio; el producto montado exige CE/RED/EMC, batería,
GPSR, CRA, garantía, repuestos y seguro, y MDR si hay claims médicos. Detalle
en [MERCADO.md](MERCADO.md) §8.

## Piezas

| Pieza | Dónde vive | Qué es |
|---|---|---|
| `apps/lazarilloos/` | copia de `repositorio de origen (ver NOTICE)` (MIT) + mejoras | App Android del móvil del mayor: kiosk/Device Owner si se provisiona, AYUDA/SOS, tele, radio, recordatorios, escudo anti-estafa, motor de alertas local, bus, fotos |
| `apps/familia-android/` | ídem | App Android de la familia: 5 pestañas (Estado, Contactos, Medicinas, Su móvil, Avisos), enlace familiar, bus, fotos, Keystore |
| `apps/familia-ios/` | ídem | App iPhone de la familia: mismas 5 pestañas, login Supabase, avisos, Keychain, descubrimiento de mayores; sin compilar aquí |
| `supabase/migrations/` | ídem (`backend/supabase`) | Esquema multi-familia 001-016: Auth+RLS, pulsera, avisos, perfiles, enlace, device claim, device por elder, invitaciones, fotos y bus |
| `supabase/functions/emtusa-bus/` | ídem | Edge Function que hace de proxy a la API pública de EMTUSA y devuelve datos reales o SIMULADO si faltan secrets |
| `supabase/tests/` | ídem | 12 ficheros SQL que ensayan 004-014 sobre Postgres local/Docker |
| `Indoor-UWB/` | ya en Lazarillo | Pipeline UWB/CSI, `MotorAlertas` (policy.py), textos.py, cola.py, puente MQTT y servicio local loopback |

## Flujo de una alerta (hoy, simulado)

```
Pulsera UWB ──MQTT──► Indoor-UWB (MotorAlertas, policy.py)
                            │  certeza declarada por la fuente
Móvil del mayor (LazarilloOS) ◄┘  vía módulo pulsera (no instanciado) o botón AYUDA
    AlertEngine (Java, port de policy.py)
        │  SOS, caída CANDIDATO, fence, escudo, teleasistencia
        │  mensajes con marca [Lazarillo SIMULADO] + etiqueta de evidencia
        ▼
    Cola local SIMULADA ──sync──► Supabase elder_alert_messages (006, append-only)
                                        │  RLS: cada familia lee solo lo suyo
                                        ▼
                                App Familia (estado y log de alertas; solo lectura)
```

- El motor de alertas vive **dos veces a propósito**: `MotorAlertas` (Python,
  servidor Lazarillo) y `AlertEngine` (Java, móvil del mayor). Misma semántica
  y mismo contrato de textos; el móvil funciona aunque el servidor caiga.
  Correspondencia: `docs/MAPEO-CONTRATOS-ALERTAS.md`.
- **Certezas**: el sistema nunca infiere caídas; solo registra lo que declara
  la fuente (NOT_INFERRED / CANDIDATO / OBSERVADO). `null` = ausencia de dato,
  nunca 0.
- **Destinatarios**: siempre etiquetas simbólicas (slug); nunca teléfonos,
  emails ni URLs. El aviso real a personas queda para cuando Nico autorice un
  canal.
- **112**: perfil simultáneo opcional (familia + emergencias a la vez, solo
  con certeza declarada y consentimiento + dirección guardados). Desactivado
  por defecto y SIMULADO; verificación legal pendiente.
- **Sin acuse ni resolución**: la app Familia lee el log, pero no confirma ni
  cierra alertas; no hay push/FCM y Android solo notifica con la app viva.

## Funciones nuevas del móvil del mayor

| Función | Implementación | Evidencia | Límite declarado |
|---|---|---|---|
| SOS con cancelación | `SosActivity` + `SosCancelCore`: NECESITO AYUDA es el botón grande; cancelar exige doble toque (800 ms-5 s) y queda bloqueado 45 s si el mayor acaba de llamar | MEDIDO tests puros/Robolectric; sin móvil real | El estado de cancelación sobrevive a la recreación de la pantalla, pero un SOS puede quedar pendiente si se sale de ella |
| Caídas por acelerómetro | `FallDetectorCore` (QUIET→CAIENDO→INMOVIL→DECLARADO): caída libre < 0,6 g, impacto > 3,0 g e inmovilidad ~8 s declaran `fall_candidate` CANDIDATO; `fall_normal` cierra el baseline | SIMULADO; tests host | Solo candidato sintético; umbrales sin calibrar con caídas reales; no confirma ni descarta |
| Teleasistencia | `TeleasistenciaCore`: número local guardado con PIN; ficha de acceso directo; último escalón CRITICO (+600 s, repite cada 600 s) con rol simbólico `teleasistencia` | SIMULADO; tests puros + Robolectric | El campo rechaza 112/061/091/092/062/080/085; 112 sigue OFF; la cadena es una etiqueta, no una llamada automática |
| Llamada-alarma | `LlamadaAlarmaCore` + screening: una llamada de contacto de confianza rompe el silencio de zona/modo quiet y suena como alarma; un desconocido nunca lo rompe | MEDIDO tests puros; sin móvil real | Margen de ~45 s por el retardo de Telecom; la confianza va por número, suplantable |
| Geocerca del móvil | `FenceCore`: dentro si distancia ≤ radio, fuera si supera radio + 40 m; declara `fence_exit`/`fence_enter` al motor; AVISO a familia 1+2 | MEDIDO tests puros; posición SIMULADO | Usa la última posición (~10 min, `FIX_INTERVAL`), no es tiempo real; sin posición no declara nada; falta el flag `alarma` por zona |
| BUS EMTUSA | `BusCore`/`BusActivity`: hasta 4 paradas por elder (014); el móvil llama a la Edge Function `emtusa-bus` con su sesión | DISEÑO + SIMULADO si no hay secrets | La tarjeta no avisa: es información; no desplegada contra EMTUSA real |
| Fotos de contacto | `PhotoUploadCore` (familia) y `PhotoCore`/`FamilySyncClient` (kiosk): bucket privado, ruta por elder, descarga autenticada, validación de imagen y limpieza local | DISEÑO + tests host; Storage 013 con esquema simulado | Objetos huérfanos en el bucket; descarga fallida = iniciales, nunca error visible |
| Device claim | 010 + 011 + 012: el admin genera un código de 12 hex de un solo uso/24 h; el usuario Auth lo canjea, entra como `device` y sustituye al anterior | MEDIDO en Postgres local; NO PROBADO contra GoTrue real | Huecos P0: `device_user_id` sin unique/FK, un usuario puede ser device de varios elders y un admin puede escribirlo sin claim |
| Kiosk/Device Owner | `LazarilloDeviceAdminReceiver`, `KioskPackages`, `LockTask`: lista de apps resuelta por perfil, Play Store/Ajustes/instaladores denegados, volumen/modo avión/datos bloqueados | MEDIDO tests host; sin móvil real | El kiosk no filtra paquetes instalados y deja ADB disponible |
| AlertEngine en segundo plano | `LazarilloCoreService` hace tick cada 30 s; `AlertCenter` exporta/importa estado (alertas, cooldowns, ventanas, rate-limit) y el sufijo de cola no subido | MEDIDO tests de persistencia y motor | Concurrencia y Doze no medidos; el historial de cerradas y las métricas no se persisten |

## Apps de la familia

### Android

- 5 pestañas: Estado, Contactos, Medicinas, Su móvil y Avisos.
- Avisos: lee `elder_alert_messages` (006), pinta nivel, fecha local y el
  texto con `[Lazarillo SIMULADO]`; una nube sin la 006 da 404 y no rompe el
  refresco.
- Familia y LazarilloOS: crear/unirse a familia, alta del mayor, código de
  device; la contraseña se guarda cifrada con AndroidKeyStore.
- Bus: configura hasta 4 paradas; Fotos: sube al bucket privado y reduce a
  512 KB; Notificaciones: solo con la app viva (sin push/FCM).
- Deuda: la contraseña se precarga en `FamilyLinkDialog`.

### iOS

- 5 pestañas equivalentes; login Supabase con refresh; `Keychain` para
  contraseña y tokens; lector de avisos; descubrimiento de mayores (la lista
  del servidor es la fuente de verdad).
- **SIN COMPILAR** en este entorno: no hay Xcode/toolchain Swift. Los 6
  XCTest están escritos y NO ejecutados.
- Deuda: la contraseña se precarga en `CloudSettingsView`;
  `pendingElderFields` no se persiste; no notifica avisos; sin push/FCM.

## Nube: RLS 011-014 y migraciones

| Migración | Arquitectura |
|---|---|
| 004 | Auth + RLS multifamilia; roles admin/viewer/device; helpers `lazarillo_my_family_ids`, `lazarillo_has_family_role`, `lazarillo_elder_role` |
| 005 | Eventos de pulsera y peticiones de TV |
| 006 | `elder_alert_messages` append-only; la familia lee, el device escribe |
| 007 | Perfiles de simplificación |
| 008 | Enlace familia ⇄ LazarilloOS y alta del elder con id generado por el servidor |
| 009 | Unión case-insensitive |
| 010 | `elder_device_claims` + `lazarillo_device_invite`/`lazarillo_claim_device`; código 12 hex, un uso, 24 h, error genérico |
| 011 | Device por elder: `lazarillo_is_elder_device`; backfill conservador; lecturas/escrituras del device limitadas a su elder |
| 012 | Invitaciones 32 hex/90 días, rotación, cuotas (5 familias/usuario, 20 miembros/familia, 20 elders/familia), rate limit, salir/borrar familia, FK condicional y CHECKs NOT VALID + VALIDATE |
| 013 | Bucket privado `contact-photos` (512 KB; jpeg/png/webp): lectura familia/device, escritura admin |
| 014 | `elder_bus_stops` (máx. 4 por elder): lectura familia/device, escritura admin; la antigua 012 de bus se renumeró a 014 |

RLS: admin/viewer ven toda la familia; el device solo su elder. `anon` no
tiene acceso a tablas. Las funciones nuevas hacen `revoke` explícito de
`public`/`anon`. Evidencia: 004-014 en Postgres local/Docker; **NO PROBADO**
en Supabase real.

Huecos de la nube que afectan a la arquitectura:

- `families` y `lazarillo_family_state` exponen `invite_code` a viewer/device;
  el seed `LAZARILLO01` no caduca.
- `family_members` expone tokens APNs a cualquier miembro.
- `elders.device_user_id` sin unique/FK; un usuario puede ser device de varios
  elders; el admin puede escribirlo sin claim; el canje por un miembro
  existente conserva su rol y expulsa al device anterior.
- Rate limit solo cuenta intentos completados; cuotas y último admin con
  carreras posibles.
- Storage 013 solo con esquema simulado; sin limpieza de objetos huérfanos.
- Sin borrado de cuenta/GDPR; borrar Auth exige `service_role`.

## Provisionamiento y enlace

El camino soportado es: el admin crea la familia y el elder en la app; el
servidor genera el id; el admin genera un código de device; el `.env` del
móvil lleva `LAZARILLO_ELDER_ID`, `LAZARILLO_ELDER_NAME` y
`LAZARILLO_DEVICE_CLAIM_CODE`; `connect_cloud.sh` crea el usuario Auth del
device si hace falta y canjea el código. `provision_phone.sh` instala el APK,
aplica Device Owner y la configuración.

Límites: el signup del device y el canje no se han probado contra un Supabase
real; el PIN offline está roto (`CloudConfigReceiver` exige url/key/elder_id/
elder_name y rechaza un broadcast solo-PIN; `HomeActivity` abre el panel
directo si no hay PIN).

## CI y verificación

| Workflow | Qué haría | Estado |
|---|---|---|
| `ci.yml` | Escáner de secretos, banco indoor completo, compilación ESP32 y smoke Windows | Definido; NO EJECUTADO por fallo de Actions desde el 8-dic |
| `supabase-tests.yml` | Migraciones + RLS en Postgres | Definido; el banco local 001-016 sí está en verde |
| `android-tests.yml` | JUnit + Robolectric | Definido; no hay check actual |
| `ios-build.yml` | XcodeGen + XCTest en macOS | Definido; no hay check actual; aquí no hay Xcode |

Conteos a 2026-12-09: 274 `@Test` Java (228 app del mayor + 46 Familia
Android), 6 XCTest iOS escritos y no ejecutados, 635 funciones test Python,
131 `#[test]` Rust (22 solver + 109 vitals), 12 ficheros SQL y migraciones
001-016. Son conteos/estado; no se afirma que las suites nuevas pasen.

## Qué falta para producción

1. Hardware real probado de punta a punta (tags UWB, anclas, pulsera) y
   captura con verdad independiente.
2. Canal de aviso real autorizado por Nico (hoy: cola simulada, sin push).
3. Verificación legal del aviso al 112 en España/Asturias; teleasistencia
   sigue siendo una etiqueta.
4. Validación clínica: NINGUNA hecha; las reglas son hipótesis de partida.
5. Cerrar P0/P1 de la nube: device único/FK, invitaciones y tokens, seed,
   Storage, GDPR y despliegue real.
6. Compilar y probar iOS; poner verde el CI; ejecutar Android/Rust en el mismo
   HEAD.
