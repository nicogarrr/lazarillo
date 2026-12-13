#!/usr/bin/env bash
# Bootstrap reproducible de la toolchain LOCAL de bancos (Linux x86_64).
#
# La ronda de verificacion local (2026-12-13, PR #265) tuvo que instalar a
# mano JDK/Android/Deno/Chrome/cargo/Postgres y la toolchain se borro al
# cerrar: reproducir el banco exigia rehacerlo todo. Este script lo deja en
# un comando, con versiones fijas y sha256 comprobado, todo bajo
# $LAZARILLO_TOOLCHAIN (por defecto .toolchain/, ignorado por git) y sin
# tocar el sistema ni $HOME.
#
#   bash scripts/bootstrap_toolchain.sh check     # que hay / que falta
#   bash scripts/bootstrap_toolchain.sh deno browser
#   bash scripts/bootstrap_toolchain.sh local     # todo menos ESP32 e iOS
#   bash scripts/bootstrap_toolchain.sh all       # local + ESP32 (lento)
#   source .toolchain/env.sh                      # PATH y variables
#
# Perfiles: python deno browser android rust postgres cjson esp32 local all
# Opciones: --dry-run (imprime lo que haria, sin descargar), --check.
#
# Honestidad: instalar no es verificar. Tras el bootstrap hay que correr los
# bancos (ci_local.sh, test_edge_functions.sh con REQUIRE_DENO=1,
# product-ui sin ALLOW_SKIP_BROWSER, test_lazarillo.sh esp32) y solo eso
# cuenta como evidencia. iOS sigue exigiendo macOS/Xcode: no hay bootstrap.
#
# Proxy con autenticacion: algunas herramientas (arduino-cli/Go, Maven/Java)
# no usan el proxy autenticado del entorno y fallan con errores TLS. Si
# https_proxy lleva credenciales y el perfil es esp32, se levanta un puente
# local sin auth (scripts/proxy_bridge.py, solo 127.0.0.1) durante la
# instalacion y se apaga al salir. Las credenciales nunca se escriben en
# disco ni en env.sh: el puente las lee del entorno.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
TC="${LAZARILLO_TOOLCHAIN:-$ROOT/.toolchain}"

# --- Versiones fijas (subirlas es un cambio revisado, con sha256 nuevo) ---
DENO_VERSION="2.1.4"
DENO_SHA256="54a81939cccb2af114c4d0a68a554cf4a04b1f08728e70f663f83781de19d785"
CHROME_VERSION="131.0.6778.204"
CHROME_SHA256="fba7d5e87cdcf0dc974c9ac8a0a9dbcf5686c935455d5e6beed337c6ada88bc2"
JDK_VERSION="17.0.13+11"
JDK_SHA256="8682892fc02965930b9022c066fa164dd6f458ef4a5dc262016aa28333b30f49"
MAVEN_VERSION="3.9.9"
MAVEN_SHA256="7a9cdf674fc1703d6382f5f330b3d110ea1b512b51f1652846d9e4e8a588d766"
ANDROID_PLATFORM_ZIP="platform-36_r02.zip"
ANDROID_PLATFORM_SHA256="37607369a28c5b640b3a7998868d45898ebcb777565a0e85f9acf36f29631d2e"
ANDROID_BUILDTOOLS_ZIP="build-tools_r35_linux.zip"
ANDROID_BUILDTOOLS_SHA256="bd3a4966912eb8b30ed0d00b0cda6b6543b949d5ffe00bea54c04c81e1561d88"
RUST_TOOLCHAIN="1.85.0"
RUSTUP_VERSION="1.28.2"
CJSON_VERSION="1.7.19"
CJSON_SHA256="7fa616e3046edfa7a28a32d5f9eacfd23f92900fe1f8ccd988c1662f30454562"
ARDUINOJSON_VERSION="6.21.5"
ARDUINOJSON_SHA256="27cd4891596fa1a70e35851231958ea2b0719a37d0af110e9e085eb5500be0c3"
POSTGRES_VERSION="16.2.0"
POSTGRES_SHA256="39d61096e3225b227ea3837cf7846abafcc1d7023c252c73d5f49815378d4f8d"
# Robolectric 4.14.1 (scripts/android-testlib-pom.xml) descarga android-all
# en ejecucion; precargarlo deja el banco Android offline y reproducible.
ROBOLECTRIC_ANDROID_ALL="14-robolectric-10818077-i7 15-robolectric-12650502-i7"
# Banco full (run_all/host/replay) exige tambien pandas/scipy/sklearn/
# matplotlib: mismos pines que Indoor-UWB/tests/requirements-tests.txt.
PIP_PINS="pyserial==3.5 pyyaml==6.0.2 pillow==11.0.0 pgserver==0.1.4 jsonschema==4.26.0 numpy==2.2.6 pandas==2.3.3 scipy==1.15.3 scikit-learn==1.7.2 matplotlib==3.10.9"

