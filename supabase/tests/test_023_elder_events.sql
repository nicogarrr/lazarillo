-- ============================================================================
-- 023 — Agenda del mayor: reglas y RLS (adaptado del elder_events_check.sql
-- de AbueloOS v0.3.0, MIT, a los roles de Lazarillo: admin/viewer/device).
--
-- Corre dentro de run_local_tests.sh tras aplicar 001-023, en una
-- transacción que se deshace al final. Dos familias propias: A (admin,
-- viewer y el móvil de su mayor) y B (otra familia, con su admin y su
-- móvil). Cada bloque DO levanta 'Tn ...' si el resultado no es el esperado.
-- ============================================================================

\set ON_ERROR_STOP on
begin;

-- Familias, miembros y mayores propios (como dueño; el RLS se prueba luego).
insert into public.families (id, name, invite_code) values
    ('02300000-0000-0000-0000-00000000000a', 'Agenda A', 'agenda023a'),
    ('02300000-0000-0000-0000-00000000000b', 'Agenda B', 'agenda023b');
insert into public.family_members (family_id, user_id, role, display_name) values
    ('02300000-0000-0000-0000-00000000000a', '02300000-0000-0000-0000-000000000011', 'admin',  'Admin A'),
    ('02300000-0000-0000-0000-00000000000a', '02300000-0000-0000-0000-000000000012', 'viewer', 'Viewer A'),
    ('02300000-0000-0000-0000-00000000000a', '02300000-0000-0000-0000-000000000013', 'device', 'Móvil A'),
    ('02300000-0000-0000-0000-00000000000b', '02300000-0000-0000-0000-000000000021', 'admin',  'Admin B'),
    ('02300000-0000-0000-0000-00000000000b', '02300000-0000-0000-0000-000000000023', 'device', 'Móvil B');
insert into public.elders (id, name, family_id, device_user_id) values
    ('agenda-023-a', 'Mayor A', '02300000-0000-0000-0000-00000000000a', '02300000-0000-0000-0000-000000000013'),
    ('agenda-023-b', 'Mayor B', '02300000-0000-0000-0000-00000000000b', '02300000-0000-0000-0000-000000000023');

-- Filas viejas que solo el dueño puede envejecer (las guardas las conservan):
-- una tombstone y una pasada del mayor A (la poda debe llevárselas al crear
-- otra cita suya) y una tombstone vieja del mayor B (la poda de A no la toca).
set local session_replication_role = replica;
insert into public.elder_events (id, elder_id, title, event_date, active, updated_at, schedule_changed_at, version_at) values
    (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-0000000000d1'), 'agenda-023-a', 'Borrada hace mucho', current_date + 5, false,
     now() - interval '40 days', now() - interval '40 days', 1),
    (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-0000000000d2'), 'agenda-023-a', 'Pasada hace mucho', current_date - 61, true,
     now() - interval '61 days', now() - interval '61 days', 1),
    (public.agenda_event_id('agenda-023-b', 'eeeeeeee-0000-4000-8000-0000000000d3'), 'agenda-023-b', 'Borrada de B', current_date + 5, false,
     now() - interval '40 days', now() - interval '40 days', 1);
set local session_replication_role = origin;

-- T0: la clave anon no lee ni escribe nada de la agenda.
set local role anon;
do $$
begin
    begin
        perform count(*) from public.elder_events;
        raise exception 'T0: anon puede leer elder_events';
    exception when insufficient_privilege then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'Anon', current_date, 1);
        raise exception 'T0: anon puede crear citas';
    exception when insufficient_privilege then null;
    end;
    begin
        perform count(*) from public.elder_event_acks;
        raise exception 'T0: anon puede leer elder_event_acks';
    exception when insufficient_privilege then null;
    end;
    begin
        perform count(*) from public.elder_event_refusals;
        raise exception 'T0: anon puede leer elder_event_refusals';
    exception when insufficient_privilege then null;
    end;
end $$;
reset role;

-- Como admin A a partir de aquí, salvo que un bloque cambie de usuario.
set local role authenticated;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';

