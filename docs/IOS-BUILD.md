# iOS: validación estática, build real y límites

Estado: 2026-12-09. La app Familia iOS vive en `apps/familia-ios`. Este
documento separa lo que se puede comprobar **sin macOS** de lo que exige un
Mac con Xcode, y deja claro qué **no se ha ejecutado** en este entorno.

La app tiene target y esquema `LazarilloOSFamilia`, bundle id
`org.lazarillo.familia`, target de tests `FamiliaTests` (bundle id
`org.lazarillo.familia.tests`) y despliegue iOS 17.0.

## 1. Qué se valida sin macOS ni Xcode

El proyecto se genera con XcodeGen a partir de
`apps/familia-ios/project.yml`; el `.xcodeproj` no está versionado. Sin Xcode
se puede validar la coherencia del spec y de sus ficheros:

```bash
python3 scripts/check_ios_project.py .
python3 -m unittest discover -s scripts/tests -p "test_*.py" -v
```

`scripts/check_ios_project.py` comprueba, sin compilar:

- `name`, `options.bundleIdPrefix` y `deploymentTarget.iOS`.
- Target de app `LazarilloOSFamilia` (`application`, `iOS`),
  `PRODUCT_NAME`, `PRODUCT_BUNDLE_IDENTIFIER` y `info.path`.
- Que existan `Sources` y `Sources/LazarilloOSFamiliaApp.swift`.
- Que exista `Resources/LazarilloArt` no vacío y que la entrada de recursos
  declare `buildPhase: resources`.
- Target `FamiliaTests` (`bundle.unit-test`), `Tests/FamilyLinkTextTests.swift`,
  dependencia del target de app, `PRODUCT_BUNDLE_IDENTIFIER`, `TEST_HOST` y
  `BUNDLE_LOADER`.
- Esquema `LazarilloOSFamilia`: targets de build, `test.config: Debug` y
  target de test.
- `Info.plist`: plist válido, nombre visible, región, descripciones de uso de
  micrófono/fotos/cámara y coincidencia con `info.properties` de `project.yml`.
- Ausencia de rutas, ficheros o textos con el nombre anterior dentro de
  `apps/familia-ios`.

Además, `scripts/ci_status.sh` valida el YAML de los cuatro workflows, el BOM,
la guarda de marca, el escáner de secretos, el proyecto iOS y sus tests. Si
`gh` está autenticado muestra los últimos runs, pero **no afirma que la CI
remota esté verde**:

```bash
bash scripts/ci_status.sh
```

Requisito de estos checks: Python 3 y PyYAML (`python3 -m pip install pyyaml`).
Ninguno de los dos genera el `.xcodeproj` ni compila Swift.

## 2. Requisitos para un build real

| Pieza | Requisito |
|---|---|
| Sistema | macOS 13 o posterior |
| IDE | Xcode 15 o posterior, con SDK de iOS 17 |
| Generador | XcodeGen (`brew install xcodegen`); el workflow usa la versión que instale el runner |
| Simulador | Un runtime de iOS con algún iPhone disponible (`xcrun simctl list devices available`) |
| Firma | No hace falta para simulador; para dispositivo/App Store sí: cuenta Apple, equipo, certificados y provisioning |
| Python | Solo para la validación estática; no interviene en `xcodebuild` |

El workflow `.github/workflows/ios-build.yml` usa `macos-latest`, un runner
oficial de GitHub. No se ha cambiado a un runner inventado.

## 3. Comandos de build y test

```bash
cd apps/familia-ios

# Genera LazarilloOSFamilia.xcodeproj a partir de project.yml
xcodegen generate --spec project.yml

# Lista proyectos, targets, configuraciones y esquemas
xcodebuild -list -project LazarilloOSFamilia.xcodeproj
xcodebuild -list -json -project LazarilloOSFamilia.xcodeproj

# Simuladores disponibles
xcrun simctl list devices available

# Tests en simulador sin firma
xcodebuild -project LazarilloOSFamilia.xcodeproj \
  -scheme LazarilloOSFamilia \
  -configuration Debug \
  -destination 'platform=iOS Simulator,name=iPhone 15' \
  CODE_SIGNING_ALLOWED=NO \
  test
```

Notas:

- El esquema correcto es `LazarilloOSFamilia`; si el esquema no aparece,
  `xcodegen generate` no leyó el `project.yml` esperado o el spec está roto.
