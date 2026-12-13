-- Test de la migracion 030: vaciado de huerfanos (intentos, ruta
-- re-referenciada excluida) y purga de retencion tras flag (dry-run no
-- borra, plazos por tabla, lo vivo no caduca). Tras 001-030.
-- Fixtures propios (familia ...030) y reaplicable.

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

-- Limpieza de una pasada anterior (reaplicacion del ensayo).
delete from public.families
where id = '00000000-0000-0000-0000-000000000030';
delete from public.elder_photo_orphans where path like 'ret030%';
delete from storage.objects where name like 'ret030%';
delete from public.family_push_tokens
where user_id = '30303030-3030-3030-3030-303030303030';
delete from public.family_join_attempts
where user_id = '30303030-3030-3030-3030-303030303030';
delete from public.device_claim_attempts
where user_id = '30303030-3030-3030-3030-303030303030';

insert into public.families (id, name, invite_code) values
  ('00000000-0000-0000-0000-000000000030', 'Familia 030', 'invite030a');
insert into public.elders (id, family_id, name) values
  ('ret030', '00000000-0000-0000-0000-000000000030', 'Ret030');
insert into public.family_members (family_id, user_id, role, display_name) values
  ('00000000-0000-0000-0000-000000000030',
   '30303030-3030-3030-3030-303030303030', 'admin', 'Admin030'),
  ('00000000-0000-0000-0000-000000000030',
   '31313131-3131-3131-3131-313131313131', 'viewer', 'Viewer030');

-- Avisos: viejo resuelto (purga), viejo CRITICO sin confirmar (se queda),
-- viejo con escalado pendiente (se queda), reciente resuelto (se queda).
insert into public.elder_alert_messages
  (elder_id, alerta_id, nivel, accion, texto, occurred_at, resolved_at)
values ('ret030', 'A-030-viejo', 'AVISO', 'abrir', 'viejo resuelto',
        now() - interval '400 days', now() - interval '399 days');
insert into public.elder_alert_messages
  (elder_id, alerta_id, nivel, accion, texto, occurred_at)
values ('ret030', 'A-030-critico', 'CRITICO', 'escalar',
        'critico sin confirmar', now() - interval '400 days');
insert into public.elder_alert_messages
  (elder_id, alerta_id, nivel, accion, texto, occurred_at, resolved_at,
   next_escalation_at)
values ('ret030', 'A-030-pendiente', 'AVISO', 'escalar',
        'escalado pendiente', now() - interval '400 days',
        now() - interval '399 days', now() + interval '1 hour');
insert into public.elder_alert_messages
  (elder_id, alerta_id, nivel, accion, texto, occurred_at, resolved_at)
values ('ret030', 'A-030-nuevo', 'AVISO', 'abrir', 'reciente resuelto',
        now() - interval '10 days', now() - interval '9 days');
insert into public.elder_alert_confirmations (message_id, elder_id, user_id, kind)
select id, 'ret030', '30303030-3030-3030-3030-303030303030', 'resuelto'
from public.elder_alert_messages where alerta_id = 'A-030-viejo';

-- La 019 poda al insertar lo caducado hace mas de 7 dias: el viejo
-- desaparece solo y la purga de la 030 es solo red de seguridad.
insert into public.elder_expired_notices
  (elder_id, id, kind, sender, known, happened_at, expired_at)
values ('ret030', 'n030-viejo', 'call', 'Clinica', true,
        now() - interval '200 days', now() - interval '200 days'),
       ('ret030', 'n030-nuevo', 'call', 'Clinica', true, now(), now());
insert into public.elder_band_events (elder_id, kind, room, occurred_at, received_at)
values ('ret030', 'zone_change', 'cocina',
        now() - interval '200 days', now() - interval '200 days'),
       ('ret030', 'zone_change', 'salon', now(), now());
insert into public.elder_tv_requests (elder_id, kind, status, created_at, updated_at)
values ('ret030', 'message', 'done',
        now() - interval '100 days', now() - interval '100 days'),
       ('ret030', 'message', 'pending',
        now() - interval '100 days', now() - interval '100 days');
insert into public.elder_volume_notices (elder_id, kind, grp, day)
values ('ret030', 'forced', 'ring', current_date - 200),
       ('ret030', 'forced', 'call', current_date);