-- T1: el admin crea una cita con hora; la poda acotada se lleva las viejas
-- de SU mayor y no toca la tombstone vieja del mayor B.
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    insert into public.elder_events (id, elder_id, title, place, event_date, event_time, repeat, lead_minutes, version_at)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000001'), 'agenda-023-a',
            'Médico de cabecera', 'Centro de salud', current_date, '10:00', 'none', 60, v_now);
    if not exists (select 1 from public.elder_events
                   where id = public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000001') and active) then
        raise exception 'T1: la cita no se guardó';
    end if;
end $$;
reset role;
do $$
begin
    if exists (select 1 from public.elder_events
               where id in (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-0000000000d1'),
                            public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-0000000000d2'))) then
        raise exception 'T1: la poda no se llevó las filas viejas del mayor A';
    end if;
    if not exists (select 1 from public.elder_events
                   where id = public.agenda_event_id('agenda-023-b', 'eeeeeeee-0000-4000-8000-0000000000d3')) then
        raise exception 'T1: la poda de A borró una fila de la familia B';
    end if;
end $$;
set local role authenticated;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';

-- T2: regla de texto: enlaces, teléfonos (también partidos entre título y
-- lugar), invisibles, título vacío o de 41 caracteres.
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
    v_title text;
begin
    foreach v_title in array array['Mira www.timo.com', 'Banco 900 123 456', 'Llama 612345678',
                                   'bbva. es', 'caixabank .es', E'Médico\u202E', '', repeat('x', 41)] loop
        begin
            insert into public.elder_events (id, elder_id, title, event_date, version_at)
            values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', v_title, current_date, v_now);
            raise exception 'T2: texto aceptado: %', v_title;
        exception when check_violation then null;
        end;
    end loop;
    begin
        insert into public.elder_events (id, elder_id, title, place, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a',
                'Llama 612 34', '56 78', current_date, v_now);
        raise exception 'T2: teléfono partido entre título y lugar aceptado';
    exception when check_violation then null;
    end;
    -- Y lo que sí pasa: fechas, horas y tratamientos con punto.
    insert into public.elder_events (id, elder_id, title, place, event_date, version_at)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002'), 'agenda-023-a',
            'Dra. Martín 17/12', 'Calle Mayor 12, 28001', current_date + 1, v_now);
end $$;

-- T3: catálogos y forma: lead, segundos, repeat, nacer borrada, id sin atar,
-- version_at 0 o más de un día por delante.
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    begin
        insert into public.elder_events (id, elder_id, title, event_date, lead_minutes, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, 45, v_now);
        raise exception 'T3: lead 45 aceptado';
    exception when check_violation then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, event_time, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, '10:00:30', v_now);
        raise exception 'T3: hora con segundos aceptada';
    exception when check_violation then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, repeat, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, 'daily', v_now);
        raise exception 'T3: repeat daily aceptado';
    exception when check_violation then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, active, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, false, v_now);
        raise exception 'T3: cita nueva borrada aceptada';
    exception when sqlstate '22023' then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values ('eeeeeeee-0000-4000-8000-000000000099', 'agenda-023-a', 'X', current_date, v_now);
        raise exception 'T3: id sin atar al mayor aceptado';
    exception when check_violation then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, 0);
        raise exception 'T3: version_at 0 aceptado';
    exception when check_violation then null;
    end;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'X', current_date, v_now + 90000000);
        raise exception 'T3: version_at más de un día por delante aceptado';
    exception when sqlstate '22023' then null;
    end;
end $$;

-- T4: roles. Viewer lee pero no escribe; el device lee lo suyo pero no
-- escribe citas; el admin de B no ve ni escribe en A.
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000012';
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    if not exists (select 1 from public.elder_events where elder_id = 'agenda-023-a') then
        raise exception 'T4: el viewer no lee la agenda de su familia';
    end if;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'Viewer', current_date, v_now);
        raise exception 'T4: el viewer creó una cita';
    exception when insufficient_privilege then null;
    end;
    update public.elder_events set title = 'Viewer' where elder_id = 'agenda-023-a';
    if exists (select 1 from public.elder_events where title = 'Viewer') then
        raise exception 'T4: el viewer cambió una cita';
    end if;
end $$;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000013';
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    if not exists (select 1 from public.elder_events where elder_id = 'agenda-023-a') then
        raise exception 'T4: el device no lee las citas de su mayor';
    end if;
    if exists (select 1 from public.elder_events where elder_id = 'agenda-023-b') then
        raise exception 'T4: el device ve citas de otro mayor';
    end if;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'Device', current_date, v_now);
        raise exception 'T4: el device creó una cita';
    exception when insufficient_privilege then null;
    end;
    update public.elder_events set title = 'Device' where elder_id = 'agenda-023-a';
    if exists (select 1 from public.elder_events where title = 'Device') then
        raise exception 'T4: el device cambió una cita';
    end if;
