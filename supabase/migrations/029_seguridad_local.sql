-- ============================================================================
-- 029 — Seguridad local: anon cerrado del todo, viewer sin GPS tras flag,
--       huerfanos de Storage en cola y RGPD exportar/borrar completos.
--
-- Huecos que quedaban (re-auditoria 2026-12-13, docs/SEGURIDAD.md):
--   * Politicas anon de la 002: la 004 las borro y revoco tabla a tabla,
--     pero nada impedia que una politica pilot_* o un grant a anon/public
--     reapareciera (defaults de Supabase en objetos nuevos, reaplicar la
--     002 a mano). Aqui hay barrido final: fuera politicas pilot_*, fuera
--     grants a anon/public en TODO public (tablas, secuencias, funciones)
--     y defaults revocados para lo que nazca despues. La clave anon queda
--     solo para Auth/Storage publico: en public no lee ni ejecuta nada.
--     lazarillo_is_pilot_elder (002) se borra: era un oraculo de ids.
--   * Viewer veia GPS y geocercas (casa) siempre. Flag por mayor
--     elders.viewer_can_see_gps, DEFECTO true (comportamiento actual: la
--     decision de apagarlo es de la familia/Nicolas, no de esta migracion).
--     Con false, un viewer no lee elder_telemetry ni elder_geofences de
--     ese mayor (pierde tambien bateria por API; la exportacion RGPD si
--     le da bateria sin coordenadas) y la exportacion le da coordenadas
--     null. Admin y device no cambian. Residual honesto: band_state.room
--     (interior) sigue visible para viewer; es otro dato y otra decision.
--   * Storage (013): borrar un contacto, cambiar su foto o borrar la
--     familia dejaba el objeto huerfano en contact-photos para siempre
--     (y la foto de un contacto borrado seguia existiendo: RGPD).
--     elder_photo_orphans es la cola: trigger al borrar/cambiar photo_url
--     (tambien en cascade) + backfill de objetos sin referencia. NO se
--     borra de storage.objects por SQL (Supabase: eso deja el fichero en
--     S3); un admin (o service_role, p. ej. tras borrar la familia)
--     lista con lazarillo_photo_orphans(), borra por la Storage API y
--     confirma con lazarillo_photo_orphan_done(). Sin cliente que lo
--     llame aun: la cola hace el huerfano visible y auditable, no magico.
--   * RGPD: la exportacion (023) no incluia avisos caducados (019),
--     confirmaciones (022), volumen (026/027), metadatos de tokens push
--     propios (028, nunca el token) ni columnas de elders/reminders/
--     alertas posteriores a la 015. Ahora si. El borrado (015) borra
--     ademas los tokens push propios de forma explicita (la 028 ya lo
--     hacia por trigger al perder la ultima membresia; esto cubre salir
--     de una familia quedando en otra) y las fotos de familias borradas
--     entran en la cola de huerfanos por el trigger.
--
-- Idempotente. Ensayo: supabase/tests/test_029_seguridad_local.sql
-- (Postgres local con Storage simulado; no contra un Supabase real).
-- ============================================================================

-- 1. Viewer sin GPS tras flag por mayor --------------------------------------
alter table public.elders
    add column if not exists viewer_can_see_gps boolean not null default true;

comment on column public.elders.viewer_can_see_gps is
    'Si false, un viewer no lee telemetria ni geocercas de este mayor ni recibe coordenadas en la exportacion (029). Defecto true = comportamiento anterior; lo cambia un admin.';

grant select (viewer_can_see_gps) on public.elders to authenticated;
grant update (viewer_can_see_gps) on public.elders to authenticated;
grant insert (viewer_can_see_gps) on public.elders to authenticated;

create or replace function public.lazarillo_can_see_gps(p_elder_id text)
returns boolean
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select public.lazarillo_elder_role(p_elder_id) = 'admin'
        or public.lazarillo_is_elder_device(p_elder_id)
        or (public.lazarillo_elder_role(p_elder_id) = 'viewer'
            and coalesce((select e.viewer_can_see_gps
                          from public.elders e where e.id = p_elder_id), true));
$$;

comment on function public.lazarillo_can_see_gps(text) is
    'Admin/device siempre; viewer solo si elders.viewer_can_see_gps (029). Lo usan las politicas de telemetria/geocercas y la exportacion RGPD.';

