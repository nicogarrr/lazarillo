-- Test de la migracion 028: registro de tokens push FCM/APNs y cierre
-- del claim de escalado (complete/fail/dead-letter). Tras 001-028.
-- Fixtures propios (familia ...028) para no depender del seed de 004.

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

-- Reaplicable: fuera fixtures de una pasada anterior del ensayo.
delete from public.elder_alert_messages where alerta_id like 'A-028-%';
delete from public.family_push_tokens
where user_id in ('28282828-2828-2828-2828-282828282828',
                  '29292929-2929-2929-2929-292929292929');

insert into public.families (id, name, invite_code) values
  ('00000000-0000-0000-0000-000000000028', 'Familia 028', 'invite028a'),
  ('00000000-0000-0000-0000-000000000128', 'Familia 028 B', 'invite028b')
on conflict (id) do nothing;
insert into public.elders (id, family_id, name) values
  ('push028', '00000000-0000-0000-0000-000000000028', 'Push028')
on conflict (id) do nothing;
insert into public.family_members (family_id, user_id, role, display_name) values
  ('00000000-0000-0000-0000-000000000028',
   '28282828-2828-2828-2828-282828282828', 'admin', 'Admin028'),
  ('00000000-0000-0000-0000-000000000128',
   '28282828-2828-2828-2828-282828282828', 'viewer', 'Admin028B'),
  ('00000000-0000-0000-0000-000000000028',
   '29292929-2929-2929-2929-292929292929', 'viewer', 'Viewer028')
on conflict (family_id, user_id) do nothing;

-- 1. Registrar tokens propios: FCM y APNs, idempotente, APNs normalizado.
set role authenticated;
set request.jwt.claim.sub = '28282828-2828-2828-2828-282828282828';
select public.lazarillo_register_push_token(
    'fcm', 'fcmToken_028:APA91bExample-0123456789', 'android');
select public.lazarillo_register_push_token(
    'fcm', 'fcmToken_028:APA91bExample-0123456789', 'android');
select public.lazarillo_register_push_token(
    'apns', upper(repeat('a1b2c3d4', 8)), 'ios');
select test_assert(
    (select count(*) from public.lazarillo_my_push_tokens()) = 2,
    'registrar dos veces no duplica: FCM + APNs');
reset role;
select test_assert(
    (select token from public.family_push_tokens
     where provider = 'apns'
       and user_id = '28282828-2828-2828-2828-282828282828')
        = repeat('a1b2c3d4', 8),
    'token APNs guardado en minusculas');

-- 2. Validacion fail-closed y sin sesion no se registra nada.
set role authenticated;
set request.jwt.claim.sub = '28282828-2828-2828-2828-282828282828';
do $$
begin
  perform public.lazarillo_register_push_token('sms', repeat('a', 40), 'android');
  raise exception 'FAIL: proveedor sms aceptado';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: proveedor desconocido rechazado';
end $$;
do $$
begin
  perform public.lazarillo_register_push_token('fcm', 'token con espacios y /barra', 'android');
  raise exception 'FAIL: token FCM invalido aceptado';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: token FCM con forma invalida rechazado';
end $$;
do $$
begin
  perform public.lazarillo_register_push_token('apns', 'no-es-hex-no-es-hex-no-es-hex-zz', 'ios');
  raise exception 'FAIL: token APNs no hex aceptado';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: token APNs no hex rechazado';
end $$;
set request.jwt.claim.sub = '';
do $$
begin
  perform public.lazarillo_register_push_token('fcm', repeat('b', 40), 'android');
  raise exception 'FAIL: registro sin sesion aceptado';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: sin sesion no se registra';
end $$;

-- 3. La tabla no se lee ni se escribe por API directa.
set request.jwt.claim.sub = '28282828-2828-2828-2828-282828282828';
do $$
begin
  perform * from public.family_push_tokens;
  raise exception 'FAIL: authenticated lee family_push_tokens directo';
exception when insufficient_privilege then
  raise notice 'ok: tokens no legibles por API directa';
end $$;

-- 4. Nadie borra el token de otro; el propio si.
set request.jwt.claim.sub = '29292929-2929-2929-2929-292929292929';
select public.lazarillo_unregister_push_token(
    'fcm', 'fcmToken_028:APA91bExample-0123456789');
reset role;
select test_assert(
    (select count(*) from public.family_push_tokens
     where user_id = '28282828-2828-2828-2828-282828282828') = 2,
    'un familiar no borra el token de otro');
set role authenticated;
set request.jwt.claim.sub = '28282828-2828-2828-2828-282828282828';
select public.lazarillo_unregister_push_token(
    'apns', upper(repeat('a1b2c3d4', 8)));
select test_assert(
    (select count(*) from public.lazarillo_my_push_tokens()) = 1,
    'borrar el token propio funciona (APNs sin importar mayusculas)');

-- 5. Tope de 10 por proveedor: el 11o expulsa al mas antiguo.
do $$
declare i int;
begin
  for i in 1..11 loop
    perform public.lazarillo_register_push_token(
        'fcm', 'fcmToken_tope_' || lpad(i::text, 2, '0') || '_0123456789abcdef',
        'android');
  end loop;
end $$;
reset role;
select test_assert(
    (select count(*) from public.family_push_tokens
     where user_id = '28282828-2828-2828-2828-282828282828'
       and provider = 'fcm') = 10,
    'tope de 10 tokens FCM por usuario');

