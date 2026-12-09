-- 016: alta de elder en una familia concreta para admins multi-familia.
-- Sin p_family_id se mantiene el comportamiento anterior (primera familia admin),
-- pero la app pasa la familia seleccionada para no depender del orden aleatorio.
-- Ensayado en Postgres local; no es una migracion de datos.
create or replace function public.lazarillo_add_elder_in_family(p_name text, p_family_id uuid, p_age int default null)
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
    if p_family_id is not null then
        if not public.lazarillo_has_family_role(p_family_id, '{admin}') then
            raise exception 'solo un admin de la familia puede dar de alta a un mayor';
        end if;
        v_family := p_family_id;
    else
        select m.family_id into v_family
        from public.family_members m
        where m.user_id = auth.uid() and m.role = 'admin'
        order by m.id
        limit 1;
        if v_family is null then
            raise exception 'solo un admin de la familia puede dar de alta a un mayor';
        end if;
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

comment on function public.lazarillo_add_elder_in_family(text, uuid, int) is
    'Alta de un mayor en la familia indicada (admin) o en la primera familia admin si p_family_id es null. Maximo 20 elders por familia.';

revoke all on function public.lazarillo_add_elder_in_family(text, uuid, int) from public;
revoke all on function public.lazarillo_add_elder_in_family(text, uuid, int) from anon;
grant execute on function public.lazarillo_add_elder_in_family(text, uuid, int) to authenticated;
