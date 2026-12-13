# Edge Functions — seguridad, notificaciones y transporte experimental

Funciones Deno del proyecto:

| Función | Estado | Qué hace |
|---|---|---|
| `family-join` | Núcleo | Unirse a una familia con rate limit que cuenta fallos |
| `device-claim` | Núcleo | Vincular el móvil del mayor con rate limit |
| `push-dispatch` | Preparada, sin credenciales reales | FCM HTTP v1, APNs token-based y webhook con dry-run e idempotencia; destinos de `family_push_tokens` (028) + APNs heredados, poda de tokens muertos |
| `escalation-worker` | Preparada, sin desplegar ni programar | Reclama escalados vencidos en bucle (claim 022/028), decide con `_shared/escalation.ts`, envía por push-dispatch y completa/falla con backoff y dead-letter; sin `PUSH_REAL_CHANNEL` no reclama |
| `retention-worker` | Preparada, sin desplegar ni programar | Vacía la cola de huérfanos de Storage por la Storage API y purga retención (030); sin `PHOTO_ORPHAN_DRAIN`/`DATA_RETENTION_ENABLED` no llama a nada, `RETENTION_DRY_RUN` solo cuenta |
| `emtusa-bus` | **Experimental, no MVP** | Bus de Gijón; adaptador de prueba, no se presenta como necesidad central |

La expansión nacional de transporte (NAP/GTFS/GTFS-RT/SIRI) **no está en esta
rama**: si se retoma, vive en la rama local `experimental/transporte-nacional`
y requiere validación de producto, licencias y claves reales.

`family-join` y `device-claim` envuelven las RPC de unión y de vinculación del
móvil con un **rate limit que también cuenta los fallos**. Migración asociada:
`015_security_ack_gdpr.sql`. 0 EUR: free tier de Supabase Functions.

## Por qué no basta el rate limit SQL

En PostgreSQL un `RAISE EXCEPTION` revierte la transacción completa, incluida
la fila de intento insertada por la misma función (es la razón por la que 012
solo cuenta intentos completados). Para contar también los fallos sin
transacciones autónomas, la Edge Function escribe el intento en una petición
REST aparte con **service_role**:

1. Verifica el JWT contra `auth/v1/user` (la clave anon, pública en los APK, no
   sirve como sesión).
2. Cuenta con service_role los intentos de la última hora en
   `family_join_attempts` / `device_claim_attempts`.
3. Si ya está en el límite: `429` con error genérico, sin llamar a la RPC.
4. Llama a la RPC (`lazarillo_join_family` / `lazarillo_claim_device`) **con el JWT
   del llamante**: la RLS y los permisos SQL siguen aplicándose.
5. Si la RPC falla, registra el intento con service_role (los fallos cuentan).
   Si acierta, la propia RPC ya insertó su intento: no se duplica. El registro
   va después de la RPC a propósito: insertarlo antes haría que el límite SQL
   de 012 contase el intento de la Edge Function y rechazase la llamada número
   20 (o 10).

Límites: **20/h** para unirse y **10/h** para vincular un móvil, por usuario
(los mismos números que 012, ahora incluyendo fallos).

Límite conocido: son varias peticiones REST (verificar, contar, RPC y, solo si
falla, insertar el intento); no es una transacción única. Dos peticiones
simultáneas del mismo usuario podrían saltarse el límite por uno. El rate limit
SQL de las RPC sigue ahí como defensa en profundidad. Los intentos bloqueados no
se registran (no alargan el bloqueo); los éxitos y fallos sí, así que las tablas
crecen con el uso y conviene podarlas periódicamente (`pg_cron` o una tarea con
service_role) [no incluido].

## API

### `POST /functions/v1/family-join`

```json
{ "invite_code": "0123456789abcdef0123456789abcdef" }
```

- `200` → `{ "family_id": "<uuid>" }`
- `401` → falta sesión o JWT inválido
- `429` → límite superado
- `400` / `503` → error genérico `no se pudo unir a la familia`

### `POST /functions/v1/device-claim`

```json
{ "elder_id": "carmen-a1b2c3", "code": "0123456789ab" }
```

- `200` → `{ "ok": true }`
- `401` → falta sesión o JWT inválido
- `429` → límite superado
- `400` / `503` → error genérico `no se pudo completar la operación`

Ambas exigen `Authorization: Bearer <JWT de usuario>`; `OPTIONS` responde CORS.
No se registra en logs el cuerpo de la petición (lleva códigos secretos).

## Variables de entorno

Se leen del entorno de Supabase; **no** se hardcodean secretos:

| Variable | Uso |
|---|---|
| `SUPABASE_URL` | URL del proyecto |
| `SUPABASE_ANON_KEY` | `apikey` de las llamadas con el JWT del llamante y de `auth/v1/user` |
| `SUPABASE_SERVICE_ROLE_KEY` | solo para insertar/contar/borrar intentos; nunca sale al cliente |

`service_role` necesita `select, insert` sobre las dos tablas de intentos (contar
y registrar fallos). La migración 015 los concede si el rol existe en Supabase;
en el ensayo local (Postgres sin service_role) se omite.

## Despliegue

```bash
supabase functions deploy family-join --project-ref <ref>
supabase functions deploy device-claim --project-ref <ref>
# opcional: notificaciones (requiere la migracion 028 y los secrets de push-dispatch)
supabase functions deploy push-dispatch --project-ref <ref>
supabase functions deploy escalation-worker --project-ref <ref>
supabase functions deploy retention-worker --project-ref <ref>
# y programar el worker cada minuto (pg_cron/pg_net): ver escalation-worker/README.md
```

Mantén `verify_jwt` activado (por defecto). La función vuelve a validar el JWT
contra `auth/v1/user`, así que la clave anon sola responde `401`.

## Ensayos

- SQL: `supabase/tests/test_015_security_ack_gdpr.sql` (tablas de intentos sin
  grants para anon/authenticated, límites SQL, seed, device único, ack, GDPR).
- Deno: `family-join/test.ts` y `device-claim/test.ts` con `fetch` simulado
  (sin red). Ejecutar con:

```bash
deno test --allow-env family-join/test.ts device-claim/test.ts
```

- Node: `push-dispatch/test.mjs` (29 ensayos, fetch simulado, claves FCM/APNs
  generadas en memoria), `push-dispatch/escalation.test.mjs` (21 evals de
  política) y `escalation-worker/test.mjs` (18 casos de claim en bucle) y
  `retention-worker/test.mjs` (11 casos de huérfanos/retención).
  Ejecutar con:

```bash
node supabase/functions/push-dispatch/test.mjs
```

- Todo junto (push-dispatch + emtusa-bus + family-join/device-claim, con Deno
  si esta y con runner Node si no): `bash scripts/test_edge_functions.sh`.
  Es el comando que debe llamar `ci.yml` cuando el token tenga scope
  workflow; hoy el workflow solo corre push-dispatch (ver `docs/CI.md`).

  o con Docker:

```bash
docker run --rm -v "$PWD/supabase/functions:/functions" -w /functions \
  denoland/deno:alpine deno test --allow-env family-join/test.ts device-claim/test.ts
```
