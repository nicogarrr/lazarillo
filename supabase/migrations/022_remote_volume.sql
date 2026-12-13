-- 022: volumen mínimo remoto elegido por la familia (AbueloOS v0.3.0,
-- htsecurity/movil-abuelos 0f4425b, MIT; ver NOTICE). Upstream era su 013
-- sobre elder_commands con clave anon compartida; aquí se reescribe al
-- modelo Lazarillo: Supabase Auth + RLS multifamilia (004) y device claim
-- (010). La clave anon no tiene nada; authenticated pasa por RLS.
--
-- Una fila por mayor: mínimos en % (múltiplos de 10) con suelos de
-- emergencia LazarilloOs (timbre 50, llamadas 40, radio/voz 30; upstream
-- 30/30/10). El móvil del mayor (rol device) solo lee su fila y marca
-- cuándo la aplicó / cuándo se forzó por debajo; escribir los mínimos es
-- solo de un admin de su familia. Subir el volumen nunca se impide: esto
-- es un mínimo, no un máximo.
--
-- PostgreSQL plano: Supabase y Postgres + PostgREST autoalojado.
-- Segura de ejecutar más de una vez.

create table if not exists public.elder_volume_settings (
    elder_id text primary key references public.elders(id) on delete cascade,
    ring_min_pct int not null default 100 check (ring_min_pct between 50 and 100 and ring_min_pct % 10 = 0),
    call_min_pct int not null default 100 check (call_min_pct between 40 and 100 and call_min_pct % 10 = 0),
    media_min_pct int not null default 100 check (media_min_pct between 30 and 100 and media_min_pct % 10 = 0),
    applied_at timestamptz,
    forced_below_at timestamptz,
    updated_at timestamptz not null default now()
);

alter table public.elder_volume_settings enable row level security;

drop policy if exists rls_volume_select on public.elder_volume_settings;
create policy rls_volume_select on public.elder_volume_settings
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

drop policy if exists rls_volume_insert on public.elder_volume_settings;
create policy rls_volume_insert on public.elder_volume_settings
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

-- Admin cambia los mínimos; el device solo puede actualizar su fila
-- (applied_at / forced_below_at). La fila sigue siendo de su mayor.
drop policy if exists rls_volume_update on public.elder_volume_settings;
create policy rls_volume_update on public.elder_volume_settings
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) in ('admin', 'device'))
    with check (public.lazarillo_elder_role(elder_id) in ('admin', 'device'));

drop policy if exists rls_volume_delete on public.elder_volume_settings;
create policy rls_volume_delete on public.elder_volume_settings
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

revoke all on public.elder_volume_settings from anon;
revoke all on public.elder_volume_settings from public;
grant select, insert, update, delete on public.elder_volume_settings to authenticated;

notify pgrst, 'reload schema';
