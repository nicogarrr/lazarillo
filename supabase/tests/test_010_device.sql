-- Test de la migración 010 (v2): alta del usuario 'device' por código de un
-- solo uso, con el código FUERA de public.elders (D1 de la auditoría 9 dic),
-- caducidad 24 h, bloqueo por fallos y sustitución del device anterior (R2).
-- Se ejecuta tras 001-010 y test_004..009. Usuarios del seed de test_004:
--   A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin F2.
--   Nuevos: N1=7777, N2=8888, N3=abab (usuarios Auth recién creados).

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

set role authenticated;

-- ---------------------------------------------------------------------------
-- 0. Sin identidad: las dos funciones exigen auth.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '';
do $$
begin
  perform public.lazarillo_claim_device('carmen', '123456789abc');
  raise exception 'FAIL: claim sin sub no falló';
exception when others then
  if sqlerrm like '%auth requerida%' then
    raise notice 'ok: sin sub, claim exige auth';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 1. Solo el admin de SU familia genera código; viewer y admin ajeno no.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
do $$
begin
  perform public.lazarillo_device_invite('carmen');
  raise exception 'FAIL: un viewer pudo generar código';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: viewer no genera código';
  else
    raise;
  end if;
end $$;

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
do $$
begin
  perform public.lazarillo_device_invite('carmen');
  raise exception 'FAIL: un admin de otra familia pudo generar código';
exception when others then
  if sqlerrm like '%solo un admin%' then
    raise notice 'ok: admin ajeno no genera código (mismo mensaje, sin oráculo)';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 2. A1 genera código (12 hex) para un mayor NUEVO.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
create temp table t010 (elder text, code text);
insert into t010 select public.lazarillo_add_elder('Benito', 81), null;
update t010 set code = public.lazarillo_device_invite((select elder from t010));
select test_assert(length((select code from t010)) = 12, 'A1: código de 12 caracteres');
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = (select elder from t010)
                      and e ->> 'device_code' = (select code from t010)
                      and (e ->> 'device_linked')::boolean = false) = 1,
                   'A1: su estado muestra el código y device_linked=false');

-- ---------------------------------------------------------------------------
-- 2b. D1 (auditoría): el código NO se puede leer por la tabla. El viewer no
--     lo ve en family_state Y elder_device_claims no tiene grants para él.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = (select elder from t010)
                      and e ->> 'device_code' is not null) = 0,
                   'V1: no ve códigos en family_state');
do $$
begin
  perform 1 from public.elder_device_claims limit 1;
  raise exception 'FAIL: un viewer leyó elder_device_claims';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: D1 cerrado: la tabla de códigos no tiene grants para authenticated';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 3. Código equivocado / id inexistente: error genérico; el código sigue vivo.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '77777777-7777-7777-7777-777777777777';
do $$
begin
  perform public.lazarillo_claim_device((select elder from t010), 'zzzzzzzzzzzz');
  raise exception 'FAIL: código equivocado aceptado';
exception when others then
  if sqlerrm like '%código no válido o ya usado%' then
    raise notice 'ok: código equivocado, error genérico';
  else
    raise;
  end if;
end $$;
do $$
begin
  perform public.lazarillo_claim_device('no-existe', (select code from t010));
  raise exception 'FAIL: id inexistente no falló';
exception when others then
  if sqlerrm like '%código no válido o ya usado%' then
    raise notice 'ok: id inexistente, mismo error genérico';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 4. Canje correcto: N1 entra como device, elder enlazado, código consumido.
-- ---------------------------------------------------------------------------
select public.lazarillo_claim_device((select elder from t010), (select code from t010));
select test_assert((select count(*) from public.family_members m
                    join public.elders e on e.family_id = m.family_id
                    where e.id = (select elder from t010)
                      and m.user_id = '77777777-7777-7777-7777-777777777777'
                      and m.role = 'device') = 1,
                   'N1: entra en la familia con rol device');
select test_assert((select e.device_user_id from public.elders e
                    where e.id = (select elder from t010)) = '77777777-7777-7777-7777-777777777777',
                   'elder: device_user_id registrado');
-- Re-canje con el mismo código: falla (un solo uso).
do $$
begin
  perform public.lazarillo_claim_device((select elder from t010), (select code from t010));
  raise exception 'FAIL: re-canjeado';
exception when others then
  if sqlerrm like '%código no válido o ya usado%' then
    raise notice 'ok: código de un solo uso';
  else
    raise;
  end if;
end $$;
-- Con RLS real: N1 ya lee a su mayor con su sesión (el hueco original del C4).
select test_assert((select count(*) from public.elders e
                    where e.id = (select elder from t010)) = 1,
                   'N1 (device): RLS le deja leer a su mayor tras el canje');

