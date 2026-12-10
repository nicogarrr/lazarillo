# Validacion de impresion 3D: cupon, tolerancias y limites

Estado: 2026-12-09. **No se ha impreso, medido ni ajustado ninguna pieza.** No
hay impresora, filamento ni calibre en esta sesion. Este documento prepara la
validacion; no aporta resultados y no convierte los `.scad` en un producto
validado.

> No prometas IP67, CE/RED, resistencia a caidas ni ajuste con estos archivos
> hasta tener una impresion real medida y registrada en `TEST_LOG.csv`.

## 1. Que hay y que falta

| Pieza | Ruta | Estado |
|---|---|---|
| Parametros (cotas, clearance, junta) | `hardware/cad/lib/params.scad` | Referencia, sin verificar con calibre |
| Cupon de ajuste | `hardware/cad/tests/fit_coupon.scad` | No impreso |
| Cajas de tag/ancla | `hardware/cad/tag/tag_case.scad`, `anchor/anchor_case.scad` | No impresas |
| Soportes y dock | `wearable/`, `clip/`, `mount/`, `charger/` | No impresos |
| Exportador STL | `scripts/export_stl.py` + `hardware/cad/export_manifest.json` | Probado con cubos sinteticos; OpenSCAD no instalado aqui |
| Registro | `hardware/docs/TEST_LOG.csv` | Plantilla vacia (solo cabecera) |

Falta para validar de verdad: impresora FDM calibrada, PETG/ASA/TPU secos,
calibre o micrómetro, banco de montaje, PCB/bateria reales, insertos M2,
junta, y tiempo de ensayo. Falta tambien el ensayo de estanqueidad y la
evaluacion de antena si se quiere afirmar algo de IP67 o alcance.

## 2. Tolerancias de partida

Valores **iniciales** para disenar, no medidos en una maquina concreta. La
precision real depende de impresora, boquilla, flujo, refrigeracion, material y
orientacion. Ajusta despues del cupon.

| Elemento | Holgura / tolerancia de partida | Comprobacion |
|---|---|---|
| Cavidad PCB | +0,30 mm por lado (XY), +0,60 mm en Z | Entra sin forzar; no baila |
| Bateria | +0,30 mm por lado y +0,50 mm extra por hinchazon | Entra y sale sin doblar pestañas |
| Inserto M2 | agujero 3,4 mm; profundidad 4,0 mm | Inserto entra con soldador 220-240 C, sin grietas |
| Paredes | 1,6 mm tag; 2,0 mm ancla | Sin huecos ni capas separadas |
| Junta | ranura 1,2 x 0,8 mm (referencia) | Junta se asienta sin pellizcos |
| Encaje tapa/caja | 0,20-0,30 mm | Cierra sin lima y sin holgura visible |
| Tornillo M2 / M3 | 0,15-0,25 / 0,3-0,4 Nm | No arranca el inserto ni marca la pieza |
| Contraccion | PETG ~0,2-0,4%; ASA ~0,4-0,8%; TPU variable | Medir en cupon, no asumir |
| Exactitud XY FDM | +/-0,2-0,3 mm tipico | Calibre en cupon |

La contraccion y la precision son ordenes de magnitud: si tu cupon da otra
cosa, manda la medida del cupon. No hay valores "certificados" aqui.

## 3. Cupon de ajuste

El cupon (`hardware/cad/tests/fit_coupon.scad`) tiene cuatro comprobaciones:
cavidad de PCB, cavidad de bateria con hinchazon, boss con agujero de inserto
M2 y ranura de junta.

Procedimiento:

1. Ajusta `part` (`all`/`pcb`/`battery`/`boss`/`gasket`) y las cotas reales en
   `lib/params.scad`.
2. Lamina con el **mismo perfil, boquilla, altura de capa y material** que usaras
   en la caja. No cambies el perfil entre cupon y pieza final.
3. Imprime el cupon `all` y, si algo falla, el cupon especifico de esa funcion.
4. Deja enfriar. Mide con calibre: ancho/largo/profundidad de cada cavidad,
   diametro del agujero M2, ancho/profundidad de la ranura, y el exterior del
   cupon (para estimar contraccion XY).
5. Prueba en seco con la PCB/bateria/inserto/junta reales. No fuerces el
   inserto en el cupon: si no entra, el agujero esta mal.
6. Registra cada medida y el veredicto (`PASA`/`NO PASA`) en
   `hardware/docs/TEST_LOG.csv`, columna `notas`. No dejes celdas vacias que
   parezcan un resultado.

Criterio de cupon:

| Prueba | PASS |
|---|---|
| PCB | Entra y sale sin herramienta; juego <=0,3 mm por lado |
| Bateria | Entra con hinchazon simulada (0,5 mm); no queda pisada |
| Boss M2 | Inserto entra recto y queda por debajo de la cara |
| Junta | Junta se asienta en la ranura sin sobresalir ni pellizcarse |
| Exterior | Medida dentro de +/-0,3 mm de la esperada en XY |

