# Procedencia y licencias

Quién hizo cada pieza del repo y bajo qué términos se puede usar. Estado a
`main` `22852e00` (2026-12-09). El manifiesto de componentes con origen y
commit importado es `components.json` [leído]. Regla del proyecto: nunca
inventar cifras ni fuentes; cada afirmación lleva su referencia.

## Resumen

| Pieza | Autor | Licencia | Dónde consta |
|---|---|---|---|
| `Indoor-UWB/modules/csi/` (extracción de RuView, integrada en el PR #151) | rUv + Lazarillo | MIT en lo extraído; `vendor/vitals` MIT OR Apache-2.0 | `Indoor-UWB/modules/csi/LICENSE`, `NOTICE`, `THIRD_PARTY.md` |
| `Indoor-UWB/modules/csi/provenance/` | rUv + Lazarillo | MIT conservado | `RuView-LICENSE`, `RuView-NOTICE`, `REMOVED-UPSTREAM-PATHS.txt`, `REMOVED-GITLINKS.txt` |
| `Indoor-UWB/DW3000/` | Fhilb/DW3000_Arduino | GPLv3 | `Indoor-UWB/DW3000/license.md`, `PROVENANCE.md`, `DRIVER_AUDIT.md` |
| Firmware principal que enlaza DW3000 (`Indoor-UWB/firmware/`) | Nico | GPLv3 en el programa combinado | `Indoor-UWB/firmware/NOTICE-GPLv3.md` |
| Resto de `Indoor-UWB/` (TFG) | Nico | Sin licencia explícita (todos los derechos reservados) | `LICENSE`, README raíz |
| Desarrollo nuevo de Lazarillo (tests, scan-room, docs, service, product) | Nico / asistente | Sin licencia explícita; pendiente fijar la del TFM | `docs/TFM-PLAN.md` |
| Apps Android/iOS (`apps/`) | Contribuidores originales de las apps + mejoras | MIT | `LICENSE.apps` |
| three.js vendored en scan-room | Three.js authors | MIT | `Indoor-UWB/tools/scan-room/vendor/LICENSE.three` |
| Open3D vendored en scan-room | Open3D authors | MIT | `Indoor-UWB/tools/scan-room/open3d/LICENSE.open3d` |
| `Indoor-UWB/LazarilloKalman/` | Romain JL. FETICK + Lazarillo | MIT | `Indoor-UWB/LazarilloKalman/license.md` |
| `Indoor-UWB/modules/fusion_gtsam/` | Georgia Tech Research Corporation + Lazarillo | BSD-3-Clause | `Indoor-UWB/modules/fusion_gtsam/LICENSE.gtsam` |
| `Indoor-UWB/modules/esphome-uwb/` | realzoulou + Decawave + Lazarillo | Apache-2.0 | `Indoor-UWB/modules/esphome-uwb/LICENSE`, `NOTICE` |
| Radio-Vision | mariobro-3 | SIN licencia publicada: no se copia código | `docs/referencias/radio-vision.md` |

## RuView (MIT, árbol retirado)

- RuView es de **ruvnet** y se distribuye bajo **MIT**. La importación fijó el
  commit `3686bc77` de `main` [leído: `components.json`].
- El árbol paralelo completo `RuView/` se retiró después de extraer y probar
  la selección CSI (firmware, DSP, configuración, solver, vitals, ADRs y
  blueprints HA). No hay `.gitmodules` ni submódulos en este repo; los 10
  gitlinks opcionales que existían en el upstream solo quedan registrados en
  `Indoor-UWB/modules/csi/provenance/REMOVED-GITLINKS.txt` [leído].
- La procedencia, la licencia y el aviso original se conservan en
  `Indoor-UWB/modules/csi/provenance/` (`RuView-LICENSE`, `RuView-NOTICE`,
  `REMOVED-UPSTREAM-PATHS.txt`). El historial de git permite recuperar el
  árbol antiguo; no se borraron repos remotos ni se reescribió la historia.
- `Indoor-UWB/modules/csi/` (antes `ruview-lite/`, movida en el PR #151
  conservando el historial) es una extracción, no un fork: su `NOTICE`
  lista los archivos copiados del commit
  `3686bc770f77eb6161d5379861dcd09d7d9a1e4b`, "(c) 2024 rUv", y marca los
  cambios de Lazarillo como "Lazarillo fix" conservando el copyright
  original [leído: `Indoor-UWB/modules/csi/NOTICE`].
- `vendor/vitals` es `wifi-densepose-vitals` 0.3.2, del mismo origen, con
  licencia dual **MIT OR Apache-2.0** según el `Cargo.toml` upstream y el
  `LICENSE` conservado [leído: `THIRD_PARTY.md`].

## Driver DW3000 y firmware GPLv3

- `Indoor-UWB/DW3000/` es la librería Fhilb/DW3000_Arduino, bajo **GPLv3**
  [leído: `Indoor-UWB/DW3000/license.md`].
- El firmware principal de `Indoor-UWB/firmware/` (tag, anclas y single_board)
  compila y enlaza ese driver en un único binario. Por tanto, **el firmware
  distribuido se rige por GPLv3 en su conjunto**, no solo el driver
  [leído: `LICENSE`, `Indoor-UWB/firmware/NOTICE-GPLv3.md`].
- Consecuencia práctica: quien distribuya un `.bin` debe entregar o poner a
  disposición el código fuente correspondiente de la misma versión, los
  scripts de build, los parches locales y las dependencias necesarias para
  recompilarlo; además debe conservar avisos e indicar qué se modificó.
- **Aviso actual y repo privado:** `Indoor-UWB/firmware/NOTICE-GPLv3.md`
  identifica como fuente `https://github.com/nicogarrr/lazarillo`, pero ese
  repositorio es privado a 2026-12-09 [medido con `gh repo view`]. Una URL
  privada no cumple por sí sola la puesta a disposición de la fuente
  correspondiente que exige GPLv3 §6 si se distribuyen binarios. Para
  distribuir binarios habría que acompañar la fuente, una oferta escrita
  válida durante al menos tres años o un acceso por red equivalente, según
  el caso. Este documento es un resumen técnico, no asesoramiento legal.
- `PROVENANCE.md` documenta de dónde viene el driver y `DRIVER_AUDIT.md` las
  desviaciones y correcciones propias.
- Se evaluó como alternativa la API Qorvo de Makerfabs-ESP32-UWB-DW3000;
  estado en los informes de tests [leído: `Indoor-UWB/tests/INFORME.md`].
- La ruta `Indoor-UWB/modules/esphome-uwb/` es una copia Apache-2.0 separada:
  no forma parte del firmware principal ni se enlaza con el driver GPLv3.

## Código propio (TFG y Lazarillo)

- El TFG (`Indoor-UWB/` salvo las rutas con licencia propia: `DW3000/`,
  `modules/csi/`, `modules/esphome-uwb/`, `LazarilloKalman/`,
  `modules/fusion_gtsam/` y los vendors de scan-room) es código de Nico sin
  licencia explícita: tratar como "todos los derechos reservados" del autor
  [leído: `LICENSE`, README raíz].
- El trabajo nuevo de Lazarillo (banco de pruebas, scan-room, docs, scripts,
  servicio y producto) sigue la misma regla hasta que se fije una licencia
  para el TFM, decisión pendiente de Nico antes de publicar
  [leído: `docs/TFM-PLAN.md`].
- Las apps Android/iOS y el backend heredado de las apps originales son **MIT**
  (`LICENSE.apps`); las mejoras nuevas se distribuyen bajo esa misma
  licencia [leído: `LICENSE`, `NOTICE`].

## Radio-Vision (sin licencia)

- mariobro-3/Radio-Vision no tiene licencia publicada. Por decisión de Nico
  (29-oct-2026) NO se copia su código: sus ideas (detección invariante a
  AGC/CFO, calibración de sala vacía) se reimplementan con código propio y
  se cita el repo [leído: `docs/TFM-PLAN.md`, `docs/referencias/radio-vision.md`].

## Datasets públicos (descargados fuera del repo, NO redistribuidos)

| Dataset | Uso en el repo | Licencia / términos | Referencia |
|---|---|---|---|
| CSI-Bench (Kaggle `guozhenjennzhu/csi-bench`, NeurIPS 2025) | Transferencia de modelos de caída y respiración CSI | CC BY-NC-ND 4.0, solo investigación; requiere credencial Kaggle | `Indoor-UWB/tests/csi_csibench.py`, `tests/results/csi_real_csibench.txt` |
| ShimFall (Zenodo 3901285) | Exploración IMU sintética de caídas | CC BY-NC-ND 4.0, solo investigación; NO incluir en repo | `Indoor-UWB/tests/sim/imu_shimfall_explore.py` |
| CSI real ESP32-S3 (Zenodo 20359063) | Medición de presencia por amplitud/fase del nodo CSI | CC-BY-4.0 | `Indoor-UWB/modules/csi/README.md` |
| Dataset UWB público (Zenodo 8280736) | Referencia de comparación | CC-BY-4.0, citado no redistribuido | `Indoor-UWB/tests/INFORME.md` |
| WiFall, NTU-Fi_HAR, UT_HAR, HumanID | Evaluaciones cross-dataset en `tests/csi_sim/` | Descargados a `/tmp` en la máquina de desarrollo; verificar términos antes de cualquier redistribución | `Indoor-UWB/tests/csi_sim/*.py` |

## Dependencias descargadas en build/test (no distribuidas en el repo)

- ArduinoJson v6.21.5 (banco host) [leído: README raíz].
- cJSON v1.7.19 (host tests del nodo CSI) [leído: `Indoor-UWB/modules/csi/README.md`].
- Toolchain Arduino ESP32 core 2.0.17 (compilación WROVER) [leído: README raíz].
- Imagen docker `espressif/idf:v5.4` (build del nodo CSI)
  [leído: `Indoor-UWB/modules/csi/firmware/esp32-csi-node/RUNBOOK.md`].

## Reglas del proyecto

- No copiar ni fabricar metadatos de release (snapshots, checksums,
  workflows) para poner verde un test [leído: `Indoor-UWB/modules/csi/README.md`].
- No regenerar goldens para ocultar una regresión: primero explicar la
  diferencia [leído: README raíz].
- Cada cifra en docs lleva etiqueta de evidencia (medido / simulado /
  leído / supuesto) y su fuente.
- Antes de distribuir binarios o publicar el repositorio, revisar las
  obligaciones GPLv3 del firmware y decidir formalmente la licencia del
  código original del TFG [leído: `LICENSE`, `NOTICE-GPLv3.md`].

## Estado del árbol

El árbol paralelo `RuView/` y los 10 gitlinks opcionales se retiraron después
de extraer y probar la selección. No hay `.gitmodules` ni submódulos. No se
eliminaron repos remotos ni historia: la fuente `3686bc77` es recuperable por
git y `LICENSE`/`NOTICE` e inventario viven en
`Indoor-UWB/modules/csi/provenance`. Las referencias históricas a `RuView/`
son procedencia, no rutas vigentes.
