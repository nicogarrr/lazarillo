# Procedencia real de este repo (UPSTREAM)

Este repositorio **no** procede de un único proyecto. La procedencia verificable
es **3 repositorios + 1 pieza vendorizada**, confirmada con el historial de git
de este propio repo. `f5b0a271` es el commit que unifica los árboles.

> **AVISO IMPORTANTE: NADA DE LO QUE SE DESCRIBE AQUÍ ES VALIDACIÓN EN
> HARDWARE.** Los historiales, hashes y licencias documentan *de dónde viene el
> código*, no que funcione en una placa. Toda la evidencia del repo es de banco
> host, emulador, simulación, CSV históricos o compilación/link sin placa. Ver
> `README.md` ("Estado de validación") e `Indoor-UWB/docs/RESUMEN_VALIDACION.md`.

## Tabla de procedencia

| # | Pieza en este repo | Origen | Referencia fijada | Entrada en este repo (commit verificado) | Licencia | Estado actual del origen |
|---|---|---|---|---|---|---|
| 1 | `Indoor-UWB/` — firmware del tag y anclas, driver, pipeline MQTT/CSV, replay, análisis | `github.com/nicogarrr/Indoor-UWB-Tracking-Platform-Firmware-Tools-` | `main` @ `69aa3ffb` | `c0df9e3f` (importación); `f5b0a271` (unificación) | `DW3000/` es **GPLv3**; el resto del TFG no tiene licencia explícita ("todos los derechos reservados", uso académico, sin uso comercial; ver `Indoor-UWB/README.md` y el aviso de licencias del `README.md` raíz) | **Privado e inaccesible hoy**: la URL devuelve 404 / no se puede consultar. No se puede verificar nada contra el upstream; solo queda el árbol y la historia importados aquí |
| 2 | `Indoor-UWB/modules/csi/` — selección CSI (firmware ESP32-S3/C6, DSP, config, solver Rust, vitals, ADR, blueprints HA) | `github.com/ruvnet/RuView` | `main` @ `3686bc77` (`3686bc770f77eb6161d5379861dcd09d7d9a1e4b`) | `d813f608` (importación del árbol completo bajo `RuView/`); `e029756c` retira el árbol paralelo y conserva la selección | **MIT** de ruvnet (rUv); `LICENSE`, `NOTICE` e inventario en `Indoor-UWB/modules/csi/provenance/` | Público. El árbol completo **ya no está** en este repo; su historia sí se conserva |
| 3 | `nicogarrr/TFG_UWB_Localization` | repo público, **ANTECESOR** del trabajo, **no el árbol importado** | 3 commits (no es un pin del código importado) | No se importó como árbol: es el proyecto previo del que deriva el TFG | Sin licencia declarada en el repositorio público | Público. 4 anclas (10/20/30/40), área 3,45 × 5,1 m y contenía `DW3000_Extension.cpp` / `.h`. **No es el mismo árbol** que el importado en `c0df9e3f` |
| 4 | `Indoor-UWB/modules/esphome-uwb/` | `github.com/realzoulou/esphome-uwb-dw3000` (**vendorizado**) | `221aeb72` (`221aeb72859e19a0989b0b59a4d05788cb93f106`) | `310cb6e3` (ruta opcional de firmware ESPHome; no es el runtime primario) | **Apache-2.0**; `LICENSE` y `NOTICE` retenidos en la carpeta | Público |

La capa producto (`Indoor-UWB/product`, `service`, `modules/fusion`,
`product-ui`, `security`, `alerts`, `eldercare`, `installer`, `capture`,
`contracts`, `LazarilloKalman`, `replay`, `analyze_performance.py`, …) es
**desarrollo de Lazarillo** sobre esos orígenes; se declara bloque a bloque en
`components.json` con `origin: "Lazarillo development"`. Dos de esos bloques
incorporan núcleos de terceros con su propia licencia, que se respeta:
`Indoor-UWB/LazarilloKalman/license.md` (MIT, © 2019 Romain JL. FETICK) y
`Indoor-UWB/modules/fusion_gtsam/LICENSE.gtsam` (BSD-3-Clause, Georgia Tech).
No se mezclan licencias: cada subproyecto conserva sus términos.

## Qué NO es el TFG público

`nicogarrr/TFG_UWB_Localization` es un **antecesor**, no una copia de lo que se
importó. No debe confundirse con `Indoor-UWB/`:

- tiene 3 commits, frente al historial propio importado en `c0df9e3f`;
- usa 4 anclas con IDs 10/20/30/40, frente a las 6 anclas (ID_PONG 1-6) del
  firmware importado;
- declara un área de 3,45 × 5,1 m, distinta de la geometría del repo actual;
- contenía `DW3000_Extension.cpp` / `DW3000_Extension.h`, que **no** forman
  parte del árbol importado.

La procedencia del árbol que aquí se usa es la fila 1 de la tabla, no este repo
público.

## La historia se conserva en este repo

No se han borrado remotos ni historia. Los hitos verificables son:

| Commit | Qué hizo |
|---|---|
| `f5b0a271` | Repositorio unificado RuView + Indoor UWB Tracking Platform |
| `c0df9e3f` | Importación de `Indoor-UWB-Tracking-Platform-Firmware-Tools-` (`main` @ `69aa3ffb`) en `Indoor-UWB/` |
| `d813f608` | Importación de `ruvnet/RuView` (`main` @ `3686bc77`) en `RuView/` |
| `310cb6e3` | Vendorizado de esphome-uwb @ `221aeb72` en `Indoor-UWB/modules/esphome-uwb/` |
| `e029756c` | Retirada del árbol paralelo `RuView/` tras extraer y probar la selección; conserva origen, licencias e inventario |

**No hay submódulos ni `.gitmodules`** en el árbol actual. Las referencias
históricas a rutas `RuView/` en los inventarios
`Indoor-UWB/modules/csi/provenance/REMOVED-UPSTREAM-PATHS.txt` y
`REMOVED-GITLINKS.txt`, y los campos `source_url` de los blueprints HA
extraídos, son registros de procedencia: se conservan tal cual y **no** son
rutas vigentes ni enlaces a archivos locales. Tampoco son prueba de
funcionamiento en placa.

## Licencias en una línea

- **MIT** — selección de RuView (`ruvnet`, rUv) y núcleo de LazarilloKalman.
- **GPLv3** — driver `Indoor-UWB/DW3000/`; cualquier derivado que lo enlace
  queda sujeto a GPLv3.
- **Apache-2.0** — esphome-uwb vendorizado.
- **BSD-3-Clause** — núcleo GTSAM en `Indoor-UWB/modules/fusion_gtsam/`.
- **Sin licencia explícita / todos los derechos reservados** — código propio
  del TFG y de Lazarillo; pendiente de fijar licencia del TFM antes de publicar.

Detalle por pieza: `docs/PROCEDENCIA_Y_LICENCIAS.md` y `components.json`.

## Trazabilidad del estado documentado

Los documentos con cabecera "Estado a …" se fechan con el hash de HEAD; el
workflow `.github/workflows/ci.yml` imprime `git rev-parse HEAD` y el contenido
de `components.json` en el resumen de cada ejecución para que el estado
documentado sea trazable. Ese hash identifica **documentación y código**, no
una validación en hardware.
