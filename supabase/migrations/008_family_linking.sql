-- 008 · Enlazar la familia con un LazarilloOS desde la app (Android y iPhone).
--
-- Hasta aquí el alta era SQL a mano: alguien creaba la familia, metía al mayor
-- en public.elders y apuntaba su id en el .env del provisionado USB. La
-- migración 004 ya dejó lazarillo_create_family() y lazarillo_join_family(); faltaban
-- dos piezas para que la app cierre el círculo sin tocar SQL:
--
--   1. lazarillo_family_state(): una sola llamada con el estado de enlace del
--      usuario (su familia, su rol, el código de invitación y los mayores). La
--      app la usa al abrir «Familia y LazarilloOS».
--   2. lazarillo_add_elder(p_name, p_age): el admin da de alta al mayor y el
--      SERVIDOR genera el id (nombre normalizado + sufijo aleatorio), que va en
--      LAZARILLO_ELDER_ID del .env al provisionar su LazarilloOS
--      (scripts/provision_phone.sh + scripts/connect_cloud.sh).
--
-- Flujo completo desde la app: crear cuenta (Supabase Auth) → crear la familia
-- o unirse con el código → el admin da de alta al mayor → provisionar el
-- LazarilloOS por USB con ese elder id → el móvil del mayor aparece en la app
-- de toda la familia.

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
                            jsonb_build_object('id', e.id, 'name', e.name, 'age', e.age)
                            order by e.created_at, e.id)
                         from public.elders e
                         where e.family_id = v_family.id), '[]'::jsonb));
end;
$$;

comment on function public.lazarillo_family_state() is
    'Estado de enlace del usuario autenticado: familia, rol, código de invitación y elders. null si aún no está en ninguna familia.';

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
    'Alta de un mayor en la familia del admin que la llama. El servidor genera el id (nombre normalizado + sufijo) y lo devuelve: es el que va en el .env del provisionado USB de su LazarilloOS.';

revoke all on function public.lazarillo_family_state() from public;
revoke all on function public.lazarillo_add_elder(text, int) from public;
-- En Supabase real las funciones nuevas de public pueden recibir EXECUTE para anon
-- por defecto aunque se revoque de public (nota de auditoría; como hace 004 con
-- lazarillo_is_pilot_elder). Con auth.uid() null fallarían igualmente, pero el
-- privilegio queda limpio. También para lazarillo_join_family (creada en 004 y
-- rehecha en 009 sin este revoke).
revoke all on function public.lazarillo_family_state() from anon;
revoke all on function public.lazarillo_add_elder(text, int) from anon;
revoke all on function public.lazarillo_join_family(text) from anon;
grant execute on function public.lazarillo_family_state() to authenticated;
grant execute on function public.lazarillo_add_elder(text, int) to authenticated;

-- Blindaje de códigos de invitación (nota de auditoría sobre 009): que no puedan
-- coexistir dos códigos que solo difieran en mayúsculas/minúsculas.
create unique index if not exists families_invite_code_lower_uidx
    on public.families (lower(invite_code));
