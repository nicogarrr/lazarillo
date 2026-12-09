-- Test de la migración 005: eventos de pulsera + elder_tv_requests.
-- Tras 001-005. Usuarios del seed de test_004 (que corre antes en la misma DB):
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin F2.

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

-- Fixture H3 (011): pulsera de OTRO elder de la misma familia (Paco). D1, que
-- es el device de Carmen, no debe verla ni tocarla.
insert into public.elder_band_events (elder_id, tag_id, kind, room, zone_state, seq, occurred_at)
values ('paco', 8, 'state', 'cocina', 'ok', 1, '2026-12-08T08:00:00Z');

set role authenticated;

-- ---------------------------------------------------------------------------
-- 1. El device inserta eventos y el trigger mantiene elder_band_state.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';

insert into public.elder_band_events (elder_id, tag_id, kind, room, zone_state, seq, occurred_at)
values ('carmen', 7, 'zone_change', 'salon', 'ok', 10, '2026-12-08T10:00:00Z');
select test_assert((select room from public.elder_band_state where elder_id = 'carmen') = 'salon',
                   'zone_change actualiza room en el estado');
select test_assert((select zone_state from public.elder_band_state where elder_id = 'carmen') = 'ok',
                   'zone_state ok en el estado');

-- Evento de batería: actualiza batería SIN tocar room (null no pisa dato).
insert into public.elder_band_events (elder_id, tag_id, kind, band_battery, seq, occurred_at)
values ('carmen', 7, 'battery', 76, 11, '2026-12-08T10:01:00Z');
select test_assert((select band_battery from public.elder_band_state where elder_id = 'carmen') = 76,
                   'evento battery actualiza band_battery');
select test_assert((select room from public.elder_band_state where elder_id = 'carmen') = 'salon',
                   'evento sin room NO pisa room (null = ausencia, nunca 0)');

-- Caída OBSERVADA por el baseline: queda last_fall_at + certeza. El esquema
-- nunca infiere: solo registra lo afirmado por la fuente.
insert into public.elder_band_events (elder_id, tag_id, kind, room, fall_certainty, seq, occurred_at)
values ('carmen', 7, 'fall', 'bano', 'OBSERVADO', 12, '2026-12-08T10:02:00Z');
select test_assert((select last_fall_at from public.elder_band_state where elder_id = 'carmen')
                   = '2026-12-08T10:02:00Z', 'last_fall_at registrado');
select test_assert((select last_fall_certainty from public.elder_band_state where elder_id = 'carmen')
                   = 'OBSERVADO', 'certeza de caída registrada');

-- Evento VIEJO (occurred_at anterior al estado) no retrocede nada.
insert into public.elder_band_events (elder_id, tag_id, kind, room, band_battery, seq, occurred_at)
values ('carmen', 7, 'state', 'cocina', 10, 9, '2026-12-08T09:00:00Z');
select test_assert((select room from public.elder_band_state where elder_id = 'carmen') = 'bano',
                   'evento viejo no retrocede room');
select test_assert((select band_battery from public.elder_band_state where elder_id = 'carmen') = 76,
                   'evento viejo no retrocede batería');

-- Por defecto todo evento es NOT_INFERRED.
insert into public.elder_band_events (elder_id, tag_id, kind, occurred_at)
values ('carmen', 7, 'button', '2026-12-08T10:03:00Z');
select test_assert((select fall_certainty from public.elder_band_events
                    where elder_id = 'carmen' and kind = 'button') = 'NOT_INFERRED',
                   'fall_certainty NOT_INFERRED por defecto');

-- ---------------------------------------------------------------------------
-- 2. RLS de band: la familia lee, otros no; solo el device escribe.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';  -- A1 admin F1
select test_assert((select count(*) from public.elder_band_state where elder_id = 'carmen') = 1,
                   'admin F1 lee el estado de pulsera de su mayor');
select test_assert((select count(*) from public.elder_band_events where elder_id = 'carmen') >= 4,
                   'admin F1 lee el log de eventos');
select test_assert((select count(*) from public.elder_band_state where elder_id = 'paco') = 1,
                   'admin F1 SÍ ve el estado de la pulsera de Paco');
