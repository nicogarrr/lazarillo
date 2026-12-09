-- ============================================================================
-- 002 — Pilot access rules (one family, anon key)
--
-- 001 turned on Row-Level Security but added no policies, so with the anon key
-- every read came back empty and every write was refused. For the pilot, the
-- iOS app "LazarilloOS Familia" and the grandparent's phone (LazarilloOS) both talk to
-- PostgREST with the project's anon key. These policies let that key reach ONLY
-- the rows of the pilot family (00000000-0000-0000-0000-000000000001).
--
-- What the anon key can do:
--   elders            read; update the profile/flags (not create, delete or move to another family)
--   elder_contacts    read, create, update, delete
--   elder_reminders   read, create, update (deleting = active=false, so no DELETE)
--   elder_geofences   read, create, update, delete
--   elder_telemetry   read, create, update (the phone upserts one row per elder)
--   families, family_members: nothing (no policy = no access)
--
-- Anyone holding the anon key can therefore read the pilot family's data,
-- including the phone's last location. Treat the key like a family password.
-- Before a second family joins, replace these with policies based on
-- Supabase Auth (family_members.user_id = auth.uid()).
--
-- Safe to run more than once.
-- ============================================================================

-- Fasting alerts are for one day only. The phone uses fasting_date when it is
-- set; when it is empty it takes the first time_hm after created_at.
alter table public.elder_reminders add column if not exists fasting_date date;

-- The phone upserts its telemetry row; an upsert that updates only the columns
-- it sends never touched updated_at, so the family saw a stale "last seen".
create or replace function public.lazarillo_touch_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

drop trigger if exists elder_telemetry_touch_updated_at on public.elder_telemetry;
create trigger elder_telemetry_touch_updated_at
    before insert or update on public.elder_telemetry
    for each row execute function public.lazarillo_touch_updated_at();

-- True when the elder belongs to the pilot family. SECURITY DEFINER so the
-- check does not depend on the caller's own access to public.elders.
create or replace function public.lazarillo_is_pilot_elder(p_elder_id text)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1 from public.elders e
        where e.id = p_elder_id
          and e.family_id = '00000000-0000-0000-0000-000000000001'::uuid
    );
$$;

revoke all on function public.lazarillo_is_pilot_elder(text) from public;
grant execute on function public.lazarillo_is_pilot_elder(text) to anon, authenticated;

-- elders --------------------------------------------------------------------
drop policy if exists pilot_elders_select on public.elders;
create policy pilot_elders_select on public.elders
    for select to anon, authenticated
    using (family_id = '00000000-0000-0000-0000-000000000001'::uuid);

drop policy if exists pilot_elders_update on public.elders;
create policy pilot_elders_update on public.elders
    for update to anon, authenticated
    using (family_id = '00000000-0000-0000-0000-000000000001'::uuid)
    with check (family_id = '00000000-0000-0000-0000-000000000001'::uuid);

-- elder_contacts ------------------------------------------------------------
drop policy if exists pilot_contacts_select on public.elder_contacts;
create policy pilot_contacts_select on public.elder_contacts
    for select to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_contacts_insert on public.elder_contacts;
create policy pilot_contacts_insert on public.elder_contacts
    for insert to anon, authenticated
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_contacts_update on public.elder_contacts;
create policy pilot_contacts_update on public.elder_contacts
    for update to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id))
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_contacts_delete on public.elder_contacts;
create policy pilot_contacts_delete on public.elder_contacts
    for delete to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

-- elder_reminders -----------------------------------------------------------
drop policy if exists pilot_reminders_select on public.elder_reminders;
create policy pilot_reminders_select on public.elder_reminders
    for select to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_reminders_insert on public.elder_reminders;
create policy pilot_reminders_insert on public.elder_reminders
    for insert to anon, authenticated
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_reminders_update on public.elder_reminders;
create policy pilot_reminders_update on public.elder_reminders
    for update to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id))
    with check (public.lazarillo_is_pilot_elder(elder_id));

-- elder_geofences -----------------------------------------------------------
drop policy if exists pilot_geofences_select on public.elder_geofences;
create policy pilot_geofences_select on public.elder_geofences
    for select to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_geofences_insert on public.elder_geofences;
create policy pilot_geofences_insert on public.elder_geofences
    for insert to anon, authenticated
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_geofences_update on public.elder_geofences;
create policy pilot_geofences_update on public.elder_geofences
    for update to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id))
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_geofences_delete on public.elder_geofences;
create policy pilot_geofences_delete on public.elder_geofences
    for delete to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

-- elder_telemetry -----------------------------------------------------------
drop policy if exists pilot_telemetry_select on public.elder_telemetry;
create policy pilot_telemetry_select on public.elder_telemetry
    for select to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_telemetry_insert on public.elder_telemetry;
create policy pilot_telemetry_insert on public.elder_telemetry
    for insert to anon, authenticated
    with check (public.lazarillo_is_pilot_elder(elder_id));

drop policy if exists pilot_telemetry_update on public.elder_telemetry;
create policy pilot_telemetry_update on public.elder_telemetry
    for update to anon, authenticated
    using (public.lazarillo_is_pilot_elder(elder_id))
    with check (public.lazarillo_is_pilot_elder(elder_id));

-- Supabase grants table privileges to anon/authenticated by default; state the
-- ones the policies above rely on so a project with tighter defaults still works.
grant select, update on public.elders to anon, authenticated;
grant select, insert, update, delete on public.elder_contacts to anon, authenticated;
grant select, insert, update on public.elder_reminders to anon, authenticated;
grant select, insert, update, delete on public.elder_geofences to anon, authenticated;
grant select, insert, update on public.elder_telemetry to anon, authenticated;
