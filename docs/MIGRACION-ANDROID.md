# Migracion Android de la app anterior a LazarilloOS

El renombrado de la app Android cambio el `applicationId`. Para Android eso no
es una actualizacion: es **otra aplicacion**, aunque la UI y la nube sean las
mismas. Este documento explica que no se migra solo, como exportar lo que haga
falta y como reprovisionar un movil ya entregado.

Paquetes nuevos:

| App | applicationId |
| --- | --- |
| LazarilloOS (movil del mayor) | `org.lazarillo.os` |
| LazarilloOS Familia | `org.lazarillo.familia` |

## Lo que NO se migra de forma transparente

- **applicationId / package name.** Al cambiar el identificador, Android
  instala la app nueva en paralelo y no puede actualizar la anterior.
- **Firma y keystore.** La app nueva usa su propio keystore. Una build firmada
  con otra clave no puede instalarse encima de la misma app: hay que
  desinstalar (y se pierden los datos). El keystore anterior tampoco sirve para
  firmar el paquete nuevo.
- **Bundle / AAB.** Este repo genera APK directos (sin Gradle ni AAB). No hay
  actualizacion in-place de Play Store ni de un bundle firmado por otra cuenta.
- **Preferencias y datos privados.** `SharedPreferences`, ficheros, bases de
  datos y colas internas viven en el sandbox del paquete anterior. La app nueva
  no puede leerlos. Ademas `android:allowBackup="false"` impide que el backup
  de Android los traslade.
- **Device Owner / administrador.** El Device Owner pertenece al paquete
  anterior. Hay que retirarlo del movil antes de desinstalar.
- **Roles y permisos.** HOME, DIALER, SMS, CALL_SCREENING, permisos en runtime,
  acceso a notificaciones, alarmas exactas, optimizacion de bateria y ajustes
  especiales se vuelven a pedir en el provisionado. No viajan con la app.
- **Sesion de nube del movil.** El usuario de Supabase del dispositivo, el
  `elder_id`, el PIN familiar y el codigo de vinculacion son datos locales.
  La nube familiar sigue existiendo, pero hay que reconectar el movil.
- **Alarmas y recordatorios programados.** Las alarmas del proceso anterior se
  pierden al desinstalar; hay que volver a crearlas.

## Antes de migrar: exportar y anotar

1. **Guarda los secretos fuera del repo** (nunca se commitean):
   - `.env` de la raiz y `apps/lazarilloos/.env` (URL y anon key de Supabase,
     `elder_id`, PIN familiar, MAC de la pulsera, webhook/ntfy).
   - Keystores y contrasenas de firma (`apps/*/keystore/` y
     `LAZARILLO_KS_PASS` / `FAMILIA_KS_PASS`). Sin ellos no podras actualizar la
     app nueva mas adelante.
   - Copia tambien el APK anterior si quieres poder reinstalarlo; no recupera
     datos borrados, solo permite volver a la version antigua.
2. **Anota los datos que solo viven en el movil**: contactos, recordatorios,
   medicacion, PIN familiar, nombre del mayor y ajustes del perfil. Haz capturas
   o una lista manual; la app anterior no tiene una exportacion automatica
   garantizada.
3. **Comprueba la nube familiar** desde LazarilloOS Familia: `elder_id`,
   contactos y avisos deben seguir en Supabase. Si vas a vincular un usuario
   nuevo del dispositivo, ten a mano el codigo de vinculacion.
4. **Activa la depuracion USB** antes de tocar el Device Owner: una vez
   retirado el aprovisionamiento, el movil puede dejar de ser depurable por
   cable hasta reactivarla en Opciones para desarrolladores.
5. Si el movil tiene cuentas de Google o un Device Owner de produccion, el
   reprovisionado por ADB puede fallar. En ese caso el camino seguro es
   restablecer de fabrica y provisionar un movil limpio (sin Wi-Fi y sin cuenta
   Google durante la bienvenida).

## Compilar los APK nuevos

Requisitos: JDK 17+, Android SDK con `build-tools/35.0.0` y
`platforms/android-36`, Python 3 con Pillow y, en Windows, Git Bash.

```powershell
# Windows (valida el toolchain y compila ambos APK)
powershell -ExecutionPolicy Bypass -File scripts\android_build.ps1

# Solo validar sin compilar
powershell -ExecutionPolicy Bypass -File scripts\android_build.ps1 -Check
```

```bash
# Linux / macOS
bash scripts/android_build.sh
bash scripts/android_build.sh --check
```

Salidas: `apps/lazarilloos/lazarilloos.apk` y
`apps/familia-android/familia.apk`. Ambos se firman al compilar.

## Reprovisionar un movil que tenia la app anterior

El paquete anterior **no se escribe en el script**: se pasa en la variable de
entorno `LEGACY_PACKAGE`. El script retira el Device Owner, desinstala el
paquete anterior, instala el APK nuevo y ejecuta
`apps/lazarilloos/scripts/provision_phone.sh` (roles, permisos, ajustes y
Device Owner nuevo).

