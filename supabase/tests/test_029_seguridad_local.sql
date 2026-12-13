-- Test de la migracion 029: barrido anon, viewer sin GPS tras flag, cola
-- de huerfanos de Storage y RGPD exportar/borrar completos. Tras 001-029.
-- Fixtures propios (familia ...029) y reaplicable.

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

reset role;
set request.jwt.claim.sub = '';

-- Limpieza de una pasada anterior (reaplicacion del ensayo).
delete from public.families
where id in ('00000000-0000-0000-0000-000000000029',
             '00000000-0000-0000-0000-000000000129');
delete from public.elder_photo_orphans where path like 'seg029%' or path like 'solo029%';
delete from storage.objects where name like 'seg029%' or name like 'solo029%';
delete from public.family_push_tokens
where user_id in ('29292929-2929-2929-2929-292929292929',
                  '39393939-3939-3939-3939-393939393939',
                  '59595959-5959-5959-5959-595959595959');

insert into public.families (id, name, invite_code) values
  ('00000000-0000-0000-0000-000000000029', 'Familia 029', 'invite029a'),
  ('00000000-0000-0000-0000-000000000129', 'Familia 029 sola', 'invite029b');
insert into public.elders (id, family_id, name, device_user_id) values
  ('seg029', '00000000-0000-0000-0000-000000000029', 'Seg029',
   '49494949-4949-4949-4949-494949494949'),
  ('solo029', '00000000-0000-0000-0000-000000000129', 'Solo029', null);
insert into public.family_members (family_id, user_id, role, display_name) values
  ('00000000-0000-0000-0000-000000000029',
   '29292929-2929-2929-2929-292929292929', 'admin', 'Admin029'),
  ('00000000-0000-0000-0000-000000000029',
   '39393939-3939-3939-3939-393939393939', 'viewer', 'Viewer029'),
  ('00000000-0000-0000-0000-000000000029',
   '49494949-4949-4949-4949-494949494949', 'device', 'Device029'),
  ('00000000-0000-0000-0000-000000000129',
   '59595959-5959-5959-5959-595959595959', 'admin', 'Solo029');
insert into public.elder_telemetry
  (elder_id, battery_percent, latitude, longitude, accuracy_m, position_mode)
values ('seg029', 77, 43.36, -5.85, 12, 'exterior_gps');
insert into public.elder_geofences (elder_id, name, kind, latitude, longitude)
values ('seg029', 'Casa', 'home', 43.36, -5.85);
insert into public.elder_contacts (elder_id, name, phone, photo_url) values
  ('seg029', 'Hija', '600000029', 'seg029/hija-v1.jpg'),
  ('seg029', 'Hijo', '600000030', 'seg029/compartida.jpg'),
  ('seg029', 'Nieta', '600000031', 'seg029/compartida.jpg'),
  ('solo029', 'Solo', '600000032', 'solo029/foto.jpg');
insert into storage.objects (bucket_id, name) values
  ('contact-photos', 'seg029/hija-v1.jpg'),
  ('contact-photos', 'seg029/compartida.jpg'),
  ('contact-photos', 'solo029/foto.jpg');
insert into public.elder_expired_notices
  (elder_id, id, kind, sender, known, happened_at, expired_at)
values ('seg029', 'n029', 'call', 'Clinica', true, now(), now());
insert into public.elder_alert_messages
  (elder_id, alerta_id, nivel, accion, texto, occurred_at)
values ('seg029', 'A-029-1', 'AVISO', 'abrir', 'aviso 029', now());
insert into public.elder_alert_confirmations (message_id, elder_id, user_id, kind)
select id, 'seg029', '29292929-2929-2929-2929-292929292929', 'voy'
from public.elder_alert_messages where alerta_id = 'A-029-1';
insert into public.elder_volume_settings (elder_id, ring_pct, call_pct, media_pct)
values ('seg029', 80, 70, 60);
insert into public.elder_volume_notices (elder_id, kind, grp, day)
values ('seg029', 'forced', 'ring', current_date);
insert into public.family_push_tokens (user_id, provider, platform, token) values
  ('29292929-2929-2929-2929-292929292929', 'fcm', 'android',
   'tokenSecreto029:APA91bExample-0123456789'),
  ('59595959-5959-5959-5959-595959595959', 'fcm', 'android',
   'tokenSolo029:APA91bExample-0123456789');

