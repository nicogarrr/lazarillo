-- ============================================================================
-- 019. elder_expired_notices — llamadas perdidas y mensajes que ya salieron de
--      sus pantallas (caducan a las 12-48 h, o 2 h después de verlos). El móvil
--      los sube; la app de la familia lista los últimos 7 días, para que un
--      mensaje de una clínica que ella no conoce no se pierda. Las filas de más
--      de 7 días se borran en cada subida y no se devuelven nunca. Máximo 60
--      por mayor. Solo quién y cuándo: nunca el número ni el texto del mensaje.
--
-- Como en 011: solo la familia autenticada lee y solo el dispositivo
-- asignado a ese mayor puede subir avisos. Sin acceso anon.
-- Se puede ejecutar más de una vez.
-- ============================================================================

create table if not exists public.elder_expired_notices (
    elder_id text not null references public.elders(id) on delete cascade,
    id text not null check (id ~ '^[A-Za-z0-9:._-]{1,80}$'),  -- id del aviso en el móvil
    kind text not null check (kind in ('call', 'sms')),
    sender text not null default '' check (char_length(sender) <= 60),  -- nombre de contacto tal
                                                 -- cual lo ve ella, si no 'número desconocido'
    phone text not null default '',              -- siempre vacío, como body
    body text not null default '',               -- siempre '' (ver el trigger); se guarda la
                                                 -- columna para no rechazar móviles antiguos
    known boolean not null default false,        -- el remitente es uno de sus contactos
    call_count int not null default 1 check (call_count between 1 and 99),
    happened_at timestamptz not null,
    seen_at timestamptz,                         -- cuándo lo abrió en su móvil
    expired_at timestamptz not null,
    uploaded_at timestamptz not null default now(),
    primary key (elder_id, id)
);
create index if not exists elder_expired_notices_elder_expired
    on public.elder_expired_notices (elder_id, expired_at desc);
alter table public.elder_expired_notices enable row level security;

-- Antes de guardar una fila:
-- * Una fila que caducó hace más de 7 días se salta, no se rechaza: el móvil manda todos sus
--   avisos pendientes en una petición, y una fila rechazada rechazaría el lote entero.
-- * Horas por delante del reloj de la nube (un móvil con la hora adelantada) pasan a ser el
--   ahora de la nube, por la misma razón.
-- * El texto del mensaje no se guarda nunca, mande lo que mande el móvil. Quién y cuándo, solo.
-- * Quien no está en sus contactos es solo 'número desconocido', nunca su número ni el nombre
--   que traía el SMS.
create or replace function public.elder_expired_notices_scrub()
returns trigger
language plpgsql
as $$
begin
    if new.expired_at < now() - interval '7 days' then
        return null;
    end if;
    new.expired_at := least(new.expired_at, now());
    new.happened_at := least(new.happened_at, new.expired_at);
    if new.seen_at is not null then
        new.seen_at := least(new.seen_at, new.expired_at);
    end if;
    new.body := '';
    new.phone := '';
    if not new.known then
        new.sender := 'número desconocido';
    end if;
    new.uploaded_at := now();
    return new;
end;
$$;

drop trigger if exists elder_expired_notices_scrub on public.elder_expired_notices;
create trigger elder_expired_notices_scrub
    before insert or update on public.elder_expired_notices
    for each row execute function public.elder_expired_notices_scrub();

alter table public.elder_expired_notices drop constraint if exists elder_expired_notices_no_body;
alter table public.elder_expired_notices add constraint elder_expired_notices_no_body check (body = '' and phone = '');
alter table public.elder_expired_notices drop constraint if exists elder_expired_notices_unknown_hidden;
alter table public.elder_expired_notices add constraint elder_expired_notices_unknown_hidden
    check (known or (sender = 'número desconocido' and phone = ''));

-- Cada subida borra las filas que caducaron hace más de 7 días y deja las 60 más nuevas.
create or replace function public.elder_expired_notices_prune()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    delete from public.elder_expired_notices where expired_at < now() - interval '7 days';
    delete from public.elder_expired_notices n
    using (select elder_id, id,
                  row_number() over (partition by elder_id order by expired_at desc, id) as rn
           from public.elder_expired_notices) r
    where n.elder_id = r.elder_id and n.id = r.id and r.rn > 60;
    return null;
end;
$$;
revoke all on function public.elder_expired_notices_prune() from public;

drop trigger if exists elder_expired_notices_prune on public.elder_expired_notices;
create trigger elder_expired_notices_prune
    after insert or update on public.elder_expired_notices
    for each statement execute function public.elder_expired_notices_prune();

-- Lectura de la propia familia; subida solo desde el móvil asignado.
drop policy if exists pilot_expired_notices_select on public.elder_expired_notices;
drop policy if exists pilot_expired_notices_insert on public.elder_expired_notices;
drop policy if exists pilot_expired_notices_update on public.elder_expired_notices;
drop policy if exists pilot_expired_notices_delete on public.elder_expired_notices;
drop policy if exists rls_expired_notices_select on public.elder_expired_notices;
create policy rls_expired_notices_select on public.elder_expired_notices
    for select to authenticated
    using (expired_at >= now() - interval '7 days' and (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    ));

drop policy if exists rls_expired_notices_insert on public.elder_expired_notices;
create policy rls_expired_notices_insert on public.elder_expired_notices
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_expired_notices_update on public.elder_expired_notices;
create policy rls_expired_notices_update on public.elder_expired_notices
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

revoke all on public.elder_expired_notices from public, anon, authenticated;
grant select, insert, update on public.elder_expired_notices to authenticated;
notify pgrst, 'reload schema';
