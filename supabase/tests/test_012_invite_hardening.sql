-- Test de la migración 012: códigos de 32 hex con caducidad, rotación, cuotas,
-- rate limit y salida/borrado de familia (H4).
-- Tras 001-012 y test_004..011. Usuarios del seed de test_004:
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device de Carmen,
--   A2=4444 admin F2.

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
-- 1. Default de 32 hex (128 bits) y columnas nuevas.
-- ---------------------------------------------------------------------------
insert into public.families (id, name)
values ('00000000-0000-0000-0000-0000000000d9', 'Defaults 012');

create temp table t12_defaults as
select invite_code, invite_code_rotated_at, invite_code_expires_at
from public.families
where id = '00000000-0000-0000-0000-0000000000d9';

select test_assert((select invite_code from t12_defaults) ~ '^[0-9a-f]{32}$',
                   'invite_code por defecto: 32 hex (128 bits)');
select test_assert((select invite_code_rotated_at from t12_defaults) is not null,
                   'invite_code_rotated_at se rellena');
select test_assert((select invite_code_expires_at from t12_defaults) is null,
                   'un insert directo (legacy) no caduca');

-- ---------------------------------------------------------------------------
-- 2. Crear familia: código 32 hex y caducidad a 90 días.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = 'c1c1c1c1-c1c1-c1c1-c1c1-c1c1c1c1c1c1';
create temp table t12_fam as select * from public.lazarillo_create_family('Familia 012');
select test_assert((select invite_code from t12_fam) ~ '^[0-9a-f]{32}$',
                   'lazarillo_create_family devuelve 32 hex');
select test_assert((select invite_code_expires_at from public.families
                    where id = (select family_id from t12_fam))
                   between now() + interval '89 days' and now() + interval '91 days',
                   'lazarillo_create_family fija caducidad a 90 días');
select test_assert((select invite_code_rotated_at from public.families
                    where id = (select family_id from t12_fam)) is not null,
                   'lazarillo_create_family registra la rotación');

-- ---------------------------------------------------------------------------
-- 3. Rotación: solo admin, código nuevo de 32 hex, el viejo deja de valer.
-- ---------------------------------------------------------------------------
create temp table t12_rot as
select public.lazarillo_rotate_invite_code((select family_id from t12_fam)) as code;
select test_assert((select code from t12_rot) ~ '^[0-9a-f]{32}$',
                   'rotación devuelve 32 hex');
select test_assert((select code from t12_rot) <> (select invite_code from t12_fam),
                   'el código rota (distinto del anterior)');

set request.jwt.claim.sub = 'c3c3c3c3-c3c3-c3c3-c3c3-c3c3c3c3c3c3';
do $$
begin
  perform public.lazarillo_join_family((select invite_code from t12_fam));
  raise exception 'FAIL: el código viejo siguió valiendo';
exception when others then
  if sqlerrm like '%código de invitación no válido%' then
    raise notice 'ok: el código viejo ya no vale';
  else
    raise;
  end if;
end $$;

set request.jwt.claim.sub = 'c2c2c2c2-c2c2-c2c2-c2c2-c2c2c2c2c2c2';
select test_assert(public.lazarillo_join_family((select code from t12_rot))
                   = (select family_id from t12_fam),
                   'el código rotado sí vale y entra como viewer');

do $$
begin
  perform public.lazarillo_rotate_invite_code((select family_id from t12_fam));
  raise exception 'FAIL: un viewer rotó el código';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: un viewer no rota el código';
  else
    raise;
  end if;
end $$;

set request.jwt.claim.sub = 'c4c4c4c4-c4c4-c4c4-c4c4-c4c4c4c4c4c4';
do $$
begin
  perform public.lazarillo_rotate_invite_code((select family_id from t12_fam));
  raise exception 'FAIL: un no-miembro rotó el código';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: un no-miembro no rota el código';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 4. Caducidad: un código vencido se rechaza con el error genérico.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'c1c1c1c1-c1c1-c1c1-c1c1-c1c1c1c1c1c1';
