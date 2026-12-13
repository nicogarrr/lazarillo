-- Test de la migracion 025: palabra secreta por RPC, insert de avisos por
-- columnas y arranque/parada del escalado. Tras 001-025. Seed de test_004:
-- A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1 (de carmen),
-- A2=4444 admin F2; elders 'carmen' (F1) y 'rosa' (F2).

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
update public.elders set secret_family_word = 'palabra-025'
where id = 'carmen';

-- 1. Viewer: ni palabra secreta por select directo, y la
--    RPC le devuelve {} (la palabra es del admin y del movil del mayor).
set role authenticated;
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
do $$
begin
    begin
        perform secret_family_word from public.elders;
        raise exception 'FAIL: viewer leyo secret_family_word directo';
    exception when insufficient_privilege then null;
    end;
    if public.lazarillo_secret_family_words() <> '{}'::jsonb then
        raise exception 'FAIL: la RPC dio la palabra a un viewer';
    end if;
    if not exists (select 1 from public.elders where id = 'carmen') then
        raise exception 'FAIL: viewer ya no puede leer la ficha del mayor';
    end if;
end $$;
select test_assert(true, 'viewer sin palabra secreta');

-- 2. Admin y device de carmen si reciben la palabra por RPC; otra familia no.
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert(
    public.lazarillo_secret_family_words() ->> 'carmen' = 'palabra-025',
    'admin recibe la palabra secreta por RPC');
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert(
    public.lazarillo_secret_family_words() ->> 'carmen' = 'palabra-025',
    'device del mayor recibe la palabra secreta por RPC');
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert(
    public.lazarillo_secret_family_words() ->> 'carmen' is null,
    'otra familia no recibe la palabra secreta');

-- 3. El device abre un CRITICO: nace con escalado a +2 min, sin acusar.
--    Y no puede insertarlo ya resuelto (columna fuera del grant).
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
values ('carmen', 'A-025-1', 'CRITICO', 'abrir', '["familia-1"]',
        '[Lazarillo SIMULADO] SOS 025', now());
select test_assert(
    (select next_escalation_at > now() + interval '1 minute'
        and next_escalation_at < now() + interval '3 minutes'
        and acknowledged_at is null and resolved_at is null
        and escalation_step = 0
     from public.elder_alert_messages where alerta_id = 'A-025-1'),
    'CRITICO abierto nace con escalado a +2 min');
do $$
begin
    begin
        insert into public.elder_alert_messages
            (elder_id, alerta_id, nivel, accion, texto, occurred_at,
             resolved_at)
        values ('carmen', 'A-025-x', 'CRITICO', 'abrir', 'x', now(), now());
        raise exception 'FAIL: device inserto un aviso ya resuelto';
    exception when insufficient_privilege then null;
    end;
end $$;
select test_assert(true, 'device no puede pre-resolver ni pre-acusar avisos');

-- Un AVISO nace a +15 min; un INFO no escala.
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, texto, occurred_at)
values ('carmen', 'A-025-2', 'AVISO', 'abrir', 'aviso 025', now()),
       ('carmen', 'A-025-3', 'INFO', 'abrir', 'info 025', now());
select test_assert(
    (select next_escalation_at > now() + interval '14 minutes'
     from public.elder_alert_messages where alerta_id = 'A-025-2'),
    'AVISO abierto nace con escalado a +15 min');
select test_assert(
    (select next_escalation_at is null
     from public.elder_alert_messages where alerta_id = 'A-025-3'),
    'INFO no escala');

-- 4. Acusar un AVISO detiene su escalado; acusar un CRITICO no (voy/llamo).
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select public.lazarillo_ack_alert(
    (select id from public.elder_alert_messages where alerta_id = 'A-025-2'),
    false);
select test_assert(
    (select next_escalation_at is null and acknowledged_at is not null
     from public.elder_alert_messages where alerta_id = 'A-025-2'),
    'acusar un AVISO detiene el escalado');
select public.lazarillo_ack_alert(
    (select id from public.elder_alert_messages where alerta_id = 'A-025-1'),
    false);
select test_assert(
    (select next_escalation_at is not null and acknowledged_at is not null
     from public.elder_alert_messages where alerta_id = 'A-025-1'),
    'acusar un CRITICO no detiene el escalado');

-- 5. El motor resuelve la alerta: el escalado abierto se detiene.
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, texto, occurred_at)
values ('carmen', 'A-025-1', 'INFO', 'resolver', 'resuelto 025', now());
select test_assert(
    (select next_escalation_at is null
     from public.elder_alert_messages
     where alerta_id = 'A-025-1' and accion = 'abrir'),
    'resolver del motor detiene el escalado abierto');

reset role;