-- La guarda de acks (023) solo acepta dias reales de la cita: una cita
-- vieja con su acuse viejo y una de hoy con su acuse de hoy.
insert into public.elder_events
  (id, elder_id, title, event_date, version_at, schedule_changed_at)
values (public.agenda_event_id('ret030',
          '00000000-0000-0000-0000-000000000330'::uuid),
        'ret030', 'Cita vieja 030', current_date - 400, 1,
        now() - interval '400 days'),
       (public.agenda_event_id('ret030',
          '00000000-0000-0000-0000-000000000331'::uuid),
        'ret030', 'Cita nueva 030', current_date, 1, now());
insert into public.elder_event_acks (event_id, occurrence_date, elder_id, event_version)
select id, current_date - 400, 'ret030', schedule_changed_at
from public.elder_events
where elder_id = 'ret030' and title = 'Cita vieja 030';
insert into public.elder_event_acks (event_id, occurrence_date, elder_id, event_version)
select id, current_date, 'ret030', schedule_changed_at
from public.elder_events
where elder_id = 'ret030' and title = 'Cita nueva 030';
insert into public.family_join_attempts (user_id, attempted_at)
values ('30303030-3030-3030-3030-303030303030', now() - interval '100 days'),
       ('30303030-3030-3030-3030-303030303030', now());
insert into public.device_claim_attempts (user_id, attempted_at)
values ('30303030-3030-3030-3030-303030303030', now() - interval '100 days'),
       ('30303030-3030-3030-3030-303030303030', now());
insert into public.family_push_tokens (user_id, provider, platform, token, updated_at)
values ('30303030-3030-3030-3030-303030303030', 'fcm', 'android',
        'tokenViejo030:APA91bExample-0123456789',
        now() - interval '200 days'),
       ('30303030-3030-3030-3030-303030303030', 'fcm', 'android',
        'tokenNuevo030:APA91bExample-0123456789', now());
-- El trigger touch pone updated_at=now() al insertar: se apaga solo para
-- sembrar la fila vieja y se vuelve a encender.
alter table public.elder_telemetry
  disable trigger elder_telemetry_touch_updated_at;
insert into public.elder_telemetry
  (elder_id, battery_percent, latitude, longitude, accuracy_m, updated_at)
values ('ret030', 66, 43.36, -5.85, 12, now() - interval '200 days');
alter table public.elder_telemetry
  enable trigger elder_telemetry_touch_updated_at;

-- Huerfanos: uno normal y uno cuya ruta un contacto vuelve a referenciar.
insert into public.elder_contacts (elder_id, name, phone, photo_url) values
  ('ret030', 'Viva', '600000030', 'ret030/viva.jpg');
insert into public.elder_photo_orphans (bucket, path, elder_id, family_id, reason)
values ('contact-photos', 'ret030/huerfana.jpg', 'ret030',
        '00000000-0000-0000-0000-000000000030', 'contact_deleted'),
       ('contact-photos', 'ret030/viva.jpg', 'ret030',
        '00000000-0000-0000-0000-000000000030', 'photo_replaced');
insert into storage.objects (bucket_id, name) values
  ('contact-photos', 'ret030/huerfana.jpg'),
  ('contact-photos', 'ret030/viva.jpg');

-- 1. Permisos: la purga es solo servidor ------------------------------------
select test_assert(
  not has_function_privilege('anon',
      'public.lazarillo_retention_purge(boolean, int)', 'execute')
  and not has_function_privilege('authenticated',
      'public.lazarillo_retention_purge(boolean, int)', 'execute'),
  'anon/authenticated no ejecutan la purga de retencion');
select test_assert(
  not has_function_privilege('anon',
      'public.lazarillo_photo_orphan_failed(text, text, text)', 'execute'),
  'anon no registra fallos de huerfanos');

-- 2. Lista de huerfanos: excluye la ruta re-referenciada --------------------
set request.jwt.claim.sub = '30303030-3030-3030-3030-303030303030';
select test_assert(
  exists (select 1 from public.lazarillo_photo_orphans()
          where path = 'ret030/huerfana.jpg'),
  'admin ve el huerfano en la lista');
select test_assert(
  not exists (select 1 from public.lazarillo_photo_orphans()
              where path = 'ret030/viva.jpg'),
  'la ruta re-referenciada no sale en la lista de huerfanos');
