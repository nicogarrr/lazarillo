-- Test de la migración 014 (paradas de bus EMTUSA, mejora F; antes 012).
-- Se ejecuta tras 001-013 y test_004..010. Usuarios del seed de test_004:
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin F2
--   (mayor 'rosa'), Z=5555 fuera de todo. Mayor de F1: 'carmen'.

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
-- 0. anon no puede NADA.
-- ---------------------------------------------------------------------------
set role anon;
do $$
begin
  perform * from public.elder_bus_stops;
  raise exception 'FAIL: anon pudo leer elder_bus_stops';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no lee paradas';
  else
    raise;
  end if;
end $$;

do $$
begin
  insert into public.elder_bus_stops (elder_id, idparada, descripcion)
  values ('carmen', 2, 'MUSELÍN');
  raise exception 'FAIL: anon pudo insertar parada';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no inserta paradas';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 1. El admin de la familia guarda paradas; PK (elder_id, idparada) sin duplicar.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';

insert into public.elder_bus_stops (elder_id, idparada, descripcion, position)
values ('carmen', 2, 'MUSELÍN', 0), ('carmen', 460, 'Plaza del Humedal', 1);

do $$
begin
  insert into public.elder_bus_stops (elder_id, idparada, descripcion)
  values ('carmen', 2, 'duplicada');
  raise exception 'FAIL: admitió parada duplicada';
exception when others then
  if sqlerrm like '%duplicate key%' then
    raise notice 'ok: PK rechaza la misma parada dos veces';
  else
    raise;
  end if;
end $$;

select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen') = 2,
  'el admin ve sus 2 paradas de carmen');

-- upsert por si la familia reordena o corrige el nombre (patrón PostgREST
-- on_conflict=elder_id,idparada que usa la app Familia).
insert into public.elder_bus_stops (elder_id, idparada, descripcion, position)
values ('carmen', 460, 'HUMEDAL', 0)
on conflict (elder_id, idparada) do update
set descripcion = excluded.descripcion, position = excluded.position;
select test_assert(
  (select descripcion from public.elder_bus_stops
    where elder_id = 'carmen' and idparada = 460) = 'HUMEDAL',
  'upsert actualiza nombre y orden de la parada');

-- ---------------------------------------------------------------------------
-- 2. Lectura: viewer y device de la familia la ven (el device la necesita).
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen') = 2,
  'viewer de la familia lee las paradas');

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen') = 2,
  'device (móvil del mayor) lee las paradas');

-- ---------------------------------------------------------------------------
-- 3. Escritura: viewer y device NO pueden.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
do $$
begin
  insert into public.elder_bus_stops (elder_id, idparada) values ('carmen', 7);
  raise exception 'FAIL: un viewer pudo insertar parada';
exception when others then
  if sqlerrm like '%row-level security%' or sqlerrm like '%row violates%' then
    raise notice 'ok: viewer no inserta paradas (RLS)';
  else
    raise;
  end if;
end $$;

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
-- DELETE con RLS no falla: filtra en silencio y borra 0 filas. La prueba es
-- que la parada sigue ahí tras el intento.
delete from public.elder_bus_stops where elder_id = 'carmen' and idparada = 2;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen' and idparada = 2) = 1,
  'device no borra paradas (RLS filtra: 0 filas)');


-- ---------------------------------------------------------------------------
-- 3b. UPDATE: viewer, device y admin de otra familia NO pueden (RLS filtra:
--     0 filas, sin error). Mata mutantes using(true)/with check(true).
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
update public.elder_bus_stops set descripcion = 'HACK_V' where elder_id = 'carmen';
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
update public.elder_bus_stops set descripcion = 'HACK_D' where elder_id = 'carmen';
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
update public.elder_bus_stops set descripcion = 'HACK_A2' where elder_id = 'carmen';
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen' and descripcion like 'HACK%') = 0,
  'viewer, device y admin ajeno no actualizan paradas (0 filas)');

-- El admin SI actualiza, y no puede mover una parada a un mayor ajeno
-- (with check): el update a elder 'rosa' choca con la RLS.
update public.elder_bus_stops set descripcion = 'OK_ADMIN' where elder_id = 'carmen' and idparada = 2;
select test_assert(
  (select descripcion from public.elder_bus_stops where elder_id = 'carmen' and idparada = 2) = 'OK_ADMIN',
  'el admin actualiza sus paradas');
do $$
begin
  update public.elder_bus_stops set elder_id = 'rosa' where elder_id = 'carmen' and idparada = 2;
  raise exception 'FAIL: el admin movio una parada a un mayor ajeno';
exception when others then
  if sqlerrm like '%row-level security%' or sqlerrm like '%row violates%' then
    raise notice 'ok: with check impide mover la parada a otra familia';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 3c. Limite de 4 paradas por mayor (trigger).
-- ---------------------------------------------------------------------------
insert into public.elder_bus_stops (elder_id, idparada) values ('carmen', 901), ('carmen', 902);
do $$
begin
  insert into public.elder_bus_stops (elder_id, idparada) values ('carmen', 903);
  raise exception 'FAIL: admitio la quinta parada';
exception when others then
  if sqlerrm like '%maximo 4 paradas%' then
    raise notice 'ok: la quinta parada se rechaza';
  else
    raise;
  end if;