end $$;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000021';
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    if exists (select 1 from public.elder_events where elder_id = 'agenda-023-a') then
        raise exception 'T4: el admin de B ve la agenda de A';
    end if;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-a', gen_random_uuid()), 'agenda-023-a', 'B', current_date, v_now);
        raise exception 'T4: el admin de B creó una cita en A';
    exception when insufficient_privilege then null;
    end;
end $$;

-- T5: versión monótona, eco sin tocar updated_at, y tombstone que no revive
-- ni cambia de contenido; volver a borrarla con versión nueva sí vale.
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000001');
    v_row public.elder_events%rowtype;
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    select * into v_row from public.elder_events where id = v_id;
    -- Eco: la misma fila no cambia nada, ni updated_at.
    update public.elder_events set title = title, version_at = version_at where id = v_id;
    if (select updated_at from public.elder_events where id = v_id) <> v_row.updated_at then
        raise exception 'T5: el eco tocó updated_at';
    end if;
    -- Cambio sin versión nueva: rechazado.
    begin
        update public.elder_events set title = 'Otro médico' where id = v_id;
        raise exception 'T5: cambio sin versión nueva aceptado';
    exception when sqlstate '22023' then null;
    end;
    -- Cambio con versión nueva: vale.
    update public.elder_events set title = 'Médico de cabecera', place = 'Centro de salud, planta 2',
           version_at = v_now + 1000 where id = v_id;
    if (select place from public.elder_events where id = v_id) <> 'Centro de salud, planta 2' then
        raise exception 'T5: el cambio con versión nueva se perdió';
    end if;
    -- Borrar: tombstone con el contenido congelado.
    update public.elder_events set active = false, title = 'No debe quedar', version_at = v_now + 2000 where id = v_id;
    select * into v_row from public.elder_events where id = v_id;
    if v_row.active or v_row.title <> 'Médico de cabecera' then
        raise exception 'T5: el tombstone no conservó el contenido';
    end if;
    -- No revive, ni siquiera con versión nueva.
    update public.elder_events set active = true, version_at = v_now + 3000 where id = v_id;
    if (select active from public.elder_events where id = v_id) then
        raise exception 'T5: la cita borrada volvió';
    end if;
    -- Volver a borrarla con versión nueva reinicia su plazo.
    update public.elder_events set active = false, version_at = v_now + 4000 where id = v_id;
    if (select version_at from public.elder_events where id = v_id) <> v_now + 4000 then
        raise exception 'T5: el segundo borrado no se guardó';
    end if;
    -- Sin DELETE por API.
    begin
        delete from public.elder_events where id = v_id;
        raise exception 'T5: DELETE permitido';
    exception when insufficient_privilege then null;
    end;
end $$;

-- T6: acks del device: elder_id sale de la cita, gana la primera hora, el
-- futuro se recorta a ahora, y la confirmación (tap/voice) es inmutable.
-- La cita de T1 quedó borrada; se usa la de T2 (mañana) y una de hoy nueva.
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    insert into public.elder_events (id, elder_id, title, event_date, event_time, version_at)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003'), 'agenda-023-a',
            'Visita de Pilar', current_date, '17:00', v_now);
end $$;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000013';
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003');
    v_version timestamptz;
    r public.elder_event_acks%rowtype;
begin
    select schedule_changed_at into v_version from public.elder_events where id = v_id;
    -- elder_id mentiroso: la base pone el de la cita.
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, same_day_at, spoken_at, event_version, phone_zone)
    values (v_id, current_date, 'agenda-023-b', now() - interval '5 minutes', now() + interval '1 hour', v_version, 'Europe/Madrid');
    select * into r from public.elder_event_acks where event_id = v_id;
    if r.elder_id <> 'agenda-023-a' then
        raise exception 'T6: elder_id del ack no salió de la cita (%)', r.elder_id;
    end if;
    if r.spoken_at > now() then
        raise exception 'T6: spoken_at futuro sin recortar';
    end if;
    -- Confirmación por voz; luego ni otra hora ni otro método la pisan.
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, seen_at, confirmed_at, confirm_method, event_version)
    values (v_id, current_date, 'agenda-023-a', now(), now(), 'voice', v_version)
    on conflict (event_id, occurrence_date) do update
        set seen_at = excluded.seen_at, confirmed_at = excluded.confirmed_at,
            confirm_method = excluded.confirm_method, event_version = excluded.event_version;
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, same_day_at, confirmed_at, confirm_method, event_version)
    values (v_id, current_date, 'agenda-023-a', now(), now(), 'tap', v_version)
    on conflict (event_id, occurrence_date) do update
        set same_day_at = excluded.same_day_at, confirmed_at = excluded.confirmed_at,
            confirm_method = excluded.confirm_method, event_version = excluded.event_version;
    select * into r from public.elder_event_acks where event_id = v_id;
    if r.confirm_method <> 'voice' or r.same_day_at > now() - interval '4 minutes' then
        raise exception 'T6: la primera hora/confirmación no ganó';
    end if;
    -- Confirmación anterior al aviso: se tira. Sin método: también.
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, same_day_at, confirmed_at, confirm_method, event_version)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002'),
            current_date + 1, 'agenda-023-a', now(), now() - interval '10 minutes', 'tap', now());
    if exists (select 1 from public.elder_event_acks
               where event_id = public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002')
                 and confirmed_at is not null) then
        raise exception 'T6: confirmación anterior al aviso aceptada';
    end if;