DRY_RUN=0
PROFILES=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --check|check) PROFILES+=(check) ;;
    -h|--help) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    python|deno|browser|android|rust|postgres|cjson|esp32|local|all) PROFILES+=("$arg") ;;
    *) echo "ERROR: perfil desconocido: $arg (python deno browser android rust postgres cjson esp32 local all check)" >&2; exit 2 ;;
  esac
done
[ ${#PROFILES[@]} -gt 0 ] || PROFILES=(check)

# Expande local/all sin duplicar.
EXPANDED=()
add_profile() {
  local p
  for p in "${EXPANDED[@]:-}"; do [ "$p" = "$1" ] && return 0; done
  EXPANDED+=("$1")
}
for p in "${PROFILES[@]}"; do
  case "$p" in
    local) for q in python deno browser android rust postgres cjson; do add_profile "$q"; done ;;
    all)   for q in python deno browser android rust postgres cjson esp32; do add_profile "$q"; done ;;
    *) add_profile "$p" ;;
  esac
done

say() { printf '%s\n' "$*"; }
run() {
  if [ "$DRY_RUN" = 1 ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi
}
need_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "ERROR: falta $1 en PATH" >&2; exit 1; }; }

download() { # url destino sha256
  local url="$1" dest="$2" sha="$3"
  if [ -f "$dest" ] && echo "$sha  $dest" | sha256sum -c - >/dev/null 2>&1; then
    say "cache OK: $(basename "$dest")"
    return 0
  fi
  say "descargando $(basename "$dest")"
  if [ "$DRY_RUN" = 1 ]; then printf '[dry-run] curl -fsSL -o %s %s\n' "$dest" "$url"; return 0; fi
  mkdir -p "$(dirname "$dest")"
  curl -fsSL --retry 3 -o "$dest.part" "$url"
  if ! echo "$sha  $dest.part" | sha256sum -c - >/dev/null; then
    echo "ERROR: sha256 no coincide para $dest (esperado $sha)" >&2
    rm -f "$dest.part"; exit 1
  fi
  mv "$dest.part" "$dest"
}

write_env() {
  [ "$DRY_RUN" = 1 ] && { say "[dry-run] escribir $TC/env.sh"; return 0; }
  mkdir -p "$TC/tmp"
  cat > "$TC/env.sh" <<EOF
# Generado por scripts/bootstrap_toolchain.sh. Uso: source .toolchain/env.sh
export LAZARILLO_TOOLCHAIN="$TC"
export PATH="$TC/bin:$TC/venv/bin:$TC/jdk/bin:$TC/apache-maven-$MAVEN_VERSION/bin:$TC/cargo/bin:\$PATH"
export JAVA_HOME="$TC/jdk"
export ANDROID_SDK_ROOT="$TC/android-sdk"
export TESTLIB="$TC/testlib"
export ROBOLECTRIC_CACHE="$TC/robolectric-cache"
export CHROME_BIN="$TC/bin/google-chrome"
export CJSON_DIR="$TC/cJSON-$CJSON_VERSION"
export ARDUINOJSON_SRC="$TC/ArduinoJson-$ARDUINOJSON_VERSION/src"
export DENO_DIR="$TC/deno-dir"
export RUSTUP_HOME="$TC/rustup"
export CARGO_HOME="$TC/cargo"
# TMPDIR no se exporta: Chrome headless no arranca con el perfil bajo una
# ruta larga (socket Singleton) y /tmp suele bastar. Si /tmp es un tmpfs
# pequeno y el ensayo SQL falla en initdb: export TMPDIR="$TC/tmp"
EOF
  local psql_bin
  psql_bin="$(find "$TC/venv" -path '*/pgserver/pginstall/bin/psql' -type f 2>/dev/null | head -n 1 || true)"
  if [ -x "$TC/postgres/bin/initdb" ]; then
    printf 'export PG_BIN="%s/postgres/bin"\n' "$TC" >> "$TC/env.sh"
  fi
  if [ -n "$psql_bin" ]; then
    printf 'export PSQL_BIN="%s"\n' "$psql_bin" >> "$TC/env.sh"
  fi
  say "entorno listo: source $TC/env.sh"
}

