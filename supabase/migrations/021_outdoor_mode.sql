-- 021 · Modo exterior (A2, 10 dic 2026): el móvil del mayor declara cuándo la
-- posición oficial pasa de la UWB de casa al GPS del teléfono. La regla la
-- decide el móvil (OutdoorCore): geocerca de salida de la zona 'home' +
-- pulsera sin posición (no_fix/offline) mantenido al menos 5 minutos; la
-- vuelta la declara la entrada en la geocerca o la pulsera volviendo a 'ok'
-- (la UWB en casa manda sobre el GPS). Decisión de producto de Nico (10 dic):
-- sin hardware nuevo; el tag v2 con GNSS+SIM queda como exploración futura.
--
-- Una sola columna en elder_telemetry (la fila 1:1 que el móvil ya escribe):
-- position_mode = 'casa_uwb'      → la posición oficial es la UWB de casa.
-- position_mode = 'exterior_gps'  → el mayor está fuera; manda el GPS del
--                                   móvil (la app de familia lo rotula).
-- position_mode = 'sin_posicion'  → modo exterior declarado pero SIN posición
--                                   GPS fresca que publicar: la familia no
--                                   rotula "Fuera de casa" ni esconde la
--                                   pulsera (auditoría 10 dic 2026).
-- position_mode = NULL            → móvil con app anterior a la 021; la app
--                                   de familia lo trata como 'casa_uwb'.
-- No toca GRANT ni políticas: el móvil asignado ya puede escribir
-- elder_telemetry (upsert por elder_id) y la familia ya la lee.
alter table public.elder_telemetry
    add column if not exists position_mode text
    check (position_mode in ('casa_uwb', 'exterior_gps', 'sin_posicion'));

comment on column public.elder_telemetry.position_mode is
    'Modo de posición declarado por el móvil del mayor: casa_uwb (UWB indoor), exterior_gps (fuera de casa con GPS fresco publicado) o sin_posicion (exterior declarado sin GPS fresco). NULL = app anterior a la 021.';
