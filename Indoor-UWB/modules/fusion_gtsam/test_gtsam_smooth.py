#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_gtsam_smooth.py - prueba host del modulo. Se SALTA si gtsam no esta
instalado (dependencia opcional; la rueda PyPI 4.2 exige numpy<2).

Etiquetas: [simulado] rangos del simulador; [medido host] lo que corre."""
import sys
from pathlib import Path

# Rutas derivadas de __file__ (resuelto): el test corre desde cualquier cwd,
# no solo desde Indoor-UWB/. Las rutas se comprueban ANTES de los imports
# opcionales para que un checkout incompleto falle con mensaje claro.
ROOT_DIR = Path(__file__).resolve().parents[2]        # Indoor-UWB/
HERE_PATH = ROOT_DIR / "modules" / "fusion_gtsam"
SIM_PATH = ROOT_DIR / "tests" / "sim"
SKETCH_PATH = ROOT_DIR / "firmware" / "tag" / "uwb_tag" / "uwb_tag.ino"

for _path, _what in ((HERE_PATH, "modulo fusion_gtsam"),
                     (SIM_PATH, "banco tests/sim"),
                     (SKETCH_PATH, "sketch uwb_tag.ino")):
    if not _path.exists():
        sys.exit("FAIL: falta %s: %s (checkout incompleto?)" % (_what, _path))

sys.path.insert(0, str(HERE_PATH))
sys.path.insert(0, str(SIM_PATH))

try:
    import numpy as np
    import gtsam  # noqa: F401
except ImportError:
    print("SKIP: gtsam o numpy no instalados (dependencia opcional)")
    sys.exit(0)

import gtsam_smooth as gs
import anchor_autocal as ac
import evaluate_alternatives as ea
from dw3000_sim import load_anchors

SKETCH = str(SKETCH_PATH)


def main():
    # 1. suavizado: gtsam no puede ser peor que GN crudo en xy ni z (seed fija)
    anchors = load_anchors(SKETCH)
    truth, cycles = ea.gen_scenario(anchors, "moving_nlos", 300, 1)
    truth = np.array(truth)
    est, t_solve = gs.smooth(anchors, cycles, gn_init=ea.solve_gn)
    assert est.shape == truth.shape
    W = 100
    m_g = ea.metrics(est[W:], truth[W:])
    gn = []
    for d, s, r in cycles:
        idx = [i for i in range(len(anchors)) if r[i]]
        gn.append(ea.solve_gn(anchors, d, idx) if len(idx) >= 4 else np.full(3, np.nan))
    m_n = ea.metrics(np.array(gn)[W:], truth[W:])
    assert m_g["rmse"][2] < m_n["rmse"][2], (m_g["rmse"], m_n["rmse"])
    assert m_g["cep95"] <= m_n["cep95"] + 1e-9
    # 2. autocal: escenario ideal sin bias debe converger casi exacto
    A_true = np.array(ac.ROOM6)
    D, M, Wm = ac.pair_dists(A_true, biases=None, seed=1)
    P0 = ac.mds_init(D, M)
    P = gs.autocal(D, M, P0)
    Pa, err = ac.procrustes_rmse(P, A_true)
    rmse = float(np.sqrt(np.mean(err ** 2)))
    assert rmse < 0.05, f"anchor RMSE={rmse}"
    print(f"OK: smooth z {m_g['rmse'][2]:.3f}<{m_n['rmse'][2]:.3f}, "
          f"cep95 {m_g['cep95']:.3f}, autocal RMSE {rmse:.3f} m, {t_solve:.1f}s")


if __name__ == "__main__":
    main()
