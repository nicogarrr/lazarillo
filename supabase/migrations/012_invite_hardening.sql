-- ============================================================================
-- 012 — Endurecimiento de invitaciones, cuotas y borrado (H4)
--
-- Cierra H4 de la auditoría del HEAD 05d0b06d:
--   * invite_code de 128 bits (32 hex) sin depender de pgcrypto en el search_path.
--   * Caducidad de códigos nuevos (90 días). Los códigos existentes quedan con
--     invite_code_expires_at = null (sin caducidad) para no romper el piloto.
--   * Rotación de código solo por un admin (lazarillo_rotate_invite_code).
--   * Cuotas genéricas: 5 familias por usuario, 20 miembros y 20 elders por
--     familia.
--   * Rate limit por usuario: 20 intentos/hora en join y 10/hora en claim,
--     contados en tablas privadas (sin grants ni policies; solo security
--     definer).
--   * Salir de la familia (lazarillo_leave_family) y borrarla (lazarillo_delete_family)
--     con las salvaguardas del último admin.
--   * FK a auth.users(id) on delete cascade SOLO si auth.users existe.
--   * CHECKs NOT VALID + VALIDATE para batería, coordenadas, edad, HH:MM y
--     longitudes máximas.
--
-- LÍMITE CONOCIDO DEL RATE LIMIT: en PostgreSQL un RAISE EXCEPTION revierte la
-- transacción completa, incluida la fila de intento insertada por la misma
-- llamada (es la misma razón por la que 010 no llevaba contador). Por eso aquí
-- se cuentan los intentos que COMPLETAN (los que hacen commit). Para contar
-- también los fallos harían falta transacciones autónomas (dblink/pg_cron),
-- fuera de alcance y no portables al ensayo local.
--
-- BORRAR UN USUARIO AUTH: family_members.user_id tendrá FK a auth.users con
-- on delete cascade (si la tabla existe). Borrar el usuario desde la app exige
-- service_role; un usuario authenticated no puede borrar su propia cuenta Auth
-- ni la de otros. El cascade solo limpia la membresía, no los elders (son de la
-- familia, no del usuario).
--
-- No cambia la semántica de códigos de 010 (12 hex, un solo uso, 24 h).
-- Idempotente. Ensayado solo por revisión estática: aquí no hay Postgres.
-- ============================================================================

-- 1. Códigos de invitación: 128 bits + caducidad ------------------------------
alter table public.families
    alter column invite_code set default replace(gen_random_uuid()::text, '-', '');

alter table public.families
    add column if not exists invite_code_rotated_at timestamptz default now(),
    add column if not exists invite_code_expires_at timestamptz;

-- Los códigos que ya existían no caducan (null). Si una ejecución parcial dejó
-- filas sin rotated_at, se rellena sin tocar invite_code ni expires.
update public.families
set invite_code_rotated_at = coalesce(invite_code_rotated_at, created_at, now())
where invite_code_rotated_at is null;

-- 2. Tablas privadas de intentos ---------------------------------------------
create table if not exists public.family_join_attempts (
    id bigint generated always as identity primary key,
    user_id uuid not null,
    attempted_at timestamptz not null default now()
);
create index if not exists family_join_attempts_user_time
    on public.family_join_attempts (user_id, attempted_at desc);

create table if not exists public.device_claim_attempts (
    id bigint generated always as identity primary key,
    user_id uuid not null,
    attempted_at timestamptz not null default now()
);
create index if not exists device_claim_attempts_user_time
    on public.device_claim_attempts (user_id, attempted_at desc);

alter table public.family_join_attempts enable row level security;
alter table public.device_claim_attempts enable row level security;

-- Nadie fuera de las funciones security definer las lee ni las escribe.
revoke all on public.family_join_attempts from public;
revoke all on public.family_join_attempts from anon;
revoke all on public.family_join_attempts from authenticated;
revoke all on public.device_claim_attempts from public;
revoke all on public.device_claim_attempts from anon;
revoke all on public.device_claim_attempts from authenticated;

