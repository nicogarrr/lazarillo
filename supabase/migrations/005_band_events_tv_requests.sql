-- ============================================================================
-- 005 — Esquema de eventos de pulsera (Lazarillo) + cola elder_tv_requests
--
-- Encaja con los contratos del repo lazarillo (Indoor-UWB):
--   * Zonas: ids del plan de zonas (zones_plan.py, p. ej. 'dormitorio',
--     'salon', 'bano', 'cocina') o 'UNKNOWN' (UNKNOWN_ZONE de
--     lazarillo_topics.py) cuando el tag no tiene fix válido.
--   * Identidad por tag_id (uwb/tag/<id>/...); NUNCA se adivina persona.
--   * Caídas: fall='NOT_INFERRED' por defecto. Ni este esquema ni el móvil
--     infieren caídas: solo registran lo que la fuente (baseline UWB del
--     hub) afirmó, con su certeza CANDIDATO/OBSERVADO (alerts/policy.py).
--   * Dato ausente = NULL, nunca un 0 inventado (contrato IMU: una batería
--     no recibida es NULL, no 0%).
--
-- Tablas:
--   elder_band_state   1 fila por mayor: última habitación/zona, estado del
--                      fix, batería de la pulsera y última caída registrada.
--   elder_band_events  log append-only de eventos de la pulsera; un trigger
--                      mantiene elder_band_state (los eventos viejos no
--                      retroceden el estado).
--   elder_tv_requests  cola de peticiones para el módulo tele del mayor
--                      (mensajes, fotos, avisos) creadas por la familia.
--
-- RLS (misma base que 004): la familia lee lo suyo; solo el device escribe
-- telemetría/eventos; la familia crea peticiones de tele y el device las
-- consume. Idempotente. Ensayado en Postgres local (test_005_band.sql).
-- ============================================================================

-- 1. Estado actual de la pulsera por mayor -----------------------------------
create table if not exists public.elder_band_state (
    elder_id text primary key references public.elders(id) on delete cascade,
    tag_id integer,
    room text not null default 'UNKNOWN',        -- id de zona del plan o 'UNKNOWN'
    zone_state text not null default 'unknown'
        check (zone_state in ('ok', 'no_fix', 'unknown', 'offline')),
    band_battery integer check (band_battery between 0 and 100),  -- NULL = no recibido
    last_fall_at timestamptz,
    last_fall_certainty text not null default 'NOT_INFERRED'
        check (last_fall_certainty in ('NOT_INFERRED', 'CANDIDATO', 'OBSERVADO')),
    seq bigint,
    updated_at timestamptz not null default now()
);

-- 2. Log de eventos de la pulsera --------------------------------------------
create table if not exists public.elder_band_events (
    id bigint generated always as identity primary key,
    elder_id text not null references public.elders(id) on delete cascade,
    tag_id integer,
    kind text not null
        check (kind in ('state', 'zone_change', 'battery', 'fall', 'button', 'offline')),
    room text,              -- id de zona o 'UNKNOWN'; NULL = el evento no informa
    zone_state text check (zone_state is null or zone_state in ('ok', 'no_fix', 'unknown', 'offline')),
    band_battery integer check (band_battery between 0 and 100),
    fall_certainty text not null default 'NOT_INFERRED'
        check (fall_certainty in ('NOT_INFERRED', 'CANDIDATO', 'OBSERVADO')),
    seq bigint,
    source text not null default 'bridge-sim',  -- 'bridge-sim' hoy; 'bridge' con hub real
    occurred_at timestamptz not null,
    received_at timestamptz not null default now()
);
create index if not exists elder_band_events_elder_time
    on public.elder_band_events (elder_id, occurred_at desc);