profile_python() {
  need_cmd python3
  if [ ! -x "$TC/venv/bin/python" ]; then
    run python3 -m venv "$TC/venv"
  fi
  # shellcheck disable=SC2086
  run "$TC/venv/bin/pip" install -q --disable-pip-version-check $PIP_PINS
  [ "$DRY_RUN" = 1 ] || "$TC/venv/bin/python" -c \
    "import serial, yaml, PIL, pgserver, numpy, pandas, scipy, sklearn, matplotlib; print('python venv OK (pyserial, PyYAML, Pillow, pgserver, numpy, pandas, scipy, sklearn, matplotlib)')"
}

profile_deno() {
  need_cmd curl; need_cmd unzip
  download "https://github.com/denoland/deno/releases/download/v$DENO_VERSION/deno-x86_64-unknown-linux-gnu.zip" \
    "$TC/dl/deno-$DENO_VERSION.zip" "$DENO_SHA256"
  if [ "$DRY_RUN" = 0 ] && { [ ! -x "$TC/bin/deno" ] || ! "$TC/bin/deno" --version 2>/dev/null | head -n 1 | grep -q "$DENO_VERSION"; }; then
    mkdir -p "$TC/bin"
    unzip -qo "$TC/dl/deno-$DENO_VERSION.zip" -d "$TC/bin"
  fi
  [ "$DRY_RUN" = 1 ] || "$TC/bin/deno" --version | head -n 1
}

profile_browser() {
  need_cmd curl; need_cmd unzip
  download "https://storage.googleapis.com/chrome-for-testing-public/$CHROME_VERSION/linux64/chrome-linux64.zip" \
    "$TC/dl/chrome-$CHROME_VERSION.zip" "$CHROME_SHA256"
  if [ "$DRY_RUN" = 0 ] && [ ! -x "$TC/chrome-linux64/chrome" ]; then
    unzip -qo "$TC/dl/chrome-$CHROME_VERSION.zip" -d "$TC"
  fi
  if [ "$DRY_RUN" = 0 ]; then
    mkdir -p "$TC/bin"
    ln -sf ../chrome-linux64/chrome "$TC/bin/google-chrome"
    "$TC/bin/google-chrome" --version
  fi
}

