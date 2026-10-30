<!-- Module guide; root README is product entry. -->
# CSI integrado en Indoor-UWB

Núcleo útil de [RuView](https://github.com/ruvnet/RuView) para Lazarillo (TFM),
verificado con mediciones propias el 29-oct-2026. No es un fork: es una
**extracción** de lo que medimos que funciona, con la capa comercial y el humo
quitados. Procedencia y licencia: ver `NOTICE` (MIT de rUv, se conserva).

## Qué se queda (y por qué)

| Pieza | Origen en RuView @3686bc77 | Estado medido |
|---|---|---|
| `firmware/esp32-csi-node/` | mismo path | Código real: captura CSI promiscua (sin asociarse al WiFi), heurística de presencia autocalibrada, caídas 2 etapas, DSP vitales. Ojo: ver "Lo que NO funciona" abajo |
| `docs/adr/ADR-018` | mismo | Formato de trama CSI nodo→servidor |
| `docs/adr/ADR-144` + `fusion/range-constraint/` | `v2/crates/wifi-densepose-mat/.../range_constraint.rs` | Fusión UWB→tracker. Extraído como crate autónomo **con 3 arreglos** (tag_id, pesos por calidad/edad, gate adaptativo con prior débil + multilateración UWB-only de respaldo). 9/9 tests verdes, incluidos 5 nuevos que fijan los arreglos |
| `docs/integrations/home-assistant.md` + `examples/ha-blueprints/` | mismo | Integración MQTT/HA (21 entidades/nodo, autodiscovery) |
| `scripts/medicion/` | trabajo nuevo | Banco de medición reproducible (puerto fiel del edge, datasets públicos, resultados) |

## Lo que se quita (humo verificado, no opiniones)

Medido por nosotros el 29-oct-2026 (detalle y números en `scripts/medicion/RESULTADOS.md`):

- **Detección de presencia por fase (edge)**: en CSI real ESP32-S3 (dataset Zenodo
  20359063, CC-BY-4.0) la fase es incoherente paquete a paquete (diff std 1.73 rad ≈
  uniforme) y la heurística no separa vacío de ocupado (6.7% falsas alarmas en vacío,
  tasas iguales con persona). La amplitud sí separa.
- **Pipeline v1 de servidor** (`archive/v1`): `detect_human_presence` dice "hay
  persona" el 98.5% del tiempo con persona, sin persona y con ruido puro. Y revienta
  con datos SISO (los del ESP32): `tuple index out of range` en el 100% de los frames.
- **Head de presencia pretrained** (HF `wifi-densepose-pretrained`): devuelve
  p=1.000 en TODAS las sesiones, vacías y ocupadas. Su entrenamiento era de una
  sola clase (6.062/6.063 "presente"), admisión del propio autor.
- **Caídas**: con el umbral actual (15.0) no salta NUNCA (máx. aceleración medida en
  5 sesiones reales: 13.4; una caída sintética dura: 0.9). Con el umbral antiguo
  (2.0): ~680 falsas alarmas/hora. El "<200 ms" del README no es reproducible.
- **Pose 17 keypoints on-device**: PCK@20=3.0% admitido por el autor, runtime stub
  `confidence=0`. El 82.69% MM-Fi es un benchmark de papel (random_split), no el
  sistema en vivo. No se copia nada de pose.
- **BFI en ESP32** (sin API), **re-id de personas** (ellos mismos miden que no
  separa), **MERIDIAN/OccWorld/105 cogs/Cognitum Seed/witness/swarm/MCP/Matter/
  HomeKit**, y todo `archive/v1` salvo referencia histórica.

## Estado de los vitales (respiración/pulso)

El DSP del crate `wifi-densepose-vitals` es de lo mejor del repo: en sintético
recupera el BPM exacto (error ≤1 BPM ideal, +2-4 en condiciones realistas con
rachas de movimiento) y el pulso hasta amplitud 0.02, con primera estimación a los
~10 s (respiración) / ~5 s (pulso) y 2-55 µs/frame en host. En datos reales de
amplitud da 19-26 BPM para una persona quieta (rango plausible, sin ground truth)
y nada en habitación vacía (no alucina). PERO: en el firmware edge los vitales se
calculan sobre la fase, que es incoherente en capturas ESP32 reales → la vía útil
es residuals de amplitud en servidor, no la fase en el nodo.

## Cómo probarlo

```bash
cd fusion/range-constraint && cargo test    # 9/9
# Banco de medición (necesita Python 3 + numpy + dataset Zenodo 20359063):
python3 scripts/medicion/eval_presence.py   # presencia edge sobre sesiones reales
```

## Para Lazarillo

El nodo ESP32 de este directorio + las anclas/tags UWB de `Indoor-UWB` confluyen
en `fusion/range-constraint` (ADR-144 arreglado). La integración con la casa va
por MQTT/Home Assistant. Ver `IDEAS.md` para lo descartado que merece
reimplementarse mejor.

## Host test prerequisites and current limits (2026-10-30)

`firmware/esp32-csi-node/test/Makefile` accepts `CJSON_DIR` for an actual
cJSON source checkout. The configuration-recovery target passed with
cJSON1.7.19, commit `c859b25da02955fef659d658b8f324b5cde87be3`:

```bash
git clone --depth 1 --branch v1.7.19 https://github.com/DaveGamble/cJSON.git /tmp/lazarillo-cjson1719
make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test run_config_recovery CJSON_DIR=/tmp/lazarillo-cjson1719
make -C Indoor-UWB/modules/csi/firmware/esp32-csi-node/test host_tests CJSON_DIR=/tmp/lazarillo-cjson1719
```

The last command is currently NOT green. The delivery contract has2 errors
in4 tests: this reduced tree lacks both the historical
`firmware/esp32-csi-node/release_bins/c6-onboarding/version.txt` snapshot
(and its binaries/checksums), and `.github/workflows/firmware-ci.yml`.
Those files exist in the imported `RuView/` tree, but checking them there
would validate the upstream snapshot/workflow, not a lite release. Do not
copy or fabricate release metadata merely to turn this test green.

All other current host targets passed separately, including OTA health,
configuration rules and HTTP/NVS recovery, on main b5eee5d1. These are host
contracts/synthetic DSP tests, not an ESP32 CSI build, hardware capture,
validated sensing accuracy or a downloadable lite firmware release.

`make host_tests_core CJSON_DIR=/path/to/cJSON` runs only DSP, configuration,
onboarding and OTA host checks. It deliberately does NOT check delivery.
`make host_tests` still requires the delivery contract too. CI separates a
blocking core job from an informational delivery job until the lite release
artifacts exist; the latter failure is not a successful release. Assert-based
host tests keep assertions active even when a compiler injects NDEBUG.

## Integración Lazarillo

Ubicación soportada: `Indoor-UWB/modules/csi`. Procedencia MIT/NOTICE intacta.
`fusion/range-constraint/src/lazarillo.rs` conecta observaciones UWB a la
implementación real del solver con controles de identidad, marco, antigüedad y
valores numéricos. Los18tests del crate son sintéticos. No hay aún parser live,
transporte serie UWB→CSI ni validación de persona, radio o anclas.
