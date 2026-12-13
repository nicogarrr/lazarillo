-- ============================================================================
-- 025 — Exposicion de columnas (2): palabra secreta, insert de avisos y
--       arranque del escalado.
--
-- Huecos que quedaban tras la 024 (docs/SEGURIDAD.md):
--   * elders.secret_family_word seguia legible por TODA la familia (viewer
--     incluido) porque las tres apps usaban select=*. Es un verificador
--     anti-estafa: solo lo necesitan el admin que lo fija y el movil del
--     mayor que lo comprueba. Tambien viajaban device_user_id y los uid de
--     profile_chosen_by/consent_by, que ningun cliente lee.
--   * elder_alert_messages tenia grant de insert de TABLA: el device podia
--     insertar un aviso ya acusado/resuelto o con el escalado manipulado
--     (acknowledged_*, resolved_*, escalation_*, received_at, id), es decir,
--     silenciar su propio aviso antes de que la familia lo viera.
--   * Nadie fijaba next_escalation_at al abrir un aviso: el claim de la 022
--     nunca reclamaba nada y el escalado no arrancaba. Y un "resolver" del
--     motor o un acuse de AVISO no lo detenian en BD.
--
-- Cierre, sin cuentas ni secretos nuevos:
--   * elders: select por columnas sin secret_family_word, profile_chosen_by
--     ni consent_by (device_user_id sigue legible: es un uid sin credencial
--     y los ensayos de canje lo leen con sesion de usuario; residual en
--     docs/SEGURIDAD.md). La palabra se lee con
--     lazarillo_secret_family_words() (admin de la familia o device de ese
--     mayor; viewer recibe {}). Escribirla sigue siendo PATCH de admin
--     (politica de la 004 + grant de columna de la 024).
--   * elder_alert_messages: insert solo de las columnas que sube el kiosco
--     (FamilySyncClient.uploadAlertMessages). El resto lo pone la BD.
--   * Trigger de arranque: un aviso 'abrir' CRITICO/AVISO nace con
--     next_escalation_at = recibido + 2/15 min (siguiente paso de
--     _shared/escalation.ts; el paso 0 es el sondeo de Familia). Una fila
--     resolver/descartar/expirar/silenciada del motor detiene el escalado
--     de las filas abiertas de esa alerta. lazarillo_ack_alert detiene el
--     de un AVISO acusado y el de cualquier aviso resuelto; un CRITICO
--     acusado sin voy/llamo sigue escalando (ver no es ir).
-- Idempotente. Ensayo: supabase/tests/test_025_column_exposure_alerts.sql
-- (Postgres local; no contra un Supabase real).
-- ============================================================================

-- 1. elders: la palabra secreta y los uid de auditoria fuera del select.
revoke select on public.elders from authenticated;
grant select (id, family_id, name, age, device_user_id, show_radio_tile, show_bank_tile,
              show_whatsapp_tile, auto_speakerphone, block_unknown_callers,
              doctor_window_until, created_at, profile, profile_overrides,
              profile_chosen_at, profile_version, consent_at,
              consent_text_version, return_home_mode, return_home_delay_min,
              whatsapp_open_mode, allow_elder_alarms, max_elder_alarms)
    on public.elders to authenticated;

-- Palabra secreta solo para quien la necesita: admin de la familia del
-- mayor o el device enlazado a ese mayor. Devuelve {elder_id: palabra};
-- un viewer (o una familia ajena) recibe {} sin oraculo de ids.
create or replace function public.lazarillo_secret_family_words()
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    return coalesce((
        select jsonb_object_agg(e.id, e.secret_family_word)
        from public.elders e
        where e.secret_family_word <> ''
          and (public.lazarillo_has_family_role(e.family_id, '{admin}')
               or e.device_user_id = auth.uid())
    ), '{}'::jsonb);
end;
$$;

comment on function public.lazarillo_secret_family_words() is
    'Palabra secreta de familia por mayor, solo para admin de su familia o su device. La columna no es legible directo desde la 025; viewer recibe {}.';

revoke all on function public.lazarillo_secret_family_words() from public;
revoke all on function public.lazarillo_secret_family_words() from anon;
grant execute on function public.lazarillo_secret_family_words()
    to authenticated;

-- 2. Avisos: el device solo inserta lo que el motor produce. Acuse,
--    resolucion, escalado e ids los pone la BD o la familia (015/022).
revoke insert on public.elder_alert_messages from authenticated;
grant insert (elder_id, alerta_id, nivel, accion, destinatarios, texto,
              certeza, prioridad_csi, fall, evidencia_origen, occurred_at)
    on public.elder_alert_messages to authenticated;