-- 6. GDPR: salir de una familia conservando otra no borra tokens;
--    perder la ultima membresia si.
delete from public.family_members
where family_id = '00000000-0000-0000-0000-000000000128'
  and user_id = '28282828-2828-2828-2828-282828282828';
select test_assert(
    (select count(*) from public.family_push_tokens
     where user_id = '28282828-2828-2828-2828-282828282828') = 10,
    'salir de una familia no borra tokens si queda otra membresia');
set role authenticated;
set request.jwt.claim.sub = '29292929-2929-2929-2929-292929292929';
select public.lazarillo_register_push_token(
    'fcm', 'fcmToken_viewer028_0123456789abcdef', 'android');
reset role;
delete from public.family_members
where user_id = '29292929-2929-2929-2929-292929292929';
select test_assert(
    (select count(*) from public.family_push_tokens
     where user_id = '29292929-2929-2929-2929-292929292929') = 0,
    'sin membresias no quedan tokens (GDPR)');

-- 7. Claim + complete: el paso avanza y se programa el siguiente.
set request.jwt.claim.sub = '';
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at,
     escalation_step, next_escalation_at)
values ('push028', 'A-028-1', 'CRITICO', 'abrir', '["familia-028"]',
        '[Lazarillo SIMULADO] SOS 028', now() - interval '6 minutes',
        1, now() - interval '1 minute'),
       ('push028', 'A-028-2', 'CRITICO', 'abrir', '["familia-028"]',
        '[Lazarillo SIMULADO] SOS 028 atendido', now() - interval '6 minutes',
        1, now() - interval '1 minute');
select test_assert(
    (select escalation_attempts from public.lazarillo_claim_due_escalations(50)
     where alerta_id = 'A-028-1') = 0,
    'claim devuelve intentos del paso');
select test_assert(
    public.lazarillo_complete_escalation(
        (select id from public.elder_alert_messages where alerta_id = 'A-028-1'),
        2, 5),
    'complete acepta el aviso reclamado');
select test_assert(
    (select escalation_step = 2 and escalation_attempts = 0
            and next_escalation_at > now() + interval '4 minutes'
     from public.elder_alert_messages where alerta_id = 'A-028-1'),
    'complete avanza paso y programa el siguiente vencimiento');

-- 8. Una confirmacion voy manda sobre el complete en vuelo.
insert into public.elder_alert_confirmations (message_id, elder_id, user_id, kind)
values ((select id from public.elder_alert_messages where alerta_id = 'A-028-2'),
        'push028', '28282828-2828-2828-2828-282828282828', 'voy')
on conflict do nothing;
select public.lazarillo_complete_escalation(
    (select id from public.elder_alert_messages where alerta_id = 'A-028-2'),
    2, 5);
select test_assert(
    (select next_escalation_at is null
     from public.elder_alert_messages where alerta_id = 'A-028-2'),
    'voy detiene el escalado aunque el worker complete despues');

-- 9. Fail con backoff y dead-letter al agotar intentos.
update public.elder_alert_messages
set next_escalation_at = now() - interval '1 minute'
where alerta_id = 'A-028-1';
select test_assert(
    (select count(*) from public.lazarillo_claim_due_escalations(50)
     where alerta_id = 'A-028-1') = 1,
    'el aviso vuelve a reclamarse al vencer');
select test_assert(
    (select attempts = 1 and not dead
     from public.lazarillo_fail_escalation(
        (select id from public.elder_alert_messages where alerta_id = 'A-028-1'),
        'dispatch_http_503; DROP TABLE', 1, 2)),
    'primer fallo: intento 1, reintento programado, sin dead-letter');
select test_assert(
    (select escalation_last_error = 'dispatch_http_503'
            and next_escalation_at > now()
     from public.elder_alert_messages where alerta_id = 'A-028-1'),
    'codigo de error saneado y backoff aplicado');
update public.elder_alert_messages
set next_escalation_at = now() - interval '1 minute'
where alerta_id = 'A-028-1';
select count(*) from public.lazarillo_claim_due_escalations(50);
select test_assert(
    (select attempts = 2 and dead
     from public.lazarillo_fail_escalation(
        (select id from public.elder_alert_messages where alerta_id = 'A-028-1'),
        'dispatch_no_delivery', 1, 2)),
    'segundo fallo con maximo 2: dead-letter');
update public.elder_alert_messages
set next_escalation_at = now() - interval '1 minute'
where alerta_id = 'A-028-1';
select test_assert(
    (select count(*) from public.lazarillo_claim_due_escalations(50)
     where alerta_id = 'A-028-1') = 0,
    'dead-letter no se reclama aunque el vencimiento pase');

-- 10. Solo servidor completa/falla/reclama.
set role authenticated;
set request.jwt.claim.sub = '28282828-2828-2828-2828-282828282828';
do $$
begin
  perform public.lazarillo_complete_escalation(1, 2, 5);
  raise exception 'FAIL: authenticated completo un escalado';
exception when insufficient_privilege then
  raise notice 'ok: authenticated no completa escalados';
end $$;
do $$
begin
  perform * from public.lazarillo_fail_escalation(1, 'x', 1, 5);
  raise exception 'FAIL: authenticated fallo un escalado';
exception when insufficient_privilege then
  raise notice 'ok: authenticated no falla escalados';
end $$;
reset role;

select 'TEST 028 PUSH TOKENS + ESCALATION WORKER: TODO EN VERDE' as resultado;