-- 1. Anon: nada en public (cierre de la 002) -------------------------------
select test_assert(
  not exists (select 1 from pg_policies
              where schemaname = 'public' and policyname like 'pilot\_%'),
  'sin politicas pilot_*');
select test_assert(
  to_regprocedure('public.lazarillo_is_pilot_elder(text)') is null,
  'lazarillo_is_pilot_elder borrada');
select test_assert(
  not exists (
    select 1 from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm')
      and (has_table_privilege('anon', c.oid, 'select')
        or has_table_privilege('anon', c.oid, 'insert')
        or has_table_privilege('anon', c.oid, 'update')
        or has_table_privilege('anon', c.oid, 'delete'))),
  'anon sin privilegios en ninguna tabla de public');
select test_assert(
  not has_function_privilege('anon', 'public.lazarillo_export_my_data()', 'execute')
  and not has_function_privilege('anon', 'public.lazarillo_can_see_gps(text)', 'execute')
  and not has_function_privilege('anon', 'public.lazarillo_photo_orphans()', 'execute'),
  'anon no ejecuta las RPC de la 029');
set role anon;
do $$ begin
  perform count(*) from public.elders;
  raise exception 'FAIL anon leyo elders';
exception when insufficient_privilege then
  raise notice 'ok: anon no lee elders';
end $$;
reset role;

-- 2. Viewer GPS: defecto true, admin apaga, viewer pierde GPS --------------
set role authenticated;
set request.jwt.claim.sub = '39393939-3939-3939-3939-393939393939';
select test_assert(
  (select count(*) from public.elder_telemetry where elder_id = 'seg029') = 1,
  'viewer con flag en true lee telemetria (defecto)');
select test_assert(
  (select count(*) from public.elder_geofences where elder_id = 'seg029') = 1,
  'viewer con flag en true lee geocercas (defecto)');

set request.jwt.claim.sub = '29292929-2929-2929-2929-292929292929';
update public.elders set viewer_can_see_gps = false where id = 'seg029';
select test_assert(
  (select viewer_can_see_gps from public.elders where id = 'seg029') = false,
  'admin apaga viewer_can_see_gps');

set request.jwt.claim.sub = '39393939-3939-3939-3939-393939393939';
select test_assert(
  (select count(*) from public.elder_telemetry where elder_id = 'seg029') = 0,
  'viewer sin GPS no lee telemetria');
select test_assert(
  (select count(*) from public.elder_geofences where elder_id = 'seg029') = 0,
  'viewer sin GPS no lee geocercas');
select test_assert(
  (select count(*) from public.elders where id = 'seg029') = 1,
  'viewer sigue viendo la ficha del mayor');

set request.jwt.claim.sub = '49494949-4949-4949-4949-494949494949';
select test_assert(
  (select count(*) from public.elder_telemetry where elder_id = 'seg029') = 1,
  'device sigue leyendo su telemetria');

-- 3. Exportacion completa y sin coordenadas para viewer sin GPS ------------
set request.jwt.claim.sub = '39393939-3939-3939-3939-393939393939';
select test_assert(
  (public.lazarillo_export_my_data() -> 'telemetry' -> 0 ->> 'latitude') is null
  and (public.lazarillo_export_my_data() -> 'telemetry' -> 0 ->> 'battery_percent') = '77',
  'export viewer: bateria si, coordenadas no');
select test_assert(
  (public.lazarillo_export_my_data() -> 'geofences' -> 0 ->> 'latitude') is null,
  'export viewer: geocerca sin coordenadas');