-- 3. Arranque y parada del escalado en BD -----------------------------------
-- BEFORE INSERT: normaliza el estado de escalado de la fila nueva. Aunque
-- un cliente antiguo (o service_role) mande valores, un 'abrir' CRITICO/
-- AVISO nace sin acusar/resolver y con el siguiente vencimiento segun la
-- politica; el resto de acciones no escala por si mismo.
create or replace function public.lazarillo_alert_escalation_start()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    -- Sin JWT de usuario es el servidor (service_role) o un fixture: su
    -- estado de escalado es deliberado y no se toca.
    if auth.uid() is null then
        return new;
    end if;
    if new.accion = 'abrir' and new.nivel in ('CRITICO', 'AVISO') then
        new.acknowledged_at := null;
        new.acknowledged_by := null;
        new.resolved_at := null;
        new.resolved_by := null;
        new.escalation_step := 0;
        new.last_escalated_at := null;
        new.next_escalation_at := now() + case new.nivel
            when 'CRITICO' then interval '2 minutes'
            else interval '15 minutes' end;
    else
        new.next_escalation_at := null;
    end if;
    return new;
end;
$$;

revoke all on function public.lazarillo_alert_escalation_start() from public;
revoke all on function public.lazarillo_alert_escalation_start() from anon;
revoke all on function public.lazarillo_alert_escalation_start()
    from authenticated;

drop trigger if exists lazarillo_alert_escalation_start
    on public.elder_alert_messages;
create trigger lazarillo_alert_escalation_start
    before insert on public.elder_alert_messages
    for each row execute function public.lazarillo_alert_escalation_start();

-- AFTER INSERT: si el motor cierra la alerta (resolver/descartar/expirar/
-- silenciada), las filas abiertas de esa alerta dejan de escalar.
create or replace function public.lazarillo_alert_escalation_stop()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if new.accion in ('resolver', 'descartar', 'expirar', 'silenciada') then
        update public.elder_alert_messages m
        set next_escalation_at = null
        where m.elder_id = new.elder_id
          and m.alerta_id = new.alerta_id
          and m.id <> new.id
          and m.next_escalation_at is not null;
    end if;
    return null;
end;
$$;

revoke all on function public.lazarillo_alert_escalation_stop() from public;
revoke all on function public.lazarillo_alert_escalation_stop() from anon;
revoke all on function public.lazarillo_alert_escalation_stop()
    from authenticated;

drop trigger if exists lazarillo_alert_escalation_stop
    on public.elder_alert_messages;
create trigger lazarillo_alert_escalation_stop
    after insert on public.elder_alert_messages
    for each row execute function public.lazarillo_alert_escalation_stop();

-- 4. Acuse: resolver detiene siempre; acusar detiene un AVISO pero no un
--    CRITICO (hace falta voy/llamo, migracion 022). Misma firma que la 015.
create or replace function public.lazarillo_ack_alert(
    p_message_id bigint,
    p_resolve boolean default false
)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_elder text;
    v_nivel text;
    v_role text;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;

    select m.elder_id, m.nivel into v_elder, v_nivel
    from public.elder_alert_messages m
    where m.id = p_message_id;

    if v_elder is null then
        raise exception 'no se pudo actualizar el aviso';
    end if;

    v_role := public.lazarillo_elder_role(v_elder);
    if v_role is null or v_role not in ('admin', 'viewer') then
        raise exception 'no se pudo actualizar el aviso';
    end if;

    update public.elder_alert_messages m
    set acknowledged_at = coalesce(m.acknowledged_at, now()),
        acknowledged_by = coalesce(m.acknowledged_by, auth.uid()),
        resolved_at = case when p_resolve
                           then coalesce(m.resolved_at, now())
                           else m.resolved_at end,
        resolved_by = case when p_resolve
                           then coalesce(m.resolved_by, auth.uid())
                           else m.resolved_by end,
        next_escalation_at = case
            when p_resolve then null
            when v_nivel <> 'CRITICO' then null
            else m.next_escalation_at end
    where m.id = p_message_id;

    if not found then
        raise exception 'no se pudo actualizar el aviso';
    end if;
end;
$$;

comment on function public.lazarillo_ack_alert(bigint, boolean) is
    'Acusa (y opcionalmente resuelve) un aviso. Solo admin/viewer de la familia; resolver o acusar un AVISO detiene el escalado, un CRITICO acusado sigue hasta voy/llamo. Error generico para el resto.';

revoke all on function public.lazarillo_ack_alert(bigint, boolean) from public;
revoke all on function public.lazarillo_ack_alert(bigint, boolean) from anon;
grant execute on function public.lazarillo_ack_alert(bigint, boolean)
    to authenticated;

-- PostgREST cachea el esquema: pedirle que vea los grants nuevos ya.
notify pgrst, 'reload schema';
