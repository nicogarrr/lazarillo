-- ============================================================================
-- 007 — Perfiles de simplificación (Esencial / Medio / Avanzado)
--
-- Diseño v2.5 (8 dic 2026, confirmado por Nico): el perfil lo elige UNA VEZ el
-- familiar admin que da de alta al mayor (titular), en el alta, con
-- consentimiento registrado; después solo la familia lo cambia desde su app.
-- El perfil solo cambia lo que el mayor VE y TOCA: el botón AYUDA, el motor de
-- alertas, la pulsera, la marca [Lazarillo SIMULADO] y el 112 opt-in (apagado
-- por defecto, simulado) funcionan IGUAL en los tres perfiles.
--
-- La nube es la fuente de verdad compartida por la familia. Los show_*_tile
-- actuales pasan a ser overrides sobre el perfil: los elders existentes quedan
-- en 'esencial' y su aspecto actual se conserva como overrides explícitos.
-- profile_version sube en cada cambio de perfil u overrides (trigger): el
-- móvil del mayor aplica la copia del servidor solo si su versión es mayor
-- que la última que aplicó, y gana la versión más alta.
--
-- RLS: sin políticas nuevas. La lectura ya la tienen admin/viewer/device de la
-- familia (rls_elders_select, 004) y la escritura solo el admin
-- (rls_elders_update, 004): el móvil del mayor NUNCA escribe su perfil y el
-- viewer solo lo lee.
-- Idempotente. Ensayado en Postgres local (test_007_profiles.sql).
-- ============================================================================

alter table public.elders
    add column if not exists profile text not null default 'esencial',
    add column if not exists profile_overrides jsonb not null default '{}',
    -- null = aún sin elegir: el asistente del alta lo propone una sola vez
    add column if not exists profile_chosen_at timestamptz,
    add column if not exists profile_chosen_by uuid,   -- auth.uid() de quien eligió
    add column if not exists profile_version int not null default 1,
    -- Consentimiento del titular en el alta (diseño v2.5 §6)
    add column if not exists consent_at timestamptz,
    add column if not exists consent_by uuid,
    add column if not exists consent_text_version text;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'elders_profile_check') then
    alter table public.elders
      add constraint elders_profile_check
      check (profile in ('esencial', 'medio', 'avanzado'));
  end if;
end $$;

-- Los show_* actuales se conservan como overrides explícitos sobre 'esencial',
-- de modo que cada mayor mantiene exactamente el aspecto que tenía.
update public.elders
set profile_overrides = jsonb_build_object('tiles', jsonb_build_object(
        'camera', true,  -- la cámara siempre ha sido fija antes de los perfiles
        'radio', show_radio_tile,
        'bank', show_bank_tile,
        'whatsapp', show_whatsapp_tile))
where profile_overrides = '{}'::jsonb;

-- profile_version sube en cada cambio de perfil u overrides (nunca baja).
-- La función no consulta tablas: corre como invoker y no necesita SECURITY DEFINER.
create or replace function public.lazarillo_elder_profile_touch() returns trigger
language plpgsql as $$
begin
  if new.profile is distinct from old.profile
     or new.profile_overrides is distinct from old.profile_overrides then
    new.profile_version := old.profile_version + 1;
  end if;
  return new;
end $$;

drop trigger if exists elders_profile_touch on public.elders;
create trigger elders_profile_touch
before update on public.elders
for each row execute function public.lazarillo_elder_profile_touch();
