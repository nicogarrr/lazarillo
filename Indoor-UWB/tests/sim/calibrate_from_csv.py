#!/usr/bin/env python3
"""calibrate_from_csv.py - calibra el simulador con los CSV reales estaticos.

De una captura estatica (uwb_positions_*.csv con 6 anchors) estima, por
minimos cuadrados alternados (posicion por fila <-> sesgo constante por
anchor):
  - bias_anchor[i]: sesgo diferencial por anchor (media 0; el modo comun se
    confunde con z y NO es identificable sin verdad-terreno de altura)
  - sigma por anchor: RMS residual tras quitar sesgos
  - tasa de outliers: fraccion de residuos > 3*sigma
Salida: JSON para RangeSim(bias_anchor=..., sigma_los=..., p_out=...).

Uso: calibrate_from_csv.py <sketch> <csv_estatico> [csv...]
"""
import csv as csvmod
import json
import sys

import numpy as np

from dw3000_sim import load_anchors


def fit(csv_path, anchors):
    rows = []
    with open(csv_path, newline="") as f:
        for row in csvmod.DictReader(f):
            d = []
            for i in range(1, 7):
                try:
                    d.append(float(row[f"anchor_{i}_dist"]))
                except (KeyError, ValueError):
                    d.append(0.0)
            if sum(1 for v in d if v > 0) >= 4:
                rows.append(d)
    # fail-closed: un CSV sin filas validas no puede calibrar nada;
    # antes seguia con 0 filas y devolvia una calibracion vacia con rc=0
    if not rows:
        raise SystemExit(f"FALLO: 0 filas validas en {csv_path} "
                         "(CSV equivocado o sin columnas anchor_i_dist?)")
    rows = np.array(rows)[:: max(1, len(rows)//400)]
    n = len(rows)
    anchors = np.array(anchors, float)
    pos = np.tile(np.array([5.3, 3.2, 1.2]), (n, 1))
    b = np.zeros(6)
    for _ in range(30):
        for k in range(n):
            p = pos[k].copy()
            for _ in range(5):
                J, rr = [], []
                for i in range(6):
                    if rows[k, i] > 0:
                        dv = p - anchors[i]
                        di = np.linalg.norm(dv)
                        if di > 1e-9:
                            J.append(dv / di)
                            rr.append(di + b[i] - rows[k, i])
                if len(J) < 4:
                    break
                try:
                    step = np.linalg.solve(np.array(J).T @ np.array(J) + 1e-6*np.eye(3),
                                           np.array(J).T @ np.array(rr))
                except np.linalg.LinAlgError:
                    break
                p = p - step
            pos[k] = p
        for i in range(6):
            res = [rows[k, i] - np.linalg.norm(pos[k] - anchors[i])
                   for k in range(n) if rows[k, i] > 0]
            b[i] = np.mean(res) if res else 0.0
        b -= b.mean()
    sigma = np.zeros(6)
    outliers = 0
    total = 0
    for i in range(6):
        res = np.array([rows[k, i] - np.linalg.norm(pos[k] - anchors[i]) - b[i]
                        for k in range(n) if rows[k, i] > 0])
        if len(res):
            sigma[i] = float(np.sqrt(np.mean(res**2)))
            outliers += int(np.sum(np.abs(res) > 3 * sigma[i]))
            total += len(res)
    return dict(bias_anchor=[round(float(v), 4) for v in b],
                sigma_anchor=[round(float(v), 4) for v in sigma],
                p_out=round(outliers / max(total, 1), 4), n_rows=int(n))


def main():
    anchors = load_anchors(sys.argv[1])
    out = {}
    for c in sys.argv[2:]:
        out[c.split("/")[-1]] = fit(c, anchors)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
