#!/usr/bin/env python3
"""calibrate_anchor_bias.py - estima sesgos por ancla por minimos cuadrados.

Entrada: CSV con verdad de posicion y rangos por ancla. Una fila = una
medicion en una posicion conocida:

    x_true,y_true,z_true,anchor_1_raw,anchor_2_raw,...,anchor_N_raw

  - Verdad: x_true/y_true/z_true (alias gt_x/gt_y/gt_z). Debe ser externa
    (cinta/laser/mocap); el solver no vale como verdad.
  - Rangos: columnas anchor_<id>_raw o anchor_<id>_dist. Con --range-kind
    auto se prefiere _raw (sin mediana/Kalman) y se cae a _dist si no hay raw.
    Valores <= 0, vacios o no finitos se ignoran (ancla sin respuesta).
  - Geometria: --anchors GEOM.json (lista/objeto/plantilla de metadatos).

Modelo: r_ij = |p_i - a_j| + b_j + ruido. Con p_i conocido, el estimador LS
de b_j es la media de (r_ij - |p_i - a_j|) sobre las observaciones del ancla j.
La matriz normal es diagonal (n_j observaciones); el sistema esta
SUBDETERMINADO si algun ancla no tiene observaciones (rango < n_anclas) o si
hay menos observaciones que anclas. En ese caso la herramienta falla con
codigo 2 y NO emite un inicializador C completo.

Salida: lineas `ANCHOR_BIAS_M <id> <bias_m>` para revision humana, mas un
candidato de array C COMENTADO. Esta herramienta no edita el firmware, no
aplica nada y no inventa valores: si falta una captura, no hay sesgo.

Uso:
  python3 tools/calibrate_anchor_bias.py ranges.csv --anchors anchors.json
  python3 tools/calibrate_anchor_bias.py ranges.csv --anchors meta.json --json bias.json

Codigos: 0 todos los sesgos identificados; 2 subdeterminado o entrada invalida.
Sin dependencias fuera de la stdlib.
"""
import argparse
import csv
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uwb_geometry  # noqa: E402

TRUTH_ALIASES = {
    "x": ("x_true", "gt_x", "x_gt"),
    "y": ("y_true", "gt_y", "y_gt"),
    "z": ("z_true", "gt_z", "z_gt", "height_true"),
}
RANGE_RE = re.compile(r"^anchor_(\d+)_(raw|dist)$")


class CalibrationError(ValueError):
    """Entrada invalida o sistema no identificable."""