revoke all on function public.lazarillo_can_see_gps(text) from public;
revoke all on function public.lazarillo_can_see_gps(text) from anon;
grant execute on function public.lazarillo_can_see_gps(text) to authenticated;

drop policy if exists rls_telemetry_select on public.elder_telemetry;
create policy rls_telemetry_select on public.elder_telemetry
    for select to authenticated
    using (public.lazarillo_can_see_gps(elder_id));

drop policy if exists rls_geofences_select on public.elder_geofences;
create policy rls_geofences_select on public.elder_geofences
    for select to authenticated
    using (public.lazarillo_can_see_gps(elder_id));

-- 2. Cola de huerfanos de Storage (fotos de contactos) -----------------------
create table if not exists public.elder_photo_orphans (
    bucket    text not null default 'contact-photos',
    path      text not null,
    elder_id  text,
    family_id uuid,
    reason    text not null check (reason in
        ('contact_deleted', 'photo_replaced', 'unreferenced')),
    queued_at timestamptz not null default now(),
    primary key (bucket, path)
);

comment on table public.elder_photo_orphans is
    'Objetos de contact-photos que ya ningun contacto referencia (029). Se borran por la Storage API y se confirman con lazarillo_photo_orphan_done(); nunca por SQL directo.';

revoke all on public.elder_photo_orphans from public;
revoke all on public.elder_photo_orphans from anon;
revoke all on public.elder_photo_orphans from authenticated;
alter table public.elder_photo_orphans enable row level security;
-- Sin politicas: por API solo se llega via las RPC definer de abajo.

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant select, insert, delete on public.elder_photo_orphans to service_role';
    end if;
end $$;

create or replace function public.lazarillo_photo_orphan_enqueue()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if old.photo_url is null or old.photo_url = '' then
        return old;
    end if;
    if tg_op = 'UPDATE' and new.photo_url is not distinct from old.photo_url then
        return new;
    end if;
    -- Si otro contacto (de cualquier familia) sigue apuntando a la misma
    -- ruta, el objeto no es huerfano.
    if exists (select 1 from public.elder_contacts c
               where c.photo_url = old.photo_url and c.id <> old.id) then
        return old;
    end if;
    insert into public.elder_photo_orphans (bucket, path, elder_id, family_id, reason)
    values ('contact-photos', old.photo_url, old.elder_id,
            (select e.family_id from public.elders e where e.id = old.elder_id),
            case when tg_op = 'DELETE' then 'contact_deleted'
                 else 'photo_replaced' end)
    on conflict (bucket, path) do nothing;
    return old;
end;
$$;

revoke all on function public.lazarillo_photo_orphan_enqueue() from public;
revoke all on function public.lazarillo_photo_orphan_enqueue() from anon;
revoke all on function public.lazarillo_photo_orphan_enqueue() from authenticated;

drop trigger if exists elder_contacts_photo_orphan on public.elder_contacts;
create trigger elder_contacts_photo_orphan
    after update of photo_url or delete on public.elder_contacts
    for each row execute function public.lazarillo_photo_orphan_enqueue();

-- Backfill: objetos ya huerfanos hoy (si el esquema storage existe).
do $$
begin
    if to_regclass('storage.objects') is not null then
        insert into public.elder_photo_orphans (bucket, path, elder_id, family_id, reason)
        select o.bucket_id, o.name, split_part(o.name, '/', 1),
               (select e.family_id from public.elders e
                where e.id = split_part(o.name, '/', 1)),
               'unreferenced'
        from storage.objects o
        where o.bucket_id = 'contact-photos'
          and not exists (select 1 from public.elder_contacts c
                          where c.photo_url = o.name)
        on conflict (bucket, path) do nothing;
    end if;
end $$;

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
    where current_user = 'service_role'
       or (o.family_id is not null
           and public.lazarillo_has_family_role(o.family_id, '{admin}'))
    order by o.queued_at, o.path;
end;
$$;

comment on function public.lazarillo_photo_orphans() is
    'Cola de fotos huerfanas visible para un admin de su familia o service_role (029). Borrar por Storage API y confirmar con lazarillo_photo_orphan_done().';

