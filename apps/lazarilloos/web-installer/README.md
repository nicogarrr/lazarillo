# Instalador web por USB de LazarilloOS

**Vista previa sin APK oficial habilitado.** El instalador puede comprobar el modelo, versión y nivel de API del móvil por USB. La instalación real no se habilita hasta que exista un APK oficial aprobado y validado. No usa la nube ni lee archivos o cuentas del móvil. Confirmar la conexión no acredita que su fabricante permita el modo dedicado.

## Ejecutar sin hardware

Con Node.js 22.12+:

```sh
npm ci
npm test
npm run dev
```

Para recorrer todo el asistente sin hardware, abre la dirección de Vite con `?modo=simulado` y usa un PIN de prueba. Las operaciones de Android son simuladas y no usan USB. Este modo está deshabilitado en el build de producción. `npm run build` genera `dist/`; no publica nada. Para probar con hardware en otro ordenador, servir en una página de nivel superior por HTTPS, no dentro de un marco. `localhost` sirve para desarrollar.

## Prueba física pendiente

Chrome/Edge de escritorio, Android 9 o posterior, cable de datos y depuración USB. Cerrar Android Studio, `adb` u otro programa que esté usando la conexión. En Windows puede hacer falta el controlador ADB; en Linux, permisos USB de la distribución. No marcar «Permitir siempre» al autorizar. El navegador guarda el permiso USB según su política; esta página no guarda claves ADB ni comunica los datos del móvil a un servidor. Revocar la autorización USB desde los ajustes del móvil y desactivar la depuración al acabar.

Antes de dar por compatible un modelo, probar un Android dedicado físico: cancelación y rechazo de autorizaciones, cable de solo carga / puerto ocupado, desconexión durante la lectura, reconexión, versión válida y aviso para Android anterior a 9. Luego probar aparte la instalación, Device Owner y el quiosco. La simulación no acredita ninguna de esas pruebas de hardware.

## Alternativa existente

Si la web no puede conectar, el flujo de desarrollo existente sigue siendo [`scripts/provision_phone.sh`](../scripts/provision_phone.sh), con las precauciones sobre copia de seguridad y sus propios requisitos. No es un método para saltar bloqueos de Android o del fabricante.

## APK oficial (bloqueado de fábrica)

`official-release.json` está en `null`: permite compilar/probar la comprobación
USB, pero no permite instalar. No hay selector de APK, URL aportada por el
usuario ni excepción para builds locales. Un release autorizado debe fijar en
el repositorio `version`, `apkBytes` y los SHA-256 hexadecimales `apkSha256` y
`signerSha256`. Usar ambos valores revisados para un APK oficial ya firmado;
no generar una clave nueva para actualizar móviles que usen la anterior.

Con las herramientas oficiales de Android (`APKSIGNER`, `AAPT2`) y
`LAZARILLO_RELEASE_APK` apuntando al artefacto autorizado, `npm run build`
verifica tamaño, SHA-256, firma desde Android 9 y nombre de paquete antes de
incluirlo en `dist/`. El navegador vuelve a validar tamaño y SHA-256 antes de
enviar cualquier byte a Android, sin aceptar redirecciones ni otros dominios.
Alojar el contenido de `dist/` junto y por HTTPS; el APK debe estar en la misma
carpeta que la página. Mantener el origen sin código de terceros e impedir
marcos con la cabecera `Content-Security-Policy: frame-ancestors 'none'`.

En Android 9, 10 y 11, la web no inicia un alta nueva: la salida del sistema no
confirma la ausencia de administrador. En ese caso, sigue el respaldo manual.
Puede continuar si el volcado reconoce inequívocamente a LazarilloOS como
administrador existente.

La instalación pide un consentimiento separado. No borra cuentas ni perfiles,
no fuerza un restablecimiento y no sustituye a otro administrador. Si Android
rechaza Device Owner, la app puede quedarse instalada y la web debe informar
que el móvil no está listo. La instalación tampoco acredita el quiosco.

## Comprobación y siguientes pasos

Tras conectar y dar el consentimiento de instalación, un único botón ejecuta
las etapas de descarga, instalación, Device Owner, PIN y quiosco. El PIN se
elige antes de pulsar, no sale por red ni se guarda en el navegador. El flujo
lo envía mediante el receptor ADB existente y espera la confirmación. La app aplica sus políticas dedicadas existentes. La web no modifica por separado roles de llamadas o SMS, no instala APK de terceros, no conecta la nube y no cambia la configuración del hogar. Para un
móvil previamente configurado, conserva el PIN que ya usaba si lo introduces
igual. No se gestionan ni borran cuentas, perfiles o fotos.

La confirmación de quiosco requiere la pantalla de inicio predeterminada de
LazarilloOS, su HomeActivity en primer plano y su tarea en `LOCKED` (no basta
`PINNED`, la lista de permitidos, el proceso vivo o la respuesta de ADB). Si el
fabricante no expone los datos esperados, la página no lo da por listo. Después
pide desactivar la depuración USB automáticamente; si al hacerlo pierde la
conexión antes de verificarlo, pide la comprobación en Ajustes. La guía de
Familia y casa no modifica la nube ni configura espacio, balizas o sensores.

El recorrido de simulación usa respuestas ficticias en desarrollo que pasan
por los mismos pasos de control; no ejecuta ADB, no instala un APK, y no es un
emulador real. Referencia para las formas de salida de Android: AOSP
`LockTaskController` de Android 9 y 14 y `ActivityTaskManagerService` de Android
12 y 14. Las pruebas de host usan fixtures derivados de ese código, no volcados
registrados de hardware.
