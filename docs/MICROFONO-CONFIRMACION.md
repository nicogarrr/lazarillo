# Micrófono de confirmación: «TOCA Y DI QUE SÍ»

Confirmar una medicina (o que ya se ha levantado) diciendo «sí», sin
escucha continua. Pensado para quien le cuesta acertar en el botón
gigante pero puede tocar una vez y hablar.

## Cómo se usa

En la pantalla de recordatorio de medicina y en la del despertador,
debajo del botón gigante verde, aparece **🎤 TOCA Y DI QUE SÍ** si el
móvil tiene reconocedor de voz (si no lo tiene, el botón ni aparece y
la pantalla es la de siempre).

1. Ella toca el botón. Solo entonces se pide el permiso de micrófono
   (la primera vez) y solo con el permiso concedido se abre el
   micrófono, para un único turno de escucha.
2. El botón pasa a **🎤 TE ESCUCHO… DI QUE SÍ** y el móvil calla lo
   suyo (timbre, voz y grabación familiar) para no oírse a sí mismo.
3. Si dice «sí» (o «ya me la tomé», «vale, hecho», «ya me he
   levantado»…), se confirma por **la misma vía que el botón gigante**:
   misma marca local, misma reprogramación, mismo cierre del aviso de
   sin confirmar (027) y mismo aviso a la familia.
4. Si dice «no» / «todavía no» / «luego», no se marca nada y se le
   dice por voz qué puede tocar. Si no se oyó claro, hay error o
   pasan 10 segundos, el turno se cierra y quedan los botones de
   siempre. Cada escucha nueva exige un toque nuevo.

## Sin escucha continua, por construcción

- No hay servicio en segundo plano, palabra de activación ni reinicio
  automático tras un error. El `SpeechRecognizer` se crea en el toque
  y se destruye al primer resultado, error, timeout (watchdog de
  10 s) o al salir de la pantalla / confirmar por botón.
- Sin resultados parciales: solo se interpreta la frase final.
- Mientras escucha se marca `MicBusy`, así la voz ambiente no habla
  encima del turno.
- La negación gana siempre: si cualquier hipótesis del reconocedor
  contiene «no» (o «luego», «después», «avísame»), el veredicto es
  NO aunque también se oiga un «sí». Una medicina nunca se marca por
  una frase ambigua; ante la duda no se confirma y quedan los botones.
  Tras un «sí» la sesión queda cerrada: no se confirma dos veces.
- El SOS no usa voz: cancelar una petición de ayuda sigue siendo solo
  con toques deliberados.

Código: `VoiceConfirmCore` (lógica pura: interpretación sí/no y
máquina de estados del turno, probada en `VoiceConfirmCoreTest`) y
`VoiceConfirm` (pegamento Android) en `apps/lazarilloos`. Permiso
`RECORD_AUDIO` en el manifiesto, pedido en tiempo de ejecución tras el
toque; `<queries>` de `android.speech.RecognitionService` para que
Android 11+ deje ver el reconocedor.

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
- Un «sí» de otra persona o de la tele dentro del turno tocado
  confirmaría: el toque previo es la puerta, no hay identificación de
  voz. Por eso el turno es corto, único y con la negación ganando.
