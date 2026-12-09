# Distribución y actualizaciones de los APK

Estado a 2026-12-10. Documenta el camino local con APK firmado y deja Play
internal testing como opción, sin fingir que ya existe una ficha. No se guardan
claves, contraseñas ni `.env` en el repo.

## 1. Dos APK y dos firmas

| App | Paquete | Build | Firma |
|---|---|---|---|
| LazarilloOS (móvil del mayor) | `org.lazarillo.os` | `bash apps/lazarilloos/build.sh` | `apps/lazarilloos/keystore/lazarilloos.jks`, contraseña en `.env` (ignorados) |
| LazarilloOS Familia | `org.lazarillo.familia` | `bash apps/familia-android/build.sh` | `apps/familia-android/keystore/familia.jks`, contraseña junto al keystore (ignorados) |

Reglas:

- Cada app conserva su clave. Android rechaza una actualización firmada con otra.
- El keystore y la contraseña se guardan fuera del repo y con copia de
  seguridad. Si se pierden, los móviles ya instalados no aceptan una versión
  nueva sin desinstalar.
- Nunca se commitea `*.jks`, `*.apk`, `.env` ni el manifiesto de release con
  rutas locales. `.gitignore` ya cubre los tres primeros.

## 2. Versión y manifiesto

Antes de compilar, sube `android:versionCode` en
`apps/lazarilloos/AndroidManifest.xml` (y en el de Familia si aplica). Android
solo instala una actualización si el `versionCode` es mayor.

`scripts/android_release.py` ayuda sin tocar claves:

```bash
python scripts/android_release.py inspect \
  --manifest apps/lazarilloos/AndroidManifest.xml \
  --apk apps/lazarilloos/lazarilloos.apk

python scripts/android_release.py bump \
  --manifest apps/lazarilloos/AndroidManifest.xml \
  --version-code 3 --version-name 2.1

python scripts/android_release.py write-manifest \
  --manifest apps/lazarilloos/AndroidManifest.xml \
  --apk apps/lazarilloos/lazarilloos.apk \
  --out /ruta/fuera/del/repo/lazarilloos-2.1.json

python scripts/android_release.py verify \
  --manifest apps/lazarilloos/AndroidManifest.xml \
  --apk apps/lazarilloos/lazarilloos.apk
```

`verify` usa `apksigner` si está en el `PATH`; si no, avisa y devuelve 2. El
manifiesto de release JSON incluye paquete, `versionCode`, `versionName`,
tamaño, SHA-256 y el resultado de `apksigner` cuando se pudo comprobar. Guárdalo
junto al APK y al checksum; no lo commitees.

## 3. Actualización manual por USB (hoy)

1. Genera una versión nueva con `versionCode` mayor.
2. Compila y firma con la misma clave.
3. Verifica el APK:

   ```bash
   apksigner verify --print-certs apps/lazarilloos/lazarilloos.apk
   sha256sum apps/lazarilloos/lazarilloos.apk
   ```

4. En un móvil con Device Owner, abre antes la ventana de mantenimiento de 15
   minutos desde el panel familiar (la Play Store y Ajustes siguen fuera del
   kiosco).
5. Instala por USB:

   ```bash
   adb install -r apps/lazarilloos/lazarilloos.apk
   ```

6. Comprueba que la app sigue siendo launcher, que Device Owner sigue activo y
   que el kiosco vuelve a cerrarse al terminar la ventana.

Límites: el móvil tiene ADB desactivado tras el aprovisionamiento; hay que
reactivarlo desde Ajustes en la ventana de mantenimiento. En modo simple no hay
Device Owner: basta con instalar el APK con el instalador del móvil o `adb`.

## 4. Actualización del kiosco sin Play Store

La Play Store está denegada dentro del kiosco por diseño. Por tanto **no hay
autoactualización desde Play en modo kiosco**. Las opciones reales son:

- USB con la ventana de mantenimiento, como arriba.
- Un MDM/DPC que distribuya el APK, todavía **DISEÑO / NO PROBADO**.
- Una futura descarga HTTPS + instalador dentro del kiosco, **DISEÑO**.

Play internal testing solo se plantea para la app Familia o el modo simple, no
para el móvil del mayor en kiosco.

## 5. Play internal testing (opción documentada, no configurada)

Requisitos si se decide usar:

- Cuenta de Play Console y ficha de la app (nombre, icono, descripción,
  privacidad, clasificación, público objetivo).
- APK/AAB firmado con la clave de subida; Play puede res firmar.
- Track interno, testers dados de alta y revisión de Play.
- La app debe cumplir las políticas de Play; el kiosco/Device Owner no se
  resuelve con una ficha normal de Play.

No hay cuenta, ficha, track ni revisión en esta rama. No se simula.

## 6. Rollback

Android no instala por defecto una versión con `versionCode` menor. Para volver
atrás:

```bash
python scripts/android_release.py rollback-plan \
  --current /ruta/lazarilloos-2.1.json \
  --previous /ruta/lazarilloos-2.0.json \
  --apk /ruta/lazarilloos-2.0.apk
```

El plan imprime el comando `adb install -r -d ...`. Condiciones:

- El APK anterior debe estar firmado con la misma clave.
- Hace falta ADB activo y la ventana de mantenimiento si hay Device Owner.
- `-d` permite el descenso de versión; sin `-d` Android lo rechaza.
- Desinstalar para volver atrás borra datos y puede obligar a reconfigurar el
  kiosco; no es un rollback limpio.

Conserva el APK y el JSON de la versión anterior mientras el móvil esté en
producción.

## 7. Checklist de release

- [ ] `versionCode` mayor y `versionName` decidido.
- [ ] Build firmado con la clave correcta.
- [ ] `apksigner verify` correcto.
- [ ] SHA-256 y manifiesto JSON guardados fuera del repo.
- [ ] Probado en un móvil de laboratorio (modo simple y/o kiosco).
- [ ] Probado en al menos un OEM de la matriz.
- [ ] Plan de rollback y APK anterior disponibles.
