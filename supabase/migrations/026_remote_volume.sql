-- ============================================================================
-- 026 — Volumen mínimo remoto (importación AbueloOS v0.3.0, PR3)
--
-- Renumerada el 2026-12-13: nació como 022_remote_volume (#245), pero la
-- 022 ya era 022_alert_escalation_confirmations (#244, fusionada antes).
-- La agenda (023), la exposición por columnas (024) y su segunda parte
-- (025) no dependen de esta migración ni ella de ellas, así que pasa a
-- ser la 026 sin tocar la
-- cadena 001-025. Es idempotente: una base que ya aplicó el nombre viejo
-- la reaplica con el nuevo sin daño (ver docs/SUPABASE-REAL.md).
--
-- Lazarillo NO tiene el canal de órdenes firmadas de AbueloOS
-- (elder_commands/RemoteSigning): su canal real es Supabase Auth + RLS
-- multifamilia (004), device claim por mayor (010/011) y escritura del device
-- solo en su mayor (telemetría/alertas). Esta migración diseña el volumen
-- sobre ESE canal, sin debilitar RLS y sin importar el modelo de AbueloOS
-- (clave anon como contraseña familiar + firma HMAC verificada en el móvil):
--
--   elder_volume_settings  Una fila por mayor. La familia ADMIN fija los
--                          mínimos (timbre/llamadas/radio); el device de ESE
--                          mayor y la familia (admin/viewer) los leen. El
--                          device NO puede escribirlos: no puede bajar su
--                          propio mínimo. Sin fila = todo al 100 % (defecto
--                          actual del móvil).
--   elder_volume_notices   Avisos del móvil a la familia: 'applied' (mínimos
--                          puestos) y 'forced' (un grupo estaba por debajo
--                          del mínimo y se restauró). Solo inserta/actualiza
--                          el device de ese mayor; la familia solo lee.
--                          Único por (elder, kind, grupo, día): un aviso por
--                          grupo y día, con contador de repeticiones, nunca
--                          una tormenta de notificaciones.
--
-- Suelo de emergencia (mejoras LazarilloOs, no negociable ni por la familia):
-- timbre >= 50 %, llamadas >= 40 %, radio/voz >= 30 %, pasos de 10, máximo
-- 100. Los CHECK rechazan ENTERA una escritura bajo el suelo (no recortan en
-- silencio): la familia ve el error y sabe qué quedó puesto. La alarma/SOS
-- no se guarda aquí: va siempre al 100 % en el móvil (VolumeLevels).
--
-- Sin grants para anon. Idempotente. Contrato: docs/VOLUMEN_REMOTO.md.
-- ============================================================================

create table if not exists public.elder_volume_settings (
    elder_id   text primary key references public.elders(id) on delete cascade,
    ring_pct   int not null check (ring_pct between 50 and 100 and ring_pct % 10 = 0),
    call_pct   int not null check (call_pct between 40 and 100 and call_pct % 10 = 0),
    media_pct  int not null check (media_pct between 30 and 100 and media_pct % 10 = 0),
    updated_by uuid,
    updated_at timestamptz not null default now()
);

comment on table public.elder_volume_settings is
    'Mínimos de volumen fijados por la familia admin (026). Suelos de emergencia en CHECK: timbre>=50, llamadas>=40, radio>=30. Sin fila = 100/100/100. El device lee, nunca escribe.';

create table if not exists public.elder_volume_notices (
    id         bigint generated always as identity primary key,
    elder_id   text not null references public.elders(id) on delete cascade,
    kind       text not null check (kind in ('applied', 'forced')),
    grp        text not null check (grp in ('ring', 'call', 'media', 'all')),
    day        date not null,
    count      int not null default 1 check (count >= 1),
    detail     text not null default '' check (char_length(detail) <= 200),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (elder_id, kind, grp, day)
);
create index if not exists elder_volume_notices_elder_day
    on public.elder_volume_notices (elder_id, day desc);

comment on table public.elder_volume_notices is
    'Avisos de volumen del móvil a la familia (026): applied/forced, uno por grupo y día con contador. Solo escribe el device de ese mayor; la familia lee. Sin contenido: grupo, día y hora en detail.';

revoke all on public.elder_volume_settings from public;
revoke all on public.elder_volume_settings from anon;
revoke all on public.elder_volume_notices from public;
revoke all on public.elder_volume_notices from anon;

grant select, insert, update on public.elder_volume_settings to authenticated;
grant select, insert, update on public.elder_volume_notices to authenticated;
-- Sin delete por API en ninguna de las dos; notices es append + contador.

alter table public.elder_volume_settings enable row level security;
alter table public.elder_volume_notices enable row level security;

-- settings: lee la familia (admin/viewer) y el device de ese mayor;
-- escribe SOLO un admin de la familia de ese mayor.
drop policy if exists rls_volume_settings_select on public.elder_volume_settings;
create policy rls_volume_settings_select on public.elder_volume_settings
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

drop policy if exists rls_volume_settings_insert on public.elder_volume_settings;
create policy rls_volume_settings_insert on public.elder_volume_settings
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_volume_settings_update on public.elder_volume_settings;
create policy rls_volume_settings_update on public.elder_volume_settings
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin')
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

-- notices: lee la familia y el device de ese mayor; escribe SOLO ese device.
drop policy if exists rls_volume_notices_select on public.elder_volume_notices;
create policy rls_volume_notices_select on public.elder_volume_notices
    for select to authenticated
    using (
        public.lazarillo_elder_role(elder_id) in ('admin', 'viewer')
        or public.lazarillo_is_elder_device(elder_id)
    );

drop policy if exists rls_volume_notices_insert on public.elder_volume_notices;
create policy rls_volume_notices_insert on public.elder_volume_notices
    for insert to authenticated
    with check (public.lazarillo_is_elder_device(elder_id));

drop policy if exists rls_volume_notices_update on public.elder_volume_notices;
create policy rls_volume_notices_update on public.elder_volume_notices
    for update to authenticated
    using (public.lazarillo_is_elder_device(elder_id))
    with check (public.lazarillo_is_elder_device(elder_id));

-- La política UPDATE valida la fila, no la transición OLD -> NEW (mismo
-- patrón que la 020): el device solo puede subir el contador y refrescar
-- detail/updated_at de SU aviso; no puede cambiar elder/kind/grupo/día ni
-- bajar el contador para esconder forzados.
create or replace function public.lazarillo_guard_volume_notice_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if current_user <> 'authenticated' then
        return new;
    end if;
    if new.elder_id is distinct from old.elder_id
       or new.kind is distinct from old.kind
       or new.grp is distinct from old.grp
       or new.day is distinct from old.day
       or new.created_at is distinct from old.created_at
       or new.count < old.count then
        raise exception 'El móvil solo puede actualizar el contador de su aviso de volumen'
            using errcode = '42501';
    end if;
    return new;
end;
$$;

drop trigger if exists lazarillo_guard_volume_notice_update on public.elder_volume_notices;
create trigger lazarillo_guard_volume_notice_update
    before update on public.elder_volume_notices
    for each row execute function public.lazarillo_guard_volume_notice_update();

-- updated_at de settings lo pone el servidor, no quien escribe.
create or replace function public.lazarillo_touch_volume_settings()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

drop trigger if exists lazarillo_touch_volume_settings on public.elder_volume_settings;
create trigger lazarillo_touch_volume_settings
    before insert or update on public.elder_volume_settings
    for each row execute function public.lazarillo_touch_volume_settings();

notify pgrst, 'reload schema';
