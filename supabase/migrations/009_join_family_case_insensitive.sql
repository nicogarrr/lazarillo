-- 009 · lazarillo_join_family ignora mayúsculas y minúsculas a los dos lados.
--
-- La 004 bajaba a minúsculas el código tecleado pero lo comparaba tal cual con
-- families.invite_code: un código guardado con mayúsculas (o pegado con
-- mayúsculas por el familiar) no encontraba la familia. Los códigos reales los
-- genera la base en hex minúsculas, pero la comparación debe ser insensible a
-- mayúsculas en los DOS lados (detectado al construir «Familia y LazarilloOS»).

create or replace function public.lazarillo_join_family(p_invite_code text)
returns uuid
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    f_id uuid;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    select f.id into f_id from public.families f
    where lower(f.invite_code) = lower(trim(p_invite_code));
    if f_id is null then
        raise exception 'código de invitación no válido';
    end if;
    insert into public.family_members (family_id, user_id, role, display_name)
    values (f_id, auth.uid(), 'viewer', '')
    on conflict (family_id, user_id) do nothing;
    return f_id;
end;
$$;

-- create or replace conserva los grants; se repiten por claridad (como en 004).
revoke all on function public.lazarillo_join_family(text) from public;
grant execute on function public.lazarillo_join_family(text) to authenticated;
