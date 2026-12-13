-- ============================================================================
-- 023 — Agenda del mayor: citas de la familia, avisos en su móvil
--
-- Importado y adaptado de AbueloOS v0.3.0 (htsecurity/movil-abuelos, MIT,
-- commit 0f4425b, su migración 014_elder_events.sql y docs/AGENDA.md).
-- Atribución en NOTICE y LICENSES/AbueloOS-MIT.txt. El contrato adaptado es
-- docs/AGENDA.md de este repo; si algo no cuadra, manda ese documento.
--
-- REESCRITO AL MODELO DE LAZARILLO (no es la 014 de AbueloOS tal cual):
--   * AbueloOS confiaba en la clave anon como contraseña de la familia y en
--     una firma HMAC con código de vinculación verificada solo en el móvil.
--     Lazarillo no tiene ese código compartido (su vinculación es el
--     device-claim de un solo uso de 010/012/015) y desde 004 la clave anon
--     no lee ni escribe nada. Aquí la autorización es Supabase Auth + RLS
--     multifamilia, igual que el resto de tablas del mayor:
--       admin   escribe las citas de los mayores de SU familia.
--       viewer  solo lee las de su familia.
--       device  el móvil asignado a UN mayor (011): lee sus citas y escribe
--               solo sus acks y refusals. Nunca escribe citas.
--       anon    nada: sin políticas y sin privilegios.
--   * Por eso no hay columna sig: sin código compartido no hay firma que
--     verificar, y una firma inventada por la app no protegería nada. Lo que
--     sí se conserva de AbueloOS es la versión monótona (version_at, epoch
--     ms): todo cambio de contenido exige una versión estrictamente mayor,
--     así una copia vieja no puede pisar la nueva ni resucitar una borrada.
--     Si algún día se porta el código de vinculación, la firma puede
--     añadirse como segunda capa en una migración posterior.
--   * Las citas pueden ser datos de salud (una especialidad médica en el
--     título): solo las ven admin/viewer de la familia y el móvil de ese
--     mayor. Entran en la exportación GDPR (lazarillo_export_my_data) y se
--     borran en cascada con el mayor/la familia (015).
--
-- Tablas:
--   elder_events          citas, cumpleaños y visitas que apunta la familia.
--                         event_date/event_time son su reloj de pared, sin
--                         zona, como un calendario de papel. Borrar es un
--                         tombstone (active=false con versión nueva): nunca
--                         vuelve a activa y conserva su contenido 30 días.
--                         El id va atado al mayor (agenda_event_id).
--   elder_event_acks      lo que hizo su móvil, una fila por cita y día:
--                         aviso de la víspera, aviso del día, voz terminada,
--                         tarjeta abierta y confirmación (confirmed_at +
--                         confirm_method tap/voice, mejora Lazarillo: «dicho»
--                         no es «entendido»). Solo lo escribe el device.
--   elder_event_refusals  citas que su móvil no quiso enseñar, con la versión
--                         rechazada. Solo cuenta mientras version_at coincide
--                         con el de la cita; version_at=0 lo limpia.
--
-- Guardas (triggers, valen también con RLS): id/mayor/created_at fijos; una
-- cita nueva nace activa; version_at sube en cada cambio y nunca va más de
-- un día por delante del reloj de la base; un eco (nada cambia) no toca ni
-- updated_at; al cambiar fecha/hora/repeat la base pone schedule_changed_at
-- y retira los acks desde ayer; los acks solo de días reales de la cita, de
-- hace 7 días a dentro de 2, con horas nunca futuras ni anteriores a la
-- víspera, y gana la primera hora escrita; textos sin enlaces ni teléfonos
-- (regla de docs/AGENDA.md §5, la misma en SQL y en las apps); topes de 300
-- citas activas y 600 tombstones por mayor; retención: tombstones 30 días,
-- citas de un día 60 días tras su fecha y su último cambio de horario,
-- acks 400 días. La poda va acotada al mayor de la cita que se crea: crear
-- una cita nunca borra filas de otra familia (sin pg_cron, una familia que
-- no crea citas no poda; ver docs/AGENDA.md §9).
--
-- Idempotente. Ensayada en Postgres 16 local con la cadena 001-023 y
-- supabase/tests/test_023_elder_events.sql; no aplicada a producción.
-- ============================================================================

-- ---- Regla de texto (docs/AGENDA.md §5). Las apps aplican la misma. --------

-- Caracteres de control, invisibles y dígitos que no son 0-9 (ancho completo,
-- volados, en círculo, arábigo-índicos, matemáticos...).
create or replace function public.agenda_has_odd_char(p_text text)
returns boolean
language sql
immutable
as $$
    select p_text ~ '[[:cntrl:]\u0080-\u009F\u00AD\u034F\u061C\u115F\u1160\u17B4\u17B5\u180E\u200B-\u200F\u2028\u2029\u202A-\u202E\u2060-\u206F\u2800\u3164\uFEFF\uFFA0\uFFF9-\uFFFB\U000E0000-\U000E007F\u00B2\u00B3\u00B9\u0660-\u0669\u06F0-\u06F9\u0966-\u096F\u2070-\u2079\u2080-\u2089\u2460-\u249B\u24EA-\u24FF\u2776-\u2793\uFF10-\uFF19\U0001D7CE-\U0001D7FF]';
$$;

