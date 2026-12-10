\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code)
values ('02000000-0000-0000-0000-000000000001', 'Prueba de despertador', 'alarma20');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('02000000-0000-0000-0000-000000000001', '02000000-0000-0000-0000-000000000011', 'admin', 'Administrador'),
 ('02000000-0000-0000-0000-000000000001', '02000000-0000-0000-0000-000000000013', 'device', 'Móvil asignado');
insert into public.elders (id, name, family_id, device_user_id) values
 ('alarm-020-a', 'Mayor A', '02000000-0000-0000-0000-000000000001', '02000000-0000-0000-0000-000000000013'),
 ('alarm-020-b', 'Mayor B', '02000000-0000-0000-0000-000000000001', null);

set local role authenticated;
set local request.jwt.claim.sub = '02000000-0000-0000-0000-000000000013';
-- Misma semántica que POST ?on_conflict=id de FamilySyncClient, también al reintentar.
insert into public.elder_reminders (id, elder_id, time_hm, title, kind, created_by)
values ('02000000-0000-0000-0000-000000000021','alarm-020-a','08:00','Despertar','alarm','elder')
on conflict (id) do update set time_hm = excluded.time_hm;
insert into public.elder_reminders (id, elder_id, time_hm, title, kind, created_by)
values ('02000000-0000-0000-0000-000000000021','alarm-020-a','08:15','Despertar','alarm','elder')
on conflict (id) do update set time_hm = excluded.time_hm;

do $$
begin
    if not exists (select 1 from public.elder_reminders where elder_id='alarm-020-a'
                   and time_hm='08:15' and kind='alarm' and created_by='elder') then
        raise exception 'No se guardó el despertador del móvil asignado';
    end if;
    begin
        insert into public.elder_reminders (elder_id,time_hm,title,kind,created_by)
        values ('alarm-020-b','08:00','Despertar','alarm','elder');
        raise exception 'El móvil creó una alarma de otro mayor';
    exception when insufficient_privilege then null;
    end;
    begin
        insert into public.elder_reminders (elder_id,time_hm,title,kind,created_by)
        values ('alarm-020-a','08:00','Medicina','medication','elder');
        raise exception 'El móvil creó una medicina';
    exception when insufficient_privilege then null;
    end;
    begin
        insert into public.elder_reminders (elder_id,time_hm,title,kind,created_by)
        values ('alarm-020-a','08:00','Despertar','alarm','family');
        raise exception 'El móvil creó una alarma en nombre de la familia';
    exception when insufficient_privilege then null;
    end;
    begin
        insert into public.elder_reminders (elder_id,time_hm,title,kind,created_by,is_fasting_alert)
        values ('alarm-020-a','08:00','Ayuno','alarm','elder',true);
        raise exception 'El móvil creó un aviso de ayuno disfrazado de alarma';
    exception when insufficient_privilege then null;
    end;
end $$;

set local request.jwt.claim.sub = '02000000-0000-0000-0000-000000000011';
insert into public.elder_reminders (elder_id,time_hm,title)
values ('alarm-020-a','09:00','Medicina de la familia');

reset role;
set local role anon;
set local request.jwt.claim.sub = '';
do $$ begin
    insert into public.elder_reminders (elder_id,time_hm,title,kind,created_by)
    values ('alarm-020-a','08:00','Despertar','alarm','elder');
    raise exception 'anon insertó una alarma';
exception when insufficient_privilege then null;
end $$;
rollback;
