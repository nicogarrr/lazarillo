-- ============================================================================
-- 028 — Registro de tokens push (FCM/APNs) y cierre del claim de escalado.
--
-- Huecos que quedaban tras 022/024/025 (docs/CANAL-AVISO-REAL.md):
--   * Las apps no tenian donde registrar un token FCM: solo existian las
--     columnas apns_* de family_members (001) y su RPC de escritura (024),
--     sin ningun llamador en Android/iOS y con un solo token por familia
--     (un segundo movil del mismo familiar pisaba al primero).
--   * El claim de la 022 reclamaba avisos vencidos, pero nadie podia
--     completar ni fallar un paso: sin eso, un proceso en bucle no puede
--     avanzar el escalado, reintentar con backoff ni aparcar en
--     dead-letter un aviso que siempre falla.
--
-- Cierre, todo tras el flag existente (PUSH_REAL_CHANNEL apagado por
-- defecto en las Edge Functions; las apps tampoco registran hasta
-- encender su flag, ver PushTokenCore):
--   * family_push_tokens: un token por (usuario, proveedor, token). Sin
--     acceso directo por API (ni anon ni authenticated): se escribe con
--     lazarillo_register_push_token() (solo los propios), se borra con
--     lazarillo_unregister_push_token() y lo lee push-dispatch con
--     service_role. Los apns_* heredados se copian aqui; la columna
--     sigue existiendo y push-dispatch une ambas fuentes sin duplicar.
--   * elder_alert_messages gana escalation_attempts / _last_error /
--     _dead_at. El claim (misma firma, +attempts en la salida) ya no
--     reclama avisos en dead-letter.
--   * lazarillo_complete_escalation() y lazarillo_fail_escalation()
--     (solo service_role): el worker fija el siguiente paso/vencimiento
--     tras enviar, o registra el fallo con reintento acotado; al llegar
--     al maximo de intentos el aviso queda en dead-letter (next null,
--     dead_at puesto) en vez de reintentarse para siempre.
--   * Al borrar la ultima membresia de un usuario (GDPR 015) sus tokens
--     se borran con el: un token es una credencial de envio, no un dato
--     exportable (mismo criterio que la exportacion de la 015).
-- Idempotente. Ensayo: supabase/tests/test_028_push_tokens_escalation.sql
-- (Postgres local; no contra un Supabase real).
-- ============================================================================

-- 1. Tokens push por usuario y dispositivo ----------------------------------
create table if not exists public.family_push_tokens (
    id bigint generated always as identity primary key,
    user_id uuid not null,
    provider text not null check (provider in ('fcm', 'apns', 'apns_voip')),
    platform text not null default 'unknown'
        check (platform in ('android', 'ios', 'unknown')),
    token text not null check (length(token) between 20 and 1024),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, provider, token)
);
create index if not exists family_push_tokens_user
    on public.family_push_tokens (user_id, provider);

comment on table public.family_push_tokens is
    'Tokens FCM/APNs de los moviles de la familia. Sin acceso por API: RPC definer para los propios y service_role para push-dispatch. Ver docs/CANAL-AVISO-REAL.md.';

-- Nadie lee ni escribe la tabla por API: un token ajeno es una credencial
-- de envio a ese movil. RLS activada sin politicas = denegado para
-- authenticated; service_role (push-dispatch) la salta en Supabase real.
revoke all on public.family_push_tokens from anon;
revoke all on public.family_push_tokens from authenticated;
alter table public.family_push_tokens enable row level security;

do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant select, delete on public.family_push_tokens to service_role';
    end if;
end $$;

-- Copia de los tokens APNs heredados (001/024). Solo los que tienen forma
-- de token; un valor corto o raro no se convierte en destino de envio.
insert into public.family_push_tokens (user_id, provider, platform, token)
select distinct m.user_id, 'apns', 'ios', lower(trim(m.apns_push_token))
from public.family_members m
where m.apns_push_token is not null
  and length(trim(m.apns_push_token)) between 32 and 512
  and trim(m.apns_push_token) ~ '^[0-9a-fA-F]+$'
