# Canal de aviso real y producto piloto

Estado: 2026-12-13. Diseño e implementación **tras flag, apagado por
defecto**. Nada de esto enciende un canal real por sí solo: encenderlo es
una decisión de piloto de Nicolás (ver «Decisiones pendientes»).

## El problema, sin maquillar

- Los avisos del móvil del mayor suben a `elder_alert_messages` (006) con la
  marca `[Lazarillo SIMULADO]` y la familia los lee en la app.
- Familia Android sondea cada 60 s con la app viva y cada 5 min con la app
  cerrada (`AlertsPollScheduler`, alarma inexacta: Doze puede retrasarla).
  iOS no notifica avisos.
- `push-dispatch` tiene adaptadores FCM/APNs/webhook probados con fetch
  simulado, pero las apps no registran tokens y no hay credenciales
  reales. Solo el device del mayor o un admin pueden dispararlo (un
  viewer no), con enums cerrados, `data` minimizada y límite de envíos.
- El acuse/resolución existe (015). Lo que faltaba: un canal que llegue a
  una persona, escalado si nadie responde, y confirmaciones con significado
  («voy», «llamo», «no puedo»), no solo «visto».

## Decisión de diseño: real sin cuentas nuevas

FCM exige proyecto Firebase y APNs exige cuenta de desarrollador Apple:
cuentas nuevas, fuera del alcance autorizado. El canal real del piloto se
construye con lo que ya existe:

| Pieza | Transporte | Estado |
|---|---|---|
| Aviso mayor → nube | Supabase `elder_alert_messages` (device autenticado, RLS) | existe |
| Nube → familia Android | sondeo 60 s / 5 min + notificación local | existe; se refuerza (canal emergencias) |
| Nube → familia iOS | sin push: la app muestra al abrir | registro APNs cableado tras flag (028); bloqueado por cuenta Apple/entitlement |
| Servidor → familia (webhook) | `push-dispatch` adaptador webhook HTTPS | existe, tras flag |
| Servidor → familia (FCM/APNs) | adaptadores listos + destinos de `family_push_tokens` (028) | bloqueado por cuentas/credenciales y SDK/entitlement en apps |
| Escalado en servidor | `escalation-worker`: claim en bucle → decisión → envío → complete/fail | código y tests; sin desplegar ni programar (cron), tras el mismo flag |
| Emergencia | cadena de llamadas entre personas + guía 112 | política nueva; nunca automático |

El webhook permite conectar, sin cuenta nueva en Lazarillo, un destino que
la familia ya tenga (p. ej. su propio servidor o automatización doméstica).
No se recomienda un servicio público de terceros para datos de salud/
seguridad de un mayor: sería ceder el aviso a quien no debe verlo.

## El flag

`PUSH_REAL_CHANNEL` (variable de entorno de la Edge Function):

- **Apagado (defecto):** `push-dispatch` no envía nada aunque haya
  adaptadores configurados. Responde `dry_run: true`,
  `channel: "simulado"`, `flag_off: true` y los envíos planificados.
- **Encendido (`1`/`true`):** envía de verdad por los adaptadores
  configurados y responde `channel: "real"`.

Desplegar código nunca enciende el canal. Encenderlo exige, antes, el
onboarding de abajo completado con esa familia concreta.

## Escalado de emergencia

Política pura en `supabase/functions/_shared/escalation.ts`, con evals en
`supabase/functions/push-dispatch/escalation.test.mjs` (21 casos):

| Nivel | Pasos (min desde el aviso) |
|---|---|
| CRITICO | 0 avisar familia → 2 reavisar → 5 cadena de llamadas → 10 guía de emergencia a una persona |
| AVISO | 0 avisar → 15 reavisar → 60 cadena de llamadas |
| VIGILANCIA | resumen, no interrumpe |
| INFO | nunca escala |

Reglas que no se negocian:

- Un CRITICO nunca se silencia por horario nocturno.
- El sistema **nunca llama al 112 ni a teleasistencia por su cuenta**: el
  último paso guía a una persona para que decida y llame ella
  (`docs/EMERGENCIAS-112.md`).
- «Voy» o «llamo» detienen el escalado. «No puedo» lo acelera.
- Acusar («me encargo» sin decir voy/llamo) detiene un AVISO, pero un
  CRITICO acusado sin acción confirmada sigue escalando: ver no es ir.
- Nivel desconocido no escala (falla cerrado).

