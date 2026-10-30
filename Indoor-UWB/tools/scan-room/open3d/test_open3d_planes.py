#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_open3d_planes.py - pruebas host de open3d_planes.py con un PLY
sintetico generado en el propio test (sin datos externos ni binarios en el
repo). Se SALTA si open3d no esta instalado (dependencia opcional).

Etiquetas: [simulado] la habitacion sintetica; [medido host] lo que corre."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # scan-room/ para geometry.py

try:
    import numpy as np
    import open3d  # noqa: F401
except ImportError:
    print("SKIP: open3d o numpy no instalados (dependencia opcional)")
    sys.exit(0)

from geometry import load_walls, crossings  # validacion con el esquema real


def make_room_ply(path, sx=6.0, sy=4.0, h=2.6, n=60000, noise=0.01, seed=1):
    """Habitacion rectangular: suelo, techo y 4 paredes, ruido gaussiano."""
    rng = np.random.default_rng(seed)
    pts = []
    per = n // 6
    floor = np.column_stack([rng.uniform(0, sx, per), rng.uniform(0, sy, per),
                             rng.normal(0, noise, per)])
    ceil = floor.copy(); ceil[:, 2] += h
    pts += [floor, ceil]
    for (x0, y0, x1, y1) in [(0, 0, sx, 0), (0, sy, sx, sy), (0, 0, 0, sy), (sx, 0, sx, sy)]:
        w = np.column_stack([rng.uniform(x0, x1, per), rng.uniform(y0, y1, per),
                             rng.uniform(0, h, per)])
        w += rng.normal(0, noise, w.shape)
        pts.append(w)
    pcd = __import__("open3d").geometry.PointCloud()
    pcd.points = __import__("open3d").utility.Vector3dVector(np.vstack(pts))
    __import__("open3d").io.write_point_cloud(path, pcd)


def run(script_args):
    p = subprocess.run([sys.executable, os.path.join(HERE, "open3d_planes.py")] + script_args,
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return p.stdout


def main():
    with tempfile.TemporaryDirectory() as td:
        ply = os.path.join(td, "room.ply")
        make_room_ply(ply)
        out = os.path.join(td, "walls.json")
        run([ply, "--out", out, "--min-inliers", "500"])
        doc = json.load(open(out))
        # 1. esquema v1 valido para el adaptador real
        walls = load_walls(out)
        # 2. detecta las 4 paredes verticales (+-duplicados por grosor RANSAC)
        assert 4 <= len(walls) <= 8, f"paredes={len(walls)}"
        # 3. un rayo que atraviesa la habitacion cuenta 2 cruces
        c = crossings([-1.0, 2.0], [7.0, 2.0], walls)
        assert c == 2, f"cruces={c}"
        # 4. ICP recupera una transformacion conocida
        import copy
        import open3d as o3d
        src = o3d.io.read_point_cloud(ply).voxel_down_sample(0.05)
        R = src.get_rotation_matrix_from_xyz((0, 0, np.deg2rad(5.0)))
        T = np.eye(4); T[:3, :3] = R; T[:3, 3] = [0.2, -0.1, 0.05]
        mov = copy.deepcopy(src).transform(T)
        mov_p = os.path.join(td, "mov.ply")
        o3d.io.write_point_cloud(mov_p, mov)
        reg = json.loads(run(["--register", ply, mov_p]))
        assert reg["fitness"] > 0.9, reg
        Terr = np.array(reg["transformation"]) @ T
        ang = np.degrees(np.arccos(np.clip((np.trace(Terr[:3, :3]) - 1) / 2, -1, 1)))
        assert ang < 0.5 and np.linalg.norm(Terr[:3, 3]) < 0.01, \
            f"ICP residual rot={ang:.3f} trans={np.linalg.norm(Terr[:3, 3]):.4f}"
    print("OK: 4 paredes candidatas, esquema v1, 2 cruces, ICP residual < 0.5 deg / 1 cm")


if __name__ == "__main__":
    main()