-- 3. Rotación de código (solo admin) -----------------------------------------
create or replace function public.lazarillo_rotate_invite_code(p_family_id uuid)
returns text
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_code text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if not public.lazarillo_has_family_role(p_family_id, '{admin}') then
        raise exception 'solo un admin de la familia puede rotar el código';
    end if;
    v_code := replace(gen_random_uuid()::text, '-', '');
    update public.families f
    set invite_code = v_code,
        invite_code_rotated_at = now(),
        invite_code_expires_at = now() + interval '90 days'
    where f.id = p_family_id;
    if not found then
        raise exception 'familia no encontrada';
    end if;
    return v_code;
end;
$$;

comment on function public.lazarillo_rotate_invite_code(uuid) is
    'Rota el código de invitación a 32 hex y 90 días de caducidad. Solo admin de la familia.';

-- 4. Salir de una familia -----------------------------------------------------
create or replace function public.lazarillo_leave_family(p_family_id uuid default null)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_family uuid;
    v_role text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if p_family_id is null then
        select m.family_id into v_family
        from public.family_members m
        where m.user_id = auth.uid()
        order by m.id
        limit 1;
        if v_family is null then
            raise exception 'no perteneces a ninguna familia';
        end if;
        if (select count(*) from public.family_members m
            where m.user_id = auth.uid()) > 1 then
            raise exception 'indica la familia de la que quieres salir';
        end if;
    else
        v_family := p_family_id;
    end if;

    select m.role into v_role
    from public.family_members m
    where m.family_id = v_family
      and m.user_id = auth.uid();
    if v_role is null then
        raise exception 'no perteneces a esa familia';
    end if;

    -- El último admin no puede irse: debe transferir o borrar la familia.
    if v_role = 'admin' then
        if (select count(*) from public.family_members m
            where m.family_id = v_family
              and m.role = 'admin') <= 1 then
            raise exception 'transfiere el rol de admin o borra la familia';
        end if;
    end if;

    -- Un device que se va deja de estar enlazado a su elder.
    if v_role = 'device' then
        update public.elders e
        set device_user_id = null
        where e.family_id = v_family
          and e.device_user_id = auth.uid();
    end if;

    delete from public.family_members m
    where m.family_id = v_family
      and m.user_id = auth.uid();
end;
$$;

comment on function public.lazarillo_leave_family(uuid) is
    'Sale de una familia (la única del usuario si se omite el id). El último admin no puede salir: debe transferir o usar lazarillo_delete_family.';

-- 5. Borrar una familia (solo admin, cascade) --------------------------------
create or replace function public.lazarillo_delete_family(p_family_id uuid)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if not public.lazarillo_has_family_role(p_family_id, '{admin}') then
        raise exception 'solo un admin de la familia puede borrarla';
    end if;
    delete from public.families f where f.id = p_family_id;
end;
$$;

comment on function public.lazarillo_delete_family(uuid) is
    'Borra la familia y todo lo suyo (cascade: miembros, elders, telemetría, pulsera, avisos, peticiones y códigos). Solo admin. Para borrar el usuario Auth hace falta service_role.';

-- 6. Crear familia: 32 hex, 90 días y cuota de 5 ------------------------------
create or replace function public.lazarillo_create_family(p_name text)
returns table (family_id uuid, invite_code text)
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    f_id uuid;
    f_code text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if nullif(trim(p_name), '') is null then
        raise exception 'nombre de familia requerido';
    end if;
    if (select count(*) from public.family_members m
        where m.user_id = auth.uid()) >= 5 then
        raise exception 'no se pudo crear la familia';
    end if;
    insert into public.families (name, invite_code_expires_at)
    values (trim(p_name), now() + interval '90 days')
    returning id into f_id;
    insert into public.family_members (family_id, user_id, role, display_name)
    values (f_id, auth.uid(), 'admin', 'admin');
    select f.invite_code into f_code from public.families f where f.id = f_id;
    return query select f_id, f_code;
end;
$$;

comment on function public.lazarillo_create_family(text) is
    'Crea familia (código 32 hex, caduca a 90 días) y deja admin al creador. Máximo 5 familias por usuario.';