profile_android() {
  need_cmd curl; need_cmd unzip; need_cmd tar; need_cmd python3
  download "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-${JDK_VERSION/+/%2B}/OpenJDK17U-jdk_x64_linux_hotspot_${JDK_VERSION/+/_}.tar.gz" \
    "$TC/dl/jdk-$JDK_VERSION.tar.gz" "$JDK_SHA256"
  download "https://archive.apache.org/dist/maven/maven-3/$MAVEN_VERSION/binaries/apache-maven-$MAVEN_VERSION-bin.tar.gz" \
    "$TC/dl/apache-maven-$MAVEN_VERSION-bin.tar.gz" "$MAVEN_SHA256"
  download "https://dl.google.com/android/repository/$ANDROID_PLATFORM_ZIP" \
    "$TC/dl/$ANDROID_PLATFORM_ZIP" "$ANDROID_PLATFORM_SHA256"
  download "https://dl.google.com/android/repository/$ANDROID_BUILDTOOLS_ZIP" \
    "$TC/dl/$ANDROID_BUILDTOOLS_ZIP" "$ANDROID_BUILDTOOLS_SHA256"
  [ "$DRY_RUN" = 1 ] && return 0
  if [ ! -x "$TC/jdk/bin/java" ]; then
    mkdir -p "$TC/jdk-extract"
    tar -xzf "$TC/dl/jdk-$JDK_VERSION.tar.gz" -C "$TC/jdk-extract" --strip-components=1
    mv "$TC/jdk-extract" "$TC/jdk"
  fi
  [ -x "$TC/apache-maven-$MAVEN_VERSION/bin/mvn" ] || tar -xzf "$TC/dl/apache-maven-$MAVEN_VERSION-bin.tar.gz" -C "$TC"
  if [ ! -f "$TC/android-sdk/platforms/android-36/android.jar" ]; then
    mkdir -p "$TC/android-sdk/platforms"
    unzip -qo "$TC/dl/$ANDROID_PLATFORM_ZIP" -d "$TC/android-sdk/platforms"
    # El zip trae android-36/ en la raiz; si trae otro nombre, normalizar.
    if [ ! -d "$TC/android-sdk/platforms/android-36" ]; then
      local inner
      inner="$(find "$TC/android-sdk/platforms" -maxdepth 2 -name android.jar | head -n 1)"
      [ -n "$inner" ] || { echo "ERROR: android.jar no encontrado tras descomprimir la plataforma" >&2; exit 1; }
      mv "$(dirname "$inner")" "$TC/android-sdk/platforms/android-36"
    fi
  fi
  if [ ! -x "$TC/android-sdk/build-tools/35.0.0/aapt2" ]; then
    mkdir -p "$TC/android-sdk/build-tools/35.0.0"
    unzip -qo "$TC/dl/$ANDROID_BUILDTOOLS_ZIP" -d "$TC/build-tools-extract"
    local bt
    bt="$(find "$TC/build-tools-extract" -maxdepth 2 -name aapt2 | head -n 1)"
    [ -n "$bt" ] || { echo "ERROR: aapt2 no encontrado tras descomprimir build-tools" >&2; exit 1; }
    cp -a "$(dirname "$bt")/." "$TC/android-sdk/build-tools/35.0.0/"
    rm -rf "$TC/build-tools-extract"
  fi
  "$TC/jdk/bin/java" -version 2>&1 | head -n 1
  # testlib: Maven si puede salir a la red; si Java no tiene red (VM con
  # sentinel), el resolver Python equivalente lee el mismo POM.
  mkdir -p "$TC/testlib" "$TC/robolectric-cache"
  if ! compgen -G "$TC/testlib/*.jar" >/dev/null; then
    if [ "${LAZARILLO_TESTLIB_PYTHON:-0}" = 1 ] || \
       ! JAVA_HOME="$TC/jdk" PATH="$TC/jdk/bin:$TC/apache-maven-$MAVEN_VERSION/bin:$PATH" \
         TESTLIB="$TC/testlib" bash scripts/fetch_android_testlib.sh; then
      say "resolviendo testlib con scripts/fetch_android_testlib.py (fallback Python)"
      python3 scripts/fetch_android_testlib.py "$TC/testlib" "$ROOT"
    fi
  fi
  local v
  for v in $ROBOLECTRIC_ANDROID_ALL; do
    local jar="android-all-instrumented-$v.jar"
    if [ ! -f "$TC/robolectric-cache/$jar" ]; then
      say "descargando $jar (cache Robolectric offline)"
      curl -fsSL --retry 3 -o "$TC/robolectric-cache/$jar.part" \
        "https://repo.maven.apache.org/maven2/org/robolectric/android-all-instrumented/$v/$jar"
      mv "$TC/robolectric-cache/$jar.part" "$TC/robolectric-cache/$jar"
    fi
  done
  say "Android listo: SDK en $TC/android-sdk, testlib $(ls "$TC/testlib"/*.jar | wc -l) jars"
}

profile_rust() {
  need_cmd curl
  if [ "$DRY_RUN" = 0 ] && [ -x "$TC/cargo/bin/cargo" ] && \
     RUSTUP_HOME="$TC/rustup" CARGO_HOME="$TC/cargo" "$TC/cargo/bin/cargo" --version 2>/dev/null | grep -q .; then
    RUSTUP_HOME="$TC/rustup" CARGO_HOME="$TC/cargo" "$TC/cargo/bin/cargo" --version
    return 0
  fi
  download_rustup() {
    mkdir -p "$TC/dl"
    curl -fsSL --retry 3 -o "$TC/dl/rustup-init" \
      "https://static.rust-lang.org/rustup/archive/$RUSTUP_VERSION/x86_64-unknown-linux-gnu/rustup-init"
    chmod +x "$TC/dl/rustup-init"
  }
  if [ "$DRY_RUN" = 1 ]; then
    say "[dry-run] rustup $RUSTUP_VERSION + toolchain $RUST_TOOLCHAIN en $TC/rustup"
    return 0
  fi
  [ -x "$TC/dl/rustup-init" ] || download_rustup
  RUSTUP_HOME="$TC/rustup" CARGO_HOME="$TC/cargo" "$TC/dl/rustup-init" -y \
    --default-toolchain "$RUST_TOOLCHAIN" --profile minimal --no-modify-path
  RUSTUP_HOME="$TC/rustup" CARGO_HOME="$TC/cargo" "$TC/cargo/bin/cargo" --version
}