end $$;
-- Con 4 guardadas el UPSERT sobre una existente (renombrar/reordenar, lo que
-- hace la app Familia) NO debe fallar por el limite.
insert into public.elder_bus_stops (elder_id, idparada, descripcion, position)
values ('carmen', 901, 'RENOMBRADA', 3)
on conflict (elder_id, idparada) do update
set descripcion = excluded.descripcion, position = excluded.position;
select test_assert(
  (select descripcion from public.elder_bus_stops where elder_id = 'carmen' and idparada = 901) = 'RENOMBRADA'
  and (select count(*) from public.elder_bus_stops where elder_id = 'carmen') = 4,
  'upsert de una parada existente con 4 guardadas funciona (no cuenta como quinta)');

-- Mover una parada a otro mayor de la MISMA familia que ya tiene 4 por UPDATE
-- de elder_id tambien respeta el limite.
insert into public.elders (id, family_id, name)
values ('bus_otro', '00000000-0000-0000-0000-000000000001', 'Otro mayor');
insert into public.elder_bus_stops (elder_id, idparada)
values ('bus_otro', 11), ('bus_otro', 12), ('bus_otro', 13), ('bus_otro', 14);
do $$
begin
  update public.elder_bus_stops set elder_id = 'bus_otro' where elder_id = 'carmen' and idparada = 901;
  raise exception 'FAIL: el UPDATE de elder_id supero el limite';
exception when others then
  if sqlerrm like '%maximo 4 paradas%' then
    raise notice 'ok: mover una parada a un mayor con 4 se rechaza (UPDATE de elder_id)';
  else
    raise;
  end if;
end $$;
delete from public.elders where id = 'bus_otro';
delete from public.elder_bus_stops where elder_id = 'carmen' and idparada in (901, 902);

-- ---------------------------------------------------------------------------
-- 4. Aislamiento multifamilia: el admin de F2 no ve ni toca las de F1.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'carmen') = 0,
  'admin de otra familia no ve las paradas de carmen');

do $$
begin
  insert into public.elder_bus_stops (elder_id, idparada) values ('carmen', 7);
  raise exception 'FAIL: admin ajeno pudo insertar parada en carmen';
exception when others then
  if sqlerrm like '%row-level security%' or sqlerrm like '%row violates%' then
    raise notice 'ok: admin ajeno no inserta en carmen (RLS)';
  else
    raise;
  end if;
end $$;

-- Pero sí gestiona las de su propia familia.
insert into public.elder_bus_stops (elder_id, idparada, descripcion)
values ('rosa', 100, 'Su parada');
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'rosa') = 1,
  'admin de F2 gestiona las paradas de rosa');

-- ---------------------------------------------------------------------------
-- 5. Z (sin familia) no ve nada.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '55555555-5555-5555-5555-555555555555';
select test_assert(
  (select count(*) from public.elder_bus_stops) = 0,
  'usuario sin familia no ve ninguna parada');

-- ---------------------------------------------------------------------------
-- 6. Cascade: borrar el mayor borra sus paradas (con elder desechable).
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
insert into public.elders (id, family_id, name)
values ('bus_temp', '00000000-0000-0000-0000-000000000001', 'Temporal Bus');
insert into public.elder_bus_stops (elder_id, idparada) values ('bus_temp', 1);
delete from public.elders where id = 'bus_temp';
select test_assert(
  (select count(*) from public.elder_bus_stops where elder_id = 'bus_temp') = 0,
  'borrar el mayor borra sus paradas (on delete cascade)');

reset role;
-- ---------------------------------------------------------------------------
-- 7. Re-aplicar la migración sobre una base que ya la corrió (p. ej. como 012):
--    no falla y conserva datos, políticas, trigger y privilegios.
-- ---------------------------------------------------------------------------
insert into public.elder_bus_stops (elder_id, idparada, descripcion, position)
values ('carmen', 9001, 'REAPLICAR', 0) on conflict do nothing;
create temp table pre14 as
  select (select count(*) from public.elder_bus_stops) as filas,
         (select count(*) from pg_policies where tablename = 'elder_bus_stops') as politicas,
         (select count(*) from pg_trigger where tgrelid = 'public.elder_bus_stops'::regclass and not tgisinternal) as triggers;
\i ../migrations/014_bus_emtusa.sql
\i ../migrations/014_bus_emtusa.sql
select test_assert((select filas from pre14) = (select count(*) from public.elder_bus_stops), 're-aplicar conserva las paradas');
select test_assert((select politicas from pre14) = (select count(*) from pg_policies where tablename = 'elder_bus_stops'), 're-aplicar no duplica politicas');
select test_assert((select triggers from pre14) = (select count(*) from pg_trigger where tgrelid = 'public.elder_bus_stops'::regclass and not tgisinternal), 're-aplicar no duplica el trigger');
select test_assert(not has_table_privilege('anon', 'public.elder_bus_stops', 'select'), 're-aplicar mantiene anon sin acceso');
select test_assert(has_table_privilege('authenticated', 'public.elder_bus_stops', 'select'), 're-aplicar mantiene authenticated');
delete from public.elder_bus_stops where idparada = 9001;
select 'test_014_bus OK' as resultado;
