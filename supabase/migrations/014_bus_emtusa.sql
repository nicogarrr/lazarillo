-- ============================================================================
-- 014 — Paradas de bus EMTUSA del mayor (mejora F)
--
-- La familia guarda las paradas habituales del mayor (hasta 4, las que usa de
-- verdad: la de casa, la del médico...) y el kiosk las muestra con sus tiempos
-- de espera reales. La API de EMTUSA es gratuita; los tiempos los sirve la
-- Edge Function emtusa-bus (proxy con las credenciales en secrets de Supabase,
-- 0 EUR). Esta migración solo crea la tabla y sus políticas.
--
-- RENUMERADA: se creó como 012_bus_emtusa.sql y chocaba con 012_invite_hardening.sql
-- (carril de Nico). Ahora es la 014. Es idempotente de arriba abajo (create ... if not
-- exists, create or replace, drop ... if exists + create): re-aplicarla en una base que
-- ya la corrió como 012 no falla ni pierde paradas (lo comprueba test_014_bus.sql).
--
-- Reglas (mismo patrón que elder_contacts de la 004):
--   * Lectura: cualquier miembro de la familia del mayor, incluido el 'device'
--     (el propio móvil del mayor la necesita para saber qué paradas mostrar).
--   * Escritura: solo un admin de ESA familia. El device nunca crea paradas.
--   * La clave anon no lee ni escribe nada.
--   * Multifamilia: ninguna política menciona UUIDs concretos.
--
-- Seguro re-ejecutar (idempotente). Ensayado en Postgres local, no contra
-- ningún Supabase real.
-- ============================================================================

create table if not exists public.elder_bus_stops (
    elder_id text not null references public.elders(id) on delete cascade,
    idparada integer not null,
    descripcion text not null default '',
    position integer not null default 0,
    created_at timestamptz not null default now(),
    primary key (elder_id, idparada)
);

comment on table public.elder_bus_stops is
    'Paradas de bus EMTUSA elegidas por la familia para el kiosk del mayor (mejora F). '
    'idparada es el identificador de la API pública de EMTUSA (paradas/todasParadas). '
    'descripcion es una copia del nombre por si la API cambia; la verdad es la API.';

-- Límite de 4 paradas por mayor (diseño F). Trigger y no CHECK: un CHECK no ve
-- otras filas. SECURITY DEFINER + row_security off para contar todas las filas
-- del mayor sea cual sea el rol. Cuenta las OTRAS paradas del mayor (excluye la
-- misma elder_id+idparada): así el upsert `on conflict do update` de la app
-- Familia (renombrar/reordenar una parada existente con 4 guardadas) no falla,
-- porque el BEFORE INSERT se evalúa antes de resolver el conflicto. También
-- salta al mover una parada a otro mayor por UPDATE de elder_id.
create or replace function public.lazarillo_bus_stops_limit()
returns trigger
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if (select count(*) from public.elder_bus_stops
         where elder_id = new.elder_id and idparada <> new.idparada) >= 4 then
        raise exception 'maximo 4 paradas de bus por mayor';
    end if;
    return new;
end;
$$;
revoke all on function public.lazarillo_bus_stops_limit() from public;
revoke all on function public.lazarillo_bus_stops_limit() from anon;

drop trigger if exists elder_bus_stops_limit on public.elder_bus_stops;
create trigger elder_bus_stops_limit
    before insert or update of elder_id, idparada on public.elder_bus_stops
    for each row execute function public.lazarillo_bus_stops_limit();

alter table public.elder_bus_stops enable row level security;

-- Lectura: familia del mayor (admin, viewer y device). Como en rls_contacts_select.
drop policy if exists rls_bus_stops_select on public.elder_bus_stops;
create policy rls_bus_stops_select on public.elder_bus_stops
    for select to authenticated
    using (public.lazarillo_elder_role(elder_id) is not null);

-- Escritura: solo un admin de la familia del mayor.
drop policy if exists rls_bus_stops_insert on public.elder_bus_stops;
create policy rls_bus_stops_insert on public.elder_bus_stops
    for insert to authenticated
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_bus_stops_update on public.elder_bus_stops;
create policy rls_bus_stops_update on public.elder_bus_stops
    for update to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin')
    with check (public.lazarillo_elder_role(elder_id) = 'admin');

drop policy if exists rls_bus_stops_delete on public.elder_bus_stops;
create policy rls_bus_stops_delete on public.elder_bus_stops
    for delete to authenticated
    using (public.lazarillo_elder_role(elder_id) = 'admin');

-- Privilegios: nada para public ni anon; todo pasa por las políticas de arriba.
revoke all on public.elder_bus_stops from public;
revoke all on public.elder_bus_stops from anon;
grant select, insert, update, delete on public.elder_bus_stops to authenticated;
