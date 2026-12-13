# Volumen mínimo remoto (PR3 importación AbueloOS v0.3.0)

La familia fija un volumen **mínimo** en el móvil del mayor en tres grupos:
timbre y avisos, llamadas, radio y voz. La persona puede subirlo siempre;
nadie puede bajarlo del mínimo salvo la propia familia al cambiarlo, y
nunca por debajo del suelo de emergencia. La alarma/SOS suena siempre al
máximo.

Origen: AbueloOS (`htsecurity/movil-abuelos`, v0.3.0, commit `0f4425b`,
MIT; ver NOTICE). Reglas puras ya importadas en la PR1: `VolumeLevels`
(móvil) y `VolumeArgs` (familia), con suelos reforzados LazarilloOs.

## Por qué no es el canal de AbueloOS

AbueloOS usa órdenes remotas firmadas (`elder_commands`, HMAC con código de
vinculación, clave anon como contraseña familiar). Lazarillo no tiene ese
canal y su modelo es otro: Supabase Auth + RLS multifamilia (004), device
claim por mayor (010/011). Importar el modelo de AbueloOS debilitaría el
RLS, así que el volumen va sobre el canal existente:

- `elder_volume_settings` (migración **026**; nació como 022 en #245 y se
  renumeró al colisionar con la 022 de escalado de avisos de #244): una fila
  por mayor. Solo un **admin** de su familia escribe; leen admin/viewer y
  el device de ese mayor. El device no puede bajar su propio mínimo.
  Sin fila = 100/100/100 (el comportamiento actual).
- `elder_volume_notices`: avisos del móvil a la familia (`applied`,
  `forced`). Solo escribe el device de ese mayor; la familia lee. Único
  por (mayor, tipo, grupo, día) con contador: un aviso por grupo y día.
- Sin grants para `anon`. Test: `supabase/tests/test_026_remote_volume.sql`.

## Suelo de emergencia (no negociable)

Timbre ≥ 50 %, llamadas ≥ 40 %, radio/voz ≥ 30 %, pasos de 10, máximo
100. Está en los CHECK de la 026 y en `VolumeLevels`/`VolumeArgs`: una
escritura bajo el suelo se **rechaza entera** con motivo («el timbre tiene
que estar entre 50 y 100 %»), no se recorta en silencio. Cambiar el suelo
exige nueva versión de la app y nueva migración.

## Comportamiento en el móvil

- Tras flag `remote_volume_enabled`, **apagado por defecto**: apagado, el
  móvil sigue poniendo todo al 100 % como hasta ahora.
- `FamilySyncClient` baja los mínimos en cada sync; sin la 026 en la nube
  conserva el último estado bueno (fail-closed) y el sync sigue.
- Mínimos nuevos: se aplican exactos una vez fuera de silencio temporal
  (pueden bajar un grupo que estaba por encima, nunca bajo el suelo). En
  silencio (iglesia/clínica/1 h) esperan a que expire.
- Después solo se sube: lo que la persona suba a mano se respeta.
- Forzado: un grupo por debajo de su mínimo fuera de silencio se restaura
  en la siguiente comprobación y se encola un aviso `forced` por grupo y
  día (con contador si se repite y cola offline) para la familia:
  «El volumen del timbre estaba por debajo del mínimo y lo hemos vuelto a
  subir». Sin contenido: grupo, día y hora.
- Lógica pura en `RemoteVolume` (probada en `RemoteVolumeTest`); quien
  toca `AudioManager` es `LazarilloCoreService.enforceRemoteVolume`.

## Familia

`RemoteVolumeCard` (familia Android e iOS): modelo puro tras flag
(`ENABLED=false` en Android, `enabled = false` en iOS), pasos de 10
sin ofrecer valores bajo el suelo, payload del upsert a
`elder_volume_settings` y texto del aviso de forzado, probado en
`RemoteVolumeCardTest`/`RemoteVolumeCardTests`. Ya está pintada en
Estado en ambas apps (`StatusScreen.volumeCard` / `VolumeCard` en
`StatusTab`: grupos con −/+, resumen, suelo explicado, guardar solo
con cambios y avisos de forzado recientes; lectura y escritura por
`FamilyStore`), pero con el flag apagado no se muestra ni se envía
nada hasta seguir el orden de activación de abajo. En iOS, con el
flag apagado ni siquiera se lee la tabla. Escrita sin compilar, como
el resto de iOS.

## Activación (orden)

1. Aplicar la migración 026 en la nube y pasar `test_026_remote_volume.sql`.
2. Publicar móvil + familia con el flag aún apagado; verificar que nada
   cambia en un móvil desplegado.
3. Encender `RemoteVolumeCard.ENABLED`/`enabled` (Android/iOS) y
   `remote_volume_enabled` en un
   móvil de prueba; comprobar en Android 9–13: mínimo aplicado, subir a
   mano respetado, bajar con botones físicos restaurado + un aviso/día,
   silencio temporal sin aviso y aplicación al expirar, alarma al máximo.
4. Solo entonces encender para el resto.

## Límites conocidos

- Sin firma HMAC: la autorización es RLS (admin escribe, device lee). Quien
  tenga sesión admin de la familia puede cambiar los mínimos dentro del
  suelo; es el mismo nivel de confianza que contactos o recordatorios.
- El aviso `applied` está en el esquema pero el móvil aún no lo emite; la
  familia ve el cambio en `updated_at` de settings.
- SOS forzando máximo durante la urgencia con restauración posterior:
  la alarma ya va siempre al 100 %; el forzado de timbre en SOS queda
  fuera de esta PR.
