# Guia de arranque

De cero a un banco de pruebas verde sin hardware, y que falta para las
placas. Todos los comandos estan copiados de los README del repo y probados
en local [leido: README raiz, `Indoor-UWB/tests/README.md`,
`Indoor-UWB/modules/csi/README.md`, scan-room README, RUNBOOK del nodo CSI,
`scripts/test_lazarillo.sh`].

## 0. Que puedes hacer sin hardware

Todo menos flashear y medir en placa: banco host, emulador DW3000,
simulacion calibrada, replay de CSV reales, tests de la web UI, crate de
fusion Rust, compilacion de los dos firmwares Arduino y build del nodo CSI
con docker. Las placas del TFM aun no se han comprado, asi que cualquier
cifra del repo es host/emu/sim/dataset, no una instalacion real.

## 1. Clonar

```bash
git clone https://github.com/nicogarrr/lazarillo.git
cd lazarillo
```

**No hay submódulos ni `.gitmodules` en este repo.** El arbol paralelo
`RuView/` y sus 10 gitlinks se retiraron en `e029756c` tras extraer y probar la
seleccion CSI; los punteros y rutas solo se conservan como inventario historico
en `Indoor-UWB/modules/csi/provenance/REMOVED-GITLINKS.txt` y
`REMOVED-UPSTREAM-PATHS.txt`. No hace falta (ni funciona)
`git submodule update --init` [leido: `UPSTREAM.md`].

## 2. Requisitos

- git, bash, g++ con C++17, Python 3 y Node.js 22.
- Replay completo: NumPy, pandas, SciPy, scikit-learn y Matplotlib.
- Tests Rust: cargo.
- Escenarios de navegador: Google Chrome.
- Banco host: headers de ArduinoJson 6.21.5.

## 3. Banco de pruebas (sin hardware)

Entrada comun del repo [leido: `scripts/test_lazarillo.sh`]:

```bash
bash scripts/test_lazarillo.sh quick   # contrato de mensajes (contracts/tests/run_contract_tests.sh) + zonas/geometria/registro del scan-room + tests Rust del crate
bash scripts/test_lazarillo.sh full    # quick + banco UWB, webui, navegador y nucleo CSI (exige CJSON_DIR fijado, sin salto silencioso)
```

`full` necesita antes las dependencias del banco y cJSON 1.7.19:

```bash
python3 -m pip install -r Indoor-UWB/tests/requirements-tests.txt
git clone --depth 1 --branch v6.21.5 https://github.com/bblanchon/ArduinoJson.git /tmp/lazarillo-arduinojson
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src
git clone --depth 1 --branch v1.7.19 https://github.com/DaveGamble/cJSON.git /tmp/lazarillo-cjson1719
export CJSON_DIR=/tmp/lazarillo-cjson1719
```

Los pasos individuales que envuelve (por si hace falta aislar un fallo):

```bash
cd Indoor-UWB/tests
bash host/run_tests.sh
bash host/webui/run_webui_tests.sh
bash run_all.sh
```

Pruebas adicionales desde la raiz:

```bash
MPLBACKEND=Agg python3 Indoor-UWB/tests/host/test_movement_replay.py
cargo test --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml
bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh   # compila tag y anchor para WROVER, sin placas
```

Host tests del nodo CSI (suite completa NO verde a proposito: falta el
snapshot de release lite, ver `Indoor-UWB/modules/csi/README.md`):

```bash
make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test host_tests_core CJSON_DIR=/tmp/lazarillo-cjson1719
```

## 4. Laboratorio de escaneo de sala (scan-room)

```bash
cd Indoor-UWB/tools/scan-room
python3 -m http.server 8765    # abrir http://localhost:8765
python3 test_zones.py          # zonas sinteticas hogar/pista
python3 test_geometry.py
node test_registration.mjs
```

Sin backend ni subidas: el PLY se lee en el navegador. Todo lo que produce
es SIMULADO hasta registrar un escaneo real con medidas independientes
[leido: scan-room README].

## 5. Firmware del nodo CSI (build con docker, sin placa)

Desde la raiz del repo [leido: `Indoor-UWB/modules/csi/firmware/esp32-csi-node/RUNBOOK.md`]:

```bash
MSYS_NO_PATHCONV=1 docker run --rm \
  -v "$(pwd)/Indoor-UWB/modules/csi/firmware/esp32-csi-node:/project" -w /project \
  espressif/idf:v5.4 bash -c \
  "cat sdkconfig.defaults sdkconfig.defaults.16mb sdkconfig.defaults.esp32c6 \
     > sdkconfig.defaults.build && \
   SDKCONFIG_DEFAULTS='sdkconfig.defaults.build' idf.py set-target esp32c6 && \
   idf.py build"
```

Ojo: el RUNBOOK asume que su directorio es la raiz del repo; en Lazarillo el
nodo vive bajo `Indoor-UWB/modules/csi/`, por eso el `-v` de arriba lleva el
prefijo [supuesto corregido: la ruta original `$(pwd)/firmware/...` solo
funciona en el repo upstream].

## 6. Con hardware (PENDIENTE: placas no compradas)

Esquema del flujo, aun no ejecutado en el TFM [leido: `Indoor-UWB/README.md`]:

1. Flashear `Indoor-UWB/firmware/anchors/anchor/anchor.ino` en cada ancla,
   fijando `ID_PONG` (1-6) distinto en cada una.
2. Copiar `Indoor-UWB/firmware/tag/uwb_tag/secrets.example.h` a `secrets.h`
   (gitignored) con el WiFi real y flashear `uwb_tag.ino` en el tag.
   Nunca commitear `secrets.h`.
3. Capturar: `python Indoor-UWB/mqtt/uwb_data_collector.py` (CSV en
   `uwb_data/`).
4. Replay: `python Indoor-UWB/replay/movement_replay.py <csv>`.
5. Analisis: `python Indoor-UWB/analyze_performance.py <csv> --gt-x X --gt-y Y`.

## 7. Normas del repo

- No regenerar goldens para ocultar una regresion: primero explicar la
  diferencia y revisar el cambio de firmware [leido: README raiz].
- No copiar ni fabricar metadatos de release para poner verde un test
  [leido: `Indoor-UWB/modules/csi/README.md`].
- Toda cifra nueva en docs o informes lleva etiqueta de evidencia
  (medido / simulado / leido / supuesto) y su fuente.
- La UI redisenada vive en el PR #118 (borrador), fuera de `main` hasta
  aprobacion del propietario [leido: lista de PRs abiertos].
