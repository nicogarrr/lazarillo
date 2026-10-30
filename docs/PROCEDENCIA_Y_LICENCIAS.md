# Procedencia y licencias

Quien hizo cada pieza del repo y bajo que terminos se puede usar. Estado a
`main` `d3141289` (2026-10-31). El manifiesto de componentes con origen y
commit importado es `components.json` [leido]. Regla del proyecto: nunca inventar cifras ni
fuentes; cada afirmacion lleva su referencia.

## Resumen

| Pieza | Autor | Licencia | Donde consta |
|---|---|---|---|
| `RuView/` (importacion integra) | rUv (ruvnet) | MIT | `RuView/LICENSE`, `RuView/NOTICE` |
| `Indoor-UWB/modules/csi/` (extraccion de RuView, integrada en el PR #151) | rUv + Lazarillo | MIT en lo extraido | `Indoor-UWB/modules/csi/LICENSE`, `Indoor-UWB/modules/csi/NOTICE` |
| `Indoor-UWB/DW3000/` | Fhilb/DW3000_Arduino | GPLv3 | `Indoor-UWB/DW3000/license.md`, `PROVENANCE.md`, `DRIVER_AUDIT.md` |
| Resto de `Indoor-UWB/` (TFG) | Nico | Sin licencia explicita (todos los derechos reservados) | README raiz |
| Desarrollo nuevo de Lazarillo (tests, scan-room, docs) | Nico / asistente | Sin licencia explicita; pendiente fijar la del TFM | `docs/TFM-PLAN.md` |
| three.js vendored en scan-room | Three.js authors | MIT | `Indoor-UWB/tools/scan-room/vendor/LICENSE.three` |
| Radio-Vision | mariobro-3 | SIN licencia publicada: no se copia codigo | `docs/referencias/radio-vision.md` |

## RuView (MIT)

- RuView es de **ruvnet** y se distribuye bajo **MIT**. Sus `LICENSE` y
  `NOTICE` originales se conservan dentro de `RuView/` y la atribucion al
  autor original se mantiene [leido: README raiz].
- La importacion fijo el commit `3686bc77` de `main` [leido: README raiz].
- Los submodulos de RuView (`RuView/vendor/*`, `RuView/v2/crates/*`) se
  conservan como punteros en el `.gitmodules` de la raiz, con sus URL
  upstream; cada submodulo tiene su propia licencia en su repo de origen.
  No estan clonados aqui [leido: `.gitmodules`].
- `Indoor-UWB/modules/csi/` (antes `ruview-lite/`, movida en el PR #151
  conservando el historial) es una extraccion, no un fork: su `NOTICE`
  lista los archivos copiados del commit
  `3686bc770f77eb6161d5379861dcd09d7d9a1e4b`, "(c) 2024 rUv", y marca los
  cambios de Lazarillo como "Lazarillo fix" conservando el copyright
  original [leido: `Indoor-UWB/modules/csi/NOTICE`].
- `RuView/` queda como referencia temporal hasta acabar la auditoria de
  extraccion y licencias; retirarlo despues no elimina atribucion: la
  seleccion integrada conserva `LICENSE` y `NOTICE` [leido: `docs/one-repo.md`].

## Driver DW3000 (GPLv3)

- `Indoor-UWB/DW3000/` es la libreria Fhilb/DW3000_Arduino, bajo **GPLv3**
  [leido: `Indoor-UWB/DW3000/license.md`].
- Consecuencia: cualquier obra derivada del firmware que la use queda sujeta
  a GPLv3 [leido: README raiz].
- `PROVENANCE.md` documenta de donde viene y `DRIVER_AUDIT.md` las
  desviaciones y correcciones propias.
- Se evaluo como alternativa la API Qorvo de Makerfabs-ESP32-UWB-DW3000;
  estado en los informes de tests [leido: `Indoor-UWB/tests/INFORME.md`].

## Codigo propio (TFG y Lazarillo)

- El TFG (`Indoor-UWB/` salvo `DW3000/`) es codigo de Nico sin licencia
  explicita: tratar como "todos los derechos reservados" del autor
  [leido: README raiz].
- El trabajo nuevo de Lazarillo (banco de pruebas, scan-room, docs, scripts
  de medicion de ruview-lite) sigue la misma regla hasta que se fije una
  licencia para el TFM, decision pendiente de Nico antes de publicar
  [leido: `docs/TFM-PLAN.md`].

## Radio-Vision (sin licencia)

- mariobro-3/Radio-Vision no tiene licencia publicada. Por decision de Nico
  (29-oct-2026) NO se copia su codigo: sus ideas (deteccion invariante a
  AGC/CFO, calibracion de sala vacia) se reimplementan con codigo propio y
  se cita el repo [leido: `docs/TFM-PLAN.md`, `docs/referencias/radio-vision.md`].

## Datasets publicos (descargados fuera del repo, NO redistribuidos)

| Dataset | Uso en el repo | Licencia / terminos | Referencia |
|---|---|---|---|
| CSI-Bench (Kaggle `guozhenjennzhu/csi-bench`, NeurIPS 2025) | Transferencia de modelos de caida y respiracion CSI | CC BY-NC-ND 4.0, solo investigacion; requiere credencial Kaggle | `Indoor-UWB/tests/csi_csibench.py`, `tests/results/csi_real_csibench.txt` |
| ShimFall (Zenodo 3901285) | Exploracion IMU sintetica de caidas | CC BY-NC-ND 4.0, solo investigacion; NO incluir en repo | `Indoor-UWB/tests/sim/imu_shimfall_explore.py` |
| CSI real ESP32-S3 (Zenodo 20359063) | Medicion de presencia por amplitud/fase del nodo CSI | CC-BY-4.0 | `Indoor-UWB/modules/csi/README.md` |
| Dataset UWB publico (Zenodo 8280736) | Referencia de comparacion | CC-BY-4.0, citado no redistribuido | `Indoor-UWB/tests/INFORME.md` |
| WiFall, NTU-Fi_HAR, UT_HAR, HumanID | Evaluaciones cross-dataset en `tests/csi_sim/` | Descargados a `/tmp` en la maquina de desarrollo; verificar terminos antes de cualquier redistribucion | `Indoor-UWB/tests/csi_sim/*.py` |

## Dependencias descargadas en build/test (no distribuidas en el repo)

- ArduinoJson v6.21.5 (banco host) [leido: README raiz].
- cJSON v1.7.19 (host tests del nodo CSI) [leido: `Indoor-UWB/modules/csi/README.md`].
- Toolchain Arduino ESP32 core 2.0.17 (compilacion WROVER) [leido: README raiz].
- Imagen docker `espressif/idf:v5.4` (build del nodo CSI)
  [leido: `Indoor-UWB/modules/csi/firmware/esp32-csi-node/RUNBOOK.md`].

## Reglas del proyecto

- No copiar ni fabricar metadatos de release (snapshots, checksums,
  workflows) para poner verde un test [leido: `Indoor-UWB/modules/csi/README.md`].
- No regenerar goldens para ocultar una regresion: primero explicar la
  diferencia [leido: README raiz].
- Cada cifra en docs lleva etiqueta de evidencia (medido / simulado /
  leido / supuesto) y su fuente.

## Actualización final de layout

El árbol paralelo RuView y los10gitlinks se retiraron después de extraer y
probar firmwareCSI/DSP/config/solver/vitals/ADRs/HAseleccionados. No hay.gitmodules.
No se eliminaron repos remotos ni historia. Fuenteimport3686bc77 recuperable
por git; LICENSE/NOTICE e inventario en Indoor-UWB/modules/csi/provenance.
Referencias históricas RuView anteriores son procedencia, no rutasvigentes.
