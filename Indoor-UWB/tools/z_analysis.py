#!/usr/bin/env python3
"""z_analysis.py - metricas honestas de altura (z) y xy para capturas UWB.

Lee un CSV con columnas obligatorias:

    x,y,z,z_true

  x,y,z          posicion estimada por el sistema (m)
  z_true         altura medida con verdad externa (cinta/laser/mocap), m

Opcionales:
  x_true,y_true  verdad horizontal; si no existe, xy se reporta como
                 DISPERSION alrededor del centroide, nunca como exactitud.
  anchor_x,anchor_y,anchor_z [,anchor_id]
                 geometria en formato largo (una fila por ancla); para GDOP
                 con 6 anclas es preferible --geometry/--metadata JSON.
  anchor_<id>_x, anchor_<id>_y, anchor_<id>_z
                 geometria en formato ancho.

Geometria JSON: lista [{"id":1,"x":..,"y":..,"z":..}, ...], objeto con
"anchors"/"geometry.anchors", o la plantilla docs/z_capture_metadata.template.json.

Calcula bias, RMSE, MAE y p95 de |error| para z (siempre) y xy (si hay verdad
xy). Con geometria calcula GDOP vertical/horizontal/total en un punto de
referencia (--gdop-at o la media de x,y y z_true). Una geometria coplanar da
GDOP vertical infinito: es un resultado, no un fallo.

Uso:
  python3 tools/z_analysis.py positions.csv
  python3 tools/z_analysis.py positions.csv --geometry anchors.json
  python3 tools/z_analysis.py positions.csv --metadata meta.json \
      --truth-x 3.9 --truth-y 2.0 --json out.json --md out.md

Codigos de salida: 0 metricas calculadas; 2 entrada invalida (fail-closed).
Sin dependencias fuera de la stdlib.
"""
import argparse
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uwb_geometry  # noqa: E402


class InputError(ValueError):
    """CSV/geometria invalidos: no se inventan metricas."""


