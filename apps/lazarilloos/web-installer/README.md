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
