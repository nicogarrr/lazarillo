# CI: estado, bloqueo externo y bancos locales

Estado: 2026-12-13. Este documento describe los cuatro workflows, el bloqueo
externo de GitHub Actions y cómo ejecutar los mismos bancos en local sin
inventar resultados.

## 1. Workflows

| Workflow | Qué ejecuta | Disparadores | Filtro de rutas |
|---|---|---|---|
| `ci.yml` | Escáner de secretos, guarda de marca, banco indoor/UWB, smoke de Windows | push, PR, manual | Ignora `docs/**`, `hardware/**`, `**/*.md`, `LICENSE*`, `.gitignore` |
| `android-tests.yml` | JUnit + Robolectric de las apps Android | push, PR, manual | Solo `apps/lazarilloos/**`, `apps/familia-android/**`, scripts de testlib y el propio workflow |
| `ios-build.yml` | Job estático en Linux (`project.yml`, `Info.plist`, recursos, tests) + `xcodegen generate` y `xcodebuild test` en simulador (macOS) | push, PR, manual | Solo `apps/familia-ios/**`, `scripts/check_ios_project.py`, `scripts/tests/**` y el propio workflow |
| `supabase-tests.yml` | Migraciones y tests RLS en PostgreSQL | push, PR, manual | Solo `supabase/**` y el propio workflow |

Los cuatro declaran `permissions: contents: read` y `workflow_dispatch`. El
filtro de rutas evita ejecutar la CI completa en cambios solo de documentación,
hardware o markdown.

Consecuencia del filtro: un PR solo de docs no genera checks. Si en el futuro
se exigen checks obligatorios, hay que revisar este filtro o usar un job
"required" que siempre corra; hoy no hay checks obligatorios porque la CI
remota no arranca.

## 2. Bloqueo externo: GitHub Actions no ejecuta jobs

La CI remota lleva desde el 2026-12-08 en `startup_failure`/BuildFailed con
0 jobs. El último run real con éxito conocido es del 2026-10-31. Esto **no se
arregla desde el repositorio**: el patrón (workflow válido, 0 jobs, fallo
inmediato) apunta a un bloqueo de cuenta/organización (billing, límite de
minutos, pago rechazado o Actions deshabilitado), no a un error de YAML.

Diagnóstico reproducible y pasos exactos: `bash scripts/check_actions_health.sh`
y `docs/CI-BILLING.md`.

Cómo comprobarlo:

1. Abre el repositorio en GitHub y ve a **Settings → Billing and plans →
   Actions** (o **Organization settings → Billing** si el repo es de una
   organización).
2. Revisa el método de pago, el límite de gasto y el consumo de minutos. Un
   pago rechazado o un límite a 0 impide arrancar workflows en repos privados.
3. En **Settings → Actions → General**, confirma que Actions está habilitado
   para el repositorio/organización.
4. En la pestaña **Actions**, abre el run fallido: si muestra
   `startup_failure` y no lista ningún job, el fallo es anterior a la
   ejecución del workflow.
5. Desde local, `gh run list` y `gh run view <id>` muestran el mismo estado;
   no sustituyen la revisión de billing.

Mientras no se resuelva esa cuenta, ningún cambio en `.github/workflows/`
puede demostrar que la CI remota pase. No se debe afirmar "CI verde".

## 3. Bancos locales

`scripts/ci_local.sh` ejecuta, en este orden:

1. Escáner anti-secretos (`Indoor-UWB/security/secretos.py`), guarda de marca (`scripts/check_branding.py`), guarda del 112 (`scripts/check_112_guard.py`), guarda de distribución (`scripts/check_distribution.py`) y guarda anti-deriva de docs de estado (`scripts/check_docs_drift.py`: conteos de tests, cadena de migraciones, inventario de flags apagados y última PR fusionada de `ESTADO-2026-12.md`/`PRODUCTO_ESTADO.md`/README contra el árbol; `--fix` regenera el bloque canónico).
2. Edge Functions completas (`bash scripts/test_edge_functions.sh`): push-dispatch (19), emtusa-bus (11) y family-join/device-claim (14, con Deno si esta o runner Node con shim).
3. `bash scripts/test_lazarillo.sh quick`.
4. Tests host de Android (si hay SDK) con JUnit + Robolectric.
5. Migraciones y tests RLS de Supabase (PostgreSQL local o Docker).
6. iOS: `xcodegen generate` + `xcodebuild test` en simulador (solo macOS).

