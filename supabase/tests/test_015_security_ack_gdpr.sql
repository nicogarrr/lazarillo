-- Test de la migraciÃ³n 015: seed/legacy rotado, device Ãºnico, acuse/resoluciÃ³n
-- de avisos, GDPR (export/delete) y mesura de las tablas de rate limit.
-- Tras 001-015 y test_004..014. Usuarios de test_004:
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

-- Familias huÃ©rfanas PREEXISTENTES (algÃºn fixture de tests anteriores crea una
-- familia sin miembros a propÃ³sito, p. ej. el default de 012). El test de
-- borrado comprueba que 015 no aÃ±ade ninguna nueva.
create temp table t15_orphans_before as
select f.id
from public.families f
where not exists (
    select 1 from public.family_members m where m.family_id = f.id
);

-- ---------------------------------------------------------------------------
-- 1. Seed/legacy: 015 lo rota a 32 hex, vigente 90 dÃ­as, y el viejo no vale.
-- ---------------------------------------------------------------------------
reset role;
create temp table t15_seed as
select invite_code, invite_code_rotated_at, invite_code_expires_at
from public.families
where id = '00000000-0000-0000-0000-000000000001';
grant select on t15_seed to authenticated;

select test_assert((select invite_code from t15_seed) ~ '^[0-9a-f]{32}$',
                   '015: el seed es 32 hex');
select test_assert((select invite_code from t15_seed) <> 'LAZARILLO01',
                   '015: el seed LAZARILLO01 ya no estÃ¡ en claro');
select test_assert((select invite_code_rotated_at from t15_seed) is not null,
                   '015: invite_code_rotated_at del seed');
select test_assert((select invite_code_expires_at from t15_seed)
                   between now() + interval '89 days' and now() + interval '91 days',
                   '015: el seed caduca a 90 dÃ­as');

set role authenticated;
set request.jwt.claim.sub = 'f0f0f0f0-f0f0-f0f0-f0f0-f0f0f0f0f0f0';
do $$
begin
  perform public.lazarillo_join_family('lazarillo01');
  raise exception 'FAIL: el seed viejo LAZARILLO01 sigue valiendo';
exception when others then
  if position('invitaci' in sqlerrm) > 0 then
    raise notice 'ok: el cÃ³digo LAZARILLO01 ya no vale';
  else
    raise;
  end if;
end $$;
select test_assert(public.lazarillo_join_family(upper((select invite_code from t15_seed)))
                   = '00000000-0000-0000-0000-000000000001',
                   'el seed rotado sÃ­ vale (case-insensitive)');
reset role;

-- ---------------------------------------------------------------------------
-- 2. Device Ãºnico: Ã­ndice parcial y liberaciÃ³n del elder anterior.
-- ---------------------------------------------------------------------------
select test_assert(exists (
    select 1 from pg_indexes
    where schemaname = 'public'
      and indexname = 'elders_device_user_id_uidx'),
    '015: existe elders_device_user_id_uidx');
select test_assert((select indexdef from pg_indexes
                    where schemaname = 'public'
                      and indexname = 'elders_device_user_id_uidx') like '%UNIQUE%',
                   '015: el Ã­ndice de device es UNIQUE');
select test_assert((select indexdef from pg_indexes
                    where schemaname = 'public'
                      and indexname = 'elders_device_user_id_uidx')
                   like '%device_user_id IS NOT NULL%',
                   '015: el Ã­ndice de device es parcial (solo no nulos)');

-- Fixture directa: dos elders no pueden apuntar al mismo usuario.
insert into public.families (id, name, invite_code)
values ('00000000-0000-0000-0000-000000000f15', 'Device unico 015',
        'ffffffffffffffffffffffffffffff15');
insert into public.family_members (family_id, user_id, role, display_name)
values ('00000000-0000-0000-0000-000000000f15',
        'f5f5f5f5-f5f5-f5f5-f5f5-f5f5f5f5f5f5', 'admin', 'F5');
insert into public.elders (id, family_id, name) values
  ('dev15-a', '00000000-0000-0000-0000-000000000f15', 'Device A'),
  ('dev15-b', '00000000-0000-0000-0000-000000000f15', 'Device B');
