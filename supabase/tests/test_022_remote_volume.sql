\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code)
values ('02200000-0000-0000-0000-000000000001', 'Prueba volumen', 'vol022a'),
       ('02200000-0000-0000-0000-000000000002', 'Otra familia', 'vol022b');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000011', 'admin', 'Admin'),
 ('02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000013', 'device', 'Móvil'),
 ('02200000-0000-0000-0000-000000000002', '02200000-0000-0000-0000-000000000021', 'admin', 'Admin ajeno');
insert into public.elders (id, name, family_id, device_user_id) values
 ('volumen-022-a', 'Mayor A', '02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000013');

-- Admin de la familia fija los mínimos.
set local role authenticated;
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000011';
insert into public.elder_volume_settings (elder_id, ring_min_pct, call_min_pct, media_min_pct)
values ('volumen-022-a', 50, 40, 30);

-- Suelo de emergencia: timbre al 40 % lo rechaza el CHECK.
do $$
begin
    begin
        update public.elder_volume_settings set ring_min_pct = 40 where elder_id = 'volumen-022-a';
        raise exception 'El CHECK aceptó timbre bajo el suelo de emergencia';
    exception when check_violation then
        null;
    end;
end $$;

-- El device lee su fila y marca aplicación, pero no crea filas.
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000013';
do $$
begin
    if not exists (select 1 from public.elder_volume_settings where elder_id = 'volumen-022-a') then
        raise exception 'El device no lee su volumen mínimo';
    end if;
end $$;
update public.elder_volume_settings set applied_at = now() where elder_id = 'volumen-022-a';
do $$
begin
    begin
        insert into public.elder_volume_settings (elder_id) values ('volumen-022-a');
        raise exception 'El device pudo insertar volumen mínimo';
    exception when insufficient_privilege or unique_violation then
        null;
    end;
end $$;

-- Otra familia no ve la fila (RLS multifamilia, no clave anon compartida).
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000021';
do $$
begin
    if exists (select 1 from public.elder_volume_settings where elder_id = 'volumen-022-a') then
        raise exception 'Otra familia leyó el volumen mínimo';
    end if;
end $$;

rollback;
