#!/usr/bin/env python3
"""Genera los pisos sinteticos espanoles del tunel de viento.

Los planos son SINTETICOS (CC0-1.0): tipologias inspiradas en el Censo 2021
y en el CTE DB-SUA, no copias de portales, Catastro ni datasets. Cada layout
define habitaciones rectangulares; el script deriva muros, puertas, ventanas,
zonas, muebles y anclas UWB con alturas mixtas para que z sea estimable.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LAYOUTS_DIR = ROOT / "layouts"

LAYOUTS = {
    "es_t2_65": {
        "bounds": (0.0, 0.0, 10.0, 6.5),
        "ceiling_m": 2.6,
        "rooms": {
            "salon": (0.0, 0.0, 5.0, 3.2),
            "dormitorio1": (5.0, 0.0, 10.0, 3.2),
            "pasillo": (0.0, 3.2, 10.0, 4.4),
            "cocina": (0.0, 4.4, 4.0, 6.5),
            "bano": (4.0, 4.4, 6.0, 6.5),
            "dormitorio2": (6.0, 4.4, 10.0, 6.5),
        },
        "doors": [
            ("entrance", (10.0, 3.8), 0.95),
            ("d1", (2.5, 3.2), 0.9),
            ("d2", (7.5, 3.2), 0.9),
            ("d3", (2.0, 4.4), 0.85),
            ("d4", (5.0, 4.4), 0.8),
            ("d5", (8.0, 4.4), 0.9),
        ],
        "anchors": [
            ("A1", (0.4, 0.4, 2.4), "ceiling"),
            ("A2", (9.6, 0.4, 2.4), "ceiling"),
            ("A3", (9.6, 6.1, 2.4), "ceiling"),
            ("A4", (0.4, 6.1, 2.4), "ceiling"),
            ("A5", (5.0, 3.8, 0.35), "wall_low"),
            ("A6", (0.4, 3.8, 0.35), "wall_low"),
        ],
        "furniture": [
            ("sofa", "salon", (0.3, 0.3, 2.3, 1.1), 0.8, "fabric"),
            ("cama1", "dormitorio1", (5.5, 0.3, 7.5, 2.3), 0.55, "fabric"),
            ("cama2", "dormitorio2", (6.5, 4.7, 8.5, 6.3), 0.55, "fabric"),
            ("mesa", "cocina", (0.5, 5.0, 2.5, 6.2), 0.75, "wood"),
        ],
        "fall_zones": ["bano"],
    },
    "es_t2_78": {
        "bounds": (0.0, 0.0, 11.0, 7.1),
        "ceiling_m": 2.6,
        "rooms": {
            "salon": (0.0, 0.0, 5.5, 3.6),
            "dormitorio1": (5.5, 0.0, 11.0, 3.6),
            "pasillo": (0.0, 3.6, 11.0, 4.8),
            "cocina": (0.0, 4.8, 4.0, 7.1),
            "bano1": (4.0, 4.8, 6.0, 7.1),
            "bano2": (6.0, 4.8, 7.5, 7.1),
            "dormitorio2": (7.5, 4.8, 11.0, 7.1),
        },
        "doors": [
            ("entrance", (11.0, 4.2), 0.95),
            ("d1", (2.75, 3.6), 0.9),
            ("d2", (8.25, 3.6), 0.9),
            ("d3", (2.0, 4.8), 0.85),
            ("d4", (5.0, 4.8), 0.8),
            ("d5", (6.75, 4.8), 0.8),
            ("d6", (9.25, 4.8), 0.9),
        ],
        "anchors": [
            ("A1", (0.4, 0.4, 2.4), "ceiling"),
            ("A2", (10.6, 0.4, 2.4), "ceiling"),
            ("A3", (10.6, 6.7, 2.4), "ceiling"),
            ("A4", (0.4, 6.7, 2.4), "ceiling"),
            ("A5", (5.5, 4.2, 0.35), "wall_low"),
            ("A6", (0.4, 4.2, 0.35), "wall_low"),
        ],
        "furniture": [
            ("sofa", "salon", (0.3, 0.3, 2.5, 1.2), 0.8, "fabric"),
            ("cama1", "dormitorio1", (5.8, 0.3, 7.8, 2.4), 0.55, "fabric"),
            ("cama2", "dormitorio2", (7.8, 5.1, 9.8, 6.8), 0.55, "fabric"),
            ("mesa", "cocina", (0.5, 5.2, 2.5, 6.8), 0.75, "wood"),
        ],
        "fall_zones": ["bano1", "bano2"],
    },
    "es_t3_88": {
        "bounds": (0.0, 0.0, 11.0, 8.0),
        "ceiling_m": 2.6,
        "rooms": {
            "salon": (0.0, 0.0, 5.5, 3.8),
            "dormitorio1": (5.5, 0.0, 11.0, 3.8),
            "pasillo": (0.0, 3.8, 11.0, 5.0),
            "cocina": (0.0, 5.0, 4.0, 8.0),
            "bano1": (4.0, 5.0, 6.0, 8.0),
            "dormitorio2": (6.0, 5.0, 8.5, 8.0),
            "dormitorio3": (8.5, 5.0, 11.0, 8.0),
        },
        "doors": [
            ("entrance", (11.0, 4.4), 0.95),
            ("d1", (2.75, 3.8), 0.9),
            ("d2", (8.25, 3.8), 0.9),
            ("d3", (2.0, 5.0), 0.85),
            ("d4", (5.0, 5.0), 0.8),
            ("d5", (7.25, 5.0), 0.9),
            ("d6", (9.75, 5.0), 0.9),
        ],
        "anchors": [
            ("A1", (0.4, 0.4, 2.4), "ceiling"),
            ("A2", (10.6, 0.4, 2.4), "ceiling"),
            ("A3", (10.6, 7.6, 2.4), "ceiling"),
            ("A4", (0.4, 7.6, 2.4), "ceiling"),
            ("A5", (5.5, 4.4, 0.35), "wall_low"),
            ("A6", (0.4, 4.4, 0.35), "wall_low"),
        ],
        "furniture": [
            ("sofa", "salon", (0.3, 0.3, 2.5, 1.2), 0.8, "fabric"),
            ("cama1", "dormitorio1", (5.8, 0.3, 7.8, 2.4), 0.55, "fabric"),
            ("cama2", "dormitorio2", (6.3, 5.3, 8.2, 7.0), 0.55, "fabric"),
            ("cama3", "dormitorio3", (8.8, 5.3, 10.7, 7.0), 0.55, "fabric"),
            ("mesa", "cocina", (0.5, 5.4, 2.5, 7.0), 0.75, "wood"),
        ],
        "fall_zones": ["bano1"],
    },
}


def _r(value):
    return round(float(value), 3)


def _pt(p):
    return [_r(p[0]), _r(p[1])]


def _edge_key(a, b):
    a = (_r(a[0]), _r(a[1]))
    b = (_r(b[0]), _r(b[1]))
    return tuple(sorted((a, b)))


def _on_bounds(a, b, bounds):
    xmin, ymin, xmax, ymax = bounds
    return (
        (abs(a[1] - ymin) < 1e-6 and abs(b[1] - ymin) < 1e-6)
        or (abs(a[1] - ymax) < 1e-6 and abs(b[1] - ymax) < 1e-6)
        or (abs(a[0] - xmin) < 1e-6 and abs(b[0] - xmin) < 1e-6)
        or (abs(a[0] - xmax) < 1e-6 and abs(b[0] - xmax) < 1e-6)
    )


def _closest_on_segment(p, a, b):
    px, py = p
    ax, ay = a
    bx, by = b
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 <= 1e-12:
        return (ax, ay), math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
    qx, qy = ax + t * vx, ay + t * vy
    return (qx, qy), math.hypot(px - qx, py - qy)


def _polygon(rect):
    x0, y0, x1, y1 = rect
    return [[_r(x0), _r(y0)], [_r(x1), _r(y0)], [_r(x1), _r(y1)], [_r(x0), _r(y1)]]


def _area(rect):
    x0, y0, x1, y1 = rect
    return (x1 - x0) * (y1 - y0)


def build(name, spec):
    bounds = spec["bounds"]
    walls = {}
    for room, rect in spec["rooms"].items():
        x0, y0, x1, y1 = rect
        for a, b in (
            ((x0, y0), (x1, y0)),
            ((x1, y0), (x1, y1)),
            ((x1, y1), (x0, y1)),
            ((x0, y1), (x0, y0)),
        ):
            key = _edge_key(a, b)
            if key in walls:
                continue
            walls[key] = {
                "id": "",
                "a": _pt(a),
                "b": _pt(b),
                "t": 0.12,
                "h": spec["ceiling_m"],
                "material": "brick" if _on_bounds(a, b, bounds) else "plaster",
                "exterior": _on_bounds(a, b, bounds),
            }
    wall_rows = list(walls.values())
    for i, wall in enumerate(wall_rows, 1):
        wall["id"] = f"w{i}"

    doors = []
    for door_id, point, width in spec["doors"]:
        best = None
        for wall in wall_rows:
            q, dist = _closest_on_segment(point, wall["a"], wall["b"])
            if best is None or dist < best[0]:
                best = (dist, q, wall["id"])
        if best is None or best[0] > 0.75:
            raise ValueError(f"{name}: door {door_id} not near a wall")
        doors.append({
            "id": door_id,
            "wall": best[2],
            "at": _pt(best[1]),
            "w": float(width),
            "h": 2.05,
            "kind": "entrance" if door_id == "entrance" else "swing",
        })

    windows = []
    used_edges = set()
    for room, rect in spec["rooms"].items():
        x0, y0, x1, y1 = rect
        candidates = [
            ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
            ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)),
        ]
        for a, b in candidates:
            if not _on_bounds(a, b, bounds):
                continue
            key = _edge_key(a, b)
            if key in used_edges:
                continue
            length = math.dist(a, b)
            if length < 1.8:
                continue
            used_edges.add(key)
            mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            windows.append({
                "id": f"v{len(windows) + 1}",
                "at": _pt(mid),
                "w": min(1.2, length * 0.45),
                "sill": 0.9,
                "h": 1.2,
                "material": "glass",
                "room": room,
            })

    zones = []
    for room, rect in spec["rooms"].items():
        kind = {
            "salon": "living", "cocina": "kitchen", "pasillo": "hall",
            "bano": "bathroom", "bano1": "bathroom", "bano2": "bathroom",
        }.get(room, "bedroom")
        zones.append({
            "id": room,
            "kind": kind,
            "polygon": _polygon(rect),
            "area_m2": _r(_area(rect)),
        })

    anchors = [
        {"id": aid, "pos": [_r(x), _r(y), _r(z)], "mount": mount}
        for aid, (x, y, z), mount in spec["anchors"]
    ]

    furniture = []
    for item_id, room, rect, height, material in spec["furniture"]:
        furniture.append({
            "id": item_id,
            "zone": room,
            "polygon": _polygon(rect),
            "h": height,
            "material": material,
        })

    total_area = sum(_area(rect) for rect in spec["rooms"].values())
    return {
        "version": 1,
        "units": "m",
        "id": name,
        "name": name,
        "source": {
            "kind": "synthetic",
            "license": "CC0-1.0",
            "refs": ["INE Censo 2021", "CTE DB-SUA"],
            "note": "Tipologia sintetica inspirada en pisos espanoles; no es una vivienda real.",
        },
        "bounds": [_r(v) for v in bounds],
        "ceiling_m": spec["ceiling_m"],
        "area_m2": _r(total_area),
        "walls": wall_rows,
        "doors": doors,
        "windows": windows,
        "zones": zones,
        "anchors": anchors,
        "furniture": furniture,
        "fall_zones": [{"zone": z, "surface": "tile", "risk": "high"} for z in spec["fall_zones"]],
    }


def main():
    LAYOUTS_DIR.mkdir(parents=True, exist_ok=True)
    for name, spec in LAYOUTS.items():
        data = build(name, spec)
        path = LAYOUTS_DIR / f"{name}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{path.name}: {data['area_m2']:.1f} m2, "
              f"{len(data['walls'])} muros, {len(data['doors'])} puertas, "
              f"{len(data['anchors'])} anclas")


if __name__ == "__main__":
    main()
