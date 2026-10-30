#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""open3d_planes.py - segmentacion de planos y registro ICP de escaneos PLY
con Open3D (https://github.com/isl-org/Open3D, licencia MIT; dependencia
OPCIONAL: este script no forma parte del firmware ni del banco run_all.sh).

Uso:
  python3 open3d_planes.py escaneo.ply --out paredes.json
  python3 open3d_planes.py --register referencia.ply movida.ply

El JSON de salida usa el MISMO esquema v1 que geometry.py/load_walls:
paredes CANDIDATAS geometricas (planos RANSAC proyectados a 2D), NO paredes
semanticas ni validacion RF/NLOS. Confirmacion manual obligatoria antes de
usarlas, igual que con validate_real_scan.py.

Medido (Redwood Apartment real, 1 604 918 pts, host x86, Open3D 0.20.0):
  carga 0.15 s, downsample 0.05 m -> 123 419 pts en 0.17 s,
  6 planos RANSAC en 4.7 s (suelo, techo, 2 paredes verticales dominantes),
  ICP punto-plano con ruido 2 cm: error residual 0.005 deg / 2.2 mm en 0.8 s.
"""
import argparse
import hashlib
import json
import sys
import time

def _import_open3d():
    try:
        import open3d as o3d
        import numpy as np
        return o3d, np
    except ImportError:
        sys.exit("open3d no instalado (dependencia opcional): pip install open3d")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def extract_walls(ply_path, voxel=0.05, max_planes=8, min_inliers=1000,
                  dist_thr=0.06, vertical_tol=0.2):
    """Devuelve (paredes 2D, informe). Paredes = planos verticales dominantes
    proyectados a segmentos 2D sobre el plano XY. Asume up=Z como el esquema
    v1; NO reorienta (la herramienta de scan-room ya tiene control manual)."""
    o3d, np = _import_open3d()
    t0 = time.time()
    pcd = o3d.io.read_point_cloud(ply_path)
    n0 = len(pcd.points)
    if n0 == 0:
        sys.exit(f"PLY vacio o ilegible: {ply_path}")
    t_load = time.time() - t0
    t0 = time.time()
    down = pcd.voxel_down_sample(voxel)
    t_down = time.time() - t0
    rest = down
    planes = []
    t0 = time.time()
    for _ in range(max_planes):
        if len(rest.points) < min_inliers:
            break
        model, inliers = rest.segment_plane(distance_threshold=dist_thr,
                                            ransac_n=3, num_iterations=2000)
        if len(inliers) < min_inliers:
            break
        a, b, c, d = (float(v) for v in model)
        nrm = np.array([a, b, c]); nrm /= np.linalg.norm(nrm)
        patch = rest.select_by_index(inliers)
        planes.append((nrm, d, np.asarray(patch.points), len(inliers)))
        rest = rest.select_by_index(inliers, invert=True)
    t_planes = time.time() - t0
    walls, report = [], []
    for nrm, d, pts, nin in planes:
        vertical = abs(nrm[2]) < vertical_tol
        entry = {"inliers": nin, "normal": [round(float(v), 3) for v in nrm],
                 "vertical": bool(vertical)}
        report.append(entry)
        if not vertical:
            continue
        # eje de la pared = direccion horizontal perpendicular a la normal
        u = np.array([-nrm[1], nrm[0], 0.0]); u /= np.linalg.norm(u)
        s = pts @ u
        p1 = u * s.min(); p2 = u * s.max()
        if float(np.linalg.norm(p2 - p1)) < 0.05:
            continue  # degenerada: mismo criterio que geometry.load_walls
        walls.append([[round(float(p1[0]), 4), round(float(p1[1]), 4)],
                      [round(float(p2[0]), 4), round(float(p2[1]), 4)]])
        entry["span_m"] = round(float(np.linalg.norm(p2 - p1)), 3)
    zspan = None
    floors = [p for p in planes if abs(p[0][2]) >= 1 - vertical_tol]
    if len(floors) >= 2:
        ds = sorted(abs(p[1]) for p in floors)
        zspan = round(ds[-1] - ds[0], 3)
    informe = {
        "points_in": n0, "points_downsampled": len(down.points),
        "t_load_s": round(t_load, 3), "t_downsample_s": round(t_down, 3),
        "t_planes_s": round(t_planes, 3), "planes": report,
        "floor_ceiling_span": zspan,
    }
    return walls, informe

def register(ref_path, mov_path, voxel=0.05, max_corr=0.25):
    """ICP punto-plano de movida.ply contra referencia.ply. Devuelve informe
    con la transformacion 4x4 estimada (matriz, NO interpretada)."""
    o3d, np = _import_open3d()
    ref = o3d.io.read_point_cloud(ref_path).voxel_down_sample(voxel)
    mov = o3d.io.read_point_cloud(mov_path).voxel_down_sample(voxel)
    if len(ref.points) == 0 or len(mov.points) == 0:
        sys.exit("PLY vacio o ilegible")
    for c in (ref, mov):
        c.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=voxel*3, max_nn=30))
    t0 = time.time()
    reg = o3d.pipelines.registration.registration_icp(
        mov, ref, max_corr, np.eye(4),
        o3d.pipelines.registration.TransformationEstimationPointToPlane(),
        o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=200))
    return {"fitness": round(reg.fitness, 4),
            "inlier_rmse": round(reg.inlier_rmse, 4),
            "t_icp_s": round(time.time() - t0, 3),
            "transformation": [[round(float(v), 6) for v in row]
                               for row in reg.transformation],
            "label": "ICP geometrico; fitness<0.9 => NO fiable, revisar a mano"}

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ply", nargs="?", help="escaneo de entrada")
    ap.add_argument("--register", nargs=2, metavar=("REF", "MOV"),
                    help="registra MOV contra REF por ICP")
    ap.add_argument("--out", help="JSON de paredes candidatas (esquema v1)")
    ap.add_argument("--voxel", type=float, default=0.05)
    ap.add_argument("--planes", type=int, default=8)
    ap.add_argument("--min-inliers", type=int, default=1000)
    a = ap.parse_args()
    if a.register:
        print(json.dumps(register(a.register[0], a.register[1], a.voxel),
                         indent=2))
        return
    if not a.ply:
        ap.error("falta el PLY de entrada (o usa --register)")
    walls, informe = extract_walls(a.ply, a.voxel, a.planes, a.min_inliers)
    doc = {
        "version": 1, "units": "m",
        "label": ("CANDIDATAS RANSAC Open3D, NO paredes semanticas ni RF/NLOS; "
                  "confirmacion manual obligatoria antes de usar"),
        "source_sha256": sha256(a.ply),
        "walls": walls,
        "transform": {"up": "Z", "meters_per_unit": 1,
                      "floor_input": None},
        "open3d_report": informe,
    }
    out = json.dumps(doc, indent=2)
    if a.out:
        with open(a.out, "w") as f:
            f.write(out + "\n")
        print(f"{len(walls)} paredes candidatas -> {a.out}")
    else:
        print(out)

if __name__ == "__main__":
    main()
