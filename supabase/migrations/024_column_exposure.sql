-- ============================================================================
-- 024 — Exposicion de columnas: invite_code y tokens APNs fuera de la API
--
-- Hueco (docs/SEGURIDAD.md): los grants de la 004 son de TABLA, y RLS filtra
-- filas, no columnas. Cualquier miembro (viewer/device incluidos) podia:
--   * leer families.invite_code con un GET directo y invitar a quien quisiera
--     (la rotacion solo-admin de la 012 quedaba en papel mojado), y un admin
--     podia reescribirlo a un codigo debil sin caducidad con un PATCH directo;
--   * leer family_members.apns_push_token/apns_voip_token de toda la familia;
--   * un admin podia escribir elders.device_user_id directo, saltandose el
--     canje de codigo de la 010 (y elders.family_id, moviendo el mayor).
-- Ningun cliente lee families/family_members directo (el estado llega por
-- lazarillo_family_state y push-dispatch usa service_role), asi que se puede
-- cerrar por columnas sin romper las apps:
--   * families: select(id,name,created_at), update(name). El invite_code solo
--     lo devuelven las RPC definer (create/rotate) y family_state SOLO a admin.
--   * family_members: sin columnas de token en select/insert/update. Cada uno
--     registra los suyos con lazarillo_set_my_push_tokens() (solo su fila).
--   * elders: insert/update por columnas sin device_user_id; update tampoco
--     id/family_id/created_at. El select sigue de tabla porque las tres apps
--     usan select=* y secret_family_word viaja ahi: cerrarlo exige clientes
--     con lista explicita + RPC, deuda declarada en docs/SEGURIDAD.md.
-- Idempotente. Ensayado en Postgres local (test_024_column_exposure.sql),
-- no contra un Supabase real.
-- ============================================================================

-- 1. families: el codigo de invitacion deja de ser legible/escribible directo.
revoke select, update on public.families from authenticated;
grant select (id, name, created_at, invite_code_rotated_at, invite_code_expires_at)
    on public.families to authenticated;
grant update (name) on public.families to authenticated;

-- 2. family_members: tokens APNs fuera de select/insert/update directos.
revoke select, insert, update on public.family_members from authenticated;
grant select (id, family_id, user_id, role, display_name, created_at)
    on public.family_members to authenticated;
grant insert (family_id, user_id, role, display_name)
    on public.family_members to authenticated;
grant update (role, display_name) on public.family_members to authenticated;
-- delete sigue de tabla (sin columnas) con su politica solo-admin de la 004.

-- 3. elders: device_user_id solo lo escribe el canje definer de la 010/015.
revoke insert, update on public.elders from authenticated;
grant insert (id, family_id, name, age, secret_family_word, show_radio_tile,
              show_bank_tile, show_whatsapp_tile, auto_speakerphone,
              block_unknown_callers, doctor_window_until, profile,
              profile_overrides, profile_chosen_at, profile_chosen_by,
              profile_version, consent_at, consent_by, consent_text_version,
              return_home_mode, return_home_delay_min, whatsapp_open_mode,
              allow_elder_alarms, max_elder_alarms)
    on public.elders to authenticated;
grant update (name, age, secret_family_word, show_radio_tile, show_bank_tile,
              show_whatsapp_tile, auto_speakerphone, block_unknown_callers,
              doctor_window_until, profile, profile_overrides,
              profile_chosen_at, profile_chosen_by, profile_version,
              consent_at, consent_by, consent_text_version, return_home_mode,
              return_home_delay_min, whatsapp_open_mode, allow_elder_alarms,
              max_elder_alarms)
    on public.elders to authenticated;

-- 4. family_state: invite_code solo para admin (antes viewer/device lo veian).
--    Misma forma que la 010; solo cambia ese campo a null para no-admin.
create or replace function public.lazarillo_family_state()
returns jsonb
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
declare
    v_member record;
    v_family record;
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    select m.family_id, m.role into v_member
    from public.family_members m
    where m.user_id = auth.uid()
    order by m.id
    limit 1;
    if not found then
        return null;
    end if;
    select f.id, f.name, f.invite_code into v_family
    from public.families f
    where f.id = v_member.family_id;
    return jsonb_build_object(
        'family_id',   v_family.id,
        'family_name', v_family.name,
        'invite_code', case when v_member.role = 'admin'
                            then v_family.invite_code else null end,
        'role',        v_member.role,
        'members',     (select count(*) from public.family_members m
                        where m.family_id = v_family.id),
        'elders',      coalesce((select jsonb_agg(
                            jsonb_build_object(
                                'id', e.id, 'name', e.name, 'age', e.age,
                                'device_linked', e.device_user_id is not null,
                                'device_code',
                                case when v_member.role = 'admin'
                                     then c.code else null end)
                            order by e.created_at, e.id)
                         from public.elders e
                         left join public.elder_device_claims c
                                on c.elder_id = e.id
                         where e.family_id = v_family.id), '[]'::jsonb));
end;
$$;

comment on function public.lazarillo_family_state() is
    'Estado de enlace del usuario autenticado: familia, rol y elders (movil enlazado y, solo para admin, codigo de invitacion y de vinculacion pendiente). null si aun no esta en ninguna familia.';

-- 5. Registro de tokens push propios: unico camino de escritura de las
--    columnas apns_* para authenticated. Solo toca filas del propio usuario;
--    null = no tocar, cadena vacia = borrar.
create or replace function public.lazarillo_set_my_push_tokens(
    p_apns_push_token text default null,
    p_apns_voip_token text default null)
returns void
language plpgsql
security definer
set search_path = public
set row_security = off
as $$
begin
    if auth.uid() is null then
        raise exception 'auth requerida';
    end if;
    if length(coalesce(p_apns_push_token, '')) > 512
       or length(coalesce(p_apns_voip_token, '')) > 512 then
        raise exception 'token demasiado largo';
    end if;
    update public.family_members m
    set apns_push_token = case when p_apns_push_token is null
                               then m.apns_push_token
                               else nullif(p_apns_push_token, '') end,
        apns_voip_token = case when p_apns_voip_token is null
                               then m.apns_voip_token
                               else nullif(p_apns_voip_token, '') end
    where m.user_id = auth.uid();
end;
$$;

comment on function public.lazarillo_set_my_push_tokens(text, text) is
    'Registra los tokens APNs del propio usuario (null=no tocar, vacio=borrar). Las columnas apns_* no son legibles ni escribibles directo desde la 024.';

revoke all on function public.lazarillo_family_state() from public;
revoke all on function public.lazarillo_family_state() from anon;
grant execute on function public.lazarillo_family_state() to authenticated;
revoke all on function public.lazarillo_set_my_push_tokens(text, text) from public;
revoke all on function public.lazarillo_set_my_push_tokens(text, text) from anon;
grant execute on function public.lazarillo_set_my_push_tokens(text, text) to authenticated;

-- PostgREST cachea el esquema: pedirle que vea los grants nuevos ya.
notify pgrst, 'reload schema';
