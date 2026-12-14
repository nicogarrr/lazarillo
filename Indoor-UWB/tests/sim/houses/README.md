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

## Mapa de altura: JSON o Blender (SIMULADO)

¿Qué cambia si se pierde un ancla baja? Desde la raíz del repo, elige
`es_t2_65` (por defecto), `es_t2_78` o `es_t3_88`. Solo se aceptan estos
pisos sintéticos. Usa nombres de archivo nuevos en una carpeta existente.

```bash
# Sin Blender: Python + NumPy, como el túnel. A5 es el ID del plano, no un índice.
python3 Indoor-UWB/tests/sim/houses/mapa_uwb.py --out base.json
python3 Indoor-UWB/tests/sim/houses/mapa_uwb.py --offline A5 --out sin-a5.json
python3 Indoor-UWB/tests/sim/houses/mapa_uwb.py --offline A5 A6 --out sin-bajas.json
python3 -m unittest discover -s Indoor-UWB/tests/sim -p 'test_mapa_uwb.py'
python3 -m unittest discover -s Indoor-UWB/tests/sim -p 'test_escena_blender.py'

# Opcional: Blender >= 4.3 con NumPy y Cycles (probado en 4.3.2).
# Prueba de integración opcional: solo crea escenas y copias temporales.
LAZARILLO_TEST_BLENDER=1 python3 -m unittest discover -s Indoor-UWB/tests/sim -p 'test_mapa_uwb.py'
# No abrir otro proyecto. Usar nombres nuevos para la escena y el render.
blender -b --factory-startup --disable-autoexec --threads 1 --python-exit-code 1 \
  --python Indoor-UWB/tests/sim/houses/mapa_uwb.py -- --layout es_t2_65 --offline A5 --out sin-a5.blend
blender -b --disable-autoexec --threads 1 sin-a5.blend -o //sin-a5- -f 1
```

El exportador guarda primero en una carpeta temporal privada junto al destino.
Al publicar el `.blend` usa un enlace físico que no reemplaza archivos: si
el nombre se ocupa durante el guardado o la unidad no admite enlaces físicos,
la operación falla sin publicar un archivo parcial. Blender nunca guarda sobre
el nombre final: las copias `.blend1` anteriores quedan intactas.

El último comando crea `sin-a5-0001.png` junto a la escena. En Blender
se pueden ocultar por separado anclas, estancias, recorrido y leyenda.
Las celdas guardan `valid`, `total` y, si existe, `rmse_z_m` en sus
propiedades. La escena es una foto del ensayo: mover objetos en Blender
**no** vuelve a calcular el mapa. No versionar las salidas.

- Cada celda representa **una posición** en su centro, no toda su superficie.
  Diez columnas y siete filas en el piso de 65 m². El túnel usa `RangeSim`
  y el solver `robust`, tag a 1,20 m, sigma LOS 0,10 m, 8 s a 5 Hz. Se
  reinicia la semilla 17 en cada centro: no son ensayos independientes.
- Color: RMSE vertical solo de soluciones aceptadas, no intervalo de
  confianza. Gris y `null` si no hay ninguna; punto blanco si solo hay
  parte de las 40. Los cortes de color son gráficos, no criterios clínicos.
- El trazo blanco es otra simulación: `walk`, 3 s a 5 Hz. El morado marca
  las soluciones válidas. Donde no las hay, `fix: null`, nunca el último
  valor retenido. El paseo une centros y puede cruzar paredes.
- En `es_t2_65`, al apagar A5 y A6 quedan cuatro anclas a 2,40 m, todas
  coplanares: el solver rechaza la altura en las 70 celdas. Eso no es un
  mapa de sombras radioeléctricas. Los límites de las estancias son solo
  contexto: el canal no modela paredes ni muebles. Sin validación en
  vivienda, hardware ni personas.

### Verificar qué ensayo produjo una escena

En el editor de texto de Blender, `Lazarillo.modelo.json` contiene una copia
de los datos que originaron la escena, incluidas las coordenadas, la semilla,
las anclas activas, los recuentos por celda y los `null` del recorrido.
Es un bloque de datos, no un script. La propiedad de escena
`lazarillo_model_sha256` corresponde a ese JSON en UTF-8 con saltos LF.

Para recuperar la **copia exacta** sin volver a simular, ejecuta desde
la carpeta del ejemplo. Si el hash no coincide o ya existe
`sin-a5-escena.json`, no escribe:

```bash
blender -b --disable-autoexec --threads 1 --python-exit-code 1 sin-a5.blend \
  --python-expr '
import bpy, hashlib
raw = bpy.data.texts["Lazarillo.modelo.json"].as_string().encode("utf-8")
if hashlib.sha256(raw).hexdigest() != bpy.context.scene["lazarillo_model_sha256"]:
    raise ValueError("El modelo ha cambiado")
with open("sin-a5-escena.json", "xb") as archivo:
    archivo.write(raw)'
```

El hash identifica **el modelo de partida**, no certifica el estado actual
de objetos editables ni promete que dos binarios `.blend` sean idénticos.
El fichero `sin-a5.json` generado por el Python del sistema es *otra*
simulación. Incluso con la misma semilla, versiones distintas de NumPy
o del solver pueden cambiar decimales. Prueba de reapertura opcional:

```bash
LAZARILLO_TEST_BLENDER=1 python3 -m unittest discover -s Indoor-UWB/tests/sim -p 'test_escena_modelo.py'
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
