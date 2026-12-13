"""Adaptador opcional para Blender en segundo plano. No requiere complementos."""
import sys
import bpy
from mathutils import Vector

# Límites de dibujo, no umbrales de aceptación del sistema.
BANDS = ((.10, "137877", "< 10 cm"), (.15, "40b89b", "10 a < 15 cm"),
         (.20, "eead48", "15 a < 20 cm"), (float("inf"), "e56754", "20 cm o más"),
         (None, "4a5673", "Sin solución 3D"))


def rgb(code):
    return tuple((v / 255) ** 2.2 for v in bytes.fromhex(code)) + (1,)


def save_scene(m, out):
    if not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv:
        raise ValueError("Ejecuta Blender con -b --factory-startup sin abrir un proyecto")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.name = "SIMULADO · " + m["layout"]
    s.unit_settings.system = "METRIC"
    s.render.engine = "CYCLES"
    s.cycles.samples = 12
    s.cycles.use_denoising = False
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1920, 1080, 100
    s.view_settings.view_transform = "Standard"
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
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=v.length,
                                           location=Vector(a) + v / 2,
                                           rotation=v.to_track_quat("Z", "Y").to_euler())
        style(name, color)

    def dot(name, pos, r, color):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, location=pos, radius=r)
        style(name, color)

    layer("Muestras estáticas")
    dx, dy = m["cell_size_m"]
    for c in m["cells"]:
        x, y, error = c["x"], c["y"], c["rmse_z_m"]
        band = next((b for b in BANDS[:-1] if error is not None and error < b[0]), BANDS[-1])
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
    text(f"{len(cells)} celdas de {cells[0]['total']} muestras", at(-9.8, -2.02), .30, "b8c6dc")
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
