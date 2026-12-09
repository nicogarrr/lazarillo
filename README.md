# Lazarillo: UWB + WiFi CSI

Lazarillo parte del TFG de localización UWB y de RuView para investigar localización indoor y sensado WiFi CSI. El objetivo del TFM es mejorar la altura z y estudiar autocalibración de anclas y fusión UWB + CSI. Son objetivos, no capacidades validadas en una instalación real.

Tres escenarios objetivo sobre el mismo montaje ESP32: hogar con Home Assistant, personas mayores que viven solas y pista deportiva indoor (ver [arquitectura unificada](docs/ARQUITECTURA.md)).

Los historiales de origen se conservan. Desde la importación se han añadido correcciones de firmware, pruebas host, replay de CSV históricos y un emulador DW3000.

## Producto: entrada integrada offline

Mapa de evidencia y brechas: [PRODUCTO_ESTADO.md](docs/PRODUCTO_ESTADO.md).
Entrada única offline con una configuración:
`python3 Indoor-UWB/product/lazarillo.py --config Indoor-UWB/product/config.sim.json --input Indoor-UWB/product/examples/demo.jsonl`.
Conecta módulos existentes y produce HA simulado/reglas/baseline. No es aún
servicio instalado ni publica alertas reales.

CSI seleccionado, firmware y fusión están dentro de `Indoor-UWB/modules/csi`.
`bash scripts/test_lazarillo.sh quick|full|esp32` es la entrada común. El adaptador
Rust `lazarillo` conecta observaciones UWB tipadas al solver extraído con
identidad, boot, marco y antigüedad verificados. Pruebas sintéticas, no driver
ni fusión en placa. IMU es sólo diseño opcional. Procedencia: `components.json`.
`RuView/` completo se ha retirado tras extraer y probar la selección; procedencia, licencias e inventario conservados en `Indoor-UWB/modules/csi/provenance`. No hay submódulos.

## LazarilloOS: apps del mayor y de la familia