do $$
begin
  update public.elders set device_user_id = 'f5f5f5f5-f5f5-f5f5-f5f5-f5f5f5f5f5f5'
  where id = 'dev15-a';
  update public.elders set device_user_id = 'f5f5f5f5-f5f5-f5f5-f5f5-f5f5f5f5f5f5'
  where id = 'dev15-b';
  raise exception 'FAIL: dos elders con el mismo device_user_id';
exception when unique_violation then
  raise notice 'ok: unique_violation al repetir device_user_id';
end $$;

-- Claim real: F1 admin crea familia/elders y los devices canjean.
set role authenticated;
set request.jwt.claim.sub = 'f1f1f1f1-f1f1-f1f1-f1f1-f1f1f1f1f1f1';
create temp table t15_fam as select * from public.lazarillo_create_family('Claim 015');
create temp table t15_e1 as select public.lazarillo_add_elder_in_family('Device Uno', (select family_id from t15_fam), 80) as id;
create temp table t15_e2 as select public.lazarillo_add_elder_in_family('Device Dos', (select family_id from t15_fam), 81) as id;
create temp table t15_code1 as
select public.lazarillo_device_invite((select id from t15_e1)) as code;

-- F2 canjea el elder 1.
set request.jwt.claim.sub = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2';
select public.lazarillo_claim_device((select id from t15_e1),
                                  (select code from t15_code1));
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e1))
                   = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2',
                   'claim: el elder 1 queda enlazado al device F2');

-- El MISMO device canjea el elder 2: se libera el elder 1.
set role authenticated;
set request.jwt.claim.sub = 'f1f1f1f1-f1f1-f1f1-f1f1-f1f1f1f1f1f1';
create temp table t15_code2 as
select public.lazarillo_device_invite((select id from t15_e2)) as code;
set request.jwt.claim.sub = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2';
select public.lazarillo_claim_device((select id from t15_e2),
                                  (select code from t15_code2));
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e1)) is null,
                   'device Ãºnico: el elder anterior se libera');
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e2))
                   = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2',
                   'device Ãºnico: el elder nuevo queda enlazado');
select test_assert((select count(*) from public.family_members
                    where family_id = (select family_id from t15_fam)
                      and user_id = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2'
                      and role = 'device') = 1,
                   'device Ãºnico: una sola membresÃ­a device en la familia');

-- Otro device (F3) canjea el elder 1 (el anterior de F2 ya estÃ¡ libre).
set role authenticated;
set request.jwt.claim.sub = 'f1f1f1f1-f1f1-f1f1-f1f1-f1f1f1f1f1f1';
create temp table t15_code3 as
select public.lazarillo_device_invite((select id from t15_e1)) as code;
set request.jwt.claim.sub = 'f3f3f3f3-f3f3-f3f3-f3f3-f3f3f3f3f3f3';
select public.lazarillo_claim_device((select id from t15_e1),
                                  (select code from t15_code3));
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e1))
                   = 'f3f3f3f3-f3f3-f3f3-f3f3-f3f3f3f3f3f3',
                   'claim: otro device entra en el elder 1');
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e2))
                   = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2',
                   'claim: el elder 2 sigue con F2');

-- F2 canjea en OTRA familia: libera su elder anterior y su membresÃ­a device
-- antigua (un device no queda en dos familias).
set role authenticated;
set request.jwt.claim.sub = 'f1f1f1f1-f1f1-f1f1-f1f1-f1f1f1f1f1f1';
create temp table t15_fam2 as select * from public.lazarillo_create_family('Claim 015 Bis');
create temp table t15_e3 as select public.lazarillo_add_elder_in_family('Device Tres', (select family_id from t15_fam2), 82) as id;
create temp table t15_code4 as
select public.lazarillo_device_invite((select id from t15_e3)) as code;
set request.jwt.claim.sub = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2';
select public.lazarillo_claim_device((select id from t15_e3),
                                  (select code from t15_code4));
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e2)) is null,
                   'device Ãºnico: al canjear en otra familia libera el elder anterior');
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_e3))
                   = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2',
                   'device Ãºnico: el elder de la familia nueva queda enlazado');
select test_assert(not exists (
    select 1 from public.family_members
    where family_id = (select family_id from t15_fam)
      and user_id = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2'
      and role = 'device'),
    'device Ãºnico: sin membresÃ­a device en la familia anterior');
