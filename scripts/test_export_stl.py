#!/usr/bin/env python3
"""Tests del exportador STL con cubos sinteticos. No necesitan OpenSCAD."""
import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_stl as E


CUBE_FACES = (
    (0, 2, 1),
    (0, 3, 2),
    (4, 5, 6),
    (4, 6, 7),
    (0, 1, 5),
    (0, 5, 4),
    (1, 2, 6),
    (1, 6, 5),
    (2, 3, 7),
    (2, 7, 6),
    (3, 0, 4),
    (3, 4, 7),
)


def cube_vertices(dims=(10.0, 20.0, 30.0)):
    x, y, z = dims
    return [
        (0.0, 0.0, 0.0),
        (x, 0.0, 0.0),
        (x, y, 0.0),
        (0.0, y, 0.0),
        (0.0, 0.0, z),
        (x, 0.0, z),
        (x, y, z),
        (0.0, y, z),
    ]


def cube_triangles(dims=(10.0, 20.0, 30.0)):
    vertices = cube_vertices(dims)
    return [tuple(c for index in face for c in vertices[index]) for face in CUBE_FACES]


def write_binary_stl(path, triangles):
    with open(path, "wb") as handle:
        handle.write(b"test cube".ljust(80, b"\0"))
        handle.write(struct.pack("<I", len(triangles)))
        for tri in triangles:
            handle.write(struct.pack("<12fH", 0, 0, 0, *tri, 0))
    return str(path)


def write_ascii_stl(path, triangles):
    lines = ["solid test"]
    for tri in triangles:
        lines.append("facet normal 0 0 0")
        lines.append("outer loop")
        for index in range(3):
            lines.append(
                "vertex %f %f %f" % tuple(tri[index * 3 : index * 3 + 3])
            )
        lines.append("endloop")
        lines.append("endfacet")
    lines.append("endsolid test")
    Path(path).write_text("\n".join(lines) + "\n", encoding="ascii")
    return str(path)


def model(dims, tolerance=0.5):
    return {
        "id": "cube",
        "scad": None,
        "defines": {},
        "expected_bbox_mm": list(dims),
        "bbox_tolerance_mm": tolerance,
    }


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_binary_cube(self):
        path = write_binary_stl(self.dir / "cube.stl", cube_triangles((10, 20, 30)))
        triangles, mode = E.read_stl(path)
        self.assertEqual(mode, "binary")
        self.assertEqual(len(triangles), 12)
        stats = E.geometry_stats(triangles)
        self.assertEqual(stats["bbox_mm"], [10.0, 20.0, 30.0])
        self.assertAlmostEqual(stats["volume_mm3"], 6000.0, places=1)
        self.assertEqual(stats["boundary_edges"], 0)
        self.assertEqual(stats["nonmanifold_edges"], 0)

    def test_ascii_cube(self):
        path = write_ascii_stl(self.dir / "cube.stl", cube_triangles((10, 20, 30)))
        triangles, mode = E.read_stl(path)
        self.assertEqual(mode, "ascii")
        self.assertEqual(len(triangles), 12)
        stats = E.geometry_stats(triangles)
        self.assertEqual(stats["bbox_mm"], [10.0, 20.0, 30.0])

    def test_empty_file_rejected(self):
        path = self.dir / "empty.stl"
        path.write_bytes(b"")
        with self.assertRaises(E.ExportError):
            E.read_stl(path)


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_expected_bbox_pass(self):
        path = write_binary_stl(self.dir / "cube.stl", cube_triangles((36, 28, 9.5)))
        report = E.check_stl(path, model((36, 28, 9.5)))
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["stats"]["bbox_mm"], [36.0, 28.0, 9.5])

    def test_expected_bbox_fail(self):
        path = write_binary_stl(self.dir / "cube.stl", cube_triangles((10, 20, 30)))
        report = E.check_stl(path, model((36, 28, 9.5)))
        self.assertTrue(any("bbox" in error for error in report["errors"]))

    def test_open_mesh_fails_manifold(self):
        tri = cube_triangles((10, 20, 30))[0]
        path = write_binary_stl(self.dir / "open.stl", [tri])
        report = E.check_stl(path, model((10, 20, 30)))
        self.assertTrue(any("borde" in error for error in report["errors"]))

    def test_skip_manifold(self):
        tri = cube_triangles((10, 20, 30))[0]
        path = write_binary_stl(self.dir / "open.stl", [tri])
        report = E.check_stl(path, model((10, 20, 30)), skip_manifold=True)
        self.assertFalse(any("borde" in error for error in report["errors"]))
        self.assertTrue(any("volumen" in error for error in report["errors"]))


class ManifestTests(unittest.TestCase):
    def test_manifest_models_exist(self):
        manifest, models = E.load_manifest(E.DEFAULT_MANIFEST)
        self.assertEqual(manifest["version"], "0.1.0")
        self.assertGreaterEqual(len(models), 10)
        ids = [item["id"] for item in models]
        self.assertEqual(len(ids), len(set(ids)))
        for item in models:
            self.assertTrue(item["scad"].is_file(), item["scad"])

    def test_list_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = E.main(["list"])
        self.assertEqual(code, 0)
        self.assertIn("tag_slim_case", out.getvalue())

    def test_missing_openscad_fails_clear(self):
        missing = str(Path(tempfile.gettempdir()) / "no-existe-openscad-xyz")
        with self.assertRaises(E.ExportError):
            E.find_openscad(missing)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = E.main(
                [
                    "export",
                    "--only",
                    "tag_slim_case",
                    "--openscad",
                    missing,
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("no existe", err.getvalue())

    def test_invalid_version_rejected(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = E.main(
                [
                    "check",
                    "--only",
                    "tag_slim_case",
                    "--version",
                    "../fuera",
                    "--allow-missing",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("version", err.getvalue())

    def test_check_existing_cube(self):
        manifest, models = E.load_manifest(E.DEFAULT_MANIFEST)
        target = next(item for item in models if item["id"] == "tag_slim_case")
        with tempfile.TemporaryDirectory() as tmp:
            path = E.output_path(tmp, "tag_slim_case", "0.1.0")
            write_binary_stl(path, cube_triangles(tuple(target["expected_bbox_mm"])))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = E.main(
                    [
                        "check",
                        "--only",
                        "tag_slim_case",
                        "--outdir",
                        tmp,
                        "--version",
                        "0.1.0",
                    ]
                )
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("[PASS] tag_slim_case", out.getvalue())


class ResultManifestTests(unittest.TestCase):
    def test_sha256_and_output_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.bin"
            path.write_bytes(b"hola")
            self.assertEqual(
                E.sha256(path),
                "b221d9dbb083a7f33428d7c2a3c3198ae925614d70210e28716ccaa7cd4ddb79",
            )
            self.assertEqual(
                E.output_path(tmp, "tag_slim_case", "0.1.0").name,
                "tag_slim_case_v0.1.0.stl",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
