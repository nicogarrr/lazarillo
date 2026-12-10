-- 018 añadió las columnas de despertador, pero la política INSERT de 004
-- seguía siendo solo para administradores. Mantenerla intacta y dar al móvil
-- asignado (011) una excepción exclusiva para sus despertadores personales.
-- No cambia los GRANT ni las políticas existentes.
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


-- La política UPDATE de 011 valida la pertenencia de la fila, no la transición
-- OLD → NEW. Comprueba las columnas también en el camino ON CONFLICT DO UPDATE.
-- Se permite la confirmación y desactivar un despertador propio, pero no
-- cambiar su contenido ni reactivar uno que ya se quitó. Los permisos del
-- administrador y del servicio de backend no cambian.
create or replace function public.lazarillo_guard_device_reminder_update()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
    allowed_columns text[] := array['confirmed_date'];
begin
    if current_user <> 'authenticated'
       or public.lazarillo_elder_role(old.elder_id) = 'admin'
       or not public.lazarillo_is_elder_device(old.elder_id) then
        return new;
    end if;

    if old.kind = 'alarm' then
        allowed_columns := allowed_columns || array['confirmed_at'];
        if old.created_by = 'elder' and old.active and not new.active then
            allowed_columns := allowed_columns || array['active'];
        end if;
    end if;

    if (to_jsonb(new) - allowed_columns) is distinct from (to_jsonb(old) - allowed_columns) then
        raise exception 'El móvil no puede modificar esos campos del recordatorio'
            using errcode = '42501';
    end if;
    return new;
end;
$$;

drop trigger if exists lazarillo_guard_device_reminder_update on public.elder_reminders;
create trigger lazarillo_guard_device_reminder_update
    before update on public.elder_reminders
    for each row execute function public.lazarillo_guard_device_reminder_update();

notify pgrst, 'reload schema';