Estado en BD (migraciones 022+025+028): `escalation_step`,
`next_escalation_at`, `last_escalated_at`, intentos/dead-letter (028) y
`lazarillo_claim_due_escalations()` para que un proceso de servidor
reclame vencidos con `SKIP LOCKED` sin duplicar envíos. Desde la 025 el
escalado arranca solo al abrir el aviso (+2 min CRITICO, +15 AVISO) y se
detiene al resolver el motor, acusar un AVISO o confirmar voy/llamo;
acusar un CRITICO no lo detiene.

El proceso que reclama en bucle ya existe en código:
`supabase/functions/escalation-worker` reclama por lotes, decide con la
política de arriba, envía por `push-dispatch` con texto genérico (sin
nombre ni detalle en la pantalla de bloqueo) y completa el paso o lo
falla con backoff 1/2/5/10/15 min y dead-letter a los 5 intentos
(marcado para mirada humana, nunca reintento infinito). Con el flag
apagado **no reclama**: los pasos no se consumen sin enviar. Falta
desplegarlo y programarlo cada minuto en un Supabase real
(pg_cron/pg_net, secreto en Vault; ejemplo en su README) y decidir
quién vigila `dead`/`errors` en sus logs.

## Productor nuevo: medicinas sin confirmar (027)

Desde la 027 el móvil también produce avisos AVISO cuando una toma de
medicina pasa su ventana (30/60/120 min, defecto 60) sin confirmar,
solo si un admin encendió `elders.med_escalation_enabled` (apagado por
defecto). Entra por esta misma vía —`AlertEngine` → `elder_alert_messages`
→ sondeo/webhook, escalado y confirmaciones de arriba— sin canal nuevo
ni aviso duplicado: una alerta por toma, que la confirmación tardía
cierra. Contrato en `docs/MEDICINAS-ESCALADO.md`.

## Confirmaciones de la familia

Migración 022: tabla `elder_alert_confirmations` + RPC
`lazarillo_confirm_alert(p_message_id, p_kind)` con
`kind ∈ {voy, llamo, no_puedo, resuelto}`. Solo admin/viewer de la familia;
error genérico para el resto (sin oráculo de ids). «Voy»/«llamo» acusan y
detienen el escalado; «resuelto» resuelve; «no puedo» adelanta el
vencimiento a ahora. Idempotente por (aviso, persona, tipo). La familia lee
las confirmaciones de su mayor por RLS; nadie escribe por API directa.

Cliente: Familia Android e iOS ya tienen «Voy» / «Llamo» / «No
puedo» en Avisos llamando a esta RPC, junto a «Me encargo»/«Resolver»
vía 015. En iOS está escrito sin compilar y sigue sin notificar
(hueco declarado de notificaciones iOS).

## Registro de tokens push (028, tras flag apagado)

`family_push_tokens` guarda un token por usuario/proveedor/dispositivo
(FCM y APNs, varios móviles por familiar), sin acceso por API directa:
las apps escriben con `lazarillo_register_push_token()` (solo los
propios, validación por proveedor, tope 10), borran con
`lazarillo_unregister_push_token()` y `push-dispatch` lee con
service_role uniendo los APNs heredados de `family_members`. Un token
que FCM/APNs da por muerto (404/410) se poda de la BD. Al perder la
última membresía (GDPR) los tokens se borran con ella.

En las apps el registro está cableado pero apagado:
`PushTokenCore.REGISTRATION_ENABLED = false` (Android, sin SDK de
Firebase todavía: la fuente de token devuelve null) y
`PushTokenCore.registrationEnabled = false` (iOS, ni pide permiso ni se
registra en APNs sin entitlement). Orden de encendido cuando haya
cuentas: 028 aplicada → funciones desplegadas → Firebase/APNs con
SDK/entitlement en las apps → flag de registro en apps → cron del
worker → `PUSH_REAL_CHANNEL` con el piloto listo. Registrar tokens no
enciende el envío.

## Onboarding piloto (mayor + familia)

Ninguna familia entra al canal real sin completar esto, en persona o por
videollamada, con el mayor presente si puede:

**Familia (15 min):**
1. Instalar Familia, crear cuenta, unirse a la familia con el código.
2. Activar notificaciones y quitar la app de la optimización de batería
   (sin esto, el sondeo de 5 min puede llegar tarde; decirlo claro).
3. Aviso de prueba: el mayor pulsa AYUDA en modo prueba; la familia lo
   recibe, confirma «voy» y comprueba que el escalado se detiene.