on conflict (user_id, provider, token) do nothing;

insert into public.family_push_tokens (user_id, provider, platform, token)
select distinct m.user_id, 'apns_voip', 'ios', lower(trim(m.apns_voip_token))
from public.family_members m
where m.apns_voip_token is not null
  and length(trim(m.apns_voip_token)) between 32 and 512
  and trim(m.apns_voip_token) ~ '^[0-9a-fA-F]+$'
on conflict (user_id, provider, token) do nothing;

-- 2. Registrar / borrar / listar los tokens propios --------------------------
-- Validacion fail-closed por proveedor: FCM es [A-Za-z0-9:_-] y APNs es
-- hex. Registrar el mismo token dos veces solo refresca updated_at
-- (rotacion y reinstalacion no duplican). Tope de 10 por proveedor: al
-- pasarlo se borran los mas antiguos, para que una cuenta no acumule
-- destinos sin limite.
create or replace function public.lazarillo_register_push_token(
    p_provider text,
    p_token text,
    p_platform text default 'unknown'
)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_token text := trim(coalesce(p_token, ''));
    v_platform text := lower(trim(coalesce(p_platform, 'unknown')));
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if p_provider not in ('fcm', 'apns', 'apns_voip') then
        raise exception 'proveedor de push no valido';
    end if;
    if v_platform not in ('android', 'ios', 'unknown') then
        raise exception 'plataforma no valida';
    end if;
    if p_provider = 'fcm' then
        if length(v_token) not between 20 and 1024
           or v_token !~ '^[A-Za-z0-9:_-]+$' then
            raise exception 'token de push no valido';
        end if;
    else
        if length(v_token) not between 32 and 512
           or v_token !~ '^[0-9a-fA-F]+$' then
            raise exception 'token de push no valido';
        end if;
        v_token := lower(v_token);
    end if;

    insert into public.family_push_tokens (user_id, provider, platform, token)
    values (auth.uid(), p_provider, v_platform, v_token)
    on conflict (user_id, provider, token) do update
        set platform = excluded.platform,
            updated_at = now();

    delete from public.family_push_tokens t
    where t.user_id = auth.uid()
      and t.provider = p_provider
      and t.id not in (
          select k.id from public.family_push_tokens k
          where k.user_id = auth.uid() and k.provider = p_provider
          order by k.updated_at desc, k.id desc
          limit 10
      );
end;
$$;

comment on function public.lazarillo_register_push_token(text, text, text) is
    'Registra el token FCM/APNs del propio usuario (idempotente, tope 10 por proveedor). Las apps solo llaman con su flag de registro encendido.';

revoke all on function public.lazarillo_register_push_token(text, text, text) from public;
revoke all on function public.lazarillo_register_push_token(text, text, text) from anon;
grant execute on function public.lazarillo_register_push_token(text, text, text)
    to authenticated;

create or replace function public.lazarillo_unregister_push_token(
    p_provider text,
    p_token text
)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if p_provider not in ('fcm', 'apns', 'apns_voip') then
        raise exception 'proveedor de push no valido';
    end if;
    delete from public.family_push_tokens
    where user_id = auth.uid()
      and provider = p_provider
      and token = case when p_provider = 'fcm'
                       then trim(coalesce(p_token, ''))
                       else lower(trim(coalesce(p_token, ''))) end;
end;
$$;

comment on function public.lazarillo_unregister_push_token(text, text) is
    'Borra un token push propio (cierre de sesion o rotacion). Borrar uno ajeno o inexistente no hace nada.';

revoke all on function public.lazarillo_unregister_push_token(text, text) from public;
revoke all on function public.lazarillo_unregister_push_token(text, text) from anon;
grant execute on function public.lazarillo_unregister_push_token(text, text)
    to authenticated;