profile_postgres() {
  # Servidor Postgres embebido (zonky, con contrib: pgcrypto incluido, sin
  # stubs) + psql del venv (pgserver; zonky no trae cliente). OJO: initdb
  # se niega a correr como root: el ensayo SQL va como usuario normal.
  profile_python
  need_cmd curl; need_cmd unzip; need_cmd tar
  download "https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/$POSTGRES_VERSION/embedded-postgres-binaries-linux-amd64-$POSTGRES_VERSION.jar" \
    "$TC/dl/postgres-$POSTGRES_VERSION.jar" "$POSTGRES_SHA256"
  [ "$DRY_RUN" = 1 ] && return 0
  if [ ! -x "$TC/postgres/bin/initdb" ]; then
    mkdir -p "$TC/postgres"
    unzip -qo "$TC/dl/postgres-$POSTGRES_VERSION.jar" -d "$TC/postgres-jar"
    tar -xJf "$TC/postgres-jar/postgres-linux-x86_64.txz" -C "$TC/postgres"
    rm -rf "$TC/postgres-jar"
  fi
  [ -f "$TC/postgres/share/postgresql/extension/pgcrypto.control" ] || \
    { echo "ERROR: Postgres sin pgcrypto en $TC/postgres" >&2; exit 1; }
  "$TC/postgres/bin/postgres" --version
}

profile_cjson() {
  need_cmd curl; need_cmd tar
  download "https://github.com/DaveGamble/cJSON/archive/refs/tags/v$CJSON_VERSION.tar.gz" \
    "$TC/dl/cjson-$CJSON_VERSION.tar.gz" "$CJSON_SHA256"
  if [ "$DRY_RUN" = 0 ] && [ ! -f "$TC/cJSON-$CJSON_VERSION/cJSON.h" ]; then
    tar -xzf "$TC/dl/cjson-$CJSON_VERSION.tar.gz" -C "$TC"
  fi
  [ "$DRY_RUN" = 1 ] || say "cJSON $CJSON_VERSION en $TC/cJSON-$CJSON_VERSION"
  # ArduinoJson: lo exige el banco quick (contracts) via ARDUINOJSON_SRC y
  # es la misma version que compila el firmware ESP32.
  download "https://github.com/bblanchon/ArduinoJson/archive/refs/tags/v$ARDUINOJSON_VERSION.tar.gz" \
    "$TC/dl/arduinojson-$ARDUINOJSON_VERSION.tar.gz" "$ARDUINOJSON_SHA256"
  if [ "$DRY_RUN" = 0 ] && [ ! -f "$TC/ArduinoJson-$ARDUINOJSON_VERSION/src/ArduinoJson.h" ]; then
    tar -xzf "$TC/dl/arduinojson-$ARDUINOJSON_VERSION.tar.gz" -C "$TC"
  fi
  [ "$DRY_RUN" = 1 ] || say "ArduinoJson $ARDUINOJSON_VERSION en $TC/ArduinoJson-$ARDUINOJSON_VERSION"
}

