# Distribución Android/iOS: preparación y bloqueos

Estado: 2026-12-13. Nada está publicado ni hay cuentas de tienda creadas.
Esto deja el repo listo para publicar y lista exacta de lo que solo puede
hacer Nico (cuentas, firma, marca, licencia). Guarda automática:
`python3 scripts/check_distribution.py .` (versiones Familia Android/iOS
alineadas, `allowBackup=false`, `usesCleartextTraffic=false`, manifiesto de
privacidad iOS presente, sin material de firma en el repo). Está cableada en
`scripts/ci_local.sh`.

## Versiones (fuente única por app)

| App | Versión | Dónde |
|---|---|---|
| LazarilloOS (mayor, Android) | 2.1 / code 3 | `apps/lazarilloos/AndroidManifest.xml` |
| LazarilloOS Familia (Android) | 2.1 / code 3 | `apps/familia-android/AndroidManifest.xml` |
| LazarilloOS Familia (iOS) | 2.1 / build 2 | `project.yml` (`MARKETING_VERSION`/`CURRENT_PROJECT_VERSION`); `Info.plist` los referencia, no los duplica |

Al publicar: subir `versionCode`/`CURRENT_PROJECT_VERSION` en cada subida a
tienda (aunque sea el mismo `versionName`), y Familia Android/iOS siempre a
la misma versión visible (la guarda lo exige).

## Android

- Hoy `build.sh` genera **APK firmado** sin Gradle: sirve para instalación
  directa/provisionado (kiosco del mayor), no para Google Play, que exige
  **AAB**. Familia en Play exige empaquetar AAB (bundletool o Gradle) y
  Play App Signing.
- **Firma**: `build.sh` crea el keystore solo si no existe. Para release eso
  es peligroso: la clave que firme la primera versión es para siempre.
  Antes de publicar: generar la clave de release una vez, copia de seguridad
  fuera del repo (gestor de secretos + copia offline) y nunca dejar que un
  build la regenere. El guarda falla si un `.jks/.keystore/.p12` entra al repo.
- **Kiosco (LazarilloOS)**: Device Owner, `QUERY_ALL_PACKAGES`, SMS/call-log,
  ubicación en segundo plano, alarma exacta y full-screen intent son permisos
  restringidos en Play con declaración y revisión; la vía realista es
  instalación directa/MDM en el móvil del mayor, no Play pública.
- **Familia Android**: solo INTERNET + notificaciones + boot; viable en Play
  con ficha, política de privacidad pública (URL) y formulario Data Safety
  coherente con Supabase (cuenta, contactos, fotos, salud/recordatorios,
  ubicación del mayor). Etiquetas ya preparadas contra el código en
  `docs/ETIQUETAS-PRIVACIDAD-TIENDAS.md` (Play Data Safety + Apple, con lo
  condicional de push y el borrado de cuenta que Play exige y hoy no
  existe); la guarda exige que cuadren con `PrivacyInfo.xcprivacy`.

## iOS

- `PrivacyInfo.xcprivacy` incluido en recursos: sin tracking, datos ligados
  a la cuenta solo para funcionalidad, razón CA92.1 para UserDefaults. Debe
  cuadrar con las etiquetas de privacidad de App Store Connect; revisar
  categorías antes de enviar (si algo deja de recogerse, fuera de ambos).
- Falta para TestFlight/App Store: cuenta Apple Developer, equipo y
  certificados, registro del bundle id `org.lazarillo.familia`, capacidad
  Push (`aps-environment`) si se activa APNs — hoy no hay entitlements ni
  registro de token en la app; el servidor ya tiene
  `lazarillo_set_my_push_tokens` (024) esperando ese registro —, iconos de
  tienda, capturas, política de privacidad pública y export compliance.
- La compilación real exige macOS + Xcode (ver IOS-BUILD.md); la validación
  estática local no demuestra que compile.

## Firma fail-closed y checklist de release

La guarda `scripts/check_distribution.py` cubre ademas: SDK de
`build.sh`/`tests/run.sh` igual al del manifest (Familia probaba con
minSdk 28 siendo 26), bundle id Familia igual en Android/iOS, `.gitignore`
de firma completo y forma de `official-release.json`. Corre en
`bash scripts/ci_local.sh --guards` junto a secretos/marca/112/Edge, tests
de guardas, iOS estatico y web-installer, sin cargo ni JDK.

- `LAZARILLO_RELEASE=1` / `FAMILIA_RELEASE=1` en los `build.sh`: **nunca**
  generan clave ni contrasena nuevas; si falta el keystore o su contrasena,
  el build para. Una clave distinta hace que Android rechace la
  actualizacion y rompe el device-owner ya provisionado. Sin el flag
  (desarrollo) se sigue creando la clave en el primer build.
- Huella esperada opcional y publica: `LAZARILLO_EXPECTED_SIGNER_SHA256` /
  `FAMILIA_EXPECTED_SIGNER_SHA256`. El build imprime `Signer SHA-256:` y
  falla si no coincide con la de los moviles ya instalados.