-- Un enlace: un esquema, www., un dominio con ruta, o un final conocido tras
-- un punto (también los puntos de ancho completo e ideográfico). Los finales
-- que nunca son palabra española cuentan con espacios alrededor del punto
-- («caixabank. com»); cualquier final cuenta pegado («x.es», «caixabank .es»)
-- o, con espacios tras el punto, al final del texto («bbva. es»), para que
-- «Médico. Es a las 10» pase.
create or replace function public.agenda_has_link(p_text text)
returns boolean
language sql
immutable
as $$
    select p_text ~* '([a-z]{2,10}://|www[ \u00A0\u202F]{0,2}[.\u3002\uFF0E\uFF61]|[a-z0-9-][.\u3002\uFF0E\uFF61][a-z]{2,}/|[a-z0-9-][ \u00A0\u202F]{0,2}[.\u3002\uFF0E\uFF61][ \u00A0\u202F]{0,2}(com|net|org|xyz|io|eu|gd|tk|ws|biz|icu|buzz|ru|cn|uk|ly|cf|gq|support|help|shop|store|click|bank|secure|services)(?![a-z0-9])|[a-z0-9-][ \u00A0\u202F]{0,2}[.\u3002\uFF0E\uFF61](com|net|org|es|info|xyz|top|ly|me|io|eu|gd|co|cc|tk|ws|biz|pro|click|link|online|site|app|shop|store|live|vip|bank|cat|gal|eus|fr|pt|uk|de|it|ru|cn|us|tv|to|be|ch|nl|ml|ga|cf|gq|buzz|icu|fun|club|bit|lat|mx|ar|cl|support|help|page|web|tech|center|services|secure|pay|cash|email|mobi|digital|cloud|news|today|space|website)(?![a-z0-9])|[a-z0-9-][ \u00A0\u202F]{0,2}[.\u3002\uFF0E\uFF61][ \u00A0\u202F]{1,2}(com|net|org|es|info|xyz|top|ly|me|io|eu|gd|co|cc|tk|ws|biz|pro|click|link|online|site|app|shop|store|live|vip|bank|cat|gal|eus|fr|pt|uk|de|it|ru|cn|us|tv|to|be|ch|nl|ml|ga|cf|gq|buzz|icu|fun|club|bit|lat|mx|ar|cl|support|help|page|web|tech|center|services|secure|pay|cash|email|mobi|digital|cloud|news|today|space|website)(?![a-z0-9 \u00A0\u202F]))';
$$;

-- Un número con forma de teléfono: 9 o más cifras unidas por cualquier cosa
-- que no sea una letra, una vez quitadas las fechas y luego las horas. Una
-- fecha u hora pegada a más cifras (a 3 caracteres o menos) se queda, así
-- que sigue contando.
create or replace function public.agenda_has_phone(p_text text)
returns boolean
language sql
immutable
as $$
    select regexp_replace(
               regexp_replace(p_text,
                   '(?<![0-9])(?<![0-9][^0-9A-Za-z\u00AA\u00BA\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F]{1,3})((19|20)[0-9]{2}[./-](0?[1-9]|1[0-2])[./-](0?[1-9]|[12][0-9]|3[01])|(0?[1-9]|[12][0-9]|3[01])[./-](0?[1-9]|1[0-2])[./-]((19|20)[0-9]{2}|[0-9]{2})|(0?[1-9]|[12][0-9]|3[01])/(0?[1-9]|1[0-2]))(?![0-9])(?![^0-9A-Za-z\u00AA\u00BA\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F]{1,3}[0-9]{3})',
                   ' # ', 'g'),
               '(?<![0-9])(?<![0-9][^0-9A-Za-z\u00AA\u00BA\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F]{1,3})([01]?[0-9]|2[0-3])[.:hH][0-5][0-9](?![0-9])(?![^0-9A-Za-z\u00AA\u00BA\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F]{1,3}[0-9]{3})',
               ' # ', 'g')
           ~ '[0-9](?:[^0-9A-Za-z\u00AA\u00BA\u00C0-\u00D6\u00D8-\u00F6\u00F8-\u024F]*[0-9]){8,}';
$$;

create or replace function public.agenda_text_ok(p_text text, p_min int, p_max int)
returns boolean
language sql
immutable
as $$
    select p_text is not null
       and char_length(p_text) <= p_max
       and char_length(btrim(p_text)) >= p_min
       and not public.agenda_has_odd_char(p_text)
       and not public.agenda_has_link(p_text)
       and not public.agenda_has_phone(p_text);
$$;

-- 1. Citas ---------------------------------------------------------------------

-- El id de una cita va atado a su mayor (docs/AGENDA.md §3): sus primeros 16
-- dígitos hex (8-4-4) son los 16 primeros de sha256(elder_id || '/' || sus
-- últimos 17 caracteres, 4-12 con el guión). La app de familia genera cada
-- id nuevo así; el propio id lleva el vínculo, así que vale tras una poda y
-- no hace falta registro. 64 bits: ningún nombre de mayor se puede buscar
-- para que encaje el id de otro. agenda_event_id(elder, x) es x atado a
-- elder (x ya atado: x mismo). convert_to es stable solo porque las
-- conversiones se pueden redefinir; de UTF8 a UTF8 nunca convierte.
create or replace function public.agenda_event_id(p_elder text, p_seed uuid)
returns uuid
language sql
immutable
as $$
    select (substr(h, 1, 8) || '-' || substr(h, 9, 4) || '-' || substr(h, 13, 4) || substr(p_seed::text, 19))::uuid
    from (select encode(sha256(convert_to(p_elder || '/' || substr(p_seed::text, 20), 'UTF8')), 'hex') as h) b;