-- 7. Unirse: caducidad, cuotas y rate limit (case-insensitive como 009) ------
create or replace function public.lazarillo_join_family(p_invite_code text)
returns uuid
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    f_id uuid;
    v_expires timestamptz;
    v_already boolean;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if (select count(*) from public.family_join_attempts a
        where a.user_id = auth.uid()
          and a.attempted_at > now() - interval '1 hour') >= 20 then
        raise exception 'no se pudo unir a la familia';
    end if;

    select f.id, f.invite_code_expires_at into f_id, v_expires
    from public.families f
    where lower(f.invite_code) = lower(trim(p_invite_code));
    if f_id is null then
        raise exception 'código de invitación no válido';
    end if;
    if v_expires is not null and v_expires <= now() then
        raise exception 'código de invitación no válido';
    end if;

    select exists (
        select 1 from public.family_members m
        where m.family_id = f_id
          and m.user_id = auth.uid()
    ) into v_already;

    if not v_already then
        if (select count(*) from public.family_members m
            where m.user_id = auth.uid()) >= 5 then
            raise exception 'no se pudo unir a la familia';
        end if;
        if (select count(*) from public.family_members m
            where m.family_id = f_id) >= 20 then
            raise exception 'no se pudo unir a la familia';
        end if;
    end if;

    insert into public.family_members (family_id, user_id, role, display_name)
    values (f_id, auth.uid(), 'viewer', '')
    on conflict (family_id, user_id) do nothing;

    insert into public.family_join_attempts (user_id) values (auth.uid());
    return f_id;
end;
$$;

comment on function public.lazarillo_join_family(text) is
    'Entra como viewer con un código vigente (case-insensitive). Rechaza caducados, respeta 5 familias/usuario y 20 miembros/familia, y limita a 20 intentos completados/hora.';

-- 8. Alta de elder: cuota de 20 por familia ----------------------------------
create or replace function public.lazarillo_add_elder(p_name text, p_age int default null)
returns text
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_family uuid;
    v_base text;
    v_id text;
    v_tries int := 0;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    select m.family_id into v_family
    from public.family_members m
    where m.user_id = auth.uid() and m.role = 'admin'
    order by m.id
    limit 1;
    if v_family is null then
        raise exception 'solo un admin de la familia puede dar de alta a un mayor';
    end if;
    if (select count(*) from public.elders e
        where e.family_id = v_family) >= 20 then
        raise exception 'no se pudo dar de alta al mayor';
    end if;
    if nullif(trim(p_name), '') is null or length(trim(p_name)) < 2 then
        raise exception 'nombre requerido (al menos 2 letras)';
    end if;
    if p_age is not null and (p_age < 0 or p_age > 120) then
        raise exception 'edad fuera de rango (0-120)';
    end if;
    -- El id lo genera el SERVIDOR: base del nombre normalizado + sufijo aleatorio.
    -- elders.id es PK global: un id elegido por el cliente chocaría entre familias,
    -- el error de duplicado confirmaría ids ajenos (oráculo) y permitiría reservarlos.
    -- translate en AMBOS casos antes de lower(): con locale C lower() solo baja
    -- ASCII y la 'Ñ' se quedaría mayúscula (medido en Postgres 14 con locale C).
    v_base := translate(trim(p_name),
        'ÁÉÍÓÚÜÑÀÈÌÒÙÂÊÎÔÛÄËÏÖÜÇáéíóúüñàèìòùâêîôûäëïöüç',
        'AEIOUUNAEIOUAEIOUAEIOUCaeiouunaeiouaeiouaeiouc');
    v_base := lower(v_base);
    -- Marcas combinantes (U+0300-U+036F): el texto puede llegar descompuesto (NFD,
    -- típico de iOS): la 'ñ' sería 'n' + tilde combinante y translate no la ve.
    v_base := regexp_replace(v_base, '[' || chr(768) || '-' || chr(879) || ']', '', 'g');
    v_base := regexp_replace(v_base, '[^a-z0-9]+', '-', 'g');
    v_base := regexp_replace(v_base, '^-+|-+$', '', 'g');
    v_base := left(v_base, 24);
    v_base := regexp_replace(v_base, '-+$', '', 'g');
    if length(v_base) < 2 then
        v_base := 'lazarillo';
    end if;
    loop
        -- gen_random_uuid(): nativo desde PG13, sin pgcrypto. En Supabase real
        -- pgcrypto vive en el esquema extensions y con search_path=public la
        -- funcion gen_random_bytes NO se resolveria (fallaria en produccion).
        v_id := v_base || '-' || substr(replace(gen_random_uuid()::text, '-', ''), 1, 6);
        begin
            insert into public.elders (id, family_id, name, age)
            values (v_id, v_family, trim(p_name), p_age);
            return v_id;
        exception when unique_violation then
            -- Colisión de sufijo (rara): otro intento con sufijo nuevo. El error
            -- de duplicado NUNCA sale al cliente (no hay oráculo de ids).
            v_tries := v_tries + 1;
            if v_tries >= 5 then
                raise;
            end if;
        end;
    end loop;