select test_assert(exists (
    select 1 from public.family_members
    where family_id = (select family_id from t15_fam2)
      and user_id = 'f2f2f2f2-f2f2-f2f2-f2f2-f2f2f2f2f2f2'
      and role = 'device'),
    'device Ãºnico: membresÃ­a device en la familia nueva');

-- ---------------------------------------------------------------------------
-- 3. Acuse/resoluciÃ³n: columnas, RPC y permisos.
-- ---------------------------------------------------------------------------
select test_assert((
    select count(*) from information_schema.columns
    where table_schema = 'public'
      and table_name = 'elder_alert_messages'
      and column_name in ('acknowledged_at', 'acknowledged_by',
                          'resolved_at', 'resolved_by')
) = 4, '015: columnas de acuse/resoluciÃ³n en elder_alert_messages');
select test_assert(exists (
    select 1 from pg_indexes
    where schemaname = 'public'
      and indexname = 'elder_alert_messages_elder_ack'),
    '015: Ã­ndice elder_alert_messages_elder_ack');

create temp table t15_msg1 as
with ins as (
    insert into public.elder_alert_messages
        (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
    values ('carmen', 'A-015-ACK-1', 'AVISO', 'abrir', '[]',
            '[Lazarillo SIMULADO] acuse 1', '2026-12-09T10:00:00Z')
    returning id
)
select id from ins;
create temp table t15_msg2 as
with ins as (
    insert into public.elder_alert_messages
        (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
    values ('carmen', 'A-015-ACK-2', 'AVISO', 'abrir', '[]',
            '[Lazarillo SIMULADO] acuse 2', '2026-12-09T10:01:00Z')
    returning id
)
select id from ins;
grant select on t15_msg1, t15_msg2 to authenticated;

set role authenticated;
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';  -- V1 viewer
select public.lazarillo_ack_alert((select id from t15_msg1));
reset role;
select test_assert((select acknowledged_by from public.elder_alert_messages
                    where id = (select id from t15_msg1))
                   = '22222222-2222-2222-2222-222222222222',
                   'ack: un viewer acusa y queda acknowledged_by');
select test_assert((select resolved_at from public.elder_alert_messages
                    where id = (select id from t15_msg1)) is null,
                   'ack: sin resolver, resolved_at null');

set role authenticated;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';  -- A1 admin
select public.lazarillo_ack_alert((select id from t15_msg1), true);
reset role;
select test_assert((select acknowledged_by from public.elder_alert_messages
                    where id = (select id from t15_msg1))
                   = '22222222-2222-2222-2222-222222222222',
                   'resolve: conserva el acuse previo');
select test_assert((select resolved_by from public.elder_alert_messages
                    where id = (select id from t15_msg1))
                   = '11111111-1111-1111-1111-111111111111'
                   and (select resolved_at from public.elder_alert_messages
                        where id = (select id from t15_msg1)) is not null,
                   'resolve: un admin resuelve y queda resolved_by/at');

-- Device: no acusa (escribe avisos, no los gestiona).
set role authenticated;
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
do $$
begin
  perform public.lazarillo_ack_alert((select id from t15_msg2));
  raise exception 'FAIL: el device acusÃ³ un aviso';
exception when others then
  if sqlerrm like '%no se pudo actualizar el aviso%' then
    raise notice 'ok: el device no acusa avisos';
  else
    raise;
  end if;
end $$;

-- Otra familia: mismo error genÃ©rico.
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
do $$
begin
  perform public.lazarillo_ack_alert((select id from t15_msg2));
  raise exception 'FAIL: otra familia acusÃ³ un aviso ajeno';
exception when others then
  if sqlerrm like '%no se pudo actualizar el aviso%' then
    raise notice 'ok: otra familia no acusa avisos ajenos';
  else
    raise;
  end if;
end $$;

-- Usuario sin familia: mismo error genÃ©rico.
set request.jwt.claim.sub = 'f9f9f9f9-f9f9-f9f9-f9f9-f9f9f9f9f9f9';
do $$
begin
  perform public.lazarillo_ack_alert((select id from t15_msg2));
  raise exception 'FAIL: un usuario sin familia acusÃ³ un aviso';
exception when others then
  if sqlerrm like '%no se pudo actualizar el aviso%' then
    raise notice 'ok: sin familia no se acusa';
  else
    raise;
  end if;
end $$;

-- Mensaje inexistente: mismo error genÃ©rico (sin orÃ¡culo de ids).
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
do $$
begin
  perform public.lazarillo_ack_alert(999999999);
  raise exception 'FAIL: acuse de mensaje inexistente aceptado';
exception when others then
  if sqlerrm like '%no se pudo actualizar el aviso%' then
    raise notice 'ok: mensaje inexistente, error genÃ©rico';
  else
    raise;
  end if;
end $$;
reset role;

-- anon no ejecuta la RPC.
set role anon;
do $$
begin
  perform public.lazarillo_ack_alert(1);
  raise exception 'FAIL: anon ejecutÃ³ lazarillo_ack_alert';
exception when others then
  if sqlerrm like '%permission denied%' then
    raise notice 'ok: anon no ejecuta lazarillo_ack_alert';
  else
    raise;
  end if;
end $$;
reset role;

-- ---------------------------------------------------------------------------
-- 4. GDPR: export_my_data (sin tokens ni invite_code; solo sus familias).
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = 'a1a1a1a1-a1a1-a1a1-a1a1-a1a1a1a1a1a1';
create temp table t15_exp_fam as select * from public.lazarillo_create_family('Export 015');
create temp table t15_exp_elder as
select public.lazarillo_add_elder_in_family('Export Lazarillo', (select family_id from t15_exp_fam), 77) as id;
reset role;

insert into public.family_members (family_id, user_id, role, display_name)
values ((select family_id from t15_exp_fam),
        'a2a2a2a2-a2a2-a2a2-a2a2-a2a2a2a2a2a2', 'viewer', 'E2');
insert into public.elder_contacts (elder_id, name, phone, sort_order, is_speed_dial)
values ((select id from t15_exp_elder), 'Contacto Export', '+34600000015', 0, true);
insert into public.elder_reminders (elder_id, time_hm, title)
values ((select id from t15_exp_elder), '09:15', 'Pastilla Export');
insert into public.elder_geofences (elder_id, name, kind, latitude, longitude)
values ((select id from t15_exp_elder), 'Parroquia Export', 'church', 40.0, -3.0);
insert into public.elder_telemetry (elder_id, battery_percent, latitude, longitude)
values ((select id from t15_exp_elder), 88, 40.1, -3.1);
insert into public.elder_alert_messages
    (elder_id, alerta_id, nivel, accion, destinatarios, texto, occurred_at)
values ((select id from t15_exp_elder), 'A-015-EXPORT', 'INFO', 'abrir', '[]',
        '[Lazarillo SIMULADO] export', '2026-12-09T11:00:00Z');
update public.family_members
set apns_voip_token = 'tokensecreto15',
    apns_push_token = 'tokensecreto15b'
where family_id = (select family_id from t15_exp_fam)
  and user_id = 'a1a1a1a1-a1a1-a1a1-a1a1-a1a1a1a1a1a1';

-- La palabra secreta es un verificador compartido, no un dato exportable:
-- el JSON que las apps preparan para compartir no debe llevarla.
update public.elders
set secret_family_word = 'palabrasecreta15'
where id = (select id from t15_exp_elder);

set role authenticated;
set request.jwt.claim.sub = 'a1a1a1a1-a1a1-a1a1-a1a1-a1a1a1a1a1a1';
create temp table t15_exp as select public.lazarillo_export_my_data() as j;

select test_assert(jsonb_typeof((select j from t15_exp) -> 'families') = 'array'
                   and jsonb_array_length((select j from t15_exp) -> 'families') = 1,
                   'export: una familia');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'elders') = 1,
                   'export: un elder');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'contacts') = 1,
                   'export: contactos');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'reminders') = 1,
                   'export: recordatorios');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'geofences') = 1,
                   'export: geofences');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'telemetry') = 1,
                   'export: telemetrÃ­a');