def _finite(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def percentile(values, q):
    """Percentil con interpolacion lineal (q en [0,1])."""
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    pos = q * (len(xs) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def metrics(errors):
    """bias, rmse, mae, p95 de |error|, std y n."""
    n = len(errors)
    if not n:
        return None
    mean = sum(errors) / n
    var = sum((e - mean) ** 2 for e in errors) / n
    abs_errors = [abs(e) for e in errors]
    return {
        "n": n,
        "bias": mean,
        "rmse": math.sqrt(sum(e * e for e in errors) / n),
        "mae": sum(abs_errors) / n,
        "p95_abs": percentile(abs_errors, 0.95),
        "std": math.sqrt(var),
    }


def _invert3(m):
    """Inversa de una 3x3 (lista de listas) o None si es singular."""
    a, b, c = m[0]
    d, e, f = m[1]
    g, h, i = m[2]
    A = e * i - f * h
    B = -(d * i - f * g)
    C = d * h - e * g
    det = a * A + b * B + c * C
    if abs(det) < 1e-9:
        return None
    inv = [
        [A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
        [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
        [C / det, -(a * h - b * g) / det, (a * e - b * d) / det],
    ]
    return inv


def gdop(anchors, point):
    """DOP de una geometria en un punto.

    Devuelve dict con vertical/horizontal/total (None = infinito por
    singularidad) y el flag coplanar. H = matriz de vectores unitarios.
    """
    if len(anchors) < 4:
        return {"available": False, "reason": "se necesitan >=4 anclas"}
    H = []
    for a in anchors:
        dx = point[0] - a[0]
        dy = point[1] - a[1]
        dz = point[2] - a[2]
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < 1e-9:
            return {"available": False, "reason": "punto de referencia sobre un ancla"}
        H.append([dx / d, dy / d, dz / d])
    g = [[sum(row[r] * row[c] for row in H) for c in range(3)] for r in range(3)]
    inv = _invert3(g)
    zs = [a[2] for a in anchors]
    coplanar = (max(zs) - min(zs)) < 1e-9
    if inv is None:
        return {
            "available": True,
            "vertical": None,
            "horizontal": None,
            "total": None,
            "coplanar": coplanar,
            "note": "geometria singular: DOP vertical infinito",
        }
    return {
        "available": True,
        "vertical": math.sqrt(max(0.0, inv[2][2])),
        "horizontal": math.sqrt(max(0.0, inv[0][0] + inv[1][1])),
        "total": math.sqrt(max(0.0, inv[0][0] + inv[1][1] + inv[2][2])),
        "coplanar": coplanar,
        "note": "",
    }


def _norm_cols(fieldnames):
    return {name.strip().lower(): name for name in fieldnames or []}


def _get(row, cols, name):
    key = cols.get(name)
    if key is None:
        return None
    return row.get(key)


def _geometry_from_rows(rows, cols):
    """Geometria en formato largo o ancho desde el CSV, si existe."""
    out = {}
    has_long = all(c in cols for c in ("anchor_x", "anchor_y", "anchor_z"))
    has_id = "anchor_id" in cols
    if has_long:
        for r in rows:
            aid = _get(r, cols, "anchor_id") if has_id else 1
            if not has_id:
                aid = 1
            try:
                aid = int(float(aid))
            except (TypeError, ValueError):
                continue
            xyz = [_finite(_get(r, cols, k)) for k in ("anchor_x", "anchor_y", "anchor_z")]
            if any(v is None for v in xyz):
                continue
            if aid in out and out[aid] != tuple(xyz):
                raise InputError(f"ancla {aid}: posicion distinta entre filas del CSV")
            out[aid] = tuple(xyz)
        return [{"id": k, "x": v[0], "y": v[1], "z": v[2]} for k, v in sorted(out.items())]

    # Formato ancho: anchor_<id>_x / _y / _z
    width_ids = set()
    for name in cols:
        for axis in ("x", "y", "z"):
            prefix, _, suffix = name.rpartition("_")
            if suffix == axis and prefix.startswith("anchor_"):
                try:
                    width_ids.add(int(prefix[len("anchor_"):]))
                except ValueError:
                    pass
    if width_ids:
        first = rows[0]
        for aid in sorted(width_ids):
            vals = [_finite(_get(first, cols, f"anchor_{aid}_{axis}")) for axis in ("x", "y", "z")]
            if all(v is not None for v in vals):
                out[aid] = tuple(vals)
        return [{"id": k, "x": v[0], "y": v[1], "z": v[2]} for k, v in sorted(out.items())]
    return None


def load_rows(path):
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            cols = {k.strip().lower(): k for k in (reader.fieldnames or [])}
            rows = list(reader)
    except OSError as e:
        raise InputError(f"no se pudo leer {path}: {e}")
    if not rows:
        raise InputError(f"{path}: CSV sin filas")
    return cols, rows


def analyze(rows, cols, geometry, truth_xy=None, gdop_at=None):
    """Metricas a partir de filas ya leidas (funcion pura, testeable)."""
    required = ["x", "y", "z"]
    missing = [c for c in required if c not in cols]
    z_col = next((c for c in ("z_true", "z_gt", "gt_z", "height_true") if c in cols), None)
    if z_col is None:
        missing.append("z_true")
    if missing:
        raise InputError(f"faltan columnas obligatorias: {missing}")

    used = 0
    dropped = 0
    z_errors = []
    xy_rows = []
    xs, ys, zs = [], [], []
    xy_truth_available = all(c in cols for c in ("x_true", "y_true"))
    if truth_xy is not None:
        xy_truth_available = True
    n_xy_dropped = 0

    for row in rows:
        x = _finite(_get(row, cols, "x"))
        y = _finite(_get(row, cols, "y"))
        z = _finite(_get(row, cols, "z"))
        z_true = _finite(_get(row, cols, z_col))
        if x is None or y is None or z is None or z_true is None:
            dropped += 1
            continue
        used += 1
        xs.append(x)
        ys.append(y)
        zs.append(z_true)
        z_errors.append(z - z_true)

        if xy_truth_available:
            if truth_xy is not None:
                xt, yt = truth_xy
            else:
                xt = _finite(_get(row, cols, "x_true"))
                yt = _finite(_get(row, cols, "y_true"))
            if xt is None or yt is None:
                n_xy_dropped += 1
            else:
                xy_rows.append((x - xt, y - yt))

    if used == 0:
        raise InputError("no hay filas con x,y,z,z_true finitos")

    notes = []
    if dropped:
        notes.append(f"{dropped} filas descartadas por valores no finitos/faltantes")
    if (not xy_truth_available and truth_xy is None
            and any(c in cols for c in ("x_true", "y_true"))):
        notes.append("verdad xy incompleta (hacen falta x_true y y_true): "
                     "xy se reporta como dispersion")
    z_metrics = metrics(z_errors)

    xy = {"truth_available": xy_truth_available}
    if xy_truth_available:
        if n_xy_dropped:
            notes.append(f"{n_xy_dropped} filas sin verdad xy valida")
        if not xy_rows:
            raise InputError("columnas x_true,y_true presentes pero sin filas validas")
        ex = [p[0] for p in xy_rows]
        ey = [p[1] for p in xy_rows]
        radial = [math.hypot(a, b) for a, b in xy_rows]
        xy.update({
            "bias_x": sum(ex) / len(ex),
            "bias_y": sum(ey) / len(ey),
            "rmse_x": math.sqrt(sum(a * a for a in ex) / len(ex)),
            "rmse_y": math.sqrt(sum(b * b for b in ey) / len(ey)),
            "rmse": math.sqrt(sum(r * r for r in radial) / len(radial)),
            "mae": sum(radial) / len(radial),
            "p95": percentile(radial, 0.95),
            "n": len(radial),
        })
    else:
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        radial = [math.hypot(x - cx, y - cy) for x, y in zip(xs, ys)]
        xy.update({
            "mean_x": cx,
            "mean_y": cy,
            "std_x": math.sqrt(sum((x - cx) ** 2 for x in xs) / len(xs)),
            "std_y": math.sqrt(sum((y - cy) ** 2 for y in ys) / len(ys)),
            "radial_mean": sum(radial) / len(radial),
            "radial_p95": percentile(radial, 0.95),
            "n": len(radial),
            "note": "sin x_true/y_true: esto es DISPERSION alrededor del centroide, NO exactitud",
        })

    gdop_result = {"available": False, "reason": "sin geometria"}
    if geometry:
        if gdop_at is not None:
            ref = list(gdop_at)
        else:
            ref = [sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs)]
        gdop_result = gdop(uwb_geometry.as_matrix(geometry), ref)
        gdop_result["reference_xyz"] = ref
        gdop_result["n_anchors"] = len(geometry)
        if gdop_result.get("available") and gdop_result.get("vertical") is None:
            notes.append("GDOP vertical infinito: geometria coplanar/singular")

    return {
        "n_rows": len(rows),
        "n_used": used,
        "n_dropped": dropped,
        "z": z_metrics,
        "xy": xy,
        "gdop": gdop_result,
        "notes": notes,
    }


def _fmt(v, nd=4, signed=False):
    if v is None:
        return "inf"
    return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"


def render_text(result, path):
    lines = [f"z_analysis: {path}",
             f"filas usadas: {result['n_used']} de {result['n_rows']} (descartadas {result['n_dropped']})"]
    z = result["z"]
    lines.append(f"z:  bias={_fmt(z['bias'], signed=True)} m  RMSE={_fmt(z['rmse'])} m  "
                 f"MAE={_fmt(z['mae'])} m  p95(|e|)={_fmt(z['p95_abs'])} m  std={_fmt(z['std'])} m")
    xy = result["xy"]
    if xy["truth_available"]:
        lines.append(f"xy: bias=({_fmt(xy['bias_x'], signed=True)}, {_fmt(xy['bias_y'], signed=True)}) m  "
                     f"RMSE={_fmt(xy['rmse'])} m  MAE={_fmt(xy['mae'])} m  "
                     f"p95={_fmt(xy['p95'])} m  n={xy['n']}")
    else:
        lines.append(f"xy: SIN VERDAD xy -> dispersion: std=({_fmt(xy['std_x'])}, {_fmt(xy['std_y'])}) m  "
                     f"radial p95={_fmt(xy['radial_p95'])} m (NO es exactitud)")
    g = result["gdop"]
    if g.get("available"):
        cop = "si" if g.get("coplanar") else "no"
        lines.append(f"GDOP: vertical={_fmt(g['vertical'])} horizontal={_fmt(g['horizontal'])} "
                     f"total={_fmt(g['total'])} anclas={g.get('n_anchors')} coplanar={cop} "
                     f"ref={g.get('reference_xyz')}")
    else:
        lines.append(f"GDOP: no calculado ({g.get('reason')})")
    for note in result["notes"]:
        lines.append(f"NOTA: {note}")
    return "\n".join(lines)


def render_md(result, path):
    z = result["z"]
    xy = result["xy"]
    lines = [
        f"# z_analysis - {os.path.basename(path)}",
        "",
        f"Filas usadas: **{result['n_used']}** de {result['n_rows']} "
        f"(descartadas {result['n_dropped']}).",
        "",
        "| metrica | z | xy |",
        "|---|---|---|",
        f"| bias | {_fmt(z['bias'], signed=True)} m | "
        + (f"({_fmt(xy['bias_x'], signed=True)}, {_fmt(xy['bias_y'], signed=True)}) m"
           if xy["truth_available"] else "sin verdad xy") + " |",
        f"| RMSE | {_fmt(z['rmse'])} m | "
        + (f"{_fmt(xy['rmse'])} m" if xy["truth_available"] else "n/a") + " |",
        f"| MAE | {_fmt(z['mae'])} m | "
        + (f"{_fmt(xy['mae'])} m" if xy["truth_available"] else "n/a") + " |",
        f"| p95 | {_fmt(z['p95_abs'])} m | "
        + (f"{_fmt(xy['p95'])} m" if xy["truth_available"] else
           f"dispersion radial {_fmt(xy['radial_p95'])} m") + " |",
        "",
    ]
    g = result["gdop"]
    if g.get("available"):
        lines += [
            f"GDOP vertical: **{_fmt(g['vertical'])}**; horizontal {_fmt(g['horizontal'])}; "
            f"total {_fmt(g['total'])}; anclas {g.get('n_anchors')}; "
            f"coplanar: {'si' if g.get('coplanar') else 'no'}.",
            "",
        ]
    else:
        lines += [f"GDOP no calculado: {g.get('reason')}.", ""]
    if result["notes"]:
        lines += ["## Notas", ""] + [f"- {n}" for n in result["notes"]] + [""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv", help="CSV con x,y,z,z_true (y opcional x_true,y_true)")
    ap.add_argument("--geometry", help="JSON de geometria de anclas")
    ap.add_argument("--metadata", help="plantilla/sesion JSON con geometry.anchors")
    ap.add_argument("--truth-x", type=float, help="verdad x constante si el CSV no trae x_true")
    ap.add_argument("--truth-y", type=float, help="verdad y constante si el CSV no trae y_true")
    ap.add_argument("--gdop-at", nargs=3, type=float, metavar=("X", "Y", "Z"),
                    help="punto de referencia para GDOP (def: media de x,y y z_true)")
    ap.add_argument("--json", dest="json_out", help="escribir metricas JSON")
    ap.add_argument("--md", dest="md_out", help="escribir resumen Markdown")
    args = ap.parse_args(argv)

    try:
        cols, rows = load_rows(args.csv)
        geometry = None
        if args.geometry:
            geometry = uwb_geometry.load_geometry(args.geometry)
        elif args.metadata:
            geometry = uwb_geometry.load_geometry(args.metadata)
        else:
            geometry = _geometry_from_rows(rows, cols)
        truth_xy = None
        if args.truth_x is not None or args.truth_y is not None:
            if args.truth_x is None or args.truth_y is None:
                raise InputError("--truth-x y --truth-y van juntos")
            truth_xy = (args.truth_x, args.truth_y)
        result = analyze(rows, cols, geometry, truth_xy=truth_xy, gdop_at=args.gdop_at)
    except (InputError, uwb_geometry.GeometryError) as e:
        print(f"z_analysis: ERROR: {e}", file=sys.stderr)
        return 2

    print(render_text(result, args.csv))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
        print(f"escrito {args.json_out}")
    if args.md_out:
        with open(args.md_out, "w", encoding="utf-8") as f:
            f.write(render_md(result, args.csv))
        print(f"escrito {args.md_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
