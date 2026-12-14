"""Adaptador opcional para Blender en segundo plano. No requiere complementos.

La validación del modelo y las bandas de color son Python puro: se pueden
probar en el host sin Blender (``bpy`` solo hace falta para guardar la
escena). Un modelo incoherente se rechaza antes de tocar la escena, para
no pintar como «sin solución» una celda válida ni colorear por RMSE una
celda sin ninguna solución aceptada.
"""
import hashlib
import json
import math
import os
from numbers import Real
from pathlib import Path
import re
import sys
import tempfile

try:
    import bpy
    from mathutils import Vector
except ImportError:  # Host sin Blender: solo validación y bandas.
    bpy = None
    Vector = None

# Probado en Blender 4.3.2 (houses/README.md); versiones anteriores no
# están verificadas y se rechazan en vez de fallar a mitad de escena.
MIN_BLENDER = (4, 3, 0)

# Límites de dibujo, no umbrales de aceptación del sistema.
BANDS = ((.10, "137877", "< 10 cm"), (.15, "40b89b", "10 a < 15 cm"),
         (.20, "eead48", "15 a < 20 cm"), (float("inf"), "e56754", "20 cm o más"),
         (None, "4a5673", "Sin solución 3D"))


def rgb(code):
    if not isinstance(code, str) or not re.fullmatch(r"[0-9a-fA-F]{6}", code):
        raise ValueError(f"Color hexadecimal inválido: {code!r}")
    return tuple((v / 255) ** 2.2 for v in bytes.fromhex(code)) + (1,)


def band_for(error):
    """Banda de color de un RMSE vertical; ``None`` es «sin solución»."""
    if error is None:
        return BANDS[-1]
    _finite(error, "rmse_z_m")
    if error < 0:
        raise ValueError("rmse_z_m no puede ser negativo")
    return next(band for band in BANDS[:-1] if error < band[0])


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, Real) \
            or not math.isfinite(value):
        raise ValueError(f"{name} debe ser un número finito: {value!r}")
    return float(value)


def _point(value, name, size):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(f"{name} debe tener {size} coordenadas: {value!r}")
    return tuple(_finite(v, name) for v in value)


def _count(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} debe ser un entero >= 0: {value!r}")
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} debe ser texto no vacío: {value!r}")
    return value


def _items(value, name, allow_empty=False):
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValueError(f"{name} debe ser una lista{' vacía o no' if allow_empty else ' no vacía'}")
    return value


