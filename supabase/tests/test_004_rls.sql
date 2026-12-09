-- Test de la migración 004: Auth + RLS por familia, multifamilia.
-- Se ejecuta con ON_ERROR_STOP=1 tras las migraciones 001-004.
-- Convención: cualquier raise exception hace fallar el script entero.

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

-- ---------------------------------------------------------------------------
-- Seed (como superusuario; el RLS no se aplica). Dos familias:
--   F1 = piloto de 001 (carmen, paco, manolo, pilar)
--   F2 = segunda familia para probar aislamiento
-- Usuarios: A1 admin F1, V1 viewer F1, D1 device F1, A2 admin F2, Z fuera de todo.
-- ---------------------------------------------------------------------------
insert into public.families (id, name, invite_code)
values ('00000000-0000-0000-0000-000000000002', 'Familia Dos', 'familia02');
insert into public.elders (id, family_id, name, age)
values ('rosa', '00000000-0000-0000-0000-000000000002', 'Rosa', 79);
insert into public.elder_contacts (elder_id, name, phone, sort_order, is_speed_dial)
values ('carmen', 'Hija Carmen', '+34600000001', 0, true);
insert into public.elder_contacts (elder_id, name, phone)
values ('paco', 'Hija Paco', '+34600000004');
insert into public.elder_reminders (elder_id, time_hm, title)
values ('carmen', '09:00', 'Pastilla de la tensión');
insert into public.elder_reminders (elder_id, time_hm, title)
values ('paco', '20:00', 'Pastilla de Paco');
insert into public.elder_telemetry (elder_id, battery_percent)
values ('paco', 50);

insert into public.family_members (family_id, user_id, role, display_name) values
  ('00000000-0000-0000-0000-000000000001', '11111111-1111-1111-1111-111111111111', 'admin',  'Admin1'),
  ('00000000-0000-0000-0000-000000000001', '22222222-2222-2222-2222-222222222222', 'viewer', 'Viewer1'),
  ('00000000-0000-0000-0000-000000000001', '33333333-3333-3333-3333-333333333333', 'device', 'Móvil de Carmen'),
  ('00000000-0000-0000-0000-000000000002', '44444444-4444-4444-4444-444444444444', 'admin',  'Admin2');

-- H3 (011): el device D1 es el móvil de Carmen, no de toda la familia.
update public.elders
set device_user_id = '33333333-3333-3333-3333-333333333333'
where id = 'carmen';

-- ---------------------------------------------------------------------------
-- 1. La clave anon ya no puede NADA (privilegios revocados).
-- ---------------------------------------------------------------------------
set role anon;
do $$
begin
  perform 1 from public.elders limit 1;
  raise exception 'FAIL: anon pudo leer elders';
exception when insufficient_privilege then
  raise notice 'ok: anon no puede leer elders';
end $$;
do $$
begin
  insert into public.elder_telemetry (elder_id) values ('carmen');
  raise exception 'FAIL: anon pudo escribir telemetry';
exception when insufficient_privilege then
  raise notice 'ok: anon no puede escribir telemetry';
end $$;
reset role;

-- ---------------------------------------------------------------------------
-- 2. authenticated SIN identidad (sin claim sub) no ve nada.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = '';
select test_assert((select count(*) from public.elders) = 0, 'sin sub: 0 elders');
select test_assert((select count(*) from public.elder_telemetry) = 0, 'sin sub: 0 telemetry');

-- ---------------------------------------------------------------------------
-- 3. A1 (admin F1): ve solo SU familia, escribe solo en SU familia.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert((select count(*) from public.elders) = 4, 'A1 ve los 4 elders de F1 y no a Rosa (F2)');
select test_assert((select count(*) from public.elders where id = 'rosa') = 0, 'A1 no ve al elder de F2');
select test_assert((select count(*) from public.families) = 1, 'A1 solo ve F1 en families');
select test_assert((select count(*) from public.family_members) = 3, 'A1 ve los 3 miembros de F1');

insert into public.elder_contacts (elder_id, name, phone) values ('carmen', 'Nieto', '+34600000002');
select test_assert(true, 'A1 inserta contacto en F1');