$$;

create table if not exists public.elder_events (
    id uuid primary key default gen_random_uuid(),
    elder_id text not null references public.elders(id) on delete cascade,
    title text not null,
    place text not null default '',
    event_date date not null,
    event_time time,                       -- su reloj de pared; null = todo el día
    repeat text not null default 'none',
    remind_day_before boolean not null default true,
    remind_same_day boolean not null default true,
    lead_minutes smallint not null default 60,
    version_at bigint not null,            -- epoch ms de la versión; solo sube
    active boolean not null default true,  -- false = tombstone (borrada)
    schedule_changed_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists elder_events_elder_active_date
    on public.elder_events (elder_id, active, event_date);
alter table public.elder_events enable row level security;

comment on table public.elder_events is
    'Agenda del mayor (023, adaptado de AbueloOS 014 MIT): citas que apunta un admin de su familia. Pueden ser datos de salud: RLS admin/viewer de la familia + device de ese mayor; anon nada. Borrar = tombstone active=false.';
comment on column public.elder_events.version_at is
    'Epoch ms de la versión de la cita. Todo cambio de contenido exige un valor estrictamente mayor; nunca más de un día por delante del reloj de la base.';
comment on column public.elder_events.event_time is
    'Hora de pared del mayor, sin zona; null = todo el día.';

alter table public.elder_events drop constraint if exists elder_events_title_ok;
alter table public.elder_events add constraint elder_events_title_ok check (public.agenda_text_ok(title, 1, 40));
alter table public.elder_events drop constraint if exists elder_events_place_ok;
alter table public.elder_events add constraint elder_events_place_ok check (public.agenda_text_ok(place, 0, 40));
-- Un número partido entre el título y el lugar también cuenta.
alter table public.elder_events drop constraint if exists elder_events_together_ok;
alter table public.elder_events add constraint elder_events_together_ok
    check (not public.agenda_has_phone(title || ' ' || place));
alter table public.elder_events drop constraint if exists elder_events_repeat_ok;
alter table public.elder_events add constraint elder_events_repeat_ok check (repeat in ('none', 'weekly', 'yearly'));
alter table public.elder_events drop constraint if exists elder_events_lead_ok;
alter table public.elder_events add constraint elder_events_lead_ok check (lead_minutes in (15, 30, 60, 120, 180));
alter table public.elder_events drop constraint if exists elder_events_time_ok;
alter table public.elder_events add constraint elder_events_time_ok
    check (event_time is null or (extract(second from event_time) = 0 and event_time < time '24:00'));
alter table public.elder_events drop constraint if exists elder_events_date_ok;
alter table public.elder_events add constraint elder_events_date_ok
    check (event_date between date '1900-01-01' and date '2200-12-31');
alter table public.elder_events drop constraint if exists elder_events_id_ok;
alter table public.elder_events add constraint elder_events_id_ok
    check (id = public.agenda_event_id(elder_id, id));
alter table public.elder_events drop constraint if exists elder_events_version_ok;
alter table public.elder_events add constraint elder_events_version_ok
    check (version_at > 0);

-- id, mayor y created_at fijos; una cita nueva nace activa; todo cambio de
-- contenido (el paso a borrada incluido) lleva una versión estrictamente
-- mayor, como mucho un día por delante; una borrada nunca vuelve y conserva
-- su contenido, solo se puede volver a borrar con versión nueva (reinicia
-- sus 30 días); un eco (nada cambia) no cambia nada, ni updated_at; la base
-- pone las horas.
create or replace function public.elder_events_guard()
returns trigger
language plpgsql
set search_path = public
as $$
declare
    v_latest bigint := (extract(epoch from now()) * 1000)::bigint + 86400000;
begin
    if new.version_at > v_latest then
        raise exception 'version_at va por delante del reloj' using errcode = '22023';
    end if;
    if tg_op = 'INSERT' then
        if not new.active then
            raise exception 'una cita nueva nace activa' using errcode = '22023';
        end if;
        new.created_at := now();
        -- clock_timestamp, no now(): dos cambios en la misma transacción (o en
        -- el mismo microsegundo) deben dar schedule_changed_at distintos, o
        -- el reseteo de acks no saltaría.
        new.schedule_changed_at := clock_timestamp();
        new.updated_at := clock_timestamp();
        return new;
    end if;
    if current_user = 'authenticated' then
        if new.id is distinct from old.id or new.elder_id is distinct from old.elder_id then
            raise exception 'una cita no puede pasar a otro mayor' using errcode = '42501';
        end if;
        -- Nunca vuelve a activa; una borrada solo cambia volviendo a borrarla
        -- con una versión nueva. Mandar la misma versión no cambia nada.
        if not old.active and (new.active or new.version_at = old.version_at) then
            return old;
        end if;
        -- Eco: nada cambió, no se renueva ni updated_at (el PATCH condicionado
        -- de otra app de la familia sigue casando).
        if old.active and new.active
           and (new.version_at, new.title, new.place, new.event_date, new.event_time, new.repeat,
                new.remind_day_before, new.remind_same_day, new.lead_minutes)
               is not distinct from
               (old.version_at, old.title, old.place, old.event_date, old.event_time, old.repeat,
                old.remind_day_before, old.remind_same_day, old.lead_minutes) then
            return old;
        end if;
    end if;
    if (new.active, new.version_at, new.title, new.place, new.event_date, new.event_time, new.repeat,
        new.remind_day_before, new.remind_same_day, new.lead_minutes)
       is distinct from
       (old.active, old.version_at, old.title, old.place, old.event_date, old.event_time, old.repeat,
        old.remind_day_before, old.remind_same_day, old.lead_minutes) then
        if new.version_at <= old.version_at then
            raise exception 'una versión más vieja de la cita' using errcode = '22023';
        end if;
    end if;
    if not new.active then
        -- Borrar no toca el contenido: la fila conserva el de su última
        -- versión activa (nadie decide nada por él, solo se enseña).
        new.title := old.title;
        new.place := old.place;
        new.event_date := old.event_date;
        new.event_time := old.event_time;
        new.repeat := old.repeat;
        new.remind_day_before := old.remind_day_before;
        new.remind_same_day := old.remind_same_day;
        new.lead_minutes := old.lead_minutes;
    end if;
    new.created_at := old.created_at;
    if (new.event_date, new.event_time, new.repeat) is distinct from (old.event_date, old.event_time, old.repeat) then
        new.schedule_changed_at := clock_timestamp();
    else
        new.schedule_changed_at := old.schedule_changed_at;
    end if;
    new.updated_at := clock_timestamp();
    return new;
end;
$$;
revoke all on function public.elder_events_guard() from public;

drop trigger if exists elder_events_guard on public.elder_events;
create trigger elder_events_guard
    before insert or update on public.elder_events
    for each row execute function public.elder_events_guard();

-- Como mucho 300 citas activas por mayor. Las borradas nunca bloquean una
-- nueva: pasadas 600 tombstones, las más viejas salen para hacer sitio. Un
-- upsert de una cita que ya existe es un update, no cuenta como nueva.
create or replace function public.elder_events_cap()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
    v_tombstones int;
begin
    -- RLS corre después de los triggers BEFORE: sin esta puerta, esta función
    -- definer contaría y borraría tombstones de otra familia para un usuario
    -- sin permiso. Solo un admin de la familia de ese mayor crea citas.
    if current_setting('role', true) = 'authenticated'
       and public.lazarillo_elder_role(new.elder_id) is distinct from 'admin' then
        raise exception 'no permitido' using errcode = '42501';
    end if;
    if exists (select 1 from public.elder_events where id = new.id) then
        return new;
    end if;
    perform pg_advisory_xact_lock(hashtext('elder_events:' || new.elder_id));
    if (select count(*) from public.elder_events where elder_id = new.elder_id and active) >= 300 then
        raise exception 'demasiadas citas para este mayor' using errcode = '54000';
    end if;
    select count(*) into v_tombstones from public.elder_events where elder_id = new.elder_id and not active;
    if v_tombstones >= 600 then
        delete from public.elder_events
        where id in (select id from public.elder_events
                     where elder_id = new.elder_id and not active
                     order by updated_at, id
                     limit v_tombstones - 599);
    end if;
    return new;
end;
$$;
revoke all on function public.elder_events_cap() from public;

drop trigger if exists elder_events_cap on public.elder_events;
create trigger elder_events_cap
    before insert on public.elder_events
    for each row execute function public.elder_events_cap();

-- 2. Lo que hizo su móvil -------------------------------------------------------
create table if not exists public.elder_event_acks (
    event_id uuid not null references public.elder_events(id) on delete cascade,
    occurrence_date date not null,          -- el día de la cita del que habla la fila
    elder_id text not null references public.elders(id) on delete cascade,
    day_before_at timestamptz,              -- se dio el aviso de la víspera
    same_day_at timestamptz,                -- se dio el aviso del día
    spoken_at timestamptz,                  -- la voz terminó de decir uno
    seen_at timestamptz,                    -- abrió la tarjeta
    confirmed_at timestamptz,               -- dijo que lo ha entendido (ENTENDIDO / voz)
    confirm_method text,                    -- 'tap' | 'voice', con confirmed_at
    event_version timestamptz not null,     -- el schedule_changed_at que vio el móvil
    phone_zone text not null default '',    -- zona del móvil (IANA), para la familia
    updated_at timestamptz not null default now(),
    primary key (event_id, occurrence_date)
);
create index if not exists elder_event_acks_elder_date on public.elder_event_acks (elder_id, occurrence_date);
alter table public.elder_event_acks enable row level security;

comment on table public.elder_event_acks is
    'Lo que hizo el móvil del mayor con cada aviso de agenda (023). Solo lo escribe el device de ese mayor (011); la familia lee. «Dicho» (spoken_at), «visto» (seen_at) y «confirmado» (confirmed_at) son estados distintos.';

alter table public.elder_event_acks drop constraint if exists elder_event_acks_zone_ok;
alter table public.elder_event_acks add constraint elder_event_acks_zone_ok
    check (phone_zone ~ '^[A-Za-z0-9_+/-]{0,64}$');
alter table public.elder_event_acks drop constraint if exists elder_event_acks_confirm_ok;
alter table public.elder_event_acks add constraint elder_event_acks_confirm_ok
    check ((confirmed_at is null) = (confirm_method is null)
           and (confirm_method is null or confirm_method in ('tap', 'voice')));

-- ¿Es p_day uno de los días de una cita (primer día p_first, repetición
-- p_repeat)? Semanal: cada 7 días desde el primero. Anual: mismo mes y día,
-- y un 29 de febrero cae el 28 en los años sin él.
create or replace function public.agenda_is_occurrence(p_first date, p_repeat text, p_day date)
returns boolean
language sql
immutable
as $$
    select case
        when p_day < p_first then false
        when p_repeat = 'none' then p_day = p_first
        when p_repeat = 'weekly' then (p_day - p_first) % 7 = 0
        when p_repeat = 'yearly' then
            (extract(month from p_day) = extract(month from p_first)
             and extract(day from p_day) = extract(day from p_first))
            or (extract(month from p_first) = 2 and extract(day from p_first) = 29
                and extract(month from p_day) = 2 and extract(day from p_day) = 28
                and extract(day from (make_date(extract(year from p_day)::int, 3, 1) - 1)) = 28)
        else false
    end;
$$;

-- Fecha, hora o repetición nuevas: lo que el móvil dijo del horario viejo ya
-- no cuenta. Se retiran los acks desde ayer; el móvil vuelve a mandar los de
-- los avisos que ya dio y siguen valiendo (docs/AGENDA.md §6.4).
create or replace function public.elder_events_reset_acks()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    if new.schedule_changed_at is distinct from old.schedule_changed_at then
        delete from public.elder_event_acks
        where event_id = new.id and occurrence_date >= current_date - 1;
    end if;
    return null;
end;
$$;
revoke all on function public.elder_events_reset_acks() from public;

drop trigger if exists elder_events_reset_acks on public.elder_events;
create trigger elder_events_reset_acks
    after update on public.elder_events
    for each row execute function public.elder_events_reset_acks();

-- Cita y día fijos; elder_id sale de la cita; solo días reales en una ventana
-- corta; horas nunca por delante del reloj de la base ni antes de la víspera
-- (una hora anterior se tira, como si no se hubiera mandado); gana la primera
-- hora escrita; una fila vieja o de otro mayor se salta sin error, para que
-- el lote del móvil nunca falle por una fila. Solo escribe el device de ese
-- mayor: la familia lee, no puede fingir un «visto» ni un «confirmado».
create or replace function public.elder_event_acks_guard()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
    v_elder text;
    v_first date;
    v_repeat text;
    v_version timestamptz;
    -- Las 20:00 de la víspera en la zona más adelantada (UTC+14): ningún
    -- aviso de este día puede darse, decirse, abrirse ni confirmarse antes,
    -- en ninguna zona.
    v_earliest timestamptz;
    v_first_notice timestamptz;
begin
    -- La fila conserva su cita y su día: se copian primero, para que la
    -- búsqueda y las comprobaciones sean siempre las de su propio día.
    if tg_op = 'UPDATE' then
        new.event_id := old.event_id;
        new.occurrence_date := old.occurrence_date;
    end if;
    select e.elder_id, e.event_date, e.repeat, e.schedule_changed_at into v_elder, v_first, v_repeat, v_version
    from public.elder_events e where e.id = new.event_id;
    -- Una cita de otra familia, o que no existe, o un llamante que no es el
    -- móvil de ese mayor: se salta en silencio, sin confirmar que existe.
    if not found or (current_setting('role', true) = 'authenticated'
                     and not public.lazarillo_is_elder_device(v_elder)) then
        return null;
    end if;
    if date_trunc('second', new.event_version) < date_trunc('second', v_version)
       or new.occurrence_date < greatest(v_first, current_date - 7)
       or new.occurrence_date > current_date + 2
       or not public.agenda_is_occurrence(v_first, v_repeat, new.occurrence_date) then
        return null;
    end if;
    new.elder_id := v_elder;
    v_earliest := ((new.occurrence_date - 1)::timestamp + interval '6 hours') at time zone 'UTC';
    -- least() ignora los null (least(null, now()) es now()), de ahí el case.
    new.day_before_at := case when new.day_before_at >= v_earliest then least(new.day_before_at, now()) end;
    new.same_day_at := case when new.same_day_at >= v_earliest then least(new.same_day_at, now()) end;
    new.spoken_at := case when new.spoken_at >= v_earliest then least(new.spoken_at, now()) end;
    new.seen_at := case when new.seen_at >= v_earliest then least(new.seen_at, now()) end;
    new.confirmed_at := case when new.confirmed_at >= v_earliest then least(new.confirmed_at, now()) end;
    -- Confirmación sin método, o método sin confirmación: no vale ninguna.
    if new.confirmed_at is null or new.confirm_method is null then
        new.confirmed_at := null;
        new.confirm_method := null;
    end if;
    new.phone_zone := coalesce(new.phone_zone, '');
    if tg_op = 'UPDATE' then
        new.day_before_at := coalesce(old.day_before_at, new.day_before_at);
        new.same_day_at := coalesce(old.same_day_at, new.same_day_at);
        new.spoken_at := coalesce(old.spoken_at, new.spoken_at);
        new.seen_at := coalesce(old.seen_at, new.seen_at);
        if old.confirmed_at is not null then
            new.confirmed_at := old.confirmed_at;
            new.confirm_method := old.confirm_method;
        end if;
        new.event_version := greatest(old.event_version, new.event_version);
        if new.phone_zone = '' then
            new.phone_zone := old.phone_zone;
        end if;
    end if;
    -- Nadie confirma un aviso antes de que se dé: si esta confirmación es
    -- nueva y precede al primer aviso conocido de este día, se tira. (Si el
    -- aviso llega después en otro lote, su hora real es anterior a la
    -- confirmación y no la invalida.)
    if new.confirmed_at is not null
       and (tg_op = 'INSERT' or old.confirmed_at is null) then
        v_first_notice := least(new.day_before_at, new.same_day_at);
        if v_first_notice is not null and new.confirmed_at < v_first_notice then
            new.confirmed_at := null;
            new.confirm_method := null;
        end if;
    end if;
    new.updated_at := now();
    return new;
end;
$$;
revoke all on function public.elder_event_acks_guard() from public;

drop trigger if exists elder_event_acks_guard on public.elder_event_acks;
create trigger elder_event_acks_guard
    before insert or update on public.elder_event_acks
    for each row execute function public.elder_event_acks_guard();

-- 3. Citas que su móvil no quiso enseñar ----------------------------------------
create table if not exists public.elder_event_refusals (
    event_id uuid primary key references public.elder_events(id) on delete cascade,
    elder_id text not null references public.elders(id) on delete cascade,
    version_at bigint not null,            -- la versión rechazada; 0 = limpio
    reason text not null,                  -- invalid | older | deletion | deleted
    refused_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists elder_event_refusals_elder on public.elder_event_refusals (elder_id);
alter table public.elder_event_refusals enable row level security;

comment on table public.elder_event_refusals is
    'Citas de agenda que el móvil del mayor no quiso enseñar (023), con la versión rechazada. Solo cuenta mientras version_at coincide con el de la cita; version_at=0 lo limpia. Solo lo escribe el device de ese mayor.';

alter table public.elder_event_refusals drop constraint if exists elder_event_refusals_reason_ok;
alter table public.elder_event_refusals add constraint elder_event_refusals_reason_ok
    check (reason in ('invalid', 'older', 'deletion', 'deleted') and version_at >= 0);

-- La cita es fija; elder_id sale de la cita; las horas las pone la base.
-- Solo escribe el device de ese mayor; lo demás se salta en silencio.
create or replace function public.elder_event_refusals_guard()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
    v_elder text;
begin
    if tg_op = 'UPDATE' then
        new.event_id := old.event_id;
    end if;
    select e.elder_id into v_elder from public.elder_events e where e.id = new.event_id;
    if not found or (current_setting('role', true) = 'authenticated'
                     and not public.lazarillo_is_elder_device(v_elder)) then
        return null;
    end if;
    new.elder_id := v_elder;
    new.refused_at := now();
    new.updated_at := now();
    return new;
end;
$$;
revoke all on function public.elder_event_refusals_guard() from public;

drop trigger if exists elder_event_refusals_guard on public.elder_event_refusals;
create trigger elder_event_refusals_guard
    before insert or update on public.elder_event_refusals
    for each row execute function public.elder_event_refusals_guard();

-- Retención, acotada al mayor de la cita que se crea (nunca otra familia):
-- tombstones a los 30 días de su último borrado; citas de un solo día 60
-- días después de su fecha y de su último cambio de horario (mover una cita
-- al pasado no la hace irse de golpe; sus acks y refusals van con ella);
-- acks de hace más de 400 días.
create or replace function public.elder_events_prune()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    delete from public.elder_events
    where elder_id = new.elder_id
      and ((not active and updated_at < now() - interval '30 days')
           or (repeat = 'none' and event_date < current_date - 60
               and schedule_changed_at < now() - interval '60 days'));
    delete from public.elder_event_acks
    where elder_id = new.elder_id and occurrence_date < current_date - 400;
    return null;
end;
$$;
revoke all on function public.elder_events_prune() from public;

drop trigger if exists elder_events_prune on public.elder_events;
create trigger elder_events_prune
    after insert on public.elder_events
    for each row execute function public.elder_events_prune();

-- 4. Acceso: Auth + RLS multifamilia (004/011). La clave anon, nada. ----------
-- Citas: lee la familia (admin/viewer) y el móvil de ese mayor; escribe solo
-- un admin. Sin borrado por API: borrar es el tombstone.
drop policy if exists rls_events_select on public.elder_events;
create policy rls_events_select on public.elder_events
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

drop policy if exists rls_events_insert on public.elder_events;
create policy rls_events_insert on public.elder_events
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_events_update on public.elder_events;
create policy rls_events_update on public.elder_events
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin')
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

-- Acks: lee la familia y el móvil; escribe solo el móvil de ese mayor
-- (upsert ?on_conflict=event_id,occurrence_date, resolution=merge-duplicates).
drop policy if exists rls_event_acks_select on public.elder_event_acks;
create policy rls_event_acks_select on public.elder_event_acks
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

drop policy if exists rls_event_acks_insert on public.elder_event_acks;
create policy rls_event_acks_insert on public.elder_event_acks
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_event_acks_update on public.elder_event_acks;
create policy rls_event_acks_update on public.elder_event_acks
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

-- Refusals: igual que los acks (upsert ?on_conflict=event_id).
drop policy if exists rls_event_refusals_select on public.elder_event_refusals;
create policy rls_event_refusals_select on public.elder_event_refusals
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

drop policy if exists rls_event_refusals_insert on public.elder_event_refusals;
create policy rls_event_refusals_insert on public.elder_event_refusals
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_event_refusals_update on public.elder_event_refusals;
create policy rls_event_refusals_update on public.elder_event_refusals
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

revoke all on public.elder_events from public;
revoke all on public.elder_events from anon;
grant select, insert, update on public.elder_events to authenticated;
revoke all on public.elder_event_acks from public;
revoke all on public.elder_event_acks from anon;
grant select, insert, update on public.elder_event_acks to authenticated;
revoke all on public.elder_event_refusals from public;
revoke all on public.elder_event_refusals from anon;
grant select, insert, update on public.elder_event_refusals to authenticated;

-- Funciones de la regla de texto y del id: las usan los CHECK y las apps al
-- generar ids; solo para authenticated, nunca para anon/public.
revoke all on function public.agenda_has_odd_char(text) from public;
revoke all on function public.agenda_has_odd_char(text) from anon;
grant execute on function public.agenda_has_odd_char(text) to authenticated;
revoke all on function public.agenda_has_link(text) from public;
revoke all on function public.agenda_has_link(text) from anon;
grant execute on function public.agenda_has_link(text) to authenticated;
revoke all on function public.agenda_has_phone(text) from public;
revoke all on function public.agenda_has_phone(text) from anon;
grant execute on function public.agenda_has_phone(text) to authenticated;
revoke all on function public.agenda_text_ok(text, int, int) from public;
revoke all on function public.agenda_text_ok(text, int, int) from anon;
grant execute on function public.agenda_text_ok(text, int, int) to authenticated;
revoke all on function public.agenda_event_id(text, uuid) from public;
revoke all on function public.agenda_event_id(text, uuid) from anon;
grant execute on function public.agenda_event_id(text, uuid) to authenticated;
revoke all on function public.agenda_is_occurrence(date, text, date) from public;
revoke all on function public.agenda_is_occurrence(date, text, date) from anon;
grant execute on function public.agenda_is_occurrence(date, text, date) to authenticated;

-- 5. GDPR: la agenda entra en la exportación (015) ------------------------------
-- Misma función de 015 con tres claves nuevas: 'events', 'event_acks' y
-- 'event_refusals', acotadas a las familias del usuario. El borrado ya la
-- cubre: lazarillo_delete_my_data borra la familia y las citas caen en
-- cascada desde elders. Sin tokens, códigos ni palabra secreta, como en 015.
create or replace function public.lazarillo_export_my_data()
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_uid uuid := auth.uid();
    v_families uuid[];
begin
    if v_uid is null then
        raise exception 'auth requerida';
    end if;

    select coalesce(array_agg(m.family_id), '{}'::uuid[])
    into v_families
    from public.family_members m
    where m.user_id = v_uid;

    return jsonb_build_object(
        'exported_at', now(),

        'families', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', f.id,
                'name', f.name,
                'created_at', f.created_at,
                'role', m.role,
                'display_name', m.display_name,
                'joined_at', m.created_at
            ) order by f.created_at, f.id)
            from public.family_members m
            join public.families f on f.id = m.family_id
            where m.user_id = v_uid
        ), '[]'::jsonb),

        'elders', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', e.id,
                'family_id', e.family_id,
                'name', e.name,
                'age', e.age,
                'show_radio_tile', e.show_radio_tile,
                'show_bank_tile', e.show_bank_tile,
                'show_whatsapp_tile', e.show_whatsapp_tile,
                'auto_speakerphone', e.auto_speakerphone,
                'block_unknown_callers', e.block_unknown_callers,
                'doctor_window_until', e.doctor_window_until,
                'device_linked', e.device_user_id is not null,
                'created_at', e.created_at
            ) order by e.family_id, e.created_at, e.id)
            from public.elders e
            where e.family_id = any (v_families)
        ), '[]'::jsonb),

        'contacts', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', c.id,
                'elder_id', c.elder_id,
                'name', c.name,
                'relation', c.relation,
                'phone', c.phone,
                'photo_url', c.photo_url,
                'sort_order', c.sort_order,
                'is_speed_dial', c.is_speed_dial,
                'auto_answer', c.auto_answer,
                'created_at', c.created_at
            ) order by c.elder_id, c.sort_order, c.id)
            from public.elder_contacts c
            where c.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'reminders', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', r.id,
                'elder_id', r.elder_id,
                'time_hm', r.time_hm,
                'title', r.title,
                'pillbox_photo_url', r.pillbox_photo_url,
                'family_voice_audio_url', r.family_voice_audio_url,
                'is_fasting_alert', r.is_fasting_alert,
                'confirmed_date', r.confirmed_date,
                'active', r.active,
                'fasting_date', r.fasting_date,
                'created_at', r.created_at
            ) order by r.elder_id, r.time_hm, r.id)
            from public.elder_reminders r
            where r.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'geofences', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', g.id,
                'elder_id', g.elder_id,
                'name', g.name,
                'kind', g.kind,
                'latitude', g.latitude,
                'longitude', g.longitude,
                'radius_m', g.radius_m,
                'created_at', g.created_at
            ) order by g.elder_id, g.name, g.id)
            from public.elder_geofences g
            where g.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'telemetry', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', t.elder_id,
                'battery_percent', t.battery_percent,
                'is_charging', t.is_charging,
                'in_quiet_mode', t.in_quiet_mode,
                'morning_checkin_date', t.morning_checkin_date,
                'latitude', t.latitude,
                'longitude', t.longitude,
                'accuracy_m', t.accuracy_m,
                'updated_at', t.updated_at
            ) order by t.elder_id)
            from public.elder_telemetry t
            where t.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'alert_messages', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', a.id,
                'elder_id', a.elder_id,
                'alerta_id', a.alerta_id,
                'nivel', a.nivel,
                'accion', a.accion,
                'destinatarios', a.destinatarios,
                'texto', a.texto,
                'certeza', a.certeza,
                'prioridad_csi', a.prioridad_csi,
                'fall', a.fall,
                'evidencia_origen', a.evidencia_origen,
                'occurred_at', a.occurred_at,
                'received_at', a.received_at,
                'acknowledged_at', a.acknowledged_at,
                'acknowledged_by', a.acknowledged_by,
                'resolved_at', a.resolved_at,
                'resolved_by', a.resolved_by
            ) order by a.occurred_at, a.id)
            from public.elder_alert_messages a
            where a.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'band_state', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', b.elder_id,
                'tag_id', b.tag_id,
                'room', b.room,
                'zone_state', b.zone_state,
                'band_battery', b.band_battery,
                'last_fall_at', b.last_fall_at,
                'last_fall_certainty', b.last_fall_certainty,
                'seq', b.seq,
                'updated_at', b.updated_at
            ) order by b.elder_id)
            from public.elder_band_state b
            where b.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'band_events', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', b.id,
                'elder_id', b.elder_id,
                'tag_id', b.tag_id,
                'kind', b.kind,
                'room', b.room,
                'zone_state', b.zone_state,
                'band_battery', b.band_battery,
                'fall_certainty', b.fall_certainty,
                'seq', b.seq,
                'source', b.source,
                'occurred_at', b.occurred_at,
                'received_at', b.received_at
            ) order by b.occurred_at, b.id)
            from public.elder_band_events b
            where b.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'tv_requests', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', t.id,
                'elder_id', t.elder_id,
                'kind', t.kind,
                'payload', t.payload,
                'status', t.status,
                'created_by', t.created_by,
                'created_at', t.created_at,
                'updated_at', t.updated_at,
                'processed_at', t.processed_at
            ) order by t.created_at, t.id)
            from public.elder_tv_requests t
            where t.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'bus_stops', coalesce((
            select jsonb_agg(jsonb_build_object(
                'elder_id', s.elder_id,
                'idparada', s.idparada,
                'descripcion', s.descripcion,
                'position', s.position,
                'created_at', s.created_at
            ) order by s.elder_id, s.position, s.idparada)
            from public.elder_bus_stops s
            where s.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),
        'events', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', ev.id,
                'elder_id', ev.elder_id,
                'title', ev.title,
                'place', ev.place,
                'event_date', ev.event_date,
                'event_time', ev.event_time,
                'repeat', ev.repeat,
                'remind_day_before', ev.remind_day_before,
                'remind_same_day', ev.remind_same_day,
                'lead_minutes', ev.lead_minutes,
                'version_at', ev.version_at,
                'active', ev.active,
                'schedule_changed_at', ev.schedule_changed_at,
                'created_at', ev.created_at,
                'updated_at', ev.updated_at
            ) order by ev.elder_id, ev.event_date, ev.id)
            from public.elder_events ev
            where ev.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'event_acks', coalesce((
            select jsonb_agg(jsonb_build_object(
                'event_id', ak.event_id,
                'occurrence_date', ak.occurrence_date,
                'elder_id', ak.elder_id,
                'day_before_at', ak.day_before_at,
                'same_day_at', ak.same_day_at,
                'spoken_at', ak.spoken_at,
                'seen_at', ak.seen_at,
                'confirmed_at', ak.confirmed_at,
                'confirm_method', ak.confirm_method,
                'event_version', ak.event_version,
                'phone_zone', ak.phone_zone,
                'updated_at', ak.updated_at
            ) order by ak.elder_id, ak.occurrence_date, ak.event_id)
            from public.elder_event_acks ak
            where ak.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb),

        'event_refusals', coalesce((
            select jsonb_agg(jsonb_build_object(
                'event_id', rf.event_id,
                'elder_id', rf.elder_id,
                'version_at', rf.version_at,
                'reason', rf.reason,
                'refused_at', rf.refused_at,
                'updated_at', rf.updated_at
            ) order by rf.elder_id, rf.event_id)
            from public.elder_event_refusals rf
            where rf.elder_id in (
                select e.id from public.elders e where e.family_id = any (v_families)
            )
        ), '[]'::jsonb)

    );
end;
$$;

comment on function public.lazarillo_export_my_data() is
    'Exporta en JSON los datos de las familias del usuario, agenda incluida (023). Sin tokens APNs, códigos de device, invite_code ni palabra secreta de familia. Borrar la cuenta Auth requiere service_role.';

revoke all on function public.lazarillo_export_my_data() from public;
revoke all on function public.lazarillo_export_my_data() from anon;
grant execute on function public.lazarillo_export_my_data() to authenticated;

-- PostgREST ve las tablas nuevas sin reiniciar.
notify pgrst, 'reload schema';
