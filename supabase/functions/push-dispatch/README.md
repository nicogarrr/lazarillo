# push-dispatch - notificaciones con adaptadores enchufables

Edge Function para enviar avisos a la familia. No guarda claves ni tokens: los
adaptadores se activan con variables de entorno del proyecto Supabase y los
tokens de dispositivo llegan en la peticion (nunca se registran).

Estado: **codigo y tests con fetch simulado**; no desplegada ni probada contra
FCM/APNs reales. Las apps de familia todavia no registran tokens de push, asi
que este canal queda **preparado pero no conectado** hasta completar el alta de
FCM/APNs y el registro de tokens en Android/iOS.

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
  "targets": [
    { "provider": "fcm", "token": "<token del dispositivo>" },
    { "provider": "apns", "token": "<token del dispositivo>" },
    { "provider": "webhook" }
  ],
  "dry_run": false
}
```

- `idempotency_key` es opcional; si falta se deriva de
  `elder_id|alert_id|action|occurred_at`. Tambien se acepta la cabecera
  `Idempotency-Key`.
- `targets` puede omitirse si `PUSH_WEBHOOK_URL` esta configurado (se usa el
  webhook). `fcm` y `apns` exigen `token`.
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

Errores de peticion: `400` (falta un campo, target invalido, sin targets),
`401` (sin sesion, sesion anonima), `503` (faltan `SUPABASE_*`).

## Autenticacion

- JWT de usuario real de Supabase (se valida contra `auth/v1/user`; la clave
  anon no sirve).
- O `service_role` en `Authorization: Bearer <SUPABASE_SERVICE_ROLE_KEY>` para
  llamadas desde triggers/procesos de servidor. La service role nunca sale al
  cliente.

## Variables de entorno

| Variable | Uso |
|---|---|
| `SUPABASE_URL` | URL del proyecto (verificacion de usuario) |
| `SUPABASE_ANON_KEY` | `apikey` de `auth/v1/user` |
| `SUPABASE_SERVICE_ROLE_KEY` | opcional: aceptar llamadas de servidor |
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
- Las apps de familia no registran tokens de push todavia (Android usa polling
  local; iOS no notifica). Sin ese registro, `push-dispatch` no tiene destinos
  reales.
- La cache de idempotencia no persiste entre instancias/despliegues.
- APNs requiere HTTP/2 y un topic valido; FCM requiere una cuenta de servicio
  con permiso de envio. Nada de esto esta validado aqui.

## Ensayos

```bash
node supabase/functions/push-dispatch/test.mjs
```

14 ensayos sin red: dry-run, webhook, FCM (access token y service account),
APNs (.p8 generada en memoria), idempotencia, auth usuario/anon/service_role,
timeout, errores claros y no fuga de tokens. Resultado medido en Node 24:
**14/14 OK**.