do $$
begin
  insert into public.elder_contacts (elder_id, name, phone) values ('rosa', 'X', '+34600000009');
  raise exception 'FAIL: A1 insertó contacto en F2';
exception when insufficient_privilege then
  raise notice 'ok: A1 no puede insertar contacto en F2';
end $$;

do $$
begin
  update public.elders set name = 'X' where id = 'rosa';
  if found then raise exception 'FAIL: A1 actualizó elder de F2'; end if;
  raise notice 'ok: A1 no actualiza elders de F2 (0 filas)';
end $$;

do $$
begin
  insert into public.elder_telemetry (elder_id) values ('carmen');
  raise exception 'FAIL: admin pudo escribir telemetry (eso es del device)';
exception when insufficient_privilege then
  raise notice 'ok: admin NO escribe telemetry (rol device)';
end $$;

-- ---------------------------------------------------------------------------
-- 4. V1 (viewer F1): lee pero no escribe.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((select count(*) from public.elders) = 4, 'V1 lee elders de F1');
select test_assert((select count(*) from public.elder_contacts) >= 1, 'V1 lee contactos de F1');
do $$
begin
  insert into public.elder_contacts (elder_id, name, phone) values ('carmen', 'Y', '+34600000003');
  raise exception 'FAIL: viewer insertó contacto';
exception when insufficient_privilege then
  raise notice 'ok: viewer no escribe contactos';
end $$;
do $$
begin
  insert into public.elder_telemetry (elder_id) values ('carmen');
  raise exception 'FAIL: viewer escribió telemetry';
exception when insufficient_privilege then
  raise notice 'ok: viewer no escribe telemetry';
end $$;

-- ---------------------------------------------------------------------------
-- 5. D1 (device F1): SOLO ve y escribe lo de su elder (Carmen, H3/011),
--    no toca contactos ni la familia de al lado.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert((select count(*) from public.elders) = 1,
                   'D1 ve SOLO a su elder (Carmen), no los 4 de F1');
select test_assert((select count(*) from public.elders where id = 'paco') = 0,
                   'D1 no ve a Paco (mismo family, otro elder)');
select test_assert((select count(*) from public.elder_contacts where elder_id = 'paco') = 0,
                   'D1 no ve los contactos de Paco');
select test_assert((select count(*) from public.elder_telemetry where elder_id = 'paco') = 0,
                   'D1 no ve la telemetría de Paco');
select test_assert(public.lazarillo_is_elder_device('carmen'),
                   'helper: D1 es el device de Carmen');
select test_assert(not public.lazarillo_is_elder_device('paco'),
                   'helper: D1 NO es el device de Paco');

insert into public.elder_telemetry (elder_id, battery_percent) values ('carmen', 87)
on conflict (elder_id) do update set battery_percent = excluded.battery_percent;
select test_assert(true, 'D1 hace upsert de telemetry de carmen');

update public.elder_telemetry set battery_percent = 91 where elder_id = 'carmen';
select test_assert((select battery_percent from public.elder_telemetry where elder_id = 'carmen') = 91,
                   'D1 actualiza telemetry de carmen');

update public.elder_reminders set confirmed_date = '2026-12-08' where elder_id = 'carmen';
select test_assert((select confirmed_date from public.elder_reminders where elder_id = 'carmen') = '2026-12-08',
                   'D1 confirma recordatorio (confirmed_date)');

do $$
begin
  insert into public.elder_reminders (elder_id, time_hm, title) values ('carmen', '10:00', 'X');
  raise exception 'FAIL: device creó recordatorio';
exception when insufficient_privilege then
  raise notice 'ok: device no crea recordatorios';
end $$;

do $$
begin
  delete from public.elder_contacts where elder_id = 'carmen';
  if found then raise exception 'FAIL: device borró contactos'; end if;
  raise notice 'ok: device no borra contactos';
end $$;

-- H3: escrituras del device limitadas a su propio elder.
do $$
begin
  insert into public.elder_telemetry (elder_id) values ('manolo');
  raise exception 'FAIL: device F1 escribió telemetry de otro elder';