create or replace function public.lazarillo_photo_orphan_done(
    p_bucket text, p_path text)
returns boolean
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_deleted int;
begin
    if current_user <> 'service_role' and auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    delete from public.elder_photo_orphans o
    where o.bucket = p_bucket and o.path = p_path
      and (current_user = 'service_role'
           or (o.family_id is not null
               and public.lazarillo_has_family_role(o.family_id, '{admin}')));
    get diagnostics v_deleted = row_count;
    return v_deleted > 0;
end;
$$;

comment on function public.lazarillo_photo_orphan_done(text, text) is
    'Confirma que el objeto huerfano ya se borro por la Storage API y lo saca de la cola (029). Admin de su familia o service_role.';

revoke all on function public.lazarillo_photo_orphans() from public;
revoke all on function public.lazarillo_photo_orphans() from anon;
grant execute on function public.lazarillo_photo_orphans() to authenticated;
revoke all on function public.lazarillo_photo_orphan_done(text, text) from public;
revoke all on function public.lazarillo_photo_orphan_done(text, text) from anon;
grant execute on function public.lazarillo_photo_orphan_done(text, text)
    to authenticated;

-- 3. RGPD: exportacion completa (base 023 + 019/022/026/027/028 + GPS) ------
create or replace function public.lazarillo_export_my_data()
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_uid uuid := auth.uid();
    v_families uuid[];
