#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gtsam_smooth.py - suavizado batch de trayectoria y autocalibracion de
anclas con GTSAM (https://github.com/borglab/gtsam, licencia BSD; ver
LICENSE.gtsam). Dependencia pip OPCIONAL (`pip install gtsam`; ojo: la rueda
PyPI 4.2 exige numpy<2). Modulo host de ANALISIS OFFLINE: no va al firmware
y no compite con el filtro IMU/Kalman del tag (eso lo fija el contrato IMU).

Factores: X(t) Point3 por ciclo; CustomFactor de rango |X(t)-A_i|=d_i con
ruido robusto Huber (absorbe sesgos NLOS positivos); BetweenFactorPoint3 con
prior de movimiento (sigma_motion m/ciclo). Anclas como Point3 con prior
fuerte. Se reutiliza la interfaz de tests/sim/dw3000_sim.py: ciclos (d,s,r).

Medido [sim + medido host, seed=1, n=1200, escenario moving_nlos del repo]:
  gn_raw  RMSE x=0.111 y=0.126 z=0.650  CEP95=0.326  0.62 s
  ekf     RMSE x=0.087 y=0.095 z=0.507  CEP95=0.235  0.66 s
  gtsam   RMSE x=0.077 y=0.085 z=0.336  CEP95=0.209  39.96 s
GTSAM mejora z (-34% vs EKF) a costa de ~60x tiempo: solo offline.
Autocalibracion ROOM6 con bias real sin calibrar: equivalente al pipeline
MDS+LM existente (RMSE ancla ~2.10 m las dos; tag CEP95 0.23 vs 0.41 LM+bias
y 0.187 LM sin bias). Detalle en evidence/medicion.json.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

try:
    import gtsam
    from gtsam import symbol_shorthand
except ImportError:
    gtsam = None

X = symbol_shorthand.X if gtsam else None
A = symbol_shorthand.A if gtsam else None

# Raiz del repo derivada de __file__, NO del cwd: el benchmark debe correr
# igual lanzado desde Indoor-UWB/, desde tests/ o desde un directorio temporal.
ROOT_DIR = Path(__file__).resolve().parents[2]   # Indoor-UWB/
SIM_PATH = ROOT_DIR / "tests" / "sim"


def _require_sim():
    """Guarda clara: sin el banco de simulacion no hay benchmark reproducible."""
    if not SIM_PATH.is_dir():
        sys.exit("FAIL: no existe %s (checkout incompleto?)" % SIM_PATH)
    if str(SIM_PATH) not in sys.path:
        sys.path.insert(0, str(SIM_PATH))


def _require():
    if gtsam is None:
        sys.exit("gtsam no instalado (dependencia opcional): pip install 'gtsam' 'numpy<2'")


def _range_error(meas):
    def err(this, values, jacobians):
        k1, k2 = this.keys()[0], this.keys()[1]
        p = np.array(values.atPoint3(k1))
        a = np.array(values.atPoint3(k2))
        d = p - a
        dist = np.linalg.norm(d)
        if jacobians is not None:
            u = (d / max(dist, 1e-9)).reshape(1, 3)
            jacobians[0] = u
            jacobians[1] = -u
        return np.array([dist - meas])
    return err


def smooth(anchors, cycles, sigma_los=0.10, sigma_motion=0.20, huber_k=1.345,
           gn_init=None):
    """Suavizado batch de una trayectoria. anchors: lista (x,y,z). cycles:
    lista de (d, s, r) como dw3000_sim.cycle(). Devuelve (est[N,3], t_solve).
    gn_init: funcion opcional solve_gn(anchors, d, idx)->np.array|None para
    inicializar; si no, usa la media de anclas vistas."""
    _require()
    n = len(cycles)
    graph = gtsam.NonlinearFactorGraph()
    init = gtsam.Values()
    rmodel = gtsam.noiseModel.Robust.Create(
        gtsam.noiseModel.mEstimator.Huber.Create(huber_k),
        gtsam.noiseModel.Isotropic.Sigma(1, sigma_los))
    mmodel = gtsam.noiseModel.Isotropic.Sigma(3, sigma_motion)
    aprior = gtsam.noiseModel.Isotropic.Sigma(3, 1e-4)
    for i, a in enumerate(anchors):
        init.insert(A(i), gtsam.Point3(*a))
        graph.add(gtsam.PriorFactorPoint3(A(i), gtsam.Point3(*a), aprior))
    prev = np.array(anchors[0], float) + np.array([0.0, 0.0, -1.0])
    for t in range(n):
        d, s, r = cycles[t]
        idx = [i for i in range(len(anchors)) if r[i]]
        if gn_init is not None and len(idx) >= 4:
            p = gn_init(anchors, d, idx)
            if p is not None:
                prev = np.array(p, float)
        init.insert(X(t), gtsam.Point3(*prev))
        for i in idx:
            graph.add(gtsam.CustomFactor(rmodel, [X(t), A(i)], _range_error(d[i])))
        if t > 0:
            graph.add(gtsam.BetweenFactorPoint3(X(t - 1), X(t),
                                                gtsam.Point3(0, 0, 0), mmodel))
    t0 = time.time()
    result = gtsam.LevenbergMarquardtOptimizer(graph, init).optimize()
    dt = time.time() - t0
    return np.array([result.atPoint3(X(t)) for t in range(n)]), dt


