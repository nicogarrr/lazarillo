\set ON_ERROR_STOP on
begin;

insert into public.families (id, name, invite_code)
values ('02100000-0000-0000-0000-000000000001', 'Prueba modo exterior', 'exter21');
insert into public.family_members (family_id, user_id, role, display_name) values
 ('02100000-0000-0000-0000-000000000001', '02100000-0000-0000-0000-000000000011', 'admin', 'Administrador'),
 ('02100000-0000-0000-0000-000000000001', '02100000-0000-0000-0000-000000000013', 'device', 'Móvil asignado');
insert into public.elders (id, name, family_id, device_user_id) values
 ('exterior-021-a', 'Mayor A', '02100000-0000-0000-0000-000000000001', '02100000-0000-0000-0000-000000000013');

set local role authenticated;
set local request.jwt.claim.sub = '02100000-0000-0000-0000-000000000013';

-- El móvil asignado declara modo exterior con la misma semántica de upsert
-- que FamilySyncClient (POST ?on_conflict=elder_id).
insert into public.elder_telemetry (elder_id, position_mode, latitude, longitude)
values ('exterior-021-a', 'exterior_gps', 40.4168, -3.7038)
on conflict (elder_id) do update set
    position_mode = excluded.position_mode,
    latitude = excluded.latitude,
    longitude = excluded.longitude;

do $$
begin
    if not exists (select 1 from public.elder_telemetry
                   where elder_id='exterior-021-a' and position_mode='exterior_gps') then
        raise exception 'El móvil no pudo declarar el modo exterior';
    end if;
end $$;

-- Vuelta a casa: el mismo upsert vuelve a 'casa_uwb'.
update public.elder_telemetry set position_mode = 'casa_uwb'
where elder_id = 'exterior-021-a';

-- Exterior declarado sin posición fresca: 'sin_posicion' también es válido.
update public.elder_telemetry set position_mode = 'sin_posicion'
where elder_id = 'exterior-021-a';

-- NULL permitido: apps anteriores a la 021 no envían la columna.
update public.elder_telemetry set position_mode = null
where elder_id = 'exterior-021-a';

-- Valor fuera de catálogo: el CHECK lo rechaza.
do $$
begin
    begin
        insert into public.elder_telemetry (elder_id, position_mode)
        values ('exterior-021-a', 'satelite_tag');
        raise exception 'El CHECK de position_mode aceptó un valor fuera de catálogo';
    exception when check_violation then
        null;
    end;
end $$;

-- La familia (admin) lee position_mode junto a la posición del móvil.
set local request.jwt.claim.sub = '02100000-0000-0000-0000-000000000011';
do $$
begin
    if not exists (select 1 from public.elder_telemetry
                   where elder_id='exterior-021-a' and latitude is not null) then
        raise exception 'La familia dejó de leer la telemetría del mayor';
    end if;
end $$;

rollback;
