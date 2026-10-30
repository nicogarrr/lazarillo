# open3d/ - planos y registro ICP de escaneos PLY (dependencia opcional)

Herramientas host sobre [Open3D](https://github.com/isl-org/Open3D)
(licencia MIT, ver `LICENSE.open3d`; (c) Open3D authors / www.open3d.org).
No se copia codigo de Open3D: se usa como dependencia pip OPCIONAL
(`pip install open3d`). Nada de este directorio va al firmware ni al banco
`run_all.sh`; el test se salta si open3d no esta instalado.

- `open3d_planes.py escaneo.ply --out paredes.json`: downsample por voxel +
  segmentacion RANSAC de planos; exporta paredes CANDIDATAS en el mismo
  esquema v1 que `../geometry.py` (validado en el test). Misma regla que
  `validate_real_scan.py`: candidatas geometricas, NO semanticas ni RF/NLOS,
  confirmacion manual obligatoria.
- `open3d_planes.py --register ref.ply mov.ply`: registro ICP punto-plano
  para unir escaneos parciales (p. ej. habitacion a habitacion) antes de
  extraer paredes. `fitness < 0.9` => no fiable, revisar a mano.
- `test_open3d_planes.py`: habitacion sintetica generada en el test;
  comprueba deteccion de 4 paredes, esquema v1, conteo de cruces e ICP con
  transformacion conocida.

## Medido sobre el escaneo real Redwood Apartment (ver ../evidence/SOURCE.md)

[medido host, Open3D 0.20.0, x86, PLY 1 604 918 pts, sha256 76202054...]
- carga 0.15 s; downsample 0.05 m -> 123 419 pts en 0.17 s
- 7 planos RANSAC en ~5 s: suelo, techo (altura 2.67 m entre planos
  dominantes) y 3 paredes verticales candidatas de ~9 m de trazado
  (apartamento documentado 8.92 x 9.80 m)
- ICP punto-plano con ruido gaussiano 2 cm: residual 0.005 deg / 2.2 mm,
  0.8 s; identidad exacta sin ruido
- JSON completo: `../evidence/open3d-redwood.json`
