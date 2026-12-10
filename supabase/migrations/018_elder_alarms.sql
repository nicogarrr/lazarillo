-- 018: despertador de la propia mayor (alarmas que pone ella).
-- Port de htsecurity/movil-abuelos#6 (migración 005 upstream) al esquema de Lazarillo.
--
-- Las alarmas reutilizan public.elder_reminders (exactas, pantalla completa,
-- sonido de alarma, todos los días a time_hm; borrar = active=false, igual que
-- las medicinas):
--   kind          'medication' (todas las filas anteriores) | 'alarm'
--   created_by    'family' (desde LazarilloOS Familia) | 'elder' (en su móvil)
--   confirmed_at  cuándo la apagó ("¡YA ME HE LEVANTADO!"), para que la familia
--                 vea "Apagada hoy a las 8:31". confirmed_date sigue siendo el día.
-- En public.elders:
--   allow_elder_alarms  muestra el botón DESPERTADOR en su pantalla de inicio
--   max_elder_alarms    cuántas alarmas puede poner ella (1..5)
--
-- Las políticas son por fila y los grants por tabla, así que la clave anon (su
-- móvil, tras device_claim) ya puede leer/insertar/actualizar estas columnas:
-- el móvil inserta las alarmas que pone ella con created_by = 'elder'.
--
-- PostgreSQL plano: sirve en Supabase y en Postgres + PostgREST autoalojado.
-- Segura de ejecutar más de una vez.

alter table public.elder_reminders add column if not exists kind text not null default 'medication';
alter table public.elder_reminders add column if not exists created_by text not null default 'family';
alter table public.elder_reminders add column if not exists confirmed_at timestamptz;

alter table public.elder_reminders drop constraint if exists elder_reminders_kind_check;
alter table public.elder_reminders add constraint elder_reminders_kind_check
    check (kind in ('medication', 'alarm'));

alter table public.elder_reminders drop constraint if exists elder_reminders_created_by_check;
alter table public.elder_reminders add constraint elder_reminders_created_by_check
    check (created_by in ('family', 'elder'));

alter table public.elders add column if not exists allow_elder_alarms boolean not null default true;
alter table public.elders add column if not exists max_elder_alarms int not null default 2;

alter table public.elders drop constraint if exists elders_max_elder_alarms_check;
alter table public.elders add constraint elders_max_elder_alarms_check
    check (max_elder_alarms between 1 and 5);

-- PostgREST cachea el esquema: pedirle que vea las columnas nuevas ya.
notify pgrst, 'reload schema';
