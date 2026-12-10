-- Test de la migración 011: el device pertenece a UN elder (H3).
-- Tras 001-011 y test_004..010. Usuarios del seed de test_004:
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device de Carmen,
--   A2=4444 admin F2. N3=abab es device de Benito (creado en test_010).
-- F1 tiene varios elders: Carmen, Paco, Manolo, Pilar y Benito.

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
-- 0. Fixtures (superusuario): datos de OTRO elder de F1 (Paco) en todas las
--    tablas elder-scoped, para probar que D1 no los ve ni los toca.
-- ---------------------------------------------------------------------------
insert into public.elder_telemetry (elder_id, battery_percent)
values ('paco', 55)
on conflict (elder_id) do nothing;

insert into public.elder_geofences (elder_id, name, kind, latitude, longitude)
values ('paco', 'Parroquia de Paco', 'church', 40.4168, -3.7038);

insert into public.elder_band_events (elder_id, tag_id, kind, room, zone_state, seq, occurred_at)
values ('paco', 8, 'zone_change', 'salon', 'ok', 99, '2026-12-08T12:00:00Z');

insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
values ('paco', 'A-T11', 'INFO', 'abrir', '["familia-1"]',
        '[Lazarillo SIMULADO] Paco', '2026-12-08T12:01:00Z');

insert into public.elder_tv_requests (elder_id, kind, payload)
values ('paco', 'message', '{"texto": "Paco"}');
insert into public.elder_tv_requests (elder_id, kind, payload)
values ('carmen', 'message', '{"texto": "Carmen"}');

-- ---------------------------------------------------------------------------
-- 1. Helper: verdad solo para el device del elder correcto.
-- ---------------------------------------------------------------------------
set role authenticated;

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';  -- D1
select test_assert(public.lazarillo_is_elder_device('carmen'), 'D1 es device de Carmen');
select test_assert(not public.lazarillo_is_elder_device('paco'), 'D1 NO es device de Paco');
select test_assert(not public.lazarillo_is_elder_device('rosa'), 'D1 NO es device de un elder de F2');

set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';  -- A1 admin
select test_assert(not public.lazarillo_is_elder_device('carmen'), 'el admin NO es device (aunque sea de la familia)');

set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';  -- V1 viewer
select test_assert(not public.lazarillo_is_elder_device('carmen'), 'el viewer NO es device');

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';  -- A2 F2
select test_assert(not public.lazarillo_is_elder_device('carmen'), 'un admin de otra familia NO es device');

-- anon no puede ni ejecutar el helper.
reset role;
set role anon;
do $$
begin
  perform public.lazarillo_is_elder_device('carmen');
  raise exception 'FAIL: anon ejecutó lazarillo_is_elder_device';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta lazarillo_is_elder_device';
  else
    raise;
  end if;
end $$;
reset role;
set role authenticated;

-- ---------------------------------------------------------------------------
-- 2. D1 solo ve a Carmen en TODAS las tablas elder-scoped.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert((select count(*) from public.elders) = 1, 'D1 ve 1 elder');
select test_assert((select count(*) from public.elders where id = 'carmen') = 1, 'D1 ve a Carmen');
select test_assert((select count(*) from public.elders where id = 'paco') = 0, 'D1 no ve a Paco');
select test_assert((select count(*) from public.elder_contacts where elder_id = 'paco') = 0,
                   'D1 no ve contactos de Paco');
select test_assert((select count(*) from public.elder_reminders where elder_id = 'paco') = 0,
                   'D1 no ve recordatorios de Paco');
select test_assert((select count(*) from public.elder_geofences where elder_id = 'paco') = 0,
                   'D1 no ve geofences de Paco');
select test_assert((select count(*) from public.elder_telemetry where elder_id = 'paco') = 0,
                   'D1 no ve telemetría de Paco');
select test_assert((select count(*) from public.elder_band_state where elder_id = 'paco') = 0,
                   'D1 no ve la pulsera de Paco');
