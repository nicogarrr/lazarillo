-- ============================================================================
-- 006 — Log de mensajes del motor de alertas (AlertEngine → nube)
--
-- El móvil del mayor ejecuta el motor de escalado (mejora 5, port de
-- Indoor-UWB/alerts/policy.py) y sube aquí cada mensaje que el motor encola
-- en su cola local SIMULADA. La app Familia los lee. Los destinatarios se
-- guardan como etiquetas simbólicas (jsonb): NUNCA teléfonos ni emails
-- (cola.py es_simbolico). El texto conserva la marca [Lazarillo SIMULADO]
-- y la etiqueta de evidencia mientras el canal real no esté autorizado.
--
-- RLS (misma base que 004/005): la familia lee lo suyo; solo el device de
-- esa familia inserta. Append-only: sin update ni delete por API.
-- Idempotente. Ensayado en Postgres local (test_006_alerts.sql).
-- ============================================================================

create table if not exists public.elder_alert_messages (
    id bigint generated always as identity primary key,
    elder_id text not null references public.elders(id) on delete cascade,
    alerta_id text not null,            -- id del motor (A-0001...), estable por alerta
    nivel text not null
        check (nivel in ('INFO', 'VIGILANCIA', 'AVISO', 'CRITICO')),
    accion text not null
        check (accion in ('abrir', 'subir', 'escalar', 'silenciada',
                          'resolver', 'descartar', 'expirar')),
    destinatarios jsonb not null default '[]',  -- etiquetas simbólicas, nunca contactos reales
    texto text not null,                -- con marca [Lazarillo SIMULADO] + etiqueta
    certeza text not null default 'NOT_INFERRED'
        check (certeza in ('NOT_INFERRED', 'CANDIDATO', 'OBSERVADO')),
    prioridad_csi text not null default 'SIN_CSI'
        check (prioridad_csi in ('POR_VERIFICAR', 'CONFIRMADA_PRESENCIA', 'SIN_CSI')),
    fall text not null default 'NOT_INFERRED',
    evidencia_origen text,
    occurred_at timestamptz not null,   -- reloj del motor en el momento del mensaje
    received_at timestamptz not null default now(),
    unique (elder_id, alerta_id, accion, occurred_at)  -- idempotencia de reintentos del móvil
);
create index if not exists elder_alert_messages_elder_time
    on public.elder_alert_messages (elder_id, occurred_at desc);

revoke all on public.elder_alert_messages from anon;

grant select, insert on public.elder_alert_messages to authenticated;
-- append-only: sin update ni delete por API (no se conceden).

alter table public.elder_alert_messages enable row level security;

drop policy if exists rls_alert_messages_select on public.elder_alert_messages;
create policy rls_alert_messages_select on public.elder_alert_messages
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_alert_messages_insert on public.elder_alert_messages;
create policy rls_alert_messages_insert on public.elder_alert_messages
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'device');
