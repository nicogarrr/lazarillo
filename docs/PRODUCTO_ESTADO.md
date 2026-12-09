# Lazarillo: estado del producto y camino a uno solo

Estado a 2026-12-09, HEAD `22852e00`. Un solo árbol de producto, no una
instalación terminada. Sin hardware nuevo probado ni comprado para esta
evolución (el TFG 2025 sí midió 5 anclas + 1 tag); coste de esta evolución, €0.

Documentos hermanos: [ESTADO-2026-12.md](ESTADO-2026-12.md) (estado
ejecutivo), [ROADMAP.md](ROADMAP.md) (hoja de ruta), [MERCADO.md](MERCADO.md) (análisis de
mercado; no se duplica aquí), [SEGURIDAD.md](SEGURIDAD.md) (amenazas y nube) y
[ARQUITECTURA-LAZARILLOOS.md](ARQUITECTURA-LAZARILLOOS.md). El diario de
integración está en [INTEGRACION.md](../INTEGRACION.md).

Etiquetas de evidencia: **MEDIDO** (campaña de hardware del TFG 2025, tests o
ejecución local con alcance declarado), **SIMULADO** (datos o sistema simulado
detrás), **DISEÑO** (escrito, no ejecutado contra el sistema real), **NO
PROBADO** (sin evidencia suficiente), **SIN COMPILAR** (no hay toolchain o
build hecha aquí).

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
Familia iOS. `supabase/` contiene migraciones, tests SQL y la Edge Function
EMTUSA. Origen MIT en [INTEGRACION.md](../INTEGRACION.md).

| Módulo | Evidencia | Qué está conectado | No probado / pendiente |
|---|---|---|---|
| App del mayor (Android) | 228 `@Test` presentes (conteo estático 2026-12-09; ejecución completa no re-verificada en esta pasada) | kiosk/Device Owner real si se provisiona; SOS con cancelación; caídas como CANDIDATO sintético; teleasistencia como etiqueta; geocerca con última posición; BUS vía Edge Function EMTUSA (real solo con secrets; simulada sin ellos); fotos de contacto; sync de nube cada 3 min y refresco de 10 s con la pantalla de inicio viva | PIN offline roto; rol SMS no garantizado; BLE/pulsera no instanciada; concurrencia/persistencia del AlertEngine; SOS pendiente al salir de pantalla; kiosk no filtra paquetes instalados y deja ADB; sin móvil real |
| App Familia (Android) | 46 `@Test` presentes (conteo estático; ejecución no re-verificada aquí) | 5 pestañas (Estado, Contactos, Medicinas, Su móvil, Avisos) + bus + fotos + Keystore | contraseña precargada en `FamilyLinkDialog`; notifica avisos solo con la app viva; sin push/FCM; sin dispositivo real |
| App Familia (iOS) | 6 XCTest escritos y NO ejecutados; SIN COMPILAR aquí (sin Xcode/toolchain Swift) | 5 pestañas (una de ellas Avisos) + login Supabase + Keychain + descubrimiento de abuelos | compilación y UI sin verificar; contraseña precargada en `CloudSettingsView`; `pendingElderFields` no se persiste; no notifica avisos |
| Supabase (multi-familia) | MEDIDO migraciones 001-014 + RLS en Postgres local (11 ficheros SQL de test, Docker en verde) | Auth email/contraseña, RLS por familia, device por abuelo (011), invitaciones (012), fotos (013), bus (014), log de alertas (006) | sin despliegue real; huecos P0/P1 de RLS, device, invitaciones, Storage y GDPR (abajo) |
| Edge Function `emtusa-bus` | DISEÑO + SIMULADO si faltan secrets | proxy a EMTUSA con verificación de usuario Supabase; credenciales en secrets del servidor | no desplegada ni probada contra EMTUSA real; sin secrets responde llegadas simuladas marcadas `simulado:true` |
| CI | 4 workflows (`ci`, `supabase-tests`, `android-tests`, `ios-build`) | definidos en `.github/workflows/` | Actions con `startup_failure`/BuildFailed desde el 8-dic; no hay checks verdes ni ejecución actual |
| Avisos | MEDIDO motor local y filas en `elder_alert_messages` (006) | motor local + cola que sube a Supabase; la familia lee | todo texto lleva `[Lazarillo SIMULADO]`; no hay acuse ni resolución; 112 y teleasistencia son etiquetas simbólicas |

## Tests y verificación local (2026-12-09)

| Banco | Conteo / estado | Evidencia |
|---|---|---|
| Java `@Test` | 274: 228 app del mayor + 46 Familia Android | conteo estático MEDIDO; ejecución completa no re-verificada en esta pasada |
| XCTest iOS | 6 | escritos; NO ejecutados (sin Xcode) |
| Python | 635 funciones `test_` | conteo estático; subconjuntos ejecutados abajo |
| Rust | 131 `#[test]`: 22 solver + 109 vitals | conteo estático; `cargo` no re-verificado en esta pasada |
| SQL | 11 ficheros de test | Supabase 001-014 en Docker local en verde |
| Escáner de secretos | 0 hallazgos | `Indoor-UWB/security/secretos.py` ejecutado en local |
| Python tools / installer / eldercare / service | 13 / 23 / 29 / 27 | ejecución local en verde |
| Product | 16/17 | ejecución local; el fallo restante es el permiso 0600 en Windows, no lógica de producto |