begin
    if v_uid is null then
        raise exception 'auth requerida';
    end if;

    select coalesce(array_agg(m.family_id), '{}'::uuid[])
    into v_families
    from public.family_members m
    where m.user_id = v_uid;

    return jsonb_build_object(
        'exported_at', now(),

        'families', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', f.id,
                'name', f.name,
                'created_at', f.created_at,
                'role', m.role,
                'display_name', m.display_name,
                'joined_at', m.created_at
            ) order by f.created_at, f.id)
            from public.family_members m
            join public.families f on f.id = m.family_id
            where m.user_id = v_uid
        ), '[]'::jsonb),

        'elders', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', e.id,
                'family_id', e.family_id,
                'name', e.name,
                'age', e.age,
                'show_radio_tile', e.show_radio_tile,
                'show_bank_tile', e.show_bank_tile,
                'show_whatsapp_tile', e.show_whatsapp_tile,
                'auto_speakerphone', e.auto_speakerphone,
                'block_unknown_callers', e.block_unknown_callers,
                'doctor_window_until', e.doctor_window_until,
                'device_linked', e.device_user_id is not null,
                'profile', e.profile,
                'profile_overrides', e.profile_overrides,
                'profile_chosen_at', e.profile_chosen_at,
                'profile_version', e.profile_version,
                'consent_at', e.consent_at,
                'consent_text_version', e.consent_text_version,
                'return_home_mode', e.return_home_mode,
                'return_home_delay_min', e.return_home_delay_min,
                'whatsapp_open_mode', e.whatsapp_open_mode,
                'allow_elder_alarms', e.allow_elder_alarms,
                'max_elder_alarms', e.max_elder_alarms,
                'med_escalation_enabled', e.med_escalation_enabled,
                'viewer_can_see_gps', e.viewer_can_see_gps,
                'created_at', e.created_at
            ) order by e.family_id, e.created_at, e.id)
            from public.elders e
            where e.family_id = any (v_families)
        ), '[]'::jsonb),

        'contacts', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', c.id,
                'elder_id', c.elder_id,
                'name', c.name,
                'relation', c.relation,
                'phone', c.phone,
                'photo_url', c.photo_url,
                'sort_order', c.sort_order,
                'is_speed_dial', c.is_speed_dial,
                'auto_answer', c.auto_answer,
                'created_at', c.created_at
            ) order by c.elder_id, c.sort_order, c.id)
            from public.elder_contacts c
            where c.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'reminders', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', r.id,
                'elder_id', r.elder_id,
                'time_hm', r.time_hm,
                'title', r.title,
                'pillbox_photo_url', r.pillbox_photo_url,
                'family_voice_audio_url', r.family_voice_audio_url,
                'is_fasting_alert', r.is_fasting_alert,
                'confirmed_date', r.confirmed_date,
                'active', r.active,
                'fasting_date', r.fasting_date,
                'kind', r.kind,
                'created_by', r.created_by,
                'confirmed_at', r.confirmed_at,
                'med_window_min', r.med_window_min,
                'created_at', r.created_at
            ) order by r.elder_id, r.time_hm, r.id)
            from public.elder_reminders r
            where r.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'geofences', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', g.id,
                'elder_id', g.elder_id,
                'name', g.name,
                'kind', g.kind,
                'latitude', case when public.lazarillo_can_see_gps(g.elder_id)
                                 then g.latitude end,
                'longitude', case when public.lazarillo_can_see_gps(g.elder_id)
                                  then g.longitude end,
                'radius_m', g.radius_m,
                'created_at', g.created_at
            ) order by g.elder_id, g.name, g.id)
            from public.elder_geofences g
            where g.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'telemetry', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', t.elder_id,
                'battery_percent', t.battery_percent,
                'is_charging', t.is_charging,
                'in_quiet_mode', t.in_quiet_mode,
                'morning_checkin_date', t.morning_checkin_date,
                'position_mode', t.position_mode,
                'latitude', case when public.lazarillo_can_see_gps(t.elder_id)
                                 then t.latitude end,
                'longitude', case when public.lazarillo_can_see_gps(t.elder_id)
                                  then t.longitude end,
                'accuracy_m', case when public.lazarillo_can_see_gps(t.elder_id)
                                   then t.accuracy_m end,
                'updated_at', t.updated_at
            ) order by t.elder_id)
            from public.elder_telemetry t
            where t.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'alert_messages', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', a.id,
                'elder_id', a.elder_id,
                'alerta_id', a.alerta_id,
                'nivel', a.nivel,
                'accion', a.accion,
                'destinatarios', a.destinatarios,
                'texto', a.texto,
                'certeza', a.certeza,
                'prioridad_csi', a.prioridad_csi,
                'fall', a.fall,
                'evidencia_origen', a.evidencia_origen,
                'occurred_at', a.occurred_at,
                'received_at', a.received_at,
                'acknowledged_at', a.acknowledged_at,
                'acknowledged_by', a.acknowledged_by,
                'resolved_at', a.resolved_at,
                'resolved_by', a.resolved_by,
                'escalation_step', a.escalation_step,
                'next_escalation_at', a.next_escalation_at,
                'last_escalated_at', a.last_escalated_at,
                'escalation_attempts', a.escalation_attempts,
                'escalation_last_error', a.escalation_last_error,
                'escalation_dead_at', a.escalation_dead_at
            ) order by a.occurred_at, a.id)
            from public.elder_alert_messages a
            where a.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'band_state', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', b.elder_id,
                'tag_id', b.tag_id,
                'room', b.room,
                'zone_state', b.zone_state,
                'band_battery', b.band_battery,
                'last_fall_at', b.last_fall_at,
                'last_fall_certainty', b.last_fall_certainty,
                'seq', b.seq,
                'updated_at', b.updated_at
            ) order by b.elder_id)
            from public.elder_band_state b
            where b.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'band_events', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', b.id,
                'elder_id', b.elder_id,
                'tag_id', b.tag_id,
                'kind', b.kind,
                'room', b.room,
                'zone_state', b.zone_state,
                'band_battery', b.band_battery,
                'fall_certainty', b.fall_certainty,
                'seq', b.seq,
                'source', b.source,
                'occurred_at', b.occurred_at,
                'received_at', b.received_at
            ) order by b.occurred_at, b.id)
            from public.elder_band_events b
            where b.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'tv_requests', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', t.id,
                'elder_id', t.elder_id,
                'kind', t.kind,
                'payload', t.payload,
                'status', t.status,
                'created_by', t.created_by,
                'created_at', t.created_at,
                'updated_at', t.updated_at,
                'processed_at', t.processed_at
            ) order by t.created_at, t.id)
            from public.elder_tv_requests t
            where t.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'bus_stops', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', s.elder_id,
                'idparada', s.idparada,
                'descripcion', s.descripcion,
                'position', s.position,
                'created_at', s.created_at
            ) order by s.elder_id, s.position, s.idparada)
            from public.elder_bus_stops s
            where s.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),
        'events', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', ev.id,
                'elder_id', ev.elder_id,
                'title', ev.title,
                'place', ev.place,
                'event_date', ev.event_date,
                'event_time', ev.event_time,
                'repeat', ev.repeat,
                'remind_day_before', ev.remind_day_before,
                'remind_same_day', ev.remind_same_day,
                'lead_minutes', ev.lead_minutes,
                'version_at', ev.version_at,
                'active', ev.active,
                'schedule_changed_at', ev.schedule_changed_at,
                'created_at', ev.created_at,
                'updated_at', ev.updated_at
            ) order by ev.elder_id, ev.event_date, ev.id)
            from public.elder_events ev
            where ev.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'event_acks', coalesce((
            select jsonb_agg(jsonb_build_object(
                'event_id', ak.event_id,
                'occurrence_date', ak.occurrence_date,
                'elder_id', ak.elder_id,
                'day_before_at', ak.day_before_at,
                'same_day_at', ak.same_day_at,
                'spoken_at', ak.spoken_at,
                'seen_at', ak.seen_at,
                'confirmed_at', ak.confirmed_at,
                'confirm_method', ak.confirm_method,
                'event_version', ak.event_version,
                'phone_zone', ak.phone_zone,
                'updated_at', ak.updated_at
            ) order by ak.elder_id, ak.occurrence_date, ak.event_id)
            from public.elder_event_acks ak
            where ak.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'event_refusals', coalesce((
            select jsonb_agg(jsonb_build_object(
                'event_id', rf.event_id,
                'elder_id', rf.elder_id,
                'version_at', rf.version_at,
                'reason', rf.reason,
                'refused_at', rf.refused_at,
                'updated_at', rf.updated_at
            ) order by rf.elder_id, rf.event_id)
            from public.elder_event_refusals rf
            where rf.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),
        'expired_notices', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', n.elder_id,
                'id', n.id,
                'kind', n.kind,
                'sender', n.sender,
                'known', n.known,
                'call_count', n.call_count,
                'happened_at', n.happened_at,
                'seen_at', n.seen_at,
                'expired_at', n.expired_at,
                'uploaded_at', n.uploaded_at
            ) order by n.elder_id, n.expired_at, n.id)
            from public.elder_expired_notices n
            where n.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'alert_confirmations', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', c.id,
                'message_id', c.message_id,
                'elder_id', c.elder_id,
                'user_id', c.user_id,
                'kind', c.kind,
                'created_at', c.created_at
            ) order by c.elder_id, c.created_at, c.id)
            from public.elder_alert_confirmations c
            where c.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'volume_settings', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', v.elder_id,
                'ring_pct', v.ring_pct,
                'call_pct', v.call_pct,
                'media_pct', v.media_pct,
                'updated_by', v.updated_by,
                'updated_at', v.updated_at
            ) order by v.elder_id)
            from public.elder_volume_settings v
            where v.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'volume_notices', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', v.id,
                'elder_id', v.elder_id,
                'kind', v.kind,
                'grp', v.grp,
                'day', v.day,
                'count', v.count,
                'detail', v.detail,
                'created_at', v.created_at,
                'updated_at', v.updated_at
            ) order by v.elder_id, v.day, v.id)
            from public.elder_volume_notices v
            where v.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        -- Solo metadatos de los tokens PROPIOS: el token es una credencial
        -- de envio y nunca se exporta (criterio de la 015/028).
        'push_tokens', coalesce((
            select jsonb_agg(jsonb_build_object(
                'provider', p.provider,
                'platform', p.platform,
                'created_at', p.created_at,
                'updated_at', p.updated_at
            ) order by p.provider, p.created_at)
            from public.family_push_tokens p
            where p.user_id = v_uid
        ), '[]'::jsonb)

    );