select test_assert(jsonb_array_length((select j from t15_exp) -> 'alert_messages') >= 1,
                   'export: avisos');
select test_assert(not ((select j from t15_exp) -> 'families' -> 0 ? 'invite_code'),
                   'export: sin invite_code');
select test_assert(((select j from t15_exp)::text not like '%tokensecreto15%'),
                   'export: sin tokens APNs');
select test_assert(not ((select j from t15_exp) -> 'elders' -> 0 ? 'secret_family_word'),
                   'export: sin la clave secret_family_word');
select test_assert(((select j from t15_exp)::text not like '%palabrasecreta15%'),
                   'export: sin la palabra secreta de familia');

-- El viewer ve los datos de su familia; el admin de otra familia no.
set request.jwt.claim.sub = 'a2a2a2a2-a2a2-a2a2-a2a2-a2a2a2a2a2a2';
select test_assert(jsonb_array_length(public.lazarillo_export_my_data() -> 'elders') = 1,
                   'export: el viewer de la familia ve sus elders');
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
select test_assert(public.lazarillo_export_my_data()::text
                   not like '%' || (select family_id::text from t15_exp_fam) || '%',
                   'export: otra familia no aparece');
set request.jwt.claim.sub = 'f9f9f9f9-f9f9-f9f9-f9f9-f9f9f9f9f9f9';
select test_assert(jsonb_array_length(public.lazarillo_export_my_data() -> 'families') = 0
                   and jsonb_array_length(public.lazarillo_export_my_data() -> 'elders') = 0,
                   'export: sin familia devuelve arrays vacÃ­os');