-- Estado sin credenciales: proveedor/plataforma/fecha, nunca el token.
create or replace function public.lazarillo_my_push_tokens()
returns table (provider text, platform text, updated_at timestamptz)
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    return query
    select t.provider, t.platform, t.updated_at
    from public.family_push_tokens t
    where t.user_id = auth.uid()
    order by t.provider, t.updated_at desc;
end;
$$;

comment on function public.lazarillo_my_push_tokens() is
    'Tokens push propios sin el valor del token (solo proveedor, plataforma y fecha).';

revoke all on function public.lazarillo_my_push_tokens() from public;
revoke all on function public.lazarillo_my_push_tokens() from anon;
grant execute on function public.lazarillo_my_push_tokens() to authenticated;

-- 3. GDPR: sin membresias no quedan tokens -----------------------------------
-- lazarillo_delete_my_data (015) borra las membresias; si era la ultima,
-- los tokens del usuario se borran en la misma transaccion. Salir de una
-- familia conservando otra no borra nada: el destino lo decide la
-- membresia al enviar, no el registro.
create or replace function public.lazarillo_push_tokens_membership_gone()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if not exists (
        select 1 from public.family_members m where m.user_id = old.user_id
    ) then
        delete from public.family_push_tokens where user_id = old.user_id;
    end if;
    return null;
end;
$$;

revoke all on function public.lazarillo_push_tokens_membership_gone() from public;
revoke all on function public.lazarillo_push_tokens_membership_gone() from anon;
revoke all on function public.lazarillo_push_tokens_membership_gone()
    from authenticated;

drop trigger if exists lazarillo_push_tokens_membership_gone
    on public.family_members;
create trigger lazarillo_push_tokens_membership_gone
    after delete on public.family_members
    for each row execute function public.lazarillo_push_tokens_membership_gone();

-- 4. Intentos y dead-letter del escalado --------------------------------------
alter table public.elder_alert_messages
    add column if not exists escalation_attempts int not null default 0,
    add column if not exists escalation_last_error text,
    add column if not exists escalation_dead_at timestamptz;

comment on column public.elder_alert_messages.escalation_attempts is
    'Fallos de envio del paso de escalado actual. Se reinicia al completar un paso.';
comment on column public.elder_alert_messages.escalation_dead_at is
    'Dead-letter: el escalado dejo de reintentarse tras agotar intentos. Requiere mirada humana; el aviso sigue visible en la app.';

-- 5. Claim v2: igual que la 022, sin dead-letter y con intentos --------------
-- Cambia el tipo de retorno (columna nueva), asi que hay que recrear.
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
    confirmations text[],
    escalation_attempts int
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
          and m.escalation_dead_at is null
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
               '{}'::text[]),
           c.escalation_attempts
    from claimed c;
end;
$$;

comment on function public.lazarillo_claim_due_escalations(int) is
    'Reclama avisos con escalado vencido (solo servidor/service_role). SKIP LOCKED, sin dead-letter; el worker completa o falla cada paso (028).';

revoke all on function public.lazarillo_claim_due_escalations(int) from public;
revoke all on function public.lazarillo_claim_due_escalations(int) from anon;
revoke all on function public.lazarillo_claim_due_escalations(int)
    from authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_claim_due_escalations(int) to service_role';
    end if;
end $$;

-- 6. Completar / fallar un paso (solo servidor) --------------------------------
-- Completar: el paso queda ejecutado y se fija el siguiente vencimiento
-- (null = escalado terminado). Si mientras se enviaba alguien confirmo
-- voy/llamo/resuelto, el vencimiento queda a null aunque el worker pida
-- otro paso: la confirmacion manda sobre el envio en vuelo.
create or replace function public.lazarillo_complete_escalation(
    p_message_id bigint,
    p_next_step int,
    p_next_in_minutes int
)
returns boolean
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_rows int;
begin
    update public.elder_alert_messages m
    set escalation_step = greatest(m.escalation_step,
                                   least(greatest(coalesce(p_next_step, 0), 0), 20)),
        escalation_attempts = 0,
        escalation_last_error = null,
        escalation_dead_at = null,
        last_escalated_at = now(),
        next_escalation_at = case
            when m.resolved_at is not null then null
            when exists (
                select 1 from public.elder_alert_confirmations c
                where c.message_id = m.id
                  and c.kind in ('voy', 'llamo', 'resuelto')
            ) then null
            when p_next_in_minutes is null then null
            else now() + make_interval(
                mins => least(greatest(p_next_in_minutes, 0), 10080))
            end
    where m.id = p_message_id;
    get diagnostics v_rows = row_count;
    return v_rows > 0;