Uso:

```bash
# Todo lo que aplique en la máquina; falla claro si falta una dependencia
bash scripts/ci_local.sh

# Solo guardas rápidas (secretos, marca, 112, distribución, anti-deriva
# de docs, Edge, tests de guardas,
# release/distribución, iOS estático, web-installer): sin cargo ni JDK
bash scripts/ci_local.sh --guards

# Omitir bancos que no aplican (no se marca PASS: se marca SKIP)
SKIP_ANDROID=1 SKIP_SUPABASE=1 SKIP_IOS=1 bash scripts/ci_local.sh
```

Variables: `SKIP_QUICK`, `SKIP_ANDROID`, `SKIP_SUPABASE`, `SKIP_IOS` con `1`, `true` o `yes`.
`SKIP_QUICK=1` permite correr Android/Supabase sin cargo. El ensayo SQL
respeta `TMPDIR` (útil si `/tmp` es un tmpfs pequeño) y `PG_BIN` puede
traer `psql`+initdb juntos sin estar en PATH (Postgres embebido).

Para un diagnóstico rápido (YAML/BOM de workflows, marca, secretos, iOS
estático y estado informativo de `gh run list`) sin lanzar los bancos pesados:

```bash
# Requiere Python 3 + PyYAML; `gh` y `actionlint` son opcionales (SKIP)
bash scripts/ci_status.sh
```

No afirma que la CI remota esté verde: solo resume lo que se puede comprobar
en local y marca como bloqueado/no verificado lo que depende de Actions.

### Bootstrap reproducible de la toolchain local

La toolchain de bancos no debe rehacerse a mano cada ronda (la de la
verificacion local de 2026-12-13 se borro al cerrar). Un comando instala
versiones fijas con sha256 comprobado bajo `.toolchain/` (ignorado por git,
sin tocar el sistema ni `$HOME`) y genera `.toolchain/env.sh`:

```bash
bash scripts/bootstrap_toolchain.sh check    # que hay / que falta
bash scripts/bootstrap_toolchain.sh local    # python+deno+browser+android+rust+postgres+cjson
bash scripts/bootstrap_toolchain.sh esp32    # + arduino-cli/core ESP32 y compila tag y ancla
source .toolchain/env.sh
REQUIRE_DENO=1 bash scripts/test_edge_functions.sh   # Deno real, sin shim Node
bash Indoor-UWB/product-ui/tests/run_tests.sh        # navegador real, sin ALLOW_SKIP_BROWSER
bash scripts/ci_local.sh --guards
```

Perfiles: `python` (venv con pyserial/PyYAML/Pillow/pgserver), `deno`,
`browser` (Chrome for Testing; los tests de navegador aceptan `CHROME_BIN`),
`android` (Temurin JDK 17, Maven, SDK platform-36 + build-tools 35,
testlib y cache offline de Robolectric; si Java no tiene red, la testlib se
resuelve con `scripts/fetch_android_testlib.py` leyendo el mismo POM),
`rust`, `postgres` (servidor embebido zonky con pgcrypto + `psql` del venv,
`PG_BIN`/`PSQL_BIN` en `env.sh`; `initdb` no corre como root), `cjson`
(+ ArduinoJson para el banco quick),
`esp32` (delega en `Indoor-UWB/tests/build/setup_esp32_toolchain.sh`) y
`local`/`all`. `--dry-run` imprime sin descargar. iOS no tiene bootstrap:
exige macOS/Xcode.

Si el proxy del entorno lleva credenciales, arduino-cli/Go no lo usa y
falla al descargar indices con errores TLS; el perfil `esp32` levanta
entonces un puente local sin auth (`scripts/proxy_bridge.py`, solo
127.0.0.1, credenciales leidas del entorno y nunca escritas en disco)
durante la instalacion.

Instalar no es verificar: la evidencia son los bancos corridos despues
(Deno real con `REQUIRE_DENO=1`, product-ui en navegador sin
`ALLOW_SKIP_BROWSER`, firmware ESP32 compilado y enlazado). Nada de esto
prueba placa, movil real, Supabase real ni CI remota.

### Requisitos

