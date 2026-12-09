# CAD paramétrico

Abre los `.scad` con OpenSCAD. Cada archivo incluye `../lib/params.scad` y
`../lib/rounded_box.scad`; no muevas los archivos de carpeta sin actualizar
los `include`.

## Cupón de ajuste

`tests/fit_coupon.scad` imprime una placa con las cuatro comprobaciones que
bloquean el montaje: cavidad de PCB, cavidad de batería (con holgura por
hinchazón), boss con agujero para inserto M2 y ranura de junta. Ajusta `part`
(`all`/`pcb`/`battery`/`boss`/`gasket`) y las cotas de `lib/params.scad`.

El cupón **no se ha impreso ni probado**. No declares IP67 ni encaje hasta
tener una impresión real y una fila en `../docs/TEST_LOG.csv`.

## Exportar

1. Abre `tag/tag_case.scad` (o el que quieras).
2. Ajusta `part` y `rugged` en la parte superior.
3. `F5` para previsualizar; `F6` para renderizar.
4. `File > Export > Export as STL` y guarda en `exports/<parte>/v0.1.0/`.
5. Repite para la tapa (`part="lid"`).

## Convención de nombres

```
exports/tag_slim_case_v0.1.0.stl
exports/tag_slim_lid_v0.1.0.stl
exports/anchor_case_v0.1.0.stl
exports/wall_mount_v0.1.0.stl
```

Cada release debe incluir STL + STEP (si se genera) + `manifest.json` con
SHA-256. No cambies un STL ya publicado: sube versión.

## Medidas

Edita `lib/params.scad` con las medidas reales de tu placa y batería. Los
valores actuales son de referencia (MaUWB/Makerfabs 73×33×12 mm; tag
36×28×9,5 / 41×33×12,5 mm) y **no se han verificado con calibre**.
