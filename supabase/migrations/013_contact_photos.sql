-- ============================================================================
-- 013 — Fotos de contactos editables a distancia (mejora G)
--
-- La familia sube la foto de un contacto desde la app Familia y el kiosk del
-- mayor la descarga. Bucket PRIVADO de Supabase Storage (plan gratuito, 0 EUR)
-- y políticas con el mismo patrón que elder_contacts (004).
--
-- Convención de ruta del objeto:  <elder_id>/<contact_id>.jpg
-- La ruta se guarda en elder_contacts.photo_url (columna ya existente, sin
-- cambios de esquema). El primer segmento de la ruta decide el permiso.
--
--   * Lectura: cualquier miembro de la familia del mayor, incluido el 'device'
--     (el móvil del mayor descarga las fotos).
--   * Escritura/actualización/borrado: solo un admin de ESA familia.
--   * anon: nada (bucket no público; las políticas son solo 'to authenticated').
--   * Límite 512 KB y solo jpeg/png/webp: la app reduce la foto antes de subir.
--
-- Integridad (sabido): nada en la base de datos liga elder_contacts.photo_url con
-- el objeto real del bucket. Si el cliente guarda una ruta sin subir la foto, o
-- borra el objeto sin limpiar photo_url, la BD no lo detecta: el kiosk debe tratar
-- una descarga fallida como "sin foto" (iniciales), nunca como error.
--
-- La 011 es de Nico (flag por zona del fence); no se toca.
-- Idempotente. Ensayado en Postgres local con un esquema storage SIMULADO,
-- no contra un Supabase real [sin verificar en el proyecto real].
-- ============================================================================

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('contact-photos', 'contact-photos', false, 524288,
        array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do update
    set public = false,
        file_size_limit = excluded.file_size_limit,
        allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists contact_photos_select on storage.objects;
create policy contact_photos_select on storage.objects
    for select to authenticated
    using (bucket_id = 'contact-photos'
           and public.lazarillo_elder_role((storage.foldername(name))[1]) is not null);

drop policy if exists contact_photos_insert on storage.objects;
create policy contact_photos_insert on storage.objects
    for insert to authenticated
    with check (bucket_id = 'contact-photos'
                and public.lazarillo_elder_role((storage.foldername(name))[1]) = 'admin');

-- UPDATE (upsert de la foto): using + with check, para que un admin no pueda
-- renombrar el objeto hacia la carpeta de otra familia.
drop policy if exists contact_photos_update on storage.objects;
create policy contact_photos_update on storage.objects
    for update to authenticated
    using (bucket_id = 'contact-photos'
           and public.lazarillo_elder_role((storage.foldername(name))[1]) = 'admin')
    with check (bucket_id = 'contact-photos'
                and public.lazarillo_elder_role((storage.foldername(name))[1]) = 'admin');

drop policy if exists contact_photos_delete on storage.objects;
create policy contact_photos_delete on storage.objects
    for delete to authenticated
    using (bucket_id = 'contact-photos'
           and public.lazarillo_elder_role((storage.foldername(name))[1]) = 'admin');