end;
$$;

comment on function public.lazarillo_complete_escalation(bigint, int, int) is
    'Cierra un paso de escalado enviado (solo service_role): paso, intentos a cero y siguiente vencimiento o null. Una confirmacion voy/llamo/resuelto lo detiene aunque llegue tarde.';

revoke all on function public.lazarillo_complete_escalation(bigint, int, int) from public;
revoke all on function public.lazarillo_complete_escalation(bigint, int, int) from anon;
revoke all on function public.lazarillo_complete_escalation(bigint, int, int)
    from authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_complete_escalation(bigint, int, int) to service_role';
    end if;
end $$;

-- Fallar: suma un intento, guarda un codigo de error corto (nunca texto
-- del aviso ni tokens) y reprograma con el backoff que pide el worker.
-- Al llegar al maximo, dead-letter: no se reclama mas y queda marcado
-- para mirada humana. Resuelto o confirmado mientras tanto: se detiene
-- sin marcar dead-letter, porque ya no hace falta.
create or replace function public.lazarillo_fail_escalation(
    p_message_id bigint,
    p_error text,
    p_retry_in_minutes int,
    p_max_attempts int default 5
)
returns table (attempts int, dead boolean)
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_error text := left(
        regexp_replace(coalesce(p_error, ''), '[^a-z0-9_:\-]', '', 'g'), 64);
    v_retry int := least(greatest(coalesce(p_retry_in_minutes, 5), 1), 1440);
    v_max int := least(greatest(coalesce(p_max_attempts, 5), 1), 10);
begin
    if v_error = '' then
        v_error := 'dispatch_error';
    end if;
    return query
    update public.elder_alert_messages m
    set escalation_attempts = m.escalation_attempts + 1,
        escalation_last_error = v_error,
        escalation_dead_at = case
            when m.escalation_attempts + 1 >= v_max
             and m.resolved_at is null
             and not exists (
                 select 1 from public.elder_alert_confirmations c
                 where c.message_id = m.id
                   and c.kind in ('voy', 'llamo', 'resuelto'))
            then now()
            else m.escalation_dead_at end,
        next_escalation_at = case
            when m.resolved_at is not null then null
            when exists (
                select 1 from public.elder_alert_confirmations c
                where c.message_id = m.id
                  and c.kind in ('voy', 'llamo', 'resuelto')
            ) then null
            when m.escalation_attempts + 1 >= v_max then null
            else now() + make_interval(mins => v_retry)
            end,
        last_escalated_at = now()
    where m.id = p_message_id
    returning m.escalation_attempts, m.escalation_dead_at is not null;
end;
$$;

comment on function public.lazarillo_fail_escalation(bigint, text, int, int) is
    'Registra un fallo de envio del escalado (solo service_role): intento +1, codigo de error saneado, reintento con backoff o dead-letter al agotar intentos.';

revoke all on function public.lazarillo_fail_escalation(bigint, text, int, int) from public;
revoke all on function public.lazarillo_fail_escalation(bigint, text, int, int) from anon;
revoke all on function public.lazarillo_fail_escalation(bigint, text, int, int)
    from authenticated;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        execute 'grant execute on function '
            || 'public.lazarillo_fail_escalation(bigint, text, int, int) to service_role';
    end if;
end $$;

-- PostgREST cachea el esquema: pedirle que vea tabla y RPC nuevas ya.
notify pgrst, 'reload schema';
