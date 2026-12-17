"""Tests host de la escena Blender: sin Blender, con ``bpy`` simulado.

Cubren la lógica pura (bandas y validación del modelo) y el recorrido
completo de ``save_scene`` contra un doble mínimo de bpy/mathutils. No
sustituyen el render real en Blender ni validan hardware alguno.
"""
import ast
import copy
import importlib
import math
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

from houses import escena_blender as escena


def model():
    return dict(
        source="SIMULADO", layout="es_t2_65", seed=17, rate_hz=5, z_m=1.2,
        sigma_los_m=0.10, solver="robust", bounds=[0.0, 0.0, 4.0, 2.0],
        model="Sin efecto de paredes.",
        anchors=[dict(id="A1", pos=[0.4, 0.4, 0.0], active=True),
                 dict(id="A5", pos=[3.6, 1.6, 0.35], active=False)],
        rooms=[[[0, 0], [0, 0], [4, 0], [4, 2], [0, 2]]],
        cell_size_m=[2.0, 2.0],
        cells=[dict(x=1.0, y=1.0, valid=40, total=40, rmse_z_m=0.25),
               dict(x=3.0, y=1.0, valid=0, total=10, rmse_z_m=None),
               dict(x=1.0, y=1.0, valid=3, total=10, rmse_z_m=0.05)],
        walk=[dict(t=0.0, truth=[1, 1, 1.2], fix=[1, 1, 1.3]),
              dict(t=0.2, truth=[1, 1, 1.2], fix=None),
              dict(t=0.4, truth=[2, 1, 1.2], fix=[2, 1, 1.1])],
    )


