# Pruebas a mano: despertador de la propia mayor

Lista para comprobar en su móvil (LazarilloOS como propietario del dispositivo, en modo quiosco) con la app de
la familia a mano. Marca cada casilla al pasarla. Los cambios de la app de la familia tardan hasta 3 minutos en
llegar a su móvil (al instante si tiene la pantalla de inicio delante).

## Antes de empezar

- [ ] La migración `018_elder_alarms.sql` está aplicada en la nube.
- [ ] Su móvil tiene la versión nueva de LazarilloOS y está blindado (sin el banner verde de «modo familiar»).
- [ ] En la app de la familia, *Su móvil > Despertador*: «Puede poner alarmas» encendido y máximo = 2.
- [ ] Hay al menos una medicina puesta, para comprobar al final que sigue igual.

## Ella pone y quita alarmas

- [ ] La pantalla de inicio tiene el botón **DESPERTADOR** (si los botones quedan impares, sale AYUDA para
  completar la fila, como siempre).
- [ ] Al entrar, sin alarmas, ve el editor con la hora en números enormes, + arriba y − abajo de las horas y de los
  minutos, y un solo **GUARDAR**. No aparece ninguna rueda, teclado ni ventana del sistema.
- [ ] Un roce rápido sobre + no cambia nada; una pulsación de verdad suma (vibra y hace clic).
- [ ] Las horas cambian de una en una y los minutos de 15 en 15 (pasan de 45 a 00 y de 00 a 45).
- [ ] Pone las 8:30 y pulsa GUARDAR → su móvil dice «Te despertaré a las ocho y media de la mañana» y aparece la
  tarjeta «⏰ 8:30» con QUITAR.
- [ ] La cabecera de la pantalla de inicio muestra «⏰ Mañana 8:30» (o «⏰ Hoy 8:30» si aún no han dado).
- [ ] Pulsa QUITAR en esa tarjeta → dice «He quitado la alarma de las ocho y media de la mañana», la tarjeta
  desaparece y la cabecera ya no muestra la alarma.
- [ ] Intenta poner dos veces la misma hora → no la guarda y lo dice en pantalla y en voz alta («Ya tienes una alarma
  a…»).

## Suena con el móvil bloqueado

- [ ] Pone una alarma para dentro de 2 o 3 minutos, apaga la pantalla y deja el móvil quieto → a su hora se enciende
  la pantalla con fondo ámbar y ☀️, suena el mismo sonido que los avisos de medicina y dice y lee «Buenos días,
  {nombre}. Hoy es {día}, {fecha}».
- [ ] Sale un único botón **¡YA ME HE LEVANTADO!**, sin posponer. Al pulsarlo deja de sonar y la pantalla se cierra.
- [ ] En la app de la familia, tras refrescar, esa alarma dice «Apagada hoy a las {hora}».
- [ ] Otra alarma que nadie apaga → a los 10 minutos deja de sonar (la pantalla puede seguir con el saludo).
- [ ] Al día siguiente vuelve a sonar a la misma hora (se repite cada día).

## La ve la familia

- [ ] En *Medicinas*, la alarma que puso ella sale en **Despertadores**, con «Puesta por ella», y **no** en la lista
  de medicinas.
- [ ] La familia la borra (Android: mantener pulsado; iPhone: deslizar a la izquierda) → tras sincronizar
  desaparece de su pantalla de DESPERTADOR y ya no suena.
- [ ] La familia añade un despertador a las 9:00 → suena en su móvil; en su pantalla de DESPERTADOR no aparece (solo
  ve las que ha puesto ella) y no cuenta para su máximo.
- [ ] La familia cambia la hora de una alarma suya → suena a la hora nueva.
- [ ] Lo de arriba, en Android y en iPhone; lo que cambia una app se ve en la otra tras refrescar.

## Sin internet y al reiniciar

- [ ] Con el móvil en modo avión (o sin WiFi ni datos), pone una alarma → la guarda y lo dice igual, y suena a su
  hora.
- [ ] Al volver la conexión, en unos minutos aparece en la app de la familia como «Puesta por ella».
- [ ] Sin conexión, quita una alarma que ya estaba en la nube → al volver la conexión desaparece también de la app de
  la familia.
- [ ] Pone una alarma, reinicia el móvil y no lo toca → suena a su hora.

## Límites y horas raras

- [ ] Con máximo = 2 y dos alarmas suyas, entra en DESPERTADOR → ve sus dos tarjetas y un aviso en pantalla y en voz
  «Ya tienes 2 alarmas. Quita una para poner otra.»; no puede guardar una tercera.
- [ ] Con máximo = 1: «Ya tienes tu alarma. Quítala para poner otra.»
- [ ] Una alarma a las 3:00 → la confirma como «las tres de la madrugada» y suena a las 3:00.
- [ ] Una alarma a las 0:00 y otra a las 12:45 → las dice como «las doce de la noche» y «la una menos cuarto de la
  tarde» y suenan a su hora.

## «Puede poner alarmas» apagado

- [ ] La familia apaga «Puede poner alarmas» → el botón DESPERTADOR desaparece de su pantalla de inicio (y de la
  vista previa de la app de la familia).
- [ ] Las alarmas que ya tenía siguen sonando y la cabecera sigue mostrando la próxima.
- [ ] Al volverlo a encender, el botón vuelve con sus alarmas.

## Durante una llamada

- [ ] Pone una alarma para dentro de 2 minutos y la llamo antes por teléfono → cuando llega la hora la llamada no se
  corta ni se tapa (ese día esa alarma no suena).
- [ ] Lo mismo con una llamada de WhatsApp en curso.

## Las medicinas siguen igual

- [ ] Un aviso de medicina suena a su hora con su pantalla y su «¿Te la has tomado ya?» de siempre, y al confirmarlo
  la familia lo ve como «Tomada».
- [ ] El aviso suave de medicina después de una llamada sigue funcionando; un despertador nunca sale así.
- [ ] En la app de la familia, la cuenta de «tomas confirmadas» solo cuenta medicinas, no despertadores.

## Nube sin la migración 018

- [ ] Con una nube **sin** la migración `018`: en la app de la familia, *Su móvil > Despertador* y «Añadir
  despertador» salen atenuados con el aviso «falta aplicar la migración 018», y el resto de ajustes y las medicinas
  se guardan bien.
- [ ] Su móvil sigue sincronizando medicinas y contactos. Las alarmas que pone ella suenan, y se suben solas cuando
  se aplica la migración.
