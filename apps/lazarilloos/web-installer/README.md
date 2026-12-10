# Instalador web por USB de LazarilloOS

**Vista previa de desarrollo.** Este primer cambio solo conecta con el móvil y comprueba modelo, versión de Android y nivel de API. No instala, no solicita Device Owner, no toca la nube y no accede a datos personales del móvil. La compatibilidad de un modelo con el modo dedicado no se acredita con esta comprobación.

## Ejecutar sin hardware

Con Node.js 22.12+:

```sh
npm ci
npm test
npm run dev
```

Para la interfaz de prueba, abre la dirección de Vite con `?modo=simulado`. Es un móvil ficticio y no usa USB. Este modo está deshabilitado en el build de producción. `npm run build` genera `dist/`; no publica nada. Para probar con hardware en otro ordenador, servir en una página de nivel superior por HTTPS, no dentro de un marco. `localhost` sirve para desarrollar.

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
