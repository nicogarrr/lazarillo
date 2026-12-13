-- 023: agenda del mayor — citas, cumpleaños y visitas (AbueloOS v0.3.0,
-- htsecurity/movil-abuelos 0f4425b, MIT; ver NOTICE). Upstream era su 014
-- con firma HMAC y clave anon como contraseña familiar; aquí se reescribe
-- al modelo Lazarillo: Supabase Auth + RLS multifamilia (004) y device
-- claim (010). Sin grants para anon: quien no es de la familia no lee
-- títulos ni lugares (pueden ser datos de salud).
--
-- Hora de pared sin zona (como un calendario de papel): event_date +
-- time_hm locales del mayor. Avisos la víspera y el mismo día; la mayor
-- confirma en su móvil (ack del device) y si no, la familia lo ve.
-- Texto sin enlaces ni teléfonos (misma regla que AgendaRules en el móvil).
-- Borrado suave con tombstone (deleted_at) para que el móvil se entere.
--
-- PostgreSQL plano. Segura de ejecutar más de una vez.

create table if not exists public.elder_events (
    id uuid primary key default gen_random_uuid(),
    elder_id text not null references public.elders(id) on delete cascade,
    kind text not null default 'cita' check (kind in ('cita', 'cumpleanos', 'visita')),
    title text not null check (char_length(btrim(title)) between 1 and 80),
    place text not null default '' check (char_length(place) <= 80),
    event_date date not null,
    time_hm text not null default '' check (time_hm = '' or time_hm ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
    acked_at timestamptz,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (title !~* '(https?://|www\.|[a-z0-9-]+\.(com|es|net|org|info|io|xyz|top)\b)'),
    check (place !~* '(https?://|www\.|[a-z0-9-]+\.(com|es|net|org|info|io|xyz|top)\b)'),
    check ((title || ' ' || place) !~ '(\+?[0-9][[:space:].-]?){7,}[0-9]')
);

create index if not exists elder_events_elder_date_idx
    on public.elder_events (elder_id, event_date)
    where deleted_at is null;

alter table public.elder_events enable row level security;

drop policy if exists rls_events_select on public.elder_events;
create policy rls_events_select on public.elder_events
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_events_insert on public.elder_events;
create policy rls_events_insert on public.elder_events
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

-- Admin edita/borra (tombstone); el device solo actualiza su agenda
-- (acked_at al confirmar por voz o toque).
drop policy if exists rls_events_update on public.elder_events;
create policy rls_events_update on public.elder_events
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) in ('admin', 'device'))
    with check (public.lazarillo_elder_role(elder_id) in ('admin', 'device'));

drop policy if exists rls_events_delete on public.elder_events;
create policy rls_events_delete on public.elder_events
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

revoke all on public.elder_events from anon;
revoke all on public.elder_events from public;
grant select, insert, update, delete on public.elder_events to authenticated;

notify pgrst, 'reload schema';
