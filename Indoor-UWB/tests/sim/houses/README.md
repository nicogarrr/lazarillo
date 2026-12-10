# Pisos sintéticos para el túnel de viento

Conjunto de **pisos españoles sintéticos** para probar el túnel de viento UWB:
geometría, colocación de anclas, altura `z`, estancias y caídas. No son
viviendas reales ni copias de planos con copyright: son tipologías dibujadas
para el repo, licencia **CC0-1.0**.

## Contenido

| Fichero | Qué es |
|---|---|
| `schema.json` | JSON Schema 2020-12 del formato de casa |
| `layouts/es_t2_65.json` | 2 dormitorios, 1 baño, ~65 m² |
| `layouts/es_t2_78.json` | 2 dormitorios, 2 baños, ~78 m² |
| `layouts/es_t3_88.json` | 3 dormitorios, 2 baños, ~88 m² |
| `make_layouts.py` | Genera los JSON desde las habitaciones (reproducible) |
| `validate_house.py` | Valida área, muros, puertas, zonas y anclas |
| `test_houses.py` | Tests `unittest` de los 3 layouts |

Cada piso tiene: entrada única, salón, cocina, pasillo, 1-2 baños, 2-3
dormitorios, ventanas y **5-6 anclas UWB a alturas mixtas** (2,4 m y 0,35 m)
para que `z` sea estimable. Los muebles son cajas simples para futuros
ray-tracing; no son un inventario real.

## Uso

```bash
# regenerar los JSON (no hace falta para usar el repo)
python3 Indoor-UWB/tests/sim/houses/make_layouts.py

# validar todos
python3 Indoor-UWB/tests/sim/houses/validate_house.py

# tests
python3 -m unittest discover -s Indoor-UWB/tests/sim/houses -p "test_*.py"
```

El orquestador del túnel puede cargar un layout directamente:

```bash
python3 Indoor-UWB/tests/sim/wind_tunnel.py \
  --house Indoor-UWB/tests/sim/houses/layouts/es_t2_65.json \
  --trajectory static --rate 5 --seeds 5 --duration 30
```

## Cómo añadir un piso

1. Copia una entrada de `LAYOUTS` en `make_layouts.py` o crea un JSON a mano
   siguiendo `schema.json`.
2. Mantén coordenadas en metros, `bounds` y `ceiling_m`; las zonas deben ser
   polígonos simples dentro de `bounds`.
3. Coloca 5-6 anclas, al menos una baja (`z<=0.8`) y una alta (`z>=2.0`),
   separadas ≥1 m.
4. Ejecuta `validate_house.py` y los tests.
5. Añade la atribución en `ATTRIBUTION.md` si te inspiras en una fuente.

## Qué NO es

- No es una vivienda real ni un plano catastral.
- No incluye instalación eléctrica, fontanería, muebles reales ni materiales
  medidos.
- No valida UWB en hardware ni sustituye una captura real.
- No usar planos de portales inmobiliarios, Catastro o datasets con copyright
  para crear layouts; usa tipologías y medidas propias.

## Fuentes de inspiración (no copia)

- INE, Censo 2021: superficie útil y número de habitaciones (tipologías).
- CTE DB-SUA: anchuras de pasillo, puertas y accesibilidad.
- Literatura de UWB/anchors: altura diversa y GDOP vertical (ver
  `docs/TUNEL_VIENTO.md` y `docs/PROTOCOLO_Z.md`).
