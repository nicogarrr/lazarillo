-- ============================================================================
-- 011 — El 'device' pertenece a UN mayor, no a toda la familia (H3)
--
-- Hasta 010 el rol 'device' era de familia: el móvil de un mayor podía leer y
-- escribir la telemetría, la pulsera, los avisos y las peticiones de tele de
-- TODOS los mayores de la familia. La auditoría del HEAD 05d0b06d lo marcó
-- como H3. La columna public.elders.device_user_id (010) ya existe: aquí se
-- usa como el enlace real entre un móvil y su mayor.
--
-- Modelo:
--   * lazarillo_is_elder_device(elder_id) es la única puerta del device: exige
--     e.device_user_id = auth.uid() Y que el usuario sea miembro 'device' de
--     la familia de ese mayor.
--   * admin/viewer siguen viendo toda la familia; el device solo su mayor.
--   * Escrituras del device: telemetría, recordatorios (confirmar), pulsera,
--     avisos y consumo de peticiones de tele, solo de su mayor.
--
-- Backfill seguro: SOLO familias con exactamente un elder y un único miembro
-- 'device' reciben device_user_id. Las familias con varios elders se dejan
-- como están (null) a propósito: asignar un móvil a un elder arbitrario sería
-- adivinar. Esos móviles deben reclamarse de nuevo con lazarillo_claim_device()
-- de 010 (código de un solo uso emitido por un admin).
--
-- Idempotente: drop policy if exists + create or replace + if not exists.
-- Ensayado solo por revisión estática: en este entorno no hay Postgres.
-- ============================================================================

-- 1. Helper: ¿el usuario actual es el móvil de ESTE mayor? -------------------
create or replace function public.lazarillo_is_elder_device(p_elder_id text)
returns boolean
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select exists (
        select 1
        from public.elders e
        join public.family_members m
          on m.family_id = e.family_id
         and m.user_id = auth.uid()
         and m.role = 'device'
        where e.id = p_elder_id
          and e.device_user_id = auth.uid()
    );
$$;

comment on function public.lazarillo_is_elder_device(text) is
    'true solo si auth.uid() es el device_user_id del elder y además miembro device de su familia.';

revoke all on function public.lazarillo_is_elder_device(text) from public;
revoke all on function public.lazarillo_is_elder_device(text) from anon;
grant execute on function public.lazarillo_is_elder_device(text) to authenticated;

-- 2. Backfill conservador -----------------------------------------------------
create or replace function public.lazarillo_backfill_device_user_ids()
returns integer
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_count integer;
begin
    with candidatos as (
        select e.family_id,
               min(m.user_id::text)::uuid as user_id
        from public.elders e
        join public.family_members m
          on m.family_id = e.family_id
         and m.role = 'device'
        group by e.family_id
        having count(distinct e.id) = 1
           and count(distinct m.user_id) = 1
    )
    update public.elders e
    set device_user_id = c.user_id
    from candidatos c
    where e.family_id = c.family_id
      and e.device_user_id is null;
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;

comment on function public.lazarillo_backfill_device_user_ids() is
    'Backfill de una sola vez: asigna device_user_id solo en familias con 1 elder y 1 device. Familias con varios elders quedan null y deben reclamar con 010.';

revoke all on function public.lazarillo_backfill_device_user_ids() from public;
revoke all on function public.lazarillo_backfill_device_user_ids() from anon;
revoke all on function public.lazarillo_backfill_device_user_ids() from authenticated;

select public.lazarillo_backfill_device_user_ids();

-- 3. Índices que faltaban -----------------------------------------------------
create index if not exists family_members_user_id_idx
    on public.family_members (user_id);
create index if not exists family_members_family_id_idx
    on public.family_members (family_id);
create index if not exists elders_family_id_idx
    on public.elders (family_id);
create index if not exists elders_device_user_id_idx
    on public.elders (device_user_id);
create index if not exists elder_contacts_elder_id_idx
    on public.elder_contacts (elder_id);
create index if not exists elder_reminders_elder_id_idx
    on public.elder_reminders (elder_id);
create index if not exists elder_geofences_elder_id_idx
    on public.elder_geofences (elder_id);
-- Ya existe desde 005 con este mismo nombre; if not exists lo deja igual.
create index if not exists elder_band_events_elder_time
    on public.elder_band_events (elder_id, occurred_at desc);

-- 4. SELECT: admin/viewer ven la familia; device solo su mayor --------------
-- elders
drop policy if exists rls_elders_select on public.elders;
create policy rls_elders_select on public.elders
    for select to authenticated
    using (
        public.lazarillo_elder_role(id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(id)
    );

-- elder_contacts
drop policy if exists rls_contacts_select on public.elder_contacts;
create policy rls_contacts_select on public.elder_contacts
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_reminders
drop policy if exists rls_reminders_select on public.elder_reminders;
create policy rls_reminders_select on public.elder_reminders
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_geofences
drop policy if exists rls_geofences_select on public.elder_geofences;
create policy rls_geofences_select on public.elder_geofences
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_telemetry
drop policy if exists rls_telemetry_select on public.elder_telemetry;
create policy rls_telemetry_select on public.elder_telemetry
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_band_state
drop policy if exists rls_band_state_select on public.elder_band_state;
create policy rls_band_state_select on public.elder_band_state
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_band_events
drop policy if exists rls_band_events_select on public.elder_band_events;
create policy rls_band_events_select on public.elder_band_events
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_alert_messages
drop policy if exists rls_alert_messages_select on public.elder_alert_messages;
create policy rls_alert_messages_select on public.elder_alert_messages
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_tv_requests
drop policy if exists rls_tv_select on public.elder_tv_requests;
create policy rls_tv_select on public.elder_tv_requests
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

-- 5. Escrituras del device: solo su mayor -----------------------------------
-- elder_telemetry (insert/update)
drop policy if exists rls_telemetry_insert on public.elder_telemetry;
create policy rls_telemetry_insert on public.elder_telemetry
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_telemetry_update on public.elder_telemetry;
create policy rls_telemetry_update on public.elder_telemetry
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

-- elder_reminders: el admin sigue pudiendo; el device solo confirma el suyo.
drop policy if exists rls_reminders_update on public.elder_reminders;
create policy rls_reminders_update on public.elder_reminders
    for update to authenticated
    using (
        public.lazarillo_elder_role(elder_id) = 'admin'
        or public.lazarillo_is_elder_device(elder_id)
    )
    with check (
        public.lazarillo_elder_role(elder_id) = 'admin'
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_band_state (insert/update)
drop policy if exists rls_band_state_insert on public.elder_band_state;
create policy rls_band_state_insert on public.elder_band_state
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_band_state_update on public.elder_band_state;
create policy rls_band_state_update on public.elder_band_state
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

-- elder_band_events (insert; append-only)
drop policy if exists rls_band_events_insert on public.elder_band_events;
create policy rls_band_events_insert on public.elder_band_events
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

-- elder_tv_requests: admin sigue pudiendo; device solo consume las suyas.
drop policy if exists rls_tv_update on public.elder_tv_requests;
create policy rls_tv_update on public.elder_tv_requests
    for update to authenticated
    using (
        public.lazarillo_elder_role(elder_id) = 'admin'
        or public.lazarillo_is_elder_device(elder_id)
    )
    with check (
        public.lazarillo_elder_role(elder_id) = 'admin'
        or public.lazarillo_is_elder_device(elder_id)
    );

-- elder_alert_messages (insert; append-only)
drop policy if exists rls_alert_messages_insert on public.elder_alert_messages;
create policy rls_alert_messages_insert on public.elder_alert_messages
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));
