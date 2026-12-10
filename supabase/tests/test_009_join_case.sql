-- Test de la migración 009: unirse a la familia sin importar mayúsculas.
-- Tras 001-009 (y test_004..008 si están). Usa usuarios nuevos (8888, 9999)
-- para no depender del estado que dejen otros tests.

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

-- Familia con el código guardado en MAYÚSCULAS (como superusuario: sin RLS).
insert into public.families (id, name, invite_code)
values ('00000000-0000-0000-0000-000000000003', 'Familia Mayúsculas', 'AB12CD34');

-- ---------------------------------------------------------------------------
-- 1. Minúsculas contra código guardado en mayúsculas: antes fallaba.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = '88888888-8888-8888-8888-888888888888';
select test_assert(public.lazarillo_join_family('ab12cd34') = '00000000-0000-0000-0000-000000000003',
                   'join en minúsculas entra en la familia con código en mayúsculas');
select test_assert((select role from public.family_members
                    where family_id = '00000000-0000-0000-0000-000000000003'
                      and user_id = '88888888-8888-8888-8888-888888888888') = 'viewer',
                   'entra como viewer');

-- 2. Espacios alrededor y mezcla de mayúsculas: sigue entrando y no duplica.
select test_assert(public.lazarillo_join_family('  Ab12Cd34  ') = '00000000-0000-0000-0000-000000000003',
                   'join con espacios y mezcla de mayúsculas');
select test_assert((select count(*) from public.family_members
                    where family_id = '00000000-0000-0000-0000-000000000003'
                      and user_id = '88888888-8888-8888-8888-888888888888') = 1,
                   'no duplica la membresía');

-- 3. Código inexistente sigue rechazado.
do $$
begin
  perform public.lazarillo_join_family('no-existe');
  raise exception 'FAIL: join con código inválido no falló';
exception when others then
  if sqlerrm like '%código de invitación no válido%' then
    raise notice 'ok: código inexistente rechazado';
  else
    raise;
  end if;
end $$;
reset role;

-- 4. anon no puede ejecutarla (grants repetidos en 009).
set role anon;
do $$
begin
  perform public.lazarillo_join_family('ab12cd34');
  raise exception 'FAIL: anon ejecutó join_family';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no puede join_family';
  else
    raise;
  end if;
end $$;
reset role;

-- 5. El seed del piloto lo rotó 015 a 32 hex: el código nuevo admite
--    mayúsculas (se prueba con el valor real, ya no existe 'LAZARILLO01').
reset role;
create temp table seed_009 as
select invite_code from public.families
where id = '00000000-0000-0000-0000-000000000001';
grant select on seed_009 to authenticated;
set role authenticated;
set request.jwt.claim.sub = '99999999-9999-9999-9999-999999999999';
select test_assert(public.lazarillo_join_family(upper((select invite_code from seed_009)))
                   = '00000000-0000-0000-0000-000000000001',
                   'el código piloto rotado por 015 admite mayúsculas');
reset role;