end;
$$;

comment on function public.lazarillo_add_elder(text, int) is
    'Alta de un mayor en la familia del admin que la llama (máximo 20 elders por familia). El servidor genera el id y lo devuelve para el provisionado USB.';

-- 9. Claim del device: rate limit y cuotas, misma semántica de 010 -----------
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
    update public.elders e
    set device_user_id = auth.uid()
    where e.id = p_elder_id;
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
    'Canje del código de vinculación (12 hex, un solo uso, 24 h): el usuario Auth entra como device, sustituye al anterior y el elder queda enlazado. Máximo 10 intentos completados/hora.';

-- 10. Grants de las funciones -------------------------------------------------
revoke all on function public.lazarillo_rotate_invite_code(uuid) from public;
revoke all on function public.lazarillo_rotate_invite_code(uuid) from anon;
grant execute on function public.lazarillo_rotate_invite_code(uuid) to authenticated;

revoke all on function public.lazarillo_leave_family(uuid) from public;
revoke all on function public.lazarillo_leave_family(uuid) from anon;
grant execute on function public.lazarillo_leave_family(uuid) to authenticated;

revoke all on function public.lazarillo_delete_family(uuid) from public;
revoke all on function public.lazarillo_delete_family(uuid) from anon;
grant execute on function public.lazarillo_delete_family(uuid) to authenticated;

revoke all on function public.lazarillo_create_family(text) from public;
revoke all on function public.lazarillo_create_family(text) from anon;
grant execute on function public.lazarillo_create_family(text) to authenticated;

revoke all on function public.lazarillo_join_family(text) from public;
revoke all on function public.lazarillo_join_family(text) from anon;
grant execute on function public.lazarillo_join_family(text) to authenticated;

revoke all on function public.lazarillo_add_elder(text, int) from public;
revoke all on function public.lazarillo_add_elder(text, int) from anon;
grant execute on function public.lazarillo_add_elder(text, int) to authenticated;

revoke all on function public.lazarillo_claim_device(text, text) from public;
revoke all on function public.lazarillo_claim_device(text, text) from anon;
grant execute on function public.lazarillo_claim_device(text, text) to authenticated;

-- 11. FK a auth.users solo si la tabla existe --------------------------------
do $$
begin
    if to_regclass('auth.users') is not null then
        if not exists (
            select 1
            from pg_constraint c
            where c.conname = 'family_members_user_id_fkey'
              and c.conrelid = 'public.family_members'::regclass
        ) then
            alter table public.family_members
                add constraint family_members_user_id_fkey
                foreign key (user_id) references auth.users(id) on delete cascade;
        end if;
    end if;
end $$;

-- 12. CHECKs (NOT VALID + VALIDATE) ------------------------------------------
-- No se rompen datos de tests: todos los fixtures usan valores válidos.

-- battery 0..100
alter table public.elder_telemetry drop constraint if exists elder_telemetry_battery_check;
alter table public.elder_telemetry
    add constraint elder_telemetry_battery_check
    check (battery_percent is null or battery_percent between 0 and 100) not valid;
alter table public.elder_telemetry validate constraint elder_telemetry_battery_check;

alter table public.elder_band_state drop constraint if exists elder_band_state_battery_range_check;
alter table public.elder_band_state
    add constraint elder_band_state_battery_range_check
    check (band_battery is null or band_battery between 0 and 100) not valid;
