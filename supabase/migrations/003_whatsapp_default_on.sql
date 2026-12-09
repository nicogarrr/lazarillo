-- WhatsApp is installed on every phone we set up, so its home button starts visible.
-- The family can still hide it from the app (Su móvil > Botones de su pantalla).
alter table public.elders alter column show_whatsapp_tile set default true;
update public.elders set show_whatsapp_tile = true where show_whatsapp_tile = false;
