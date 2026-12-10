# Pruebas a mano: volver al inicio al bloquear

Lista para comprobar en su móvil (LazarilloOS como propietario del dispositivo, en modo quiosco) con la app de la
familia a mano. Marca cada casilla al pasarla. Los ajustes tardan hasta 3 minutos en llegar a su móvil (al
instante si tiene la pantalla de inicio delante).

## Antes de empezar

- [ ] La migración `017_return_home_on_lock.sql` está aplicada en la nube.
- [ ] Su móvil tiene la versión nueva de LazarilloOS y está blindado (sin el banner verde de «modo familiar»).
- [ ] WhatsApp está instalado, con sesión abierta, y su botón sale en la pantalla de inicio.
- [ ] Para ver qué hace su móvil por dentro (opcional): `adb logcat -s LazarilloReturnHome` con el móvil por USB.
  Cada vez que decide algo escribe una línea: `back to home (...)` o `not going home (...): <motivo>`.

## Volver al inicio

- [ ] **Al momento**. En la app de la familia: *Volver al inicio al bloquear* = «Al momento». En su móvil abro
  WhatsApp, entro en un chat y apago la pantalla con el botón de encendido. Al encenderla estoy en la pantalla de
  inicio de LazarilloOS, sin que se vea pasar WhatsApp ni su animación.
- [ ] **Al momento, desde una pantalla propia**. Lo mismo dentro de FOTOS o de LLAMAR (marcador): al encender, la
  pantalla de inicio.
- [ ] **Al momento, apagado solo**. Dentro de WhatsApp dejo que la pantalla se apague sola por inactividad → al
  encender, la pantalla de inicio.
- [ ] **Tras unos minutos (1 min), vuelvo pronto**. *Volver al inicio al bloquear* = «Tras unos minutos» y
  *Minutos* = «1 min». Dentro de WhatsApp apago la pantalla y la enciendo a los 20 segundos → sigo en WhatsApp.
- [ ] **Tras unos minutos (1 min), espero**. Dentro de WhatsApp apago la pantalla y espero 2 minutos → al encender
  estoy en la pantalla de inicio.
- [ ] **Tras unos minutos, con el móvil en reposo largo**. Con 5 minutos, apago dentro de WhatsApp, dejo el móvil
  quieto sobre la mesa 15 minutos → al encender, la pantalla de inicio (si se ve WhatsApp un instante antes, anótalo).
- [ ] **No**. *Volver al inicio al bloquear* = «No». Dentro de WhatsApp apago y enciendo → sigo en WhatsApp, como en
  la versión original.

## Llamadas (no se deben cortar nunca)

Con *Volver al inicio al bloquear* = «Al momento»:

- [ ] **Llamada de teléfono al oído**. Desactivo «Manos libres al contestar» para que use el auricular. Le llamo,
  contesta y se acerca el móvil a la oreja (la pantalla se apaga por el sensor) → la llamada sigue, y al separarlo
  sigue viendo la pantalla de llamada con COLGAR.
- [ ] **Llamada de teléfono saliente**. Ella llama desde una cara de la pantalla de inicio y se lo acerca a la oreja
  → igual: no se corta y la pantalla de llamada sigue ahí.
- [ ] **Llamada de voz de WhatsApp**. Le llamo por WhatsApp, contesta y apaga la pantalla (o se lo acerca a la oreja)
  → la llamada sigue y al encender está en la llamada de WhatsApp.
- [ ] **Videollamada de WhatsApp**. Igual con videollamada: apago la pantalla durante la videollamada → no se corta y
  al encender sigue en la videollamada.
- [ ] **Llamada de WhatsApp sonando**. Le llamo por WhatsApp con su pantalla apagada y la enciende mientras suena →
  ve la llamada entrante, no la pantalla de inicio.
- [ ] **Aviso de medicina abierto**. Con un aviso de medicina en pantalla (*Panel técnico > Probar recordatorio*, o
  uno real), apago la pantalla y la enciendo → el aviso sigue ahí.

## Al abrir WhatsApp

- [ ] **Seguir donde lo dejó** (por defecto). *Al abrir WhatsApp* = «Seguir donde lo dejó». Abro WhatsApp, entro en un
  chat, vuelvo a la pantalla de inicio (botón de inicio o apagando la pantalla) y pulso WHATSAPP → se abre en ese chat,
  igual que en la versión original.
- [ ] **Empezar siempre en la lista de chats**. *Al abrir WhatsApp* = «Empezar siempre en la lista de chats». Mismo caso
  → se abre en la lista de chats. Repito dejándolo dentro de los Ajustes de WhatsApp → también la lista de chats.
- [ ] **Con una llamada de WhatsApp en curso, «Seguir donde lo dejó»**. Durante una llamada de WhatsApp vuelvo a la
  pantalla de inicio y pulso WHATSAPP → vuelvo a la llamada, que no se ha cortado.
- [ ] **Con una llamada de WhatsApp en curso, «Empezar siempre en la lista de chats»**. Igual → vuelvo a la llamada, que
  no se ha cortado.
- [ ] **Modo quiosco**. En los dos modos, al salir de WhatsApp con el botón de inicio se vuelve a LazarilloOS y la barra
  de notificaciones sigue bloqueada (no aparece el aviso de «app fijada» ni se sale del quiosco).
- [ ] **El banco no cambia**. Con *Al abrir WhatsApp* = «Empezar siempre en la lista de chats», el botón MI BANCO (si
  está puesto) se sigue abriendo como antes.

## App de la familia

- [ ] En Android y en iPhone, *Su móvil > Al bloquear la pantalla* muestra los dos selectores; «Minutos con la pantalla
  apagada» solo aparece con «Tras unos minutos».
- [ ] Cambio un ajuste en una app y, tras refrescar, la otra app muestra el mismo valor.
- [ ] Con una nube **sin** la migración `017`, los selectores salen atenuados con el aviso «falta aplicar la migración
  017», el resto de ajustes se guardan bien y su móvil sigue funcionando (vuelve al inicio al momento).
