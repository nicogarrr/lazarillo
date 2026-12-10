#!/usr/bin/env python3
"""Exporta los modelos OpenSCAD del kit a STL y comprueba geometria basica.

No instala OpenSCAD ni imprime nada. Si OpenSCAD no esta disponible, `export`
falla con un mensaje claro (codigo 2); `check` si funciona sin OpenSCAD sobre
STL ya exportados. Las comprobaciones (bbox esperada, manifold, volumen) son
aritmeticas sobre el STL: no son una validacion de impresion, ajuste ni IP67.

Uso:
  python scripts/export_stl.py list
  python scripts/export_stl.py export [--only ID] [--version 0.1.0]
  python scripts/export_stl.py check [--version 0.1.0]

Codigos: 0 OK, 1 geometria/export fallido, 2 OpenSCAD/uso/manifiesto.
Solo stdlib (Python 3.8+).
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "hardware" / "cad" / "export_manifest.json"
DEFAULT_OUTDIR = ROOT / "hardware" / "cad" / "exports"
OPENSCAD_URL = "https://openscad.org/downloads.html"


class ExportError(Exception):
    pass


def load_manifest(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ExportError("no se puede leer el manifiesto %s: %s" % (path, exc))
    except ValueError as exc:
        raise ExportError("manifiesto JSON invalido: %s" % exc)
    if not isinstance(data, dict) or data.get("schema") != "lazarillo/cad-exports/1":
        raise ExportError("manifiesto con schema 'lazarillo/cad-exports/1' requerido")
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise ExportError("manifiesto sin lista 'models' no vacia")
    seen = set()
    out = []
    for item in models:
        if not isinstance(item, dict):
            raise ExportError("modelo no es objeto: %r" % (item,))
        model_id = item.get("id")
        scad = item.get("scad")
        if not isinstance(model_id, str) or not model_id:
            raise ExportError("modelo con id invalido")
        if model_id in seen:
            raise ExportError("id de modelo duplicado: %s" % model_id)
        seen.add(model_id)
        if not isinstance(scad, str) or not scad:
            raise ExportError("modelo %s sin scad" % model_id)
        scad_path = ROOT / "hardware" / "cad" / scad
        if not scad_path.is_file():
            raise ExportError("modelo %s: no existe %s" % (model_id, scad_path))
        defines = item.get("defines") or {}
        if not isinstance(defines, dict):
            raise ExportError("modelo %s: defines debe ser objeto" % model_id)
        expected = item.get("expected_bbox_mm")
        if expected is not None:
            if (
                not isinstance(expected, list)
                or len(expected) != 3
                or any(not _is_number(v) or v <= 0 for v in expected)
            ):
                raise ExportError(
                    "modelo %s: expected_bbox_mm debe ser 3 positivos" % model_id
                )
        out.append(
            {
                "id": model_id,
                "scad": scad_path,
                "defines": defines,
                "expected_bbox_mm": expected,
                "bbox_tolerance_mm": float(item.get("bbox_tolerance_mm", 0.6)),
                "note": item.get("note", ""),
            }
        )
    return data, out


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def find_openscad(explicit=None):
    candidates = []
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise ExportError(
                "--openscad no existe o no es un fichero: %s. No se ha exportado nada."
                % path
            )
        return path
    env = os.environ.get("OPENSCAD")
    if env:
        path = Path(env)
        if not path.is_file():
            raise ExportError(
                "OPENSCAD=%s no existe o no es un fichero. No se ha exportado nada."
                % path
            )
        return path
    for name in ("openscad", "openscad.exe", "openscad.com", "OpenSCAD"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    candidates.extend(
        [
            Path(r"C:\Program Files\OpenSCAD\openscad.exe"),
            Path(r"C:\Program Files\OpenSCAD\openscad.com"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "OpenSCAD" / "openscad.exe",
            Path("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD"),
            Path("/usr/bin/openscad"),
            Path("/usr/local/bin/openscad"),
        ]
    )
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    raise ExportError(
        "OpenSCAD no encontrado. Instala OpenSCAD (%s), anade openscad al PATH "
        "o pasa --openscad /ruta/openscad (o OPENSCAD). No se ha exportado nada."
        % OPENSCAD_URL
    )


def openscad_version(exe):
    for flags in (["--version"], ["-v"]):
        try:
            proc = subprocess.run(
                [str(exe)] + flags,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        text = (proc.stdout or "") + (proc.stderr or "")
        text = text.strip()
        if text:
            return text.splitlines()[0]
    return "desconocida"


def _define_arg(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def render_stl(exe, model, out_path, timeout_s):
    args = [str(exe), "-o", str(out_path)]
    for key, value in model["defines"].items():
        args.extend(["-D", "%s=%s" % (key, _define_arg(value))])
    args.append(str(model["scad"]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            args,
            cwd=str(model["scad"].parent),
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        raise ExportError(
            "OpenSCAD agoto %d s renderizando %s" % (timeout_s, model["id"])
        )
    except OSError as exc:
        raise ExportError("no se pudo ejecutar OpenSCAD: %s" % exc)
    if proc.returncode != 0:
        detail = ((proc.stderr or "") + (proc.stdout or "")).strip()
        raise ExportError(
            "OpenSCAD fallo con %s en %s: %s"
            % (proc.returncode, model["id"], detail[-1200:] or "sin salida")
        )
    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise ExportError("OpenSCAD no creo %s" % out_path)


def read_stl(path):
    data = Path(path).read_bytes()
    if len(data) < 15:
        raise ExportError("STL demasiado pequeno: %d bytes" % len(data))
    if len(data) > 200 * 1024 * 1024:
        raise ExportError("STL > 200 MB; reduce la malla antes de validar")
    triangles = []
    mode = "ascii"
    if len(data) >= 84:
        count = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * count == len(data) and count > 0:
            mode = "binary"
            if count > 500_000:
                raise ExportError("STL con %d triangulos; maximo 500k" % count)
            for index in range(count):
                offset = 84 + index * 50
                values = struct.unpack_from("<12f", data, offset)
                triangles.append(tuple(float(v) for v in values[3:12]))
    if mode == "ascii":
        text = data.decode("ascii", errors="replace")
        vertices = []
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) == 4 and parts[0].lower() == "vertex":
                try:
                    vertices.append(tuple(float(v) for v in parts[1:]))
                except ValueError:
                    raise ExportError("STL ASCII con vertex no numerico")
        if not vertices:
            raise ExportError("STL sin triangulos (ni binario ni ASCII valido)")
        if len(vertices) % 3:
            raise ExportError("STL ASCII con vertices incompletos")
        triangles = [
            tuple(coord for vertex in vertices[i : i + 3] for coord in vertex)
            for i in range(0, len(vertices), 3)
        ]
    if not triangles:
        raise ExportError("STL sin triangulos")
    if any(not math.isfinite(v) for tri in triangles for v in tri):
        raise ExportError("STL con coordenadas no finitas")
    return triangles, mode


def geometry_stats(triangles):
    mins = [float("inf")] * 3
    maxs = [float("-inf")] * 3
    volume6 = 0.0
    degenerate = 0
    edge_counts = {}
    directed = {}
    for tri in triangles:
        v0 = tri[0:3]
        v1 = tri[3:6]
        v2 = tri[6:9]
        for point in (v0, v1, v2):
            for axis in range(3):
                mins[axis] = min(mins[axis], point[axis])
                maxs[axis] = max(maxs[axis], point[axis])
        ax = v1[0] - v0[0]
        ay = v1[1] - v0[1]
        az = v1[2] - v0[2]
        bx = v2[0] - v0[0]
        by = v2[1] - v0[1]
        bz = v2[2] - v0[2]
        cx = ay * bz - az * by
        cy = az * bx - ax * bz
        cz = ax * by - ay * bx
        area2 = math.sqrt(cx * cx + cy * cy + cz * cz)
        if area2 < 1e-9:
            degenerate += 1
        volume6 += (
            v0[0] * (v1[1] * v2[2] - v1[2] * v2[1])
            - v0[1] * (v1[0] * v2[2] - v1[2] * v2[0])
            + v0[2] * (v1[0] * v2[1] - v1[1] * v2[0])
        )
        keys = [
            tuple(round(c, 3) for c in v0),
            tuple(round(c, 3) for c in v1),
            tuple(round(c, 3) for c in v2),
        ]
        for a, b in ((keys[0], keys[1]), (keys[1], keys[2]), (keys[2], keys[0])):
            edge = (a, b) if a <= b else (b, a)
            edge_counts[edge] = edge_counts.get(edge, 0) + 1
            directed[(a, b)] = directed.get((a, b), 0) + 1
    dims = [maxs[i] - mins[i] for i in range(3)]
    boundary = sum(1 for count in edge_counts.values() if count == 1)
    nonmanifold = sum(1 for count in edge_counts.values() if count > 2)
    bad_orientation = 0
    for (a, b), count in directed.items():
        if directed.get((b, a), 0) != count:
            bad_orientation += 1
    return {
        "triangles": len(triangles),
        "mode": None,
        "bbox_min_mm": [round(v, 4) for v in mins],
        "bbox_max_mm": [round(v, 4) for v in maxs],
        "bbox_mm": [round(v, 4) for v in dims],
        "volume_mm3": round(abs(volume6) / 6.0, 3),
        "boundary_edges": boundary,
        "nonmanifold_edges": nonmanifold,
        "bad_orientation_edges": bad_orientation,
        "degenerate_triangles": degenerate,
    }


def check_stl(path, model, skip_manifold=False, strict=False):
    report = {
        "id": model["id"],
        "path": str(path),
        "errors": [],
        "warnings": [],
        "stats": {},
    }
    if not Path(path).is_file():
        report["errors"].append("no existe %s" % path)
        return report
    try:
        triangles, mode = read_stl(path)
    except ExportError as exc:
        report["errors"].append(str(exc))
        return report
    stats = geometry_stats(triangles)
    stats["mode"] = mode
    report["stats"] = stats
    if stats["triangles"] <= 0:
        report["errors"].append("sin triangulos")
    if any(v <= 0.1 for v in stats["bbox_mm"]):
        report["errors"].append("bbox con dimension <= 0.1 mm")
    if max(stats["bbox_mm"]) > 2000.0:
        report["errors"].append("bbox > 2000 mm; revisa unidades o parte")
    if stats["volume_mm3"] < 0.01:
        report["errors"].append("volumen ~0; malla vacia o abierta")
    if not skip_manifold:
        if stats["boundary_edges"]:
            report["errors"].append(
                "%d arista(s) de borde: la malla no es cerrada"
                % stats["boundary_edges"]
            )
        if stats["nonmanifold_edges"]:
            report["errors"].append(
                "%d arista(s) no manifold" % stats["nonmanifold_edges"]
            )
    if stats["bad_orientation_edges"]:
        report["warnings"].append(
            "%d arista(s) con orientacion inconsistente" % stats["bad_orientation_edges"]
        )
    if stats["degenerate_triangles"]:
        fraction = stats["degenerate_triangles"] / float(stats["triangles"])
        report["warnings"].append(
            "%d triangulo(s) degenerados (%.1f%%)"
            % (stats["degenerate_triangles"], 100.0 * fraction)
        )
    expected = model.get("expected_bbox_mm")
    if expected:
        tolerance = model.get("bbox_tolerance_mm", 0.6)
        for axis, (got, want) in enumerate(zip(stats["bbox_mm"], expected)):
            if abs(got - want) > tolerance:
                report["errors"].append(
                    "bbox eje %s: %.3f mm != %.3f mm (tol %.2f)"
                    % ("XYZ"[axis], got, want, tolerance)
                )
    if strict:
        report["errors"].extend(report["warnings"])
        report["warnings"] = []
    return report


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def output_path(outdir, model_id, version):
    return Path(outdir) / ("%s_v%s.stl" % (model_id, version))


def validate_version(version):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", version or ""):
        raise ExportError("--version solo admite letras, digitos, punto, _ y -")


def select_models(models, only):
    if not only:
        return models
    wanted = set(only)
    known = {model["id"] for model in models}
    missing = wanted - known
    if missing:
        raise ExportError("--only desconocido: %s" % ", ".join(sorted(missing)))
    return [model for model in models if model["id"] in wanted]


def cmd_list(args):
    manifest, models = load_manifest(args.manifest)
    print("manifiesto: %s" % args.manifest)
    print("version: %s" % manifest.get("version", "?"))
    for model in models:
        bbox = model.get("expected_bbox_mm")
        bbox_text = "sin bbox esperada" if not bbox else "x".join("%g" % v for v in bbox)
        print(
            "  %-22s %-28s %-18s %s"
            % (
                model["id"],
                Path(model["scad"]).relative_to(ROOT).as_posix(),
                bbox_text,
                json.dumps(model["defines"], sort_keys=True),
            )
        )
    print("%d modelo(s). Nada se ha renderizado ni impreso." % len(models))
    return 0


def cmd_export(args):
    validate_version(args.version)
    _, models = load_manifest(args.manifest)
    models = select_models(models, args.only)
    outdir = Path(args.outdir)
    if not outdir.is_absolute():
        outdir = (ROOT / outdir).resolve()
    exe = find_openscad(args.openscad)
    version = openscad_version(exe)
    print("OpenSCAD: %s (%s)" % (exe, version))
    print("salida: %s" % outdir)
    results = []
    failed = 0
    for model in models:
        target = output_path(outdir, model["id"], args.version)
        print("== %s -> %s" % (model["id"], target))
        item = {"id": model["id"], "stl": str(target)}
        try:
            render_stl(exe, model, target, args.timeout_s)
            check = check_stl(
                target, model, skip_manifold=args.skip_manifold, strict=args.strict
            )
            item.update(
                {
                    "sha256": sha256(target),
                    "bytes": target.stat().st_size,
                    "ok": not check["errors"],
                    "errors": check["errors"],
                    "warnings": check["warnings"],
                    "stats": check["stats"],
                }
            )
            for error in check["errors"]:
                print("  FAIL %s" % error)
            for warning in check["warnings"]:
                print("  WARN %s" % warning)
            if check["errors"]:
                failed += 1
            else:
                print("  PASS")
        except ExportError as exc:
            item.update({"ok": False, "errors": [str(exc)]})
            failed += 1
            print("  FAIL %s" % exc)
        results.append(item)
    manifest_out = outdir / ("manifest_v%s.json" % args.version)
    payload = {
        "schema": "lazarillo/cad-exports-result/1",
        "version": args.version,
        "openscad": {"path": str(exe), "version": version},
        "generated_at_utc": datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
        "models": results,
    }
    try:
        outdir.mkdir(parents=True, exist_ok=True)
        manifest_out.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise ExportError("no se puede escribir el manifiesto %s: %s" % (manifest_out, exc))
    print("manifiesto de resultados: %s" % manifest_out)
    print(
        "RESULTADO: %s (%d/%d modelos con error)"
        % ("FAIL" if failed else "PASS", failed, len(results))
    )
    return 1 if failed else 0


def cmd_check(args):
    validate_version(args.version)
    _, models = load_manifest(args.manifest)
    models = select_models(models, args.only)
    outdir = Path(args.outdir)
    if not outdir.is_absolute():
        outdir = (ROOT / outdir).resolve()
    failed = 0
    checked = 0
    for model in models:
        target = output_path(outdir, model["id"], args.version)
        if not target.is_file():
            if args.allow_missing:
                print("SKIP %s (falta %s)" % (model["id"], target))
                continue
            print("FAIL %s: falta %s (exporta primero)" % (model["id"], target))
            failed += 1
            continue
        checked += 1
        report = check_stl(
            target, model, skip_manifold=args.skip_manifold, strict=args.strict
        )
        print(
            "[%s] %s %s"
            % (
                "PASS" if not report["errors"] else "FAIL",
                report["id"],
                report["stats"].get("bbox_mm"),
            )
        )
        for error in report["errors"]:
            print("  FAIL %s" % error)
        for warning in report["warnings"]:
            print("  WARN %s" % warning)
        if report["errors"]:
            failed += 1
    print(
        "RESULTADO: %s (%d/%d STL revisados)"
        % ("FAIL" if failed else "PASS", checked, len(models))
    )
    return 1 if failed else 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Exporta modelos OpenSCAD a STL y valida geometria basica."
    )
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help="lista modelos del manifiesto")
    listing.set_defaults(func=cmd_list)

    for name, func, help_text in (
        ("export", cmd_export, "renderiza y valida todos los STL"),
        ("check", cmd_check, "valida STL ya exportados"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--only", action="append", default=[], metavar="ID")
        cmd.add_argument("--version", default="0.1.0")
        cmd.add_argument("--outdir", default=str(DEFAULT_OUTDIR))
        cmd.add_argument("--openscad", metavar="PATH")
        cmd.add_argument("--timeout-s", type=int, default=300)
        cmd.add_argument("--skip-manifold", action="store_true")
        cmd.add_argument("--strict", action="store_true")
        cmd.add_argument("--allow-missing", action="store_true")
        cmd.set_defaults(func=func)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ExportError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