create temp table t12_rot2 as
select public.lazarillo_rotate_invite_code((select family_id from t12_fam)) as code;
reset role;
update public.families
set invite_code_expires_at = now() - interval '1 hour'
where id = (select family_id from t12_fam);
set role authenticated;
set request.jwt.claim.sub = 'c3c3c3c3-c3c3-c3c3-c3c3-c3c3c3c3c3c3';
do $$
begin
  perform public.lazarillo_join_family((select code from t12_rot2));
  raise exception 'FAIL: código caducado aceptado';
exception when others then
  if sqlerrm like '%código de invitación no válido%' then
    raise notice 'ok: código caducado rechazado';
  else
    raise;
  end if;
end $$;

-- Restaurar un código vigente para el resto del test.
set request.jwt.claim.sub = 'c1c1c1c1-c1c1-c1c1-c1c1-c1c1c1c1c1c1';
create temp table t12_rot3 as
select public.lazarillo_rotate_invite_code((select family_id from t12_fam)) as code;
select test_assert((select invite_code_expires_at from public.families
                    where id = (select family_id from t12_fam)) > now(),
                   'rotar de nuevo deja caducidad futura');

-- ---------------------------------------------------------------------------
-- 5. El seed/legacy lo rota 015: 32 hex, vigente 90 días y el viejo no vale.
-- ---------------------------------------------------------------------------
reset role;
create temp table t12_seed as
select invite_code, invite_code_rotated_at, invite_code_expires_at
from public.families
where id = '00000000-0000-0000-0000-000000000001';
grant select on t12_seed to authenticated, anon;
select test_assert((select invite_code from t12_seed) ~ '^[0-9a-f]{32}$',
                   '015 rota el seed LAZARILLO01 a 32 hex');
select test_assert((select invite_code from t12_seed) <> 'LAZARILLO01',
                   'el seed LAZARILLO01 ya no existe en claro');
select test_assert((select invite_code_rotated_at from t12_seed) is not null,
                   '015 registra invite_code_rotated_at del seed');
select test_assert((select invite_code_expires_at from t12_seed)
                   between now() + interval '89 days' and now() + interval '91 days',
                   '015 deja el seed vigente 90 días');
set role authenticated;
set request.jwt.claim.sub = 'cbcbcbcb-cbcb-cbcb-cbcb-cbcbcbcbcbcb';
select test_assert(public.lazarillo_join_family(upper((select invite_code from t12_seed)))
                   = '00000000-0000-0000-0000-000000000001',
                   'el código rotado del seed entra (case-insensitive)');

-- ---------------------------------------------------------------------------
-- 6. Rate limit del join: 20 intentos/hora por usuario.
-- ---------------------------------------------------------------------------
do $$
begin
  perform 1 from public.family_join_attempts limit 1;
  raise exception 'FAIL: authenticated leyó family_join_attempts';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: family_join_attempts no tiene grants para authenticated';
  else
    raise;
  end if;
end $$;

set request.jwt.claim.sub = 'cccccccc-cccc-cccc-cccc-cccccccccccc';
do $$
declare
  i int;
begin
  -- 20 joins completados (el primero crea la membresía; los demás son
  -- idempotentes) deben registrar 20 intentos.
  for i in 1..20 loop
    perform public.lazarillo_join_family((select invite_code from t12_seed));
  end loop;
  begin
    perform public.lazarillo_join_family((select invite_code from t12_seed));
    raise exception 'FAIL: join 21 con 20 intentos en la última hora';
  exception when others then
    if sqlerrm like '%no se pudo unir a la familia%' then
      raise notice 'ok: rate limit de join (20/h)';
    else
      raise;
    end if;
  end;
end $$;

reset role;
select test_assert((select count(*) from public.family_join_attempts
                    where user_id = 'cccccccc-cccc-cccc-cccc-cccccccccccc') = 20,
                   'los 20 joins completados registran su intento');
delete from public.family_join_attempts
where user_id = 'cccccccc-cccc-cccc-cccc-cccccccccccc';
set role authenticated;
select test_assert(public.lazarillo_join_family((select invite_code from t12_seed))
                   = '00000000-0000-0000-0000-000000000001',
                   'tras limpiar los intentos, el join vuelve a funcionar');