Si el cupon no pasa, **no imprimas la caja completa**: cambia `params.scad`,
sube version y repite.

## 4. Checklist de impresion

Antes:

- [ ] Filamento seco (PETG/TPU/ASA) y almacenado con desecante.
- [ ] Boquilla y cama limpias; primera capa calibrada con el material real.
- [ ] Perfil: altura 0,20 mm, paredes 3-5, capas 5, relleno 20-30% gyroid
      (100% en inserts/junta si aplica), sin soportes en la ranura de junta.
- [ ] Orientacion elegida para que las capas no trabajen a traccion en el clip
      ni en los tornillos; documenta la orientacion.
- [ ] Pieza y version anotadas (`tag_slim_case_v0.1.0`, etc.).

Durante:

- [ ] Primera capa continua, sin warping.
- [ ] Sin stringing dentro de cavidades ni en la ranura de junta.
- [ ] Sin pausas de extrusor ni capas frias.

Despues:

- [ ] Retirar soportes sin marcar superficies de sellado.
- [ ] Comprobar cotas con calibre (las mismas del cupon).
- [ ] Insertos M2 a 220-240 C, rectos y sin sobrecalentar.
- [ ] Montaje en seco; giro de tornillos sin cruzar rosca.
- [ ] Registrar material, lote, fecha, orientacion, medidas y veredicto en
      `TEST_LOG.csv`.
- [ ] Etiquetar la pieza fisica con ID/version; guardar el STL y su SHA-256.

## 5. Exportar STL y comprobar geometria

El exportador no sustituye a OpenSCAD ni a la impresora. Si OpenSCAD no esta
instalado, falla con codigo 2 y un mensaje claro; no genera STL "de mentira".

```bash
python scripts/export_stl.py list
python scripts/export_stl.py export --version 0.1.0
python scripts/export_stl.py check --version 0.1.0
python scripts/export_stl.py export --only fit_coupon
```

Salida por defecto: `hardware/cad/exports/` (ignorada por git). Cada export
genera `manifest_v0.1.0.json` con SHA-256, bytes, triangulos, bbox, volumen y
resultado. El `check` valida:

- STL binario o ASCII parseable, triangulos > 0, coordenadas finitas.
- bbox esperada del manifiesto (calculada de `params.scad`, no medida) con
  tolerancia declarada.
- malla cerrada (sin aristas de borde) y manifold; avisa de orientacion
  inconsistente o triangulos degenerados.
- volumen > 0.

Un PASS del exportador solo dice que el STL coincide con la geometria
parametrica esperada. No dice que la pieza encaje, sea estanca ni resistente.

## 6. Limites y afirmaciones prohibidas

- **Nada impreso ni medido:** no hay cupon, no hay fotos, no hay filas reales en
  `TEST_LOG.csv`.
- **OpenSCAD no instalado en este entorno:** no se ha generado ningun STL. Los
  tests del parser usan cubos sinteticos, no modelos del kit.
- **FDM es porosa y anisótropa:** IP67 exige junta, superficie de sellado,
  apriete controlado y ensayo IEC 60529. La variante `slim` no se presenta como
  IP67; `rugged` es una base para probar.
- **La carcasa desafina la antena:** mide S11 y rango con y sin caja; no
  extrapoles el modulo desnudo.
- **Bateria:** hinchazon, proteccion, UN38.3/IEC 62133-2, carga supervisada y
  térmica. Un soporte impreso no certifica nada.
- **Legal:** UWB es equipo radio (RED/CE); el producto final con carcasa,
  antena y bateria necesita evaluacion. Nada de esto es asesoria legal.
- **No usar en dementia sin supervision** si hay cordon; el clip es la
  alternativa. Imanes y piezas pequenas son riesgo de ingestion.
- **Nada de "listo para vender", "IP67", "CE", "SOS garantizado" o "caidas
  fiables"** con el estado actual.

## 7. Registro minimo por impresion

`TEST_LOG.csv` tiene columnas fijas: `fecha,pieza,material,ajuste,IP67,rango,notas`.
Escribe `NO PROBADO` o `NO MEDIDO` donde no haya dato. En `notas` anota:
version del STL, SHA-256, orientacion, boquilla/altura de capa, medidas del
cupon, inserto usado y cualquier desviacion. Una fila sin medidas no es una
validacion.

Cuando exista una impresora, el orden es: cupon -> ajuste de `params.scad` ->
caja/tapa -> montaje en seco -> pruebas electricas -> (si se declara) ensayo
IP67. Hasta entonces, todo lo de esta carpeta es diseno de referencia.