```powershell
$env:LEGACY_PACKAGE = '<applicationId-anterior>'
powershell -ExecutionPolicy Bypass -File scripts\reprovision_android.ps1
# Sin confirmacion interactiva (solo si ya decidiste borrar los datos):
powershell -ExecutionPolicy Bypass -File scripts\reprovision_android.ps1 -Yes
```

```bash
LEGACY_PACKAGE='<applicationId-anterior>' bash scripts/reprovision_android.sh
LEGACY_PACKAGE='<applicationId-anterior>' bash scripts/reprovision_android.sh --yes
```

Pasos que ejecuta:

1. Comprueba que hay un movil autorizado (`adb devices -l`).
2. Busca el Device Owner del paquete anterior con `dpm list-owners` y lo retira
   con `dpm remove-active-admin --user 0`.
3. Desinstala el paquete anterior (esto **borra sus datos locales**).
4. Instala el APK nuevo con `adb install -r`. Si la firma choca con una
   instalacion previa del paquete nuevo, el script falla y explica que hay que
   desinstalarlo a mano (perdiendo sus datos).
5. Ejecuta el provisionado completo: Device Owner, roles HOME/DIALER/SMS/
   CALL_SCREENING, permisos especiales, ajustes de pantalla y, si hay `.env`,
   conexion con la nube.

Al terminar, `provision_phone.sh` desactiva ADB por defecto. Para volver a usar
el cable, reactiva la depuracion USB en Ajustes > Opciones para desarrolladores.

### Si no se puede retirar el Device Owner

`dpm remove-active-admin` puede rechazarse en builds de produccion, con
cuentas activas o por politicas del fabricante (OEM). El script falla entonces
con un mensaje claro y **no** desinstala a ciegas. Opciones:

- Restablecer de fabrica el movil y provisionarlo limpio (recomendado).
- Usar la herramienta de aprovisionamiento del OEM/MDM si el movil esta
  gestionado.
- Con el movil limpio: saltar Wi-Fi y cuenta Google, activar depuracion USB,
  conectar el cable y ejecutar el reprovisionado (o directamente
  `apps/lazarilloos/scripts/provision_phone.sh`).

## Despues de migrar

1. Comprueba que LazarilloOS abre como pantalla de inicio y que el telefono,
   SMS y llamada entrante usan la app nueva.
2. Define o revisa el PIN familiar en el panel tecnico.
3. Conecta la nube desde el ordenador de la familia:
   `bash apps/lazarilloos/scripts/connect_cloud.sh` (lee el `.env` de la raiz).
4. Reinstala las apps opcionales (WhatsApp, etc.) y comprueba los hashes de
   firma si usas `vendor/extra_apps.tsv`.
5. Verifica los avisos y el SOS con la familia antes de entregar el movil.

## Que se pierde y que se conserva

| Elemento | Resultado |
| --- | --- |
| Preferencias, PIN, contactos y recordatorios guardados en el movil | Se pierden al desinstalar |
| Device Owner, roles, permisos y alarmas del movil | Se pierden; se reconfiguran al provisionar |
| Sesion/usuario de Supabase del dispositivo | Se pierde; se recrea o vincula al reconectar |
| Datos de la nube familiar (Supabase) | Se conservan; el movil se vuelve a conectar |
| Keystore y contrasena de firma | No viajan; guarda los nuevos para futuras actualizaciones |
| APK anterior | Solo sirve para reinstalar la version antigua; no recupera datos |

## Problemas frecuentes

- `INSTALL_FAILED_UPDATE_INCOMPATIBLE`: el paquete nuevo ya estaba instalado
  con otra firma. Desinstalalo y repite (se pierden sus datos).
- `dpm set-device-owner` falla: queda un Device Owner/admin, hay cuentas Google
  o el movil no esta limpio. Revisa `adb shell dpm list-owners` y
  `adb shell dumpsys device_policy`.
- `adb: no devices/emulators found`: activa depuracion USB y acepta la huella
  RSA; en algunos OEM hay que activar tambien "Desbloqueo OEM".
- Los scripts de build fallan por SDK: instala con
  `sdkmanager "build-tools;35.0.0" "platforms;android-36"` y define
  `ANDROID_SDK_ROOT`.
- Los scripts fallan por Pillow: `python3 -m pip install pillow` (o define
  `PYTHON3` apuntando al interprete correcto).

## Verificacion local (sin hardware)

```bash
python3 scripts/check_branding.py .
bash scripts/fetch_android_testlib.sh
ANDROID_SDK_ROOT=/ruta/al/sdk bash apps/lazarilloos/tests/run.sh
ANDROID_SDK_ROOT=/ruta/al/sdk bash apps/familia-android/tests/run.sh
```

Los tests host (JUnit + Robolectric) no sustituyen una prueba en el movil real
ni el provisionado por un OEM concreto.