end $$;

-- T7: acks que se saltan sin error: día que no toca, horario viejo, cita que
-- no existe; y la familia no puede fingir acks (solo el device escribe).
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003');
    n int;
begin
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, seen_at, event_version) values
        (v_id, current_date + 1, 'agenda-023-a', now(), now()),                       -- no es su día
        (v_id, current_date, 'agenda-023-a', now(), now() - interval '1 day'),       -- horario viejo: upsert no, es update de la fila que hay
        ('eeeeeeee-0000-4000-8000-0000000000ee', current_date, 'agenda-023-a', now(), now()); -- no existe
    select count(*) into n from public.elder_event_acks where event_id = v_id;
    if n <> 1 then
        raise exception 'T7: filas de ack de más (%)', n;
    end if;
end $$;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003');
begin
    -- El admin lee los acks pero su escritura se salta (no finge un «visto»).
    if not exists (select 1 from public.elder_event_acks where event_id = v_id and confirmed_at is not null) then
        raise exception 'T7: el admin no lee los acks de su familia';
    end if;
    insert into public.elder_event_acks (event_id, occurrence_date, elder_id, seen_at, event_version)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002'),
            current_date + 1, 'agenda-023-a', now(), now())
    on conflict (event_id, occurrence_date) do nothing;
    if exists (select 1 from public.elder_event_acks
               where event_id = public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002')
                 and seen_at is not null) then
        raise exception 'T7: el admin fingió un ack';
    end if;
end $$;

-- T8: cambiar la hora retira los acks desde ayer; cambiar el título, no.
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003');
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
begin
    update public.elder_events set title = 'Visita de Pilar y Paco', version_at = v_now + 1000 where id = v_id;
    if not exists (select 1 from public.elder_event_acks where event_id = v_id) then
        raise exception 'T8: cambiar el título retiró los acks';
    end if;
    update public.elder_events set event_time = '18:00', version_at = v_now + 2000 where id = v_id;
    if exists (select 1 from public.elder_event_acks where event_id = v_id) then
        raise exception 'T8: cambiar la hora conservó los acks';
    end if;
end $$;

-- T9: refusals del device: cuentan solo con su versión, se limpian con 0,
-- el device de otro mayor no puede escribirlos y la familia solo lee.
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000013';
do $$
declare
    v_id uuid := public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000002');
    v_version bigint;
begin
    select version_at into v_version from public.elder_events where id = v_id;
    insert into public.elder_event_refusals (event_id, elder_id, version_at, reason)
    values (v_id, 'agenda-023-b', v_version, 'invalid')
    on conflict (event_id) do update set version_at = excluded.version_at, reason = excluded.reason;
    if not exists (select 1 from public.elder_event_refusals
                   where event_id = v_id and elder_id = 'agenda-023-a' and version_at = v_version) then
        raise exception 'T9: el refusal no se guardó con el mayor de la cita';
    end if;
    begin
        insert into public.elder_event_refusals (event_id, elder_id, version_at, reason)
        values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003'),
                'agenda-023-a', 1, 'signature');
        raise exception 'T9: motivo fuera de catálogo aceptado';
    exception when check_violation then null;
    end;
    -- Limpiar: version_at = 0 ya no coincide con ninguna versión.
    insert into public.elder_event_refusals (event_id, elder_id, version_at, reason)
    values (v_id, 'agenda-023-a', 0, 'invalid')
    on conflict (event_id) do update set version_at = excluded.version_at, reason = excluded.reason;
    if exists (select 1 from public.elder_event_refusals r
               join public.elder_events e on e.id = r.event_id
               where r.event_id = v_id and r.version_at = e.version_at) then
        raise exception 'T9: el refusal limpio sigue contando';
    end if;
