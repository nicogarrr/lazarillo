# Mapa de modulos de Lazarillo

Cada directorio del repo: que es, de donde viene, bajo que licencia y como de
validado esta. Estado a `main` `d3141289` (2026-10-31). El manifiesto
oficial de componentes es `components.json` y los limites de integracion
estan en `docs/one-repo.md` [leido]. Nada esta validado en
placas reales; el detalle de licencias esta en `docs/PROCEDENCIA_Y_LICENCIAS.md`.

| Ruta | Que es | Procedencia | Licencia | Estado de validacion |
|---|---|---|---|---|
| `Indoor-UWB/firmware/tag/uwb_tag/` | Firmware del tag UWB (Arduino `.ino`): DS-TWR, WLSQ + Kalman, MQTT, web UI en el propio tag (HTTP :80, WS `/ws`) | TFG de Nico (repo propio) | Sin licencia explicita: todos los derechos reservados; licencia TFM pendiente | Banco host ejecuta su codigo extraido verbatim [leido: `Indoor-UWB/tests/README.md`]; compila para WROVER; radio/SPI/tiempos sin verificar en placa |
| `Indoor-UWB/firmware/anchors/anchor/` | Firmware unico de ancla; el ID se fija en `ID_PONG` (1-6) antes de flashear | TFG de Nico | Igual que el tag | Tests host dedicados (`tests/host/test_anchor.cpp`) [leido]; mismo limite de placa |
| `Indoor-UWB/DW3000/` | Driver Arduino del transceptor DW3000 | Fhilb/DW3000_Arduino (tercero) | GPLv3 (`license.md`); ver `PROVENANCE.md` y `DRIVER_AUDIT.md` | Auditado y corregido (sentinel PAC=0, mascara XTAL 6 bits, TX_FCTRL explicito) [leido: README raiz]; escala absoluta de RSSI pendiente con hardware |
| `Indoor-UWB/mqtt/`, `replay/`, `scripts/`, `analyze_performance.py` | Pipeline de captura (MQTT a CSV), reproductor con filtros en vivo y analisis de precision | TFG de Nico | Sin licencia explicita | Tests host + regresion golden sobre CSV reales [leido: tests/README.md] |
| `Indoor-UWB/tests/` | Banco completo sin hardware: host, emulador DW3000, simulacion Python, replay golden, webui, csi_sim | Desarrollo de Lazarillo | Sin licencia explicita | Se ejecuta en CI en cada push/PR [leido: `.github/workflows/host-tests.yml`] |
| `Indoor-UWB/tools/scan-room/` | Laboratorio de escaneo de sala: visor PLY local, paredes/anclas manuales, zonas sinteticas de los 3 usos | Desarrollo de Lazarillo; three.js 0.180.0 vendored | Propio + MIT de three.js (`vendor/LICENSE.three`) | SIMULADO: sin calibracion RF; importacion validada con un PLY real licenciado (no iPhone) [leido: `evidence/SOURCE.md`] |
| `Indoor-UWB/docs/` | Resultados, limites del tunel, arquitectura de fusion, protocolos de captura | Desarrollo de Lazarillo | Sin licencia explicita | Documento vivo; estado fechado en cada cabecera |
| `RuView/` | Importacion integra de RuView (WiFi sensing CSI) | github.com/ruvnet/RuView @ `3686bc77` | MIT de rUv (`LICENSE` + `NOTICE` conservados) | Referencia TEMPORAL de migracion, pendiente de auditoria de extraccion antes de retirarse [leido: `docs/one-repo.md`]. Submodulos declarados pero NO clonados (`.gitmodules` raiz) |
| `Indoor-UWB/modules/csi/` | Seleccion verificada de RuView ya integrada: nodo CSI ESP32-S3/C6, crate de fusion ADR-144 + adaptador `lazarillo`, blueprints HA, banco de medicion | De RuView (MIT, ver `NOTICE`) + trabajo nuevo de Lazarillo (PR #151) | MIT del codigo extraido; el trabajo nuevo sigue la regla del TFG | Tests Rust del crate y del adaptador verdes [medido]; suite host del nodo CSI parcial: falta snapshot de release propio, no fabricado a proposito [leido: `Indoor-UWB/modules/csi/README.md`] |
| `components.json` | Manifiesto de componentes: rutas, origen, commit importado, licencia | Desarrollo de Lazarillo (PR #151) | Sin licencia explicita | Declara `hardware_validation: false` e IMU solo diseno [leido] |
| `scripts/test_lazarillo.sh` | Entrada comun de pruebas: `quick` (zonas/geometria/registro + Rust) y `full` (+ banco UWB, webui, nucleo CSI con cJSON fijado) | Desarrollo de Lazarillo (PR #151) | Sin licencia explicita | La entrega CSI queda como check incompleto conocido, no escondido [leido: `docs/one-repo.md`] |
| `docs/` | Plan del TFM, `one-repo.md` (limites de integracion), referencias externas y esta documentacion unificada | Desarrollo de Lazarillo | Sin licencia explicita | Borrador de plan; las decisiones son de Nico |
| `.github/workflows/host-tests.yml` | CI: host, webui, run_all, replay, Rust | Desarrollo de Lazarillo | Sin licencia explicita | Verde en local hasta el head integrado; ver README raiz para el estado fechado |
| `.gitmodules` | Punteros a los submodulos de RuView (rutas prefijadas `RuView/`) | Importacion | - | Solo punteros; `git submodule update --init` si hacen falta |

## Notas

- "Sin licencia explicita" significa que el autor (Nico) conserva todos los
  derechos por defecto. Fijar una licencia para el TFM antes de publicar es
  una decision suya pendiente [leido: `docs/TFM-PLAN.md`].
- La libreria DW3000 es GPLv3: cualquier firmware derivado que la enlace
  queda sujeto a GPLv3. Los directorios separados no mezclan licencias
  [leido: README raiz].
- Radio-Vision (mariobro-3) NO esta en el repo: no tiene licencia publicada,
  asi que solo se reimplementan sus ideas con codigo propio citandolo
  [leido: `docs/referencias/radio-vision.md`, `docs/TFM-PLAN.md`].

## Actualización final de layout

El árbol paralelo RuView y los10gitlinks se retiraron después de extraer y
probar firmwareCSI/DSP/config/solver/vitals/ADRs/HAseleccionados. No hay.gitmodules.
No se eliminaron repos remotos ni historia. Fuenteimport3686bc77 recuperable
por git; LICENSE/NOTICE e inventario en Indoor-UWB/modules/csi/provenance.
Referencias históricas RuView anteriores son procedencia, no rutasvigentes.
