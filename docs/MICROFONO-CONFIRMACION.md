# Micrófono de confirmación de recordatorios

El micrófono solo aparece si el móvil tiene reconocedor de voz. El botón
grande y la opción de aplazar una toma siguen disponibles sin permiso de
micrófono.

## Cómo se usa

1. Un toque pide el permiso, si hace falta, y abre un solo turno. Se
   silencian el timbre, el aviso hablado y la grabación familiar.
2. En una **toma** el botón pide **«Ya me la tomé»**. También se aceptan
   variantes completas como «Sí, ya me la he tomado». «Sí», «creo que sí»,
   «estoy despierta» y «¿ya me la tomé?» no sirven. El **despertador** y
   el **aviso de ayunas** permiten reconocer el aviso sin declarar una toma.
3. La voz y el botón pasan por la misma comprobación. Solo se registra una
   vez el aviso mostrado, para ese perfil y día. Si cambió la hora, el
   título, el tipo o el perfil, si se borró el aviso o si caducó, no se
   registra en su lugar otra toma ni se avisa a la familia de una confirmación.
4. Si no se oyó claro, no se registra nada. Quedan los botones y se puede
   volver a tocar el micrófono. No hay un segundo intento automático.

## Sin escucha continua

- No hay servicio en segundo plano ni palabra de activación. Se destruye
  el reconocedor tras el primer resultado final, un error, el límite de
  10 s, al salir de la pantalla o al recibir otro aviso. Un resultado
  anterior no puede confirmar ni cerrar una escucha nueva.
- Se ignoran resultados parciales. Todas las alternativas finales tienen
  que expresar la confirmación correspondiente. Una negación prevalece y
  cualquier alternativa ambigua impide registrar una toma.
- `MicBusy` evita que la voz ambiente hable encima de ese turno.
- El SOS no usa voz: cancelar una petición de ayuda sigue siendo solo
  con toques deliberados.

Código: `VoiceConfirmCore`, `VoiceConfirm` y `ReminderActivity` en
`apps/lazarilloos`. Las pruebas de `ReminderVoiceTest` usan un reconocedor
simulado y datos ficticios. El permiso `RECORD_AUDIO` se pide en tiempo
de ejecución tras el toque.

## Privacidad

- Se prefiere el reconocedor **en el dispositivo** (Android 12+, si
  tiene español): el audio no sale del móvil. Si no está o no tiene
  el idioma, se usa el reconocedor por defecto del sistema, que puede
  procesar el audio en el proveedor del dispositivo (p. ej. Google).
  La app no graba, guarda ni sube audio en ningún caso; solo recibe
  el texto reconocido y lo descarta tras el veredicto.
- Revocar: Ajustes → Aplicaciones → LazarilloOS → Permisos →
  Micrófono → No permitir. Sin permiso, tocar el botón lo vuelve a
  pedir una vez y, si se deniega, se le dice por voz que toque el
  botón grande. Nada más del kiosco usa el micrófono.

## Límites honestos

- Sin móvil real probado todavía: falta validar en el piloto que el
  reconocedor del dispositivo concreto tiene español (en el
  dispositivo o por defecto), que oye bien a la mayor con la tele de
  fondo y que el diálogo de permiso no la desorienta la primera vez
  (ideal: concederlo la familia al provisionar, tocando el botón una
  vez en la pantalla de prueba de medicina).
- Una frase completa oída de otra persona o de la televisión, o un error
  del reconocedor que omita una negación o una pregunta, siguen siendo
  posibles. El sistema no identifica al hablante ni comprueba físicamente
  la toma. Las pruebas de software no sustituyen una prueba de voz real.