alter table public.elder_band_state validate constraint elder_band_state_battery_range_check;

alter table public.elder_band_events drop constraint if exists elder_band_events_battery_range_check;
alter table public.elder_band_events
    add constraint elder_band_events_battery_range_check
    check (band_battery is null or band_battery between 0 and 100) not valid;
alter table public.elder_band_events validate constraint elder_band_events_battery_range_check;

-- latitude -90..90 / longitude -180..180
alter table public.elder_telemetry drop constraint if exists elder_telemetry_lat_check;
alter table public.elder_telemetry
    add constraint elder_telemetry_lat_check
    check (latitude is null or (latitude between -90 and 90)) not valid;
alter table public.elder_telemetry validate constraint elder_telemetry_lat_check;

alter table public.elder_telemetry drop constraint if exists elder_telemetry_lon_check;
alter table public.elder_telemetry
    add constraint elder_telemetry_lon_check
    check (longitude is null or (longitude between -180 and 180)) not valid;
alter table public.elder_telemetry validate constraint elder_telemetry_lon_check;

alter table public.elder_geofences drop constraint if exists elder_geofences_lat_check;
alter table public.elder_geofences
    add constraint elder_geofences_lat_check
    check (latitude between -90 and 90) not valid;
alter table public.elder_geofences validate constraint elder_geofences_lat_check;

alter table public.elder_geofences drop constraint if exists elder_geofences_lon_check;
alter table public.elder_geofences
    add constraint elder_geofences_lon_check
    check (longitude between -180 and 180) not valid;
alter table public.elder_geofences validate constraint elder_geofences_lon_check;

-- age 0..120 (el alta ya lo valida; esto cubre escrituras directas)
alter table public.elders drop constraint if exists elders_age_range_check;
alter table public.elders
    add constraint elders_age_range_check
    check (age is null or (age between 0 and 120)) not valid;
alter table public.elders validate constraint elders_age_range_check;

-- time_hm HH:MM
alter table public.elder_reminders drop constraint if exists elder_reminders_time_hm_check;
alter table public.elder_reminders
    add constraint elder_reminders_time_hm_check
    check (time_hm ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$') not valid;
alter table public.elder_reminders validate constraint elder_reminders_time_hm_check;

-- longitudes máximas: name 120, title 120, text 4000
alter table public.families drop constraint if exists families_name_len_check;
alter table public.families
    add constraint families_name_len_check
    check (length(name) <= 120) not valid;
alter table public.families validate constraint families_name_len_check;

alter table public.family_members drop constraint if exists family_members_display_name_len_check;
alter table public.family_members
    add constraint family_members_display_name_len_check
    check (length(display_name) <= 120) not valid;
alter table public.family_members validate constraint family_members_display_name_len_check;

alter table public.elders drop constraint if exists elders_name_len_check;
alter table public.elders
    add constraint elders_name_len_check
    check (length(name) <= 120) not valid;
alter table public.elders validate constraint elders_name_len_check;

alter table public.elder_contacts drop constraint if exists elder_contacts_name_len_check;
alter table public.elder_contacts
    add constraint elder_contacts_name_len_check
    check (length(name) <= 120) not valid;
alter table public.elder_contacts validate constraint elder_contacts_name_len_check;

alter table public.elder_geofences drop constraint if exists elder_geofences_name_len_check;
alter table public.elder_geofences
    add constraint elder_geofences_name_len_check
    check (length(name) <= 120) not valid;
alter table public.elder_geofences validate constraint elder_geofences_name_len_check;

alter table public.elder_reminders drop constraint if exists elder_reminders_title_len_check;
alter table public.elder_reminders
    add constraint elder_reminders_title_len_check
    check (length(title) <= 120) not valid;
alter table public.elder_reminders validate constraint elder_reminders_title_len_check;

alter table public.elder_alert_messages drop constraint if exists elder_alert_messages_text_len_check;
alter table public.elder_alert_messages
    add constraint elder_alert_messages_text_len_check
    check (length(texto) <= 4000) not valid;
alter table public.elder_alert_messages validate constraint elder_alert_messages_text_len_check;
