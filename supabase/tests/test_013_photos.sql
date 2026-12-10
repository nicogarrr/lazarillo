-- Test de la migración 013 (fotos de contactos, bucket contact-photos).
-- Usuarios de test_004: A1=1111 admin F1, V1=2222 viewer F1, D1=3333 device F1,
-- A2=4444 admin F2 (mayor 'rosa'), Z=5555 fuera. Mayor de F1: 'carmen'.
\set ON_ERROR_STOP on
create or replace function test_assert(cond boolean, msg text) returns void
language plpgsql as $$ begin
  if cond is not true then raise exception 'ASSERT FAILED: %', msg; end if;
  raise notice 'ok: %', msg; end $$;

-- Datos como superusuario (el servicio de Storage escribe sin RLS).
reset role;
insert into storage.objects (bucket_id, name) values
  ('contact-photos','carmen/c1.jpg'), ('contact-photos','rosa/r1.jpg'),
  ('otro-bucket','carmen/x.jpg');
select test_assert((select public from storage.buckets where id='contact-photos') = false, 'bucket privado');
select test_assert((select file_size_limit from storage.buckets where id='contact-photos') = 524288, 'limite 512 KB');
select test_assert((select allowed_mime_types from storage.buckets where id='contact-photos') = array['image/jpeg','image/png','image/webp'], 'solo imagenes');

-- anon: nada.
set role anon;
select test_assert((select count(*) from storage.objects) = 0, 'anon no ve objetos');
do $$ begin
  insert into storage.objects (bucket_id,name) values ('contact-photos','carmen/anon.jpg');
  raise exception 'FAIL anon inserto';
exception when insufficient_privilege or others then
  if sqlerrm like '%row-level security%' or sqlerrm like '%permission denied%' then raise notice 'ok: anon no sube';
  else raise; end if; end $$;

-- viewer F1: lee los de su mayor, no escribe.
reset role; set role authenticated;
set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
select test_assert((select count(*) from storage.objects where name='carmen/c1.jpg') = 1, 'viewer lee foto de su mayor');
select test_assert((select count(*) from storage.objects where name='rosa/r1.jpg') = 0, 'viewer no ve otra familia');
select test_assert((select count(*) from storage.objects where bucket_id='otro-bucket') = 0, 'otro bucket no visible');
do $$ begin
  insert into storage.objects (bucket_id,name) values ('contact-photos','carmen/v.jpg');
  raise exception 'FAIL viewer inserto';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: viewer no sube'; else raise; end if; end $$;

-- device F1: lee, no escribe.
set request.jwt.claim.sub = '33333333-3333-3333-3333-333333333333';
select test_assert((select count(*) from storage.objects where name='carmen/c1.jpg') = 1, 'device lee la foto');
do $$ begin
  insert into storage.objects (bucket_id,name) values ('contact-photos','carmen/d.jpg');
  raise exception 'FAIL device inserto';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: device no sube'; else raise; end if; end $$;

-- admin F1: sube a su mayor, no a otra familia, no a otro bucket.
set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
insert into storage.objects (bucket_id,name) values ('contact-photos','carmen/c2.jpg');
select test_assert((select count(*) from storage.objects where name='carmen/c2.jpg') = 1, 'admin sube a su mayor');
do $$ begin
  insert into storage.objects (bucket_id,name) values ('contact-photos','rosa/hack.jpg');
  raise exception 'FAIL admin inserto en otra familia';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: admin no sube a otra familia'; else raise; end if; end $$;
do $$ begin
  insert into storage.objects (bucket_id,name) values ('otro-bucket','carmen/y.jpg');
  raise exception 'FAIL admin inserto en otro bucket';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: admin no usa otro bucket'; else raise; end if; end $$;
-- Sin carpeta (nombre plano): foldername vacío, rol null, rechazado.
do $$ begin
  insert into storage.objects (bucket_id,name) values ('contact-photos','plano.jpg');
  raise exception 'FAIL admin inserto sin carpeta';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: sin carpeta rechazado'; else raise; end if; end $$;
-- UPDATE propio ok; renombrar a otra familia: 0 filas/with check (assert estado).
update storage.objects set name='carmen/c1b.jpg' where name='carmen/c1.jpg';
select test_assert((select count(*) from storage.objects where name='carmen/c1b.jpg') = 1, 'admin renombra dentro de su mayor');
do $$ begin
  update storage.objects set name='rosa/robada.jpg' where name='carmen/c1b.jpg';
  raise exception 'FAIL admin movio a otra familia';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: with check impide mover'; else raise; end if; end $$;
update storage.objects set name='carmen/c1.jpg' where name='carmen/c1b.jpg';
-- UPDATE/DELETE ajeno: silencioso, assert estado.
update storage.objects set name='rosa/zz.jpg' where name='rosa/r1.jpg';
delete from storage.objects where name='rosa/r1.jpg';
reset role;
select test_assert((select count(*) from storage.objects where name='rosa/r1.jpg') = 1, 'admin F1 no toca objeto de F2 (update/delete)');
set role authenticated; set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
delete from storage.objects where name='carmen/c2.jpg';
reset role;
select test_assert((select count(*) from storage.objects where name='carmen/c2.jpg') = 0, 'admin borra el suyo');

-- Mover a la carpeta de un mayor donde el admin es solo viewer: solo frena el with check.
-- (Se da a A1 rol viewer en 'rosa' para el ensayo.)
reset role;
insert into public.family_members (family_id, user_id, role, display_name)
select e.family_id, '11111111-1111-1111-1111-111111111111', 'viewer', 'A1 viewer en F2'
from public.elders e where e.id = 'rosa' on conflict do nothing;
set role authenticated; set request.jwt.claim.sub = '11111111-1111-1111-1111-111111111111';
do $$ begin
  update storage.objects set name='rosa/movido.jpg' where name='carmen/c1.jpg';
  raise exception 'FAIL admin movio a mayor donde es viewer';
exception when others then
  if sqlerrm like '%row-level security%' then raise notice 'ok: with check frena mover a carpeta de viewer'; else raise; end if; end $$;
reset role;
select test_assert((select count(*) from storage.objects where name='carmen/c1.jpg') = 1, 'objeto sigue en su sitio');

-- Bucket precreado público: el re-run de la migración lo deja privado.
update storage.buckets set public = true, file_size_limit = 1, allowed_mime_types = null where id='contact-photos';
\i ../migrations/013_contact_photos.sql
select test_assert((select public from storage.buckets where id='contact-photos') = false, 'rerun corrige bucket publico');
select test_assert((select file_size_limit from storage.buckets where id='contact-photos') = 524288, 'rerun restaura limite');

-- viewer no borra ni actualiza (estado).
set role authenticated; set request.jwt.claim.sub = '22222222-2222-2222-2222-222222222222';
delete from storage.objects where name='carmen/c1.jpg';
update storage.objects set name='carmen/vv.jpg' where name='carmen/c1.jpg';
reset role;
select test_assert((select count(*) from storage.objects where name='carmen/c1.jpg') = 1, 'viewer no borra ni renombra');

-- Z fuera de todo: nada.
set role authenticated; set request.jwt.claim.sub = '55555555-5555-5555-5555-555555555555';
select test_assert((select count(*) from storage.objects) = 0, 'Z no ve nada');
reset role;
