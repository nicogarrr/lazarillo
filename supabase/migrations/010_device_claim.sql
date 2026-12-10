-- ============================================================================
-- 010 — Alta del usuario 'device' del LazarilloOS (código de vinculación)
--
-- Hueco C4 de la auditoría 9 dic: la 004 exige que el móvil del mayor entre
-- con un usuario Auth de rol 'device', pero NADA creaba ese usuario ni lo
-- metía en family_members: el provisionado USB no podía conectar (RLS daba
-- vacío/401) y connect_cloud.sh invitaba a parar en la 003 (políticas
-- abiertas) para salir del paso.
--
-- v2 (auditoría 9 dic, D1): el código de vinculación NO vive en
-- public.elders: la policy de la 004 da SELECT de toda la tabla a cualquier
-- authenticated y un viewer leía el código en claro y se hacía pasar por el
-- móvil (reproducido: claim con el código + alerta CRITICO forjada). El
-- código vive ahora en public.elder_device_claims, tabla SIN grants para
-- anon/authenticated y SIN policies: solo la tocan las funciones
-- security definer de abajo. (Revocar la columna en elders rompería el
-- select=* de la app Familia; tabla aparte es más limpio.)
--
-- Modelo (sin tocar SQL a mano, como la 008):
--   1. El admin pide un código para su mayor: lazarillo_device_invite()
--      → 12 hex, UN SOLO USO, caduca a las 24 h. SIN contador de intentos:
--      un contador dentro de la función que lanza la excepción se desharía
--      con el rollback del savepoint de plpgsql (medido); harían falta
--      transacciones autónomas, fuera de alcance. La defensa real es el
--      espacio de 48 bits + un solo uso + caducidad.
--   2. El provisionado USB crea el usuario Auth del móvil (signup con la
--      clave anon, scripts/connect_cloud.sh) y llama a
--      lazarillo_claim_device(): el usuario entra en family_members con rol
--      'device', el elder registra su device_user_id, el código se consume
--      y el device ANTERIOR (si lo había) sale de family_members (R2).
--
-- El error de claim es GENÉRICO ("código no válido o ya usado"): distinguir
-- elder inexistente de código equivocado sería un oráculo de ids ajenos.
--
-- Seguro re-ejecutar (idempotente). Ensayado en Postgres local, no contra
-- ningún Supabase real.
-- ============================================================================

alter table public.elders add column if not exists device_user_id uuid;

create table if not exists public.elder_device_claims (
    elder_id   text primary key references public.elders(id) on delete cascade,
    code       text not null,
    created_at timestamptz not null default now()
);
-- Nadie lee ni escribe esta tabla salvo las funciones de abajo (definer).
alter table public.elder_device_claims enable row level security;
revoke all on public.elder_device_claims from public;
revoke all on public.elder_device_claims from anon;
revoke all on public.elder_device_claims from authenticated;

-- 1. El admin de la familia del mayor genera (o rota) su código.
create or replace function public.lazarillo_device_invite(p_elder_id text)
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
    if public.lazarillo_elder_role(p_elder_id) is distinct from 'admin' then
        raise exception 'solo un admin de su familia puede vincular el móvil de un mayor';
    end if;
    v_code := substr(replace(gen_random_uuid()::text, '-', ''), 1, 12);
    insert into public.elder_device_claims (elder_id, code, created_at)
    values (p_elder_id, v_code, now())
    on conflict (elder_id) do update
        set code = excluded.code, created_at = now();
    return v_code;
end;
$$;

comment on function public.lazarillo_device_invite(text) is
    'Genera/rota el código de un solo uso (12 hex, 24 h) para vincular el LazarilloOS de un mayor. Solo admin de su familia.';

-- 2. El usuario Auth recién creado del móvil canjea el código: entra en la
--    familia con rol 'device', el elder registra su móvil y el device
--    anterior pierde su membresía (R2).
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
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if nullif(trim(coalesce(p_code, '')), '') is null then
        raise exception 'código no válido o ya usado';
    end if;
    select e.family_id, e.device_user_id into v_family, v_old
    from public.elders e
    where e.id = p_elder_id;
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
    -- Deuda declarada: un mismo usuario podría canjear códigos de varias
    -- familias (estaría en varias como 'device'). No se fuerza de momento:
    -- el código lo da el admin de cada familia, caduca y es de un solo uso.
end;
$$;

comment on function public.lazarillo_claim_device(text, text) is
    'Canje del código de vinculación (un solo uso, 24 h): el usuario Auth del LazarilloOS entra como device, sustituye al device anterior y el elder queda enlazado. Error genérico anti-oráculo.';

-- 3. family_state ahora dice si cada mayor tiene móvil enlazado y, SOLO al
--    admin, el código de vinculación pendiente (un viewer no lo ve ni por
--    aquí ni por la tabla: elder_device_claims no tiene grants).
create or replace function public.lazarillo_family_state()
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_member record;
    v_family record;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    -- Un usuario debería estar en una sola familia; si tuviera varias, vale la primera.
    select m.family_id, m.role into v_member
    from public.family_members m
    where m.user_id = auth.uid()
    order by m.id
    limit 1;
    if not found then
        return null;
    end if;
    select f.id, f.name, f.invite_code into v_family
    from public.families f
    where f.id = v_member.family_id;
    return jsonb_build_object(
        'family_id',   v_family.id,
        'family_name', v_family.name,
        'invite_code', v_family.invite_code,
        'role',        v_member.role,
        'members',     (select count(*) from public.family_members m
                        where m.family_id = v_family.id),
        'elders',      coalesce((select jsonb_agg(
                            jsonb_build_object(
                                'id', e.id, 'name', e.name, 'age', e.age,
                                'device_linked', e.device_user_id is not null,
                                'device_code',
                                case when v_member.role = 'admin'
                                     then c.code else null end)
                            order by e.created_at, e.id)
                         from public.elders e
                         left join public.elder_device_claims c
                                on c.elder_id = e.id
                         where e.family_id = v_family.id), '[]'::jsonb));
end;
$$;

comment on function public.lazarillo_family_state() is
    'Estado de enlace del usuario autenticado: familia, rol, código de invitación y elders (con móvil enlazado y, solo para admin, código de vinculación pendiente). null si aún no está en ninguna familia.';

revoke all on function public.lazarillo_device_invite(text) from public;
revoke all on function public.lazarillo_claim_device(text, text) from public;
revoke all on function public.lazarillo_family_state() from public;
-- En Supabase real las funciones nuevas de public pueden recibir EXECUTE para
-- anon por defecto aunque se revoque de public (nota de auditoría de la 008).
revoke all on function public.lazarillo_device_invite(text) from anon;
revoke all on function public.lazarillo_claim_device(text, text) from anon;
revoke all on function public.lazarillo_family_state() from anon;
grant execute on function public.lazarillo_device_invite(text) to authenticated;
grant execute on function public.lazarillo_claim_device(text, text) to authenticated;
grant execute on function public.lazarillo_family_state() to authenticated;