| Banco | Requisitos |
|---|---|
| Escáner + guarda + quick | `python3`, `cargo`, `node`; el test de navegador de `product-ui` exige Chrome (`google-chrome` o `CHROME_BIN`) o `ALLOW_SKIP_BROWSER=1` explícito; `bootstrap_toolchain.sh browser` lo instala |
| Android | `java`, `mvn`, `unzip`, Pillow, `ANDROID_SDK_ROOT` con `build-tools/35.0.0` y `platforms/android-36` |
| Supabase | `psql` + `initdb` (o `PG_BIN` con `initdb`), o Docker con el demonio accesible |
| iOS | macOS, Xcode, `xcodegen`, `xcrun` con un simulador de iPhone |

### Comandos individuales

```bash
python3 Indoor-UWB/security/secretos.py .
bash scripts/test_lazarillo.sh quick

# Android
export ANDROID_SDK_ROOT="$HOME/android-sdk"
export TESTLIB="$HOME/testlib"
python3 -m pip install pillow
bash scripts/fetch_android_testlib.sh
bash apps/lazarilloos/tests/run.sh
bash apps/familia-android/tests/run.sh

# Supabase con PostgreSQL local
bash supabase/tests/run_local_tests.sh

# Supabase con Docker (si no hay PostgreSQL local)
docker run --rm --user postgres \
  -e PG_BIN=/usr/lib/postgresql/16/bin -e PSQL_BIN=/usr/bin/psql \
  -v "$PWD:/src:ro" -w /src postgres:16 \
  bash -c 'cp -a /src/supabase /tmp/supabase && sed -i "s/\r$//" /tmp/supabase/tests/run_local_tests.sh && bash /tmp/supabase/tests/run_local_tests.sh'

# En Git Bash (Windows), evita la conversion de rutas de MSYS:
HOST_ROOT="$(cygpath -w "$PWD")"
MSYS_NO_PATHCONV=1 docker run --rm --user postgres \
  -e PG_BIN=/usr/lib/postgresql/16/bin -e PSQL_BIN=/usr/bin/psql \
  -v "$HOST_ROOT:/src:ro" -w /src postgres:16 \
  bash -c 'cp -a /src/supabase /tmp/supabase && sed -i "s/\r$//" /tmp/supabase/tests/run_local_tests.sh && bash /tmp/supabase/tests/run_local_tests.sh'

# iOS (solo macOS)
cd apps/familia-ios
xcodegen generate --spec project.yml
xcodebuild -project LazarilloOSFamilia.xcodeproj -list
xcodebuild -project LazarilloOSFamilia.xcodeproj -scheme LazarilloOSFamilia \
  -configuration Debug -destination 'platform=iOS Simulator,name=iPhone 15' \
  CODE_SIGNING_ALLOWED=NO test
```

Un banco local en verde no es evidencia de hardware, de móvil real, de
Supabase desplegado ni de CI remota.

## 4. Validación de los workflows

`actionlint` valida sintaxis, expresiones, matrices y referencias de contexto.
No valida billing, secretos ni que el runner tenga las herramientas.

```bash
# Windows (binario descargado de las releases de actionlint)
actionlint.exe -no-color

# Linux/macOS
actionlint
```

Resultado del 2026-12-09 con actionlint 1.7.7 (windows/amd64): **sin errores,
código de salida 0**. Los cuatro workflows pasan la validación estática. Esto
no demuestra que GitHub Actions los ejecute: el bloqueo de billing sigue
abierto.

Comprobación de BOM (PowerShell):

```powershell
Get-ChildItem .github\workflows\*.yml | ForEach-Object {
  $b = [System.IO.File]::ReadAllBytes($_.FullName)
  "$($_.Name): BOM=$($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)"
}
```

Los cuatro deben dar `BOM=False`. El BOM de `supabase-tests.yml` se retiró en
este cambio. `scripts/ci_status.sh` repite esta comprobación de BOM y valida el
YAML con PyYAML sin depender de PowerShell.

## 5. Qué no se ha podido ejecutar

- **Bancos quick/indoor:** no hay `cargo` en el entorno de desarrollo; el
  escáner se ejecutó (1 hallazgo, arriba) y `ci_local.sh` falla con un mensaje
  claro antes de `test_lazarillo.sh quick`.
- **CI remota:** bloqueada por billing/startup_failure; 0 jobs.
- **iOS:** no hay Xcode en el entorno de desarrollo. La validación estática
  (apartado 6) sí se ejecutó, pero no se ha generado el `.xcodeproj`, no se ha
  compilado y no se ha ejecutado ningún test XCTest.
