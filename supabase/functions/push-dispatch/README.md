# push-dispatch - notificaciones con adaptadores enchufables

Edge Function para enviar avisos a la familia. No guarda claves: los
adaptadores se activan con variables de entorno del proyecto Supabase y los
tokens de dispositivo se leen de la BD (028) o llegan en la peticion solo
con service_role (nunca se registran en logs ni en la respuesta).

Estado: **codigo y tests con fetch simulado**; no desplegada ni probada contra
FCM/APNs reales. Desde la 028 las apps tienen el registro de tokens cableado
tras flag apagado (Android `PushTokenCore`, iOS `PushTokenCore`) y los destinos
se leen de `family_push_tokens`; falta el alta de FCM/APNs (Firebase/Apple,
SDK/entitlement) para que exista un token real que registrar. El proceso que
reclama escalados vencidos es `escalation-worker` (sin desplegar ni programar).

**Flag del canal real:** sin `PUSH_REAL_CHANNEL=1` (defecto) ningun envio
sale de verdad aunque haya adaptadores configurados: la respuesta es
`dry_run: true`, `channel: "simulado"`, `flag_off: true`. Encenderlo es una
decision de piloto con onboarding completado, no un efecto de desplegar.
Diseno, escalado y confirmaciones: `docs/CANAL-AVISO-REAL.md`; politica de
escalado pura en `supabase/functions/_shared/escalation.ts` con evals en
`escalation.test.mjs`.

## Contrato

`POST /functions/v1/push-dispatch`

```json
{
  "idempotency_key": "A-0001|escalar|2026-12-09T12:00:00Z",
  "alert_id": "A-0001",
  "elder_id": "carmen-a1b2c3",
  "action": "escalar",
  "level": "AVISO",
  "title": "Aviso de Lazarillo",
  "text": "Carmen necesita ayuda",
  "occurred_at": "2026-12-09T12:00:00Z",
  "dry_run": false
}
```

- `idempotency_key` es opcional; si falta se deriva de
  `elder_id|alert_id|action|occurred_at`. Tambien se acepta la cabecera
  `Idempotency-Key`.
- `targets` **solo se honra con `service_role`** (triggers de servidor). Con
  JWT de usuario se ignora: los destinos se leen de la base de datos (ver
  Autorizacion). Sin destinos en BD ni `PUSH_WEBHOOK_URL`, la respuesta es
  `400`.
- `dry_run` (o `PUSH_DRY_RUN=1`) no hace ninguna llamada de red y devuelve los
  envios planificados.

Respuesta (siempre 200 si la peticion es valida):

```json
{
  "ok": true,
  "dry_run": false,
  "deduplicated": false,
  "deliveries": [
    { "provider": "webhook", "ok": true, "status": 200 },
    { "provider": "fcm", "ok": false, "error": "FCM HTTP 404" }
  ]
}
```

Errores de peticion: `400` (falta un campo, target invalido, sin destinos),
`401` (sin sesion, sesion anonima), `403` (el usuario no pertenece a la
familia del mayor, o el mayor no existe: mismo mensaje, sin oraculo de ids),
`404` (mayor no encontrado, solo con `service_role`), `503` (faltan
`SUPABASE_*` o la autorizacion no esta disponible).

## Autenticacion

- JWT de usuario real de Supabase (se valida contra `auth/v1/user`; la clave
  anon no sirve).
- O `service_role` en `Authorization: Bearer <SUPABASE_SERVICE_ROLE_KEY>` para
  llamadas desde triggers/procesos de servidor. La service role nunca sale al
  cliente.

## Autorizacion

El `elder_id` y los destinos **nunca se toman tal cual del payload**:

1. Con `service_role`, la funcion resuelve `elder_id -> family_id` contra
   `elders` (PostgREST). Si no existe: `403` para usuarios (mismo mensaje que
   un mayor ajeno, sin oraculo) o `404` para `service_role`.
2. Un JWT de usuario exige ademas una fila en `family_members` con ese
   `family_id` y su `user_id`; sin ella, `403` y no se envia nada.
3. Los tokens de destino se leen de `family_push_tokens` (028: FCM/APNs de
   los miembros de la familia) unidos a los `family_members.apns_push_token`
   heredados, sin duplicados. Si la tabla de la 028 aun no existe se sigue
   con heredados/webhook. El campo `targets` del payload solo se honra cuando
   la llamada es `service_role`. Un token que FCM/APNs da por muerto
   (404/410) se borra de la BD (`pruned_tokens` en la respuesta); un target
   del payload nunca toca la BD.

