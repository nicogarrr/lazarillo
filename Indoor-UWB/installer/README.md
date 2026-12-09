# Instalador de configuración (brecha 1)

Cierra la brecha 1 de `docs/PRODUCTO_ESTADO.md`: contrato de aceptar/rechazar
para convertir **medidas reales del operador** (posiciones de anclas + plano) o
el registro manual de `tools/scan-room` en el JSON que consume
`Indoor-UWB/product/lazarillo.py`. Sin este paso, la salida SOLO REVISIÓN del
escaneo podía acabar en configuración sin ninguna verificación independiente.

**Etiqueta de evidencia:** toda config generada lleva
`evidence: MEASURED_GEOMETRY_NOT_INSTALLATION`: geometría medida por el
operador, **NO verificada en hardware ni en una instalación real**. Los
umbrales geométricos de abajo son heurísticos de contrato (SUPUESTO
documentado, ajustable por flags), no validación de precisión. El instalador no
abre sockets, no toca firmware, no instala servicios y no escribe fuera de
`--out` (servicio vivo, seguridad y despliegue son brechas 2 y 3).

## Comandos

```bash
# Validar una config existente contra el contrato (exit 0 acepta, 2 rechaza):
python3 Indoor-UWB/installer/installer.py validate CONFIG.json

# Generar desde medidas directas (anclas + plano + controles independientes):
python3 Indoor-UWB/installer/installer.py build \
  --anchors anchors.json --plan plan.json --controls controls.json \
  --frame-id casa-planta0 --solver ../modules/csi/fusion/range-constraint/target/debug/lazarillo_refine \
  --out config.json

# Registrar desde escaneo (anchors-review-only.json o scan-review-*.json de
# scan-room) con escala MEDIDA y control independiente obligatorios:
python3 Indoor-UWB/installer/installer.py import-scan anchors-review-only.json \
  --baseline 1:2:4.02 --control 3:6:3.61 \
  --plan plan.json --frame-id casa-planta0 --solver <ruta> --out config.json
```

Formatos de entrada: `anchors.json` = `{"1": [x,y,z], ...}` o lista
`[{"id","x","y","z"}]`; `plan.json` = plan compartido `zones_plan`
(version 1, metros, polígonos simples); `controls.json` =
`[{"pair": ["A","B"], "measured_m": M}, ...]`. Tests:
`python3 -m unittest discover -s Indoor-UWB/installer -p 'test_*.py'`
(24 tests, datos sintéticos: prueban el contrato, no precisión).

## Contrato de aceptar/rechazar

Rechaza (exit 2, motivo por stderr) si cualquiera falla:

- **Cabecera/versión:** `schema == lazarillo/product/1`, `units == m`,
  `network == DISABLED`, `imu_enabled == false`, `frame_id` no vacío
  `[A-Za-z0-9_-]`, `max_age_ms` entero 1..60000, `csi_max_age_ms`
  opcional 1..60000 (default 2000), `solver_timeout_s` opcional 0<t<=60
  (default 2), `evidence` una etiqueta honesta conocida. Claves desconocidas se rechazan (guardia contra erratas).
- **Anclas:** 4..64 (multilateración 3D exige >= 4 no coplanares), ids
  `[A-Za-z0-9_-]`, coordenadas finitas |x|,|y| <= 200 m, 0 <= z <= 10 m
  (altura de centro de antena, mismo rango que scan-room).
- **Geometría (heurística, NO precisión):** par mínimo >= 0.30 m; triángulo XY
  máximo >= 0.25 m² (rechaza proyección colineal); span de alturas >= 0.30 m
  (rechaza anclas a la misma altura); volumen máximo de tetraedro >= 0.01 m³
  (rechaza anclas casi coplanares INCLUSO en un plano inclinado, que span z y
  triángulo XY no detectan: con anclas coplanares la z no es resoluble,
  lección del TFG). El volumen se aproxima en O(n²) (par más lejano + punto de
  máxima área + punto de máxima altura): es cota inferior del máximo real.
- **Plano:** validado con el MISMO `mqtt/zones_plan.validate_plan` que usa la
  entrada de producto (no se reimplementa). `zone_nodes` solo a zonas
  existentes; `udp_sources` solo nodos mapeados y solo loopback en config
  offline (el direccionamiento vivo pertenece a la brecha 2).
- **Controles independientes (obligatorios):** `build` exige >= 1 distancia
  medida entre anclas y compara con la geometría: residuo > tolerancia
  (0.05 m por defecto, `--tolerance-m`) rechaza. `build` compara en 3D (recta
  entre centros de antena); `import-scan` compara en horizontal (la cinta mide
  en planta y las alturas de antena ya son medidas directas).
- **Escala desde escaneo:** `--baseline A:B:M` medido obligatorio; la escala
  `M / distancia_escaneo` debe caer en [0.2, 5] y se aplica SOLO a x,y (z son
  alturas medidas). Exige >= 1 `--control` de un par DISTINTO al del baseline:
  un solo baseline no detecta deriva del escaneo.
- **Solver:** ruta relativa (no absoluta) que debe existir desde el directorio
  de la config.
- **Provenance:** OBLIGATORIA con `evidence: MEASURED_GEOMETRY_NOT_INSTALLATION`
  (sin ella la config se trata como revisión, no como medida). Registra
  instalador/versión, fecha UTC, origen (`measured-build` |
  `scan-review-import`), escala y residuos de control. `validate` vuelve a
  comprobar los controles contra `anchors_m`: control con ancla desconocida,
  par mal formado, residuo fuera de tolerancia o provenance desactualizada tras
  una edición manual RECHAZAN: ninguna geometría pasa de "revisión" a
  "configuración" en silencio.

## Guía de medida (operador)

1. Fija el marco: elige origen y ejes de planta; `frame_id` único por espacio.
2. Mide cada ancla: proyección en planta (x,y) y altura del CENTRO DE ANTENA
   sobre el suelo (z), en metros. Identifica físicamente cada ID de ancla.
3. Mide >= 2 distancias de control entre pares de anclas distintos, con cinta o
   láser, independientes entre sí.
4. Si usas scan-room: registra las anclas en el visor, exporta
   `anchors-review-only.json` y usa `import-scan` con un baseline medido y un
   control independiente. El JSON del visor sigue siendo SOLO REVISIÓN hasta
   que el instalador lo acepta; una escala aceptada tampoco corrige deriva,
   tilt ni huecos del escaneo (ver README de scan-room).
5. Valida la config final con `validate` antes de usarla en la entrada
   offline. Aceptada != instalada: sigue sin haber evidencia en hardware.

Lo que NO hace este carril (otras brechas): servicio vivo MQTT/UDP, seguridad
de broker, despliegue, comisión de HA, política de alarmas, tuning.
