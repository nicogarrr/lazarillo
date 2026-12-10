-- Compatible con run_local_tests.sh; el fixture no deja datos.
\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code) values
 ('01900000-0000-0000-0000-000000000001', 'Historial Uno', 'hist019a'),
 ('01900000-0000-0000-0000-000000000002', 'Historial Dos', 'hist019b');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('01900000-0000-0000-0000-000000000001', '01900000-0000-0000-0000-000000000012', 'viewer', 'Viewer'),
 ('01900000-0000-0000-0000-000000000001', '01900000-0000-0000-0000-000000000013', 'device', 'Device'),
 ('01900000-0000-0000-0000-000000000002', '01900000-0000-0000-0000-000000000014', 'admin', 'Admin');
insert into public.elders (id, name, family_id, device_user_id) values
 ('notice-019-a', 'Mayor A', '01900000-0000-0000-0000-000000000001', '01900000-0000-0000-0000-000000000013'),
 ('notice-019-b', 'Mayor B', '01900000-0000-0000-0000-000000000001', null),
 ('notice-019-c', 'Mayor C', '01900000-0000-0000-0000-000000000002', null);

set local role authenticated;
set local request.jwt.claim.sub = '01900000-0000-0000-0000-000000000013';
insert into public.elder_expired_notices (elder_id,id,kind,sender,known,phone,body,happened_at,expired_at,seen_at)
values ('notice-019-a','sms_a','sms','Identidad falsa',false,'600000000','Código privado',now(),now(),now())
on conflict (elder_id,id) do update set seen_at=excluded.seen_at;
insert into public.elder_expired_notices (elder_id,id,kind,happened_at,expired_at)
values ('notice-019-a','stale','call',now()-interval '8 days',now()-interval '8 days');
do $$ begin
    if exists (select 1 from public.elder_expired_notices where id='stale') then
        raise exception 'Se conservó un aviso de más de 7 días';
    end if;
    insert into public.elder_expired_notices (elder_id,id,kind,happened_at,expired_at)
    values ('notice-019-b','sms_b','sms',now(),now());
    raise exception 'Un móvil pudo escribir para otro mayor de su familia';
exception when insufficient_privilege then null;
end $$;

set local request.jwt.claim.sub = '01900000-0000-0000-0000-000000000012';
do $$ begin
    if not exists (select 1 from public.elder_expired_notices where id='sms_a'
                   and body='' and phone='' and sender='número desconocido' and seen_at is not null) then
        raise exception 'La familia no ve la fila saneada y vista';
    end if;
    insert into public.elder_expired_notices (elder_id,id,kind,happened_at,expired_at)
    values ('notice-019-a','viewer-write','sms',now(),now());
    raise exception 'Un familiar con permiso de lectura pudo escribir';
exception when insufficient_privilege then null;
end $$;

set local request.jwt.claim.sub = '01900000-0000-0000-0000-000000000014';
do $$ begin
    if exists (select 1 from public.elder_expired_notices) then
        raise exception 'Otra familia pudo leer el historial';
    end if;
end $$;

reset role;
set local role anon;
do $$ begin
    perform 1 from public.elder_expired_notices;
    raise exception 'anon pudo consultar el historial';
exception when insufficient_privilege then null;
end $$;
rollback;