end $$;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000023';
do $$
begin
    insert into public.elder_event_refusals (event_id, elder_id, version_at, reason)
    values (public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003'),
            'agenda-023-a', 1, 'older')
    on conflict (event_id) do nothing;
    if exists (select 1 from public.elder_event_refusals
               where event_id = public.agenda_event_id('agenda-023-a', 'eeeeeeee-0000-4000-8000-000000000003')) then
        raise exception 'T9: el device de B escribió un refusal en A';
    end if;
end $$;

-- T10: ocurrencias reales: 29 de febrero cae el 28 en años sin él.
do $$
begin
    if not public.agenda_is_occurrence(date '1948-02-29', 'yearly', date '2027-02-28') then
        raise exception 'T10: 2027-02-28';
    end if;
    if public.agenda_is_occurrence(date '1948-02-29', 'yearly', date '2028-02-28') then
        raise exception 'T10: 2028-02-28';
    end if;
    if not public.agenda_is_occurrence(date '1948-02-29', 'yearly', date '2028-02-29') then
        raise exception 'T10: 2028-02-29';
    end if;
    if not public.agenda_is_occurrence(date '2026-12-01', 'weekly', date '2026-12-15') then
        raise exception 'T10: semanal';
    end if;
    if public.agenda_is_occurrence(date '2026-12-01', 'weekly', date '2026-12-16') then
        raise exception 'T10: semanal +1';
    end if;
end $$;

-- T11: exportación GDPR: la agenda de A sale para el admin A y no para B.
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
do $$
declare
    v jsonb := public.lazarillo_export_my_data();
begin
    if not (v -> 'events' @> '[{"elder_id": "agenda-023-a"}]'::jsonb) then
        raise exception 'T11: la exportación no trae las citas de A';
    end if;
    if v -> 'events' @> '[{"elder_id": "agenda-023-b"}]'::jsonb then
        raise exception 'T11: la exportación de A trae citas de B';
    end if;
    if not (v ? 'event_acks' and v ? 'event_refusals') then
        raise exception 'T11: faltan event_acks/event_refusals en la exportación';
    end if;
end $$;

-- T12: topes por mayor: 300 activas y la 301 no entra; las tombstones no
-- bloquean (pasadas 600, las más viejas salen al crear una nueva).
reset role;
insert into public.elders (id, name, family_id) values
    ('agenda-023-cap', 'Mayor tope', '02300000-0000-0000-0000-00000000000a');
set local role authenticated;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
    i int;
begin
    for i in 1..300 loop
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-cap', gen_random_uuid()), 'agenda-023-cap',
                'Cita ' || i, current_date + 30, v_now);
    end loop;
    begin
        insert into public.elder_events (id, elder_id, title, event_date, version_at)
        values (public.agenda_event_id('agenda-023-cap', gen_random_uuid()), 'agenda-023-cap',
                'Una de más', current_date + 30, v_now);
        raise exception 'T12: la cita activa 301 entró';
    exception when sqlstate '54000' then null;
    end;
end $$;
reset role;
set local session_replication_role = replica;
insert into public.elder_events (id, elder_id, title, event_date, active, version_at)
select public.agenda_event_id('agenda-023-cap', gen_random_uuid()), 'agenda-023-cap',
       'Borrada ' || g, current_date + 30, false, 1
from generate_series(1, 601) g;
update public.elder_events set active = false
where elder_id = 'agenda-023-cap' and title = 'Cita 1';
set local session_replication_role = origin;
set local role authenticated;
set local request.jwt.claim.sub = '02300000-0000-0000-0000-000000000011';
do $$
declare
    v_now bigint := (extract(epoch from now()) * 1000)::bigint;
    n int;
begin
    insert into public.elder_events (id, elder_id, title, event_date, version_at)
    values (public.agenda_event_id('agenda-023-cap', gen_random_uuid()), 'agenda-023-cap',
            'Nueva tras tombstones', current_date + 30, v_now);
    select count(*) into n from public.elder_events where elder_id = 'agenda-023-cap' and not active;
    if n > 600 then
        raise exception 'T12: quedan % tombstones', n;
    end if;
end $$;

reset role;
rollback;