-- ---------------------------------------------------------------------------
-- 5. R2: un móvil NUEVO (N2) canjea otro código: el anterior (N1) sale de
--    family_members y el elder apunta a N2.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
update t010 set code = public.lazarillo_device_invite((select elder from t010));
set request.jwt.claim.sub = '88888888-8888-8888-8888-888888888888';
select public.lazarillo_claim_device((select elder from t010), (select code from t010));
select test_assert((select count(*) from public.family_members m
                    where m.user_id = '77777777-7777-7777-7777-777777777777'
                      and m.role = 'device') = 0,
                   'R2: el device anterior (N1) pierde su membresía');
select test_assert((select e.device_user_id from public.elders e
                    where e.id = (select elder from t010)) = '88888888-8888-8888-8888-888888888888',
                   'R2: el elder apunta al móvil nuevo (N2)');
select test_assert((select count(*) from public.family_members m
                    where m.user_id = '88888888-8888-8888-8888-888888888888'
                      and m.role = 'device') = 1,
                   'R2: N2 es el device de la familia');

-- H3 (011): N1, ya sin membresía, tampoco puede leer al elder que tenía.
set request.jwt.claim.sub = '77777777-7777-7777-7777-777777777777';
select test_assert((select count(*) from public.elders
                    where id = (select elder from t010)) = 0,
                   'R2 + H3: N1 sin membresía ya no ve su antiguo elder');

-- ---------------------------------------------------------------------------
-- 6. Caducidad 24 h: un código viejo no canjea y se limpia.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
update t010 set code = public.lazarillo_device_invite((select elder from t010));
reset role;  -- superusuario del ensayo: envejece el código (la tabla no tiene grants para authenticated)
update public.elder_device_claims set created_at = now() - interval '25 hours'
where elder_id = (select elder from t010);
set role authenticated;
-- N3 es un usuario NUEVO: no reutilizar 9999, que test_009 dejó como viewer de
-- F1 (con H3 un viewer no es device aunque tenga device_user_id).
set request.jwt.claim.sub = 'abababab-abab-abab-abab-abababababab';
do $$
begin
  perform public.lazarillo_claim_device((select elder from t010), (select code from t010));
  raise exception 'FAIL: código caducado aceptado';
exception when others then
  if sqlerrm like '%código no válido o ya usado%' then
    raise notice 'ok: código caducado (24 h) rechazado con el error genérico';
  else
    raise;
  end if;
end $$;

-- ---------------------------------------------------------------------------
-- 7. En 010 no había contador de fallos (se desharía con el rollback del
--    savepoint de plpgsql; medido); 012 añade un rate limit de intentos
--    COMPLETADOS (10/h), no de fallos. Tras el caducado de 6, el admin rota y
--    N3 canjea bien.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
update t010 set code = public.lazarillo_device_invite((select elder from t010));
set request.jwt.claim.sub = 'abababab-abab-abab-abab-abababababab';
select public.lazarillo_claim_device((select elder from t010), (select code from t010));
select test_assert((select e.device_user_id from public.elders e
                    where e.id = (select elder from t010)) = 'abababab-abab-abab-abab-abababababab',
                   'rotación tras caducidad: N3 canjea y queda enlazado');

-- Estado final del admin: enlazado y sin código pendiente.
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert((select count(*) from jsonb_array_elements(public.lazarillo_family_state() -> 'elders') e
                    where e ->> 'id' = (select elder from t010)
                      and (e ->> 'device_linked')::boolean = true
                      and e ->> 'device_code' is null) = 1,
                   'A1: device_linked=true y sin código pendiente');

-- ---------------------------------------------------------------------------
-- 8. H3 (011): N3 es el device de Benito; no ve ni escribe a Carmen.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = 'abababab-abab-abab-abab-abababababab';
select test_assert((select count(*) from public.elders
                    where id = (select elder from t010)) = 1,
                   'N3 (device): lee a su mayor (Benito)');
select test_assert((select count(*) from public.elders where id = 'carmen') = 0,
                   'N3 (device): NO ve a Carmen (otro elder de F1)');
do $$
begin
  insert into public.elder_telemetry (elder_id, battery_percent) values ('carmen', 42);
  raise exception 'FAIL: N3 escribió telemetry de Carmen';
exception when insufficient_privilege then
  raise notice 'ok: N3 no escribe telemetry de otro elder';
end $$;
do $$
begin
  insert into public.elder_band_events (elder_id, kind, occurred_at) values ('carmen', 'state', now());
  raise exception 'FAIL: N3 escribió eventos de pulsera de Carmen';
exception when insufficient_privilege then
  raise notice 'ok: N3 no escribe la pulsera de otro elder';
end $$;
do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
  values ('carmen', 'A-N3', 'INFO', 'abrir', '[]', 'x', now());
  raise exception 'FAIL: N3 escribió avisos de Carmen';
exception when insufficient_privilege then
  raise notice 'ok: N3 no escribe avisos de otro elder';
end $$;

reset role;
