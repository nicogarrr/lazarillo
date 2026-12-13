-- ============================================================================
-- 027 — Escalado de medicinas sin confirmar (tras flag, apagado por defecto)
--
-- La política existía sin llamador (MedEscalation en el kiosco, ventana
-- 30/60/120 en MedConfirmPolicy de Familia): nadie reavisaba a los 30 min
-- ni avisaba a la familia al pasar la ventana. Esta migración deja el
-- estado que el cableado necesita; NO enciende nada:
--
--   elders.med_escalation_enabled   Flag por mayor, APAGADO por defecto.
--                                   Solo un admin de la familia lo enciende
--                                   (política de update de elders de la
--                                   004); el device lo lee en su sync y no
--                                   puede encendérselo a sí mismo.
--   elder_reminders.med_window_min  Ventana de cada toma: 30/60/120 min sin
--                                   confirmar hasta avisar a la familia
--                                   (defecto 60). La fija el admin al editar
--                                   la medicina; el guard de la 020 ya impide
--                                   que el device la cambie (solo puede
--                                   tocar confirmed_date).
--
-- El aviso a la familia NO es un canal nuevo: el móvil mete un evento
-- "medicina/sin_confirmar" en el AlertEngine de siempre (AVISO), que sube
-- a elder_alert_messages (006), lo sondea Familia Android y arranca el
-- escalado reclamable de la 022/025. Confirmar tarde cierra la misma
-- alerta. Contrato completo: docs/MEDICINAS-ESCALADO.md.
--
-- Grants por columna como en la 024/025: la columna nueva de elders entra
-- en el select/update explícitos de authenticated; sin grant para anon.
-- elder_reminders conserva sus grants de tabla (004) y sus políticas.
-- Idempotente. Ensayo: supabase/tests/test_027_med_escalation.sql.
-- ============================================================================

alter table public.elders
    add column if not exists med_escalation_enabled boolean not null default false;

comment on column public.elders.med_escalation_enabled is
    'Escalado de medicinas sin confirmar (027): apagado por defecto; solo un admin de la familia lo enciende. Con el flag apagado el movil no reavisa ni avisa a la familia por una toma sin confirmar.';

alter table public.elder_reminders
    add column if not exists med_window_min int not null default 60;

-- CHECK aparte (add column if not exists no lo reaplica en bases que ya
-- tuvieran la columna sin el): las tres ventanas que ofrece Familia.
alter table public.elder_reminders
    drop constraint if exists elder_reminders_med_window_min_check;
alter table public.elder_reminders
    add constraint elder_reminders_med_window_min_check
    check (med_window_min in (30, 60, 120));

comment on column public.elder_reminders.med_window_min is
    'Ventana de escalado de esta toma en minutos (30/60/120, defecto 60): sin confirmar pasado ese tiempo, y solo con elders.med_escalation_enabled, el movil avisa a la familia por el canal de avisos existente.';

-- elders: select/update por columnas (024/025) + la columna nueva. La
-- política RLS de update sigue siendo solo-admin (004): el device lee el
-- flag pero no puede escribirlo.
grant select (med_escalation_enabled) on public.elders to authenticated;
grant update (med_escalation_enabled) on public.elders to authenticated;
grant insert (med_escalation_enabled) on public.elders to authenticated;

notify pgrst, 'reload schema';
