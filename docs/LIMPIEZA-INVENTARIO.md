# Limpieza del repo: inventario y clasificación (snapshot histórico)

> **Aviso:** este documento es una instantánea histórica de la rama
> `limpieza/repo-final`, basada en `40ecc354` (2026-10-31) y redactada el
> 2026-12-08. **No describe el estado actual de `main`.** A 2026-12-09 el HEAD
> es `22852e00` y `git ls-files` cuenta 1.125 ficheros rastreados (1.191 en
> disco excluyendo `.git`). Los 838 ficheros de este informe son el resultado
> de aquella limpieza, no el tamaño actual del repo.

Encargo de Nico: "Limpia el repo al completo y deja todo lo final", con
inventario completo, clasificación conservar/mover/borrar/licencias,
estructura final, README honesto, lista de borrados aparte, tests en verde y
conteo de ficheros restantes. Aviso previo si aparece un secreto.

Hecho en la rama `limpieza/repo-final`, sin tocar `main`. Todo el borrado pasa
por esta PR para que Nico lo revise antes de mezclar.

## Conteo (snapshot, no HEAD actual)

- Base del snapshot: `40ecc354` (2026-10-31), 854 ficheros rastreados.
- Borrados en la limpieza: 16 (lista abajo). Movidos: 0.
- Después de la limpieza: **838 ficheros**.
- Estado actual a `22852e00` (2026-12-09): **1.125 ficheros** con
  `git ls-files`; 1.191 en disco excluyendo `.git` [medido].
- Los conteos intermedios de 1.178 (disco) y 1.112 (rastreados) que
  aparecieron en revisiones anteriores no se reproducen en este HEAD; el
  número vigente es 1.125 rastreados. Al haber añadido `apps/`, `supabase/`
  y los carriles de fotos/BUS, el repo creció desde el snapshot.

## Qué se borra y por qué (lista de borrados del snapshot)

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

## Clasificación por directorio (854 → 838, snapshot)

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
| `Indoor-UWB/tests/` | 292 | conservar | Banco completo; ver nota de fixtures vs snapshots |
| `Indoor-UWB/tools/` | 29 | conservar / licencias | scan-room (open3d LICENSE.open3d, vendor three.js LICENSE.three), etc. |
| `Indoor-UWB/uwb_data/` | 52 → 37 | conservar menos 15 vacías | `uwb_positions_*` tienen golden sha256 (replay); `uwb_ranging_*` reales = evidencia de calibración |
| Raíz `Indoor-UWB/` | 5 | conservar | README, pyproject, requirements, analyze_performance.py |

No se listan `apps/` ni `supabase/`: no existían en `40ecc354`; se añadieron
después y no forman parte de este snapshot.

## Fixtures vs snapshots (aclaración)

- **Fixtures de entrada reales:** los CSV de `Indoor-UWB/uwb_data/` usados por
  replay/calibración y los `Indoor-UWB/tests/replay/golden/*.sha256`, que son
  expectativas de regresión y no se regeneran para ocultar un fallo.
- **Baselines consumidos por tests:** por ejemplo
  `Indoor-UWB/tests/results/scenario_bench_baseline.json`, que
  `scenario_bench.py --check` compara de verdad.
- **Snapshots históricos:** la mayoría de los `.txt` de
  `Indoor-UWB/tests/results/` son informes congelados de lotes anteriores
  (evidencia y trazabilidad), no entradas que los tests lean. Citar una cifra
  de ahí no la convierte en una medición nueva.
- **Generados en ejecución:** `Indoor-UWB/tests/generated/` no está
  rastreado; se crea al ejecutar el banco (`tag_core.cpp`, ejecutables,
  objetos) y no es fuente ni fixture.

## Licencias presentes (conservadas, sin tocar)

`Indoor-UWB/DW3000/license.md` (GPLv3), `Indoor-UWB/LazarilloKalman/license.md`,
`Indoor-UWB/modules/fusion_gtsam/LICENSE.gtsam`,
`Indoor-UWB/tools/scan-room/open3d/LICENSE.open3d`,
`Indoor-UWB/tools/scan-room/vendor/LICENSE.three`,
`Indoor-UWB/modules/csi/LICENSE` + `NOTICE` + `provenance/RuView-LICENSE` (MIT RuView),
`Indoor-UWB/modules/esphome-uwb/LICENSE` + `NOTICE`,
`LICENSE` + `NOTICE` (mapa de licencias y atribuciones) y `LICENSE.abueloos`
(MIT de las apps).
Referencia: `docs/PROCEDENCIA_Y_LICENCIAS.md` y `components.json`.

## Secretos

- Escaneo de patrones (tokens GitHub, claves privadas, claves API comunes)
  sobre todo el tree: **0 hallazgos** [reportado 2026-12-09].
- `Indoor-UWB/security/secretos.py` (+ su test): **no leído a propósito**.
  Marcado para revisar con Nico; no se mueve ni se borra.
- Último commit de main ya sacó un teléfono real de los tests [leído del log].

## Propuestas NO ejecutadas (decisión de Nico)

1. Mover las 12 capturas `uwb_ranging_*` reales y los `uwb_positions_*` a
   `Indoor-UWB/uwb_data/` ya está bien; una subcarpeta `evidencia/` sería
   cosmética y no aporta. No hecho.
2. `Indoor-UWB/tests/INFORME.md` y `NOTAS.md` documentan decisiones del TFM:
   conservar aunque sean notas de trabajo.
3. `Indoor-UWB/modules/csi/provenance/REMOVED-UPSTREAM-PATHS.txt` es higiene
   de procedencia: se conserva.

## Verificación del snapshot y estado posterior

- `git grep` de cada fichero borrado: 0 referencias en código, tests ni docs
  [medido en la limpieza].
- Suites ejecutadas tras el borrado: ver el cuerpo de la PR de la limpieza.
- Comprobación actual (2026-12-09, fuera del snapshot): escáner 0; Supabase
  001-014 verde en el ensayo local; tools 13, installer 23, eldercare 29 y
  service 27; product 16/17 porque el permiso 0600 no es fiable en Windows.
  Son resultados locales reportados, no CI remota: GitHub Actions está en
  `startup_failure` desde el 8-dic-2026 y no hay checks en `22852e00`.