-- ---------------------------------------------------------------------------
-- 7. Cuota: máximo 5 familias por usuario.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'd1d1d1d1-d1d1-d1d1-d1d1-d1d1d1d1d1d1';
do $$
declare
  i int;
begin
  for i in 1..5 loop
    perform public.lazarillo_create_family('Cuota Familia ' || i);
  end loop;
  begin
    perform public.lazarillo_create_family('Cuota Familia 6');
    raise exception 'FAIL: sexta familia aceptada';
  exception when others then
    if sqlerrm like '%no se pudo crear la familia%' then
      raise notice 'ok: máximo 5 familias por usuario';
    else
      raise;
    end if;
  end;
end $$;

-- ---------------------------------------------------------------------------
-- 8. Cuota: máximo 20 miembros por familia.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'd2d2d2d2-d2d2-d2d2-d2d2-d2d2d2d2d2d2';
do $$
declare
  v_code text;
  i int;
begin
  select invite_code into v_code from public.lazarillo_create_family('Cuota Miembros');
  for i in 1..19 loop
    perform set_config('request.jwt.claim.sub', gen_random_uuid()::text, true);
    perform public.lazarillo_join_family(v_code);
  end loop;
  perform set_config('request.jwt.claim.sub', gen_random_uuid()::text, true);
  begin
    perform public.lazarillo_join_family(v_code);
    raise exception 'FAIL: miembro 21 aceptado';
  exception when others then
    if sqlerrm like '%no se pudo unir a la familia%' then
      raise notice 'ok: máximo 20 miembros por familia';
    else
      raise;
    end if;
  end;
end $$;

-- ---------------------------------------------------------------------------
-- 9. Cuota: máximo 20 elders por familia.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'd3d3d3d3-d3d3-d3d3-d3d3-d3d3d3d3d3d3';
do $$
declare
  i int;
begin
  perform public.lazarillo_create_family('Cuota Elders');
  for i in 1..20 loop
    perform public.lazarillo_add_elder('Cuota Lazarillo ' || i, 80);
  end loop;
  begin
    perform public.lazarillo_add_elder('Cuota Lazarillo 21', 80);
    raise exception 'FAIL: elder 21 aceptado';
  exception when others then
    if sqlerrm like '%no se pudo dar de alta al mayor%' then
      raise notice 'ok: máximo 20 elders por familia';
    else
      raise;
    end if;
  end;
end $$;

-- ---------------------------------------------------------------------------
-- 10. Rate limit del claim: 10 intentos/hora por usuario.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'c1c1c1c1-c1c1-c1c1-c1c1-c1c1c1c1c1c1';
create temp table t12_claim_elder as
select public.lazarillo_add_elder('Claim Elder', 80) as id;
create temp table t12_claim_code as
select public.lazarillo_device_invite((select id from t12_claim_elder)) as code;

reset role;
insert into public.device_claim_attempts (user_id)
select 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8'::uuid
from generate_series(1, 10);
set role authenticated;
set request.jwt.claim.sub = 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8';
do $$
begin
  perform 1 from public.device_claim_attempts limit 1;
  raise exception 'FAIL: authenticated leyó device_claim_attempts';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: device_claim_attempts no tiene grants para authenticated';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_claim_device((select id from t12_claim_elder),
                                     (select code from t12_claim_code));
  raise exception 'FAIL: claim 11 con 10 intentos en la última hora';
exception when others then
  if sqlerrm like '%no se pudo completar la operación%' then
    raise notice 'ok: rate limit del claim (10/h), el código no se consume';
  else
    raise;
  end if;
end $$;
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t12_claim_elder)) is null,
                   'el claim bloqueado por rate limit no consume el código');
delete from public.device_claim_attempts
where user_id = 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8';
set role authenticated;
set request.jwt.claim.sub = 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8';
select public.lazarillo_claim_device((select id from t12_claim_elder),
                                  (select code from t12_claim_code));
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t12_claim_elder))
                   = 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8',
                   'tras limpiar intentos, el claim enlaza el device');