class BandAndValidateTest(unittest.TestCase):
    def test_band_boundaries(self):
        cases = [(0.0, "< 10 cm"), (0.0999, "< 10 cm"), (0.10, "10 a < 15 cm"),
                 (0.15, "15 a < 20 cm"), (0.20, "20 cm o más"),
                 (3.0, "20 cm o más"), (None, "Sin solución 3D")]
        for error, label in cases:
            with self.subTest(error=error):
                self.assertEqual(escena.band_for(error)[2], label)
        for error in (-0.01, math.nan, math.inf, "0.1", True):
            with self.subTest(error=error), self.assertRaises(ValueError):
                escena.band_for(error)

    def test_rgb(self):
        self.assertEqual(escena.rgb("ffffff"), (1.0, 1.0, 1.0, 1))
        for code in ("fff", "gggggg", "", None, 0xFFFFFF):
            with self.subTest(code=code), self.assertRaises(ValueError):
                escena.rgb(code)

    def test_valid_model_passes(self):
        m = model()
        self.assertIs(escena.validate_model(m), m)

    def test_incoherent_models_fail_closed(self):
        mutations = [
            ("fuente no simulada", lambda m: m.update(source="REAL")),
            ("sin celdas", lambda m: m.update(cells=[])),
            ("rmse sin solución", lambda m: m["cells"][1].update(rmse_z_m=0.01)),
            ("solución sin rmse", lambda m: m["cells"][0].update(rmse_z_m=None)),
            ("rmse NaN", lambda m: m["cells"][0].update(rmse_z_m=math.nan)),
            ("rmse infinito", lambda m: m["cells"][0].update(rmse_z_m=math.inf)),
            ("valid > total", lambda m: m["cells"][0].update(valid=41)),
            ("total cero", lambda m: m["cells"][0].update(valid=0, total=0,
                                                          rmse_z_m=None)),
            ("celda fuera", lambda m: m["cells"][0].update(x=9.0)),
            ("ancla repetida", lambda m: m["anchors"][1].update(id="A1")),
            ("ancla bajo suelo", lambda m: m["anchors"][0]["pos"].__setitem__(2, -1)),
            ("fix no finito", lambda m: m["walk"][0].update(fix=[1, math.inf, 1])),
            ("tiempo decreciente", lambda m: m["walk"][1].update(t=-1.0)),
            ("celda diminuta", lambda m: m.update(cell_size_m=[0.03, 2.0])),
            ("bounds invertidos", lambda m: m.update(bounds=[4, 0, 0, 2])),
        ]
        for name, mutate in mutations:
            m = copy.deepcopy(model())
            mutate(m)
            with self.subTest(name=name), self.assertRaises(ValueError):
                escena.validate_model(m)

    def test_sources_parse_and_expose_pure_helpers(self):
        here = Path(__file__).resolve().parent / "houses"
        for name, functions in [
                ("escena_blender.py",
                 {"band_for", "validate_model", "check_blender_version",
                  "save_scene"}),
                ("mapa_uwb.py", {"simulate", "main"})]:
            tree = ast.parse((here / name).read_text(encoding="utf-8"))
            defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
            self.assertTrue(functions <= defined, (name, defined))

    def test_blender_version_guard(self):
        self.assertEqual(escena.check_blender_version((4, 3, 2)), (4, 3, 2))
        self.assertEqual(escena.check_blender_version((5, 0, 0)), (5, 0, 0))
        for version in ((4, 2, 9), (3, 6, 0), None, (), "4.3.2"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                escena.check_blender_version(version)

    def test_publish_is_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "escena.blend"
            staged = Path(d) / "resultado.blend"
            staged.write_bytes(b"escena creada")
            out.write_bytes(b"ajeno")
            with self.assertRaises(ValueError):
                escena._publish_scene(staged, out)
            self.assertEqual(out.read_bytes(), b"ajeno")
            self.assertEqual(staged.read_bytes(), b"escena creada")

    @unittest.skipIf(escena.bpy is not None, "hay Blender real en este host")
    def test_save_without_blender_fails_without_creating_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "escena.blend"
            with self.assertRaises(ValueError):
                escena.save_scene(model(), out)
            self.assertFalse(out.exists())


# --- Doble mínimo de bpy + mathutils -------------------------------------

class FakeVector(tuple):
    def __new__(cls, values=(0, 0, 0)):
        return super().__new__(cls, (float(v) for v in values))

    @property
    def xy(self):
        return self[:2]

    @property
    def z(self):
        return self[2]

    @property
    def length(self):
        return math.sqrt(sum(v * v for v in self))

    def normalized(self):
        return FakeVector(v / self.length for v in self)

    def to_track_quat(self, *_args):
        if self.length == 0:
            raise AssertionError("cuaternión de un vector nulo")
        return FakeQuat()

    def __add__(self, other):
        return FakeVector(a + b for a, b in zip(self, other))

    def __sub__(self, other):
        return FakeVector(a - b for a, b in zip(self, other))

    def __neg__(self):
        return FakeVector(-v for v in self)

    def __mul__(self, k):
        return FakeVector(v * k for v in self)

    __rmul__ = __mul__

    def __truediv__(self, k):
        return FakeVector(v / k for v in self)


class FakeQuat:
    def to_euler(self):
        return (0.0, 0.0, 0.0)

    def __matmul__(self, vector):
        return FakeVector(vector)


class _Bag:
    """Objeto con atributos libres, como las structs de bpy."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def __setitem__(self, key, value):
        self.__dict__[key] = value

    def __getitem__(self, key):
        return self.__dict__[key]


class _Text:
    def __init__(self, name):
        self.name = name
        self.body = ""

    def write(self, text):
        self.body += text


class _Nodes(list):
    def new(self, _kind):
        node = _Bag(type="EMISSION", inputs={"Color": _Bag(default_value=None)},
                    outputs=[object()])
        self.append(node)
        return node


class _Material:
    def __init__(self, name):
        self.name = name
        output = _Bag(type="OUTPUT_MATERIAL", inputs=[object()])
        self.node_tree = _Bag(nodes=_Nodes([output]),
                              links=_Bag(new=lambda *_a: None))


class _Registry:
    def __init__(self, factory):
        self._factory, self._items = factory, {}

    def get(self, name):
        return self._items.get(name)

    def new(self, name):
        return self._items.setdefault(name, self._factory(name))


class _Children(dict):
    def __missing__(self, name):
        return self.setdefault(name, _Bag(name=name))

    def link(self, collection):
        self[collection.name] = collection


class FakeBlender:
    def __init__(self):
        self.objects, self.saved, self.factory_resets = [], [], 0
        scene = _Bag(name="", unit_settings=_Bag(), render=_Bag(), cycles=_Bag(),
                     view_settings=_Bag(), world=None, camera=None,
                     collection=_Bag(children=_Children()))
        self.bpy = types.ModuleType("bpy")
        self.bpy.app = _Bag(background=True, version=(4, 3, 2))
        self.bpy.data = _Bag(filepath="", worlds=_Registry(lambda n: _Bag(name=n)),
                             texts=_Registry(_Text),
                             collections=_Registry(lambda n: _Bag(name=n)),
                             materials=_Registry(_Material))
        self.bpy.context = _Bag(
            scene=scene, object=None,
            view_layer=_Bag(active_layer_collection=None,
                            layer_collection=_Bag(children=_Children())),
            screen=_Bag(areas=[]))
        self.bpy.ops = _Bag(
            wm=_Bag(read_factory_settings=self._factory,
                    save_as_mainfile=self._save),
            object=_Bag(camera_add=lambda **kw: self._add("CAMERA", kw),
                        text_add=lambda **kw: self._add("FONT", kw),
                        select_all=lambda **_kw: {"FINISHED"}),
            mesh=_Bag(primitive_plane_add=lambda **kw: self._add("PLANE", kw),
                      primitive_cylinder_add=lambda **kw: self._add("CYLINDER", kw),
                      primitive_ico_sphere_add=lambda **kw: self._add("SPHERE", kw),
                      primitive_cube_add=lambda **kw: self._add("CUBE", kw)))
        self.mathutils = types.ModuleType("mathutils")
        self.mathutils.Vector = FakeVector

    def _factory(self, **_kw):
        self.factory_resets += 1
        return {"FINISHED"}

    def _save(self, filepath, copy):
        self.saved.append((filepath, copy))
        # Igual que Blender 4.3 con su configuración de fábrica: también
        # rota el destino si era un marcador vacío creado por el exportador.
        path = Path(filepath)
        if path.exists():
            path.replace(Path(filepath + "1"))
        path.write_bytes(b"escena simulada")
        return {"FINISHED"}

    def _add(self, kind, kw):
        obj = _Bag(kind=kind, name="", location=kw.get("location"), scale=None,
                   data=_Bag(materials=[], body=None, size=None), props={})
        obj.__class__ = type("FakeObject", (_Bag,), {
            "__setitem__": lambda self, k, v: self.props.__setitem__(k, v)})
        self.objects.append(obj)
        self.bpy.context.object = obj
        return {"FINISHED"}

    def install(self):
        saved = {name: sys.modules.get(name) for name in ("bpy", "mathutils")}
        sys.modules["bpy"], sys.modules["mathutils"] = self.bpy, self.mathutils
        importlib.reload(escena)
        return saved

    @staticmethod
    def restore(saved):
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        importlib.reload(escena)


class SaveSceneMockTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBlender()
        self.addCleanup(FakeBlender.restore, self.fake.install())
        argv = mock.patch.object(sys, "argv", ["blender", "-b", "--factory-startup"])
        argv.start()
        self.addCleanup(argv.stop)

    def test_save_scene_builds_expected_objects(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "escena.blend"
            escena.save_scene(model(), out)
            self.assertEqual(out.read_bytes(), b"escena simulada")
            self.assertEqual(list(Path(d).iterdir()), [out])
            self.assertEqual(len(self.fake.saved), 1)
            where, copy = self.fake.saved[0]
            self.assertTrue(copy)
            self.assertNotEqual(Path(where), out)
        self.assertEqual(self.fake.factory_resets, 1)
        kinds = [o.kind for o in self.fake.objects]
        # Barras: estancia 4 de 5 (punto repetido fuera), alturas 1 de 2
        # (A1 a ras de suelo) y recorrido 1 de 2 (truth repetido).
        self.assertEqual(kinds.count("CYLINDER"), 6)
        cells = [o for o in self.fake.objects if o.name.startswith("Celda")]
        self.assertEqual([o.data.materials[0].name for o in cells],
                         ["e56754", "4a5673", "137877"])
        self.assertEqual(cells[0].props, {"valid": 40, "total": 40, "rmse_z_m": 0.25})
        self.assertNotIn("rmse_z_m", cells[1].props)
        texts = [o.data.body for o in self.fake.objects if o.kind == "FONT"]
        self.assertIn("43 / 60 muestras válidas", texts)
        self.assertIn("3 celdas de 10–40 muestras/celda", texts)
        self.assertIn("A5  OFF", texts)
        self.assertIn("Morado: 2/3 posiciones", texts)

    def test_existing_backup_is_not_rotated(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "piso.blend"
            backup = out.with_suffix(".blend1")
            backup.write_bytes(b"copia conservada")
            escena.save_scene(model(), out)
            self.assertEqual(backup.read_bytes(), b"copia conservada")
            self.assertEqual(out.read_bytes(), b"escena simulada")
            self.assertCountEqual(Path(d).iterdir(), [out, backup])

    def test_other_writer_wins_during_blender_save(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "piso.blend"

            def race(filepath, copy):
                out.write_bytes(b"otro proyecto")
                return self.fake._save(filepath, copy)

            self.fake.bpy.ops.wm.save_as_mainfile = race
            with self.assertRaises(ValueError):
                escena.save_scene(model(), out)
            self.assertEqual(out.read_bytes(), b"otro proyecto")
            self.assertEqual(list(Path(d).iterdir()), [out])

    def test_partial_missing_or_empty_output_is_never_published(self):
        for state in ("cancelled", "missing", "empty"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as d:
                out = Path(d) / "piso.blend"

                def broken_save(filepath, copy):
                    if state == "cancelled":
                        Path(filepath).write_bytes(b"incompleto")
                        return {"CANCELLED"}
                    if state == "empty":
                        Path(filepath).touch()
                    return {"FINISHED"}

                self.fake.bpy.ops.wm.save_as_mainfile = broken_save
                with self.assertRaises(OSError):
                    escena.save_scene(model(), out)
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_no_hard_link_fails_closed(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(escena.os, "link", side_effect=OSError("no soportado")):
            out = Path(d) / "piso.blend"
            with self.assertRaises(OSError):
                escena.save_scene(model(), out)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_invalid_model_or_existing_out_never_touches_scene(self):
        bad = model()
        bad["cells"][1]["rmse_z_m"] = 0.01  # RMSE sin solución: engañoso.
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "escena.blend"
            with self.assertRaises(ValueError):
                escena.save_scene(bad, out)
            out.write_bytes(b"previo")
            with self.assertRaises(ValueError):
                escena.save_scene(model(), out)
            self.assertEqual(out.read_bytes(), b"previo")
            with self.assertRaises(ValueError):
                escena.save_scene(model(), Path(d) / "sin-carpeta" / "x.blend")
        self.assertEqual(self.fake.factory_resets, 0)
        self.assertEqual(self.fake.saved, [])

    def test_old_blender_and_failed_save_leave_no_placeholder(self):
        self.fake.bpy.app.version = (4, 2, 0)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "escena.blend"
            with self.assertRaises(ValueError):
                escena.save_scene(model(), out)
            self.assertFalse(out.exists())
            self.assertEqual(self.fake.factory_resets, 0)
            self.fake.bpy.app.version = (4, 3, 2)
            self.fake.bpy.ops.wm.save_as_mainfile = lambda **_kw: {"CANCELLED"}
            with self.assertRaises(OSError):
                escena.save_scene(model(), out)
            self.assertFalse(out.exists())

    def test_snapshot_matches_the_model_including_missing_fixes(self):
        import hashlib
        import json

        m = model()
        with tempfile.TemporaryDirectory() as d:
            escena.save_scene(m, Path(d) / "prueba.blend")
        text = self.fake.bpy.data.texts.get("Lazarillo.modelo.json")
        self.assertIsNotNone(text)
        self.assertTrue(text.use_fake_user)
        self.assertFalse(text.use_module)
        self.assertEqual(json.loads(text.body), m)
        self.assertEqual(text.body, json.dumps(m, indent=2, ensure_ascii=False) + "\n")
        scene = self.fake.bpy.context.scene
        self.assertEqual(scene["lazarillo_model_sha256"],
                         hashlib.sha256(text.body.encode("utf-8")).hexdigest())


if __name__ == "__main__":
    unittest.main()
