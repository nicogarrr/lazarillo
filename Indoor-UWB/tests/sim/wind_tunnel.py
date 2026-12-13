#!/usr/bin/env python3
"""Primer orquestador del tunel de viento UWB.

Une casa (paredes/zonas/anclas), trayectoria ground truth, canal RangeSim,
solver de minimos cuadrados linealizado y metricas xy/z/tasa. No emula el
firmware ni sustituye al emulador DW3000: solo genera datos y evalua posicion.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

import numpy as np

try:
    from dw3000_sim import RangeSim
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from dw3000_sim import RangeSim

SCHEMA_VERSION = 1
TRAJECTORIES = ("static", "walk", "fall", "lie", "sit")
RATES_HZ = (1, 2, 5, 10, 15)
DEFAULT_Z = 1.2
FALL_SECONDS = 0.6
MIN_Z_SPAN = 0.10
MAX_TRAJECTORY_SAMPLES = 1_000_000
MAX_SEEDS = 10_000
_WALK_ZONE_WORDS = (
    "salon", "living", "pasillo", "hall", "corridor", "comedor", "sala",
    "estancia",
)


@dataclass(frozen=True)
class Trajectory:
    kind: str
    rate_hz: float
    times: np.ndarray
    positions: np.ndarray


def _norm_name(value):
    text = unicodedata.normalize("NFKD", str(value))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _finite_float(value, label):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number, got {value!r}")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number, got {value!r}")
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite, got {value!r}")
    return result


def _point2(value, label):
    if isinstance(value, dict):
        if "x" in value and "y" in value:
            return (_finite_float(value["x"], label + ".x"),
                    _finite_float(value["y"], label + ".y"))
        raise ValueError(f"{label} must contain x and y")
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return (_finite_float(value[0], label + "[0]"),
                _finite_float(value[1], label + "[1]"))
    raise ValueError(f"{label} must be a point [x, y], got {value!r}")


def _parse_polygon(value, label):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, dict):
        for key in ("polygon", "points", "vertices", "corners", "outline"):
            if key in value:
                return _parse_polygon(value[key], label + "." + key)
        if "rect" in value:
            return _parse_polygon(value["rect"], label + ".rect")
        if "bounds" in value:
            return _parse_polygon(value["bounds"], label + ".bounds")
        if all(key in value for key in ("x0", "y0", "x1", "y1")):
            return _parse_polygon(
                [value["x0"], value["y0"], value["x1"], value["y1"]],
                label + ".rect")
        return None
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        return None
    if all(isinstance(item, (int, float)) and not isinstance(item, bool)
           for item in value):
        if len(value) != 4:
            return None
        x0, y0, x1, y1 = (_finite_float(item, label) for item in value)
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
    points = [_point2(item, f"{label}[{i}]") for i, item in enumerate(value)]
    return np.array(points, float)


def _zone_from_value(name, value, index):
    polygon = _parse_polygon(value, f"zones[{name!r}]")
    if polygon is None:
        return None
    labels = []
    if isinstance(value, dict):
        labels = [value.get("kind"), value.get("type"), value.get("name")]
    norm = _norm_name(" ".join([str(name)] + [str(x) for x in labels if x]))
    xmin, ymin = np.min(polygon, axis=0)
    xmax, ymax = np.max(polygon, axis=0)
    if not (xmax > xmin and ymax > ymin):
        return None
    return {
        "name": str(name),
        "polygon": polygon,
        "bounds": (float(xmin), float(ymin), float(xmax), float(ymax)),
        "center": (float((xmin + xmax) / 2.0), float((ymin + ymax) / 2.0)),
        "norm": norm,
        "index": index,
    }


def _parse_zones(raw):
    zones = {}
    if raw is None:
        return zones
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, (list, tuple)):
        items = []
        for i, value in enumerate(raw):
            if isinstance(value, dict):
                name = value.get("name", value.get("id", f"zone{i}"))
            else:
                name = f"zone{i}"
            items.append((name, value))
    else:
        raise ValueError("house.zones must be an object or a list")
    for i, (name, value) in enumerate(items):
        zone = _zone_from_value(name, value, i)
        if zone is None:
            # Fail closed: a declared zone that does not parse (degenerate
            # rect, unknown shape) must not silently vanish from the house.
            raise ValueError(
                f"zones[{name!r}] is not a valid non-degenerate polygon/rect")
        if zone["name"] in zones:
            raise ValueError(f"duplicate zone name {zone['name']!r}")
        zones[zone["name"]] = zone
    return zones


def _parse_wall_points(value, label):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, dict):
        for key in ("points", "polyline", "vertices"):
            if key in value:
                return _parse_wall_points(value[key], label + "." + key)
        if all(key in value for key in ("x1", "y1", "x2", "y2")):
            return [
                _point2((value["x1"], value["y1"]), label + ".a"),
                _point2((value["x2"], value["y2"]), label + ".b"),
            ]
        if all(key in value for key in ("x0", "y0", "x1", "y1")):
            return [
                _point2((value["x0"], value["y0"]), label + ".a"),
                _point2((value["x1"], value["y1"]), label + ".b"),
            ]
        start = None
        end = None
        for key in ("a", "p1", "start", "from"):
            if key in value:
                start = _point2(value[key], label + "." + key)
                break
        for key in ("b", "p2", "end", "to"):
            if key in value:
                end = _point2(value[key], label + "." + key)
                break
        if start is not None and end is not None:
            return [start, end]
        return []
    if not isinstance(value, (list, tuple)):
        return []
    if len(value) >= 2 and all(isinstance(item, (list, tuple, dict))
                               for item in value):
        return [_point2(item, f"{label}[{i}]") for i, item in enumerate(value)]
    if len(value) >= 4 and all(isinstance(item, (int, float))
                               for item in value):
        return [_point2(value[:2], label), _point2(value[2:4], label)]
    return []


def _parse_walls(raw):
    walls = []
    if raw is None:
        return walls
    if isinstance(raw, dict):
        if "segments" in raw:
            raw = raw["segments"]
        elif any(key in raw for key in
                 ("a", "p1", "start", "x1", "x0")):
            raw = [raw]
        else:
            raw = list(raw.values())
    if not isinstance(raw, (list, tuple)):
        raise ValueError("house.walls must be a list")
    for i, value in enumerate(raw):
        points = _parse_wall_points(value, f"walls[{i}]")
        segments = [(p0, p1) for p0, p1 in zip(points, points[1:])
                    if p0 != p1]
        if not segments:
            # Fail closed: a declared wall that yields no segment (junk
            # entry, zero-length segment) must not silently vanish.
            raise ValueError(
                f"walls[{i}] does not describe a non-degenerate segment")
        walls.extend(segments)
    return walls


def _parse_anchor(value, index):
    label = f"anchors[{index}]"
    if isinstance(value, dict):
        for key in ("pos", "position", "location"):
            if key in value:
                return _parse_anchor(value[key], index)
        if all(key in value for key in ("x", "y", "z")):
            return (_finite_float(value["x"], label + ".x"),
                    _finite_float(value["y"], label + ".y"),
                    _finite_float(value["z"], label + ".z"))
        if all(key in value for key in ("x", "y")):
            z = value.get("z", 0.0)
            return (_finite_float(value["x"], label + ".x"),
                    _finite_float(value["y"], label + ".y"),
                    _finite_float(z, label + ".z"))
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return (_finite_float(value[0], label + "[0]"),
                _finite_float(value[1], label + "[1]"),
                _finite_float(value[2], label + "[2]"))
    raise ValueError(f"{label} must be [x, y, z] or an object with x/y/z")


def _parse_anchors(raw):
    if raw is None:
        return []
    if isinstance(raw, np.ndarray):
        raw = raw.tolist()
    if isinstance(raw, dict):
        values = list(raw.values())
    elif isinstance(raw, (list, tuple)):
        values = list(raw)
    else:
        raise ValueError("house.anchors must be a list or an object")
    return [_parse_anchor(value, i) for i, value in enumerate(values)]


def _parse_bounds(raw):
    if raw is None:
        return None
    if isinstance(raw, np.ndarray):
        raw = raw.tolist()
    if isinstance(raw, dict):
        if all(key in raw for key in ("xmin", "ymin", "xmax", "ymax")):
            values = [raw["xmin"], raw["ymin"], raw["xmax"], raw["ymax"]]
        elif "min" in raw and "max" in raw:
            values = list(raw["min"]) + list(raw["max"])
        elif "x" in raw and "y" in raw:
            values = list(raw["x"]) + list(raw["y"])
        else:
            return None
    elif isinstance(raw, (list, tuple)):
        if len(raw) == 2 and all(isinstance(item, (list, tuple, dict))
                                 for item in raw):
            values = list(_point2(raw[0], "bounds[0]")) + \
                list(_point2(raw[1], "bounds[1]"))
        elif len(raw) >= 4:
            values = list(raw[:4])
        else:
            return None
    else:
        return None
    xmin, ymin, xmax, ymax = (_finite_float(v, "bounds") for v in values)
    if not (xmax > xmin and ymax > ymin):
        raise ValueError("house.bounds must have xmax > xmin and ymax > ymin")
    return (xmin, ymin, xmax, ymax)


def _infer_bounds(anchors, zones):
    points = [[x, y] for x, y, _ in anchors]
    for zone in zones.values():
        points.extend(zone["polygon"].tolist())
    arr = np.asarray(points, float)
    xmin, ymin = np.min(arr, axis=0)
    xmax, ymax = np.max(arr, axis=0)
    if xmax <= xmin:
        xmin -= 0.5
        xmax += 0.5
    if ymax <= ymin:
        ymin -= 0.5
        ymax += 0.5
    return (float(xmin), float(ymin), float(xmax), float(ymax))


def normalize_house(raw, source="<memory>"):
    if not isinstance(raw, dict):
        raise ValueError(f"house JSON must be an object, got {type(raw).__name__}")
    anchors = _parse_anchors(raw.get("anchors"))
    if not anchors:
        raise ValueError(f"house {source!r} has no anchors")
    zones = _parse_zones(raw.get("zones"))
    walls = _parse_walls(raw.get("walls"))
    bounds = _parse_bounds(raw.get("bounds"))
    if bounds is None:
        bounds = _infer_bounds(anchors, zones)
    ceiling_raw = raw.get("ceiling_m", raw.get("ceiling"))
    if ceiling_raw is None:
        ceiling_m = max(z for _, _, z in anchors) + 0.5
    else:
        ceiling_m = _finite_float(ceiling_raw, "house.ceiling_m")
    if ceiling_m <= 0.0:
        raise ValueError("house.ceiling_m must be positive")
    if len(set(anchors)) != len(anchors):
        raise ValueError("house.anchors contains duplicate positions")
    for i, (_, _, anchor_z) in enumerate(anchors):
        if anchor_z < 0.0 or anchor_z > ceiling_m:
            raise ValueError(
                f"anchors[{i}].z={anchor_z} outside [0, ceiling_m="
                f"{ceiling_m}]")
    return {
        "_normalized": True,
        "name": str(raw.get("name", os.path.basename(str(source)))),
        "source": str(source),
        "anchors": anchors,
        "zones": zones,
        "walls": walls,
        "bounds": bounds,
        "ceiling_m": float(ceiling_m),
    }


def load_house(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid house JSON {path!r}: {exc}") from exc
    return normalize_house(raw, source=path)


def ensure_house(house):
    if isinstance(house, (str, os.PathLike)):
        return load_house(house)
    if isinstance(house, dict):
        if house.get("_normalized") is True and all(
                key in house for key in
                ("anchors", "zones", "walls", "bounds", "ceiling_m")):
            return house
        return normalize_house(house, source=house.get("source", "<memory>"))
    raise ValueError("house must be a path or a dict")


def example_house():
    return {
        "name": "example_house",
        "bounds": [0.0, 0.0, 8.0, 6.0],
        "ceiling_m": 2.7,
        "walls": [
            [[0.0, 4.0], [2.5, 4.0]],
            [[3.5, 4.0], [8.0, 4.0]],
        ],
        "zones": {
            "salon": {"rect": [0.5, 0.5, 5.0, 3.8]},
            "pasillo": {"rect": [0.5, 4.2, 7.5, 5.6]},
            "dormitorio": {"rect": [5.2, 0.5, 7.5, 3.8]},
        },
        "anchors": [
            {"id": "A1", "x": 0.5, "y": 0.5, "z": 2.4},
            {"id": "A2", "x": 7.5, "y": 0.5, "z": 2.4},
            {"id": "A3", "x": 7.5, "y": 5.5, "z": 2.4},
            {"id": "A4", "x": 0.5, "y": 5.5, "z": 2.4},
            {"id": "A5", "x": 4.0, "y": 3.0, "z": 0.3},
            {"id": "A6", "x": 4.0, "y": 1.5, "z": 2.6},
        ],
    }


def _is_walk_zone(zone):
    # Whole-token match: substring matching made e.g. "ensalada" a walk
    # zone because it contains "sala".
    return any(word in zone["norm"].split() for word in _WALK_ZONE_WORDS)


def _preferred_zone_center(house):
    for zone in house["zones"].values():
        if _is_walk_zone(zone):
            return zone["center"]
    xmin, ymin, xmax, ymax = house["bounds"]
    return ((xmin + xmax) / 2.0, (ymin + ymax) / 2.0)


def _default_prior(house):
    cx, cy = _preferred_zone_center(house)
    ceiling = house["ceiling_m"]
    z = min(DEFAULT_Z, max(0.05, ceiling - 0.1))
    return np.array([cx, cy, z], float)


def _rect_waypoints(bounds, inset_ratio=0.15):
    xmin, ymin, xmax, ymax = bounds
    margin_x = min(0.5, (xmax - xmin) * inset_ratio)
    margin_y = min(0.5, (ymax - ymin) * inset_ratio)
    x0, x1 = xmin + margin_x, xmax - margin_x
    y0, y1 = ymin + margin_y, ymax - margin_y
    if x1 <= x0:
        x0, x1 = xmin, xmax
    if y1 <= y0:
        y0, y1 = ymin, ymax
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _walk_waypoints(house):
    preferred = [zone for zone in house["zones"].values()
                 if _is_walk_zone(zone)]
    if len(preferred) >= 2:
        points = [zone["center"] for zone in preferred]
        points.append(points[0])
        return points
    if len(preferred) == 1:
        return _rect_waypoints(preferred[0]["bounds"])
    if house["zones"]:
        zones = sorted(house["zones"].values(), key=lambda z: z["index"])
        if len(zones) == 1:
            return _rect_waypoints(zones[0]["bounds"])
        points = [zone["center"] for zone in zones]
        points.append(points[0])
        return points
    return _rect_waypoints(house["bounds"])


def _polyline_position(waypoints, distance):
    segments = []
    total = 0.0
    for p0, p1 in zip(waypoints, waypoints[1:]):
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if length > 1e-12:
            segments.append((total, total + length, p0, p1))
            total += length
    if not segments:
        return float(waypoints[0][0]), float(waypoints[0][1])
    s = distance % total
    for s0, s1, p0, p1 in segments:
        if s0 <= s <= s1:
            frac = (s - s0) / max(s1 - s0, 1e-12)
            return (p0[0] + (p1[0] - p0[0]) * frac,
                    p0[1] + (p1[1] - p0[1]) * frac)
    p0, p1 = segments[-1][2], segments[-1][3]
    return float(p1[0]), float(p1[1])


def _clamp_height(value, ceiling_m, label):
    value = _finite_float(value, label)
    if value < 0.0 or value > ceiling_m:
        raise ValueError(f"{label} must be within [0, {ceiling_m}] m")
    return value


def generate_trajectory(house, kind="static", duration=60.0, rate_hz=5.0,
                        speed=1.0, static_position=None, z=None):
    house = ensure_house(house)
    if kind not in TRAJECTORIES:
        raise ValueError(f"unknown trajectory {kind!r}; choose from {TRAJECTORIES}")
    duration = _finite_float(duration, "duration")
    rate_hz = _finite_float(rate_hz, "rate_hz")
    speed = _finite_float(speed, "speed")
    if duration <= 0.0:
        raise ValueError("duration must be positive")
    if rate_hz <= 0.0:
        raise ValueError("rate_hz must be positive")
    if speed <= 0.0:
        raise ValueError("speed must be positive")
    # Fail closed on absurd sizes instead of allocating/hanging: the API
    # accepted any positive duration/rate (duration=1e9 at rate=1e6 is a
    # 1e15-sample trajectory). 1e6 samples is ~18 h at 15 Hz, far beyond
    # any harness run; raise rather than silently truncating the run.
    if duration * rate_hz > MAX_TRAJECTORY_SAMPLES:
        raise ValueError(
            f"duration*rate_hz={duration * rate_hz:.0f} samples exceeds "
            f"the {MAX_TRAJECTORY_SAMPLES} sample cap")
    n_samples = max(1, int(round(duration * rate_hz)))
    times = np.arange(n_samples, dtype=float) / rate_hz
    ceiling = house["ceiling_m"]
    base_z = min(DEFAULT_Z, max(0.05, ceiling - 0.1))
    if static_position is None:
        cx, cy = _preferred_zone_center(house)
        static_position = (cx, cy, base_z)
    elif isinstance(static_position, np.ndarray):
        static_position = static_position.tolist()
    if (not isinstance(static_position, (list, tuple))
            or len(static_position) not in (2, 3)):
        raise ValueError(
            "static_position must be (x, y) or (x, y, z), got "
            f"{static_position!r}")
    if len(static_position) == 2:
        static_position = (static_position[0], static_position[1], base_z)
    sx = _finite_float(static_position[0], "static_position.x")
    sy = _finite_float(static_position[1], "static_position.y")
    sz = _finite_float(static_position[2], "static_position.z")
    if kind != "walk":
        # Ground truth outside the house only produces held-prior metrics;
        # reject it instead of reporting a meaningless fix_rate=0 run.
        xmin, ymin, xmax, ymax = house["bounds"]
        if not (xmin <= sx <= xmax and ymin <= sy <= ymax):
            raise ValueError(
                f"static_position ({sx}, {sy}) outside house bounds "
                f"{house['bounds']}")
    if z is not None:
        sz = _clamp_height(z, ceiling, "z")
    positions = np.zeros((n_samples, 3), dtype=float)

    if kind == "static":
        sz = _clamp_height(sz, ceiling, "z")
        positions[:, 0] = sx
        positions[:, 1] = sy
        positions[:, 2] = sz
    elif kind == "walk":
        waypoints = _walk_waypoints(house)
        walk_z = _clamp_height(sz if z is not None else base_z, ceiling, "z")
        for i, t in enumerate(times):
            px, py = _polyline_position(waypoints, t * speed)
            positions[i] = (px, py, walk_z)
    elif kind == "fall":
        standing_z = _clamp_height(
            sz if z is not None else min(1.5, ceiling - 0.05),
            ceiling, "z")
        floor_z = 0.15
        if standing_z < floor_z:
            raise ValueError("fall standing height must be >= floor height")
        start = min(1.0, max(0.0, duration * 0.1))
        for i, t in enumerate(times):
            if t <= start:
                height = standing_z
            elif t >= start + FALL_SECONDS:
                height = floor_z
            else:
                frac = (t - start) / FALL_SECONDS
                smooth = frac * frac * (3.0 - 2.0 * frac)
                height = standing_z + (floor_z - standing_z) * smooth
            positions[i] = (sx, sy, height)
    elif kind == "lie":
        lie_z = _clamp_height(
            sz if z is not None else min(0.2, ceiling),
            ceiling, "z")
        positions[:, 0] = sx
        positions[:, 1] = sy
        positions[:, 2] = lie_z
    elif kind == "sit":
        sit_z = _clamp_height(
            sz if z is not None else min(0.75, ceiling),
            ceiling, "z")
        positions[:, 0] = sx
        positions[:, 1] = sy
        positions[:, 2] = sit_z

    if not np.all(np.isfinite(positions)):
        raise RuntimeError("trajectory contains non-finite ground truth")
    return Trajectory(kind=kind, rate_hz=rate_hz, times=times,
                      positions=positions)


def _solution_in_limits(solution, bounds, ceiling_m):
    if ceiling_m is not None:
        if solution[2] < -0.25 or solution[2] > ceiling_m + 0.25:
            return False
    if bounds is not None:
        xmin, ymin, xmax, ymax = bounds
        if (solution[0] < xmin - 0.5 or solution[0] > xmax + 0.5 or
                solution[1] < ymin - 0.5 or solution[1] > ymax + 0.5):
            return False
    return True


def solve_position(anchors, ranges, valid, prior, bounds=None, ceiling_m=None,
                   min_anchors=4):
    anchors = np.asarray(anchors, dtype=float)
    ranges = np.asarray(ranges, dtype=float)
    valid = np.asarray(valid, dtype=bool)
    prior = np.asarray(prior, dtype=float)
    if anchors.ndim != 2 or anchors.shape[1] != 3:
        raise ValueError(f"anchors must have shape (N, 3), got {anchors.shape}")
    if ranges.shape != (anchors.shape[0],) or valid.shape != ranges.shape:
        raise ValueError(
            "ranges and valid must have one entry per anchor, got "
            f"{ranges.shape} and {valid.shape} for {anchors.shape[0]} anchors")
    if prior.shape != (3,) or not np.all(np.isfinite(prior)):
        raise ValueError(f"prior must be a finite (x, y, z), got {prior!r}")
    if isinstance(min_anchors, bool) or int(min_anchors) != min_anchors \
            or min_anchors < 4:
        raise ValueError("min_anchors must be an integer >= 4 for a 3D fix")
    candidates = valid & np.isfinite(ranges) & (ranges > 0.0)
    idx = np.flatnonzero(candidates)
    if idx.size < min_anchors:
        return prior.copy(), False, int(idx.size)
    used = anchors[idx]
    dist = ranges[idx]
    if np.ptp(used[:, 2]) < MIN_Z_SPAN:
        return prior.copy(), False, int(idx.size)
    ref = int(np.argmin(np.linalg.norm(used - prior[None, :], axis=1)))
    ar = used[ref]
    dr = dist[ref]
    a = np.delete(used, ref, axis=0)
    d = np.delete(dist, ref)
    A = 2.0 * (a - ar)
    b = dr * dr - d * d + np.sum(a * a, axis=1) - np.sum(ar * ar)
    try:
        solution, _, rank, singular = np.linalg.lstsq(A, b, rcond=None)
    except np.linalg.LinAlgError:
        return prior.copy(), False, int(idx.size)
    if rank < 3 or singular.size < 3 or not np.all(np.isfinite(solution)):
        return prior.copy(), False, int(idx.size)
    tol = 1e-4 * max(float(singular[0]), 1.0)
    if float(singular[-1]) <= tol:
        return prior.copy(), False, int(idx.size)
    if not _solution_in_limits(solution, bounds, ceiling_m):
        return prior.copy(), False, int(idx.size)
    return solution, True, int(idx.size)


def solve_position_robust(anchors, ranges, valid, prior, bounds=None,
                          ceiling_m=None, rssi=None, huber_delta_m=0.10,
                          iterations=12):
    """Nonlinear Huber Gauss-Newton refinement of the linearized fix.

    The linearized solver squares the ranges, which amplifies noise when
    the vertical geometry is weak: harness conclusions about anchor
    geometry are then confounded by solver artefacts (measured: with the
    low anchor dead, linearized RMSE z was ~0.70 m vs ~0.06 m here on the
    same simulated channel). This solver starts from the linearized
    solution *without* the bounds/ceiling gate (so a fix the linearized
    step throws outside can still converge back inside), refines the true
    range residuals with Huber weights (outlier/NLOS anchors are
    down-weighted, not trusted), and only then applies the same
    bounds/ceiling gate as solve_position. Coplanar geometry still
    returns no fix. It is a harness solver, not the firmware solver, and
    says nothing about physical fidelity.
    """
    anchors = np.asarray(anchors, dtype=float)
    ranges = np.asarray(ranges, dtype=float)
    valid = np.asarray(valid, dtype=bool)
    prior = np.asarray(prior, dtype=float)
    if prior.shape != (3,) or not np.all(np.isfinite(prior)):
        raise ValueError(f"prior must be a finite (x, y, z), got {prior!r}")
    delta = _finite_float(huber_delta_m, "huber_delta_m")
    if delta <= 0.0:
        raise ValueError("huber_delta_m must be positive")
    candidates = valid & np.isfinite(ranges) & (ranges > 0.0)
    idx = np.flatnonzero(candidates)
    if idx.size < 4 or np.ptp(anchors[idx, 2]) < MIN_Z_SPAN:
        return prior.copy(), False, int(idx.size)
    start, started, _ = solve_position(anchors, ranges, valid, prior)
    # This unbounded solve also checks rank and conditioning. A tilted
    # plane can pass MIN_Z_SPAN; refining the prior would pick one of
    # two mirror solutions and report it as an observed 3D position.
    if not started:
        return prior.copy(), False, int(idx.size)
    x = start.copy()
    used = anchors[idx]
    dist = ranges[idx]
    for _ in range(int(iterations)):
        diff = x[None, :] - used
        norm = np.maximum(np.linalg.norm(diff, axis=1), 1e-9)
        residual = norm - dist
        jac = diff / norm[:, None]
        weight = np.where(np.abs(residual) <= delta, 1.0,
                          delta / np.maximum(np.abs(residual), 1e-9))
        root_w = np.sqrt(weight)
        jac_w = jac * root_w[:, None]
        try:
            step = np.linalg.solve(
                jac_w.T @ jac_w + 1e-9 * np.eye(3),
                -(jac_w.T @ (residual * root_w)))
        except np.linalg.LinAlgError:
            break
        if not np.all(np.isfinite(step)):
            break
        step_norm = float(np.linalg.norm(step))
        if step_norm > 1.0:
            step = step / step_norm
        x = x + step
        if step_norm < 1e-7:
            break
    if not np.all(np.isfinite(x)) or not _solution_in_limits(
            x, bounds, ceiling_m):
        return prior.copy(), False, int(idx.size)
    return x, True, int(idx.size)


def _expand_bias_anchor(value, n_anchors):
    if value is None:
        return [0.0] * n_anchors
    if np.isscalar(value):
        return [_finite_float(value, "bias_anchor")] * n_anchors
    values = list(value)
    if len(values) != n_anchors:
        raise ValueError(
            f"bias_anchor has {len(values)} values for {n_anchors} anchors")
    return [_finite_float(v, "bias_anchor") for v in values]


def _validate_probability(value, label):
    value = _finite_float(value, label)
    if value < 0.0 or value > 1.0:
        raise ValueError(f"{label} must be within [0, 1]")
    return value


def _parse_body(value):
    """Fixed body obstacle (x, y, radius); it does not move with the tag.

    A bare radius places the obstacle at (0, 0) -- that is the RangeSim
    contract, kept for compatibility, and is declared in the run output
    warnings so it is never mistaken for wearer body shadowing.
    """
    if value is None:
        return None
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        parsed = (0.0, 0.0, _finite_float(value, "body radius"))
    elif isinstance(value, (list, tuple)) and len(value) == 2:
        parsed = (_finite_float(value[0], "body.x"),
                  _finite_float(value[1], "body.y"), 0.35)
    elif isinstance(value, (list, tuple)) and len(value) == 3:
        parsed = (_finite_float(value[0], "body.x"),
                  _finite_float(value[1], "body.y"),
                  _finite_float(value[2], "body radius"))
    else:
        raise ValueError("body must be null, a radius, or (x, y[, radius])")
    if parsed[2] <= 0.0:
        raise ValueError("body radius must be positive")
    return parsed


def _validate_dead(dead, n_anchors):
    if dead is None:
        return frozenset()
    if isinstance(dead, (str, bytes)) or not hasattr(dead, "__iter__"):
        raise ValueError("dead must be an iterable of anchor indices")
    result = set()
    for value in dead:
        if isinstance(value, bool) or not isinstance(
                value, (int, np.integer)):
            raise ValueError(
                f"dead anchor index must be an integer, got {value!r}")
        if not 0 <= int(value) < n_anchors:
            raise ValueError(
                f"dead anchor index {int(value)} outside "
                f"[0, {n_anchors})")
        result.add(int(value))
    return frozenset(result)


def _validate_nlos_bias(value):
    if isinstance(value, (str, bytes)) or not hasattr(value, "__len__") \
            or len(value) != 2:
        raise ValueError("nlos_bias must be (min, max)")
    low = _finite_float(value[0], "nlos_bias[0]")
    high = _finite_float(value[1], "nlos_bias[1]")
    if low < 0.0 or high < low:
        raise ValueError(
            "nlos_bias must satisfy 0 <= min <= max (NLOS bias is "
            f"positive in this model), got ({low}, {high})")
    return (low, high)


def _resolve_solver(solver):
    """Return (callable_or_None_for_ls, name)."""
    if solver is None or solver == "ls":
        return None, "ls"
    if solver == "robust":
        return solve_position_robust, "robust"
    if callable(solver):
        return solver, "custom"
    raise ValueError("solver must be None, 'ls', 'robust' or a callable")


def run_seed(house, trajectory, seed=0, sigma_los=0.10, p_nlos=0.0,
             nlos_bias=(0.10, 0.50), sigma_nlos=0.15, p_drop=0.0,
             bias_anchor=None, body=None, dead=None, p_out=0.0,
             clock_drift=False, k_el=0.0, prior=None, collect_fixes=False,
             solver=None, sweep_ms=0.0):
    house = ensure_house(house)
    if not isinstance(trajectory, Trajectory):
        raise ValueError("trajectory must be a Trajectory from generate_trajectory")
    anchors = np.asarray(house["anchors"], dtype=float)
    if anchors.size == 0:
        raise ValueError("cannot run without anchors")
    truth = np.asarray(trajectory.positions, dtype=float)
    if truth.ndim != 2 or truth.shape[1] != 3 or truth.shape[0] == 0:
        raise ValueError("trajectory must provide non-empty (N, 3) ground truth")
    if not np.all(np.isfinite(truth)):
        raise ValueError("trajectory ground truth contains non-finite values")
    sigma_los = _finite_float(sigma_los, "sigma_los")
    sigma_nlos = _finite_float(sigma_nlos, "sigma_nlos")
    if sigma_los < 0.0 or sigma_nlos < 0.0:
        raise ValueError("sigma_los and sigma_nlos must be nonnegative")
    p_nlos = _validate_probability(p_nlos, "p_nlos")
    p_drop = _validate_probability(p_drop, "p_drop")
    p_out = _validate_probability(p_out, "p_out")
    k_el = _finite_float(k_el, "k_el")
    sweep_ms = _finite_float(sweep_ms, "sweep_ms")
    if sweep_ms < 0.0:
        raise ValueError("sweep_ms must be nonnegative")
    nlos_bias = _validate_nlos_bias(nlos_bias)
    biases = _expand_bias_anchor(bias_anchor, len(anchors))
    body = _parse_body(body)
    dead = _validate_dead(dead, len(anchors))
    solver_fn, solver_name = _resolve_solver(solver)
    prior_value = _default_prior(house) if prior is None else np.asarray(
        prior, dtype=float).reshape(3)
    if not np.all(np.isfinite(prior_value)):
        raise ValueError("prior contains non-finite values")

    sim = RangeSim(
        house["anchors"], sigma_los=sigma_los, p_nlos=p_nlos,
        nlos_bias=nlos_bias, sigma_nlos=sigma_nlos, p_drop=p_drop,
        dead=dead, seed=seed, bias_anchor=biases, p_out=p_out,
        clock_drift=clock_drift, k_el=k_el, body=body,
    )
    n_samples = truth.shape[0]
    estimates = np.zeros_like(truth)
    valid_flags = np.zeros(n_samples, dtype=bool)
    used_counts = np.zeros(n_samples, dtype=int)
    available_counts = np.zeros(n_samples, dtype=int)
    anchor_residuals = [[] for _ in range(len(anchors))]
    last = prior_value.copy()
    fixes = []

    times = np.asarray(trajectory.times, dtype=float)
    for k in range(n_samples):
        px, py, pz = truth[k]
        if sweep_ms > 0.0 and len(anchors) > 1:
            # Barrido secuencial: el firmware recorre las anclas dentro del
            # slot TDMA (33 ms en uwb_tag.ino), no las mide a la vez. El
            # ancla i se mide en t + sweep*i/(n-1); la verdad se interpola
            # entre muestras (fuera de rango, se sujeta al extremo).
            offsets = (sweep_ms / 1000.0) * np.arange(len(anchors)) / (len(anchors) - 1)
            sample_t = times[k] + offsets
            positions = [tuple(float(np.interp(t, times, truth[:, c]))
                               for c in range(3)) for t in sample_t]
            measured, rssi, responded = sim.cycle(px, py, pz, positions=positions)
        else:
            measured, rssi, responded = sim.cycle(px, py, pz)
        valid = [bool(responded[i]) and math.isfinite(measured[i])
                 and measured[i] > 0.0 for i in range(len(anchors))]
        # Count usable ranges before a solver filters its own subset.
        available_counts[k] = sum(valid)
        if solver_fn is None:
            solution, fixed, n_used = solve_position(
                anchors, measured, valid, last, bounds=house["bounds"],
                ceiling_m=house["ceiling_m"])
        else:
            solution, fixed, n_used = solver_fn(
                anchors, measured, valid, last, bounds=house["bounds"],
                ceiling_m=house["ceiling_m"], rssi=rssi)
        solution = np.asarray(solution, dtype=float)
        if solution.shape != (3,) or (fixed and not np.all(
                np.isfinite(solution))):
            raise ValueError(
                "solver must return a finite (x, y, z) when it claims a fix")
        if isinstance(n_used, bool) or int(n_used) != n_used or n_used < 0:
            raise ValueError("solver must return a nonnegative n_used")
        if fixed:
            last = solution.copy()
            estimates[k] = solution
        else:
            estimates[k] = last
        valid_flags[k] = fixed
        # "used" counts anchors in accepted fixes only; rejected samples
        # used none, however many ranges were available.
        used_counts[k] = int(n_used) if fixed else 0
        # Residual de canal contra la posicion en el instante de cada
        # medida (con barrido, no contra truth[k]: el skew es error de
        # posicion, no sesgo del canal).
        if sweep_ms > 0.0 and len(anchors) > 1:
            true_ranges = np.linalg.norm(
                anchors - np.asarray(positions, dtype=float), axis=1)
        else:
            true_ranges = np.linalg.norm(anchors - truth[k][None, :], axis=1)
        for i in range(len(anchors)):
            if valid[i]:
                anchor_residuals[i].append(float(measured[i] - true_ranges[i]))
        if collect_fixes:
            fixes.append({
                "seed": int(seed),
                "t_s": float(trajectory.times[k]),
                "x_true": float(px),
                "y_true": float(py),
                "z_true": float(pz),
                "x_est": float(estimates[k, 0]),
                "y_est": float(estimates[k, 1]),
                "z_est": float(estimates[k, 2]),
                "fix_valid": bool(fixed),
                "n_used": int(used_counts[k]),
            })

    err = estimates - truth
    err_xy = np.sqrt(err[:, 0] ** 2 + err[:, 1] ** 2)
    rmse_xy = float(np.sqrt(np.mean(err_xy ** 2)))
    rmse_z = float(np.sqrt(np.mean(err[:, 2] ** 2)))
    bias_z = float(np.mean(err[:, 2]))
    p95_xy = float(np.percentile(err_xy, 95.0))
    p95_z = float(np.percentile(np.abs(err[:, 2]), 95.0))
    # Legacy metrics above include held-prior estimates on no-fix samples.
    # The *_valid metrics score accepted fixes only (None when there are
    # none) so geometry/channel comparisons are not polluted by the prior.
    if np.any(valid_flags):
        verr = err[valid_flags]
        verr_xy = err_xy[valid_flags]
        valid_metrics = {
            "rmse_xy_valid": float(np.sqrt(np.mean(verr_xy ** 2))),
            "rmse_z_valid": float(np.sqrt(np.mean(verr[:, 2] ** 2))),
            "bias_z_valid": float(np.mean(verr[:, 2])),
            "p95_xy_valid": float(np.percentile(verr_xy, 95.0)),
            "p95_z_valid": float(np.percentile(np.abs(verr[:, 2]), 95.0)),
        }
    else:
        valid_metrics = {key: None for key in (
            "rmse_xy_valid", "rmse_z_valid", "bias_z_valid",
            "p95_xy_valid", "p95_z_valid")}
    for name, value in (("rmse_xy", rmse_xy), ("rmse_z", rmse_z),
                        ("bias_z", bias_z), ("p95_xy", p95_xy),
                        ("p95_z", p95_z)):
        if not math.isfinite(value):
            raise RuntimeError(f"metric {name} is not finite")

    per_anchor = []
    for i, anchor in enumerate(house["anchors"]):
        residuals = np.asarray(anchor_residuals[i], dtype=float)
        per_anchor.append({
            "index": i,
            "anchor": [float(anchor[0]), float(anchor[1]), float(anchor[2])],
            "n": int(residuals.size),
            "bias": float(np.mean(residuals)) if residuals.size else None,
            # Sample sigma; undefined (None) below 2 residuals instead of
            # a misleading 0.0 from a single sample.
            "sigma": float(np.std(residuals, ddof=1))
            if residuals.size > 1 else None,
        })

    result = {
        "seed": int(seed),
        "solver": solver_name,
        "trajectory": trajectory.kind,
        "rate_hz": float(trajectory.rate_hz),
        "n_samples": int(n_samples),
        "n_valid": int(np.sum(valid_flags)),
        "fix_rate": float(np.mean(valid_flags)),
        "mean_anchors_used": float(np.mean(used_counts)),
        "mean_anchors_available": float(np.mean(available_counts)),
        "rmse_xy": rmse_xy,
        "rmse_z": rmse_z,
        "bias_z": bias_z,
        "p95_xy": p95_xy,
        "p95_z": p95_z,
        "per_anchor": per_anchor,
        "sweep_ms": float(sweep_ms),
    }
    result.update(valid_metrics)
    if collect_fixes:
        result["fixes"] = fixes
    return result


def _parse_seeds(value):
    if isinstance(value, bool):
        raise ValueError("seeds must be a count, a list or 'a,b,c'")
    if isinstance(value, (int, np.integer)):
        if value <= 0:
            raise ValueError("seeds must be positive")
        return list(range(int(value)))
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("seeds must not be empty")
        if "," in text:
            parts = [part.strip() for part in text.split(",")]
            if any(not part for part in parts):
                raise ValueError(f"seeds list has an empty entry: {value!r}")
            seeds = [int(part) for part in parts]
        else:
            count = int(text)
            if count <= 0:
                raise ValueError("seeds must be positive")
            return list(range(count))
    elif isinstance(value, (list, tuple, np.ndarray)):
        seeds = []
        for seed in value:
            if isinstance(seed, bool) or not isinstance(
                    seed, (int, np.integer)):
                raise ValueError(f"seed must be an integer, got {seed!r}")
            seeds.append(int(seed))
    else:
        raise ValueError("seeds must be a count, a list or 'a,b,c'")
    if not seeds:
        raise ValueError("seeds must not be empty")
    if len(set(seeds)) != len(seeds):
        # Duplicated seeds would double-count one run in the summary.
        raise ValueError(f"seeds contains duplicates: {seeds}")
    return seeds


def _summary(results):
    fields = ("rmse_xy", "rmse_z", "bias_z", "p95_xy", "p95_z", "fix_rate",
              "rmse_xy_valid", "rmse_z_valid", "bias_z_valid",
              "p95_xy_valid", "p95_z_valid")
    summary = {"n_seeds": len(results)}
    for field in fields:
        values = [float(r[field]) for r in results
                  if r.get(field) is not None and math.isfinite(r[field])]
        if values:
            summary[field] = {
                "mean": float(np.mean(values)),
                "std": float(np.std(values)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "n": len(values),
            }
        else:
            summary[field] = {"mean": None, "std": None, "min": None,
                              "max": None, "n": 0}
    return summary


def run_wind_tunnel(house, trajectory="static", duration=60.0, rate_hz=5.0,
                    seeds=5, speed=1.0, static_position=None, z=None,
                    sigma_los=0.10, p_nlos=0.0, nlos_bias=(0.10, 0.50),
                    sigma_nlos=0.15, p_drop=0.0, bias_anchor=None, body=None,
                    dead=None, p_out=0.0, clock_drift=False, k_el=0.0,
                    prior=None, collect_fixes=False, solver=None, sweep_ms=0.0):
    house = ensure_house(house)
    seed_list = _parse_seeds(seeds)
    if len(seed_list) > MAX_SEEDS:
        raise ValueError(f"seeds count {len(seed_list)} exceeds the {MAX_SEEDS} cap")
    traj = generate_trajectory(
        house, kind=trajectory, duration=duration, rate_hz=rate_hz,
        speed=speed, static_position=static_position, z=z)
    results = []
    for seed in seed_list:
        results.append(run_seed(
            house, traj, seed=seed, sigma_los=sigma_los, p_nlos=p_nlos,
            nlos_bias=nlos_bias, sigma_nlos=sigma_nlos, p_drop=p_drop,
            bias_anchor=bias_anchor, body=body, dead=dead, p_out=p_out,
            clock_drift=clock_drift, k_el=k_el, prior=prior,
            collect_fixes=collect_fixes, solver=solver, sweep_ms=sweep_ms))
    _, solver_name = _resolve_solver(solver)
    dead_set = _validate_dead(dead, len(house["anchors"]))
    warnings = []
    if house["walls"]:
        warnings.append(
            "walls_not_modelled: house walls are parsed and counted but "
            "the RangeSim channel ignores them; NLOS is the random "
            "p_nlos process, not wall geometry")
    if body is not None:
        warnings.append(
            "body_fixed_obstacle: body is a fixed (x, y, radius) obstacle "
            "and does not move with the tag; it is not wearer shadowing")
    if len(house["anchors"]) < 4:
        warnings.append(
            "fewer_than_4_anchors: a 3D fix is impossible, fix_rate "
            "will be 0")
    anchor_z = [anchor[2] for anchor in house["anchors"]]
    if max(anchor_z) - min(anchor_z) < MIN_Z_SPAN:
        warnings.append(
            "low_z_span: anchors are (near-)coplanar, z is not "
            "observable and fixes are rejected")
    xmin, ymin, xmax, ymax = house["bounds"]
    if any(not (xmin <= ax <= xmax and ymin <= ay <= ymax)
           for ax, ay, _ in house["anchors"]):
        warnings.append("anchors_outside_bounds: at least one anchor "
                        "lies outside the house bounds")
    if dead_set:
        warnings.append(f"dead_anchors: {sorted(dead_set)}")
    return {
        "schema_version": SCHEMA_VERSION,
        # Evidence label per docs/TUNEL_VIENTO.md: this harness is
        # simulated end to end; it is not HIL, field or clinical data.
        "source": "SIMULADO",
        "solver": solver_name,
        "model_limitations": [
            "RangeSim channel + harness solver; no firmware, radio, SPI, "
            "FreeRTOS or Wi-Fi timing is modelled",
            "walls and zones do not affect the channel (zones only "
            "place trajectories); NLOS/body are parametric processes, "
            "not a measured room",
            "no physical fidelity is claimed: numbers compare harness "
            "configurations under the stated model only",
        ],
        "warnings": warnings,
        "house": {
            "name": house["name"],
            "source": house["source"],
            "n_anchors": len(house["anchors"]),
            "anchors": [[float(v) for v in anchor]
                        for anchor in house["anchors"]],
            "n_zones": len(house["zones"]),
            "zones": sorted(house["zones"]),
            "n_walls": len(house["walls"]),
            "bounds": [float(v) for v in house["bounds"]],
            "ceiling_m": float(house["ceiling_m"]),
        },
        "trajectory": {
            "kind": traj.kind,
            "duration_s": float(duration),
            "rate_hz": float(traj.rate_hz),
            "n_samples": int(traj.positions.shape[0]),
            "speed_mps": float(speed),
            "static_position": (
                [float(v) for v in static_position]
                if static_position is not None else None),
            "z": float(z) if z is not None else None,
        },
        "channel": {
            "sigma_los": float(sigma_los),
            "p_nlos": float(p_nlos),
            "nlos_bias": [float(v) for v in _validate_nlos_bias(nlos_bias)],
            "sigma_nlos": float(sigma_nlos),
            "p_drop": float(p_drop),
            "bias_anchor": _expand_bias_anchor(bias_anchor,
                                              len(house["anchors"])),
            "body": list(_parse_body(body)) if body is not None else None,
            "dead": sorted(dead_set),
            "p_out": float(p_out),
            "clock_drift": bool(clock_drift),
            "k_el": float(k_el),
            "sweep_ms": float(sweep_ms),
        },
        "seeds": seed_list,
        "results": results,
        "summary": _summary(results),
    }


def _json_safe(value):
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"non-finite value in result: {value!r}")
    return value


def write_fixes_csv(path, result):
    if not any(item.get("fixes") for item in result.get("results", [])):
        raise ValueError(
            "no fixes to write: run with collect_fixes=True first")
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    columns = ("seed", "t_s", "x_true", "y_true", "z_true",
               "x_est", "y_est", "z_est", "fix_valid", "n_used")
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for item in result["results"]:
            for fix in item.get("fixes", []):
                writer.writerow({key: fix[key] for key in columns})


def _parse_optional_float_list(text, label):
    if text is None:
        return None
    values = [part.strip() for part in str(text).split(",") if part.strip()]
    if not values:
        return None
    return [_finite_float(value, label) for value in values]


def _parse_dead(text):
    if text is None or not str(text).strip():
        return None
    # Strict integers: "1.5" must not silently truncate to anchor 1.
    return [int(part.strip()) for part in str(text).split(",")]


def _parse_nlos_bias_cli(text):
    if text is None:
        return (0.10, 0.50)
    values = _parse_optional_float_list(text, "nlos_bias")
    if values is None or len(values) != 2:
        raise ValueError("--nlos-bias must be 'min,max' in metres")
    return _validate_nlos_bias(values)


def _parse_body_cli(text):
    if text is None or str(text).strip().lower() in ("", "none", "null"):
        return None
    values = _parse_optional_float_list(text, "body")
    if not values:
        return None
    return _parse_body(values)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Orquestador del tunel de viento UWB (simulado, sin hardware)")
    parser.add_argument("--house", required=True, help="ruta al house JSON")
    parser.add_argument("--trajectory", choices=TRAJECTORIES, default="static")
    parser.add_argument("--duration", type=float, default=60.0,
                        help="duracion en segundos")
    parser.add_argument("--rate", type=float, choices=RATES_HZ, default=5.0,
                        help="tasa de simulacion en Hz")
    parser.add_argument("--seeds", default="5",
                        help="numero de semillas (5 -> 0..4) o lista 1,2,3")
    parser.add_argument("--seed", type=int, default=None,
                        help="semilla unica; tiene prioridad sobre --seeds")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="velocidad de walk en m/s")
    parser.add_argument("--z", type=float, default=None,
                        help="altura fija (o altura de pie en fall)")
    parser.add_argument("--static-x", type=float, default=None)
    parser.add_argument("--static-y", type=float, default=None)
    parser.add_argument("--solver", choices=("ls", "robust"), default="ls",
                        help="ls = linearized (historical baseline); "
                             "robust = nonlinear Huber refinement")
    parser.add_argument("--sigma-los", type=float, default=0.10)
    parser.add_argument("--p-nlos", type=float, default=0.0)
    parser.add_argument("--nlos-bias", default=None,
                        help="sesgo NLOS 'min,max' en metros")
    parser.add_argument("--sigma-nlos", type=float, default=0.15)
    parser.add_argument("--p-drop", type=float, default=0.0)
    parser.add_argument("--p-out", type=float, default=0.0)
    parser.add_argument("--bias-anchor", default=None,
                        help="sesgos por ancla separados por comas (m)")
    parser.add_argument("--body", default=None,
                        help="cuerpo (x,y[,radio]) o none")
    parser.add_argument("--dead", default=None,
                        help="indices 0-based de anclas muertas, separados por comas")
    parser.add_argument("--clock-drift", action="store_true")
    parser.add_argument("--k-el", type=float, default=0.0)
    parser.add_argument("--sweep-ms", type=float, default=0.0,
                        help="duracion del barrido secuencial de anclas (ms); "
                             "33 = slot TDMA del firmware, 0 = simultaneo")
    parser.add_argument("--out", default=None,
                        help="JSON de salida; si se omite, se imprime")
    parser.add_argument("--fixes-csv", default=None,
                        help="CSV opcional con los fixes por muestra")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        house = load_house(args.house)
        static_position = None
        if args.static_x is not None or args.static_y is not None:
            default = _preferred_zone_center(house)
            static_position = (
                default[0] if args.static_x is None else args.static_x,
                default[1] if args.static_y is None else args.static_y,
            )
        seeds = [args.seed] if args.seed is not None else args.seeds
        result = run_wind_tunnel(
            house,
            trajectory=args.trajectory,
            duration=args.duration,
            rate_hz=args.rate,
            seeds=seeds,
            speed=args.speed,
            static_position=static_position,
            z=args.z,
            sigma_los=args.sigma_los,
            p_nlos=args.p_nlos,
            nlos_bias=_parse_nlos_bias_cli(args.nlos_bias),
            sigma_nlos=args.sigma_nlos,
            solver=args.solver,
            p_drop=args.p_drop,
            p_out=args.p_out,
            bias_anchor=_parse_optional_float_list(args.bias_anchor,
                                                   "bias_anchor"),
            body=_parse_body_cli(args.body),
            dead=_parse_dead(args.dead),
            clock_drift=args.clock_drift,
            k_el=args.k_el,
            sweep_ms=args.sweep_ms,
            collect_fixes=bool(args.fixes_csv),
        )
        if args.fixes_csv:
            write_fixes_csv(args.fixes_csv, result)
            for item in result["results"]:
                item.pop("fixes", None)
        payload = json.dumps(_json_safe(result), indent=2, sort_keys=True,
                             allow_nan=False)
        if args.out:
            directory = os.path.dirname(os.path.abspath(args.out))
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.write("\n")
        else:
            print(payload)
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"wind_tunnel: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
