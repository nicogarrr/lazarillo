#!/usr/bin/env python3
"""uwb_geometry.py - carga y valida geometria de anclas para las herramientas.

Acepta:
  - una lista JSON de anclas: [{"id":1,"x":0,"y":0,"z":1.8}, ...]
    o [[0,0,1.8], ...]
  - un objeto con "anchors" o "geometry": {"anchors": [...]}
  - la plantilla docs/z_capture_metadata.template.json (busca geometry.anchors)

Los valores deben ser numericos y finitos; una plantilla con "TODO" se rechaza
con un mensaje claro (fail-closed: no se inventan coordenadas).
"""
import json
import math


class GeometryError(ValueError):
    """Geometria ilegible, incompleta o con valores no finitos."""


def _number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryError(f"{what}: valor no numerico {value!r} (TODO?)")
    if not math.isfinite(float(value)):
        raise GeometryError(f"{what}: valor no finito {value!r}")
    return float(value)


def parse_anchors(data, source="geometria"):
    """Devuelve [{id,x,y,z}] desde el objeto JSON ya cargado."""
    anchors = None
    if isinstance(data, list):
        anchors = data
    elif isinstance(data, dict):
        if isinstance(data.get("geometry"), dict) and "anchors" in data["geometry"]:
            anchors = data["geometry"]["anchors"]
        elif "anchors" in data:
            anchors = data["anchors"]
        elif all(k in data for k in ("x", "y", "z")):
            anchors = [data]
    if anchors is None:
        raise GeometryError(f"{source}: no encuentro 'anchors' ni 'geometry.anchors'")
    if not isinstance(anchors, list) or not anchors:
        raise GeometryError(f"{source}: 'anchors' debe ser una lista no vacia")

    out = []
    seen = set()
    for i, item in enumerate(anchors):
        aid = i + 1
        if isinstance(item, dict):
            if "id" in item:
                try:
                    aid = int(item["id"])
                except (TypeError, ValueError):
                    raise GeometryError(f"{source}: ancla {i} tiene id no entero {item['id']!r}")
            if isinstance(item.get("xyz_m"), (list, tuple)):
                coords = item["xyz_m"]
            elif isinstance(item.get("position"), (list, tuple)):
                coords = item["position"]
            else:
                coords = [item.get("x"), item.get("y"), item.get("z")]
        elif isinstance(item, (list, tuple)):
            coords = item
        else:
            raise GeometryError(f"{source}: ancla {i} no es objeto ni lista")
        if len(coords) != 3:
            raise GeometryError(f"{source}: ancla {aid} necesita x,y,z")
        x, y, z = (_number(v, f"{source}: ancla {aid}") for v in coords)
        if aid in seen:
            raise GeometryError(f"{source}: id de ancla repetido {aid}")
        seen.add(aid)
        out.append({"id": aid, "x": x, "y": y, "z": z})
    return out


def load_geometry(path):
    """Carga un fichero JSON de geometria y devuelve [{id,x,y,z}]."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise GeometryError(f"no se pudo leer {path}: {e}")
    except ValueError as e:
        raise GeometryError(f"{path}: JSON invalido: {e}")
    return parse_anchors(data, source=path)


def as_matrix(anchors):
    """Devuelve [(x,y,z), ...] en el orden dado."""
    return [(a["x"], a["y"], a["z"]) for a in anchors]
