# Guía de arranque

De cero a un banco de pruebas verde sin hardware, y qué falta para las
placas. Estado a `22852e00` (2026-12-09). Los comandos están copiados de los
README del repo y probados en local salvo donde se indique
[leído: README raíz, `Indoor-UWB/tests/README.md`,
`Indoor-UWB/modules/csi/README.md`, scan-room README, RUNBOOK del nodo CSI,
`scripts/test_lazarillo.sh`].

## 0. Qué puedes hacer sin hardware

Todo menos flashear y medir en placa: banco host, emulador DW3000,
simulación calibrada, replay de CSV reales, tests de la web UI, crate de
fusión Rust, compilación de los dos firmwares Arduino y build del nodo CSI
con docker. Las placas del TFM aún no se han comprado, así que cualquier
cifra del repo es host/emu/sim/dataset, no una instalación real.

La CI de GitHub no está operativa a esta fecha: existen 4 workflows
(`ci.yml`, `android-tests.yml`, `ios-build.yml`, `supabase-tests.yml`), pero
están en `startup_failure` desde el 8-dic-2026, con 0 jobs y 0 checks; el
último run con éxito es del 31-oct-2026 [medido con `gh run list` y
check-runs]. No hay `host-tests.yml`. No interpretes un README antiguo como
prueba de CI verde.

## 1. Clonar

```bash
git clone https://github.com/nicogarrr/lazarillo.git
cd lazarillo
```

El repositorio es privado a 2026-12-09: necesitas acceso con tu cuenta. No hay
submódulos ni `.gitmodules`. El árbol completo de RuView se retiró;
su procedencia y licencia quedan en
`Indoor-UWB/modules/csi/provenance/` [leído]. No hace falta ningún
`git submodule update`.

## 2. Requisitos

| Entorno | Necesitas |
|---|---|
| Común | git, bash, g++ con C++17, Python 3 y Node.js 22 |
| Replay completo | NumPy, pandas, SciPy, scikit-learn y Matplotlib |
| Rust | cargo (solver, vitals y consumidor) |
| Navegador | Google Chrome para `test_browser.mjs` |
| Banco UWB host | headers de ArduinoJson 6.21.5 |
| Núcleo CSI | cJSON 1.7.19 y, para el build del nodo, docker |
| Android | JDK 17, Android SDK `platforms;android-36`, `build-tools;35.0.0`, testlib de Robolectric y Pillow; no se usa Gradle |
| Supabase | PostgreSQL local con `initdb`, `pg_ctl` y `psql` (el script no exige Docker; también se ha ejecutado en contenedor) |
| iOS | macOS con Xcode y `xcodegen`; no hay toolchain Swift en este entorno |

Notas por sistema:

- **Windows:** usa Git Bash o WSL para los `.sh`; el `g++` de MSYS2/MinGW
  sirve para el banco host. Para docker, prefija `MSYS_NO_PATHCONV=1` (ver
  sección 6). El test de permisos 0600 del producto no es fiable en NTFS:
  de ahí el 16/17 local [reportado 2026-12-09]. Las rutas `/tmp` de los
  ejemplos se traducen o se sustituyen por una carpeta temporal propia.
- **macOS:** Xcode Command Line Tools para compilar; `brew install xcodegen`
  solo si vas a generar el proyecto iOS. El resto del banco es igual.
- **Linux:** es el entorno de la CI histórica; sirve como referencia para
  Android/Supabase.

## 3. Banco de pruebas común (sin hardware)

Entrada común del repo [leído: `scripts/test_lazarillo.sh`]:

```bash
bash scripts/test_lazarillo.sh quick
bash scripts/test_lazarillo.sh full
bash scripts/test_lazarillo.sh esp32
```

- `quick`: alertas, seguridad, captura, contrato y fusión IMU, cir-quality,
  anchor-matrix, Kalman, vitals Rust, scan-room, MQTT simulado, crate de
  fusión, build de `lazarillo_refine`, servicio, tuning, product-ui,
  product, installer y consumidor de fusión. No necesita placas.
- `full`: contratos + `quick` + banco host UWB, `run_all.sh`, webui,
  navegador Chrome, replay completo y núcleo CSI con cJSON fijado. Exige
  `CJSON_DIR` y `ARDUINOJSON_SRC`; no hay salto silencioso.