reset role;

-- ---------------------------------------------------------------------------
-- 5. GDPR: delete_my_data.
-- ---------------------------------------------------------------------------
-- 5a. Ãšnico miembro/admin: borra la familia y todos sus datos (sin huÃ©rfanos).
set role authenticated;
set request.jwt.claim.sub = 'b1b1b1b1-b1b1-b1b1-b1b1-b1b1b1b1b1b1';
create temp table t15_del_fam as select * from public.lazarillo_create_family('Delete Solo 015');
create temp table t15_del_elder as
select public.lazarillo_add_elder_in_family('Delete Solo Lazarillo', (select family_id from t15_del_fam), 80) as id;
reset role;
insert into public.elder_contacts (elder_id, name, phone)
values ((select id from t15_del_elder), 'Contacto Delete', '+34600000016');
set role authenticated;
set request.jwt.claim.sub = 'b1b1b1b1-b1b1-b1b1-b1b1-b1b1b1b1b1b1';
select public.lazarillo_delete_my_data();
reset role;
select test_assert(not exists (select 1 from public.families
                               where id = (select family_id from t15_del_fam)),
                   'delete: la familia del Ãºnico miembro se borra');
select test_assert(not exists (select 1 from public.elders
                               where id = (select id from t15_del_elder)),
                   'delete: los elders se borran en cascade');
select test_assert(not exists (select 1 from public.family_members
                               where user_id = 'b1b1b1b1-b1b1-b1b1-b1b1-b1b1b1b1b1b1'),
                   'delete: la membresÃ­a se borra');

-- 5b. Ãšltimo admin con mÃ¡s miembros: error genÃ©rico y NO borra nada.
set role authenticated;
set request.jwt.claim.sub = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2';
create temp table t15_admin_fam as select * from public.lazarillo_create_family('Delete Admin 015');
create temp table t15_admin_elder as
select public.lazarillo_add_elder_in_family('Delete Admin Lazarillo', (select family_id from t15_admin_fam), 81) as id;
set request.jwt.claim.sub = 'b3b3b3b3-b3b3-b3b3-b3b3-b3b3b3b3b3b3';
select public.lazarillo_join_family((select invite_code from t15_admin_fam));
set request.jwt.claim.sub = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2';
do $$
begin
  perform public.lazarillo_delete_my_data();
  raise exception 'FAIL: el Ãºltimo admin con mÃ¡s miembros pudo borrarse';
exception when others then
  if sqlerrm like '%transfiere o borra la familia%' then
    raise notice 'ok: Ãºltimo admin con mÃ¡s miembros, error genÃ©rico';
  else
    raise;
  end if;
