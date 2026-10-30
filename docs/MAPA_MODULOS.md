# Mapa de modulos de Lazarillo

Cada directorio del repo: que es, de donde viene, bajo que licencia y como de
validado esta. Estado a `main` `3f7f34d5` (2026-10-31). Nada esta validado en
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
| `RuView/` | Importacion integra de RuView (WiFi sensing CSI) | github.com/ruvnet/RuView @ `3686bc77` | MIT de rUv (`LICENSE` + `NOTICE` conservados) | Referencia historica; gran parte es capa comercial u "humo medido", ver `ruview-lite/README.md`. Submodulos declarados pero NO clonados (`.gitmodules` raiz) |
| `ruview-lite/` | Extraccion verificada de RuView: nodo CSI ESP32-S3/C6, crate de fusion ADR-144, blueprints HA, banco de medicion | De RuView (MIT, ver `NOTICE`) + trabajo nuevo de Lazarillo | MIT del codigo extraido; el trabajo nuevo sigue la regla del TFG | Crate 9/9 [medido]; suite host del nodo CSI parcial: falta snapshot de release propio, no fabricado a proposito [leido: `ruview-lite/README.md`] |
| `docs/` | Plan del TFM, referencias externas, y esta documentacion unificada | Desarrollo de Lazarillo | Sin licencia explicita | Borrador de plan; las decisiones son de Nico |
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