-- 3. Trigger: cada evento actualiza el estado (sin retroceder con eventos
--    viejos y sin pisar datos con NULLs).
create or replace function public.lazarillo_band_event_apply()
returns trigger
language plpgsql
as $$
begin
    insert into public.elder_band_state as s
        (elder_id, tag_id, room, zone_state, band_battery,
         last_fall_at, last_fall_certainty, seq, updated_at)
    values
        (new.elder_id, new.tag_id,
         coalesce(new.room, 'UNKNOWN'),
         coalesce(new.zone_state, 'unknown'),
         new.band_battery,
         case when new.kind = 'fall' then new.occurred_at end,
         case when new.kind = 'fall' then new.fall_certainty else 'NOT_INFERRED' end,
         new.seq, new.occurred_at)
    on conflict (elder_id) do update set
        tag_id = coalesce(excluded.tag_id, s.tag_id),
        room = coalesce(new.room, s.room),
        zone_state = coalesce(new.zone_state, s.zone_state),
        band_battery = coalesce(new.band_battery, s.band_battery),
        last_fall_at = case when new.kind = 'fall'
                            then new.occurred_at else s.last_fall_at end,
        last_fall_certainty = case when new.kind = 'fall'
                                   then new.fall_certainty else s.last_fall_certainty end,
        seq = greatest(coalesce(new.seq, 0), coalesce(s.seq, 0)),
        updated_at = new.occurred_at
    where new.occurred_at >= s.updated_at;
    return new;
end;
$$;

drop trigger if exists elder_band_events_apply on public.elder_band_events;
create trigger elder_band_events_apply
    after insert on public.elder_band_events
    for each row execute function public.lazarillo_band_event_apply();

-- 4. Cola de peticiones para el módulo tele ----------------------------------
create table if not exists public.elder_tv_requests (
    id uuid primary key default gen_random_uuid(),
    elder_id text not null references public.elders(id) on delete cascade,
    kind text not null
        check (kind in ('message', 'photo', 'alert_card', 'call_suggested')),
    payload jsonb not null default '{}',
    status text not null default 'pending'
        check (status in ('pending', 'sent', 'done', 'expired', 'cancelled')),
    created_by uuid,          -- family_members.user_id de quien la pidió
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    processed_at timestamptz
);
create index if not exists elder_tv_requests_elder_status
    on public.elder_tv_requests (elder_id, status, created_at);

drop trigger if exists elder_tv_requests_touch on public.elder_tv_requests;
create trigger elder_tv_requests_touch
    before update on public.elder_tv_requests
    for each row execute function public.lazarillo_touch_updated_at();

-- 5. RLS ----------------------------------------------------------------------
alter table public.elder_band_state enable row level security;
alter table public.elder_band_events enable row level security;
alter table public.elder_tv_requests enable row level security;

-- elder_band_state: lectura familia; escritura solo el device de esa familia.
drop policy if exists rls_band_state_select on public.elder_band_state;
create policy rls_band_state_select on public.elder_band_state
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_band_state_insert on public.elder_band_state;
create policy rls_band_state_insert on public.elder_band_state
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'device');

drop policy if exists rls_band_state_update on public.elder_band_state;
create policy rls_band_state_update on public.elder_band_state
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'device')
    with check (public.lazarillo_elder_role(elder_id) = 'device');

-- elder_band_events: lectura familia; solo el device los inserta; append-only
-- (sin update ni delete por API).
drop policy if exists rls_band_events_select on public.elder_band_events;
create policy rls_band_events_select on public.elder_band_events
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_band_events_insert on public.elder_band_events;
create policy rls_band_events_insert on public.elder_band_events
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'device');

-- elder_tv_requests: la familia las crea y las ve; el device lee su cola y
-- cambia el estado (sent/done); admin puede cancelar; sin delete por API.
drop policy if exists rls_tv_select on public.elder_tv_requests;
create policy rls_tv_select on public.elder_tv_requests
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_tv_insert on public.elder_tv_requests;
create policy rls_tv_insert on public.elder_tv_requests
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) in ('admin', 'viewer'));

drop policy if exists rls_tv_update on public.elder_tv_requests;
create policy rls_tv_update on public.elder_tv_requests
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) in ('admin', 'device'))
    with check (public.lazarillo_elder_role(elder_id) in ('admin', 'device'));

-- 6. Privilegios ---------------------------------------------------------------
revoke all on public.elder_band_state from anon;
revoke all on public.elder_band_events from anon;
revoke all on public.elder_tv_requests from anon;

grant select, insert, update on public.elder_band_state to authenticated;
grant select, insert on public.elder_band_events to authenticated;
grant select, insert, update on public.elder_tv_requests to authenticated;
