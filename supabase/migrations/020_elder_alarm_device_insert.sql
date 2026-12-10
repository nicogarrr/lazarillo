-- 018 añadió las columnas de despertador, pero la política INSERT de 004
-- seguía siendo solo para administradores. Mantenerla intacta y dar al móvil
-- asignado (011) una excepción exclusiva para sus despertadores personales.
-- No cambia ningún GRANT ni las políticas SELECT, UPDATE o DELETE.
drop policy if exists rls_reminders_device_alarm_insert on public.elder_reminders;
create policy rls_reminders_device_alarm_insert on public.elder_reminders
    for insert to authenticated
    with check (
        public.lazarillo_is_elder_device(elder_id)
        and kind = 'alarm'
        and created_by = 'elder'
        and not is_fasting_alert
        and fasting_date is null
    );

notify pgrst, 'reload schema';
