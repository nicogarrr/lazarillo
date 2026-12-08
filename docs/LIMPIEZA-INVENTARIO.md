# Limpieza del repo: inventario y clasificación (2026-12-08)

Encargo de Nico: "Limpia el repo al completo y deja todo lo final", con
inventario completo, clasificación conservar/mover/borrar/licencias,
estructura final, README honesto, lista de borrados aparte, tests en verde y
conteo de ficheros restantes. Aviso previo si aparece un secreto.

Hecho en la rama `limpieza/repo-final`, sin tocar `main`. Todo el borrado pasa
por esta PR para que Nico lo revise antes de mezclar.

## Conteo

- Antes: 854 ficheros en `HEAD` (40ecc354).
- Borrados: 16 (lista abajo). Movidos: 0.
- Después: **838 ficheros**.

## Qué se borra y por qué (lista de borrados)

| Fichero | Motivo |
| --- | --- |
| `Indoor-UWB/uwb_data/uwb_ranging_20251120_113634.csv` | Captura vacía (96 B, solo cabecera CSV, 0 filas), sin referencias |
| `.../uwb_ranging_20251120_120257.csv` | igual |
| `.../uwb_ranging_20251120_125216.csv` | igual |
| `.../uwb_ranging_20251120_130758.csv` | igual |
| `.../uwb_ranging_20251120_134419.csv` | igual |
| `.../uwb_ranging_20251125_104802.csv` | igual |
| `.../uwb_ranging_20251125_120726.csv` | igual |
| `.../uwb_ranging_20251125_121458.csv` | igual |
| `.../uwb_ranging_20251125_122654.csv` | igual |
| `.../uwb_ranging_20251125_124316.csv` | igual |
| `.../uwb_ranging_20251125_125208.csv` | igual |
| `.../uwb_ranging_20251125_133630.csv` | igual |
| `.../uwb_ranging_20251125_134019.csv` | igual |
| `.../uwb_ranging_20251125_135213.csv` | igual |
| `.../uwb_ranging_20251125_142558.csv` | igual |
| `Indoor-UWB/scripts/results.txt` | Salida suelta de `analyze_performance.py`; nada la referencia |

Criterio: solo se borra lo que es (a) basura verificable (capturas de 0 filas
idénticas entre sí) o (b) salida generada sin ninguna referencia en código,
tests ni documentación. Las 12 capturas `uwb_ranging_*` reales se CONSERVAN:
son la evidencia de medida citada por `tests/NOTAS.md` (pesos del solver) y
`tests/sim/dw3000_sim.py` (dispersión RSSI) [leído].

## Clasificación por directorio (854 → 838)

