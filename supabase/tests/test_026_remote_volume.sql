\set ON_ERROR_STOP on
begin;

-- 026: volumen mínimo remoto (renumerado desde test_022_remote_volume). Admin escribe settings, device lee y avisa,
-- viewer solo lee, otra familia no ve nada, anon nada, suelo de emergencia
-- en CHECK (rechazo entero, sin recorte).
insert into public.families (id, name, invite_code) values
 ('02200000-0000-0000-0000-000000000001', 'Prueba volumen', 'vol022a'),
 ('02200000-0000-0000-0000-000000000002', 'Otra familia', 'vol022b');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000011', 'admin', 'Admin'),
 ('02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000012', 'viewer', 'Viewer'),
 ('02200000-0000-0000-0000-000000000001', '02200000-0000-0000-0000-000000000013', 'device', 'Móvil'),
 ('02200000-0000-0000-0000-000000000002', '02200000-0000-0000-0000-000000000021', 'admin', 'Admin ajeno');
insert into public.elders (id, name, family_id, device_user_id) values
 ('volumen-022-a', 'Mayor A', '02200000-0000-0000-0000-000000000001',
  '02200000-0000-0000-0000-000000000013');

-- Admin fija mínimos válidos (upsert como la tarjeta familia).
set local role authenticated;
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000011';
insert into public.elder_volume_settings (elder_id, ring_pct, call_pct, media_pct, updated_by)
values ('volumen-022-a', 70, 60, 50, '02200000-0000-0000-0000-000000000011')
on conflict (elder_id) do update set
    ring_pct = excluded.ring_pct, call_pct = excluded.call_pct,
    media_pct = excluded.media_pct, updated_by = excluded.updated_by;

-- Bajo el suelo de emergencia: rechazo entero por CHECK, nada cambia.
do $$
begin
    begin
        update public.elder_volume_settings set ring_pct = 30 where elder_id = 'volumen-022-a';
        raise exception 'El CHECK aceptó timbre 30 (suelo 50)';
    exception when check_violation then null;
    end;
    begin
        update public.elder_volume_settings set call_pct = 55 where elder_id = 'volumen-022-a';
        raise exception 'El CHECK aceptó llamadas 55 (paso 10)';
    exception when check_violation then null;
    end;
    if not exists (select 1 from public.elder_volume_settings
                   where elder_id = 'volumen-022-a' and ring_pct = 70 and call_pct = 60) then
        raise exception 'Un rechazo bajo suelo cambió los mínimos guardados';
    end if;
end $$;

-- Viewer lee pero no escribe.
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000012';
do $$
begin
    if not exists (select 1 from public.elder_volume_settings where elder_id = 'volumen-022-a') then
        raise exception 'El viewer dejó de leer los mínimos';
    end if;
    begin
        update public.elder_volume_settings set ring_pct = 50 where elder_id = 'volumen-022-a';
        if exists (select 1 from public.elder_volume_settings
                   where elder_id = 'volumen-022-a' and ring_pct = 50) then
            raise exception 'El viewer pudo bajar el mínimo';
        end if;
    exception when insufficient_privilege then null;
    end;
end $$;

-- Device: lee sus mínimos, NO puede escribirlos, sí avisa (forced) y sube
-- el contador del mismo día sin duplicar fila.
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000013';
do $$
begin
    if not exists (select 1 from public.elder_volume_settings
                   where elder_id = 'volumen-022-a' and ring_pct = 70) then
        raise exception 'El device no lee sus mínimos';
    end if;
    begin
        insert into public.elder_volume_settings (elder_id, ring_pct, call_pct, media_pct)
        values ('volumen-022-a', 50, 40, 30);
        raise exception 'El device pudo escribir sus mínimos';
    exception when insufficient_privilege then null;
    end;
end $$;
insert into public.elder_volume_notices (elder_id, kind, grp, day, count, detail)
values ('volumen-022-a', 'forced', 'ring', current_date, 1, '10:15')
on conflict (elder_id, kind, grp, day) do update set
    count = excluded.count, detail = excluded.detail, updated_at = now();
insert into public.elder_volume_notices (elder_id, kind, grp, day, count, detail)
values ('volumen-022-a', 'forced', 'ring', current_date, 2, '11:40')
on conflict (elder_id, kind, grp, day) do update set
    count = excluded.count, detail = excluded.detail, updated_at = now();
do $$
begin
    if (select count(*) from public.elder_volume_notices
        where elder_id = 'volumen-022-a' and kind = 'forced') <> 1 then
        raise exception 'Forzado repetido el mismo día duplicó el aviso';
    end if;
    -- El device no puede reescribir la identidad del aviso ni bajar el contador.
    begin
        update public.elder_volume_notices set grp = 'call'
        where elder_id = 'volumen-022-a';
        raise exception 'El device cambió el grupo de su aviso';
    exception when insufficient_privilege then null;
    end;
    begin
        update public.elder_volume_notices set count = 1
        where elder_id = 'volumen-022-a';
        raise exception 'El device bajó el contador de forzados';
    exception when insufficient_privilege then null;
    end;
end $$;

-- Admin lee el aviso; no puede fabricar avisos del móvil.
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000011';
do $$
begin
    if not exists (select 1 from public.elder_volume_notices
                   where elder_id = 'volumen-022-a' and kind = 'forced' and count = 2) then
        raise exception 'La familia no lee el aviso de forzado';
    end if;
    begin
        insert into public.elder_volume_notices (elder_id, kind, grp, day)
        values ('volumen-022-a', 'forced', 'media', current_date);
        raise exception 'El admin pudo fabricar un aviso del móvil';
    exception when insufficient_privilege then null;
    end;
end $$;

-- Otra familia: ni lee ni escribe.
set local request.jwt.claim.sub = '02200000-0000-0000-0000-000000000021';
do $$
begin
    if exists (select 1 from public.elder_volume_settings where elder_id = 'volumen-022-a')
       or exists (select 1 from public.elder_volume_notices where elder_id = 'volumen-022-a') then
        raise exception 'Otra familia ve el volumen de este mayor';
    end if;
end $$;

-- anon: sin grants.
set local role anon;
do $$
begin
    begin
        perform 1 from public.elder_volume_settings limit 1;
        raise exception 'anon puede leer elder_volume_settings';
    exception when insufficient_privilege then null;
    end;
end $$;

rollback;
