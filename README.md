# Lazarillo: UWB + WiFi CSI

Lazarillo parte del TFG de localización UWB y de RuView para investigar localización indoor y sensado WiFi CSI. El objetivo del TFM es mejorar la altura z y estudiar autocalibración de anclas y fusión UWB + CSI. Son objetivos, no capacidades validadas en una instalación real.

Los historiales de origen se conservan. Desde la importación se han añadido correcciones de firmware, pruebas host, replay de CSV históricos y un emulador DW3000.

## Estructura

| Directorio | Proyecto | Origen | Commit importado | Licencia |
|---|---|---|---|---|
| `RuView/` | RuView (WiFi DensePose / sensing vía CSI) | github.com/ruvnet/RuView (público) | `3686bc77` (main) | MIT — ver `RuView/LICENSE` y `RuView/NOTICE` |
| `Indoor-UWB/` | Indoor UWB Tracking Platform (firmware + tools, TFG) | github.com/nicogarrr/Indoor-UWB-Tracking-Platform-Firmware-Tools- (privado) | `69aa3ffb` (main) | Ver aviso de licencias abajo |
| `ruview-lite/` | Selección de componentes CSI de RuView | Copia de trabajo reducida; ver `ruview-lite/IDEAS.md` | No aplica | Mantiene los avisos del código de origen |
| `Indoor-UWB/tests/` | Banco host, simulación, emulador y replay | Desarrollo de Lazarillo | No aplica | Ver archivos y avisos de origen |
| `Indoor-UWB/docs/` | Resultados, límites y arquitectura propuesta | Desarrollo de Lazarillo | No aplica | Documentación del proyecto |

## Estado de validación (2026-10-30)

- El banco host, los tests de la web y `run_all.sh` pasan en la línea base `09a374c2` (PR #95). CI: [host-tests de esa revisión](https://github.com/nicogarrr/lazarillo/actions/runs/40937039865). Reproducción local con g++, Python, Node y ArduinoJson 6.21.5.
- El replay usa CSV históricos de UWB. Reejecutar datos reales no es una prueba nueva en hardware ni demuestra que la geometría actual corresponda a cada captura.
- Los escenarios de radio, caídas y fusión que ejecuta el emulador son **simulados**, incluso cuando el ruido o la cadencia proceden de CSV reales. No son sensibilidad clínica ni precisión de una instalación real.
- Estas pruebas no compilan el firmware para ESP32 ni verifican SPI, coexistencia WiFi/UWB o el comportamiento eléctrico y temporal de las placas.
- No hay una medida global de fidelidad del 95 % frente a hardware. La z y la fusión siguen necesitando verdad-terreno y capturas nuevas con geometría conocida.

Detalles: [resumen de validación](Indoor-UWB/docs/RESUMEN_VALIDACION.md), [límites del túnel](Indoor-UWB/docs/FIDELIDAD_TUNEL.md) y [banco de pruebas](Indoor-UWB/tests/README.md).

## Ejecutar las pruebas sin hardware

Requisitos: git, bash, g++ con C++17, Python 3 con NumPy y Node.js. El banco host también necesita los headers de ArduinoJson 6.21.5. No hace falta inicializar los submódulos de RuView.

```bash
git clone --depth 1 --branch v6.21.5 https://github.com/bblanchon/ArduinoJson.git /tmp/lazarillo-arduinojson
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src
cd Indoor-UWB/tests
bash host/run_tests.sh
bash host/webui/run_webui_tests.sh
bash run_all.sh
```

Los scripts pueden regenerar salidas locales. No actualizar los golden para ocultar una regresión: primero explicar la diferencia y revisar el cambio de firmware.

## Licencias y atribución

- **RuView** es de **ruvnet** y se distribuye bajo licencia **MIT**. Su `LICENSE` y `NOTICE` originales se conservan dentro de `RuView/`. La atribución al autor original se mantiene.
- **Indoor-UWB** contiene la librería **DW3000** (`Indoor-UWB/DW3000/`), que está bajo **GPLv3** (de su autor original). Eso significa que cualquier obra derivada del firmware que la use queda sujeta a GPLv3. El resto del código propio del TFG no tiene licencia explícita: trátalo como "todos los derechos reservados" del autor.
- Al estar en directorios separados, cada subproyecto conserva sus propios términos; no se mezclan licencias.

## Alcance de la importación

- Se importó la rama `main` de cada repo. Las ramas extra que existen en cada origen (p. ej. `10-anclas`, `15-implementar-imu`… en Indoor-UWB; ramas `adr-*`… en RuView) **no** se copiaron; se pueden añadir después si hacen falta.
- RuView usa **submódulos git** (`RuView/vendor/*`, `RuView/v2/crates/*`): se conservan los punteros, pero el contenido de los submódulos no está clonado aquí. El mapeo de submódulos vive en el `.gitmodules` de la **raíz** (con rutas prefijadas `RuView/`; git solo lee el `.gitmodules` de la raíz del superproyecto). Para clonarlos, desde la raíz del repo: `git submodule update --init` (o `git submodule update --init RuView/vendor/midstream` para uno concreto). El `RuView/.gitmodules` original se conserva tal cual vino del upstream, pero no es el que usa git.
- La importación inicial no implicó integración funcional. El trabajo posterior y su alcance de validación se describen arriba; no confundir el banco host con validación del sistema completo en placa.

Importación inicial: 2026-10-28. Estado de validación actualizado: 2026-10-30.