- `-destination` por nombre depende del runtime instalado. En CI se elige un
  iPhone por UDID con `xcrun simctl` para evitar depender del nombre exacto.
- Los tests son XCTest puros de lógica (`FamiliaTests`). No hay tests de UI.
- Para firma real o archive hay que quitar `CODE_SIGNING_ALLOWED=NO` y
  configurar equipo/provisioning fuera del repositorio; no se versionan
  certificados ni perfiles.

## 4. CI: qué hace el workflow y qué no puede demostrar

`ios-build.yml` tiene dos jobs:

1. `ios-static` (`ubuntu-latest`): instala PyYAML, ejecuta
   `scripts/check_ios_project.py` y los tests estáticos del validador. No
   necesita macOS y detecta incoherencias de `project.yml`, recursos, tests,
   `Info.plist` o nombres antiguos.
2. `ios` (`macos-latest`, depende de `ios-static`): instala XcodeGen si falta,
   genera el proyecto, comprueba esquema y targets con `xcodebuild -list`,
   elige un simulador de iPhone, ejecuta `xcodebuild ... test` sin firma y
   sube el `.xcresult` si falla.

Límite externo: GitHub Actions está bloqueado desde el 2026-12-08 con
`startup_failure` y 0 jobs (ver [CI.md](CI.md)). El patrón apunta a
billing/cuenta o Actions deshabilitado, no al YAML. Mientras siga así, **ningún
run de este workflow puede demostrar que la app compile**. `gh run list` es
información, no un PASS.

## 5. Qué NO se ha ejecutado en este entorno

- No hay macOS ni Xcode: **no se ha ejecutado `xcodegen` ni `xcodebuild`**.
- **No se ha compilado** Swift ni se ha generado el `.xcodeproj`.
- **No se ha ejecutado ningún test XCTest** ni el simulador de iOS.
- **No se ha firmado**, archivado, instalado en un iPhone real ni subido a
  TestFlight/App Store.
- **No se ha ejecutado GitHub Actions**: los runs siguen en
  `startup_failure` con 0 jobs.
- Lo único ejecutado aquí es la validación estática (`check_ios_project.py`),
  sus 14 tests y `scripts/ci_status.sh`. Un PASS local no es evidencia de
  compilación ni de comportamiento en un dispositivo.

## 6. Problemas frecuentes

| Síntoma | Causa probable | Acción |
|---|---|---|
| `xcodegen: command not found` | Falta XcodeGen | `brew install xcodegen` |
| No aparece `LazarilloOSFamilia.xcodeproj` | `project.yml` inválido o ruta incorrecta | Ejecutar `scripts/check_ios_project.py` y revisar la salida de `xcodegen generate` |
| El esquema `LazarilloOSFamilia` no existe | Spec sin `schemes` o generación fallida | Revisar `project.yml`; el checker falla si falta el esquema |
| `Unable to find a destination` | Runtime/nombre de simulador no disponible | `xcrun simctl list devices available` y usar un UDID |
| Error de firma en simulador | Firma activada sin equipo | Añadir `CODE_SIGNING_ALLOWED=NO` |
| Error de firma en dispositivo | Sin equipo/certificado/provisioning | Configurar firma en Xcode con una cuenta Apple; no commitear secretos |
| `Info.plist` cambia o falta una clave | Deriva entre `project.yml` y el plist versionado | Ejecutar `scripts/check_ios_project.py` y alinear `info.properties` |
| Reaparece el nombre anterior | Ruta o texto antiguo | Ejecutar `python3 scripts/check_branding.py .` y `check_ios_project.py` |

## 7. Seguridad

Los tests de simulador no necesitan secretos. No se deben commitear
certificados `.p12`, perfiles de provisioning, claves de App Store Connect ni
tokens. Los secretos de backend de la app se gestionan fuera del proyecto
Xcode; el escáner del repo (`Indoor-UWB/security/secretos.py`) y el workflow
`ci.yml` cubren la parte heurística.

## 8. Referencias

- [CI.md](CI.md): estado de los workflows, bloqueo de Actions y bancos locales.
- [`.github/workflows/ios-build.yml`](../.github/workflows/ios-build.yml).
- [`scripts/check_ios_project.py`](../scripts/check_ios_project.py).
- [`apps/familia-ios/project.yml`](../apps/familia-ios/project.yml).