- **Android:** no hay Android SDK en el entorno de desarrollo. Los 274 `@Test`
  siguen sin ejecutarse aquí.
- **Supabase:** no hay PostgreSQL local en el entorno de desarrollo. Se intentó
  el banco vía Docker (postgres:16); con el árbol de trabajo de esta sesión
  falló en `supabase/tests/test_009_join_case.sql:79` (`permission denied for
  table seed_009`). Ese árbol tenía cambios sin commit ajenos a este ámbito
  (migración 015 y tests modificados), así que el fallo **no se atribuye al
  HEAD** ni se declara verde: hay que repetirlo sobre un árbol limpio.
  **Actualización 2026-12-09 (rama `audit/prod-integrations`):** repetido con
  Docker `postgres:16` sobre este árbol limpio: `ALL LOCAL SUPABASE TESTS
  PASSED` (migraciones 001-016 + RLS). El script
  `scripts/supabase_remote_check.sh` también se probó en ese Postgres con stubs
  de Supabase: 16 migraciones aplicadas y `--check` verde. Sigue sin probarse
  contra un Supabase real; ver [SUPABASE-REAL.md](SUPABASE-REAL.md).
- **Escáner de secretos:** la comprobación de esta sesión devolvió 1 hallazgo
  heurístico en `apps/lazarilloos/src/org/lazarillo/os/alerts/AlertWebhook.java:97`
  (asignación desde `LazarilloStore`, probable falso positivo). Ese archivo es
  nuevo y sin commit, fuera del ámbito de este cambio; no se añadió allowlist.
  El resultado anterior de 0 hallazgos no se repite en este árbol.

Los resultados que sí se obtuvieron en esta máquina se limitan a los comandos
registrados en el apartado 4, a la validación de sintaxis de
`scripts/ci_local.sh` (`bash -n`) y a los checks estáticos del apartado 6.
Cualquier otro banco queda **NO EJECUTADO** hasta que se corra con sus
dependencias.

## 6. Validación estática de iOS (sin Xcode)

`scripts/check_ios_project.py` valida `apps/familia-ios/project.yml` y sus
ficheros sin macOS: target/esquema `LazarilloOSFamilia`, bundle id
`org.lazarillo.familia`, fuentes, `LazarilloArt`, target de tests,
`Info.plist`, `TEST_HOST` y ausencia de nombres/rutas antiguas. Sus tests
estáticos viven en `scripts/tests/`.

```bash
python3 -m pip install pyyaml
python3 scripts/check_ios_project.py .
python3 -m unittest discover -s scripts/tests -p "test_*.py" -v
```

El job `ios-static` de `ios-build.yml` ejecuta esto en Ubuntu antes del job de
macOS. En este entorno (Windows, sin Xcode) se ejecutaron el validador y sus 14
tests: **PASS**. No se generó el `.xcodeproj` ni se compiló Swift. Detalles y
comandos reales de build: [IOS-BUILD.md](IOS-BUILD.md).

## 7. Parche de workflow pendiente (scope workflow)

El token disponible no puede escribir en `.github/workflows/` (sin scope
workflow / permiso Workflows) ni leer Actions (403). Cuando Nico lo conceda,
el cambio en `ci.yml` es exactamente este, sin tocar nada mas:

1. En el job `secret-scan`, sustituir el paso
   `node --experimental-strip-types supabase/functions/push-dispatch/test.mjs`
   por `bash scripts/test_edge_functions.sh` (cablea los 44 casos Edge).
2. En el job `indoor-uwb`, borrar el primer `actions/setup-python@v5` sin
   cache y el primer `actions/cache@v4` de Cargo (duplicados: quedan el
   setup-python con cache pip y el cache de Cargo con `hashFiles('**/Cargo.lock')`).
3. En el job `secret-scan`, añadir tras la guarda del 112:
   `python scripts/check_distribution.py .`,
   `python scripts/check_docs_drift.py .` y
   `(cd apps/lazarilloos/web-installer && node --test)` (hoy solo corren
   en local vía `ci_local.sh --guards`; ver [DISTRIBUCION.md](DISTRIBUCION.md)).

Hasta entonces, `scripts/ci_local.sh` ya ejecuta ese banco completo en local
y la guarda de marca + escaneo de secretos estan en verde en local. La CI
remota sigue sin arrancar por el bloqueo de cuenta de la seccion 2: no se
afirma "CI verde".