`apps/` y `supabase/` integran LazarilloOS (antes AbueloOS; copia MIT de
[htsecurity/movil-abuelos](https://github.com/htsecurity/movil-abuelos) con
mejoras propias; licencia conservada en `LICENSE.abueloos`). Detalle:
[INTEGRACION.md](INTEGRACION.md) y [arquitectura](docs/ARQUITECTURA-LAZARILLOOS.md).

### Conectar la nube (familia ⇄ LazarilloOS)

Todo usa UN solo `.env`: `apps/abueloos/.env` (se crea copiando
`apps/abueloos/.env.example`; nunca se sube al repo).

1. En la app de familia: crear la familia y dar de alta al abuelo
   (migración 008; el servidor genera el `elder_id`).
2. El admin genera el código de vinculación del móvil con su sesión
   (migración 010): `select abuelo_device_invite('<elder_id>');`
   y lo pone en `.env` como `ABUELOOS_DEVICE_CLAIM_CODE`.
3. Rellenar en `.env`: `ABUELOOS_SUPABASE_URL`, `ABUELOOS_SUPABASE_ANON_KEY`
   y `ABUELOOS_ELDER_ID`. Las credenciales del usuario `device` del móvil las
   CREA solo `scripts/connect_cloud.sh` (signup) y las guarda en el mismo
   `.env`.
4. Provisionar el móvil limpio por USB: `apps/abueloos/scripts/provision_phone.sh`
   (compila con `apps/abueloos/build.sh` → `apps/abueloos/abueloos.apk` si falta
   el APK) o, ya provisionado, `apps/abueloos/scripts/connect_cloud.sh`.

Detalle completo y estado honesto: [INTEGRACION.md](INTEGRACION.md).

Estado honesto: **todo aviso a personas es SIMULADO** (cola local + log en
nube; canal real solo cuando se autorice), **sin hardware probado** (tests
host: Robolectric y Postgres local), **perfil 112 simultáneo APAGADO por
defecto** y siempre simulado (verificación legal pendiente), **sin validación
clínica**. Nada aquí infiere caídas: solo registra lo declarado por la fuente.

## Estructura

| Directorio | Proyecto | Origen | Commit importado | Licencia |
|---|---|---|---|---|
| `Indoor-UWB/` | Indoor UWB Tracking Platform (firmware + tools, TFG) | github.com/nicogarrr/Indoor-UWB-Tracking-Platform-Firmware-Tools- (privado) | `69aa3ffb` (main) | Ver aviso de licencias abajo |
| `Indoor-UWB/modules/csi/` | Selección de componentes CSI de RuView | Copia de trabajo reducida; ver `Indoor-UWB/modules/csi/IDEAS.md` | No aplica | Mantiene los avisos del código de origen |
| `Indoor-UWB/tests/` | Banco host, simulación, emulador y replay | Desarrollo de Lazarillo | No aplica | Ver archivos y avisos de origen |
| `Indoor-UWB/docs/` | Resultados, límites y arquitectura propuesta | Desarrollo de Lazarillo | No aplica | Documentación del proyecto |


## Documentación

| Documento | Contenido |
|---|---|
| [Arquitectura unificada](docs/ARQUITECTURA.md) | Cómo encajan UWB, CSI, fusión, escaneo de sala y los tres usos; qué está integrado y qué no |
| [Mapa de módulos](docs/MAPA_MODULOS.md) | Cada directorio: qué es, procedencia, licencia y estado de validación |
| [Procedencia y licencias](docs/PROCEDENCIA_Y_LICENCIAS.md) | MIT/NOTICE de RuView, GPLv3 del driver DW3000, código propio, Radio-Vision y datasets |
| [Guía de arranque](docs/GUIA_ARRANQUE.md) | De cero al banco de pruebas verde sin hardware; qué falta para las placas |
| [Un repo, límites explícitos](docs/one-repo.md) | Fronteras de componentes, contrato de sensores y entrada común de pruebas (del piloto de integración) |
| [Plan del TFM](docs/TFM-PLAN.md) | Pregunta de investigación, experimentos E1-E6 y decisiones abiertas |
| [Marca](docs/MARCA.md) | LazarilloOS: única fuente del nombre en cada app, qué no cambia y por qué |
| [Resumen de validación](Indoor-UWB/docs/RESUMEN_VALIDACION.md) | Qué está medido, dónde y con qué límites |
| [Arquitectura de fusión](Indoor-UWB/docs/ARQUITECTURA_FUSION.md) | Capas tag/habitación/confirmación y valor por sensor |
| [Banco de pruebas](Indoor-UWB/tests/README.md) | Cómo se prueba el firmware sin hardware |
| [Limpieza e inventario](docs/LIMPIEZA-INVENTARIO.md) | Clasificación de los 838 ficheros (conservar/mover/borrar/licencias) y lista de borrados |

## Estado de validación (2026-10-31)

- Banco local sobre integración hasta PR #160: host, web y `run_all.sh` pasan por tandas auditadas. Quick incluye contratos geométricos, MQTT simulado, Rust y vitals; contrato de mensajes del firmware compilado contra mocks y adaptador UDP real verificados. Incluye regresiones de serialización WS/MQTT, geometría, filtros, replay y simulación. Las pruebas se ejecutaron con g++, Python, Node 22 y ArduinoJson 6.21.5.
- También se compilan y enlazan tag y anchor para ESP32 WROVER con core 2.0.17 y el script de toolchain fijada. Compilar no verifica SPI, coexistencia WiFi/UWB, radio ni comportamiento eléctrico y temporal de las placas.
- GitHub Actions tiene trabajos pendientes a fecha de esta revisión. Estos resultados son del banco local, no una afirmación de CI remota verde. El workflow ejecuta host, web, replay completo, Rust y compilación ESP32.
- El replay usa CSV históricos de UWB. Reejecutar datos reales no es una prueba nueva en hardware ni demuestra que la geometría actual corresponda a cada captura. La versión de filtros de las capturas históricas no está identificada.
- Los escenarios de radio, caídas y fusión del emulador son simulados, incluso cuando el ruido o la cadencia proceden de CSV reales. No son sensibilidad clínica ni precisión de una instalación real. La exploración pública ShimFall tampoco valida el detector ni su transferencia a personas mayores.
- No hay una medida global de fidelidad del 95 % frente a hardware. La z, RSSI absoluto y la fusión siguen necesitando verdad-terreno y capturas nuevas con geometría y revisión del chip conocidas.
- El emulador separa RMARKER de entrega al final del airtime. Los informes de cadencia muestran también los checks que fallan a tasas bajas; no prueban colisiones multitag ni capacidad de una ranura de 16 ms.
- La sensibilidad a 30 semillas del detector vigente está en `Indoor-UWB/tests/results/fall_current_30seed_stress.txt`: slowfall 25/30 en el perfil hipotético S8, cola hasta 23.31 s; incluso fall alcanza 13.95 s en una semilla. S8 no es una captura de vivienda. No se han aplicado FDE, cambio del gate RSSI ni regla intermedia al firmware.
- CSI: la recuperación de amplitud tras calibrar con ocupación se compara ON/OFF en sintético (400/400 frente a 0/400). La confirmación de banda y amplitud son diagnósticos, no sustituyen la presencia publicada ni validan caídas. La suite CSI completa sigue bloqueada por `release_bins/c6-onboarding/version.txt` y el workflow `.github/workflows/firmware-ci.yml` de la entrega lite. `config_recovery` pasa al aportar cJSON 1.7.19 explícitamente, ver `Indoor-UWB/modules/csi/README.md`; los targets individuales no equivalen a una suite completa verde.
- El driver incluye sentinel para PAC=0, máscara XTAL de 6 bits y escritura explícita de TX_FCTRL. La escala absoluta de RSSI dependiente de revisión del chip sigue pendiente de verificación con hardware.
- El rediseño de interfaz está en revisión separada y no forma parte de esta línea base. No hay un sistema de alarma de caídas validado ni llamadas de emergencia.

Detalles: [resumen de validación](Indoor-UWB/docs/RESUMEN_VALIDACION.md), [límites del túnel](Indoor-UWB/docs/FIDELIDAD_TUNEL.md) y [banco de pruebas](Indoor-UWB/tests/README.md).

## Consumidores y análisis

`Indoor-UWB/modules/fusion/consumer.py` conecta JSON MQTT UWB y paquetes UDP CSI
como advisory no autenticado, sin inferir identidad o suprimir alarmas. Red sólo
opt-in, offline por defecto. Bridge HA simulado en `Indoor-UWB/mqtt/`, reglas
eldercare simuladas en `Indoor-UWB/eldercare/`. Open3D opcional y GTSAM batch
son herramientas offline, no drivers ni prueba de precisión en placa. GTSAM
reprodujo z0.507→0.336 en moving_nlos1200seed1 con coste~60x, no generalización.

## Ejecutar las pruebas sin hardware

Requisitos: git, bash, g++ con C++17, Python 3 y Node.js 22. El replay completo usa NumPy, pandas, SciPy, scikit-learn y Matplotlib. Los tests Rust necesitan cargo; los escenarios de navegador necesitan Google Chrome. El banco host también necesita los headers de ArduinoJson 6.21.5. No hay submódulos ni segundo árbol de producto.

```bash
python3 -m pip install -r Indoor-UWB/tests/requirements-tests.txt
git clone --depth 1 --branch v6.21.5 https://github.com/bblanchon/ArduinoJson.git /tmp/lazarillo-arduinojson
export ARDUINOJSON_SRC=/tmp/lazarillo-arduinojson/src
cd Indoor-UWB/tests
bash host/run_tests.sh
bash host/webui/run_webui_tests.sh
bash run_all.sh
```

Desde la raíz, pruebas adicionales y compilación sin conectar placas:

```bash
MPLBACKEND=Agg python3 Indoor-UWB/tests/host/test_movement_replay.py
cargo test --manifest-path Indoor-UWB/modules/csi/fusion/range-constraint/Cargo.toml
bash Indoor-UWB/tests/build/setup_esp32_toolchain.sh
```

Los scripts pueden regenerar salidas locales. No actualizar los golden para ocultar una regresión: primero explicar la diferencia y revisar el cambio de firmware.

## Licencias y atribución

- **RuView** es de **ruvnet** y se distribuye bajo licencia **MIT**. Su `LICENSE` y `NOTICE` originales se conservan en `Indoor-UWB/modules/csi/provenance/`. La atribución al autor original se mantiene.
- **Indoor-UWB** contiene la librería **DW3000** (`Indoor-UWB/DW3000/`), que está bajo **GPLv3** (de su autor original). Eso significa que cualquier obra derivada del firmware que la use queda sujeta a GPLv3. El resto del código propio del TFG no tiene licencia explícita: trátalo como "todos los derechos reservados" del autor.
- Al estar en directorios separados, cada subproyecto conserva sus propios términos; no se mezclan licencias.

Detalle completo, incluidos Radio-Vision y los datasets públicos: [procedencia y licencias](docs/PROCEDENCIA_Y_LICENCIAS.md).

## Alcance de la importación

- Se importó la rama `main` de cada repo. Las ramas extra que existen en cada origen (p. ej. `10-anclas`, `15-implementar-imu`… en Indoor-UWB; ramas `adr-*`… en RuView) **no** se copiaron; se pueden añadir después si hacen falta.
- RuView usa **submódulos git** (`RuView/vendor/*`, `RuView/v2/crates/*`): se conservan los punteros, pero el contenido de los submódulos no está clonado aquí. El mapeo de submódulos vive en el `.gitmodules` de la **raíz** (con rutas prefijadas `RuView/`; git solo lee el `.gitmodules` de la raíz del superproyecto). Para clonarlos, desde la raíz del repo: `git submodule update --init` (o `git submodule update --init RuView/vendor/midstream` para uno concreto). El `RuView/.gitmodules` original se conserva tal cual vino del upstream, pero no es el que usa git.
- La importación inicial no implicó integración funcional. El trabajo posterior y su alcance de validación se describen arriba; no confundir el banco host con validación del sistema completo en placa.

Importación inicial: 2026-10-28. Estado de validación actualizado: 2026-10-30.
