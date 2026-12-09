-- ============================================================================
-- 015 — Seguridad: seed/legacy, device único, acuse/resolución y GDPR
--
-- Cierra los P0/P1 que quedaban tras 014:
--
--   * SEED/LEGACY: rota el código 'LAZARILLO01' y cualquier invite_code de menos
--     de 16 caracteres a 32 hex (128 bits), con invite_code_rotated_at=now() y
--     invite_code_expires_at=now()+90 días. El código viejo deja de valer en el
--     acto: las familias que ya existían DEBEN RE-COMPARTIR el código nuevo
--     con sus miembros (o rotarlo otra vez desde la app con
--     lazarillo_rotate_invite_code).
--
--   * DEVICE ÚNICO: índice único parcial en elders(device_user_id). Antes de
--     crearlo se desenlazan duplicados conservando el elder más antiguo
--     (created_at, id); los móviles desenlazados deben reclamar de nuevo con
--     lazarillo_claim_device. La función ahora libera el elder anterior del
--     llamante y sus membresías 'device' en otras familias antes de enlazar, y
--     traduce unique_violation (carrera) a un error genérico.
--
--   * ACUSE/RESOLUCIÓN: elder_alert_messages gana acknowledged_at/by y
--     resolved_at/by. lazarillo_ack_alert() solo la pueden usar admin/viewer de la
--     familia del elder; el device y otras familias reciben un error genérico.
--
--   * GDPR: lazarillo_export_my_data() devuelve en JSON los datos de las familias
--     del usuario (sin tokens APNs, códigos de device, invite_code ni la
--     palabra secreta de familia: son credenciales, no datos exportables).
--     lazarillo_delete_my_data() borra su membresía, borra las familias en las
--     que era el único miembro (sin dejar familias huérfanas) y, si es el
--     último admin con más miembros, falla con «transfiere o borra la familia».
--     Borrar el usuario de auth.users NO se hace aquí: requiere service_role
--     (un usuario authenticated no puede borrar su propia cuenta Auth).
--
--   * RATE LIMIT: las tablas de 012 siguen siendo la fuente de verdad. Las
--     Edge Functions family-join/device-claim cuentan antes de la RPC y, si la
--     RPC falla, registran el intento con service_role (así los fallos también
--     cuentan); los éxitos los registra la propia RPC, sin duplicar. Llaman a
--     la RPC con el JWT del llamante. Aquí solo se dan los privilegios mínimos
--     a service_role sobre las tablas de intentos.
--
-- family_state NO incorpora el acuse ni las funciones GDPR a propósito: se
-- llama con frecuencia y no debe crecer con datos personales/volumen. El acuse
-- y la exportación son RPC explícitas (lazarillo_ack_alert,
-- lazarillo_export_my_data, lazarillo_delete_my_data).
--
-- Idempotente. Ensayado en Postgres 16 local con supabase/tests/run_local_tests.sh.
-- ============================================================================

-- 1. Seed y códigos legacy ----------------------------------------------------
-- Cualquier código anterior a 012 (8-12 hex) o el seed 'LAZARILLO01' se rota.
-- No se tocan los códigos nuevos de 32 hex.
update public.families f
set invite_code = replace(gen_random_uuid()::text, '-', ''),
    invite_code_rotated_at = now(),
    invite_code_expires_at = now() + interval '90 days'
where lower(f.invite_code) = 'lazarillo01'
   or length(f.invite_code) < 16;

-- 2. Device único -------------------------------------------------------------
-- Duplicados históricos: 010 permitía que un mismo usuario fuese device de
-- varios elders. Se conserva el más antiguo (created_at, id) y se desenlazan
-- los demás. Esos móviles tendrán que reclamar de nuevo (código de un uso).
update public.elders e
set device_user_id = null
from public.elders k
where e.device_user_id is not null
  and e.device_user_id = k.device_user_id
  and (k.created_at, k.id) < (e.created_at, e.id);

create unique index if not exists elders_device_user_id_uidx
    on public.elders (device_user_id)
    where device_user_id is not null;

comment on index public.elders_device_user_id_uidx is
    'Un usuario Auth solo puede ser el device de UN elder (índice único parcial).';

-- FK opcional a auth.users (Supabase real). En el ensayo local auth.users no
-- existe. Antes de crearla se desenlazan UUIDs históricos que ya no están en
-- auth.users (sin FK podían quedar tras borrar la cuenta con service_role):
-- así la FK puede validarse y no bloquea futuras actualizaciones del elder.
do $$
begin
    if to_regclass('auth.users') is not null then
        update public.elders e
        set device_user_id = null
        where e.device_user_id is not null
          and not exists (
              select 1 from auth.users u where u.id = e.device_user_id
          );

        if not exists (
            select 1
            from pg_constraint c
            where c.conname = 'elders_device_user_id_fkey'
              and c.conrelid = 'public.elders'::regclass
        ) then
            alter table public.elders
                add constraint elders_device_user_id_fkey
                foreign key (device_user_id) references auth.users(id)
                on delete set null
                not valid;
        end if;
    end if;
