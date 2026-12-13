# retention-worker — vaciado de huérfanos Storage + retención tras flag

Proceso servidor que cierra dos huecos de la 029/030:

1. **Huérfanos de Storage**: lista la cola `elder_photo_orphans`
   (`lazarillo_photo_orphans()`), borra cada objeto por la **Storage API**
   (nunca por SQL: borrar `storage.objects` dejaría el fichero en S3) y
   confirma con `lazarillo_photo_orphan_done()`. Si Storage falla,
   registra el intento con `lazarillo_photo_orphan_failed()` y el
   huérfano sigue en cola para la próxima pasada. Un objeto que ya no
   existe cuenta como `already_gone` y también se confirma. La lista SQL
   excluye rutas que un contacto ha vuelto a referenciar: nunca se borra
   la foto viva de un contacto.
2. **Retención de datos**: llama a `lazarillo_retention_purge(dry_run,
   limit)` (030), que aplica los plazos de la cabecera de la migración
   (avisos terminales 365 d, banda/caducados/volumen/tokens 180 d, TV
   terminal/intentos 90 d, acuses de agenda 365 d, coordenadas de
   telemetría vieja limpias) y devuelve conteos por tabla. Un CRÍTICO sin
   confirmar o con escalado pendiente no caduca nunca por esta vía.

Estado: **código y tests con fetch simulado**; no desplegado ni
programado en ningún Supabase real.

**Flags (defecto apagados; desplegar no enciende nada):**

| Flag | Efecto |
|---|---|
| `PHOTO_ORPHAN_DRAIN=1` | Vacía la cola de huérfanos |
| `DATA_RETENTION_ENABLED=1` | Purga según la política de la 030 |
| `RETENTION_DRY_RUN=1` | Con cualquiera de los dos: solo cuenta, no borra |

Sin ningún flag responde `{flag_off: true}` y no llama a nada. Los plazos
de retención son la propuesta a aprobar por Nicolás/familia antes de
encender `DATA_RETENTION_ENABLED`; el primer paso sensato es
`RETENTION_DRY_RUN=1` y mirar los conteos.

## Contrato

`POST /functions/v1/retention-worker` — solo servidor: `Authorization:
Bearer <SUPABASE_SERVICE_ROLE_KEY>` o, si se define
`RETENTION_WORKER_SECRET`, ese secreto (para no poner la service_role en
el cron). Sin `SUPABASE_SERVICE_ROLE_KEY` en el entorno responde `503`
(fail-closed).

Cuerpo opcional: `{ "orphan_limit": 200, "purge_limit": 5000 }`
(acotados a 1000 y 50000 por tabla). El cron puede no mandar cuerpo.

Respuesta (solo conteos, sin rutas/ids/tokens):

```json
{
  "ok": true, "flag_off": false, "dry_run": false,
  "orphans_listed": 2, "orphans_deleted": 2, "orphans_already_gone": 0,
  "orphans_failed": 0, "orphans_truncated": false,
  "retention": { "alert_messages": 3, "band_events": 10 },
  "retention_truncated": false, "errors": 0
}
```

`truncated: true` = quedaba más trabajo que el límite; la próxima
pasada del cron sigue. Fallo de lista o de purga: `502` con `ok: false`.

## Variables de entorno

| Variable | Uso |
|---|---|
| `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` | Proyecto y clave servidor |
| `RETENTION_WORKER_SECRET` | Secreto alternativo para el cron |
| `PHOTO_ORPHAN_DRAIN` / `DATA_RETENTION_ENABLED` / `RETENTION_DRY_RUN` | Flags de arriba |
| `RETENTION_ORPHAN_LIMIT` / `RETENTION_PURGE_LIMIT` / `RETENTION_TIMEOUT_MS` | Límites por defecto |

## Despliegue y programación (pendiente, decisión de Nicolás)

```bash
supabase functions deploy retention-worker --project-ref <ref>
# secrets: PHOTO_ORPHAN_DRAIN=1 y, tras aprobar plazos y ver un dry-run,
# DATA_RETENTION_ENABLED=1. Programar diario (pg_cron + pg_net), p. ej.:
# select cron.schedule('retention-worker', '17 4 * * *', $$
#   select net.http_post(
#     url := '<SUPABASE_URL>/functions/v1/retention-worker',
#     headers := '{"Authorization": "Bearer <RETENTION_WORKER_SECRET>"}'::jsonb,
#     body := '{}'::jsonb) $$);
```

## Ensayos

```bash
node --experimental-strip-types supabase/functions/retention-worker/test.mjs
# SQL: supabase/tests/test_030_retencion_huerfanos.sql (cadena 001-030)
```