def validate_model(m):
    """Rechaza modelos que la escena pintaría de forma engañosa o corrupta.

    Invariante central, el mismo del túnel: ``rmse_z_m`` existe si y solo
    si hay al menos una solución aceptada (``valid > 0``), y es finito.
    """
    if not isinstance(m, dict):
        raise ValueError("El modelo debe ser un diccionario")
    if m.get("source") != "SIMULADO":
        raise ValueError("La escena solo representa modelos SIMULADO")
    _text(m.get("layout"), "layout")
    _text(m.get("solver"), "solver")
    _count(m.get("seed"), "seed")
    if _finite(m.get("rate_hz"), "rate_hz") <= 0:
        raise ValueError("rate_hz debe ser positivo")
    _finite(m.get("z_m"), "z_m")
    if _finite(m.get("sigma_los_m"), "sigma_los_m") < 0:
        raise ValueError("sigma_los_m no puede ser negativo")
    x0, y0, x1, y1 = _point(m.get("bounds"), "bounds", 4)
    if not (x1 > x0 and y1 > y0):
        raise ValueError("bounds debe cumplir x1 > x0 e y1 > y0")
    dx, dy = _point(m.get("cell_size_m"), "cell_size_m", 2)
    # La celda se dibuja con un hueco de 0,035 m; por debajo la escala
    # sería cero o negativa y la retícula se invertiría.
    if not (.035 < dx <= x1 - x0 + 1e-9 and .035 < dy <= y1 - y0 + 1e-9):
        raise ValueError("cell_size_m no encaja en bounds")
    for c in _items(m.get("cells"), "cells"):
        if not isinstance(c, dict):
            raise ValueError("Cada celda debe ser un diccionario")
        x, y = _finite(c.get("x"), "cells.x"), _finite(c.get("y"), "cells.y")
        if not (x0 - 1e-9 <= x <= x1 + 1e-9 and y0 - 1e-9 <= y <= y1 + 1e-9):
            raise ValueError("Centro de celda fuera de bounds")
        valid, total = _count(c.get("valid"), "cells.valid"), \
            _count(c.get("total"), "cells.total")
        if total == 0 or valid > total:
            raise ValueError("cells debe cumplir 0 <= valid <= total, total > 0")
        if (c.get("rmse_z_m") is None) != (valid == 0):
            raise ValueError("rmse_z_m existe si y solo si valid > 0")
        if valid:
            band_for(c["rmse_z_m"])
    ids = set()
    for a in _items(m.get("anchors"), "anchors"):
        if not isinstance(a, dict):
            raise ValueError("Cada ancla debe ser un diccionario")
        anchor_id = _text(a.get("id"), "anchors.id")
        if anchor_id in ids:
            raise ValueError(f"Ancla repetida: {anchor_id}")
        ids.add(anchor_id)
        ax, ay, az = _point(a.get("pos"), "anchors.pos", 3)
        if not (x0 - 1e-9 <= ax <= x1 + 1e-9 and y0 - 1e-9 <= ay <= y1 + 1e-9
                and az >= 0):
            raise ValueError("Posición de ancla fuera del piso o bajo el suelo")
        if not isinstance(a.get("active"), bool):
            raise ValueError("anchors.active debe ser booleano")
    for room in _items(m.get("rooms"), "rooms", allow_empty=True):
        if not isinstance(room, list) or len(room) < 3:
            raise ValueError("Cada estancia es un polígono de al menos 3 puntos")
        for p in room:
            _point(p, "rooms[]", 2)
    last_t = None
    for f in _items(m.get("walk"), "walk"):
        if not isinstance(f, dict):
            raise ValueError("Cada muestra del recorrido debe ser un diccionario")
        t = _finite(f.get("t"), "walk.t")
        if t < 0 or (last_t is not None and t < last_t):
            raise ValueError("walk.t debe ser >= 0 y no decrecer")
        last_t = t
        _point(f.get("truth"), "walk.truth", 3)
        if f.get("fix") is not None:
            _point(f["fix"], "walk.fix", 3)
    return m


def model_json(model):
    """El mismo JSON de datos UTF-8 y LF para el archivo y la escena."""
    return json.dumps(model, indent=2, allow_nan=False, ensure_ascii=False) + "\n"


