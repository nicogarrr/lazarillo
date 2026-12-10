#!/usr/bin/env bash
# Descarga las dependencias host de apps/lazarilloos/tests y
# apps/familia-android/tests (JUnit, Robolectric, androidx.test) a $TESTLIB.
# Linux/macOS. Sin secretos, sin hardware, sin Android SDK.
#
#   bash scripts/fetch_android_testlib.sh
#   TESTLIB="$PWD/.testlib" bash scripts/fetch_android_testlib.sh
#
# apps/*/tests/run.sh leen $TESTLIB (por defecto $HOME/testlib) y esperan jars
# planos. Maven deja los AAR sin explotar, así que aquí se extrae su
# classes.jar. Robolectric descarga android-all en ejecución en
# robolectric.dependency.dir (ROBOLECTRIC_CACHE en run.sh); en CI conviene
# cachear $HOME/.robolectric-cache.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
POM="$HERE/android-testlib-pom.xml"
DEST="${TESTLIB:-$HOME/testlib}"
MAVEN_DEP_PLUGIN="org.apache.maven.plugins:maven-dependency-plugin:3.6.1"

command -v mvn >/dev/null 2>&1 || { echo "ERROR: falta Maven (mvn)" >&2; exit 1; }
command -v unzip >/dev/null 2>&1 || { echo "ERROR: falta unzip (para extraer classes.jar de los AAR)" >&2; exit 1; }
[ -f "$POM" ] || { echo "ERROR: falta $POM" >&2; exit 1; }

mkdir -p "$DEST"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/android-testlib.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT

echo "== resolviendo dependencias ($POM)"
# OJO: en maven-dependency-plugin 3.6.1 los user-properties de estos dos
# parámetros NO llevan prefijo mdep. (help -Ddetail -Dgoal=copy-dependencies);
# con el prefijo se ignoraban y los jars caían en target/dependency [medido
# 10 dic 2026 con Maven 3.9.9].
mvn -q -B -f "$POM" \
  -DincludeScope=test \
  -DoutputDirectory="$STAGE" \
  "$MAVEN_DEP_PLUGIN:copy-dependencies"

# copy-dependencies deja los AAR tal cual; el banco compila con *.jar, así que
# extraemos classes.jar con un nombre único por artefacto.
shopt -s nullglob
for aar in "$STAGE"/*.aar; do
  base="$(basename "$aar" .aar)"
  if unzip -l "$aar" classes.jar >/dev/null 2>&1; then
    unzip -p "$aar" classes.jar > "$DEST/$base-classes.jar"
  else
    echo "AVISO: $base.aar no contiene classes.jar; se omite" >&2
  fi
done
for jar in "$STAGE"/*.jar; do
  cp -f "$jar" "$DEST/"
done

# find -maxdepth no existe en macOS/BSD; contamos con glob (nullglob activo).
count=0
for jar in "$DEST"/*.jar; do count=$((count + 1)); done
echo "testlib lista en $DEST ($count jars)"