Un test PASS es evidencia local con alcance declarado, no fidelidad global,
release completo ni garantía médica.

## Migraciones 001-014

| Migración | Qué añade |
|---|---|
| 001 | Base multi-familia: familias, miembros, elders, contactos, recordatorios, geocercas, telemetría y seed de demo |
| 002 | Políticas abiertas del piloto para la clave anon; histórica, sustituida por Auth+RLS de 004 |
| 003 | WhatsApp activado por defecto en el piloto |
| 004 | Auth + RLS multifamilia: roles admin/viewer/device y aislamiento por familia |
| 005 | Eventos de pulsera y peticiones de TV |
| 006 | Log de alertas `elder_alert_messages` (append-only) |
| 007 | Perfiles de simplificación Esencial/Medio/Avanzado |
| 008 | Enlace familia ⇄ LazarilloOS (`abuelo_family_state`, `abuelo_add_elder`) y descubrimiento |
| 009 | Unión a familia sin distinguir mayúsculas |
| 010 | Alta del usuario device por código de un solo uso (12 hex, 24 h) y canje |
| 011 | Device por abuelo: `abuelo_is_elder_device`, backfill conservador y RLS de lectura/escritura del device limitada a su elder |
| 012 | Endurecimiento de invitaciones: código nuevo de 32 hex/90 días, rotación, cuotas, rate limit, salir/borrar familia, FK condicional y CHECKs NOT VALID + VALIDATE |
| 013 | Fotos de contactos: bucket privado `contact-photos` (512 KB, jpeg/png/webp) y políticas de Storage |
| 014 | Paradas de bus EMTUSA del mayor (máx. 4) y políticas; la antigua 012 de bus se renumeró aquí (ya no hay dos 012) |

## Huecos P0 (bloquean piloto real o pueden causar daño)

| Hueco | Estado / evidencia |
|---|---|
| PIN offline roto: `CloudConfigReceiver` exige `url/key/elder_id/elder_name` y rechaza un broadcast solo-PIN; `HomeActivity` abre el panel técnico directo si no hay PIN | leído en código; sin móvil real |
| Rol SMS no garantizado: sin `ROLE_SMS`, el escudo puede no ver todos los SMS; el provisionamiento lo pide como best effort | leído en `SmsNoticeReceiver`/`provision_phone.sh`; sin móvil real |
| SOS pendiente si el mayor sale de la pantalla de ayuda | declarado en auditoría; no re-verificado en dispositivo |
| Todo aviso a personas es SIMULADO: sin canal real, sin acuse ni resolución; 112 y teleasistencia son etiquetas simbólicas; la familia solo lee | MEDIDO el motor y la tabla; NO PROBADO cualquier aviso real |
| `families` y `abuelo_family_state` exponen `invite_code` a viewer/device; el seed `ABUELO01` no caduca | leído en 004/010; el seed sigue en 001 |
| `family_members` expone `apns_voip_token`/`apns_push_token` a cualquier miembro de la familia | leído en 001/004: el SELECT de miembros no oculta columnas |
| Identidad device incompleta: `elders.device_user_id` no es unique/FK; un usuario puede ser device de varios elders; un admin puede escribir `device_user_id` sin claim | leído en 010/011/012 |
| Canje por un miembro existente: conserva su rol y el device anterior ya fue expulsado; no hay transacción que lo impida | leído en 010/012 |
| Sin borrado de cuenta ni GDPR: `abuelo_delete_family` borra la familia, pero no el usuario Auth; no hay exportación ni autoservicio | leído en 012; borrar Auth exige `service_role` |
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
| Concurrencia/persistencia del AlertEngine: el estado se exporta/importa, pero la cola y los ticks en segundo plano tienen reservas de auditoría | MEDIDO tests de persistencia; concurrencia NO PROBADA |
| Kiosk no filtra paquetes instalados y deja ADB disponible | leído en el kiosk; sin móvil real |
| Servicio local loopback sin despliegue: broker MQTT con auth/TLS solo DISEÑO; UDP CSI sin autenticación de nodos | MEDIDO el guardarraíl de loopback; despliegue NO PROBADO |
| Sin acuse ni resolución de alertas en la app Familia: solo lectura del log | leído en la app y la tabla 006 |

## Huecos P2 (calidad, calibración y verificación)

| Hueco | Estado / evidencia |
|---|---|
| `pendingElderFields` de iOS no se persiste entre arranques | leído en `Models.swift`; SIN COMPILAR |
| Caídas: solo CANDIDATO sintético; umbrales por defecto sin calibrar con caídas reales | SIMULADO |
| BLE/pulsera no instanciada; teleasistencia solo etiqueta y número local | DISEÑO / SIMULADO |
| Geocerca con la última posición (~10 min), no en tiempo real; falta el flag `alarma` por zona | leído en `FenceCore`/servicio |
| BUS EMTUSA sin secrets reales: la función responde SIMULADO; no desplegada | DISEÑO / SIMULADO |
| Sync de 10 s y de nube cada 3 min: consumo, Doze y duplicados no medidos en móvil real | leído en `HomeActivity`/`AbueloCoreService`; NO PROBADO |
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
