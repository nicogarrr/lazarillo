# Aprovisionamiento QR del kiosco (opcional)

Estado a 2026-12-10. Este documento describe el camino **opcional** para dejar
un móvil nuevo o reseteado como Device Owner sin USB, usando el QR de
aprovisionamiento de Android. **No está probado**: no hay móvil reseteado, APK
alojado en HTTPS ni validación OEM en esta rama. El camino soportado y ya
existente sigue siendo `apps/lazarilloos/scripts/provision_phone.sh` por USB.

## 1. Cuándo tiene sentido

- El móvil se va a entregar como kiosco, no como modo simple.
- Está recién sacado de la caja o reseteado de fábrica.
- El APK está firmado, alojado en una URL HTTPS y su certificado de firma está
  fijado por checksum.
- Se acepta que el QR se prueba primero en un móvil de laboratorio.

Si el móvil ya está configurado con una cuenta Google o datos del mayor, el QR
de aprovisionamiento no es el camino: hay que resetear o usar el USB.

## 2. Diferencia con el QR familiar

| QR | Para qué | Contenido |
|---|---|---|
| QR familiar | Compartir familia, mayor, perfil y datos de vinculación con la app Familia | JSON `lazarillo.family-link` + deep link; ver [ONBOARDING-PRODUCTO.md](ONBOARDING-PRODUCTO.md) |
| QR de aprovisionamiento | Convertir un móvil reseteado en Device Owner e instalar el APK | Extras `android.app.extra.PROVISIONING_*`; este documento |

No son intercambiables. El QR familiar no activa Device Owner ni instala APKs.

## 3. Contrato de extras de Android

El QR contiene un objeto JSON con claves de `android.app.extra.*`. El valor de
cada clave es el que Android entrega al asistente de bienvenida.

| Extra | Tipo | Ejemplo | Obligatorio |
|---|---|---|---|
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME` | texto | `org.lazarillo.os/.LazarilloDeviceAdminReceiver` | sí |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION` | texto HTTPS | `https://descargas.example/lazarilloos.apk` | sí |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM` | texto base64url | SHA-256 del APK, sin relleno | sí |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM` | texto base64url | SHA-256 del certificado X.509 de firma, sin relleno | sí |
| `android.app.extra.PROVISIONING_SKIP_ENCRYPTION` | booleano | `true` | no |
| `android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED` | booleano | `true` | no |
| `android.app.extra.PROVISIONING_MODE` | texto | `android.app.extra.PROVISIONING_MODE_FULLY_MANAGED_DEVICE` | Android 12+; **sin verificar** |

Notas:

- El `component name` debe existir en el APK y ser un `DeviceAdminReceiver`.
  El actual es `LazarilloDeviceAdminReceiver`.
- `PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM` es el SHA-256 de **los bytes del
  APK**, codificado en base64 URL-safe sin `=`.
- `PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM` es el SHA-256 del
  **certificado de firma X.509** (el primero del APK), no del APK entero.
  El generador acepta el certificado en PEM o un checksum ya calculado.
- La URL del APK debe ser HTTPS, accesible sin autenticación y servir el APK
  completo. No se ha probado ningún hosting concreto.
- El APK debe estar firmado con la clave de release. Si se cambia la clave, hay
  que rotar el checksum y volver a probar; no se puede actualizar por encima de
  la firma anterior.

## 4. Generador

`scripts/qr_provisioning.py` no necesita dependencias para construir el JSON.
El PNG es opcional y solo se genera si el operador instala `qrcode`:

```bash
python scripts/qr_provisioning.py provision \
  --apk apps/lazarilloos/lazarilloos.apk \
  --apk-url https://descargas.example/lazarilloos.apk \
  --cert-pem /ruta/fuera/del/repo/release-cert.pem \
  --out /ruta/fuera/del/repo/provisioning.json \
  --png /ruta/fuera/del/repo/provisioning.png
```

Si no se quiere instalar `qrcode`, se escribe el JSON y se usa cualquier
generador QR externo que acepte el texto exacto. El repo no guarda claves,
certificados privados ni `.env`.

Ejemplo de payload (marcadores, no valores reales):

```json
{
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME": "org.lazarillo.os/.LazarilloDeviceAdminReceiver",
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION": "https://descargas.example/lazarilloos.apk",
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM": "BASE64URL_SHA256_APK",
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM": "BASE64URL_SHA256_CERT",
  "android.app.extra.PROVISIONING_SKIP_ENCRYPTION": true,
  "android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED": true
}
```

## 5. Qué falta para que funcione de verdad

1. **DPC/actividad de aprovisionamiento**: el APK actual declara un
   `DeviceAdminReceiver`, pero no una actividad de DPC que gestione
   `ACTION_PROVISION_MANAGED_DEVICE` ni los flujos de Android 12+. Hay que
   confirmar en un móvil reseteado si el receptor actual basta; si no, añadir la
   actividad y los extras que pida el asistente.
2. **APK alojado**: URL HTTPS estable, sin login, con el APK firmado de release
   y el mismo certificado del checksum. No se ha desplegado.
3. **Certificado de firma**: el checksum debe salir del certificado del APK
   final. No se guarda la clave ni el certificado privado en el repo.
4. **Probarlo en un móvil reseteado**: el QR se escanea en la pantalla de
   bienvenida, no dentro de Android ya configurado.
5. **OEM**: Samsung/Xiaomi/Motorola/etc. pueden cambiar el asistente, el
   launcher o el soporte de QR. Ver [OEM-TEST-MATRIX.md](OEM-TEST-MATRIX.md).
6. **Android 12+**: decidir si hace falta `PROVISIONING_MODE`, el bundle de
   extras del admin y la integración del DPC. **NO PROBADO**.

## 6. Prueba pendiente (checklist)

En un móvil de laboratorio, reseteado y sin cuenta Google:

1. Firmar el APK con la clave de release y calcular checksums.
2. Publicar el APK en HTTPS y generar el JSON/QR.
3. En la pantalla de bienvenida, escanear el QR.
4. Comprobar: descarga, instalación, Device Owner
   (`adb shell dumpsys device_policy`), launcher persistente, permisos
   automáticos, roles y `LockTask`.
5. Repetir en cada OEM de la matriz.
6. Registrar resultado, versión de Android, modelo, build y fallos.

Hasta que eso ocurra, cualquier afirmación de que el QR funciona es falsa.