end;
$$;

comment on function public.lazarillo_export_my_data() is
    'Exporta en JSON los datos de las familias del usuario (029: agenda, avisos caducados, confirmaciones, volumen y metadatos de tokens push propios). Sin tokens, codigos de device, invite_code ni palabra secreta; coordenadas solo si lazarillo_can_see_gps. Borrar la cuenta Auth requiere service_role.';

revoke all on function public.lazarillo_export_my_data() from public;
revoke all on function public.lazarillo_export_my_data() from anon;
grant execute on function public.lazarillo_export_my_data() to authenticated;

-- 4. RGPD: borrado (base 015 + tokens push propios explicitos) ---------------
create or replace function public.lazarillo_delete_my_data()
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_uid uuid := auth.uid();
    r record;
    v_admins int;
    v_members int;
begin
    if v_uid is null then
        raise exception 'auth requerida';
    end if;

    -- 1. Pre-validación atómica: ningún borrado parcial.
    for r in
        select m.family_id, m.role
        from public.family_members m
        where m.user_id = v_uid
        order by m.family_id
    loop
        if r.role = 'admin' then
            select count(*) into v_admins
            from public.family_members m
            where m.family_id = r.family_id
              and m.role = 'admin';

            select count(*) into v_members
            from public.family_members m
            where m.family_id = r.family_id;

            if v_admins = 1 and v_members > 1 then
                raise exception 'transfiere o borra la familia';
            end if;
        end if;
    end loop;

    -- 2. Desenlazar cualquier elder que apunte al usuario (device).
    update public.elders e
    set device_user_id = null
    where e.device_user_id = v_uid;

    -- 3. Borrar familias en las que el usuario es el único miembro.
    delete from public.families f
    where f.id in (
        select m.family_id
        from public.family_members m
        where m.user_id = v_uid
          and not exists (
              select 1
              from public.family_members m2
              where m2.family_id = m.family_id
                and m2.user_id <> v_uid
          )
    );

    -- 4. Salir del resto de familias.
    delete from public.family_members m
    where m.user_id = v_uid;

    -- 5. Tokens push propios (028/029): son credenciales de envio a sus
    -- moviles; al borrar sus datos no queda ninguno, aunque siga en otra
    -- familia en la que no era miembro... (si sale de todas, la 028 ya
    -- los borraba por trigger; esto lo hace explicito y total).
    delete from public.family_push_tokens p
    where p.user_id = v_uid;
