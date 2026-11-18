# Procedencia y licencias

Quien hizo cada pieza del repo y bajo que terminos se puede usar. Estado al HEAD
de este repo (`40ecc354`, ver `git rev-parse HEAD`; el CI lo imprime en el
summary). El manifiesto de componentes con origen y commit importado es
`components.json` [leido]. La procedencia completa (3 repos + 1 vendor, el repo
privado inaccesible y el antecesor publico) esta en `UPSTREAM.md`. Regla del
proyecto: nunca inventar cifras ni fuentes; cada afirmacion lleva su
referencia. Nada de esto es validacion en hardware.

## Resumen

| Pieza | Autor | Licencia | Donde consta |
|---|---|---|---|
| `Indoor-UWB/` (TFG privado, hoy 404) | Nico | Sin licencia explicita; `DW3000/` GPLv3 | `Indoor-UWB/README.md`, README raiz, `UPSTREAM.md` |
| Seleccion de RuView en `Indoor-UWB/modules/csi/` (el arbol `RuView/` se retiro en `e029756c`) | rUv (ruvnet) | MIT | `Indoor-UWB/modules/csi/provenance/RuView-LICENSE`, `RuView-NOTICE` |
| `Indoor-UWB/modules/esphome-uwb/` (vendorizado en `310cb6e3`) | realzoulou | Apache-2.0 | `Indoor-UWB/modules/esphome-uwb/LICENSE`, `NOTICE` |
| `Indoor-UWB/modules/csi/` (extraccion de RuView, integrada en el PR #151) | rUv + Lazarillo | MIT en lo extraido | `Indoor-UWB/modules/csi/LICENSE`, `Indoor-UWB/modules/csi/NOTICE` |
| `Indoor-UWB/DW3000/` | Fhilb/DW3000_Arduino | GPLv3 | `Indoor-UWB/DW3000/license.md`, `PROVENANCE.md`, `DRIVER_AUDIT.md` |
| Resto de `Indoor-UWB/` (TFG) | Nico | Sin licencia explicita (todos los derechos reservados) | README raiz |
| Desarrollo nuevo de Lazarillo (tests, scan-room, docs) | Nico / asistente | Sin licencia explicita; pendiente fijar la del TFM | `docs/TFM-PLAN.md` |
| three.js vendored en scan-room | Three.js authors | MIT | `Indoor-UWB/tools/scan-room/vendor/LICENSE.three` |
| Radio-Vision | mariobro-3 | SIN licencia publicada: no se copia codigo | `docs/referencias/radio-vision.md` |

## RuView (MIT)

- RuView es de **ruvnet** y se distribuye bajo **MIT**. Sus `LICENSE` y
  `NOTICE` originales se conservan en `Indoor-UWB/modules/csi/provenance/` y
  la atribucion al autor original se mantiene [leido: README raiz y
  `UPSTREAM.md`].
- La importacion fijo el commit `3686bc77` de `main` (`d813f608` en este repo)
  [leido: `UPSTREAM.md`].
- El arbol completo `RuView/`, sus 10 gitlinks y el `.gitmodules` se
  retiraron en `e029756c`. **No hay submódulos en este repo.** Los punteros y
  rutas se conservan como inventario historico en
  `Indoor-UWB/modules/csi/provenance/REMOVED-GITLINKS.txt` y
  `REMOVED-UPSTREAM-PATHS.txt`; cada submodulo tenia su licencia en su repo
  de origen [leido: esos inventarios].
- `Indoor-UWB/modules/csi/` (antes `ruview-lite/`, movida en el PR #151
  conservando el historial) es una extraccion, no un fork: su `NOTICE`
  lista los archivos copiados del commit
  `3686bc770f77eb6161d5379861dcd09d7d9a1e4b`, "(c) 2024 rUv", y marca los
  cambios de Lazarillo como "Lazarillo fix" conservando el copyright
  original [leido: `Indoor-UWB/modules/csi/NOTICE`].
- Retirar el arbol paralelo no elimina atribucion: la seleccion integrada
  conserva `LICENSE` y `NOTICE`, y la historia de importacion sigue en este
  repo [leido: `UPSTREAM.md`].

## Repo privado inaccesible y antecesor publico

`github.com/nicogarrr/Indoor-UWB-Tracking-Platform-Firmware-Tools-` (`main` @
`69aa3ffb`, importado en `c0df9e3f`) hoy devuelve 404 / es privado. No se puede
contrastar el codigo con el upstream: la unica fuente verificable es el arbol
y la historia de este repo (`UPSTREAM.md`). El repo publico
`nicogarrr/TFG_UWB_Localization` es el **antecesor**, no el arbol importado:
3 commits, 4 anclas 10/20/30/40, area 3,45 × 5,1 m y `DW3000_Extension.cpp/h`.
Ver `UPSTREAM.md`. Ninguno de estos datos es evidencia de funcionamiento en
placa.

## esphome-uwb (Apache-2.0, vendorizado)

`Indoor-UWB/modules/esphome-uwb/` se vendorizo en `310cb6e3` desde
`realzoulou/esphome-uwb-dw3000` @ `221aeb72`; conserva `LICENSE` y `NOTICE`.
Es una ruta opcional, no un segundo runtime primario [leido: `UPSTREAM.md`].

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

El árbol paralelo `RuView/` y sus 10 gitlinks se retiraron (`e029756c`)
después de extraer y probar firmware / DSP / config / solver / vitals / ADRs /
HA seleccionados. No hay `.gitmodules`. No se eliminaron repos remotos ni
historia. La fuente importada `3686bc77` es recuperable por git;
`LICENSE` / `NOTICE` y el inventario están en
`Indoor-UWB/modules/csi/provenance`. Las referencias históricas a `RuView/`
en esos inventarios son procedencia, no rutas vigentes. Ver `UPSTREAM.md`.
