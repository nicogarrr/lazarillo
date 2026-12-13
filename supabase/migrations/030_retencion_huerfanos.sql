-- ============================================================================
-- 030 — Cliente de vaciado de huerfanos + retencion de datos tras flag.
--
-- Huecos que quedaban (029 + docs/SEGURIDAD.md):
--   * La cola elder_photo_orphans (029) no tenia cliente: el objeto seguia
--     en Storage hasta que un admin lo borrase a mano. El cliente es la
--     Edge Function retention-worker (service_role): lista con
--     lazarillo_photo_orphans(), borra por la Storage API y confirma con
--     lazarillo_photo_orphan_done(). Aqui la cola gana intentos/error para
--     que un huerfano que siempre falla sea visible y no un bucle mudo, y
--     la lista excluye rutas que un contacto ha vuelto a referenciar tras
--     encolarse (borrarlas dejaria sin foto a un contacto vivo).
--   * Sin retencion definida (P1 antes de usuarios reales): avisos,
--     telemetria de banda, avisos caducados e intentos crecian para
--     siempre. lazarillo_retention_purge() aplica la politica de abajo,
--     SOLO service_role y con dry-run por defecto: sin el flag
--     DATA_RETENTION_ENABLED del worker no se borra nada, y los plazos
--     son la propuesta a aprobar por Nicolas/familia antes de encenderlo.
--
-- Politica propuesta (dias; la purga nunca toca datos vivos):
--   elder_alert_messages (+confirmaciones en cascade)  365, solo si el
--     aviso esta resuelto/acusado, su accion es terminal
--     (resolver/descartar/expirar/silenciada) o esta en dead-letter, y
--     sin escalado pendiente (next_escalation_at null). Un CRITICO sin
--     confirmar no caduca nunca por esta via.
--   elder_expired_notices   180 desde expired_at (red de seguridad: la 019
--     ya poda a los 7 dias al insertar; esto cubre mayores sin inserts)
--   elder_band_events       180 desde received_at (historial de estancias)
--   elder_tv_requests        90 desde updated_at, solo terminales
--     (done/expired/cancelled); pending/sent nunca
--   elder_volume_notices    180 desde day
--   elder_event_acks        365 desde occurrence_date
--   family_join_attempts / device_claim_attempts  90 (la ventana de rate
--     limit es de 1 hora; el resto es solo rastro)
--   family_push_tokens      180 sin refrescar (updated_at); push-dispatch
--     ya poda los muertos al enviar, esto cubre el movil que desaparece
--   elder_telemetry         fila unica por mayor, no historial: si lleva
--     180 dias sin actualizar se limpian coordenadas/precision (la
--     posicion vieja no sirve y es el dato mas sensible); bateria y
--     check-in se quedan.
--   elder_photo_orphans     la cola no caduca: son borrados pendientes.
--     Solo salen de la cola las rutas re-referenciadas por un contacto.
--   No se tocan: elders/familias/contactos/recordatorios/agenda/geocercas
--   (datos vivos de la familia), elder_event_refusals (tombstone de
--   agenda: borrarlo resucitaria citas rechazadas) ni band_state.
--
-- Idempotente. Ensayo: supabase/tests/test_030_retencion_huerfanos.sql
-- (Postgres local con Storage simulado; no contra un Supabase real).
-- ============================================================================

-- 1. Cola de huerfanos: intentos y error visibles ---------------------------
alter table public.elder_photo_orphans
    add column if not exists attempts int not null default 0;
alter table public.elder_photo_orphans
    add column if not exists last_error text;
alter table public.elder_photo_orphans
    add column if not exists last_attempt_at timestamptz;

comment on column public.elder_photo_orphans.attempts is
    'Intentos fallidos de vaciado por la Storage API (030). Un numero alto = huerfano atascado visible, no bucle mudo.';

-- La lista excluye rutas re-referenciadas: si un contacto nuevo apunta a la
-- misma ruta despues de encolarse, el objeto ya no es huerfano. Misma firma
-- que la 029 a proposito: cambiar el tipo de retorno romperia la
-- reaplicacion de la cadena (la 029 recrea la funcion con el tipo viejo).
create or replace function public.lazarillo_photo_orphans()
returns table (bucket text, path text, elder_id text, reason text,
               queued_at timestamptz)
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if current_user <> 'service_role' and auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    return query
    select o.bucket, o.path, o.elder_id, o.reason, o.queued_at
    from public.elder_photo_orphans o
    where (current_user = 'service_role'
           or (o.family_id is not null
               and public.lazarillo_has_family_role(o.family_id, '{admin}')))
      and not exists (select 1 from public.elder_contacts c
                      where c.photo_url = o.path)
    order by o.queued_at, o.path;
