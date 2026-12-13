-- Test de la migracion 027: flag de escalado de medicinas (apagado por
-- defecto) y ventana 30/60/120 por toma. Tras 001-027. Seed de test_004:
-- A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1, A2=4444 admin
-- F2; elders 'carmen' (F1) y 'rosa' (F2).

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

-- 1. Defectos seguros: flag apagado y ventana 60 en lo que ya existia.
select test_assert(
    (select med_escalation_enabled from public.elders where id = 'carmen') = false,
    'el flag de escalado nace apagado');
insert into public.elder_reminders (id, elder_id, time_hm, title)
values ('00000000-0000-4000-8000-000000000027', 'carmen', '09:00', 'Pastilla 027')
on conflict (id) do nothing;
select test_assert(
    (select med_window_min from public.elder_reminders
     where id = '00000000-0000-4000-8000-000000000027') = 60,
    'la ventana por defecto es 60 min');

-- 2. Solo 30/60/120: otra ventana se rechaza entera.
do $$
begin
  update public.elder_reminders set med_window_min = 45
  where id = '00000000-0000-4000-8000-000000000027';
  raise exception 'FAIL: ventana de 45 aceptada';
exception when check_violation then
  raise notice 'ok: ventana fuera de 30/60/120 rechazada';
end $$;

-- 3. El admin enciende el flag y fija la ventana de la toma.
set role authenticated;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
update public.elders set med_escalation_enabled = true where id = 'carmen';
update public.elder_reminders set med_window_min = 120
where id = '00000000-0000-4000-8000-000000000027';
select test_assert(
    (select med_escalation_enabled from public.elders where id = 'carmen'),
    'el admin puede encender el escalado');
select test_assert(
    (select med_window_min from public.elder_reminders
     where id = '00000000-0000-4000-8000-000000000027') = 120,
    'el admin puede fijar la ventana a 120');

-- 4. El viewer no enciende ni apaga nada (RLS: cero filas tocadas).
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
update public.elders set med_escalation_enabled = false where id = 'carmen';
select test_assert(
    (select med_escalation_enabled from public.elders where id = 'carmen'),
    'el viewer no puede apagar el escalado');

-- 5. El device lee su flag (lo necesita en el sync) pero no puede
--    escribirlo ni cambiar la ventana de su toma (guard de la 020).
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert(
    (select med_escalation_enabled from public.elders where id = 'carmen'),
    'el device lee el flag de su mayor');
update public.elders set med_escalation_enabled = false where id = 'carmen';
select test_assert(
    (select med_escalation_enabled from public.elders where id = 'carmen'),
    'el device no puede apagar su propio escalado');
do $$
begin
  update public.elder_reminders set med_window_min = 30
  where id = '00000000-0000-4000-8000-000000000027';
  raise exception 'FAIL: el device cambio la ventana';
exception when others then
  if sqlerrm like 'FAIL:%' then raise; end if;
  raise notice 'ok: el device no puede cambiar la ventana';
end $$;
-- Pero confirmar la toma sigue pudiendo (es su trabajo).
update public.elder_reminders set confirmed_date = '2026-12-13'
where id = '00000000-0000-4000-8000-000000000027';
select test_assert(
    (select confirmed_date from public.elder_reminders
     where id = '00000000-0000-4000-8000-000000000027') = '2026-12-13',
    'el device sigue pudiendo confirmar la toma');

-- 6. Una familia ajena ni ve el flag de carmen.
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert(
    (select count(*) from public.elders where id = 'carmen') = 0,
    'F2 no ve el mayor de F1 ni su flag');

-- Limpieza: dejar el seed como estaba para tests posteriores.
reset role;
update public.elders set med_escalation_enabled = false where id = 'carmen';
delete from public.elder_reminders
where id = '00000000-0000-4000-8000-000000000027';