- `esp32`: solo compila/enlaza tag y anchor para WROVER con el toolchain
  fijado. Compilar no prueba radio, SPI, coexistencia ni tiempos.

Dependencias del banco y cJSON 1.7.19:

```bash
python3 -m pip install -r Indoor-UWB/tests/requirements-tests.txt
git clone --depth 1 --branch v6.21.5 https://github.com/bblanchon/ArduinoJson.git /tmp/lazarillo-arduinojson
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src
git clone --depth 1 --branch v1.7.19 https://github.com/DaveGamble/cJSON.git /tmp/lazarillo-cjson1719
export CJSON_DIR=/tmp/lazarillo-cjson1719
```

Pasos individuales si hace falta aislar un fallo:

```bash
cd Indoor-UWB/tests
bash host/run_tests.sh
bash host/webui/run_webui_tests.sh
bash run_all.sh
```

Pruebas adicionales desde la raíz:

```bash
MPLBACKEND=Agg python3 Indoor-UWB/tests/host/test_movement_replay.py
cargo test --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml
cargo test --manifest-path Indoor-UWB/modules/csi/vendor/vitals/Cargo.toml
bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh
```

Host tests del nodo CSI (la suite completa NO está verde a propósito: falta
el snapshot de release lite, ver `Indoor-UWB/modules/csi/README.md`):

```bash
make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test host_tests_core CJSON_DIR=/tmp/lazarillo-cjson1719
```

## 4. Producto offline (una configuración)

El ejemplo de producto usa el binario Rust del solver. **Compílalo antes**,
o el producto fallará al buscar `target/debug/lazarillo_refine`:

```bash
cargo build --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml --bin lazarillo_refine
python3 Indoor-UWB/product/lazarillo.py \
  --config Indoor-UWB/product/config.sim.json \
  --input Indoor-UWB/product/examples/demo.jsonl
```

Produce HA simulado, reglas y baseline; no abre sockets, no publica MQTT real
y no avisa a personas. El panel loopback opcional:

```bash
python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --serve --tokens-file /ruta/fuera-del-repo/hashes --duration-s 30
```

El fichero de tokens debe ser regular, fuera del repo y 0600 (en Windows no
se puede garantizar), con líneas `principal:rol:sha256(token)`. Solo
loopback; Basic sin TLS no es seguridad de red real [leído:
`Indoor-UWB/product/README.md`].

Servicio vivo local (opcional, misma tubería, solo loopback/broker simulado):

```bash
bash Indoor-UWB/service/run_service_tests.sh
python3 Indoor-UWB/service/service.py \
  --product-config Indoor-UWB/product/config.sim.json \
  --service-config Indoor-UWB/service/examples/service.sim.json \
  --record /tmp/sesion.jsonl --duration-s 10
```

QoS0 sin auth/TLS/ACL; ninguna alerta sale del proceso [leído:
`Indoor-UWB/service/README.md`].

## 5. Laboratorio de escaneo de sala (scan-room)

```bash
cd Indoor-UWB/tools/scan-room
python3 -m http.server 8765    # abrir http://localhost:8765
python3 test_zones.py          # zonas sintéticas hogar/pista
python3 test_geometry.py
node test_registration.mjs
```

Sin backend ni subidas: el PLY se lee en el navegador. Todo lo que produce
es SIMULADO hasta registrar un escaneo real con medidas independientes
[leído: scan-room README].

## 6. Firmware del nodo CSI (build con docker, sin placa)

Desde la raíz del repo [leído: `Indoor-UWB/modules/csi/firmware/esp32-csi-node/RUNBOOK.md`]:

```bash
MSYS_NO_PATHCONV=1 docker run --rm \
  -v "$(pwd)/Indoor-UWB/modules/csi/firmware/esp32-csi-node:/project" -w /project \
  espressif/idf:v5.4 bash -c \
  "cat sdkconfig.defaults sdkconfig.defaults.16mb sdkconfig.defaults.esp32c6 \
     > sdkconfig.defaults.build && \
   SDKCONFIG_DEFAULTS='sdkconfig.defaults.build' idf.py set-target esp32c6 && \
   idf.py build"
```