4. Segundo aviso de prueba sin confirmar: ver el reaviso a los 2 min.
5. Acordar la cadena de llamadas: orden de personas y quién es el último
   recurso. Acordar qué pasa de noche.
6. Firmar/aceptar el consentimiento del piloto: qué datos suben, quién los
   ve, cómo salir (exportar/borrar ya existe, 015).

**Mayor (10 min, lenguaje llano, sin tecnicismos):**
1. «Este botón pide ayuda a tu familia. No llama a la policía ni a una
   ambulancia: avisa a [nombres].»
2. Practicar una vez con la familia delante.
3. «Si te equivocas, no pasa nada: tu familia te llamará y se aclara.»
4. Dejar el móvil cargando siempre en el mismo sitio; qué hacer si se
   apaga o se queda sin cobertura (el aviso no sale: decirlo).

**Criterio de salida del piloto:** 2 semanas, ≥1 aviso de prueba semanal
recibido y confirmado, cero avisos reales perdidos sin explicación, y la
familia dice que lo quiere seguir usando. Sin eso, no se amplía.

## Accesibilidad

- Familia Android: canal de notificación «Emergencias» con importancia alta
  y vibración para CRITICO, separado del canal «Avisos»; el nivel va en
  texto, nunca solo en color (la pestaña Avisos ya pinta el distintivo con
  texto).
- Textos de aviso en lenguaje llano, sin siglas: quién, qué, cuándo y qué
  se espera de ti («Confirma si vas tú»).
- Objetivos táctiles grandes en acciones de confirmación y compatibilidad
  con TalkBack (descripción de contenido en cada aviso) — pendiente de
  verificación en dispositivo real.
- El mayor no tiene que aprender nada nuevo: el botón AYUDA ya existe; el
  canal real no añade pantallas a su móvil.

## Qué sigue sin estar probado (honesto)

- Sin móvil real ni Supabase real: todo lo anterior es código + tests
  locales (Node, SQL local). La entrega real depende del sondeo y de la
  batería del móvil de cada familiar.
- iOS sigue sin notificar: una familia solo-iPhone no tiene canal real
  hasta APNs (cuenta Apple + entitlement) o una alternativa aceptada. El
  registro del token está cableado tras flag, sin compilar aquí.
- El worker de escalado está escrito y probado con fetch simulado, pero
  no desplegado ni programado: sin cron en un Supabase real el escalado
  sigue sin ejecutarse. Android tampoco tiene token FCM real sin
  proyecto Firebase.
- La marca `[Lazarillo SIMULADO]` sigue en los textos hasta que el piloto
  autorice retirarla familia a familia.

## Decisiones pendientes de Nicolás

1. Encender `PUSH_REAL_CHANNEL` para la primera familia piloto (y cuál).
2. ¿Cuenta Firebase (FCM) y/o Apple Developer (APNs) para push de verdad,
   o el piloto se queda con sondeo + webhook?
3. Destino webhook del piloto, si lo hay (servidor propio/automatización),
   o ninguno.
4. Desplegar y programar el worker de escalado (código listo) en el
   Supabase real: cron cada minuto, secreto en Vault y quién vigila
   dead-letter/errores.
5. Retirar la marca `[Lazarillo SIMULADO]` solo para familias del piloto
   con onboarding completo, o mantenerla hasta salir del piloto.
6. Consentimiento del piloto: texto legal y quién lo revisa (datos de
   salud/seguridad de un mayor, RGPD).
7. Cadena de llamadas y último recurso por defecto, y si teleasistencia
   entra como paso humano guiado.
8. iOS: aceptar el hueco en el piloto o priorizar APNs.

## Re-puntuación propuesta (con evidencia, no medición)

Base auditoría 2026-12-13: global ~0,60, madurez piloto 0,35.

Con este frente fusionado (flag + escalado + confirmaciones + evals +
onboarding documentado), sin móvil/Supabase reales todavía:

- Madurez piloto: 0,35 → **0,45** propuesto. Sube por: canal con flag
  seguro, escalado con política probada (21 evals), confirmaciones con
  significado y onboarding/criterio de salida escritos. No sube más porque
  la entrega real sigue sin medirse en un móvil y iOS no notifica.
- Global: 0,60 → **0,62** propuesto (el frente es una parte del repo).

Para pasar de propuesta a medición: una familia piloto con onboarding
completo, avisos de prueba recibidos/confirmados en móvil real y Supabase
real, y re-auditoría sobre eso.