- Inventario a respaldar cifrado fuera del repo, con huellas anotadas: los
  dos `.jks`, `apps/familia-android/keystore/familia.pass` y la linea
  `LAZARILLO_KS_PASS` de `apps/lazarilloos/.env`. Perderlos = reinstalar.
- iOS preparado sin secretos: `apps/familia-ios/ExportOptions.example.plist`
  (placeholders); el `ExportOptions.plist` real con team ID va en
  `.gitignore`, igual que `*.p12`, `*.mobileprovision` y `AuthKey_*.p8`.
- Web-installer: tras firmar el APK de release,
  `python3 scripts/make_official_release.py apps/lazarilloos/lazarilloos.apk`
  genera `official-release.json` (SHA-256, tamano, version del manifest,
  huella via apksigner; no firma ni lee secretos). Publicar ese JSON es
  declarar oficial esa clave: revisar la huella antes de commitearlo. Hoy
  es `null` y el instalador no instala nada.

Checklist de firma (antes de la primera release, y en cada rotacion):

- [ ] Clave de release Android generada UNA vez fuera del repo (nunca por
      un build de desarrollo): kiosco y Familia con claves distintas, para
      que comprometer una no obligue a reinstalar la otra.
- [ ] Huella SHA-256 de cada firmante anotada en sitio publico del repo
      (no es secreta) y pasada como `*_EXPECTED_SIGNER_SHA256` en cada
      build release; huella distinta = parar, no firmar.
- [ ] Copia cifrada de keystores + contrasenas en dos sitios
      independientes (gestor de secretos + copia offline), probada
      restaurando en otra maquina: una copia sin probar no es copia.
      Perder la del kiosco = reinstalar y reprovisionar device-owner en
      cada movil; perder la de Familia en Play con Play App Signing =
      pedir reset de upload key a Google (solo si se activo).
- [ ] Si Familia va a Play: activar Play App Signing y custodiar la
      upload key aparte de la clave del kiosco.
- [ ] iOS: certificado de distribucion y perfiles con fecha de caducidad
      anotada y aviso antes de que caduquen; `ExportOptions.plist` real
      fuera del repo, team ID solo en local.
- [ ] Ningun material de firma en el repo ni en logs de CI (la guarda y
      `.gitignore` lo cubren); rotar = clave nueva solo donde la tienda
      lo permite, nunca en el kiosco ya provisionado.
- [ ] Firmado por: ______  Fecha: ______  Huellas verificadas: ______

Checklist por version:

1. Subir `versionCode`/`versionName` (Android) o
   `MARKETING_VERSION`/`CURRENT_PROJECT_VERSION` (iOS) en su unica fuente;
   codigo siempre mayor que el instalado en cualquier movil.
2. `bash scripts/ci_local.sh --guards` en verde; bancos completos con
   `bash scripts/ci_local.sh` y `SKIP_*` explicitos (un SKIP no es PASS).
3. Build release con flag fail-closed y huella esperada; anotar la huella.
4. Instalar sobre la version anterior en movil real (`adb install -r`, sin
   desinstalar): datos, device-owner/launcher/telefono y aviso de prueba a
   Familia intactos. Sin esto hay un APK compilado, no una release.
5. Si va por web-installer: generar y revisar `official-release.json`.
6. Etiquetar el commit y guardar el APK firmado + su SHA-256 fuera del
   repo junto a la copia de claves.

## Bloqueos exactos de Nico (nada de esto se inventa)

1. **GitHub Actions**: revisar billing/límite/pago y Actions habilitado
   (CI muerta desde 2026-12-08, `startup_failure` 0 jobs) y conceder al token
   permiso Workflows + Actions read para aplicar el parche de `docs/CI.md` §7.
2. **Marca**: clearance profesional España/UE (y EE. UU. si aplica) por
   Lazarillo LLC / "Lazarillo - Accessible GPS" antes de invertir en tiendas,
   dominio o materiales (ver MARCA.md).
3. **Licencia del código original**: decisión pendiente en `LICENSE`
   (todos los derechos reservados); las apps son MIT y el firmware que enlaza
   DW3000 es GPLv3 con oferta de código fuente si se distribuye.
4. **Cuentas**: Google Play Console y Apple Developer (de pago, a su nombre),
   con sus fichas, privacidad y declaraciones de permisos.
5. **Firma Android de release**: crear y custodiar la clave (ver arriba).
6. **Supabase real**: proyecto staging/producción, aplicar 001-030 con
   `scripts/supabase_remote_check.sh --apply`, Edge Functions desplegadas y
   canal push real (FCM/APNs) con credenciales suyas.
7. **Prueba real**: móvil del mayor + Familia en Android/iOS reales contra
   ese Supabase; hasta entonces todo aviso es SIMULADO.
