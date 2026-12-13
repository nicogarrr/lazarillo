-- ============================================================================
-- 022 — Canal de aviso real (tras flag): confirmaciones de la familia y
--       escalado con vencimientos reclamables.
--
-- Diseno completo en docs/CANAL-AVISO-REAL.md. Esta migracion NO enciende
-- ningun canal: solo deja el estado que el canal necesita cuando el piloto
-- lo autorice (flag PUSH_REAL_CHANNEL en push-dispatch, apagado por defecto).
--
--   * elder_alert_confirmations: lo que la familia confirma sobre un aviso
--     ("voy", "llamo", "no_puedo", "resuelto"). Es la senal que detiene o
--     acelera el escalado (politica pura en _shared/escalation.ts).
--   * elder_alert_messages gana escalation_step / next_escalation_at /
--     last_escalated_at para que un proceso de servidor reclame los avisos
--     vencidos sin duplicar envios (FOR UPDATE SKIP LOCKED).
--   * lazarillo_confirm_alert(): solo admin/viewer de la familia; "voy" y
--     "llamo" tambien acusan el aviso; "resuelto" lo resuelve.
--   * lazarillo_claim_due_escalations(): solo servidor (service_role si el
--     rol existe; en el banco local no existe y no se concede a nadie).
--     Devuelve los avisos vencidos sin resolver y sin confirmacion que los
--     detenga, y les mueve el vencimiento para que no se reclamen dos veces.
--
-- Idempotente. Ensayo: supabase/tests/test_022_escalation.sql.
-- ============================================================================

-- 1. Confirmaciones de la familia -------------------------------------------
create table if not exists public.elder_alert_confirmations (
    id bigint generated always as identity primary key,
    message_id bigint not null
        references public.elder_alert_messages(id) on delete cascade,
    elder_id text not null references public.elders(id) on delete cascade,
    user_id uuid not null,
    kind text not null check (kind in ('voy', 'llamo', 'no_puedo', 'resuelto')),
    created_at timestamptz not null default now(),
    unique (message_id, user_id, kind)
);
create index if not exists elder_alert_confirmations_message
    on public.elder_alert_confirmations (message_id, created_at);
create index if not exists elder_alert_confirmations_elder
    on public.elder_alert_confirmations (elder_id, created_at desc);

comment on table public.elder_alert_confirmations is
    'Confirmaciones de la familia sobre un aviso (voy/llamo/no_puedo/resuelto). Detienen o aceleran el escalado; ver docs/CANAL-AVISO-REAL.md.';

revoke all on public.elder_alert_confirmations from anon;
grant select on public.elder_alert_confirmations to authenticated;
-- Sin insert/update/delete por API: se escribe solo via lazarillo_confirm_alert().

alter table public.elder_alert_confirmations enable row level security;
drop policy if exists rls_alert_confirmations_select
    on public.elder_alert_confirmations;
create policy rls_alert_confirmations_select
    on public.elder_alert_confirmations
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

-- 2. Estado de escalado en el aviso ------------------------------------------
alter table public.elder_alert_messages
    add column if not exists escalation_step int not null default 0,
    add column if not exists next_escalation_at timestamptz,
    add column if not exists last_escalated_at timestamptz;

comment on column public.elder_alert_messages.escalation_step is
    'Pasos de escalado ya ejecutados (0 = ninguno). Politica en _shared/escalation.ts.';
comment on column public.elder_alert_messages.next_escalation_at is
    'Cuando toca el siguiente paso de escalado; null = sin escalado pendiente.';

create index if not exists elder_alert_messages_escalation_due
    on public.elder_alert_messages (next_escalation_at)
    where next_escalation_at is not null and resolved_at is null;

