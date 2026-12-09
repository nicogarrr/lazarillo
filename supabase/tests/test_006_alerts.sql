-- Test de la migración 006: log de mensajes del AlertEngine (subida AlertCenter).
-- Tras 001-006. Usuarios del seed de test_004: A1=1111 admin F1, V1=2222 viewer F1,
-- D1=3333 device F1, A2=4444 admin F2. Elders del seed: 'carmen' (F1), 'manuel' (F2).

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

-- Fixture H3 (011): un aviso de OTRO elder de la misma familia (Paco). D1,
-- device de Carmen, no debe verlo ni poder insertar avisos suyos.
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
values ('paco', 'A-P1', 'INFO', 'abrir', '["familia-1"]',
        '[Lazarillo SIMULADO] Paco', '2026-12-08T10:55:00Z');

set role authenticated;

-- ---------------------------------------------------------------------------
-- 1. El device de F1 sube mensajes de su mayor; quedan etiquetas simbólicas,
--    nunca contactos reales, y el texto con la marca de simulado.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';

insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, fall, occurred_at)
values ('carmen', 'A-0001', 'AVISO', 'escalar',
        '["familia-1", "familia-2"]',
        '[Lazarillo SIMULADO] carmen necesita ayuda en salon. SIMULADO; sin validación clínica; NO PROBADO en hardware',
        'OBSERVADO', '2026-12-08T11:00:00Z');
select test_assert((select count(*) from public.elder_alert_messages
                    where elder_id = 'carmen' and alerta_id = 'A-0001') = 1,
                   'device inserta mensaje de alerta de su mayor');
select test_assert((select texto from public.elder_alert_messages
                    where alerta_id = 'A-0001') like '[Lazarillo SIMULADO]%',
                   'el texto conserva la marca de simulado');
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'paco') = 0,
                   'device no ve los avisos de otro elder (Paco)');

-- Idempotencia del reintento del móvil: mismo (elder, alerta, accion, instante) no duplica.
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, fall, occurred_at)
values ('carmen', 'A-0001', 'AVISO', 'escalar',
        '["familia-1", "familia-2"]',
        '[Lazarillo SIMULADO] carmen necesita ayuda en salon. SIMULADO; sin validación clínica; NO PROBADO en hardware',
        'OBSERVADO', '2026-12-08T11:00:00Z')
on conflict (elder_id, alerta_id, accion, occurred_at) do nothing;
select test_assert((select count(*) from public.elder_alert_messages
                    where elder_id = 'carmen' and alerta_id = 'A-0001') = 1,
                   'reintento idempotente: no duplica la misma acción en el mismo instante');

-- ---------------------------------------------------------------------------
-- 2. La familia de F1 lo lee (viewer incluido); F2 NO lo ve.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'carmen') = 1,
                   'viewer de F1 lee los mensajes de su mayor');
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'paco') = 1,
                   'viewer de F1 SÍ ve también los avisos de Paco (familia entera)');

set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert((select count(*) from public.elder_alert_messages where elder_id = 'carmen') = 0,
                   'F2 NO ve mensajes de un mayor ajeno');

-- ---------------------------------------------------------------------------
-- 3. Nadie que no sea el device puede insertar; append-only por API.
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, fall, occurred_at)
  values ('carmen', 'A-0002', 'AVISO', 'abrir', '["familia-1"]', 'x', 'NOT_INFERRED', '2026-12-08T11:01:00Z');
  raise exception 'FAIL: admin pudo insertar';
exception when insufficient_privilege then
  raise notice 'ok: admin NO puede insertar (RLS con rol device)';
end $$;

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, fall, occurred_at)
  values ('paco', 'A-0005', 'AVISO', 'abrir', '["familia-1"]', 'x', 'NOT_INFERRED', '2026-12-08T11:04:00Z');
  raise exception 'FAIL: device de F1 pudo insertar para Paco (otro elder de F1)';
exception when insufficient_privilege then
  raise notice 'ok: device de F1 NO puede insertar para otro elder de SU familia';
end $$;
do $$
begin
  insert into public.elder_alert_messages
      (elder_id, alerta_id, nivel, accion, destinatarios, texto, fall, occurred_at)
  values ('manuel', 'A-0003', 'AVISO', 'abrir', '["familia-1"]', 'x', 'NOT_INFERRED', '2026-12-08T11:02:00Z');
  raise exception 'FAIL: device de F1 pudo insertar para mayor de F2';
exception when insufficient_privilege then
  raise notice 'ok: device de F1 NO puede insertar para un mayor de F2';
end $$;

do $$
begin
  update public.elder_alert_messages set texto = 'tocado' where alerta_id = 'A-0001';
  raise exception 'FAIL: update permitido';
exception when insufficient_privilege then
  raise notice 'ok: append-only: sin update por API';
end $$;
do $$
begin
  delete from public.elder_alert_messages where alerta_id = 'A-0001';
  raise exception 'FAIL: delete permitido';
exception when insufficient_privilege then
  raise notice 'ok: append-only: sin delete por API';
end $$;
select test_assert((select count(*) from public.elder_alert_messages where alerta_id = 'A-0001') = 1,
                   'el mensaje sigue intacto tras los intentos de update/delete');

-- ---------------------------------------------------------------------------
-- 4. Certezas: por defecto NOT_INFERRED; el esquema no infiere nada.
-- ---------------------------------------------------------------------------
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
values ('carmen', 'A-0004', 'INFO', 'abrir', '["pantalla-mayor"]', '[Lazarillo SIMULADO] x', '2026-12-08T11:03:00Z');
select test_assert((select certeza from public.elder_alert_messages where alerta_id = 'A-0004') = 'NOT_INFERRED',
                   'certeza NOT_INFERRED por defecto');
select test_assert((select fall from public.elder_alert_messages where alerta_id = 'A-0004') = 'NOT_INFERRED',
                   'fall NOT_INFERRED por defecto');

select 'TEST 006 ALERTS: TODO EN VERDE' as resultado;