select test_assert((select count(*) from public.device_claim_attempts
                    where user_id = 'c8c8c8c8-c8c8-c8c8-c8c8-c8c8c8c8c8c8') = 1,
                   'el claim completado registra su intento');

-- ---------------------------------------------------------------------------
-- 11. Salir de la familia y borrarla.
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = 'e1e1e1e1-e1e1-e1e1-e1e1-e1e1e1e1e1e1';
create temp table t12_del as select * from public.lazarillo_create_family('Familia Borrar');
select public.lazarillo_add_elder('Borrar Uno', 80);

set request.jwt.claim.sub = 'e2e2e2e2-e2e2-e2e2-e2e2-e2e2e2e2e2e2';
select public.lazarillo_join_family((select invite_code from t12_del));

-- Un viewer sale sin problema.
select public.lazarillo_leave_family();
select test_assert(not public.lazarillo_has_family_role((select family_id from t12_del),
                                                     '{admin,viewer,device}'),
                   'el viewer sale de la familia');

-- El último admin no puede irse.
set request.jwt.claim.sub = 'e1e1e1e1-e1e1-e1e1-e1e1-e1e1e1e1e1e1';
do $$
begin
  perform public.lazarillo_leave_family((select family_id from t12_del));
  raise exception 'FAIL: el último admin pudo salir';
exception when others then
  if sqlerrm like '%transfiere el rol de admin o borra la familia%' then
    raise notice 'ok: el último admin no puede salir sin transferir o borrar';
  else
    raise;
  end if;
end $$;

-- Vuelve el viewer, se le asciende a admin y el admin original ya puede salir.
set request.jwt.claim.sub = 'e2e2e2e2-e2e2-e2e2-e2e2-e2e2e2e2e2e2';
select public.lazarillo_join_family((select invite_code from t12_del));
reset role;
update public.family_members
set role = 'admin'
where family_id = (select family_id from t12_del)
  and user_id = 'e2e2e2e2-e2e2-e2e2-e2e2-e2e2e2e2e2e2';
set role authenticated;
set request.jwt.claim.sub = 'e1e1e1e1-e1e1-e1e1-e1e1-e1e1e1e1e1e1';
select public.lazarillo_leave_family((select family_id from t12_del));
select test_assert(not public.lazarillo_has_family_role((select family_id from t12_del),
                                                     '{admin,viewer,device}'),
                   'con dos admins, el admin original puede salir');

-- El último admin (ya el único) no puede salir: debe borrar.
set request.jwt.claim.sub = 'e2e2e2e2-e2e2-e2e2-e2e2-e2e2e2e2e2e2';
do $$
begin
  perform public.lazarillo_leave_family((select family_id from t12_del));
  raise exception 'FAIL: el nuevo último admin pudo salir';
exception when others then
  if sqlerrm like '%transfiere el rol de admin o borra la familia%' then
    raise notice 'ok: el nuevo último admin tampoco puede salir';
  else
    raise;
  end if;
end $$;

select public.lazarillo_delete_family((select family_id from t12_del));
reset role;
select test_assert(not exists (select 1 from public.families
                               where id = (select family_id from t12_del)),
                   'lazarillo_delete_family borra la familia');
select test_assert(not exists (select 1 from public.family_members
                               where family_id = (select family_id from t12_del)),
                   'delete cascade: miembros');
select test_assert(not exists (select 1 from public.elders
                               where family_id = (select family_id from t12_del)),
                   'delete cascade: elders');

-- Un no-admin no puede borrar; el admin sí.
set role authenticated;
set request.jwt.claim.sub = 'e1e1e1e1-e1e1-e1e1-e1e1-e1e1e1e1e1e1';
create temp table t12_del2 as select * from public.lazarillo_create_family('Familia Borrar Dos');
set request.jwt.claim.sub = 'e2e2e2e2-e2e2-e2e2-e2e2-e2e2e2e2e2e2';
select public.lazarillo_join_family((select invite_code from t12_del2));
do $$
begin
  perform public.lazarillo_delete_family((select family_id from t12_del2));
  raise exception 'FAIL: un viewer borró la familia';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: un viewer no borra la familia';
  else
    raise;
  end if;
