\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code)
values ('02400000-0000-0000-0000-000000000001', 'Prueba columnas', 'codigo024secreto');
insert into public.family_members (family_id, user_id, role, display_name, apns_push_token) values
 ('02400000-0000-0000-0000-000000000001', '02400000-0000-0000-0000-000000000011', 'admin', 'Admin', 'token-admin'),
 ('02400000-0000-0000-0000-000000000001', '02400000-0000-0000-0000-000000000012', 'viewer', 'Viewer', 'token-viewer');
insert into public.elders (id, name, family_id)
values ('columnas-024-a', 'Mayor A', '02400000-0000-0000-0000-000000000001');

-- Viewer: ni invite_code ni tokens APNs por GET directo; el nombre si.
set local role authenticated;
set local request.jwt.claim.sub = '02400000-0000-0000-0000-000000000012';
do $$
begin
    begin
        perform invite_code from public.families;
        raise exception 'viewer leyo invite_code directo';
    exception when insufficient_privilege then null;
    end;
    begin
        perform apns_push_token from public.family_members;
        raise exception 'viewer leyo apns_push_token directo';
    exception when insufficient_privilege then null;
    end;
    if not exists (select 1 from public.families
                   where id = '02400000-0000-0000-0000-000000000001') then
        raise exception 'viewer no puede leer el nombre de su familia';
    end if;
    if public.lazarillo_family_state() ->> 'invite_code' is not null then
        raise exception 'family_state dio invite_code a un viewer';
    end if;
end $$;

-- Viewer registra su propio token por RPC; el del admin no se toca.
select public.lazarillo_set_my_push_tokens('token-viewer-nuevo', null);

-- Admin: family_state si da el codigo; directo sigue cerrado tambien para el.
set local request.jwt.claim.sub = '02400000-0000-0000-0000-000000000011';
do $$
begin
    if public.lazarillo_family_state() ->> 'invite_code' <> 'codigo024secreto' then
        raise exception 'family_state no dio invite_code al admin';
    end if;
    begin
        perform invite_code from public.families;
        raise exception 'admin leyo invite_code directo';
    exception when insufficient_privilege then null;
    end;
    begin
        update public.families set invite_code = 'debil'
        where id = '02400000-0000-0000-0000-000000000001';
        raise exception 'admin reescribio invite_code directo';
    exception when insufficient_privilege then null;
    end;
    begin
        update public.elders
        set device_user_id = '02400000-0000-0000-0000-000000000012'
        where id = 'columnas-024-a';
        raise exception 'admin escribio device_user_id directo';
    exception when insufficient_privilege then null;
    end;
end $$;

-- Admin si renombra familia y mayor (columnas permitidas).
update public.families set name = 'Prueba columnas 2'
where id = '02400000-0000-0000-0000-000000000001';
update public.elders set name = 'Mayor A2' where id = 'columnas-024-a';

reset role;
do $$
begin
    if (select apns_push_token from public.family_members
        where user_id = '02400000-0000-0000-0000-000000000012') <> 'token-viewer-nuevo' then
        raise exception 'set_my_push_tokens no guardo el token propio';
    end if;
    if (select apns_push_token from public.family_members
        where user_id = '02400000-0000-0000-0000-000000000011') <> 'token-admin' then
        raise exception 'set_my_push_tokens toco el token de otro';
    end if;
end $$;

rollback;
