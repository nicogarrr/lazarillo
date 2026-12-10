-- Test de la migración 008: enlace familia ⇄ LazarilloOS desde la app.
-- Se ejecuta tras 001-008 y test_004..007. Usuarios del seed de test_004:
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin F2,
--   Z=5555 admin de «Familia Tres» (creada en test_004), W=6666 viewer de «Familia Tres».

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
-- 0. Sin identidad (sin claim sub) las dos funciones exigen auth.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = '';
do $$
begin
  perform public.lazarillo_family_state();
  raise exception 'FAIL: family_state sin sub no falló';
exception when others then
  if sqlerrm like '%auth requerida%' then
    raise notice 'ok: sin sub, family_state exige auth';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 1. A1 (admin F1): estado completo con familia, rol, código y sus elders.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert((public.lazarillo_family_state() ->> 'role') = 'admin', 'A1: rol admin en su estado');
select test_assert((public.lazarillo_family_state() ->> 'family_name') = 'Familia de ejemplo',
                   'A1: nombre de su familia');
select test_assert(length(public.lazarillo_family_state() ->> 'invite_code') >= 4,
                   'A1: hay código de invitación');
select test_assert((public.lazarillo_family_state() ->> 'members')::int = 3,
                   'A1: 3 miembros (admin, viewer, device)');
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = 'carmen' and e ->> 'name' = 'Carmen' and (e ->> 'age')::int = 78) = 1,
                   'A1: ve a Carmen con su nombre y edad');

-- ---------------------------------------------------------------------------
-- 2. V1 (viewer F1): ve la familia pero no puede dar de alta.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((public.lazarillo_family_state() ->> 'role') = 'viewer', 'V1: rol viewer');
do $$
begin
  perform public.lazarillo_add_elder('Josefa', 80);
  raise exception 'FAIL: un viewer pudo dar de alta';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: viewer no puede dar de alta';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 3. D1 (device F1): tampoco puede dar de alta (no es admin).
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert((public.lazarillo_family_state() ->> 'role') = 'device', 'D1: rol device');
do $$
begin
  perform public.lazarillo_add_elder('Josefa', 80);
  raise exception 'FAIL: un device pudo dar de alta';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: device no puede dar de alta';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 4. Z (admin de «Familia Tres») da de alta: el SERVIDOR genera el id a partir
--    del nombre + sufijo, el estado lo refleja y queda en SU familia. A1 (F1)
--    no lo ve.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '55555555-5555-5555-5555-555555555555';
create temp table alta_josefa as select public.lazarillo_add_elder('Josefa', 80) as id;
select test_assert((select id from alta_josefa) ~ '^josefa-[0-9a-f]{6}$',
                   'el id generado es nombre normalizado + sufijo');
create temp table alta_josefa2 as select public.lazarillo_add_elder('Josefa', 80) as id;
select test_assert((select id from alta_josefa2) <> (select id from alta_josefa),
                   'dos altas con el mismo nombre reciben ids distintos (sin oráculo de duplicados)');
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = (select id from alta_josefa) and (e ->> 'age')::int = 80) = 1,
                   'el estado de Z incluye a la nueva Josefa');
select test_assert((select e.family_id::text from public.elders e where e.id = (select id from alta_josefa))
                   = (select m.family_id::text from public.family_members m
                      where m.user_id = '55555555-5555-5555-5555-555555555555' limit 1),
                   'Josefa queda en la familia de Z');
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert((select count(*) from public.elders e
                    where e.id in (select id from alta_josefa union select id from alta_josefa2)) = 0,
                   'A1 no ve a las Josefas (aislamiento entre familias)');

-- W (viewer de «Familia Tres») sí la ve en su estado.
set request.jwt.claim.sub = '66666666-6666-6666-6666-666666666666';
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = (select id from alta_josefa)) = 1,
                   'W (viewer) ve a Josefa en su estado');

-- Nombres con tildes y símbolos: la base se normaliza.
set request.jwt.claim.sub = '55555555-5555-5555-5555-555555555555';
select test_assert(public.lazarillo_add_elder('María José Ñoño', null) ~ '^maria-jose-nono-[0-9a-f]{6}$',
                   'tildes y ñ se normalizan en el id');
select test_assert(public.lazarillo_add_elder('!!!', null) ~ '^lazarillo-[0-9a-f]{6}$',
                   'nombre sin letras válidas cae en base «lazarillo»');

-- ---------------------------------------------------------------------------
-- 5. Nombre y edad inválidos.
-- ---------------------------------------------------------------------------
do $$
begin
  perform public.lazarillo_add_elder(' ', null);
  raise exception 'FAIL: nombre vacío aceptado';
exception when others then
  if sqlerrm like '%nombre requerido%' then
    raise notice 'ok: nombre vacío rechazado';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_add_elder('X', null);
  raise exception 'FAIL: nombre de 1 letra aceptado';
exception when others then
  if sqlerrm like '%nombre requerido%' then
    raise notice 'ok: nombre de 1 letra rechazado';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_add_elder('Válido', 200);
  raise exception 'FAIL: edad 200 aceptada';
exception when others then
  if sqlerrm like '%edad fuera de rango%' then
    raise notice 'ok: edad fuera de rango rechazada';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 6. Sin familia: estado null y alta rechazada.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '77777777-7777-7777-7777-777777777777';
select test_assert(public.lazarillo_family_state() is null, 'sin familia: estado null');
do $$
begin
  perform public.lazarillo_add_elder('Nadie', null);
  raise exception 'FAIL: usuario sin familia pudo dar de alta';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: sin familia no se puede dar de alta';
  else
    raise;
  end if;
end $$;
reset role;

-- ---------------------------------------------------------------------------
-- 7. La clave anon no puede ejecutar ninguna de las dos.
-- ---------------------------------------------------------------------------
set role anon;
do $$
begin
  perform public.lazarillo_family_state();
  raise exception 'FAIL: anon ejecutó family_state';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no puede family_state';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_add_elder('Josefa', 80);
  raise exception 'FAIL: anon ejecutó add_elder';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no puede add_elder';
  else
    raise;
  end if;
end $$;
reset role;