Asi, un usuario autenticado no puede enviar mensajes a tokens elegidos por el
ni sobre mayores ajenos: solo a los dispositivos registrados de su familia.

## Variables de entorno

| Variable | Uso |
|---|---|
| `SUPABASE_URL` | URL del proyecto (verificacion de usuario) |
| `SUPABASE_ANON_KEY` | `apikey` de `auth/v1/user` |
| `SUPABASE_SERVICE_ROLE_KEY` | opcional: aceptar llamadas de servidor |
| `PUSH_REAL_CHANNEL` | `1`/`true` enciende el canal real; sin el, todo es simulado (defecto) |
| `PUSH_DRY_RUN` | `1`/`true` para no enviar nada |
| `PUSH_TIMEOUT_MS` | timeout por envio (por defecto 8000) |
| `PUSH_IDEMPOTENCY_TTL_MS` | TTL de la cache de idempotencia (10 min) |

### FCM HTTP v1

| Variable | Uso |
|---|---|
| `PUSH_FCM_PROJECT_ID` | id del proyecto Firebase |
| `PUSH_FCM_SERVICE_ACCOUNT_JSON` | JSON de la cuenta de servicio (secreto) |
| `PUSH_FCM_ACCESS_TOKEN` | alternativa de corta duracion (tests/rotacion) |
| `PUSH_FCM_ENDPOINT` | override del endpoint (tests) |
| `PUSH_FCM_TOKEN_ENDPOINT` | override del canje OAuth (tests) |

El adapter firma un JWT RS256 con la cuenta de servicio y canjea el token en
`oauth2.googleapis.com`. Nunca se guarda la clave en el repo ni se devuelve.

### APNs token-based

| Variable | Uso |
|---|---|
| `PUSH_APNS_KEY_ID` | key id de la clave .p8 |
| `PUSH_APNS_TEAM_ID` | team id de Apple |
| `PUSH_APNS_PRIVATE_KEY` | contenido PEM de la clave .p8 (secreto) |
| `PUSH_APNS_TOPIC` | bundle id de la app |
| `PUSH_APNS_ENV` | `production` (por defecto) o `sandbox` |
| `PUSH_APNS_ENDPOINT` | override del endpoint (tests) |

El adapter genera un JWT ES256 (valido ~50 min) y envia a
`/3/device/<token>`. Apple exige HTTP/2; verificar soporte en el runtime antes
de produccion.

### Webhook

| Variable | Uso |
|---|---|
| `PUSH_WEBHOOK_URL` | URL HTTPS que recibe el JSON |
| `PUSH_WEBHOOK_TOKEN` | opcional; se envia como `Authorization: Bearer` |
| `PUSH_ALLOW_INSECURE_WEBHOOK` | solo tests: permite `http://` |

## Idempotencia

Cache en memoria del aislado, clave -> respuesta, TTL configurable. Evita
reintentos duplicados del mismo aviso mientras la instancia siga viva. **No es
una garantia distribuida**: dos instancias pueden repetir el envio. Para
reintentar tras un fallo definitivo, usar una clave nueva.

## Limites y bloqueos

- Sin credenciales reales de FCM/APNs no se puede probar entrega real. Los tests
  usan fetch simulado y claves generadas en memoria.
- El registro de tokens esta cableado tras flag apagado en Android/iOS
  (028), pero sin proyecto Firebase (SDK + google-services.json) ni cuenta
  Apple (entitlement aps-environment) no hay token real: Android sigue con
  polling local e iOS sin notificar. Encender el registro es posterior a
  esas cuentas; el envio real exige ademas `PUSH_REAL_CHANNEL`.
- La cache de idempotencia no persiste entre instancias/despliegues.
- APNs requiere HTTP/2 y un topic valido; FCM requiere una cuenta de servicio
  con permiso de envio. Nada de esto esta validado aqui.

## Ensayos

```bash
node supabase/functions/push-dispatch/test.mjs
```

29 ensayos sin red (incluye flag del canal real apagado): dry-run, webhook, FCM (access token y service account),
APNs (.p8 generada en memoria), idempotencia, auth usuario/anon/service_role,
autorizacion (miembro OK, ajeno 403, mayor inexistente 403/404, tokens desde
BD —028 FCM/APNs + heredados, degradacion sin tabla, poda 404/410— y targets
del payload ignorados para usuarios), timeout, errores claros y
no fuga de tokens. Resultado medido en Node 24: **29/29 OK**, mas **21 evals de escalado** (`node escalation.test.mjs`)
y **18 casos del worker** (`../escalation-worker/test.mjs`).