end;
$$;

comment on function public.lazarillo_photo_orphans() is
    'Cola de fotos huerfanas para admin de su familia o service_role (029/030). Excluye rutas que un contacto ha vuelto a referenciar. Borrar por Storage API y confirmar con lazarillo_photo_orphan_done().';

revoke all on function public.lazarillo_photo_orphans() from public;
revoke all on function public.lazarillo_photo_orphans() from anon;
grant execute on function public.lazarillo_photo_orphans() to authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function public.lazarillo_photo_orphans() to service_role';
    end if;
end $$;

create or replace function public.lazarillo_photo_orphan_failed(
    p_bucket text, p_path text, p_error text)
returns boolean
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_updated int;
begin
    if current_user <> 'service_role' and auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    update public.elder_photo_orphans o
       set attempts = o.attempts + 1,
           last_error = left(coalesce(p_error, 'error'), 200),
           last_attempt_at = now()
     where o.bucket = p_bucket and o.path = p_path
       and (current_user = 'service_role'
            or (o.family_id is not null
                and public.lazarillo_has_family_role(o.family_id, '{admin}')));
    get diagnostics v_updated = row_count;
    return v_updated > 0;
end;
$$;

comment on function public.lazarillo_photo_orphan_failed(text, text, text) is
    'Registra un intento fallido de vaciado de huerfano (030): intentos+1 y error corto, sin rutas ni datos en el error. Admin de su familia o service_role.';

revoke all on function public.lazarillo_photo_orphan_failed(text, text, text) from public;
revoke all on function public.lazarillo_photo_orphan_failed(text, text, text) from anon;
grant execute on function public.lazarillo_photo_orphan_failed(text, text, text)
    to authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_photo_orphan_failed(text, text, text) to service_role';
        execute 'grant execute on function '
            || 'public.lazarillo_photo_orphan_done(text, text) to service_role';
    end if;
end $$;

-- 2. Indices de purga (barridos por fecha) ----------------------------------
create index if not exists elder_expired_notices_expired
    on public.elder_expired_notices (expired_at);
create index if not exists elder_tv_requests_status_updated
    on public.elder_tv_requests (status, updated_at);
create index if not exists elder_volume_notices_day
    on public.elder_volume_notices (day);
create index if not exists elder_event_acks_occurrence
    on public.elder_event_acks (occurrence_date);
create index if not exists family_push_tokens_updated
    on public.family_push_tokens (updated_at);
create index if not exists family_join_attempts_time
    on public.family_join_attempts (attempted_at);
create index if not exists device_claim_attempts_time
    on public.device_claim_attempts (attempted_at);

-- 3. Purga de retencion (solo service_role, dry-run por defecto) ------------
create or replace function public.lazarillo_retention_purge(
    p_dry_run boolean default true,
    p_limit int default 5000)
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_limit int := least(greatest(coalesce(p_limit, 5000), 1), 50000);
    v_counts jsonb := '{}'::jsonb;
    v_n bigint;
    v_truncated boolean := false;
