# Lazarillo: estado del producto y camino a uno solo

## Foto actual (2026-12-13, `main` `c6c46bc0`, PRs fusionadas hasta #267)

Un solo árbol de producto, no una instalación terminada. Esta foto
manda; los mapas y huecos de abajo son la **foto histórica** del
2026-12-09 (`22852e00`) y sus filas (46 `@Test` en Familia, migraciones
001-016, «no hay acuse ni resolución») ya no describen el código de
hoy. Se conservan para ver qué se corrigió y qué no, no para citar
cifras actuales.

Estado en una frase: kiosco LazarilloOS + Familia Android/iOS +
Supabase existen como código con evidencia local ejecutada (#265:
kiosco 393/393, Familia 145/150 con 5 rojos de red loopback de la VM,
SQL 001-030 + 24 tests en PostgreSQL local), pero **ningún aviso llega
a una persona** (canal real tras `PUSH_REAL_CHANNEL` apagado, sin
credenciales FCM/APNs; registro de tokens y worker de escalado cableados tras flag en la 028, sin desplegar), iOS está
escrito **sin compilar**, y no hay placa del HEAD, móvil real,
Supabase real, CI remota (muerta desde el 8-dic) ni piloto.

| Pieza | Hoy (13-dic) | Sigue faltando |
|---|---|---|
| Kiosco LazarilloOS (Android) | Agenda tras `agenda_enabled`, escalado de medicinas tras flag (027), volumen remoto (026), navegador tras `internet_enabled`, onboarding y letra del sistema | Móvil real (OEM, Device Owner, escapes, TalkBack real); flags apagados |
| Familia Android | Pestaña Agenda con cola offline (#267), Voy/Llamo/No puedo (022), tarjeta de volumen pintada tras `ENABLED=false`, confirmaciones de medicinas, registro de token FCM tras flag apagado (028) | Push/FCM real (proyecto Firebase + SDK); contraseña precargada en `FamilyLinkDialog`; móvil real |
| Familia iOS | Pestaña Agenda con cola offline §4 (#266 + espejo de #267), medicinas a varias horas con ventana 30/60/120 y flag 027, Voy/Llamo/No puedo (022), tarjeta de volumen tras `enabled=false` (026), `pendingElderFields` persistido; login Supabase + Keychain; tests escritos | Compilar y correr XCTest (sin macOS); token APNs real; móvil/Supabase reales |
| Supabase | Cadena 001-030 única/contigua (colisión `022` resuelta, volumen=026), RLS, exposición por columnas 024-025, tokens push + complete/fail escalado (028), seguridad local (029: barrido anon 002, viewer sin GPS tras flag, cola de huérfanos Storage, RGPD completo), vaciado de huérfanos + retención tras flag (030, `retention-worker`), 24 tests SQL locales | Supabase real; desplegar/programar retention-worker y aprobar plazos de retención |
| Avisos | Motor + escalado + acuse/resolución en BD y Android; push-dispatch y escalation-worker (claim en bucle) probados con fetch simulado; registro de tokens tras flag | Worker desplegado/programado (cron), credenciales y tokens reales, acuse real de una persona; 112 sigue simbólico/apagado |
| Indoor UWB/CSI | Host/simulación y contratos en verde; identidad anchor/tag coordinada (#258); TFG 2025 medido 5/1 | Placa del HEAD (6/1, 2 tags, `z`, fusión CSI): sin captura real |
| CI / distribución | Guarda local única `ci_local.sh`, firma fail-closed, puerta de piloto/rollback | Actions/billing + scope `workflow`; cuentas Play/Apple, marca, licencia original, OTA del kiosco |

Bloque canónico anti-deriva (mismo que en
[ESTADO-2026-12.md](ESTADO-2026-12.md); lo verifica
`scripts/check_docs_drift.py` en `ci_local.sh --guards`, con `--fix`
para regenerarlo tras tocar tests, migraciones o flags):

<!-- docs-drift:begin -->
| clave | valor |
|---|---|
| migraciones | 001-030 |
| migraciones_total | 30 |
| proxima_migracion_libre | 031 |
| tests_sql_ficheros | 24 |
| tests_java_kiosco | 425 |
| tests_java_familia_android | 168 |
| tests_xctest_ios | 69 |
| workflows | 4 |
| flags_apagados | PUSH_REAL_CHANNEL, agenda_enabled, med_escalation_enabled, remote_volume_enabled, RemoteVolumeCard.ENABLED=false, RemoteVolumeCard.enabled=false, internet_enabled, PushTokenCore.REGISTRATION_ENABLED=false, PHOTO_ORPHAN_DRAIN, DATA_RETENTION_ENABLED, PushTokenCore.registrationEnabled=false, ble_band_enabled |
| prs_fusionadas_hasta | 281 |
<!-- docs-drift:end -->

Documentos hermanos: [ESTADO-2026-12.md](ESTADO-2026-12.md) (foto
actual + auditoría histórica), [ROADMAP.md](ROADMAP.md),
[MERCADO.md](MERCADO.md), [SEGURIDAD.md](SEGURIDAD.md) y
[ARQUITECTURA-LAZARILLOOS.md](ARQUITECTURA-LAZARILLOOS.md). El diario
de integración está en [INTEGRACION.md](../INTEGRACION.md) y el
protocolo de validación real en
[VALIDACION-PILOTO.md](VALIDACION-PILOTO.md).

Etiquetas de evidencia: **MEDIDO** (campaña de hardware del TFG 2025,
tests o ejecución local con alcance declarado), **SIMULADO** (datos o
sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente), **SIN
COMPILAR** (no hay toolchain o build hecha aquí).

---

## foto histórica — mapas y huecos del 2026-12-09 (no es el estado actual)

## Mapa de evidencia del núcleo indoor (2026-12)

| Módulo | Evidencia | Qué está conectado | No probado / pendiente |
|---|---|---|---|
| UWB firmware/DW3000 — TFG 2025 | MEDIDO en hardware real: 5 anclas + 1 tag, futsal; P95 27,6 cm (x/y), 97 % de disponibilidad, 13-18 Hz MQTT, 98 ms media / P95 112 ms | Campaña del TFG con un tag; x/y usables, sin z validada ni CSI | no es este HEAD; no cubre z fiable, CSI, multi-tag ni vivienda |
| UWB firmware/DW3000 — HEAD 22852e00 | MEDIDO host/mocks, replay CSV histórico, compilación ESP32 de lotes anteriores | productor de estado MQTT probado desde el sketch real; 6 anclas + 1 tag (7 placas), firmware TDMA de 2 tags a 33 ms (~15 Hz/tag de diseño) | NO PROBADO hardware con los cambios actuales (6 anclas + 2 tags de firmware, z/CSI); SPI/radio, RSSI por revisión de chip e instalaciones |
| CSI firmware/DSP | MEDIDO tests host del núcleo; SIMULADO la discriminación; informes con datos externos históricos | parser de paquete UDP de 32 bytes; aviso de actividad | faltan artefactos de release; edad de captura/boot/auth ausentes; fase/amplitud UNKNOWN en el paquete; sin identidad de persona |
| Scan-room | MEDIDO parseo Chrome/local con un PLY real de FARO Redwood; anclas registradas en demos SIMULADO | PLY → visor, paredes manuales y JSON de revisión de anclas | no probado con iPhone de Nico; escala/control/centros de antena exigen levantamiento; la exportación es solo revisión |
| Open3D | MEDIDO tests host sobre sala SIMULADO e ICP; informe candidato con Redwood real | mismo esquema de geometría | planos candidatos no son paredes/puertas ni calibración RF; confirmación manual |
| Range fusion | MEDIDO Rust 18 + consumidor host 6; rangos SIMULADO | UWB tipado + prior asociado → IPC real del solver Rust | el estado en vivo no lleva edad/sigma por rango ni frame levantado; sigue UWB_ONLY + CSI_ADVISORY |
| GTSAM | SIMULADO `moving_nlos1200seed1`; MEDIDO runtime host | solo análisis offline; z0.507→0.336, tiempo 0.66→39.39 s | lote con futuro, un solo escenario; no es filtro en vivo ni ganancia con hardware |
| Kalman | SIMULADO ruido; MEDIDO C++11/17 | librería opcional portable, no estimador por defecto | falta ajuste con IMU/rangos físicos; sin validación de radio o IMU nuevas |
| CIR/anchor-matrix | MEDIDO host; vectores/rangos SIMULADO; pesos de score SUPUESTO | módulos invocables en el banco rápido | sin acceso CIR ni protocolo de matriz en vivo; la matriz conserva gauge/escala/control y sesgos |
| Home Assistant | SIMULADO broker/discovery, zonas compartidas reales | estado UWB → zonas → mensajes HA simulados | sin HA/broker real, ACL, credenciales ni instalación probada |
| Elder care (Python) | SIMULADO 24 tests/día de rutina; umbrales SUPUESTO | reglas de zonas/permanencia/inmovilidad; semántica UNKNOWN/sin dato | sin validación médica; flujo humano, contactos y escalado sin configurar |
| IMU | CONTRATO + SIMULADO 34 tests | baseline UWB independiente; IMU advisory apagado por defecto | sin sensor/driver; sin supresión de alarmas; respiración CSI por sala no confirmada |
| ESPHome | MEDIDO 96 tests host y compilación del autor | firmware opcional separado Apache 2 | mapeo WGS84/local, integración y hardware sin probar; no es segundo runtime primario |
| RF backends | SIMULADO 11 IEEE/cola pesada + 5 tests de rayos; tiempo host medido | entorno de análisis opcional aislado | no es verdad RF calibrada; los modelos nunca sustituyen medidas del dispositivo |
| Servicio local / Product offline | MEDIDO host del producto y del servicio en loopback; datos SIMULADO | `lazarillo.py` encadena Consumer → Bridge → ElderMonitor/baseline → MotorAlertas; `service.py` llama al mismo Product con MQTT/UDP loopback | servicio NO desplegado ni probado con hardware; sin auth/TLS reales de broker; sin HA real |

## Mapa de evidencia LazarilloOS (2026-12)

`apps/` contiene el móvil del mayor (Android), la app Familia Android y la app
Familia iOS. `supabase/` contiene migraciones, tests SQL y las Edge Functions
(family-join, device-claim, push-dispatch, escalation-worker y el adaptador experimental EMTUSA).
Origen MIT en [INTEGRACION.md](../INTEGRACION.md).

| Módulo | Evidencia | Qué está conectado | No probado / pendiente |
|---|---|---|---|
| PIN offline | **CORREGIDO**: el provisionado acepta solo PIN; el panel técnico queda bloqueado sin PIN. Test host añadido; sin móvil real |
| App Familia (Android) | 46 `@Test` presentes (conteo estático; ejecución no re-verificada aquí) | 5 pestañas (Estado, Contactos, Medicinas, Su móvil, Avisos) + bus + fotos + Keystore | contraseña precargada en `FamilyLinkDialog`; notifica avisos solo con la app viva; sin push/FCM; sin dispositivo real |
| App Familia (iOS) | 6 XCTest escritos y NO ejecutados; SIN COMPILAR aquí (sin Xcode/toolchain Swift) | 5 pestañas (una de ellas Avisos) + login Supabase + Keychain + descubrimiento de mayores | compilación y UI sin verificar; contraseña ya no precargada (029, sin compilar); `pendingElderFields` no se persiste; no notifica avisos |
| Supabase (multi-familia) | MEDIDO migraciones 001-016 + RLS en Postgres local (12 ficheros SQL de test, Docker en verde) | Auth email/contraseña, RLS por familia, device por mayor (011), invitaciones (012), fotos (013), bus (014), log de alertas (006) | sin despliegue real; huecos P0/P1 de RLS, device, invitaciones, Storage y GDPR (abajo) |
| Edge Function `push-dispatch` | 14 tests Node con fetch simulado (FCM access token/service account, APNs .p8, webhook, dry-run, idempotencia, timeout) | contrato POST + adaptadores por variables de entorno; no guarda claves ni tokens | no desplegada ni probada contra FCM/APNs reales; registro de tokens cableado tras flag apagado (028) y worker de escalado escrito, sin desplegar/programar |
| Edge Function `emtusa-bus` | **EXPERIMENTAL, no MVP**; DISEÑO + SIMULADO si faltan secrets | proxy a EMTUSA con verificación de usuario Supabase; credenciales en secrets del servidor | no es necesidad central del MVP; no desplegada ni probada contra EMTUSA real; expansión nacional fuera de esta rama |
| CI | 4 workflows (`ci`, `supabase-tests`, `android-tests`, `ios-build`) | definidos en `.github/workflows/` | Actions con `startup_failure`/BuildFailed desde el 8-dic; no hay checks verdes ni ejecución actual |
| Avisos | MEDIDO motor local y filas en `elder_alert_messages` (006) | motor local + cola que sube a Supabase; la familia lee | foto 9-dic: todo texto llevaba `[Lazarillo SIMULADO]` y no había acuse ni resolución (hoy el acuse existe en BD/Android, ver foto actual; el canal sigue SIMULADO y el 112 simbólico) |

## Tests y verificación local (2026-12-09)

| Banco | Conteo / estado | Evidencia |
|---|---|---|
| Java `@Test` | 274: 228 app del mayor + 46 Familia Android | conteo estático MEDIDO; ejecución completa no re-verificada en esta pasada |
| XCTest iOS | 6 | escritos; NO ejecutados (sin Xcode) |
| Python | 635 funciones `test_` | conteo estático; subconjuntos ejecutados abajo |
| Rust | 131 `#[test]`: 22 solver + 109 vitals | conteo estático; `cargo` no re-verificado en esta pasada |
| SQL | 12 ficheros de test | Supabase 001-016 en Docker local en verde |
| Escáner de secretos | 0 hallazgos | `Indoor-UWB/security/secretos.py` ejecutado en local |
| Python tools / installer / eldercare / service | 13 / 23 / 29 / 27 | ejecución local en verde |
| Product | 16/17 | ejecución local; el fallo restante es el permiso 0600 en Windows, no lógica de producto |

Un test PASS es evidencia local con alcance declarado, no fidelidad global,
release completo ni garantía médica.

## Migraciones 001-016

| Migración | Qué añade |
|---|---|
| 001 | Base multi-familia: familias, miembros, elders, contactos, recordatorios, geocercas, telemetría y seed de demo |
| 002 | Políticas abiertas del piloto para la clave anon; histórica, sustituida por Auth+RLS de 004 |
| 003 | WhatsApp activado por defecto en el piloto |
| 004 | Auth + RLS multifamilia: roles admin/viewer/device y aislamiento por familia |
| 005 | Eventos de pulsera y peticiones de TV |
| 006 | Log de alertas `elder_alert_messages` (append-only) |
| 007 | Perfiles de simplificación Esencial/Medio/Avanzado |
| 008 | Enlace familia ⇄ LazarilloOS (`lazarillo_family_state`, `lazarillo_add_elder`) y descubrimiento |
| 009 | Unión a familia sin distinguir mayúsculas |
| 010 | Alta del usuario device por código de un solo uso (12 hex, 24 h) y canje |
| 011 | Device por mayor: `lazarillo_is_elder_device`, backfill conservador y RLS de lectura/escritura del device limitada a su elder |
| 012 | Endurecimiento de invitaciones: código nuevo de 32 hex/90 días, rotación, cuotas, rate limit, salir/borrar familia, FK condicional y CHECKs NOT VALID + VALIDATE |
| 013 | Fotos de contactos: bucket privado `contact-photos` (512 KB, jpeg/png/webp) y políticas de Storage |
| 014 | Paradas de bus EMTUSA del mayor (máx. 4) y políticas; la antigua 012 de bus se renumeró aquí (ya no hay dos 012) |
| 015 | Seguridad de avisos y GDPR: seed rotado 32 hex/90 días, device único por elder, acuse/resolución, export/delete de datos y tablas de rate limit |
| 016 | Alta de un elder en una familia concreta (`lazarillo_add_elder_in_family`) para admins multi-familia |

## Huecos P0 (bloquean piloto real o pueden causar daño)

| Hueco | Estado / evidencia |
|---|---|
| PIN offline | **CORREGIDO**: el provisionado acepta solo PIN; el panel técnico queda bloqueado sin PIN. Test host añadido; sin móvil real |
| Rol SMS | **CORREGIDO**: `SmsRoleStatus` comprueba el rol y el provisionado lo solicita; sigue sin probarse en un móvil real |
| SOS pendiente | **CORREGIDO**: `SosScheduler` + `SosAlarmReceiver` mantienen el aviso al salir de la pantalla; test host; sin móvil real |
| Avisos a personas | Sigue **SIMULADO** el canal real. `push-dispatch` está preparada y probada con fetch simulado, pero faltan credenciales FCM/APNs (registro de tokens y worker de escalado cableados tras flag en la 028, sin desplegar); el motor, el acuse y la resolución ya existen y están medidos en tests |
| `invite_code` y seed | **CORREGIDO**: 015 rota el seed a 32 hex/90 días y oculta el código a viewer/device |
| `family_members` expone `apns_voip_token`/`apns_push_token` a cualquier miembro de la familia | leído en 001/004: el SELECT de miembros no oculta columnas |
| Identidad device | **CORREGIDO**: 015 añade device único, FK/unique, limpieza de membresías device y rechazo de roles no device; test 015 |
| Canje por miembro existente | **CORREGIDO**: el claim borra solo membresías `device` y rechaza admin/viewer; test 015 |
| GDPR | **CORREGIDO** el export/delete de datos y el borrado de familia; borrar el usuario Auth sigue exigiendo `service_role` |
| Núcleo indoor: hardware real UWB/CSI de este HEAD, captura con verdad independiente y montaje en vivienda | NO PROBADO; el TFG 2025 midió 5/1 en pista, pero sin z_true, CSI ni vivienda |

## Huecos P1 (antes de producción, el piloto puede seguir con controles)

| Hueco | Estado / evidencia |
|---|---|
| iOS sin compilar; 6 XCTest sin ejecutar | SIN COMPILAR |
| Notificaciones: Android Familia solo avisa con la app viva; iOS no notifica; no hay push/FCM | leído en ambas apps |
| CI: 4 workflows, pero Actions con `startup_failure`/BuildFailed desde el 8-dic y sin checks | NO EJECUTADO / ROTO |
| Storage 013 probado solo con esquema `storage` simulado; no se limpian objetos huérfanos del bucket | DISEÑO + test SQL local; NO PROBADO contra Supabase real |
| Rate limit de 012 solo cuenta intentos completados (un RAISE revierte la fila); carreras posibles en cuotas y en la salvaguarda del último admin | leído en 012 |
| La FK de 012 a `auth.users` se añade sin NOT VALID y los CHECKs de 012 se validan al final; ambos pueden fallar si producción tiene datos sucios, y las migraciones previas también traen CHECKs sin ese tratamiento | DISEÑO; no ejecutado sobre datos reales |
| Contraseña precargada en los campos de `FamilyLinkDialog` (Android) y `CloudSettingsView` (iOS) | leído en código; Keystore/Keychain la protegen en reposo, no en pantalla |
| Concurrencia AlertEngine | **CORREGIDO**: bloqueo y test de concurrencia; sin dispositivo real |
| Kiosk | **CORREGIDO**: filtrado de paquetes y desactivación de ADB en provisionado; sin móvil real |
| Servicio local loopback sin despliegue: broker MQTT con auth/TLS solo DISEÑO; UDP CSI sin autenticación de nodos | MEDIDO el guardarraíl de loopback; despliegue NO PROBADO |
| Acuse/resolución de alertas | **CORREGIDO** en la app Familia (Android/iOS); el push real sigue pendiente |

## Huecos P2 (calidad, calibración y verificación)

| Hueco | Estado / evidencia |
|---|---|
| `pendingElderFields` de iOS no se persiste entre arranques | leído en `Models.swift`; SIN COMPILAR |
| Caídas: solo CANDIDATO sintético; umbrales por defecto sin calibrar con caídas reales | SIMULADO |
| BLE/pulsera no instanciada; teleasistencia solo etiqueta y número local | DISEÑO / SIMULADO |
| Geocerca con la última posición (~10 min), no en tiempo real; falta el flag `alarma` por zona | leído en `FenceCore`/servicio |
| BUS EMTUSA: adaptador experimental, no MVP; sin secrets reales responde SIMULADO y no está desplegado | EXPERIMENTAL / SIMULADO |
| Sync | **CORREGIDO**: eliminado el sync de 10 s; queda la nube cada 3 min. Doze/consumo no medidos en móvil real |
| UI #118 bloqueada, HA real sin comisionar y tuning de IMU/CIR/Kalman/GTSAM solo con verdad medida | DISEÑO / NO PROBADO |
| Análisis de mercado en [MERCADO.md](MERCADO.md); hoja de ruta en [ROADMAP.md](ROADMAP.md); no se duplican aquí | MERCADO.md disponible; ROADMAP.md pendiente de aterrizar |

## Cadena ejecutable y lo que no está conectado

```
config validada → UWB/CSI → Consumer → zonas → MotorAlertas/AlertEngine
→ cola SIMULADO → elder_alert_messages → app Familia (lectura)
```

La cadena offline del núcleo (`python3 Indoor-UWB/product/lazarillo.py`) y el
servicio local llaman al mismo Product. La nube LazarilloOS guarda perfiles,
telemetría, avisos, fotos y paradas de bus, pero **ningún aviso sale a una
persona real**: no hay push, no hay SMS/correo autorizado y el 112 sigue
apagado y simbólico. El alta del device, las fotos y el bus están integrados
en código y probados en local; no contra un Supabase real.

## Orden de trabajo recomendado

1. Cerrar P0 de seguridad y seguridad del mayor: PIN offline, SOS al salir de
   pantalla, device único/FK, visibilidad de invitaciones y tokens APNs,
   caducidad del seed y borrado/GDPR.
2. Poner verde el CI y ejecutar Android, iOS, Rust y Supabase en el mismo HEAD.
3. Probar Supabase real (Auth, RLS, Storage, Edge EMTUSA) y el flujo de
   aprovisionamiento completo en un móvil Android.
4. Resolver el canal de aviso real con autorización de Nico y verificación
   legal del 112; hasta entonces, todo sigue SIMULADO.
5. Solo después: hardware UWB/CSI de esta evolución, captura con verdad, HA
   real, calibración y UI #118.