def _finite(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _truth_cols(cols):
    out = {}
    for axis, aliases in TRUTH_ALIASES.items():
        for name in aliases:
            if name in cols:
                out[axis] = name
                break
    missing = [axis for axis in ("x", "y", "z") if axis not in out]
    if missing:
        raise CalibrationError(f"faltan columnas de verdad: {missing}")
    return out


def _range_cols(cols, kind):
    raw, dist = {}, {}
    for name in cols:
        m = RANGE_RE.match(name)
        if not m:
            continue
        aid = int(m.group(1))
        (raw if m.group(2) == "raw" else dist)[aid] = name
    if kind == "raw":
        selected = raw
    elif kind == "dist":
        selected = dist
    else:
        selected = dict(dist)
        selected.update(raw)  # raw gana en auto
    if not selected:
        raise CalibrationError(
            f"no hay columnas anchor_<id>_raw/dist (rango pedido: {kind})")
    return selected


def load_csv(path):
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            cols = {k.strip().lower(): k for k in (reader.fieldnames or [])}
            rows = list(reader)
    except OSError as e:
        raise CalibrationError(f"no se pudo leer {path}: {e}")
    if not rows:
        raise CalibrationError(f"{path}: CSV sin filas")
    return cols, rows


def solve(rows, cols, anchors, range_kind="auto", min_obs=5):
    """Devuelve el resultado LS (funcion pura, testeable)."""
    truth = _truth_cols(cols)
    ranges = _range_cols(cols, range_kind)
    anchor_by_id = {a["id"]: a for a in anchors}
    unknown = sorted(set(ranges) - set(anchor_by_id))
    if unknown:
        raise CalibrationError(
            f"anclas del CSV sin geometria: {unknown} (geometria ids={sorted(anchor_by_id)})")

    # Todas las anclas de la geometria entran en el sistema; las que no tengan
    # columna o no reciban ningun rango quedan sin identificar (n=0).
    stats = {aid: {"n": 0, "sum": 0.0, "sumsq": 0.0} for aid in anchor_by_id}
    for aid in ranges:
        stats.setdefault(aid, {"n": 0, "sum": 0.0, "sumsq": 0.0})
    n_rows_used = 0
    n_range_skipped = 0
    n_truth_skipped = 0
    for row in rows:
        p = []
        for axis in ("x", "y", "z"):
            v = _finite(row.get(cols[truth[axis]]))
            if v is None:
                break
            p.append(v)
        if len(p) != 3:
            n_truth_skipped += 1
            continue
        n_rows_used += 1
        for aid, col in ranges.items():
            r = _finite(row.get(cols[col]))
            if r is None or r <= 0:
                n_range_skipped += 1
                continue
            a = anchor_by_id[aid]
            d = math.sqrt((p[0] - a["x"]) ** 2 + (p[1] - a["y"]) ** 2 + (p[2] - a["z"]) ** 2)
            st = stats[aid]
            st["n"] += 1
            st["sum"] += r - d
            st["sumsq"] += (r - d) ** 2

    if n_rows_used == 0:
        raise CalibrationError("ninguna fila con verdad x_true,y_true,z_true valida")
    identified = [aid for aid in sorted(stats) if stats[aid]["n"] > 0]
    missing = [aid for aid in sorted(stats) if stats[aid]["n"] == 0]
    n_obs = sum(stats[aid]["n"] for aid in identified)
    if not identified:
        raise CalibrationError("ningun rango valido: no hay nada que calibrar")

    bias = {}
    se = {}
    var = {}
    for aid in identified:
        st = stats[aid]
        n = st["n"]
        b = st["sum"] / n
        bias[aid] = b
        if n > 1:
            v = max(0.0, (st["sumsq"] - n * b * b) / (n - 1))
            var[aid] = v
            se[aid] = math.sqrt(v / n)
        else:
            var[aid] = None
            se[aid] = None

    # Residual global tras quitar el sesgo de cada ancla.
    rss = 0.0
    for aid, st in stats.items():
        if st["n"]:
            rss += max(0.0, st["sumsq"] - 2.0 * bias[aid] * st["sum"] + st["n"] * bias[aid] ** 2)
    rmse_residual = math.sqrt(rss / n_obs) if n_obs else None

    rank = len(identified)
    subdetermined = rank < len(anchors) or n_obs < len(anchors)
    counts = [stats[aid]["n"] for aid in identified]
    cond = (max(counts) / min(counts)) if len(counts) > 1 else 1.0
    warnings = []
    if missing:
        warnings.append(f"anclas sin observaciones: {missing}")
    if n_obs < len(anchors):
        warnings.append(f"observaciones ({n_obs}) < anclas ({len(anchors)})")
    low = [aid for aid in identified if stats[aid]["n"] < min_obs]
    if low:
        warnings.append(f"pocas observaciones (<{min_obs}) en anclas {low}: sesgo poco fiable")

    return {
        "n_rows": len(rows),
        "n_rows_used": n_rows_used,
        "n_truth_skipped": n_truth_skipped,
        "n_range_skipped": n_range_skipped,
        "n_obs": n_obs,
        "n_anchors": len(anchors),
        "rank": rank,
        "subdetermined": subdetermined,
        "condition_number": cond if not subdetermined else None,
        "identified": identified,
        "missing": missing,
        "bias_m": {str(aid): bias[aid] for aid in identified},
        "stderr_m": {str(aid): se[aid] for aid in identified},
        "n_obs_anchor": {str(aid): stats[aid]["n"] for aid in identified},
        "rmse_residual_m": rmse_residual,
        "warnings": warnings,
        "range_kind": range_kind,
    }


def render_text(result, csv_path):
    lines = [
        "# PROPUESTA DE SESGOS POR ANCLA - revision humana obligatoria",
        "# Esta herramienta NO aplica nada al firmware y NO inventa valores.",
        f"# csv={csv_path} filas={result['n_rows_used']}/{result['n_rows']} "
        f"obs={result['n_obs']} rank={result['rank']}/{result['n_anchors']}",
    ]
    if result["subdetermined"]:
        lines.append("# AVISO: SISTEMA SUBDETERMINADO: no usar estos sesgos como calibracion final.")
    if result["condition_number"] is not None:
        lines.append(f"# cond(A^T A)={result['condition_number']:.3g} "
                     f"(diagonal n_j; 1 = equilibrado)")
    if result["rmse_residual_m"] is not None:
        lines.append(f"# RMS residual tras quitar sesgos={result['rmse_residual_m']:.4f} m")
    for w in result["warnings"]:
        lines.append(f"# AVISO: {w}")
    lines.append("")
    for aid in result["identified"]:
        b = result["bias_m"][str(aid)]
        n = result["n_obs_anchor"][str(aid)]
        s = result["stderr_m"][str(aid)]
        stderr = f"se={s:.4f}" if s is not None else "se=n/a"
        lines.append(f"ANCHOR_BIAS_M {aid} {b:+.6f}   # n={n} {stderr}")
    if result["missing"]:
        lines.append("")
        for aid in result["missing"]:
            lines.append(f"# ANCHOR_BIAS_M {aid} NO_IDENTIFICADO (sin observaciones)")
    lines.append("")
    if result["subdetermined"] or result["missing"]:
        lines.append("# Candidato C NO emitido: completa la captura de las anclas que faltan.")
    else:
        vals = ", ".join(f"{result['bias_m'][str(aid)]:+.6f}f" for aid in result["identified"])
        lines.append("# Candidato para revision (NO aplicado automaticamente):")
        lines.append(f"# static const float ANCHOR_BIAS_M[{len(result['identified'])}] = {{{vals}}};")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv", help="CSV con x_true,y_true,z_true y anchor_<id>_raw/dist")
    ap.add_argument("--anchors", required=True,
                    help="JSON de geometria (lista, objeto o plantilla de metadatos)")
    ap.add_argument("--range-kind", choices=("auto", "raw", "dist"), default="auto",
                    help="usar rango crudo (raw), filtrado (dist) o auto=raw si existe")
    ap.add_argument("--min-obs", type=int, default=5,
                    help="observaciones por ancla para considerar el sesgo fiable (def 5)")
    ap.add_argument("--json", dest="json_out", help="escribir resultado JSON")
    args = ap.parse_args(argv)

    try:
        anchors = uwb_geometry.load_geometry(args.anchors)
        cols, rows = load_csv(args.csv)
        result = solve(rows, cols, anchors, range_kind=args.range_kind,
                       min_obs=args.min_obs)
    except (CalibrationError, uwb_geometry.GeometryError) as e:
        print(f"calibrate_anchor_bias: ERROR: {e}", file=sys.stderr)
        return 2

    print(render_text(result, args.csv))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
        print(f"escrito {args.json_out}")
    if result["subdetermined"]:
        print("calibrate_anchor_bias: SUBDETERMINADO (rc=2)", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