Ojo: el RUNBOOK asume que su directorio es la raíz del repo; en Lazarillo el
nodo vive bajo `Indoor-UWB/modules/csi/`, por eso el `-v` de arriba lleva el
prefijo [supuesto corregido: la ruta original `$(pwd)/firmware/...` solo
funciona en el repo upstream]. `MSYS_NO_PATHCONV=1` evita que Git Bash en
Windows reescriba la ruta del contenedor.

## 7. Android, Supabase e iOS (fuera de la entrada común)

Estos bancos no forman parte de `test_lazarillo.sh`; tienen sus propios
comandos y requisitos.

Android (host, sin emulador):

```bash
bash scripts/fetch_android_testlib.sh
bash apps/lazarilloos/tests/run.sh          # 228 @Test
bash apps/familia-android/tests/run.sh   # 46 @Test
```

El flujo real de instalación en un móvil y las alternativas sin ordenador
están en [`INSTALACION-SIN-ORDENADOR.md`](INSTALACION-SIN-ORDENADOR.md); el
payload de QR y el DPC que falta, en [`QR-PROVISIONING.md`](QR-PROVISIONING.md).

Requiere `ANDROID_SDK_ROOT`, `platforms;android-36`, `build-tools;35.0.0`,
JDK 17 y Pillow. No hay dispositivo real.

Supabase (Postgres local; 001-016):

```bash
bash supabase/tests/run_local_tests.sh
```

Aplica las 16 migraciones y los 12 tests SQL en un clúster temporal. La 013
usa un stub SIMULADO de `storage`; no toca un Supabase real [leído:
`supabase/tests/run_local_tests.sh`]. También se ha ejecutado en Docker
[reportado 2026-12-09].

iOS (solo macOS con Xcode y xcodegen):

```bash
cd apps/familia-ios
xcodegen generate
xcodebuild -project LazarilloOSFamilia.xcodeproj -scheme LazarilloOSFamilia \
  -configuration Debug -destination 'platform=iOS Simulator,name=iPhone 15' \
  CODE_SIGNING_ALLOWED=NO test
```

Hay 6 XCTest en `Tests/FamilyLinkTextTests.swift`; no se han compilado ni
ejecutado en este entorno por falta de toolchain Swift [leído]. Ajusta el
simulador disponible en tu Xcode.

## 8. Con hardware (PENDIENTE: placas no compradas)

Esquema del flujo, aún no ejecutado en el TFM [leído: `Indoor-UWB/README.md`]:

1. Flashear `Indoor-UWB/firmware/anchors/anchor/anchor.ino` en cada ancla,
   fijando `ID_PONG` (1-6) distinto en cada una.
2. Copiar `Indoor-UWB/firmware/tag/uwb_tag/secrets.example.h` a `secrets.h`
   (gitignored) con el WiFi real y flashear `uwb_tag.ino` en el tag.
   Nunca commitear `secrets.h`.
3. Capturar: `python Indoor-UWB/mqtt/uwb_data_collector.py` (CSV en
   `uwb_data/`).
4. Replay: `python Indoor-UWB/replay/movement_replay.py <csv>`.
5. Análisis: `python Indoor-UWB/analyze_performance.py <csv> --gt-x X --gt-y Y`.

Límites que hay que decir en voz alta:

- No hay validación en placa en este HEAD: ni radio, ni SPI, ni coexistencia
  WiFi/UWB, ni z_true, ni calibración de anclas.
- El MQTT del tag es anónimo en el prototipo; el servicio solo admite
  loopback/broker simulado, QoS0 y sin TLS.
- La fusión real UWB+CSI no está validada: el crate y su adaptador solo
  tienen pruebas sintéticas y fallback UWB-only.
- El CSI es advisory; no identifica personas ni suprime alarmas.
- Nada de esto es una alarma médica ni una llamada de emergencia real.

## 9. Normas del repo

- No regenerar goldens para ocultar una regresión: primero explicar la
  diferencia y revisar el cambio de firmware [leído: README raíz].
- No copiar ni fabricar metadatos de release para poner verde un test
  [leído: `Indoor-UWB/modules/csi/README.md`].
- Toda cifra nueva en docs o informes lleva etiqueta de evidencia
  (medido / simulado / leído / supuesto) y su fuente.
- Si se distribuyen binarios del firmware, revisar la obligación GPLv3 de
  fuente correspondiente; el aviso actual apunta a un repo privado y no
  basta por sí solo [leído: `Indoor-UWB/firmware/NOTICE-GPLv3.md`].