set request.jwt.claim.sub = '29292929-2929-2929-2929-292929292929';
select test_assert(
  (public.lazarillo_export_my_data() -> 'telemetry' -> 0 ->> 'latitude') is not null,
  'export admin: coordenadas si');
select test_assert(
  jsonb_array_length(public.lazarillo_export_my_data() -> 'expired_notices') = 1
  and jsonb_array_length(public.lazarillo_export_my_data() -> 'alert_confirmations') = 1
  and jsonb_array_length(public.lazarillo_export_my_data() -> 'volume_settings') = 1
  and jsonb_array_length(public.lazarillo_export_my_data() -> 'volume_notices') = 1
  and jsonb_array_length(public.lazarillo_export_my_data() -> 'push_tokens') = 1,
  'export incluye 019/022/026 y metadatos de tokens 028');
select test_assert(
  public.lazarillo_export_my_data()::text not like '%tokenSecreto029%',
  'export nunca incluye el token push');
select test_assert(
  (public.lazarillo_export_my_data() -> 'elders' -> 0 ->> 'viewer_can_see_gps') = 'false'
  and (public.lazarillo_export_my_data() -> 'alert_messages' -> 0 ? 'escalation_step'),
  'export incluye columnas posteriores a la 015');

-- 4. Huerfanos de Storage ---------------------------------------------------
reset role;
update public.elder_contacts set photo_url = 'seg029/hija-v2.jpg'
where elder_id = 'seg029' and name = 'Hija';
select test_assert(
  exists (select 1 from public.elder_photo_orphans
          where path = 'seg029/hija-v1.jpg' and reason = 'photo_replaced'),
  'cambiar la foto encola la anterior');
delete from public.elder_contacts where elder_id = 'seg029' and name = 'Hijo';
select test_assert(
  not exists (select 1 from public.elder_photo_orphans
              where path = 'seg029/compartida.jpg'),
  'ruta compartida no se encola al borrar un contacto');
delete from public.elder_contacts where elder_id = 'seg029' and name = 'Nieta';
select test_assert(
  exists (select 1 from public.elder_photo_orphans
          where path = 'seg029/compartida.jpg' and reason = 'contact_deleted'),
  'borrar el ultimo contacto que la usa la encola');

set role authenticated;
set request.jwt.claim.sub = '39393939-3939-3939-3939-393939393939';
select test_assert(
  (select count(*) from public.lazarillo_photo_orphans()) = 0,
  'viewer no ve la cola de huerfanos');
select test_assert(
  public.lazarillo_photo_orphan_done('contact-photos', 'seg029/hija-v1.jpg') = false,
  'viewer no confirma huerfanos');
set request.jwt.claim.sub = '29292929-2929-2929-2929-292929292929';
select test_assert(
  (select count(*) from public.lazarillo_photo_orphans()
   where path like 'seg029%') = 2,
  'admin ve los huerfanos de su familia');
select test_assert(
  public.lazarillo_photo_orphan_done('contact-photos', 'seg029/hija-v1.jpg'),
  'admin confirma el borrado por Storage API');

-- 5. Borrar mis datos: familia sola, tokens y foto a la cola ----------------
set request.jwt.claim.sub = '59595959-5959-5959-5959-595959595959';
select public.lazarillo_delete_my_data();
reset role;
select test_assert(
  not exists (select 1 from public.families
              where id = '00000000-0000-0000-0000-000000000129'),
  'delete_my_data borra la familia de un solo miembro');
select test_assert(
  not exists (select 1 from public.family_push_tokens
              where user_id = '59595959-5959-5959-5959-595959595959'),
  'delete_my_data borra los tokens push propios');
select test_assert(
  exists (select 1 from public.elder_photo_orphans
          where path = 'solo029/foto.jpg'),
  'la foto de la familia borrada entra en la cola de huerfanos');
select test_assert(
  exists (select 1 from public.families
          where id = '00000000-0000-0000-0000-000000000029'),
  'la otra familia no se toca');