end $$;

do $$
begin
    if to_regclass('auth.users') is not null
       and exists (
            select 1
            from pg_constraint c
            where c.conname = 'elders_device_user_id_fkey'
              and c.conrelid = 'public.elders'::regclass
       ) then
        begin
            alter table public.elders validate constraint elders_device_user_id_fkey;
        exception when foreign_key_violation then
            raise notice 'elders_device_user_id_fkey queda NOT VALID: hay device_user_id que no existen en auth.users';
        end;
    end if;
end $$;

-- 3. Acuse y resolución de avisos --------------------------------------------
alter table public.elder_alert_messages
    add column if not exists acknowledged_at timestamptz,
    add column if not exists acknowledged_by uuid,
    add column if not exists resolved_at timestamptz,
    add column if not exists resolved_by uuid;

comment on column public.elder_alert_messages.acknowledged_at is
    'Momento en que un admin/viewer de la familia vio/aceptó el aviso.';
comment on column public.elder_alert_messages.acknowledged_by is
    'auth.uid() que aceptó el aviso (sin FK: el usuario Auth puede borrarse con service_role).';
comment on column public.elder_alert_messages.resolved_at is
    'Momento en que un admin/viewer marcó el aviso como resuelto.';
comment on column public.elder_alert_messages.resolved_by is
    'auth.uid() que resolvió el aviso (sin FK: el usuario Auth puede borrarse con service_role).';

create index if not exists elder_alert_messages_elder_ack
    on public.elder_alert_messages (elder_id, acknowledged_at);

-- Acepta (o acepta y resuelve) un aviso. Solo admin/viewer de la familia del
-- elder. El device escribe avisos pero no los acusa: el acuse es de la familia.
-- Errores genéricos para no confirmar ids de avisos de otras familias.
create or replace function public.lazarillo_ack_alert(
    p_message_id bigint,
    p_resolve boolean default false
)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_elder text;
    v_role text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;

    select m.elder_id into v_elder
    from public.elder_alert_messages m
    where m.id = p_message_id;

    if v_elder is null then
        raise exception 'no se pudo actualizar el aviso';
    end if;

    v_role := public.lazarillo_elder_role(v_elder);
    if v_role is null or v_role not in ('admin', 'viewer') then
        raise exception 'no se pudo actualizar el aviso';
    end if;

    update public.elder_alert_messages m
    set acknowledged_at = coalesce(m.acknowledged_at, now()),
        acknowledged_by = coalesce(m.acknowledged_by, auth.uid()),
        resolved_at = case when p_resolve
                           then coalesce(m.resolved_at, now())
                           else m.resolved_at end,
        resolved_by = case when p_resolve
                           then coalesce(m.resolved_by, auth.uid())
                           else m.resolved_by end
    where m.id = p_message_id;

    if not found then
        raise exception 'no se pudo actualizar el aviso';
    end if;
end;
$$;

comment on function public.lazarillo_ack_alert(bigint, boolean) is
    'Acusa (y opcionalmente resuelve) un aviso. Solo admin/viewer de la familia del elder; error genérico para el resto.';

-- 4. GDPR: exportación -------------------------------------------------------
-- Devuelve en un solo JSON los datos de todas las familias del usuario. No
-- incluye tokens APNs, códigos de vinculación de device, invite_code ni
-- secret_family_word (son credenciales/verificadores, no datos del usuario;
-- el archivo exportado se prepara para compartir y no debe llevar secretos). Las claves de pulsera, tele y bus se
-- incluyen además de las mínimas pedidas para que el derecho de acceso sea
-- completo.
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
                'latitude', g.latitude,
                'longitude', g.longitude,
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
                'latitude', t.latitude,
                'longitude', t.longitude,
                'accuracy_m', t.accuracy_m,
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
                'resolved_by', a.resolved_by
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
        ), '[]'::jsonb)
    );
end;
$$;

comment on function public.lazarillo_export_my_data() is
    'Exporta en JSON los datos de las familias del usuario. Sin tokens APNs, códigos de device, invite_code ni palabra secreta de familia. Borrar la cuenta Auth requiere service_role.';

-- 5. GDPR: borrado -----------------------------------------------------------
-- Pre-valida TODAS las familias antes de borrar nada: si en alguna es el
-- último admin y quedan más miembros, falla entero con un mensaje genérico.
-- Familias en las que es el único miembro se borran (cascade); en el resto solo
-- se borra su membresía. No quedan familias sin miembros.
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
end;
$$;

comment on function public.lazarillo_delete_my_data() is
    'Borra la membresía del usuario y las familias en las que era el único miembro. Si es el último admin con más miembros, error «transfiere o borra la familia». Borrar auth.users requiere service_role.';

