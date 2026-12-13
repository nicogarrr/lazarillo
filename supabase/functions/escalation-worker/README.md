# escalation-worker - claim y escalado de avisos en bucle

Proceso servidor que cierra el escalado de avisos: reclama los vencidos
(`lazarillo_claim_due_escalations`, 022/028, `SKIP LOCKED`), decide el
paso con la política pura de `_shared/escalation.ts`, envía por
`push-dispatch` y completa o falla el paso
(`lazarillo_complete_escalation` / `lazarillo_fail_escalation`, 028).

Estado: **código y tests con fetch simulado**; no desplegado ni
programado en ningún Supabase real. Diseño completo en
`docs/CANAL-AVISO-REAL.md`.

**Flag:** sin `PUSH_REAL_CHANNEL=1` (defecto) responde
`{flag_off: true, claimed: 0}` y **no reclama nada**: reclamar sin
enviar consumiría los pasos del escalado en silencio. `PUSH_DRY_RUN=1`
tampoco reclama. Desplegar el worker no enciende el canal.

## Contrato

`POST /functions/v1/escalation-worker` — solo servidor: `Authorization:
Bearer <SUPABASE_SERVICE_ROLE_KEY>` o, si se define
`ESCALATION_WORKER_SECRET`, ese secreto (para no poner la service_role
en el cron). Sin `SUPABASE_SERVICE_ROLE_KEY` en el entorno responde
`503` (fail-closed).

Cuerpo opcional: `{ "limit": 50, "max_batches": 5 }` (acotados a
200 y 20). El cron puede no mandar cuerpo.

Respuesta (solo conteos, sin ids/textos/tokens):

```json
{
  "ok": true, "flag_off": false, "dry_run": false, "batches": 1,
  "claimed": 3, "dispatched": 2, "stopped": 1, "rescheduled": 0,
  "failed": 0, "dead": 0, "errors": 0, "truncated": false
}
```

## Cómo decide y qué pasa si algo falla

- «Voy»/«llamo»/resuelto o AVISO acusado: completa sin enviar y detiene.
  CRÍTICO acusado sin voy/llamo sigue escalando (ver no es ir).
  «No puedo» adelanta el paso.
- El texto push es genérico por paso (sin nombre ni detalle del aviso en
  la pantalla de bloqueo). El último paso guía a una persona a llamar
  ella al 112; el sistema nunca llama.
- Entrega parcial (al menos un destino ok) cuenta como enviado. Sin
  entrega, error HTTP/de red o `push-dispatch` en modo simulado:
  `fail` con backoff 1/2/5/10/15 min y dead-letter al llegar a
  `ESCALATION_MAX_ATTEMPTS` (defecto 5). Un aviso en dead-letter deja de
  reclamarse y queda marcado (`escalation_dead_at`) para mirada humana;
  sigue visible en la app.
- Entre pasos ejecutados hay un suelo de 2 min: tras una caída del
  servidor los pasos vencidos no salen todos en el mismo segundo.
- Idempotencia `esc:<aviso>:<paso>:<intento>`: el reintento tras fallo
  no queda deduplicado por la caché de `push-dispatch`.
- Si el worker muere tras reclamar, el vencimiento provisional de
  +15 min del claim hace el aviso reclamable otra vez.

## Variables de entorno

| Variable | Uso |
|---|---|
| `SUPABASE_URL` | URL del proyecto |
| `SUPABASE_SERVICE_ROLE_KEY` | claim/complete/fail y llamada a push-dispatch |
| `PUSH_REAL_CHANNEL` | `1`/`true` enciende el canal real; sin él no reclama |
| `PUSH_DRY_RUN` | `1`/`true`: tampoco reclama |
| `ESCALATION_WORKER_SECRET` | opcional: secreto alternativo para el cron |
| `ESCALATION_BATCH_LIMIT` | avisos por lote (defecto 50, máx. 200) |
| `ESCALATION_MAX_BATCHES` | lotes por invocación (defecto 5, máx. 20) |
| `ESCALATION_MAX_ATTEMPTS` | intentos antes de dead-letter (defecto 5) |
| `ESCALATION_TIMEOUT_MS` | timeout por llamada interna (defecto 15000) |

## Despliegue y programación (pendiente de Supabase real)

Orden: migración 028 → desplegar `push-dispatch` y `escalation-worker`
→ programar cada minuto → encender `PUSH_REAL_CHANNEL` solo con el
piloto listo (onboarding en `docs/CANAL-AVISO-REAL.md`).

```bash
supabase functions deploy push-dispatch --project-ref <ref>
supabase functions deploy escalation-worker --project-ref <ref>
```

Cron con `pg_cron` + `pg_net` (extensiones de Supabase), con el secreto
en Vault, nunca en el repo ni en el SQL versionado:

```sql
-- Ejemplo para el panel SQL del proyecto real; sustituir <ref> y crear
-- antes el secreto 'escalation_worker_secret' en Vault.
select cron.schedule(
  'lazarillo-escalation-worker',
  '* * * * *',
  $$
  select net.http_post(
    url := 'https://<ref>.supabase.co/functions/v1/escalation-worker',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'Authorization', 'Bearer ' || (
        select decrypted_secret from vault.decrypted_secrets
        where name = 'escalation_worker_secret')),
    body := '{}'::jsonb);
  $$);
```

Quién lo vigila: el resumen de conteos queda en los logs de la función;
`dead > 0` o `errors > 0` repetidos exigen mirada humana. Sin cron
programado, el escalado sigue sin ejecutarse aunque el código exista.

## Ensayos

```bash
node --experimental-strip-types supabase/functions/escalation-worker/test.mjs
```

18 casos sin red: flag apagado no reclama, auth solo servidor, envío y
complete, voy detiene, CRÍTICO acusado sigue, no_puedo adelanta, guía
112, backoff/dead-letter, dispatch simulado no consume el paso, bucle
por lotes con tope y no fuga del texto del aviso.