exception when insufficient_privilege then
  raise notice 'ok: device no escribe telemetry de otro elder';
end $$;

do $$
begin
  update public.elder_telemetry set battery_percent = 1 where elder_id = 'paco';
  if found then raise exception 'FAIL: device actualizó telemetry de Paco'; end if;
  raise notice 'ok: device no actualiza telemetry de Paco (0 filas)';
end $$;

do $$
begin
  insert into public.elder_band_state (elder_id) values ('manolo');
  raise exception 'FAIL: device F1 escribió band_state de otro elder';
exception when insufficient_privilege then
  raise notice 'ok: device no escribe band_state de otro elder';
end $$;

do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at)
  values ('manolo', 'state', now());
  raise exception 'FAIL: device F1 escribió band_events de otro elder';
exception when insufficient_privilege then
  raise notice 'ok: device no escribe band_events de otro elder';
end $$;

do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
  values ('manolo', 'A-X', 'INFO', 'abrir', '[]', 'x', now());
  raise exception 'FAIL: device F1 escribió avisos de otro elder';
exception when insufficient_privilege then
  raise notice 'ok: device no escribe avisos de otro elder';
end $$;

do $$
begin
  update public.elder_reminders set confirmed_date = '2026-12-08' where elder_id = 'paco';
  if found then raise exception 'FAIL: device confirmó recordatorio de Paco'; end if;
  raise notice 'ok: device no confirma recordatorios de otro elder (0 filas)';
end $$;

do $$
begin
  insert into public.elder_telemetry (elder_id) values ('rosa');
  raise exception 'FAIL: device F1 escribió telemetry en F2';
exception when insufficient_privilege then
  raise notice 'ok: device F1 no escribe telemetry en F2';
end $$;

-- ---------------------------------------------------------------------------
-- 6. A2 (admin F2): su familia existe y es invisible para F1; y viceversa.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert((select count(*) from public.elders) = 1, 'A2 ve solo a Rosa');
select test_assert((select count(*) from public.elders where id = 'carmen') = 0, 'A2 no ve a Carmen');
select test_assert((select count(*) from public.elder_telemetry) = 0, 'A2 no ve telemetry de F1');
do $$
begin
  update public.elder_telemetry set battery_percent = 1 where elder_id = 'carmen';
  if found then raise exception 'FAIL: A2 tocó telemetry de F1'; end if;
  raise notice 'ok: A2 no toca telemetry de F1';
end $$;

-- ---------------------------------------------------------------------------
-- 7. Multifamilia self-serve: crear familia y unirse con invite_code.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '55555555-5555-5555-5555-555555555555';
create temp table nueva as select * from public.lazarillo_create_family('Familia Tres');
select test_assert((select invite_code from nueva) is not null, 'lazarillo_create_family devuelve invite_code');
select test_assert((select public.lazarillo_has_family_role((select family_id from nueva), '{admin}')),
                   'el creador queda admin de la nueva familia');

set request.jwt.claim.sub = '66666666-6666-6666-6666-666666666666';
select test_assert(public.lazarillo_join_family((select invite_code from nueva)) = (select family_id from nueva),
                   'lazarillo_join_family con código válido entra como viewer');
select test_assert((select public.lazarillo_has_family_role((select family_id from nueva), '{viewer}')),
                   'el que se une queda viewer, no admin');

do $$
begin
  perform public.lazarillo_join_family('no-existe');
  raise exception 'FAIL: join con código inválido';
exception when raise_exception then
  raise notice 'ok: join con código inválido falla en voz alta';
end $$;

-- Un viewer no puede hacer admin a otro.
do $$
begin
  insert into public.family_members (family_id, user_id, role, display_name)
  select (select family_id from nueva), '77777777-7777-7777-7777-777777777777', 'viewer', 'X';
  raise exception 'FAIL: viewer insertó miembro';
exception when insufficient_privilege then
  raise notice 'ok: viewer no gestiona miembros';
end $$;

reset role;
drop function test_assert(boolean, text);
select 'TEST 004 RLS: TODO EN VERDE' as resultado;