| Ruta | Ficheros | Clase | Motivo |
| --- | --- | --- | --- |
| `contracts/` | 17 | conservar | Esquemas + ejemplos + tests de contrato (los usa `test_lazarillo.sh full`) |
| `docs/` | 10 | conservar | Documentación viva (arquitectura, TFM, seguridad, procedencia) |
| `scripts/` | 1 | conservar | Entrada única de pruebas |
| `.github/` | 1 | conservar | CI |
| `components.json`, `.gitignore`, `README.md` | 3 | conservar | Manifiesto one-tree (referenciado por tests y README) |
| `Indoor-UWB/alerts/` | 6 | conservar | MotorAlertas + textos + cola (contrato vigente) |
| `Indoor-UWB/capture/` | 12 | conservar | Campañas de captura + tests |
| `Indoor-UWB/docs/` | 9 | conservar | Resultados y validación |
| `Indoor-UWB/DW3000/` | 17 | conservar / licencia | Driver + ejemplos; `license.md` GPLv3 (ver PROCEDENCIA_Y_LICENCIAS) |
| `Indoor-UWB/eldercare/` | 2 | conservar | Reglas de bienestar |
| `Indoor-UWB/firmware/` | 3 | conservar | Firmware tag/anchor |
| `Indoor-UWB/installer/` | 3 | conservar | Instalador + tests |
| `Indoor-UWB/LazarilloKalman/` | 9 | conservar / licencia | Filtro; `license.md` propia |
| `Indoor-UWB/modules/` | 320 | conservar / licencias | Núcleo: anchor-matrix, cir-quality, csi (MIT RuView + NOTICE + provenance), esphome-uwb (LICENSE + NOTICE), fusion, fusion_gtsam (LICENSE.gtsam), imu |
| `Indoor-UWB/mqtt/` | 10 | conservar | Puente + tópicos + sim broker |
| `Indoor-UWB/product/` | 7 | conservar | Entrada integrada offline |
| `Indoor-UWB/product-ui/` | 19 | conservar | UI + HA blueprint + tests |
| `Indoor-UWB/replay/` | 2 | conservar | Replay de CSV históricos |
| `Indoor-UWB/scripts/` | 3 → 2 | conservar menos `results.txt` | Utilidades de análisis |
| `Indoor-UWB/security/` | 15 | conservar | auth, ACL MQTT, checksums, SBOM, **secretos.py: NO leído ni tocado; marcado para revisar con Nico** |
| `Indoor-UWB/service/` | 7 | conservar | Servicio + tests |
| `Indoor-UWB/tests/` | 292 | conservar | Banco completo; `tests/results/*.txt/json` son fixtures referenciados por los tests [leído] |
| `Indoor-UWB/tools/` | 29 | conservar / licencias | scan-room (open3d LICENSE.open3d, vendor three.js LICENSE.three), etc. |
| `Indoor-UWB/uwb_data/` | 52 → 37 | conservar menos 15 vacías | `uwb_positions_*` tienen golden sha256 (replay); `uwb_ranging_*` reales = evidencia de calibración |
| Raíz `Indoor-UWB/` | 5 | conservar | README, pyproject, requirements, analyze_performance.py |

## Licencias presentes (conservadas, sin tocar)

`Indoor-UWB/DW3000/license.md` (GPLv3), `Indoor-UWB/LazarilloKalman/license.md`,
`Indoor-UWB/modules/fusion_gtsam/LICENSE.gtsam`,
`Indoor-UWB/tools/scan-room/open3d/LICENSE.open3d`,
`Indoor-UWB/tools/scan-room/vendor/LICENSE.three`,
`Indoor-UWB/modules/csi/LICENSE` + `NOTICE` + `provenance/RuView-LICENSE` (MIT RuView),
`Indoor-UWB/modules/esphome-uwb/LICENSE` + `NOTICE`.
Referencia: `docs/PROCEDENCIA_Y_LICENCIAS.md` y `components.json`.

## Secretos

- Escaneo de patrones (tokens GitHub, claves privadas, claves API comunes)
  sobre todo el tree: **0 hallazgos** [medido con git grep].
- `Indoor-UWB/security/secretos.py` (+ su test): **no leído a propósito**.
  Marcado para revisar con Nico; no se mueve ni se borra.
- Último commit de main ya sacó un teléfono real de los tests [leído del log].

## Propuestas NO ejecutadas (decisión de Nico)

1. Mover las 12 capturas `uwb_ranging_*` reales y los `uwb_positions_*` a
   `Indoor-UWB/uwb_data/` ya está bien; una subcarpeta `evidencia/` sería
   cosmética y no aporta. No hecho.
2. `Indoor-UWB/tests/INFORME.md` y `NOTAS.md` documentan decisiones del TFM:
   conservar aunque sean notas de trabajo.
3. `Indoor-UWB/modules/csi/provenance/REMOVED-UPSTREAM-PATHS.txt` (201 KB) es
   higiene de procedencia: se conserva.

## Verificación

- `git grep` de cada fichero borrado: 0 referencias en código, tests ni docs
  [medido].
- Suites ejecutadas tras el borrado: ver el cuerpo de la PR.