select test_assert((select count(*) from public.elder_band_events where elder_id = 'paco') = 0,
                   'D1 no ve eventos de pulsera de Paco');
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'paco') = 0,
                   'D1 no ve avisos de Paco');
select test_assert((select count(*) from public.elder_tv_requests where elder_id = 'paco') = 0,
                   'D1 no ve peticiones de tele de Paco');

-- ---------------------------------------------------------------------------
-- 3. D1 escribe solo lo de Carmen.
-- ---------------------------------------------------------------------------
update public.elder_reminders set confirmed_date = '2026-12-09' where elder_id = 'carmen';
select test_assert((select confirmed_date from public.elder_reminders where elder_id = 'carmen') = '2026-12-09',
                   'D1 confirma el recordatorio de Carmen');
do $$
begin
  update public.elder_reminders set confirmed_date = '2026-12-09' where elder_id = 'paco';
  if found then raise exception 'FAIL: D1 confirmó el recordatorio de Paco'; end if;
  raise notice 'ok: D1 no confirma recordatorios de Paco (0 filas)';
end $$;

update public.elder_tv_requests set status = 'done', processed_at = now()
where elder_id = 'carmen' and status = 'pending';
select test_assert((select count(*) from public.elder_tv_requests
                    where elder_id = 'carmen' and status = 'done') >= 1,
                   'D1 consume la petición de tele de Carmen');
do $$
begin
  update public.elder_tv_requests set status = 'done' where elder_id = 'paco';
  if found then raise exception 'FAIL: D1 consumió la petición de Paco'; end if;
  raise notice 'ok: D1 no consume peticiones de Paco (0 filas)';
end $$;

do $$
begin
  insert into public.elder_telemetry (elder_id, battery_percent) values ('paco', 99)
  on conflict (elder_id) do update set battery_percent = excluded.battery_percent;
  raise exception 'FAIL: D1 escribió telemetría de Paco';
exception when insufficient_privilege then
  raise notice 'ok: D1 no escribe telemetría de Paco';
end $$;
do $$
begin
  insert into public.elder_band_state (elder_id) values ('paco');
  raise exception 'FAIL: D1 escribió band_state de Paco';
exception when insufficient_privilege then
  raise notice 'ok: D1 no escribe band_state de Paco';
end $$;
do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at) values ('paco', 'state', now());
  raise exception 'FAIL: D1 escribió band_events de Paco';
exception when insufficient_privilege then
  raise notice 'ok: D1 no escribe band_events de Paco';
end $$;
do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
  values ('paco', 'A-T11-NO', 'INFO', 'abrir', '[]', 'x', now());
  raise exception 'FAIL: D1 escribió avisos de Paco';
exception when insufficient_privilege then
  raise notice 'ok: D1 no escribe avisos de Paco';
end $$;

-- ---------------------------------------------------------------------------
-- 4. Viewer y admin siguen viendo toda la familia de F1.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';  -- V1
select test_assert((select count(*) from public.elders) >= 5, 'V1 ve todos los elders de F1');
select test_assert((select count(*) from public.elder_geofences where elder_id = 'paco') = 1,
                   'V1 ve la geofence de Paco');
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'paco') >= 1,
                   'V1 ve los avisos de Paco');
do $$
begin
  update public.elder_reminders set confirmed_date = '2026-12-09' where elder_id = 'paco';
  if found then raise exception 'FAIL: el viewer confirmó un recordatorio'; end if;
  raise notice 'ok: el viewer no escribe recordatorios (solo lee)';
end $$;

set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';  -- A1
select test_assert((select count(*) from public.elders) >= 5, 'A1 ve todos los elders de F1');
update public.elder_reminders set confirmed_date = '2026-12-09' where elder_id = 'paco';
select test_assert((select confirmed_date from public.elder_reminders where elder_id = 'paco') = '2026-12-09',
                   'el admin SÍ puede actualizar recordatorios de cualquier elder (sigue pudiendo)');