end $$;
set request.jwt.claim.sub = 'e1e1e1e1-e1e1-e1e1-e1e1-e1e1e1e1e1e1';
select public.lazarillo_delete_family((select family_id from t12_del2));
select test_assert(not exists (select 1 from public.families
                               where id = (select family_id from t12_del2)),
                   'el admin sí borra su familia');

-- ---------------------------------------------------------------------------
-- 12. anon no ejecuta las funciones nuevas.
-- ---------------------------------------------------------------------------
reset role;
set role anon;
do $$
begin
  perform public.lazarillo_rotate_invite_code('00000000-0000-0000-0000-000000000001');
  raise exception 'FAIL: anon ejecutó rotate_invite_code';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta rotate_invite_code';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_leave_family();
  raise exception 'FAIL: anon ejecutó leave_family';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta leave_family';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_delete_family('00000000-0000-0000-0000-000000000001');
  raise exception 'FAIL: anon ejecutó delete_family';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta delete_family';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_join_family((select invite_code from t12_seed));
  raise exception 'FAIL: anon ejecutó join_family';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta join_family';
  else
    raise;
  end if;
end $$;
reset role;

-- ---------------------------------------------------------------------------
-- 13. FK a auth.users solo si existe (en el ensayo local no existe).
-- ---------------------------------------------------------------------------
select test_assert(
    (to_regclass('auth.users') is not null) =
    (exists (select 1 from pg_constraint
             where conname = 'family_members_user_id_fkey'
               and conrelid = 'public.family_members'::regclass)),
    'FK a auth.users solo si la tabla existe');

-- ---------------------------------------------------------------------------
-- 14. CHECKs (NOT VALID + VALIDATE): rechazan valores fuera de rango.
-- ---------------------------------------------------------------------------
do $$
begin
  update public.elder_telemetry set battery_percent = 101 where elder_id = 'carmen';
  raise exception 'FAIL: battery 101 aceptada';
exception when check_violation then
  raise notice 'ok: battery 0..100';
end $$;
do $$
begin
  update public.elder_telemetry set latitude = 91 where elder_id = 'carmen';
  raise exception 'FAIL: latitud 91 aceptada';
exception when check_violation then
  raise notice 'ok: latitud -90..90';
end $$;
do $$
begin
  update public.elder_telemetry set longitude = -181 where elder_id = 'carmen';
  raise exception 'FAIL: longitud -181 aceptada';
exception when check_violation then
  raise notice 'ok: longitud -180..180';
end $$;
do $$
begin
  update public.elders set age = 130 where id = 'carmen';
  raise exception 'FAIL: edad 130 aceptada';
exception when check_violation then
  raise notice 'ok: edad 0..120';
end $$;
do $$
begin
  update public.elder_reminders set time_hm = '25:00' where elder_id = 'carmen';
  raise exception 'FAIL: hora 25:00 aceptada';
exception when check_violation then
  raise notice 'ok: time_hm HH:MM';
end $$;
do $$
begin
  update public.elders set name = repeat('x', 121) where id = 'carmen';
  raise exception 'FAIL: nombre de 121 aceptado';
exception when check_violation then
  raise notice 'ok: name <= 120';
end $$;
do $$
begin
  update public.elder_reminders set title = repeat('x', 121) where elder_id = 'carmen';
  raise exception 'FAIL: title de 121 aceptado';
exception when check_violation then
  raise notice 'ok: title <= 120';
end $$;
do $$
begin
  update public.elder_alert_messages set texto = repeat('x', 4001)
  where alerta_id = 'A-0001';
  raise exception 'FAIL: texto de 4001 aceptado';
exception when check_violation then
  raise notice 'ok: text <= 4000';
end $$;
do $$
begin
  insert into public.elder_geofences (elder_id, name, latitude, longitude)
  values ('carmen', 'Fuera', 91, 0);
  raise exception 'FAIL: geofence con latitud 91 aceptada';
exception when check_violation then
  raise notice 'ok: geofence latitud -90..90';
end $$;

drop function test_assert(boolean, text);
select 'TEST 012 INVITE HARDENING: TODO EN VERDE' as resultado;