-- 6. Claim con device único ---------------------------------------------------
create or replace function public.lazarillo_claim_device(p_elder_id text, p_code text)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_family uuid;
    v_old    uuid;
    v_already boolean;
    v_role   text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if (select count(*) from public.device_claim_attempts a
        where a.user_id = auth.uid()
          and a.attempted_at > now() - interval '1 hour') >= 10 then
        raise exception 'no se pudo completar la operación';
    end if;
    if nullif(trim(coalesce(p_code, '')), '') is null then
        raise exception 'código no válido o ya usado';
    end if;
    select e.family_id, e.device_user_id into v_family, v_old
    from public.elders e
    where e.id = p_elder_id;

    -- Cuotas antes de consumir el código: si no cabe, el código sigue vivo.
    if v_family is not null then
        select exists (
            select 1 from public.family_members m
            where m.family_id = v_family
              and m.user_id = auth.uid()
        ) into v_already;
        if v_already then
            select m.role into v_role from public.family_members m
            where m.family_id = v_family and m.user_id = auth.uid();
            if v_role is distinct from 'device' then
                raise exception 'no se pudo completar la operación';
            end if;
        end if;
        if not v_already then
            if (select count(*) from public.family_members m
                where m.user_id = auth.uid()) >= 5 then
                raise exception 'no se pudo completar la operación';
            end if;
            if (select count(*) from public.family_members m
                where m.family_id = v_family) >= 20 then
                raise exception 'no se pudo completar la operación';
            end if;
        end if;
    end if;

    -- Canje atómico: un DELETE que exige código correcto y en plazo. Dos
    -- móviles a la vez: solo uno borra la fila. Mensaje genérico siempre.
    delete from public.elder_device_claims c
    where c.elder_id = p_elder_id
      and c.code = trim(p_code)
      and c.created_at > now() - interval '24 hours';
    if not found then
        -- Limpieza perezosa: el código caducado se borra al primer fallo.
        delete from public.elder_device_claims c
        where c.elder_id = p_elder_id
          and c.created_at <= now() - interval '24 hours';
        raise exception 'código no válido o ya usado';
    end if;
    if v_family is null then
        -- Carrera imposible en la práctica (el código referencia al elder
        -- con on delete cascade): mismo mensaje genérico.
        raise exception 'código no válido o ya usado';
    end if;

    -- Device único: antes de enlazar este elder, liberar cualquier OTRO elder
    -- que apunte al mismo usuario (pudo reclamar en otra familia con 010).
    update public.elders e
    set device_user_id = null
    where e.device_user_id = auth.uid()
      and e.id <> p_elder_id;

    -- Un device pertenece a una sola familia: fuera membresías 'device'
    -- antiguas en otras familias. No se tocan roles admin/viewer.
    delete from public.family_members m
    where m.user_id = auth.uid()
      and m.role = 'device';

    begin
        update public.elders e
        set device_user_id = auth.uid()
        where e.id = p_elder_id;
    exception when unique_violation then
        -- Carrera con otro claim del mismo usuario: error genérico. El raise
        -- revierte también el consumo del código (sigue vivo).
        raise exception 'no se pudo completar la operación';
    end;

    -- R2: el móvil anterior deja de ser device de la familia.
    if v_old is not null and v_old is distinct from auth.uid() then
        delete from public.family_members m
        where m.family_id = v_family
          and m.user_id = v_old
          and m.role = 'device';
    end if;
    insert into public.family_members (family_id, user_id, role, display_name)
    values (v_family, auth.uid(), 'device', 'device')
    on conflict (family_id, user_id) do nothing;

    insert into public.device_claim_attempts (user_id) values (auth.uid());
end;
$$;

comment on function public.lazarillo_claim_device(text, text) is
    'Canje del código de vinculación (12 hex, un solo uso, 24 h): el usuario Auth entra como device, libera cualquier elder anterior del mismo usuario y sustituye al device anterior del elder. Máximo 10 intentos completados/hora.';

-- 7. Privilegios --------------------------------------------------------------
revoke all on function public.lazarillo_ack_alert(bigint, boolean) from public;
revoke all on function public.lazarillo_ack_alert(bigint, boolean) from anon;
grant execute on function public.lazarillo_ack_alert(bigint, boolean) to authenticated;

revoke all on function public.lazarillo_export_my_data() from public;
revoke all on function public.lazarillo_export_my_data() from anon;
grant execute on function public.lazarillo_export_my_data() to authenticated;

revoke all on function public.lazarillo_delete_my_data() from public;
revoke all on function public.lazarillo_delete_my_data() from anon;
grant execute on function public.lazarillo_delete_my_data() to authenticated;

revoke all on function public.lazarillo_claim_device(text, text) from public;
revoke all on function public.lazarillo_claim_device(text, text) from anon;
grant execute on function public.lazarillo_claim_device(text, text) to authenticated;

-- Las Edge Functions family-join/device-claim usan service_role para contar los
-- intentos y registrar los fallos (el éxito lo registra la RPC). service_role
-- no existe en el ensayo local.
do $$
begin
    if to_regrole('service_role') is not null then
        execute 'grant select, insert on public.family_join_attempts to service_role';
        execute 'grant select, insert on public.device_claim_attempts to service_role';
    end if;
end $$;
