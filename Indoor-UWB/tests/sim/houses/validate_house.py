#!/usr/bin/env python3
"""Valida los pisos sinteticos del tunel de viento (stdlib only)."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LAYOUTS_DIR = ROOT / "layouts"


def _polygon_area(points):
    if len(points) < 3:
        return 0.0
    total = 0.0
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _point_segment_distance(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 <= 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _inside_bounds(p, bounds, margin=0.0):
    xmin, ymin, xmax, ymax = bounds
    return (xmin - margin <= p[0] <= xmax + margin
            and ymin - margin <= p[1] <= ymax + margin)


def validate(path):
    errors = []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    required = ("version", "units", "id", "bounds", "ceiling_m", "walls",
                "doors", "zones", "anchors")
    for key in required:
        if key not in data:
            errors.append(f"falta {key}")
    if errors:
        return errors
    if data.get("version") != 1:
        errors.append("version debe ser 1")
    if data.get("units") != "m":
        errors.append("units debe ser 'm'")
    bounds = data["bounds"]
    if not (isinstance(bounds, list) and len(bounds) == 4):
        return errors + ["bounds debe ser [xmin,ymin,xmax,ymax]"]
    xmin, ymin, xmax, ymax = map(float, bounds)
    if not (xmax > xmin and ymax > ymin):
        errors.append("bounds invalidos")
    ceiling = float(data["ceiling_m"])
    if not 2.2 <= ceiling <= 3.5:
        errors.append("ceiling_m fuera de 2.2-3.5")

    ids = {}
    for table in ("walls", "doors", "zones", "anchors"):
        seen = set()
        for row in data.get(table, []):
            rid = row.get("id")
            if not rid:
                errors.append(f"{table}: fila sin id")
            elif rid in seen:
                errors.append(f"{table}: id duplicado {rid}")
            seen.add(rid)
        ids[table] = seen

    walls = data.get("walls", [])
    if len(walls) < 4:
        errors.append("se esperaban al menos 4 muros")
    for wall in walls:
        a, b = wall.get("a"), wall.get("b")
        if not (isinstance(a, list) and isinstance(b, list) and len(a) >= 2 and len(b) >= 2):
            errors.append(f"muro {wall.get('id')}: a/b invalidos")
            continue
        length = math.dist(a, b)
        if length < 0.2:
            errors.append(f"muro {wall.get('id')}: longitud {length:.2f} m")
        t = float(wall.get("t", 0))
        if not 0.05 <= t <= 0.5:
            errors.append(f"muro {wall.get('id')}: grosor {t}")
        h = float(wall.get("h", 0))
        if not 2.0 <= h <= 3.5:
            errors.append(f"muro {wall.get('id')}: altura {h}")

    doors = data.get("doors", [])
    entrances = [d for d in doors if d.get("kind") == "entrance"]
    if len(entrances) != 1:
        errors.append(f"debe haber exactamente 1 entrada, hay {len(entrances)}")
    for door in doors:
        at = door.get("at")
        if not (isinstance(at, list) and len(at) >= 2):
            errors.append(f"puerta {door.get('id')}: at invalido")
            continue
        if not _inside_bounds(at, bounds):
            errors.append(f"puerta {door.get('id')}: fuera de bounds")
        if not any(_point_segment_distance(at, w["a"], w["b"]) <= 0.35 for w in walls):
            errors.append(f"puerta {door.get('id')}: no esta sobre un muro")
        w = float(door.get("w", 0))
        if not 0.6 <= w <= 1.3:
            errors.append(f"puerta {door.get('id')}: ancho {w}")
        h = float(door.get("h", 0))
        if not 1.8 <= h <= 2.3:
            errors.append(f"puerta {door.get('id')}: alto {h}")

    zones = data.get("zones", [])
    total_area = 0.0
    kinds = set()
    for zone in zones:
        poly = zone.get("polygon")
        if not (isinstance(poly, list) and len(poly) >= 3):
            errors.append(f"zona {zone.get('id')}: poligono invalido")
            continue
        if not all(isinstance(p, list) and len(p) >= 2 for p in poly):
            errors.append(f"zona {zone.get('id')}: puntos invalidos")
            continue
        if not all(_inside_bounds(p, bounds) for p in poly):
            errors.append(f"zona {zone.get('id')}: fuera de bounds")
        area = _polygon_area(poly)
        if area <= 0.5:
            errors.append(f"zona {zone.get('id')}: area {area:.2f}")
        total_area += area
        kinds.add(zone.get("kind"))
    if not 40 <= total_area <= 120:
        errors.append(f"area total {total_area:.1f} m2 fuera de 40-120")
    for kind in ("living", "kitchen", "bedroom", "bathroom", "hall"):
        if kind not in kinds:
            errors.append(f"falta una zona de tipo {kind}")

    anchors = data.get("anchors", [])
    if not 3 <= len(anchors) <= 8:
        errors.append(f"anclas: {len(anchors)} fuera de 3-8")
    positions = []
    for anchor in anchors:
        pos = anchor.get("pos")
        if not (isinstance(pos, list) and len(pos) == 3):
            errors.append(f"ancla {anchor.get('id')}: pos invalida")
            continue
        if not _inside_bounds(pos[:2], bounds, margin=0.05):
            errors.append(f"ancla {anchor.get('id')}: xy fuera de bounds")
        if not 0.0 <= float(pos[2]) <= 3.0:
            errors.append(f"ancla {anchor.get('id')}: z fuera de 0-3")
        positions.append(pos)
    for i in range(len(positions)):
        for j in range(i + 1, len(positions)):
            d = math.dist(positions[i], positions[j])
            if d < 1.0:
                errors.append(f"anclas {i + 1}/{j + 1} a {d:.2f} m (<1.0)")
    if positions:
        zs = [float(p[2]) for p in positions]
        if min(zs) > 0.8:
            errors.append("falta un ancla baja (z<=0.8) para z")
        if max(zs) < 2.0:
            errors.append("falta un ancla alta (z>=2.0) para z")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", help="JSON de casa; por defecto layouts/*.json")
    args = parser.parse_args()
    paths = [Path(p) for p in args.paths] if args.paths else sorted(LAYOUTS_DIR.glob("*.json"))
    failed = False
    for path in paths:
        errors = validate(path)
        if errors:
            failed = True
            print(f"FAIL {path.name}")
            for error in errors:
                print(f"  - {error}")
        else:
            data = json.loads(path.read_text(encoding="utf-8"))
            print(f"OK   {path.name}: {data.get('area_m2', '?')} m2, "
                  f"{len(data.get('anchors', []))} anclas")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
