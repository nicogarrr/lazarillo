# QR provisioning de Device Owner para LazarilloOS

Estado: **NO IMPLEMENTADO** y **NO PROBADO** en un móvil real. Esta rama añade
solo un generador de payload JSON y sus tests; no convierte LazarilloOS en un
DPC descargable ni demuestra que el QR funcione. Fecha: 2026-12-10, base
`main` `37de5937`.

Etiquetas: **LEÍDO** (código/documentación), **MEDIDO** (test local),
**NO PROBADO** (sin dispositivo) y **DISEÑO** (propuesta).

## 1. Qué es y qué no es

El aprovisionamiento por QR de Android permite configurar un móvil recién
restablecido como **Device Owner** escaneando un código durante la bienvenida.
El QR no es una app: es un JSON con la ubicación del APK del DPC, un checksum y
extras. El setup de Android descarga e instala el APK, arranca el flujo de
aprovisionamiento y el DPC aplica las políticas.

En este repositorio:

- **Sí existe** un `DeviceAdminReceiver` y las políticas de kiosco que se usan
  cuando ADB ya ha hecho `dpm set-device-owner`.
- **No existe** el flujo de provisioning por QR: no hay activities para
  `ACTION_GET_PROVISIONING_MODE` ni `ACTION_ADMIN_POLICY_COMPLIANCE`, no se
  leen `ADMIN_EXTRAS`, no hay APK publicado ni canal de actualización.
- **Sí existe** un generador de payload sin dependencias:
  [`apps/lazarilloos/tools/qr_provisioning.py`](../apps/lazarilloos/tools/qr_provisioning.py),
  con tests en
  [`apps/lazarilloos/tools/test_qr_provisioning.py`](../apps/lazarilloos/tools/test_qr_provisioning.py).
  Genera el JSON, no la imagen QR.

## 2. Cómo funciona el flujo oficial

1. El móvil se restablece de fábrica y queda sin cuentas ni Device Owner.
2. En la bienvenida se toca 6 veces el mismo punto para abrir el lector QR.
3. Se conecta a internet (Wi-Fi o datos). En Android 7-8 el setup puede
   descargar el lector; en Android 9+ suele venir preinstalado.
4. Se escanea el QR.
5. El setup descarga el APK desde la URL HTTPS, verifica el checksum y lo
   instala.
6. El sistema inicia el aprovisionamiento de Device Owner. En versiones
   antiguas usa `ACTION_PROVISION_MANAGED_DEVICE`; desde Android 12 el DPC debe
   atender `ACTION_GET_PROVISIONING_MODE` y `ACTION_ADMIN_POLICY_COMPLIANCE`.
7. El DPC aplica las políticas y el setup termina.
8. La familia configura PIN y nube. **Este paso no está resuelto sin PC** en la
   app actual.

Requisitos oficiales:

- Android 7.0+ para QR; esta app sube el mínimo a **Android 9** por
  `minSdkVersion=28` [LEÍDO: `AndroidManifest.xml`].
- GMS y Play Services para el lector QR y el flujo de setup; un AOSP puro o un
  Huawei sin GMS no es un camino fiable.
- Móvil restablecido de fábrica. El Device Owner no se puede poner después de
  la configuración inicial.
- APK firmado y alojado en una URL HTTPS directa.
- Un checksum del paquete o de la firma.
- Un DPC que implemente el flujo. La app actual no lo implementa.

## 3. Payload

### 3.1 Claves

| Clave | Obligatoria | Contenido |
|---|---|---|
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME` | Sí | `paquete/clase` del `DeviceAdminReceiver`, por ejemplo `org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver` |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION` | Si el DPC no está ya instalado | URL HTTPS directa al APK |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM` | Una de las dos | SHA-256 del APK en base64url |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM` | Una de las dos | SHA-256 de la firma del APK en base64url |
| `android.app.extra.PROVISIONING_WIFI_SSID` | Recomendada | SSID para que el setup tenga red |
| `android.app.extra.PROVISIONING_WIFI_PASSWORD` | Si la red lo pide | Contraseña Wi-Fi; queda visible en el QR |
| `android.app.extra.PROVISIONING_WIFI_SECURITY_TYPE` | Opcional | `NONE`, `WPA`, `WEP` o `EAP` |
| `android.app.extra.PROVISIONING_LOCALE` | Opcional | Por ejemplo `es-ES` |
| `android.app.extra.PROVISIONING_TIME_ZONE` | Opcional | Por ejemplo `Europe/Madrid` |
| `android.app.extra.PROVISIONING_SKIP_ENCRYPTION` | Opcional | Booleano; no se recomienda cambiarlo sin probarlo |
| `android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED` | Opcional | Booleano; deja las apps del sistema |
| `android.app.extra.PROVISIONING_ADMIN_EXTRAS_BUNDLE` | Opcional | Objeto con extras para el DPC; hoy la app los ignora |
| `android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_COOKIE_HEADER` | Opcional | Cookie HTTP para descargar el APK |