begin
    -- Solo servidor: ni anon ni authenticated pueden ejecutarla (revoke de
    -- abajo); esto es defensa en profundidad si un grant reaparece.
    if auth.uid() is not null then
        raise exception 'solo servidor';
    end if;

    -- Avisos terminales/resueltos de mas de 365 dias (confirmaciones en
    -- cascade). Nunca con escalado pendiente ni CRITICO sin confirmar.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_alert_messages m
            where m.occurred_at < now() - interval '365 days'
              and m.next_escalation_at is null
              and (m.resolved_at is not null
                   or m.acknowledged_at is not null
                   or m.escalation_dead_at is not null
                   or m.accion in ('resolver', 'descartar', 'expirar',
                                   'silenciada'))
            limit v_limit) s;
    else
        delete from public.elder_alert_messages m
        where m.id in (
            select m2.id from public.elder_alert_messages m2
            where m2.occurred_at < now() - interval '365 days'
              and m2.next_escalation_at is null
              and (m2.resolved_at is not null
                   or m2.acknowledged_at is not null
                   or m2.escalation_dead_at is not null
                   or m2.accion in ('resolver', 'descartar', 'expirar',
                                    'silenciada'))
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('alert_messages', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Avisos caducados de llamada/SMS: 180 dias desde que caducaron.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_expired_notices
            where expired_at < now() - interval '180 days'
            limit v_limit) s;
    else
        delete from public.elder_expired_notices n
        where (n.elder_id, n.id) in (
            select elder_id, id from public.elder_expired_notices
            where expired_at < now() - interval '180 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('expired_notices', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Historial de banda/estancias: 180 dias.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_band_events
            where received_at < now() - interval '180 days'
            limit v_limit) s;
    else
        delete from public.elder_band_events e
        where e.id in (
            select id from public.elder_band_events
            where received_at < now() - interval '180 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('band_events', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Peticiones a la TV terminales: 90 dias. pending/sent nunca.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_tv_requests
            where status in ('done', 'expired', 'cancelled')
              and updated_at < now() - interval '90 days'
            limit v_limit) s;
    else
        delete from public.elder_tv_requests r
        where r.id in (
            select id from public.elder_tv_requests
            where status in ('done', 'expired', 'cancelled')
              and updated_at < now() - interval '90 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('tv_requests', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Avisos de volumen: 180 dias.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_volume_notices
            where day < current_date - 180
            limit v_limit) s;
    else
        delete from public.elder_volume_notices v
        where v.id in (
            select id from public.elder_volume_notices
            where day < current_date - 180
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('volume_notices', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Acuses de agenda pasados: 365 dias desde la cita.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_event_acks
            where occurrence_date < current_date - 365
            limit v_limit) s;
    else
        delete from public.elder_event_acks a
        where (a.event_id, a.occurrence_date) in (
            select event_id, occurrence_date from public.elder_event_acks
            where occurrence_date < current_date - 365
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('event_acks', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Intentos de union/vinculacion: 90 dias (ventana util: 1 hora).
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.family_join_attempts
            where attempted_at < now() - interval '90 days'
            limit v_limit) s;
    else
        delete from public.family_join_attempts a
        where a.id in (
            select id from public.family_join_attempts
            where attempted_at < now() - interval '90 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('join_attempts', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.device_claim_attempts
            where attempted_at < now() - interval '90 days'
            limit v_limit) s;
    else
        delete from public.device_claim_attempts a
        where a.id in (
            select id from public.device_claim_attempts
            where attempted_at < now() - interval '90 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('claim_attempts', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Tokens push sin refrescar en 180 dias: movil desaparecido o app
    -- desinstalada; si vuelve, se registra de nuevo.
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.family_push_tokens
            where updated_at < now() - interval '180 days'
            limit v_limit) s;
    else
        delete from public.family_push_tokens t
        where t.id in (
            select id from public.family_push_tokens
            where updated_at < now() - interval '180 days'
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts || jsonb_build_object('push_tokens', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Telemetria vieja: limpiar coordenadas, no la fila (bateria/check-in
    -- siguen siendo el ultimo estado conocido).
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_telemetry
            where updated_at < now() - interval '180 days'
              and (latitude is not null or longitude is not null
                   or accuracy_m is not null)
            limit v_limit) s;
    else
        update public.elder_telemetry t
           set latitude = null, longitude = null, accuracy_m = null
         where t.elder_id in (
            select elder_id from public.elder_telemetry
            where updated_at < now() - interval '180 days'
              and (latitude is not null or longitude is not null
                   or accuracy_m is not null)
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts
        || jsonb_build_object('telemetry_coords_cleared', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    -- Cola de huerfanos: solo salen las rutas que un contacto ha vuelto a
    -- referenciar (ya no son huerfanas; el objeto se queda).
    if p_dry_run then
        select count(*) into v_n from (
            select 1 from public.elder_photo_orphans o
            where exists (select 1 from public.elder_contacts c
                          where c.photo_url = o.path)
            limit v_limit) s;
    else
        delete from public.elder_photo_orphans o
        where (o.bucket, o.path) in (
            select o2.bucket, o2.path from public.elder_photo_orphans o2
            where exists (select 1 from public.elder_contacts c
                          where c.photo_url = o2.path)
            limit v_limit);
        get diagnostics v_n = row_count;
    end if;
    v_counts := v_counts
        || jsonb_build_object('orphan_queue_rereferenced', v_n);
    v_truncated := v_truncated or v_n >= v_limit;

    return jsonb_build_object(
        'dry_run', p_dry_run,
        'limit', v_limit,
        'truncated', v_truncated,
        'counts', v_counts);
end;
$$;

comment on function public.lazarillo_retention_purge(boolean, int) is
    'Purga de retencion (030): solo service_role, dry-run por defecto, conteos por tabla sin ids. Plazos en la cabecera de la 030; el worker la llama tras DATA_RETENTION_ENABLED.';

revoke all on function public.lazarillo_retention_purge(boolean, int) from public;
revoke all on function public.lazarillo_retention_purge(boolean, int) from anon;
revoke all on function public.lazarillo_retention_purge(boolean, int)
    from authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_retention_purge(boolean, int) to service_role';
    end if;
end $$;