do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at) values ('carmen', 'state', now());
  raise exception 'FAIL: admin insertó evento de pulsera';
exception when insufficient_privilege then
  raise notice 'ok: admin NO inserta eventos de pulsera (eso es del device)';
end $$;

-- Petición de tele para Paco (la crea el admin) para probar el aislamiento del
-- device también al consumir la cola.
insert into public.elder_tv_requests (elder_id, kind, payload)
values ('paco', 'message', '{"texto": "Paco"}');

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';  -- A2 admin F2
select test_assert((select count(*) from public.elder_band_state) = 0, 'A2 no ve band_state de F1');
select test_assert((select count(*) from public.elder_band_events) = 0, 'A2 no ve band_events de F1');

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';  -- D1 device F1
select test_assert((select count(*) from public.elder_band_state) = 1,
                   'D1 solo ve el estado de SU pulsera (Carmen)');
select test_assert((select count(*) from public.elder_band_state where elder_id = 'paco') = 0,
                   'D1 no ve el estado de la pulsera de Paco');
select test_assert((select count(*) from public.elder_band_events where elder_id = 'paco') = 0,
                   'D1 no ve los eventos de la pulsera de Paco');
do $$
begin
  update public.elder_band_state set room = 'x' where elder_id = 'paco';
  if found then raise exception 'FAIL: device F1 actualizó el estado de Paco'; end if;
  raise notice 'ok: device F1 no actualiza el estado de otro elder (0 filas)';
end $$;
do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at) values ('paco', 'state', now());
  raise exception 'FAIL: device F1 insertó evento de Paco';
exception when insufficient_privilege then
  raise notice 'ok: device F1 no inserta eventos de otro elder';
end $$;
do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at) values ('rosa', 'state', now());
  raise exception 'FAIL: device F1 insertó evento en F2';
exception when insufficient_privilege then
  raise notice 'ok: device F1 no inserta eventos en F2';
end $$;

-- ---------------------------------------------------------------------------
-- 3. Cola elder_tv_requests.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';  -- V1 viewer F1
insert into public.elder_tv_requests (elder_id, kind, payload, created_by)
values ('carmen', 'message', '{"texto": "Baja a comer a la una"}', '22222222-2222-2222-2222-222222222222');
select test_assert(true, 'viewer (familia) crea petición de tele');

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';  -- D1 device
select test_assert((select count(*) from public.elder_tv_requests
                    where elder_id = 'carmen' and status = 'pending') = 1,
                   'device lee su cola pendiente');
update public.elder_tv_requests set status = 'done', processed_at = now()
where elder_id = 'carmen' and status = 'pending';
select test_assert((select count(*) from public.elder_tv_requests
                    where elder_id = 'carmen' and status = 'done') = 1,
                   'device marca la petición como hecha');
select test_assert((select count(*) from public.elder_tv_requests where elder_id = 'paco') = 0,
                   'device no ve la cola de otro elder (Paco)');
do $$
begin
  update public.elder_tv_requests set status = 'done'
  where elder_id = 'paco' and status = 'pending';
  if found then raise exception 'FAIL: device consumió la petición de Paco'; end if;
  raise notice 'ok: device no consume peticiones de otro elder (0 filas)';
end $$;
do $$
begin
  insert into public.elder_tv_requests (elder_id, kind) values ('carmen', 'message');
  raise exception 'FAIL: device creó petición de tele';
exception when insufficient_privilege then
  raise notice 'ok: device no crea peticiones de tele';
end $$;

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';  -- A2 admin F2
select test_assert((select count(*) from public.elder_tv_requests) = 0, 'A2 no ve la cola de F1');

-- ---------------------------------------------------------------------------
-- 4. anon: nada.
-- ---------------------------------------------------------------------------
reset role;
set role anon;
do $$
begin
  perform 1 from public.elder_band_state limit 1;
  raise exception 'FAIL: anon leyó band_state';
exception when insufficient_privilege then
  raise notice 'ok: anon no lee band_state';
end $$;
reset role;

drop function test_assert(boolean, text);
select 'TEST 005 BAND/TV: TODO EN VERDE' as resultado;