end $$;
reset role;
select test_assert(exists (select 1 from public.families
                           where id = (select family_id from t15_admin_fam))
                   and exists (select 1 from public.family_members
                               where family_id = (select family_id from t15_admin_fam)
                                 and user_id = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2'),
                   'delete: el error no borra nada (familia y membresÃ­a intactas)');

-- Con otro admin, el admin puede borrarse; la familia sigue.
update public.family_members
set role = 'admin'
where family_id = (select family_id from t15_admin_fam)
  and user_id = 'b3b3b3b3-b3b3-b3b3-b3b3-b3b3b3b3b3b3';
set role authenticated;
set request.jwt.claim.sub = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2';
select public.lazarillo_delete_my_data();
reset role;
select test_assert(exists (select 1 from public.families
                           where id = (select family_id from t15_admin_fam))
                   and not exists (select 1 from public.family_members
                                   where family_id = (select family_id from t15_admin_fam)
                                     and user_id = 'b2b2b2b2-b2b2-b2b2-b2b2-b2b2b2b2b2b2')
                   and exists (select 1 from public.elders
                               where id = (select id from t15_admin_elder)),
                   'delete: con otro admin, la familia y sus elders siguen');

-- El nuevo Ãºnico admin borra su familia (sin dejar huÃ©rfanos).
set role authenticated;
set request.jwt.claim.sub = 'b3b3b3b3-b3b3-b3b3-b3b3-b3b3b3b3b3b3';
select public.lazarillo_delete_my_data();
reset role;
select test_assert(not exists (select 1 from public.families
                               where id = (select family_id from t15_admin_fam)),
                   'delete: el nuevo Ãºnico admin borra la familia');

-- 5c. Un viewer se va y la familia sigue (con su admin).
set role authenticated;
set request.jwt.claim.sub = 'b4b4b4b4-b4b4-b4b4-b4b4-b4b4b4b4b4b4';
create temp table t15_view_fam as select * from public.lazarillo_create_family('Delete Viewer 015');
set request.jwt.claim.sub = 'b5b5b5b5-b5b5-b5b5-b5b5-b5b5b5b5b5b5';
select public.lazarillo_join_family((select invite_code from t15_view_fam));
select public.lazarillo_delete_my_data();
reset role;
select test_assert(exists (select 1 from public.families
                           where id = (select family_id from t15_view_fam))
                   and exists (select 1 from public.family_members
                               where family_id = (select family_id from t15_view_fam)
                                 and user_id = 'b4b4b4b4-b4b4-b4b4-b4b4-b4b4b4b4b4b4')
                   and not exists (select 1 from public.family_members
                                   where family_id = (select family_id from t15_view_fam)
                                     and user_id = 'b5b5b5b5-b5b5-b5b5-b5b5-b5b5b5b5b5b5'),
                   'delete: el viewer sale y la familia sigue');
-- Limpieza: el admin se queda solo y borra su familia.
set role authenticated;
set request.jwt.claim.sub = 'b4b4b4b4-b4b4-b4b4-b4b4-b4b4b4b4b4b4';
select public.lazarillo_delete_my_data();
reset role;

-- 5d. Un device se va: desenlaza el elder y la familia sigue.
set role authenticated;
set request.jwt.claim.sub = 'b6b6b6b6-b6b6-b6b6-b6b6-b6b6b6b6b6b6';
create temp table t15_dev_fam as select * from public.lazarillo_create_family('Delete Device 015');
create temp table t15_dev_elder as
select public.lazarillo_add_elder_in_family('Delete Device Lazarillo', (select family_id from t15_dev_fam), 82) as id;
create temp table t15_dev_code as
select public.lazarillo_device_invite((select id from t15_dev_elder)) as code;
set request.jwt.claim.sub = 'b7b7b7b7-b7b7-b7b7-b7b7-b7b7b7b7b7b7';
select public.lazarillo_claim_device((select id from t15_dev_elder),
                                  (select code from t15_dev_code));
select public.lazarillo_delete_my_data();
reset role;
select test_assert((select device_user_id from public.elders
                    where id = (select id from t15_dev_elder)) is null,
                   'delete: el device desenlaza su elder');
select test_assert(not exists (select 1 from public.family_members
                               where user_id = 'b7b7b7b7-b7b7-b7b7-b7b7-b7b7b7b7b7b7'),
                   'delete: la membresÃ­a device se borra');
select test_assert(exists (select 1 from public.families
                           where id = (select family_id from t15_dev_fam))
                   and exists (select 1 from public.elders
                               where id = (select id from t15_dev_elder)),
                   'delete: la familia y el elder del device siguen');
-- Limpieza: el admin borra su familia.
set role authenticated;
set request.jwt.claim.sub = 'b6b6b6b6-b6b6-b6b6-b6b6-b6b6b6b6b6b6';
select public.lazarillo_delete_my_data();
reset role;

-- 5e. Usuario sin familia: no-op sin error.
set role authenticated;
set request.jwt.claim.sub = 'f9f9f9f9-f9f9-f9f9-f9f9-f9f9f9f9f9f9';
select public.lazarillo_delete_my_data();
select test_assert(true, 'delete: sin familia es no-op');
reset role;

-- delete_my_data no aÃ±ade familias huÃ©rfanas (sin ningÃºn miembro) nuevas.
select test_assert(not exists (
    select 1 from public.families f
    where not exists (select 1 from public.family_members m
                      where m.family_id = f.id)
      and f.id not in (select id from t15_orphans_before)),
    'delete: no deja familias huÃ©rfanas nuevas');

-- ---------------------------------------------------------------------------
-- 6. Rate limit: tablas privadas y lÃ­mite por tabla (la Edge Function se
--    prueba aparte; aquÃ­ la tabla que usa service_role).
-- ---------------------------------------------------------------------------
select test_assert((select relrowsecurity from pg_class
                    where oid = 'public.family_join_attempts'::regclass),
                   'rate: family_join_attempts tiene RLS');
select test_assert((select relrowsecurity from pg_class
                    where oid = 'public.device_claim_attempts'::regclass),
                   'rate: device_claim_attempts tiene RLS');
select test_assert(not has_table_privilege('authenticated',
                                           'public.family_join_attempts', 'SELECT')
                   and not has_table_privilege('anon',
                                               'public.family_join_attempts', 'SELECT'),
                   'rate: join_attempts sin grants para anon/authenticated');
select test_assert(not has_table_privilege('authenticated',
                                           'public.device_claim_attempts', 'SELECT')
                   and not has_table_privilege('anon',
                                               'public.device_claim_attempts', 'SELECT'),
                   'rate: claim_attempts sin grants para anon/authenticated');

-- 10 intentos de claim en la Ãºltima hora: la RPC rechaza con error genÃ©rico.
reset role;
insert into public.device_claim_attempts (user_id)
select 'b8b8b8b8-b8b8-b8b8-b8b8-b8b8b8b8b8b8'::uuid
from generate_series(1, 10);
set role authenticated;
set request.jwt.claim.sub = 'b8b8b8b8-b8b8-b8b8-b8b8-b8b8b8b8b8b8';
do $$
begin
  perform public.lazarillo_claim_device('carmen', 'zzzzzzzzzzzz');
  raise exception 'FAIL: claim 11 con 10 intentos en la Ãºltima hora';
exception when others then
  if position('no se pudo completar la operaci' in sqlerrm) > 0 then
    raise notice 'ok: rate limit del claim (10/h)';
  else
    raise;
  end if;
end $$;
reset role;
delete from public.device_claim_attempts
where user_id = 'b8b8b8b8-b8b8-b8b8-b8b8-b8b8b8b8b8b8';

-- ---------------------------------------------------------------------------
-- 7. FK de device_user_id a auth.users solo si auth.users existe.
-- ---------------------------------------------------------------------------
select test_assert(
    (to_regclass('auth.users') is not null) =
    (exists (select 1 from pg_constraint
             where conname = 'elders_device_user_id_fkey'
               and conrelid = 'public.elders'::regclass)),
    'FK de device_user_id a auth.users solo si auth.users existe');

-- ---------------------------------------------------------------------------
-- 8. family_state no mezcla ack/GDPR (documentado: RPC separadas).
-- ---------------------------------------------------------------------------
set role authenticated;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
select test_assert(not (public.lazarillo_family_state() ? 'gdpr')
                   and not (public.lazarillo_family_state() ? 'acknowledged_at'),
                   'family_state no incorpora ack/GDPR');
reset role;

drop function test_assert(boolean, text);
select 'TEST 015 SECURITY ACK GDPR: TODO EN VERDE' as resultado;