def _attach_model(scene, model):
    # Texto de datos, no un módulo ejecutable. Sin usuario ficticio Blender
    # puede purgar el bloque cuando no hay un editor que lo tenga abierto.
    payload = model_json(model)
    text = bpy.data.texts.new("Lazarillo.modelo.json")
    text.use_module = False
    text.use_fake_user = True
    text.write(payload)
    scene["lazarillo_model_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()


def check_blender_version(version):
    try:
        parsed = tuple(int(v) for v in version)
    except (TypeError, ValueError):
        parsed = ()
    if len(parsed) < 3 or parsed[:3] < MIN_BLENDER:
        raise ValueError(
            f"Se requiere Blender >= {'.'.join(map(str, MIN_BLENDER))} "
            f"(probado en 4.3.2); versión detectada: {version!r}")
    return parsed[:3]


def _publish_scene(staged, out):
    """Publica solo una escena completa sin reemplazar un destino sobrevenido."""
    if staged.is_symlink() or not staged.is_file() or staged.stat().st_size == 0:
        raise OSError("Blender no produjo una escena .blend válida")
    try:
        # Mismo sistema de archivos. A diferencia de rename/replace, link
        # falla si ya hay una entrada en out, incluso un enlace colgante.
        os.link(staged, out)
    except FileExistsError:
        raise ValueError("La ruta .blend ya existe; no se sobrescribe") from None
    except OSError as exc:
        # Sin enlaces físicos no hay una copia alternativa que garantice
        # a la vez publicación completa y exclusividad en todas las plataformas.
        raise OSError(f"No se pudo publicar el .blend mediante enlace físico: {exc}") from exc


def save_scene(m, out):
    if bpy is None or Vector is None:
        raise ValueError("Para guardar la escena ejecuta el script desde Blender")
    validate_model(m)
    out = Path(out)
    if out.suffix != ".blend" or not out.parent.is_dir() \
            or out.exists() or out.is_symlink():
        raise ValueError("Usa una ruta nueva .blend en una carpeta existente")
    if not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv:
        raise ValueError("Ejecuta Blender con -b --factory-startup sin abrir un proyecto")
    check_blender_version(getattr(bpy.app, "version", None))
    # Blender rota incluso un marcador de cero bytes a .blend1 y con
    # ello podría borrar una copia previa del usuario. Solo ve una ruta
    # nueva en una carpeta privada, nunca el destino ni sus copias.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".lazarillo-") as tmp:
        staged = Path(tmp) / "escena.blend"
        _build_and_save(m, staged)
        _publish_scene(staged, out)


def _build_and_save(m, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.name = "SIMULADO · " + m["layout"]
    s.unit_settings.system = "METRIC"
    s.render.engine = "CYCLES"
    s.cycles.samples = 12
    s.cycles.use_denoising = False
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1920, 1080, 100
    s.view_settings.view_transform = "Standard"
    _attach_model(s, m)
    s.world = bpy.data.worlds.new("Fondo")
    s.world.color = rgb("101d2d")[:3]
    x0, y0, x1, y1 = m["bounds"]
    center = Vector(((x0 + x1) / 2, (y0 + y1) / 2, 1.15))
    direction = Vector((5, -14, 18)).normalized()
    rot = (-direction).to_track_quat("-Z", "Y")
    bpy.ops.object.camera_add(location=center + direction * 30 - rot @ Vector((2.8, 0, 0)),
                              rotation=rot.to_euler())
    cam = s.camera = bpy.context.object
    cam.data.type, cam.data.ortho_scale = "ORTHO", 21

    def layer(name):
        s.collection.children.link(bpy.data.collections.new(name))
        view = bpy.context.view_layer
        view.active_layer_collection = view.layer_collection.children[name]

    def style(name, code):
        obj = bpy.context.object
        obj.name = name
        mat = bpy.data.materials.get(code)
        if not mat:
            mat = bpy.data.materials.new(code)
            mat.diffuse_color, mat.use_nodes = rgb(code), True
            nodes = mat.node_tree.nodes
            shader = nodes.new("ShaderNodeEmission")
            shader.inputs["Color"].default_value = rgb(code)
            output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
            mat.node_tree.links.new(shader.outputs[0], output.inputs[0])
        obj.data.materials.append(mat)
        return obj

    def text(body, pos, size, color="f0f7fd"):
        bpy.ops.object.text_add(location=pos, rotation=rot.to_euler())
        label = style(body, color).data
        label.body, label.size = body, size
        return label

    def bar(name, a, b, r, color):
        v = Vector(b) - Vector(a)
        if v.length < 1e-9:  # Puntos repetidos o ancla a ras de suelo.
            return None
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=v.length,
                                           location=Vector(a) + v / 2,
                                           rotation=v.to_track_quat("Z", "Y").to_euler())
        return style(name, color)

    def dot(name, pos, r, color):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, location=pos, radius=r)
        style(name, color)

    layer("Muestras estáticas")
    dx, dy = m["cell_size_m"]
    for c in m["cells"]:
        x, y, error = c["x"], c["y"], c["rmse_z_m"]
        band = band_for(error)
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, y, 0))
        cell = style("Celda · " + band[2], band[1])
        cell.scale = (dx - .035, dy - .035, 1)
        cell["valid"], cell["total"] = c["valid"], c["total"]
        if error is not None:
            cell["rmse_z_m"] = error
        if 0 < c["valid"] < c["total"]:
            dot("Muestras sin solución", (x, y, .025), .065, "f0f7fd")
    layer("Estancias")
    for room in m["rooms"]:
        for a, b in zip(room, room[1:] + room[:1]):
            bar("Estancia", (*a, .05), (*b, .05), .055, "182636")
    layer("Anclas")
    for a in m["anchors"]:
        pos = Vector(a["pos"])
        color = "77eaff" if a["active"] else "ff83ce"
        bar("Altura " + a["id"], (*pos.xy, 0), pos, .025, "536a83")
        dot(a["id"], pos, .155, color)
        label = f"{a['id']}  {pos.z:.2f} m" if a["active"] else a["id"] + "  OFF"
        offset = (1.14, 0, .35) if pos.z < 1 else (0, .45, .05)
        badge = pos + rot @ Vector(offset)
        bpy.ops.mesh.primitive_cube_add(size=1, rotation=rot.to_euler(),
                                        location=badge)
        style("Rótulo " + a["id"], "23364c").scale = (1.72, .42, .015)
        text(label, badge + rot @ Vector((0, -.09, .02)), .28, color).align_x = "CENTER"
    layer("Recorrido")
    track = m["walk"]
    for a, b in zip(track, track[1:]):
        bar("Referencia", a["truth"], b["truth"], .032, "ffffff")
    for f in track:
        if f["fix"] is not None:
            dot(f"Fix {f['t']:.1f} s", f["fix"], .07, "342079")

    def at(x, y):
        return cam.location + rot @ Vector((x, y, -30))

    layer("Leyenda")
    text("LAZARILLO   /   SIMULADO", at(-9.8, 4.75), .34, "77eaff")
    text("Altura UWB", at(-9.8, 3.8), .76)
    text(m["layout"] + f"   /   tag a {m['z_m']:.2f} m", at(-9.8, 3.2), .34)
    text("Error vertical (RMSE)", at(-9.8, 2.15), .42)
    for i, (_, color, label) in enumerate(BANDS):
        y = 1.48 - .53 * i
        dot(label, at(-9.64, y + .1), .14, color)
        text(label, at(-9.28, y), .33)
    cells = m["cells"]
    n, total = sum(c["valid"] for c in cells), sum(c["total"] for c in cells)
    text(f"{n} / {total} muestras válidas", at(-9.8, -1.5), .38)
    totals = [c["total"] for c in cells]
    per_cell = (f"{totals[0]} muestras" if min(totals) == max(totals)
                else f"{min(totals)}–{max(totals)} muestras/celda")
    text(f"{len(cells)} celdas de {per_cell}", at(-9.8, -2.02), .30, "b8c6dc")
    if any(0 < c["valid"] < c["total"] for c in cells):
        text("Punto blanco: serie parcial", at(-9.8, -2.42), .30, "b8c6dc")
    text("Anclas activas  /", at(-9.8, -3.1), .32, "77eaff")
    text("OFF", at(-7.45, -3.1), .32, "ff83ce")
    text("Trazo blanco: recorrido", at(-9.8, -3.59), .32)
    fixes = sum(f["fix"] is not None for f in track)
    text(f"Morado: {fixes}/{len(track)} posiciones", at(-9.8, -4.08), .32)
    text("El canal ignora los muros y el recorrido puede atravesarlos.", at(-9.8, -5.1), .32, "b8c6dc")
    text(f"Semilla {m['seed']}  /  {m['solver']}  /  {m['rate_hz']} Hz", at(.6, -5.1), .32, "b8c6dc")
    bpy.ops.object.select_all(action="DESELECT")
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.shading.color_type = "MATERIAL"
            area.spaces.active.shading.light = "FLAT"
            area.spaces.active.overlay.show_overlays = False
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(out), copy=True):
        raise OSError("Blender no pudo guardar la escena")
