# Hardware 3D de referencia — Lazarillo

Carpeta de **diseño de referencia** para imprimir en 3D y montar el tag UWB,
las anclas, la pulsera/colgante/clip y el dock de carga. El objetivo es que
cualquiera pueda reproducir el hardware del repo con una impresora FDM y una
lista de componentes.

> **Estado honesto:** los STL/OpenSCAD son un punto de partida paramétrico.
> No se han impreso, ajustado, probado con hardware real, certificado (CE/RED)
> ni validado como IP67. El cupón de ajuste y la plantilla de registro son
> nuevos y tampoco se han ejecutado. No es un producto sanitario. No prometas
> IP67, CE, “SOS garantizado” ni detección de caídas fiable con estos archivos.

## Mapa

| Ruta | Qué es |
|---|---|
| `cad/lib/params.scad` | Dimensiones, tolerancias, placa, batería, antena, junta |
| `cad/lib/rounded_box.scad` | Módulo de caja redondeada |
| `cad/tag/tag_case.scad` | Tag `slim` (36×28×9,5) y `rugged` (41×33×12,5) |
| `cad/anchor/anchor_case.scad` | Caja de ancla 73×33×12 mm |
| `cad/mount/wall_ceiling.scad` | Soporte de pared/techo con inclinación |
| `cad/wearable/wrist_mount.scad` | Soporte de pulsera (correa 20/22 mm) |
| `cad/wearable/pendant_mount.scad` | Colgante con argolla y cierre COTS |
| `cad/clip/belt_clip.scad` | Clip de cinturón |
| `cad/charger/dock.scad` | Dock pogo + imanes |
| `cad/tests/fit_coupon.scad` | Cupón de ajuste (PCB, batería, boss M2 y junta) |
| `bom/*.csv` | Componentes y coste orientativo (`tag`, `anchor`, `kit` y `kit_casa`) |
| `bom/kit_casa_bom.csv` | Kit Casa: 3-5 anclas, puertas, cama, ambiente, hub y radar opcional |
| `cad/export_manifest.json` | Modelos, bbox esperada y tolerancia para el exportador STL |
| `docs/GUIDE.md` | Impresión, montaje, pruebas, antena, IP67 y certificación |
| `docs/PRINT_VALIDATION.md` | Cupón, tolerancias, checklist y límites (nada impreso) |
| `docs/TEST_LOG.csv` | Plantilla de registro de pruebas (fecha, pieza, material, ajuste, IP67, rango, notas) |
| `LICENSE-HARDWARE.md` | Licencia propuesta para los diseños |
| `THIRD_PARTY.md` | Referencias y licencias de diseños ajenos (no copiados) |

## Quick start

1. Instala [OpenSCAD](https://openscad.org/).
2. Abre `cad/tag/tag_case.scad` y ajusta `part` (`case`/`lid`/`both`) y
   `rugged` (`false` slim, `true` rugged).
3. Revisa `cad/lib/params.scad` con las medidas reales de tu placa, batería y
   antena. Exporta STL: `F6`/`File > Export > Export as STL` o
   `python scripts/export_stl.py export` (falla claro si falta OpenSCAD; ver
   `docs/PRINT_VALIDATION.md`).
4. Imprime primero el **cupón de ajuste**
   (`cad/tests/fit_coupon.scad`; ver `docs/GUIDE.md`) antes de la caja
   completa.
5. Monta, prueba y registra el resultado en `docs/TEST_LOG.csv`. Si cambias una
   medida, sube la versión en el nombre del STL.

## BOM resumido

| Kit | Contenido | BOM orientativo | Montado/testado orientativo |
|---|---|---|---|
| Mínimo | 1 tag + 3 anclas + dock | 125–220 € | 250–400 € |
| Recomendado | 1 tag + 5 anclas + dock + soportes | 180–320 € | 350–600 € |
| Completo | 2 tags + 6 anclas + 2 docks + soportes | 260–450 € | 550–900 € |

Son **estimaciones** sin IVA ni certificación; no son una cotización. Los
detalles están en `bom/`.

### Kit Casa (bienestar nocturno)

`bom/kit_casa_bom.csv` añade el despliegue de una vivienda: 3-5 anclas UWB,
dos reed en dormitorio/baño, sensor de cama por presión/FSR (piezo opcional),
ambiente BME280 + SCD40 + BH1750 y hub local. El radar 60 GHz es **opcional y
no va por defecto**: solo fallback si UWB/CSI no cubren baño o dormitorio, y
nunca para apnea, sueño, SpO2 ni pulso. Sin cámara ni micrófono en baño ni
dormitorio. Colocación, privacidad, modo noche, límites MDR/GDPR y validación:
[`docs/KIT-CASA.md`](../docs/KIT-CASA.md). El coste orientativo es 229,50 € sin
radar y 249,50 € con radar (sin IVA ni instalación).

## Límites

- FDM es porosa: IP67 exige junta, diseño, ensayo IEC 60529 y control de
  proceso. La variante `slim` no se presenta como IP67.
- La carcasa, la batería y el cuerpo cambian el diagrama/ganancia de la antena.
  Mide rango con y sin caja; no des por hecho el alcance del módulo desnudo.
- El BMP390 necesita venteo al ambiente (membrana ePTFE), no una caja sellada.
- El pogo y los imanes son vías de fuga; sé conservador con el sellado.
- UWB es equipo radio (RED/CE): evalúa el producto final, no solo el módulo.
- Si vendes un kit con electrónica/radio, puedes ser fabricante a efectos
  legales; consulta `docs/GUIDE.md` y a un profesional antes de vender.

## Licencias

Los diseños originales de esta carpeta se proponen bajo **CERN-OHL-P-2.0**
(ver `LICENSE-HARDWARE.md`); los documentos bajo CC BY-SA 4.0. No se ha copiado
ningún archivo de terceros: las referencias están en `THIRD_PARTY.md`. El
firmware del repo que enlaza DW3000 es GPLv3; el CAD es una obra separada, pero
vender binarios exige cumplir GPLv3 (fuente y avisos).
