-- 017: volver al inicio al apagar la pantalla y modo de apertura de WhatsApp.
-- Port de htsecurity/movil-abuelos#5 (migración 004 upstream) al esquema de Lazarillo.
--
-- return_home_mode      'off'       se queda en la app que estaba usando (comportamiento anterior)
--                       'immediate' vuelve a la pantalla de inicio nada más apagarse la pantalla
--                       'delayed'   igual, pero solo tras return_home_delay_min minutos apagada
-- return_home_delay_min minutos para 'delayed' (1..60)
-- whatsapp_open_mode    'resume'    el botón de WhatsApp la devuelve donde lo dejó (anterior)
--                       'home'      el botón de WhatsApp abre siempre la lista de chats
--
-- Las políticas de public.elders son por fila y los grants por tabla, así que la
-- clave anon (móvil del mayor, tras device_claim) y la app familiar (auth) pueden
-- leer y actualizar estas columnas sin tocar RLS.
--
-- PostgreSQL plano: sirve en Supabase y en Postgres + PostgREST autoalojado.
-- Segura de ejecutar más de una vez.

alter table public.elders add column if not exists return_home_mode text not null default 'immediate';
alter table public.elders add column if not exists return_home_delay_min int not null default 5;
alter table public.elders add column if not exists whatsapp_open_mode text not null default 'resume';

alter table public.elders drop constraint if exists elders_return_home_mode_check;
alter table public.elders add constraint elders_return_home_mode_check
    check (return_home_mode in ('off', 'immediate', 'delayed'));

alter table public.elders drop constraint if exists elders_return_home_delay_min_check;
alter table public.elders add constraint elders_return_home_delay_min_check
    check (return_home_delay_min between 1 and 60);

alter table public.elders drop constraint if exists elders_whatsapp_open_mode_check;
alter table public.elders add constraint elders_whatsapp_open_mode_check
    check (whatsapp_open_mode in ('resume', 'home'));

-- PostgREST cachea el esquema: pedirle que vea las columnas nuevas ya.
notify pgrst, 'reload schema';
