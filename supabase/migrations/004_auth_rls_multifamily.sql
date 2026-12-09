-- ============================================================================
-- 004 — Supabase Auth + RLS por familia (multifamilia)
--
-- Sustituye las políticas piloto de 002, donde la clave anon leía y escribía
-- TODA la familia piloto ("treat the key like a family password"): cualquiera
-- con la clave del proyecto veía contactos, recordatorios y la última
-- posición GPS del mayor, y podía modificarla.
--
-- Desde esta migración:
--   * La clave anon ya no lee ni escribe nada (privilegios revocados).
--   * Todo acceso exige un usuario de Supabase Auth que sea miembro de la
--     familia (family_members.user_id = auth.uid()).
--   * Roles por familia:
--       admin  app Familia: CRUD completo de los datos de SU familia.
--       viewer app Familia: solo lectura de SU familia.
--       device el móvil del mayor (LazarilloOS): lee su configuración,
--              escribe su telemetría y confirma sus recordatorios.
--   * Multifamilia: ninguna política menciona UUIDs concretos; una familia
--     nueva se crea con lazarillo_create_family() y se entra con
--     lazarillo_join_family(invite_code).
--
-- Cambio que exige en las apps (documentado en .env.example): el móvil del
-- mayor inicia sesión con su usuario 'device' y la app Familia con el
-- usuario personal; la clave anon sola ya no sirve para sincronizar.
--
-- Seguro re-ejecutar (idempotente). Ensayado en Postgres local, no contra
-- ningún Supabase real.
-- ============================================================================

-- 0. El móvil del mayor entra como miembro con rol 'device'.
alter table public.family_members drop constraint if exists family_members_role_check;
alter table public.family_members add constraint family_members_role_check
    check (role in ('admin', 'viewer', 'device'));

-- 1. Funciones de pertenencia. SECURITY DEFINER + row_security off: las
--    políticas de family_members no pueden consultar family_members por RLS
--    (recursión infinita), así que la comprobación la hace el dueño.
create or replace function public.lazarillo_my_family_ids()
returns setof uuid
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select m.family_id
    from public.family_members m
    where m.user_id = auth.uid();
$$;

create or replace function public.lazarillo_has_family_role(p_family_id uuid, p_roles text[])
returns boolean
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select exists (
        select 1 from public.family_members m
        where m.family_id = p_family_id
          and m.user_id = auth.uid()
          and m.role = any (p_roles)
    );
$$;

-- Rol del usuario actual respecto a un mayor concreto (null si no es de su familia).
create or replace function public.lazarillo_elder_role(p_elder_id text)
returns text
language sql
stable
security definer
set search_path = public
set row_security = off
as $$
    select m.role
    from public.family_members m
    join public.elders e on e.family_id = m.family_id
    where e.id = p_elder_id
      and m.user_id = auth.uid()
    limit 1;
$$;

revoke all on function public.lazarillo_my_family_ids() from public;
revoke all on function public.lazarillo_has_family_role(uuid, text[]) from public;
revoke all on function public.lazarillo_elder_role(text) from public;
grant execute on function public.lazarillo_my_family_ids() to authenticated;
grant execute on function public.lazarillo_has_family_role(uuid, text[]) to authenticated;
grant execute on function public.lazarillo_elder_role(text) to authenticated;

-- 2. Alta multifamilia sin tocar SQL a mano.
--    Crea la familia y hace admin al que la crea. Devuelve (family_id, invite_code).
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
    insert into public.families (name) values (trim(p_name)) returning id into f_id;
    insert into public.family_members (family_id, user_id, role, display_name)
    values (f_id, auth.uid(), 'admin', 'admin');
    select f.invite_code into f_code from public.families f where f.id = f_id;
    return query select f_id, f_code;
end;
$$;

-- Entrar en una familia con su código de invitación (como viewer; un admin
-- puede subir el rol después). Devuelve el family_id.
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
    where f.invite_code = lower(trim(p_invite_code));
    if f_id is null then
        raise exception 'código de invitación no válido';
    end if;
    insert into public.family_members (family_id, user_id, role, display_name)
    values (f_id, auth.uid(), 'viewer', '')
    on conflict (family_id, user_id) do nothing;
    return f_id;
end;
$$;

revoke all on function public.lazarillo_create_family(text) from public;
revoke all on function public.lazarillo_join_family(text) from public;
grant execute on function public.lazarillo_create_family(text) to authenticated;
grant execute on function public.lazarillo_join_family(text) to authenticated;

-- 3. Fuera las políticas piloto del anon key (las creó 002).
drop policy if exists pilot_elders_select on public.elders;
drop policy if exists pilot_elders_update on public.elders;
drop policy if exists pilot_contacts_select on public.elder_contacts;
drop policy if exists pilot_contacts_insert on public.elder_contacts;
drop policy if exists pilot_contacts_update on public.elder_contacts;
drop policy if exists pilot_contacts_delete on public.elder_contacts;
drop policy if exists pilot_reminders_select on public.elder_reminders;
drop policy if exists pilot_reminders_insert on public.elder_reminders;
drop policy if exists pilot_reminders_update on public.elder_reminders;
drop policy if exists pilot_geofences_select on public.elder_geofences;
drop policy if exists pilot_geofences_insert on public.elder_geofences;
drop policy if exists pilot_geofences_update on public.elder_geofences;
drop policy if exists pilot_geofences_delete on public.elder_geofences;
drop policy if exists pilot_telemetry_select on public.elder_telemetry;
drop policy if exists pilot_telemetry_insert on public.elder_telemetry;
drop policy if exists pilot_telemetry_update on public.elder_telemetry;