select test_assert(
  public.lazarillo_photo_orphan_failed(
      'contact-photos', 'ret030/huerfana.jpg', 'storage_http_500'),
  'admin registra el fallo de vaciado');
select test_assert(
  exists (select 1 from public.elder_photo_orphans
          where path = 'ret030/huerfana.jpg' and attempts = 1
            and last_error = 'storage_http_500'),
  'el fallo queda registrado con intentos=1');
set request.jwt.claim.sub = '31313131-3131-3131-3131-313131313131';
select test_assert(
  public.lazarillo_photo_orphan_failed(
      'contact-photos', 'ret030/huerfana.jpg', 'x') = false,
  'viewer no registra fallos de huerfanos');
set request.jwt.claim.sub = '';

-- 3. Dry-run: cuenta sin borrar ---------------------------------------------
select test_assert(
  (public.lazarillo_retention_purge(true, 5000) -> 'counts'
     ->> 'alert_messages')::int >= 1
  and (public.lazarillo_retention_purge(true, 5000) ->> 'dry_run')::boolean,
  'dry-run cuenta avisos purgables sin borrar');
select test_assert(
  exists (select 1 from public.elder_alert_messages
          where alerta_id = 'A-030-viejo')
  and exists (select 1 from public.elder_photo_orphans
              where path = 'ret030/viva.jpg'),
  'dry-run no borra nada');

-- 4. Purga real: fuera lo viejo, se queda lo vivo ---------------------------
select public.lazarillo_retention_purge(false, 5000);
select test_assert(
  not exists (select 1 from public.elder_alert_messages
              where alerta_id = 'A-030-viejo')
  and not exists (select 1 from public.elder_alert_confirmations c
                  where c.elder_id = 'ret030'),
  'aviso viejo resuelto purgado con sus confirmaciones');
select test_assert(
  exists (select 1 from public.elder_alert_messages
          where alerta_id = 'A-030-critico')
  and exists (select 1 from public.elder_alert_messages
              where alerta_id = 'A-030-pendiente')
  and exists (select 1 from public.elder_alert_messages
              where alerta_id = 'A-030-nuevo'),
  'CRITICO sin confirmar, escalado pendiente y aviso reciente se quedan');
select test_assert(
  not exists (select 1 from public.elder_expired_notices
              where id = 'n030-viejo')
  and exists (select 1 from public.elder_expired_notices
              where id = 'n030-nuevo')
  and (select count(*) from public.elder_band_events
       where elder_id = 'ret030') = 1
  and (select count(*) from public.elder_volume_notices
       where elder_id = 'ret030') = 1,
  'caducados/banda/volumen viejos fuera, recientes dentro');
select test_assert(
  (select count(*) from public.elder_tv_requests
   where elder_id = 'ret030' and status = 'pending') = 1
  and not exists (select 1 from public.elder_tv_requests
                  where elder_id = 'ret030' and status = 'done')
  and (select count(*) from public.elder_event_acks
       where elder_id = 'ret030') = 1,
  'TV terminal vieja fuera, pending y acuse reciente dentro');
select test_assert(
  (select count(*) from public.family_join_attempts
   where user_id = '30303030-3030-3030-3030-303030303030') = 1
  and (select count(*) from public.device_claim_attempts
       where user_id = '30303030-3030-3030-3030-303030303030') = 1
  and (select count(*) from public.family_push_tokens
       where user_id = '30303030-3030-3030-3030-303030303030') = 1,
  'intentos y token push viejos fuera, recientes dentro');
select test_assert(
  exists (select 1 from public.elder_telemetry
          where elder_id = 'ret030' and battery_percent = 66
            and latitude is null and longitude is null
            and accuracy_m is null),
  'telemetria vieja: coordenadas limpias, bateria se queda');
select test_assert(
  not exists (select 1 from public.elder_photo_orphans
              where path = 'ret030/viva.jpg')
  and exists (select 1 from public.elder_photo_orphans
              where path = 'ret030/huerfana.jpg' and attempts = 1),
  'cola: sale la re-referenciada, el huerfano real sigue esperando vaciado');

-- 5. Segunda purga: idempotente (nada mas que borrar de los fixtures) -------
select test_assert(
  (public.lazarillo_retention_purge(false, 5000) -> 'counts'
     ->> 'orphan_queue_rereferenced')::int = 0,
  'segunda purga sin re-referenciadas nuevas');
