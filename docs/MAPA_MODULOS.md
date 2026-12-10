# Mapa de módulos de Lazarillo

Cada directorio del repo: qué es, de dónde viene, bajo qué licencia y cómo de
validado está. Estado a `main` `22852e00` (2026-12-09). El manifiesto
oficial de componentes es `components.json` y los límites de integración
están en `docs/one-repo.md` [leído]. Nada está validado en placas reales; el
detalle de licencias está en `docs/PROCEDENCIA_Y_LICENCIAS.md`.

Conteos del HEAD: 1.125 ficheros rastreados con `git ls-files` (1.191 en
disco excluyendo `.git`), 274 `@Test` Java (228 app del mayor + 46 Familia
Android), 6 XCTest iOS sin ejecutar, 635 funciones test Python, 131
`#[test]` Rust (22 solver + 109 vitals), 16 migraciones Supabase (001-016) y
12 ficheros de test SQL [medido 2026-12-09]. El árbol completo de RuView se
retiró: no hay `RuView/`, `.gitmodules` ni submódulos; su procedencia queda
en `Indoor-UWB/modules/csi/provenance`.

| Ruta | Qué es | Procedencia | Licencia | Estado de validación |
|---|---|---|---|---|
| `Indoor-UWB/firmware/tag/uwb_tag/` | Firmware del tag UWB (Arduino `.ino`): DS-TWR, WLSQ + Kalman, MQTT, web UI en el propio tag (HTTP :80, WS `/ws`) | TFG de Nico (repo propio) | Sin licencia explícita: todos los derechos reservados; licencia TFM pendiente | Banco host ejecuta su código extraído verbatim [leído: `Indoor-UWB/tests/README.md`]; compila para WROVER; radio/SPI/tiempos sin verificar en placa |
| `Indoor-UWB/firmware/anchors/anchor/` | Firmware único de ancla; el ID se fija en `ID_PONG` (1-6) antes de flashear | TFG de Nico | Igual que el tag | Tests host dedicados (`tests/host/test_anchor.cpp`) [leído]; mismo límite de placa |
| `Indoor-UWB/DW3000/` | Driver Arduino del transceptor DW3000 | Fhilb/DW3000_Arduino (tercero) | GPLv3 (`license.md`); ver `PROVENANCE.md` y `DRIVER_AUDIT.md` | Auditado y corregido (sentinel PAC=0, máscara XTAL 6 bits, TX_FCTRL explícito) [leído: README raíz]; escala absoluta de RSSI pendiente con hardware |
| `Indoor-UWB/mqtt/`, `replay/`, `scripts/`, `analyze_performance.py` | Pipeline de captura (MQTT a CSV), reproductor con filtros en vivo y análisis de precisión | TFG de Nico | Sin licencia explícita | Tests host + regresión golden sobre CSV reales [leído: tests/README.md] |
| `Indoor-UWB/tests/` (292 ficheros) | Banco completo sin hardware: host, emulador DW3000, simulación Python, replay golden, webui, csi_sim y análisis de z | Desarrollo de Lazarillo | Sin licencia explícita | Se ejecuta en local con `scripts/test_lazarillo.sh`; la CI de GitHub está caída desde el 8-dic-2026. Los `results/*.txt` son en su mayoría snapshots históricos, no fixtures de entrada |
| `Indoor-UWB/tools/scan-room/` | Laboratorio de escaneo de sala: visor PLY local, paredes/anclas manuales, zonas sintéticas de los 3 usos | Desarrollo de Lazarillo; three.js 0.180.0 vendored | Propio + MIT de three.js (`vendor/LICENSE.three`); Open3D MIT (`open3d/LICENSE.open3d`) | SIMULADO: sin calibración RF; importación validada con un PLY real licenciado (no iPhone) [leído: `evidence/SOURCE.md`] |
| `Indoor-UWB/docs/` (11 ficheros) | Resultados, límites del túnel, arquitectura de fusión, protocolos de captura | Desarrollo de Lazarillo | Sin licencia explícita | Documento vivo; estado fechado en cada cabecera |
| `Indoor-UWB/modules/csi/` (222 ficheros) | Selección CSI integrada: nodo ESP32-S3/C6, crate de fusión ADR-144 + adaptador `lazarillo`, blueprints HA, banco de medición y procedencia | De RuView (MIT) + trabajo nuevo de Lazarillo (PR #151) | MIT del código extraído; `vendor/vitals` MIT OR Apache-2.0; ver `LICENSE`, `NOTICE`, `THIRD_PARTY.md` y `provenance/` | 131 tests Rust del repo (22 solver + 109 vitals) [medido]; suite host del nodo CSI parcial: falta snapshot de release propio, no fabricado a propósito [leído: `Indoor-UWB/modules/csi/README.md`] |
| `Indoor-UWB/modules/csi/provenance/` | Registro de la extracción: licencia/aviso original de RuView, rutas upstream retiradas y gitlinks opcionales | RuView @ `3686bc77` | MIT conservado | Inventario histórico; el árbol completo no está en este repo [leído] |
| `Indoor-UWB/modules/fusion/` | Consumidor host: JSON UWB del firmware, UDP edge-vitals, rechazo de estados viejos/reordenados y salida advisory | Desarrollo de Lazarillo | Sin licencia explícita | Tests host; el servicio local lo reutiliza en loopback; sin hardware ni transporte real [leído: `README.md`] |
| `Indoor-UWB/modules/anchor-matrix/`, `Indoor-UWB/modules/cir-quality/` | Matriz de anclas y calidad CIR; módulos autónomos del banco quick | Desarrollo de Lazarillo | Sin licencia explícita | Tests host; vectores/rangos simulados; sin acceso CIR ni radio en vivo |
| `Indoor-UWB/modules/imu/` | Contrato IMU y fusión simulada, desactivados por defecto | Desarrollo de Lazarillo | Sin licencia explícita | Contrato + simulación; sin sensor ni driver [leído] |
| `Indoor-UWB/modules/fusion_gtsam/` | Análisis batch offline con GTSAM | Desarrollo de Lazarillo; GTSAM BSD-3-Clause | BSD-3-Clause (`LICENSE.gtsam`) | Offline, un escenario; no filtro en vivo ni ganancia en hardware |
| `Indoor-UWB/modules/esphome-uwb/` | Copia vendored del módulo ESPHome UWB, ruta alternativa no primaria | realzoulou/esphome-uwb-dw3000 @ `221aeb7` | Apache-2.0 (`LICENSE`, `NOTICE`) | Host tests; integración/hardware no probados |
| `Indoor-UWB/alerts/` | Motor de política de alertas, textos y cola simulada | Desarrollo de Lazarillo | Sin licencia explícita | Suite propia en verde local; sin canal real, sin hardware ni validación clínica |
| `Indoor-UWB/capture/` | Campañas de captura y validación de metadatos/verdad | Desarrollo de Lazarillo | Sin licencia explícita | Protocolo y verificador; no sustituye una captura real |
| `Indoor-UWB/eldercare/` | Reglas de bienestar y rutina diaria | Desarrollo de Lazarillo | Sin licencia explícita | 29 tests locales [reportado 2026-12-09]; umbrales SUPUESTO y sin validación clínica |
| `Indoor-UWB/installer/` | Contrato de instalación y validación de configuración | Desarrollo de Lazarillo | Sin licencia explícita | 23 tests locales [reportado 2026-12-09]; sin instalación física |
| `Indoor-UWB/product/` | Entrada integrada offline y panel HTTP loopback | Desarrollo de Lazarillo | Sin licencia explícita | 16/17 en local; el test de permisos 0600 no es fiable en Windows [reportado 2026-12-09]. No es servicio instalado ni publica alertas reales |
| `Indoor-UWB/product-ui/` | UI y blueprint HA del producto | Desarrollo de Lazarillo | Sin licencia explícita | Tests locales; navegador contra datos simulados |
| `Indoor-UWB/security/` | Auth, ACL MQTT, checksums, SBOM y escáner de secretos | Desarrollo de Lazarillo | Sin licencia explícita | Escáner 0 hallazgos [reportado 2026-12-09]; `secretos.py` marcado para revisar con Nico |
| `Indoor-UWB/service/` | Servicio vivo local: adaptadores MQTT/UDP, transporte único, ticks y paridad replay/vivo | Desarrollo de Lazarillo | Sin licencia explícita | 27 tests locales [reportado 2026-12-09]; solo loopback, QoS0 sin auth/TLS/ACL; sin hardware |
| `Indoor-UWB/LazarilloKalman/` | Filtro Kalman portable | Desarrollo de Lazarillo; base MIT de Romain JL. FETICK | MIT (`license.md`) | C++11/17 y ruido simulado; no estimador por defecto ni validado con IMU/radio reales |
| `Indoor-UWB/uwb_data/` (36 CSV) | Capturas históricas de posiciones y rangos UWB | TFG de Nico | Sin licencia explícita | Evidencia de replay/calibración; no es una medida nueva ni prueba de la geometría actual |
| `contracts/` (17 ficheros) | Esquemas, ejemplos y tests de contrato | Desarrollo de Lazarillo | Sin licencia explícita | Usado por `test_lazarillo.sh full` |
| `scripts/` (3 ficheros) | Entrada única de pruebas, utilidades de test Android y toolchain | Desarrollo de Lazarillo | Sin licencia explícita | `test_lazarillo.sh quick|full|esp32`; no es hardware |
| `supabase/` (29 ficheros) | 16 migraciones 001-016, 12 tests SQL, RLS multi-familia, Storage de fotos y Edge Function `emtusa-bus` | Copia MIT de repositorio de origen (ver NOTICE) + mejoras Lazarillo | MIT en apps/backend heredado; revisar `LICENSE.apps` | Ensayo local 001-016 verde [reportado 2026-12-09]; sin despliegue real ni credenciales EMTUSA verificadas |
| `apps/lazarilloos/` | App Android del mayor: kiosk/DO, SOS con cancelación, caídas candidato, teleasistencia, geofence, BUS, fotos, perfiles, escudo y alertas | Copia MIT de repositorio de origen (ver NOTICE) + mejoras | MIT (`LICENSE.apps`) | 228 `@Test` [medido]; sin dispositivo real; avisos simulados sin push |
| `apps/familia-android/` | App Android de la familia: estado, avisos, contactos, recordatorios, BUS, fotos y perfiles | Copia MIT + mejoras | MIT (`LICENSE.apps`) | 46 `@Test` [medido]; sin dispositivo real |
| `apps/familia-ios/` | App iPhone de la familia, misma nube por diseño | Copia MIT + mejoras | MIT (`LICENSE.apps`) | 6 XCTest escritos; no compilada ni ejecutada aquí (sin toolchain Swift) [leído] |
| `.github/workflows/` (4 ficheros) | `ci.yml`, `android-tests.yml`, `ios-build.yml`, `supabase-tests.yml` | Desarrollo de Lazarillo | Sin licencia explícita | No operativos: `startup_failure` desde el 8-dic-2026, 0 jobs/checks; último éxito 31-oct-2026 [medido]. No existe `host-tests.yml` |
| `docs/` (15 ficheros) | Plan del TFM, límites de integración, arquitectura, seguridad, procedencia y documentación del producto | Desarrollo de Lazarillo | Sin licencia explícita | Borrador vivo; las decisiones son de Nico |
| `components.json`, `LICENSE`, `NOTICE`, `LICENSE.apps` | Manifiesto de componentes y mapa de licencias/atribuciones | Desarrollo de Lazarillo | Mapa, no concesión global; ver cada ruta | Declara `hardware_validation: false` e IMU solo diseño [leído] |

## Notas

- "Sin licencia explícita" significa que el autor (Nico) conserva todos los
  derechos por defecto. Fijar una licencia para el TFM antes de publicar es
  una decisión suya pendiente [leído: `docs/TFM-PLAN.md`].
- La librería DW3000 es GPLv3: el firmware principal que la enlaza queda
  sujeto a GPLv3 en su conjunto. Si se distribuyen binarios, hay que cumplir
  la sección 6 (fuente correspondiente u oferta válida); el aviso actual
  apunta a `github.com/nicogarrr/lazarillo`, que es privado [leído:
  `Indoor-UWB/firmware/NOTICE-GPLv3.md`; verificado con `gh repo view`].
- Radio-Vision (mariobro-3) NO está en el repo: no tiene licencia publicada,
  así que solo se reimplementan sus ideas con código propio citándolo
  [leído: `docs/referencias/radio-vision.md`, `docs/TFM-PLAN.md`].
- RuView se retiró después de extraer y probar firmware CSI/DSP/config/
  solver/vitals/ADRs/HA. No hay `.gitmodules` ni submódulos; los 10 gitlinks
  opcionales y las rutas upstream retiradas quedan registrados en
  `Indoor-UWB/modules/csi/provenance`. Las referencias históricas a `RuView/`
  son procedencia, no rutas vigentes.
