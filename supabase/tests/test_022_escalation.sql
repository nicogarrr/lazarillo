-- Test de la migracion 022: confirmaciones de la familia y claim de
-- escalados vencidos. Tras 001-022. Seed de test_004: A1=1111 admin F1,
-- V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin F2; elders 'carmen'
-- (F1) y 'manuel' (F2).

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

-- Fixtures como superusuario (sin RLS): dos avisos vencidos de carmen y uno
-- de manuel; solo el primero debe reclamarse tras confirmar el segundo.
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at,
     next_escalation_at)
values ('carmen', 'A-022-1', 'CRITICO', 'escalar', '["familia-1"]',
        '[Lazarillo SIMULADO] SOS de prueba 022', now() - interval '6 minutes',
        now() - interval '1 minute'),
       ('carmen', 'A-022-2', 'CRITICO', 'escalar', '["familia-1"]',
        '[Lazarillo SIMULADO] SOS atendido 022', now() - interval '6 minutes',
        now() - interval '1 minute'),
       ('manuel', 'A-022-3', 'AVISO', 'escalar', '["familia-2"]',
        '[Lazarillo SIMULADO] aviso F2 022', now() - interval '20 minutes',
        now() - interval '1 minute');

-- 1. La familia confirma: viewer puede decir "voy" y eso acusa + detiene.
set role authenticated;
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select public.lazarillo_confirm_alert(
    (select id from public.elder_alert_messages where alerta_id = 'A-022-2'),
    'voy');
select test_assert(
    (select acknowledged_at is not null and next_escalation_at is null
     from public.elder_alert_messages where alerta_id = 'A-022-2'),
    'voy acusa el aviso y detiene el escalado');
select test_assert(
    (select count(*) from public.elder_alert_confirmations
     where elder_id = 'carmen' and kind = 'voy') = 1,
    'la confirmacion queda registrada para la familia');

-- Repetir la misma confirmacion no duplica (idempotente).
select public.lazarillo_confirm_alert(
    (select id from public.elder_alert_messages where alerta_id = 'A-022-2'),
    'voy');
select test_assert(
    (select count(*) from public.elder_alert_confirmations
     where elder_id = 'carmen' and kind = 'voy') = 1,
    'confirmar dos veces no duplica');

-- 2. "no_puedo" adelanta el vencimiento, no detiene nada.
select public.lazarillo_confirm_alert(
    (select id from public.elder_alert_messages where alerta_id = 'A-022-1'),
    'no_puedo');
select test_assert(
    (select next_escalation_at <= now()
     from public.elder_alert_messages where alerta_id = 'A-022-1'),
    'no_puedo deja el escalado vencido para la proxima pasada');

-- 3. Una familia ajena no confirma avisos de carmen (error generico) y el
--    device tampoco: confirmar es de la familia.
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
do $$
begin
  perform public.lazarillo_confirm_alert(
      (select id from public.elder_alert_messages where alerta_id = 'A-022-1'),
      'voy');
  raise exception 'FAIL: F2 confirmo un aviso de F1';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: familia ajena no puede confirmar';
end $$;

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
do $$
begin
  perform public.lazarillo_confirm_alert(
      (select id from public.elder_alert_messages where alerta_id = 'A-022-1'),
      'voy');
  raise exception 'FAIL: el device confirmo un aviso';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: el device no puede confirmar';
end $$;

-- 4. Confirmacion invalida: rechazada.
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
do $$
begin
  perform public.lazarillo_confirm_alert(
      (select id from public.elder_alert_messages where alerta_id = 'A-022-1'),
      'quizas');
  raise exception 'FAIL: confirmacion invalida aceptada';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: confirmacion invalida rechazada';
end $$;

-- 5. RLS de lectura: F1 ve sus confirmaciones, F2 no ve las de carmen.
select test_assert(
    (select count(*) from public.elder_alert_confirmations
     where elder_id = 'carmen') = 2,
    'admin F1 lee las confirmaciones de su mayor');
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert(
    (select count(*) from public.elder_alert_confirmations
     where elder_id = 'carmen') = 0,
    'F2 no ve confirmaciones de un mayor ajeno');

-- 6. Claim de vencidos: solo servidor. Como authenticated no se puede;
--    como superusuario (banco local, sin service_role) reclama A-022-1 y
--    A-022-3, nunca A-022-2 (confirmado voy), y no repite en la 2a pasada.
do $$
begin
  perform * from public.lazarillo_claim_due_escalations(50);
  raise exception 'FAIL: authenticated pudo reclamar escalados';
exception when insufficient_privilege then
  raise notice 'ok: authenticated no puede reclamar escalados';
end $$;

reset role;
select test_assert(
    (select count(*) from public.lazarillo_claim_due_escalations(50)
     where alerta_id in ('A-022-1', 'A-022-3')) = 2,
    'claim devuelve los vencidos sin confirmar');
select test_assert(
    (select count(*) from public.lazarillo_claim_due_escalations(50)
     where alerta_id in ('A-022-1', 'A-022-2', 'A-022-3')) = 0,
    'segunda pasada no repite: vencimiento provisional aplicado');

select 'TEST 022 ESCALATION: TODO EN VERDE' as resultado;
