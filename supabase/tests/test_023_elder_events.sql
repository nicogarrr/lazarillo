\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code)
values ('02300000-0000-0000-0000-000000000001', 'Prueba agenda', 'agen23a'),
       ('02300000-0000-0000-0000-000000000002', 'Otra familia', 'agen23b');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('02300000-0000-0000-0000-000000000001', '02300000-0000-0000-0000-000000000011', 'admin', 'Admin'),
 ('02300000-0000-0000-0000-000000000001', '02300000-0000-0000-0000-000000000013', 'device', 'Móvil'),
 ('02300000-0000-0000-0000-000000000002', '02300000-0000-0000-0000-000000000021', 'admin', 'Admin ajeno');
insert into public.elders (id, name, family_id, device_user_id) values
 ('agenda-023-a', 'Mayor A', '02300000-0000-0000-0000-000000000001', '02300000-0000-0000-0000-000000000013');

set local role authenticated;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
insert into public.elder_events (elder_id, kind, title, place, event_date, time_hm)
values ('agenda-023-a', 'cita', 'Médico de cabecera', 'Centro de salud', current_date + 1, '10:30');

-- Enlaces y teléfonos fuera de la agenda (antiestafa), como en AgendaRules.
do $$
begin
    begin
        insert into public.elder_events (elder_id, title, event_date)
        values ('agenda-023-a', 'Entra en www.banco-falso.com', current_date + 1);
        raise exception 'El CHECK aceptó un enlace en la agenda';
    exception when check_violation then
        null;
    end;
    begin
        insert into public.elder_events (elder_id, title, event_date)
        values ('agenda-023-a', 'Llama al 612 345 678', current_date + 1);
        raise exception 'El CHECK aceptó un teléfono en la agenda';
    exception when check_violation then
        null;
    end;
end $$;

-- El device lee su agenda y confirma (ack), pero no crea citas.
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000013';
update public.elder_events set acked_at = now() where elder_id = 'agenda-023-a';
do $$
begin
    if not exists (select 1 from public.elder_events
                   where elder_id = 'agenda-023-a' and acked_at is not null) then
        raise exception 'El device no pudo confirmar su cita';
    end if;
    begin
        insert into public.elder_events (elder_id, title, event_date)
        values ('agenda-023-a', 'Cita inventada', current_date + 2);
        raise exception 'El device pudo crear una cita';
    exception when insufficient_privilege then
        null;
    end;
end $$;

-- Otra familia no lee la agenda (datos de salud tras RLS, no clave anon).
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000021';
do $$
begin
    if exists (select 1 from public.elder_events where elder_id = 'agenda-023-a') then
        raise exception 'Otra familia leyó la agenda';
    end if;
end $$;

rollback;