end;
$$;

comment on function public.lazarillo_delete_my_data() is
    'Borra la membresia del usuario, las familias en las que era el unico miembro (sus fotos entran en la cola de huerfanos, 029) y sus tokens push. Si es el ultimo admin con mas miembros, error. Borrar auth.users requiere service_role.';

revoke all on function public.lazarillo_delete_my_data() from public;
revoke all on function public.lazarillo_delete_my_data() from anon;
grant execute on function public.lazarillo_delete_my_data() to authenticated;

-- 5. Barrido anon/public en todo public (cierre de la 002) -------------------
-- Fuera cualquier politica pilot_* que haya reaparecido y cualquier grant
-- a anon/public en tablas, secuencias y funciones de public. Los grants
-- explicitos a authenticated/service_role no se tocan. Si una funcion
-- futura necesita anon, tendra que concederlo a proposito DESPUES de
-- esta migracion y justificarlo en su cabecera.
drop function if exists public.lazarillo_is_pilot_elder(text);

do $$
declare
    r record;
begin
    for r in
        select schemaname, tablename, policyname
        from pg_policies
        where schemaname = 'public' and policyname like 'pilot\_%'
    loop
        execute format('drop policy if exists %I on %I.%I',
                       r.policyname, r.schemaname, r.tablename);
    end loop;

    if exists (select 1 from pg_roles where rolname = 'anon') then
        for r in
            select c.relname, c.relkind
            from pg_class c
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm', 'S')
        loop
            execute format('revoke all on public.%I from anon, public',
                           r.relname);
        end loop;

        for r in
            select p.oid::regprocedure as sig
            from pg_proc p
            join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = 'public'
        loop
            execute format('revoke all on function %s from anon, public',
                           r.sig);
        end loop;
    end if;
end $$;

-- Lo que nazca despues en public no hereda grants a anon/public por los
-- defaults de Supabase. Guardado: en el ensayo local el rol puede no
-- tener permiso sobre los defaults de otro rol.
do $$
begin
    execute 'alter default privileges in schema public '
          || 'revoke all on tables from anon, public';
    execute 'alter default privileges in schema public '
          || 'revoke all on sequences from anon, public';
    execute 'alter default privileges in schema public '
          || 'revoke all on functions from anon, public';
exception when insufficient_privilege then
    raise notice '029: sin permiso para alter default privileges; revisar defaults de Supabase a mano';
end $$;

notify pgrst, 'reload schema';
