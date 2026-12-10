-- Test de la migración 007: perfiles de simplificación en elders.
-- Tras 001-007. Usuarios del seed de test_004: A1=1111 admin F1, V1=2222 viewer F1,
-- D1=3333 device F1, A2=4444 admin F2. Elders: 'carmen' (F1), 'rosa' (F2).

\set ON_ERROR_STOP on

create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$
begin
  if cond is not true then
    raise exception 'ASSERT FAILED: %', msg;
  end if;
  raise notice 'ok: %', msg;
end $$;

set role authenticated;
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';  -- A1, admin F1

-- ---------------------------------------------------------------------------
-- 1. Valores por defecto y backfill: los elders existentes quedan en Esencial
--    y su aspecto anterior (show_*_tile) se conserva como overrides.
-- ---------------------------------------------------------------------------
select test_assert((select profile from public.elders where id = 'carmen') = 'esencial',
                   'los elders existentes quedan en perfil esencial');
select test_assert((select profile_chosen_at is null from public.elders where id = 'carmen'),
                   'profile_chosen_at empieza vacío (aún sin elegir en el alta)');
select test_assert((select profile_version from public.elders where id = 'carmen') = 1,
                   'profile_version empieza en 1');
select test_assert((select profile_overrides->'tiles'->>'radio' from public.elders where id = 'carmen') = 'true',
                   'backfill: show_radio_tile=true queda como override explícito');
select test_assert((select profile_overrides->'tiles'->>'camera' from public.elders where id = 'carmen') = 'true',
                   'backfill: la cámara (fija antes de los perfiles) queda como override explícito');
select test_assert((select profile_overrides->'tiles'->>'bank' from public.elders where id = 'carmen') = 'false',
                   'backfill: show_bank_tile=false queda como override explícito');

-- ---------------------------------------------------------------------------
-- 2. El admin elige perfil en el alta y registra consentimiento: version sube.
-- ---------------------------------------------------------------------------
update public.elders
set profile = 'medio',
    profile_chosen_at = now(),
    profile_chosen_by = '11111111-1111-1111-1111-111111111111',
    consent_at = now(),
    consent_by = '11111111-1111-1111-1111-111111111111',
    consent_text_version = 'v2.5-2026-12-08'
where id = 'carmen';
select test_assert((select profile from public.elders where id = 'carmen') = 'medio',
                   'el admin cambia el perfil');
select test_assert((select profile_version from public.elders where id = 'carmen') = 2,
                   'profile_version sube al cambiar el perfil');
select test_assert((select consent_text_version from public.elders where id = 'carmen') = 'v2.5-2026-12-08',
                   'el consentimiento queda registrado con la versión del texto');

-- Personalizar un interruptor sin cambiar de perfil también sube la versión.
update public.elders
set profile_overrides = jsonb_set(profile_overrides, '{tiles,bank}', 'true')
where id = 'carmen';
select test_assert((select profile_version from public.elders where id = 'carmen') = 3,
                   'profile_version sube al tocar overrides');

-- Tocar otra columna (el nombre) NO sube la versión: el móvil no redibuja por eso.
update public.elders set name = 'Carmen' where id = 'carmen';
select test_assert((select profile_version from public.elders where id = 'carmen') = 3,
                   'otras columnas no suben profile_version');

-- El check rechaza perfiles fuera de la lista.
do $$
begin
  update public.elders set profile = 'experto' where id = 'carmen';
  raise exception 'ASSERT FAILED: perfil inválido aceptado';
exception when check_violation then
  raise notice 'ok: el check rechaza perfiles fuera de esencial/medio/avanzado';
end $$;

-- ---------------------------------------------------------------------------
-- 3. RLS: viewer y device leen, pero SOLO el admin escribe (diseño v2.5 §5).
-- ---------------------------------------------------------------------------
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((select profile from public.elders where id = 'carmen') = 'medio',
                   'el viewer lee el perfil de su mayor');
-- Con RLS la fila es invisible para el update de un no-admin: 0 filas, sin error.
do $$
begin
  update public.elders set profile = 'avanzado' where id = 'carmen';
  if found then raise exception 'ASSERT FAILED: viewer pudo cambiar el perfil'; end if;
  raise notice 'ok: el viewer NO puede cambiar el perfil (0 filas)';
end $$;

set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert((select profile from public.elders where id = 'carmen') = 'medio',
                   'el device lee el perfil de su mayor');
do $$
begin
  update public.elders set profile = 'avanzado' where id = 'carmen';
  if found then raise exception 'ASSERT FAILED: device pudo cambiar el perfil'; end if;
  raise notice 'ok: el device NO puede cambiar el perfil (el mayor no se lo sube solo)';
end $$;

-- Un admin de OTRA familia ni ve ni toca el perfil de carmen.
set request.jwt.claim.sub = '44444444-4444-4444-4444-444444444444';
do $$
declare n int;
begin
  update public.elders set profile = 'avanzado' where id = 'carmen';
  get diagnostics n = row_count;
  if n <> 0 then
    raise exception 'ASSERT FAILED: admin de F2 tocó un elder de F1';
  end if;
  raise notice 'ok: un admin de otra familia no toca el perfil ajeno';
end $$;

reset role;