No se deben usar a la vez el checksum del paquete y el de la firma: Android
pide uno de los dos. El del paquete cambia con cada build; el de la firma se
mantiene mientras no se cambie la clave.

### 3.2 Checksums

El checksum es SHA-256 en **base64 URL-safe**. Para el APK:

```bash
# Linux/macOS
openssl dgst -sha256 -binary lazarilloos.apk \
  | openssl base64 -A \
  | tr '+/' '-_' \
  | tr -d '='
```

En Python, sin dependencias:

```python
import base64, hashlib
digest = hashlib.sha256(open("lazarilloos.apk", "rb").read()).digest()
print(base64.urlsafe_b64encode(digest).decode().rstrip("="))
```

Para la firma, el checksum es el SHA-256 del certificado de firma, no el del
APK. Se puede obtener con `apksigner`:

```bash
apksigner verify --print-certs lazarilloos.apk
# la línea "SHA-256 digest" es hexadecimal; hay que pasarla a base64url
```

El generador acepta un checksum de paquete calculado desde el APK
(`--apk`) o un checksum de firma ya calculado (`--signature-checksum`). No
calcula el de la firma solo: no parsea certificados. Eso es deliberado para no
inventar una verificación que no se ha probado.

### 3.3 Ejemplo de JSON

Con el checksum del APK:

```json
{
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME": "org.lazarillo.os/org.lazarillo.os.LazarilloDeviceAdminReceiver",
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION": "https://example.org/lazarilloos-2.0.apk",
  "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_CHECKSUM": "REEMPLAZAR-CON-SHA256-BASE64URL-DEL-APK",
  "android.app.extra.PROVISIONING_WIFI_SSID": "Casa",
  "android.app.extra.PROVISIONING_WIFI_PASSWORD": "REEMPLAZAR",
  "android.app.extra.PROVISIONING_WIFI_SECURITY_TYPE": "WPA",
  "android.app.extra.PROVISIONING_LOCALE": "es-ES",
  "android.app.extra.PROVISIONING_TIME_ZONE": "Europe/Madrid",
  "android.app.extra.PROVISIONING_ADMIN_EXTRAS_BUNDLE": {
    "lazarillo_config_token": "TOKEN-OPACO-DE-UN-SOLO-USO"
  }
}
```

Con el checksum de la firma, se sustituye la clave del paquete por:

```json
"android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM": "REEMPLAZAR-CON-SHA256-BASE64URL-DE-LA-FIRMA"
```

Los valores de ejemplo no son válidos: el checksum debe ser el real del APK o
de la firma. El token de `ADMIN_EXTRAS` es una propuesta; la app actual no lo
lee.

### 3.4 Generador incluido

```bash
python apps/lazarilloos/tools/qr_provisioning.py \
  --apk apps/lazarilloos/lazarilloos.apk \
  --apk-url https://example.org/lazarilloos-2.0.apk \
  --wifi-ssid Casa \
  --wifi-password '<contraseña>' \
  --wifi-security WPA \
  --locale es-ES \
  --time-zone Europe/Madrid \
  --output payload.json
```

El JSON compacto que imprime o escribe es el que se codifica en el QR. El
generador valida:

- que la URL sea HTTPS y tenga host;
- que el componente tenga forma `paquete/clase` o `paquete/.Clase`;
- que haya exactamente un checksum y que sea SHA-256 base64url;
- que los extras sean un objeto plano de texto/entero/booleano;
- que no haya contraseña Wi-Fi sin SSID ni seguridad desconocida.

No valida que el APK sea el correcto para el componente, no comprueba la firma
del APK y no genera la imagen QR. Para la imagen se puede usar cualquier
generador de QR que codifique el texto JSON; no se recomienda un servicio web
que registre el contenido si el QR lleva Wi-Fi o extras.

## 4. Qué falta en LazarilloOS

### 4.1 DPC

El manifiesto actual declara el receptor de administración y el filtro
`android.app.action.PROFILE_PROVISIONING_COMPLETE`
[LEÍDO: `AndroidManifest.xml:255-269`], pero no hay:

- un `Activity` con `android.app.action.GET_PROVISIONING_MODE` y permiso
  `android.permission.BIND_DEVICE_ADMIN` que devuelva
  `PROVISIONING_MODE_FULLY_MANAGED_DEVICE`;
- un `Activity` con `android.app.action.ADMIN_POLICY_COMPLIANCE` para terminar
  el setup y aplicar las políticas;
- un flujo para `ACTION_PROVISION_MANAGED_DEVICE` en Android 9-11;
- lectura y validación de `PROVISIONING_ADMIN_EXTRAS_BUNDLE`;
- una pantalla de consentimiento/educación propia si se quiere;
- pruebas en Android 12+ (donde los dos handlers son obligatorios).

