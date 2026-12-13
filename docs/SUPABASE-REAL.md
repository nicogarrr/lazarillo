# Supabase real: aplicar y verificar las migraciones

Estado: 2026-12-13. Procedimiento para un proyecto Supabase **real** con
`scripts/supabase_remote_check.sh`. No se ha ejecutado contra ningun proyecto
Supabase real desde este entorno (no hay credenciales). Si se ha ejecutado,
via Docker `postgres:16` con los stubs de Supabase (roles `anon`/`authenticated`/
`service_role`, `auth.uid()` y `storage`): **16 migraciones aplicadas**,
`--check` con checksums verdes, objetos presentes y reaplicacion idempotente
(`0 aplicadas, 16 ya estaban`). Eso valida el script, no un proyecto real.

## 1. Que hace y que no hace

El script:

- Aplica todas las migraciones `supabase/migrations/*.sql` en orden (001-028 a 2026-12-13; el historial guarda el nombre completo). El volumen remoto nació como `022_remote_volume` y se renumeró a `026_remote_volume` por colisión con `022_alert_escalation_confirmations` (#244 fusionada antes que #245): una base que ya aplicó el nombre viejo reaplica la 026 con el nuevo —es idempotente— y la fila vieja del historial queda huérfana sin efecto; `--check` solo verifica los ficheros presentes.
- Guarda version, nombre, checksum SHA-256 y fecha en
  `lazarilloos.applied_migrations`.
- En modo `--check` compara checksums y falla si una migracion falta o cambio
  despues de aplicarse.
- Verifica que existen las tablas y funciones clave.
- Con `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`, verifica por REST que las
  tablas y RPC responden con `service_role`.

No hace:

- No despliega Edge Functions (`supabase functions deploy ...` es aparte).
- No ejecuta los tests RLS contra produccion. Esos tests viven en
  `supabase/tests/run_local_tests.sh` y se corren en un Postgres local/Docker.
- No sustituye a la CLI de Supabase ni a su historial
  `supabase_migrations.schema_migrations`.
- No hace copias de seguridad, rollback ni restauracion point-in-time.
- No gestiona secretos ni claves: todo se lee del entorno y nunca se imprime.

## 2. Requisitos

| Requisito | Detalle |
|---|---|
| Proyecto Supabase | Un proyecto de staging o produccion con backups recientes |
| `SUPABASE_DB_URL` | Cadena Postgres directa o del session pooler. Evita el transaction pooler para DDL |
| `SUPABASE_URL` | `https://<ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | Solo para verificar REST; nunca sale del entorno |
| `psql` | Cliente PostgreSQL (o `PSQL_BIN` apuntando al binario) |
| `curl` | Para la verificacion REST |
| `bash` | Git Bash/WSL/Linux/macOS |
| Red/TLS | Acceso al host de base de datos y a la API del proyecto |

La `service_role` salta RLS: tratala como credencial de administrador. No la
pegues en issues, chats, capturas ni en el historial del shell. Usa
`read -s` o un gestor de secretos.

## 3. Procedimiento

### 3.1 Preparar el entorno (sin escribir secretos en el repo)

```bash
read -r -s -p "SUPABASE_DB_URL: " SUPABASE_DB_URL; echo
read -r -s -p "SUPABASE_SERVICE_ROLE_KEY: " SUPABASE_SERVICE_ROLE_KEY; echo
export SUPABASE_DB_URL SUPABASE_SERVICE_ROLE_KEY
export SUPABASE_URL="https://<ref>.supabase.co"
```

No uses un `.env` versionado. Si usas un `.env` local, comprueba que esta en
`.gitignore` y no lo subas.

### 3.2 Staging primero

1. Haz un backup/snapshot del proyecto (Dashboard o `pg_dump`).
2. Ejecuta el modo de verificacion para ver el estado:

   ```bash
   bash scripts/supabase_remote_check.sh --check
   ```

   En un proyecto nuevo fallara porque aun no existe el historial; es lo
   esperado.
3. Aplica:

   ```bash
   bash scripts/supabase_remote_check.sh --apply
   ```

4. Verifica de nuevo:

   ```bash
   bash scripts/supabase_remote_check.sh --check
   ```

5. Si no quieres tocar la API REST, usa `--apply --db-only`. En ese caso solo se
   exige `SUPABASE_DB_URL`.

### 3.3 Produccion

Repite el mismo orden con mantenimiento y backup. Las migraciones son
idempotentes, pero algunas hacen DDL (`alter table`, indices, triggers) y pueden
tomar locks. No las lances en hora punta.

### 3.4 Edge Functions

El script no despliega funciones. Despues de migrar:

```bash
supabase functions deploy family-join --project-ref <ref>
supabase functions deploy device-claim --project-ref <ref>
supabase functions deploy emtusa-bus --project-ref <ref>
supabase functions deploy push-dispatch --project-ref <ref>
supabase functions deploy escalation-worker --project-ref <ref>
```

La 028 (tokens push + complete/fail del escalado) va **antes** de desplegar
`push-dispatch`/`escalation-worker`. El worker ademas hay que programarlo
cada minuto (pg_cron/pg_net, secreto en Vault) y no reclama nada hasta
encender `PUSH_REAL_CHANNEL`: ver `supabase/functions/escalation-worker/README.md`.

Configura los secrets con `supabase secrets set` (nunca en el repo). Ver
`supabase/functions/*/README.md`.

## 4. Que verifica exactamente

Tablas:

`families`, `family_members`, `elders`, `elder_contacts`, `elder_reminders`,
`elder_geofences`, `elder_telemetry`, `elder_band_events`, `elder_band_state`,
`elder_tv_requests`, `elder_alert_messages`, `elder_bus_stops`,
`elder_device_claims`, `family_join_attempts`, `device_claim_attempts`.

Funciones:

`lazarillo_join_family`, `lazarillo_claim_device`, `lazarillo_device_invite`,
`lazarillo_ack_alert`, `lazarillo_bus_stops_limit`,
`lazarillo_rotate_invite_code`, `lazarillo_leave_family`,
`lazarillo_delete_family`, `lazarillo_export_my_data`,
`lazarillo_delete_my_data`, `lazarillo_add_elder_in_family`.

REST (con `service_role`): las tablas anteriores con `select=*&limit=1`
responden `200`, y el OpenAPI de PostgREST expone las RPC principales.

## 5. Limites y riesgos

- **Historial propio**: el script no lee el historial de la CLI de Supabase. Si
  el proyecto se migro con la CLI, `--check` no encontrara
  `lazarilloos.applied_migrations` y fallara. En ese caso, o se usa la CLI, o se
  aplica este script en un proyecto nuevo/staging y se documenta la decision.
- **Checksums**: si una migracion ya aplicada se edita, `--check` y `--apply`
  fallan a proposito. No se reaplica automaticamente una migracion cambiada.
- **Sin rollback**: no hay `down` migrations. Para revertir, restaurar backup.
- **RLS no probado en produccion**: los tests SQL de RLS se ejecutan en local.
  Un `--check` verde no demuestra que las politicas se comporten bien con datos
  reales.
- **REST no es RLS**: la verificacion REST usa `service_role`, que salta RLS.
  Demuestra que la tabla/RPC existe y responde, no que un usuario normal vea lo
  correcto.
- **Entorno**: el script se ha ejecutado via Docker `postgres:16` con stubs de
  Supabase, no contra un proyecto real. Queda **NO PROBADO** contra staging/
  produccion hasta correrlo con credenciales reales.
- **Secretos**: no se imprimen, pero `psql`/`curl` pueden fallar mostrando parte
  de la URL si la cadena esta mal formada. Revisa la salida antes de pegarla en
  un issue.

## 6. Checklist antes de decir "Supabase real OK"

- [ ] Backup/snapshot reciente.
- [ ] `--apply` ejecutado en staging y `--check` verde.
- [ ] `supabase/tests/run_local_tests.sh` verde en local/Docker.
- [ ] Tests RLS de `supabase/tests/test_*.sql` revisados y verdes en local.
- [ ] Edge Functions desplegadas y secretos configurados.
- [ ] Prueba manual con un usuario real (no `service_role`) en la app.
- [ ] Claves rotadas si se compartieron durante la sesion.
- [ ] Registro de version/fecha del despliegue.

Sin estos pasos, el estado es "script preparado", no "proyecto real validado".

## 7. Enlaces

- [CI.md](CI.md): bancos locales y bloqueo de GitHub Actions.
- [SEGURIDAD.md](SEGURIDAD.md): amenazas y RLS.
- `supabase/tests/run_local_tests.sh`: migraciones + RLS en Postgres local.
- `supabase/functions/README.md`: funciones y variables de entorno.