-- La función puente de 002 deja de usarse en políticas; se mantiene por
-- compatibilidad con despliegues que la llamen, pero sin acceso para anon.
revoke execute on function public.lazarillo_is_pilot_elder(text) from anon;

-- 4. Políticas por familia. Nada llega al rol anon: solo authenticated.

-- families: solo ves las tuyas; solo un admin las renombra.
drop policy if exists rls_families_select on public.families;
create policy rls_families_select on public.families
    for select to authenticated
    using (id in (select public.lazarillo_my_family_ids()));

drop policy if exists rls_families_update on public.families;
create policy rls_families_update on public.families
    for update to authenticated
    using (public.lazarillo_has_family_role(id, '{admin}'))
    with check (public.lazarillo_has_family_role(id, '{admin}'));

-- family_members: ves a los de tu familia; solo un admin gestiona miembros.
drop policy if exists rls_members_select on public.family_members;
create policy rls_members_select on public.family_members
    for select to authenticated
    using (public.lazarillo_has_family_role(family_id, '{admin,viewer,device}'));

drop policy if exists rls_members_insert on public.family_members;
create policy rls_members_insert on public.family_members
    for insert to authenticated
    with check (public.lazarillo_has_family_role(family_id, '{admin}'));

drop policy if exists rls_members_update on public.family_members;
create policy rls_members_update on public.family_members
    for update to authenticated
    using (public.lazarillo_has_family_role(family_id, '{admin}'))
    with check (public.lazarillo_has_family_role(family_id, '{admin}'));

drop policy if exists rls_members_delete on public.family_members;
create policy rls_members_delete on public.family_members
    for delete to authenticated
    using (public.lazarillo_has_family_role(family_id, '{admin}'));

-- elders: lectura para toda la familia (el device lee su propia ficha);
-- altas/cambios/borrados solo admin.
drop policy if exists rls_elders_select on public.elders;
create policy rls_elders_select on public.elders
    for select to authenticated
    using (public.lazarillo_elder_role(id) is not null);

drop policy if exists rls_elders_insert on public.elders;
create policy rls_elders_insert on public.elders
    for insert to authenticated
    with check (public.lazarillo_has_family_role(family_id, '{admin}'));

drop policy if exists rls_elders_update on public.elders;
create policy rls_elders_update on public.elders
    for update to authenticated
    using (public.lazarillo_has_family_role(family_id, '{admin}'))
    with check (public.lazarillo_has_family_role(family_id, '{admin}'));

drop policy if exists rls_elders_delete on public.elders;
create policy rls_elders_delete on public.elders
    for delete to authenticated
    using (public.lazarillo_has_family_role(family_id, '{admin}'));

-- elder_contacts: lectura familia + device; escritura solo admin.
drop policy if exists rls_contacts_select on public.elder_contacts;
create policy rls_contacts_select on public.elder_contacts
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_contacts_insert on public.elder_contacts;
create policy rls_contacts_insert on public.elder_contacts
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_contacts_update on public.elder_contacts;
create policy rls_contacts_update on public.elder_contacts
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin')
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_contacts_delete on public.elder_contacts;
create policy rls_contacts_delete on public.elder_contacts
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

-- elder_reminders: lectura familia + device; admin escribe; el device también
-- actualiza (el mayor confirma la pastilla en su móvil: confirmed_date).
drop policy if exists rls_reminders_select on public.elder_reminders;
create policy rls_reminders_select on public.elder_reminders
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_reminders_insert on public.elder_reminders;
create policy rls_reminders_insert on public.elder_reminders
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_reminders_update on public.elder_reminders;
create policy rls_reminders_update on public.elder_reminders
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) in ('admin', 'device'))
    with check (public.lazarillo_elder_role(elder_id) in ('admin', 'device'));

drop policy if exists rls_reminders_delete on public.elder_reminders;
create policy rls_reminders_delete on public.elder_reminders
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

-- elder_geofences: lectura familia + device; escritura solo admin.
drop policy if exists rls_geofences_select on public.elder_geofences;
create policy rls_geofences_select on public.elder_geofences
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_geofences_insert on public.elder_geofences;
create policy rls_geofences_insert on public.elder_geofences
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_geofences_update on public.elder_geofences;
create policy rls_geofences_update on public.elder_geofences
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin')
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_geofences_delete on public.elder_geofences;
create policy rls_geofences_delete on public.elder_geofences
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

-- elder_telemetry: lectura familia; escritura solo el device de esa familia
-- (el móvil del mayor hace upsert de su fila). Sin borrado por API.
drop policy if exists rls_telemetry_select on public.elder_telemetry;
create policy rls_telemetry_select on public.elder_telemetry
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_telemetry_insert on public.elder_telemetry;
create policy rls_telemetry_insert on public.elder_telemetry
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'device');

drop policy if exists rls_telemetry_update on public.elder_telemetry;
create policy rls_telemetry_update on public.elder_telemetry
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'device')
    with check (public.lazarillo_elder_role(elder_id) = 'device');

-- 5. Privilegios: la clave anon deja de tener nada; authenticated pasa por RLS.
revoke all on public.families from anon;
revoke all on public.family_members from anon;
revoke all on public.elders from anon;
revoke all on public.elder_contacts from anon;
revoke all on public.elder_reminders from anon;
revoke all on public.elder_geofences from anon;
revoke all on public.elder_telemetry from anon;

grant select, update on public.families to authenticated;
grant select, insert, update, delete on public.family_members to authenticated;
grant select, insert, update, delete on public.elders to authenticated;
grant select, insert, update, delete on public.elder_contacts to authenticated;
grant select, insert, update, delete on public.elder_reminders to authenticated;
grant select, insert, update, delete on public.elder_geofences to authenticated;
grant select, insert, update on public.elder_telemetry to authenticated;