BRIDGE_PID=""
start_proxy_bridge_if_needed() {
  # Solo si el proxy del entorno lleva credenciales: arduino-cli/Go no lo
  # usan y muere con "tls: first record does not look like a TLS handshake".
  local proxy="${https_proxy:-${HTTPS_PROXY:-}}"
  case "$proxy" in
    *://*@*) ;;
    *) return 0 ;;
  esac
  [ "$DRY_RUN" = 1 ] && { say "[dry-run] puente de proxy local en 127.0.0.1:${LAZARILLO_PROXY_BRIDGE_PORT:-18080}"; return 0; }
  local port="${LAZARILLO_PROXY_BRIDGE_PORT:-18080}"
  LAZARILLO_PROXY_BRIDGE_PORT="$port" python3 scripts/proxy_bridge.py \
    > "$TC/proxy-bridge.log" 2>&1 &
  BRIDGE_PID=$!
  trap '[ -n "$BRIDGE_PID" ] && kill "$BRIDGE_PID" 2>/dev/null || true' EXIT
  local i
  for i in $(seq 1 50); do
    if python3 -c "import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1',$port))==0 else 1)"; then
      break
    fi
    sleep 0.2
  done
  export https_proxy="http://127.0.0.1:$port" http_proxy="http://127.0.0.1:$port"
  export HTTPS_PROXY="$https_proxy" HTTP_PROXY="$http_proxy"
  export ALL_PROXY="$https_proxy" all_proxy="$https_proxy"
  say "puente de proxy local activo en 127.0.0.1:$port (solo durante el bootstrap)"
}

profile_esp32() {
  profile_python
  mkdir -p "$TC"
  start_proxy_bridge_if_needed
  # arduino-cli guarda su propio proxy en su config aislada; fijarlo al
  # puente si lo hay (sin puente, no tocar la config existente).
  if [ -n "$BRIDGE_PID" ] && [ -x "$TC/esp32/bin/arduino-cli" ]; then
    ARDUINO_DIRECTORIES_DATA="$TC/esp32/data" ARDUINO_DIRECTORIES_USER="$TC/esp32/user" \
    ARDUINO_DIRECTORIES_DOWNLOADS="$TC/esp32/dl" \
      "$TC/esp32/bin/arduino-cli" config set network.proxy "$https_proxy" >/dev/null
  fi
  if [ "$DRY_RUN" = 1 ]; then
    say "[dry-run] TOOLCHAIN_DIR=$TC/esp32 bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh"
    return 0
  fi
  PATH="$TC/venv/bin:$PATH" TOOLCHAIN_DIR="$TC/esp32" \
    bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh
  # Tras la primera instalacion, deja el proxy del puente en la config para
  # que compile_esp32.sh suelto tambien pueda actualizar indices.
  if [ -n "$BRIDGE_PID" ]; then
    ARDUINO_DIRECTORIES_DATA="$TC/esp32/data" ARDUINO_DIRECTORIES_USER="$TC/esp32/user" \
    ARDUINO_DIRECTORIES_DOWNLOADS="$TC/esp32/dl" \
      "$TC/esp32/bin/arduino-cli" config set network.proxy "$https_proxy" >/dev/null
  fi
}

profile_check() {
  say "Toolchain: $TC"
  local item
  check_one() { # nombre ruta comando-version
    if [ -e "$2" ]; then printf 'OK    %-28s %s\n' "$1" "$2"; else printf 'FALTA %-28s %s\n' "$1" "$2"; fi
  }
  check_one "python venv" "$TC/venv/bin/python"
  check_one "deno $DENO_VERSION" "$TC/bin/deno"
  check_one "chrome $CHROME_VERSION" "$TC/bin/google-chrome"
  check_one "jdk $JDK_VERSION" "$TC/jdk/bin/java"
  check_one "maven $MAVEN_VERSION" "$TC/apache-maven-$MAVEN_VERSION/bin/mvn"
  check_one "android platform-36" "$TC/android-sdk/platforms/android-36/android.jar"
  check_one "android build-tools 35" "$TC/android-sdk/build-tools/35.0.0/aapt2"
  check_one "testlib" "$TC/testlib"
  check_one "cargo $RUST_TOOLCHAIN" "$TC/cargo/bin/cargo"
  check_one "cJSON $CJSON_VERSION" "$TC/cJSON-$CJSON_VERSION/cJSON.h"
  check_one "ArduinoJson $ARDUINOJSON_VERSION" "$TC/ArduinoJson-$ARDUINOJSON_VERSION/src/ArduinoJson.h"
  check_one "postgres $POSTGRES_VERSION" "$TC/postgres/bin/initdb"
  check_one "esp32 arduino-cli" "$TC/esp32/bin/arduino-cli"
  check_one "env.sh" "$TC/env.sh"
  say "Instala con: bash scripts/bootstrap_toolchain.sh local   (o all, con ESP32)"
}

for p in "${EXPANDED[@]}"; do
  say "== perfil: $p"
  "profile_$p"
done
if [ "${EXPANDED[*]}" != "check" ]; then
  write_env
fi
