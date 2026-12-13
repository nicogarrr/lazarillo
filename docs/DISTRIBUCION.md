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
| LazarilloOS (mayor, Android) | 2.0 / code 2 | `apps/lazarilloos/AndroidManifest.xml` |
| LazarilloOS Familia (Android) | 2.0 / code 2 | `apps/familia-android/AndroidManifest.xml` |
| LazarilloOS Familia (iOS) | 2.0 / build 1 | `project.yml` (`MARKETING_VERSION`/`CURRENT_PROJECT_VERSION`); `Info.plist` los referencia, no los duplica |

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
  ubicación del mayor).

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
6. **Supabase real**: proyecto staging/producción, aplicar 001-024 con
   `scripts/supabase_remote_check.sh --apply`, Edge Functions desplegadas y
   canal push real (FCM/APNs) con credenciales suyas.
7. **Prueba real**: móvil del mayor + Familia en Android/iOS reales contra
   ese Supabase; hasta entonces todo aviso es SIMULADO.