update public.elder_tv_requests set status = 'done', processed_at = now()
where elder_id = 'paco' and status = 'pending';
select test_assert((select count(*) from public.elder_tv_requests
                    where elder_id = 'paco' and status = 'done') >= 1,
                   'el admin SÍ puede actualizar peticiones de tele de cualquier elder');

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';  -- A2 F2
select test_assert((select count(*) from public.elders) = 1, 'A2 sigue viendo solo a Rosa');
select test_assert((select count(*) from public.elder_telemetry where elder_id = 'paco') = 0,
                   'A2 no ve la telemetría de Paco (F1)');

reset role;

-- ---------------------------------------------------------------------------
-- 5. Backfill: familia con 1 elder y 1 device sí; con varios, no.
-- ---------------------------------------------------------------------------
insert into public.families (id, name, invite_code) values
  ('00000000-0000-0000-0000-0000000000b1', 'Backfill Uno', 't11back1'),
  ('00000000-0000-0000-0000-0000000000b2', 'Backfill Varios', 't11back2'),
  ('00000000-0000-0000-0000-0000000000b3', 'Backfill Sin Device', 't11back3'),
  ('00000000-0000-0000-0000-0000000000b4', 'Backfill Dos Devices', 't11back4');

insert into public.elders (id, family_id, name) values
  ('backfill-uno', '00000000-0000-0000-0000-0000000000b1', 'Uno'),
  ('backfill-dos', '00000000-0000-0000-0000-0000000000b2', 'Dos'),
  ('backfill-tres', '00000000-0000-0000-0000-0000000000b2', 'Tres'),
  ('backfill-cuatro', '00000000-0000-0000-0000-0000000000b3', 'Cuatro'),
  ('backfill-cinco', '00000000-0000-0000-0000-0000000000b4', 'Cinco');

insert into public.family_members (family_id, user_id, role, display_name) values
  ('00000000-0000-0000-0000-0000000000b1',
   'b1b1b1b1-b1b1-b1b1-b1b1-b1b1b1b1b1b1', 'device', 'device b1'),
  ('00000000-0000-0000-0000-0000000000b2',
   'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2', 'device', 'device b2'),
  ('00000000-0000-0000-0000-0000000000b4',
   'b4b4b4b4-b4b4-b4b4-b4b4-b4b4b4b4b4b4', 'device', 'device b4a'),
  ('00000000-0000-0000-0000-0000000000b4',
   'b5b5b5b5-b5b5-b5b5-b5b5-b5b5b5b5b5b5', 'device', 'device b4b');

select public.lazarillo_backfill_device_user_ids();

select test_assert((select device_user_id from public.elders where id = 'backfill-uno')
                   = 'b1b1b1b1-b1b1-b1b1-b1b1-b1b1b1b1b1b1',
                   'backfill: familia con 1 elder y 1 device queda enlazada');
select test_assert((select device_user_id from public.elders where id = 'backfill-dos') is null,
                   'backfill: familia con varios elders NO se adivina (null)');
select test_assert((select device_user_id from public.elders where id = 'backfill-tres') is null,
                   'backfill: familia con varios elders NO se adivina (null, 2)');
select test_assert((select device_user_id from public.elders where id = 'backfill-cuatro') is null,
                   'backfill: familia sin device queda null');
select test_assert((select device_user_id from public.elders where id = 'backfill-cinco') is null,
                   'backfill: familia con 2 devices y 1 elder NO se adivina (null)');

-- ---------------------------------------------------------------------------
-- 6. Índices de 011.
-- ---------------------------------------------------------------------------
select test_assert((
    select count(*) from pg_indexes
    where schemaname = 'public'
      and indexname in (
        'family_members_user_id_idx',
        'family_members_family_id_idx',
        'elders_family_id_idx',
        'elders_device_user_id_idx',
        'elder_contacts_elder_id_idx',
        'elder_reminders_elder_id_idx',
        'elder_geofences_elder_id_idx',
        'elder_band_events_elder_time'
      )
) = 8, 'los 8 índices de 011 existen');

drop function test_assert(boolean, text);
select 'TEST 011 DEVICE PER ELDER: TODO EN VERDE' as resultado;