-- 3. Confirmar un aviso (familia) --------------------------------------------
create or replace function public.lazarillo_confirm_alert(
    p_message_id bigint,
    p_kind text
)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_elder text;
    v_role text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if p_kind not in ('voy', 'llamo', 'no_puedo', 'resuelto') then
        raise exception 'confirmacion no valida';
    end if;

    select m.elder_id into v_elder
    from public.elder_alert_messages m
    where m.id = p_message_id;

    if v_elder is null then
        raise exception 'no se pudo confirmar el aviso';
    end if;

    v_role := public.lazarillo_elder_role(v_elder);
    if v_role is null or v_role not in ('admin', 'viewer') then
        raise exception 'no se pudo confirmar el aviso';
    end if;

    insert into public.elder_alert_confirmations
        (message_id, elder_id, user_id, kind)
    values (p_message_id, v_elder, auth.uid(), p_kind)
    on conflict (message_id, user_id, kind) do nothing;

    -- "voy"/"llamo" acusan y detienen el escalado; "resuelto" resuelve;
    -- "no_puedo" adelanta el vencimiento a ahora para que el siguiente
    -- paso se reclame en la proxima pasada del servidor.
    update public.elder_alert_messages m
    set acknowledged_at = case when p_kind in ('voy', 'llamo', 'resuelto')
                               then coalesce(m.acknowledged_at, now())
                               else m.acknowledged_at end,
        acknowledged_by = case when p_kind in ('voy', 'llamo', 'resuelto')
                               then coalesce(m.acknowledged_by, auth.uid())
                               else m.acknowledged_by end,
        resolved_at = case when p_kind = 'resuelto'
                           then coalesce(m.resolved_at, now())
                           else m.resolved_at end,
        resolved_by = case when p_kind = 'resuelto'
                           then coalesce(m.resolved_by, auth.uid())
                           else m.resolved_by end,
        next_escalation_at = case
            when p_kind in ('voy', 'llamo', 'resuelto') then null
            when p_kind = 'no_puedo' then now()
            else m.next_escalation_at end
    where m.id = p_message_id;
end;
$$;

comment on function public.lazarillo_confirm_alert(bigint, text) is
    'Confirma voy/llamo/no_puedo/resuelto sobre un aviso. Solo admin/viewer de la familia; error generico para el resto.';

revoke all on function public.lazarillo_confirm_alert(bigint, text) from public;
revoke all on function public.lazarillo_confirm_alert(bigint, text) from anon;
grant execute on function public.lazarillo_confirm_alert(bigint, text)
    to authenticated;

-- 4. Reclamar escalados vencidos (solo servidor) ------------------------------
-- Devuelve hasta p_limit avisos con vencimiento cumplido, sin resolver y
-- sin confirmacion que los detenga (voy/llamo/resuelto). Al reclamarlos les
-- pone un vencimiento provisional de +15 min: si el proceso muere antes de
-- enviar, el aviso vuelve a ser reclamable; si envia, el proceso fija el
-- siguiente vencimiento segun la politica (o null al agotarse).
-- Drop + create (no create or replace): la 028 amplia el tipo de retorno
-- con escalation_attempts y reaplicar la cadena en orden debe poder
-- recrear esta version sin chocar con la de la 028.
drop function if exists public.lazarillo_claim_due_escalations(int);
create function public.lazarillo_claim_due_escalations(
    p_limit int default 50
)
returns table (
    message_id bigint,
    elder_id text,
    alerta_id text,
    nivel text,
    accion text,
    texto text,
    occurred_at timestamptz,
    escalation_step int,
    acknowledged boolean,
    confirmations text[]
)
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    return query
    with due as (
        select m.id
        from public.elder_alert_messages m
        where m.next_escalation_at is not null
          and m.next_escalation_at <= now()
          and m.resolved_at is null
          and not exists (
              select 1 from public.elder_alert_confirmations c
              where c.message_id = m.id
                and c.kind in ('voy', 'llamo', 'resuelto')
          )
        order by m.next_escalation_at
        limit greatest(1, least(coalesce(p_limit, 50), 200))
        for update skip locked
    ), claimed as (
        update public.elder_alert_messages m
        set next_escalation_at = now() + interval '15 minutes',
            last_escalated_at = now()
        from due
        where m.id = due.id
        returning m.*
    )
    select c.id, c.elder_id, c.alerta_id, c.nivel, c.accion, c.texto,
           c.occurred_at, c.escalation_step,
           c.acknowledged_at is not null,
           coalesce(
               (select array_agg(cf.kind order by cf.created_at)
                from public.elder_alert_confirmations cf
                where cf.message_id = c.id),
               '{}'::text[])
    from claimed c;
end;
$$;

comment on function public.lazarillo_claim_due_escalations(int) is
    'Reclama avisos con escalado vencido (solo servidor/service_role). SKIP LOCKED: dos procesos no reclaman el mismo aviso.';

revoke all on function public.lazarillo_claim_due_escalations(int) from public;
revoke all on function public.lazarillo_claim_due_escalations(int) from anon;
revoke all on function public.lazarillo_claim_due_escalations(int)
    from authenticated;
-- En Supabase real el rol service_role existe; en el banco local no.
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_claim_due_escalations(int) to service_role';
    end if;
end $$;