El receptor actual aplica políticas en `onEnabled` y en
`applyPoliciesIfOwner`, y el kiosco en `enforceKioskShield`
[LEÍDO: `LazarilloDeviceAdminReceiver.java`]. Eso sirve para el camino ADB,
pero **no reclama el flujo de provisioning**. Sin los handlers, el setup de
Android 12+ falla y el móvil queda en un estado a medio configurar que se
resuelve con otro reset.

### 4.2 Distribución

- No hay APK publicado en una URL HTTPS estable.
- No hay política de versiones ni de checksums publicados.
- No hay Play Console, EMM ni managed Google Play.
- No hay firma de release separada para DPC; el `build.sh` genera una clave
  local. Para QR hace falta decidir qué clave firma y conservarla.
- No hay canal de actualización posterior al provisioning. El QR solo sirve
  para el primer arranque.

### 4.3 Configuración familiar

Aunque el QR aprovisione el kiosco, sigue faltando meter la URL de Supabase, la
anon key, el `elder_id` y el usuario `device`. Hoy eso solo lo hace
`connect_cloud.sh` por ADB. Sin PC habría que:

- añadir un token de un solo uso en `ADMIN_EXTRAS` o en un deep link;
- canjearlo en una Edge Function con límite y caducidad;
- guardar la configuración cifrada en el móvil;
- probar el flujo con la app Familia y con RLS.

Nada de eso está implementado. Ver la comparativa en
[`INSTALACION-SIN-ORDENADOR.md`](INSTALACION-SIN-ORDENADOR.md).

### 4.4 Pruebas

- Test estático del manifiesto: que existan las dos activities y el permiso.
- Test de payload: ya existe en `tools/test_qr_provisioning.py`.
- Test Robolectric de los handlers: no existe.
- Prueba real: móvil restablecido, GMS, Android 12+, QR con Wi-Fi y sin Wi-Fi,
  comprobación de `dpm list-owners`, kiosco y reinicio.
- Prueba de fallo: checksum incorrecto, URL caída, APK sin firma esperada,
  token caducado. El móvil debe volver a un estado recuperable.

## 5. Procedimiento para probarlo cuando exista el DPC

Esto es un guion de laboratorio, **no** una receta que ya funcione:

1. Compilar y firmar el APK; guardar el keystore y la contraseña.
2. Publicar el APK en una URL HTTPS directa, sin redirecciones y con
   `Content-Type: application/vnd.android.package-archive`.
3. Calcular el checksum del paquete o de la firma.
4. Generar el JSON con el comando de la sección 3.4.
5. Codificar el JSON en un QR y mostrarlo en otro dispositivo.
6. Restablecer el móvil de fábrica; no añadir cuentas.
7. Tocar 6 veces la bienvenida; conectar Wi-Fi si el QR no la lleva.
8. Escanear el QR.
9. Esperar a que el setup descargue, verifique e instale.
10. Comprobar que el DPC aplica las políticas y que el móvil queda como
    Device Owner.
11. Configurar PIN y nube por el mecanismo que se implemente.
12. Reiniciar y verificar que el kiosco sigue activo.
13. Si falla, restablecer de fábrica y corregir el payload; no intentar
    «arreglarlo» a mano en un móvil de producción.

Comprobaciones de laboratorio:

```bash
adb shell dpm list-owners
adb shell dumpsys device_policy | grep -i lazarillo
adb shell pm list packages | grep org.lazarillo.os
```

## 6. Bloqueos

| Bloqueo | Qué falta | Quién depende |
|---|---|---|
| DPC | Activities de provisioning, extras, Android 12+ | Desarrollo Android |
| Hosting | URL HTTPS, checksums, versionado, disponibilidad | Infraestructura |
| Firma | Clave de release estable y custodia | Proyecto |
| GMS/OEM | Lector QR y setup que acepte QR | Fabricante |
| Configuración familiar | Token/deep link y Edge Function | Supabase + apps |
| Play/EMM | Distribución y actualizaciones | Cuenta/empresa |
| Pruebas | Móvil real, OEM y Android 12+ | Banco de pruebas |
| Legal/privacidad | Datos de familia, Wi-Fi y borrado | Proyecto |

## 7. Referencias oficiales

- [Provision devices (Android Enterprise)](https://developers.google.com/android/work/prov-devices)
- [DevicePolicyManager](https://developer.android.com/reference/android/app/admin/DevicePolicyManager)
- [Provision for device management (AOSP)](https://source.android.com/docs/devices/admin/provision)
- [Android 12 provisioning updates](https://source.android.com/docs/devices/admin/provision#android-12-updates)

Estas fuentes describen el flujo de Android; no son evidencia de que
LazarilloOS lo haya ejecutado. La única evidencia local de esta rama es el test
del generador de payload.