def autocal(D, M, P0, sigma=0.06, huber_k=1.345):
    """Autocalibracion ancla-ancla: D distancias medidas, M mascara, P0
    inicializacion (p. ej. MDS de tests/sim/anchor_autocal.py). Devuelve
    posiciones estimadas (marco libre: alinear con Procrustes despues)."""
    _require()
    n = D.shape[0]
    graph = gtsam.NonlinearFactorGraph()
    init = gtsam.Values()
    rmodel = gtsam.noiseModel.Robust.Create(
        gtsam.noiseModel.mEstimator.Huber.Create(huber_k),
        gtsam.noiseModel.Isotropic.Sigma(1, sigma))
    for i in range(n):
        init.insert(A(i), gtsam.Point3(*P0[i]))
    for i in range(n):
        for j in range(i + 1, n):
            if M[i, j]:
                graph.add(gtsam.CustomFactor(rmodel, [A(i), A(j)],
                                             _range_error(float(D[i, j]))))
    result = gtsam.LevenbergMarquardtOptimizer(graph, init).optimize()
    return np.array([result.atPoint3(A(i)) for i in range(n)])


def _benchmark(sketch, n, seed):
    """Comparativa con los estimadores del repo sobre el escenario
    moving_nlos (mismas semillas y metricas que evaluate_alternatives)."""
    _require_sim()
    import evaluate_alternatives as ea
    from dw3000_sim import load_anchors
    anchors = load_anchors(sketch)
    truth, cycles = ea.gen_scenario(anchors, "moving_nlos", n, seed)
    truth = np.array(truth)
    t0 = time.time()
    gn = []
    for d, s, r in cycles:
        idx = [i for i in range(len(anchors)) if r[i]]
        gn.append(ea.solve_gn(anchors, d, idx) if len(idx) >= 4
                  else np.full(3, np.nan))
    t_gn = time.time() - t0
    ekf = ea.EKF()
    t0 = time.time()
    ee = [ekf.step(ea.solve_gn(anchors, d, [i for i in range(len(anchors)) if r[i]])
                   if sum(r) >= 4 else None) for d, s, r in cycles]
    t_ekf = time.time() - t0
    ee = np.array([e if e is not None else np.full(3, np.nan) for e in ee])
    gs, t_gs = smooth(anchors, cycles, gn_init=ea.solve_gn)
    W = min(200, n // 4)
    out = {"scenario": "moving_nlos", "n": n, "seed": seed, "warmup": W,
           "label": "[sim] rangos simulados; [medido host] tiempos"}
    for name, est, tt in [("gn_raw", np.array(gn), t_gn),
                          ("ekf", ee, t_ekf), ("gtsam", gs, t_gs)]:
        m = ea.metrics(est[W:], truth[W:])
        out[name] = {"rmse": [round(v, 3) for v in m["rmse"]],
                     "cep95": round(m["cep95"], 3), "fix": round(m["fix"], 3),
                     "t_s": round(tt, 2)}
    print(json.dumps(out, indent=2))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sketch", help="uwb_tag.ino para el benchmark moving_nlos")
    ap.add_argument("--n", type=int, default=1200)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.sketch:
        _benchmark(a.sketch, a.n, a.seed)
    else:
        ap.error("nada que hacer: pasa --sketch para el benchmark")


if __name__ == "__main__":
    main()
