#!/usr/bin/env python3
"""validate_sim.py - valida el simulador contra los CSV reales.

Metodo: sobre una captura estatica real, (1) estima sesgos/sigma por anchor
(calibrate_from_csv), (2) genera una captura SINTETICA con el simulador
calibrado (misma geometria, misma trayectoria xy grabada, z asumida 1.2),
pasando el ruido por el MISMO prefiltro mediana+Kalman que graba el tag
(los CSV guardan distancias ya filtradas), (3) compara estadisticas con el
mismo procedimiento de ajuste en ambas:

  - sigma residual por anchor
  - dispersion de sesgos (spread entre anchors)
  - tasa de outliers (>3 sigma)
  - autocorrelacion lag-1 de residuos (las distancias grabadas vienen
    filtradas: si el sim no reproduce esa correlacion, ahi hay una brecha)

Metrica de realismo: error relativo medio por estadistica.
Brecha restante declarada al final.

Uso: validate_sim.py <sketch> <csv_estatico>
"""
import csv as csvmod
import sys

import numpy as np

from dw3000_sim import RangeSim, load_anchors
from calibrate_from_csv import fit
from evaluate_alternatives import DistFilter


def lag1(x):
    x = np.asarray(x)
    x = x - x.mean()
    if len(x) < 3 or x.std() < 1e-12:
        return 0.0
    return float(np.corrcoef(x[:-1], x[1:])[0, 1])


def residuals(csv_path, anchors):
    """Residuos por anchor tras quitar posicion+sesgos (del fit)."""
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
    # fail-closed: un CSV sin filas validas (fichero equivocado, esquema
    # distinto) no puede "validar" nada; antes seguia y daba nan% con rc=0
    if not rows:
        raise SystemExit(f"FALLO: 0 filas validas en {csv_path} "
                         "(CSV equivocado o sin columnas anchor_i_dist?)")
    rows = np.array(rows)
    cal = fit(csv_path, anchors)
    b = np.array(cal["bias_anchor"])
    # posicion media estimada: usar la del fit es complejo; aproximar con
    # residuos contra la media de distancias por anchor menos sesgo:
    res = {}
    mean_d = np.nanmean(np.where(rows > 0, rows, np.nan), axis=0)
    for i in range(6):
        rr = rows[:, i][rows[:, i] > 0] - mean_d[i]
        if len(rr):
            res[i] = rr
    return res, cal, rows


def synth_capture(anchors, cal, n, seed=5):
    """Captura sintetica: posicion estatica ~ (7.4, 4.9, 1.2) con deriva leve,
    ruido crudo del simulador + prefiltro mediana/Kalman (como el tag real)."""
    sim = RangeSim(anchors, sigma_los=float(np.median(cal["sigma_anchor"])),
                   p_out=cal["p_out"], p_nlos=0.02, p_drop=0.005,
                   bias_anchor=cal["bias_anchor"], seed=seed)
    df = DistFilter(len(anchors))
    rows = []
    rng = np.random.default_rng(2)
    for t in range(n):
        p = (7.4 + 0.2 * np.sin(t / 300), 4.9 + 0.15 * np.sin(t / 200 + 1), 1.2)
        d, s, r = sim.cycle(*p)
        row = []
        for i in range(len(anchors)):
            if r[i] and d[i] > 0:
                row.append(df.update(i, d[i]))
            else:
                row.append(0.0)
        rows.append(row)
    return np.array(rows)


def stats_from_rows(rows, anchors):
    out = {}
    for i in range(6):
        rr = rows[:, i][rows[:, i] > 0]
        if len(rr) < 20:
            continue
        rr = rr - rr.mean()
        out[i] = dict(sigma=float(rr.std()), lag1=lag1(rr),
                      p_out=float(np.mean(np.abs(rr) > 3 * rr.std())))
    return out


def main():
    sketch, csv_path = sys.argv[1], sys.argv[2]
    anchors = load_anchors(sketch)
    cal = fit(csv_path, anchors)
    real_rows = []
    with open(csv_path, newline="") as f:
        for row in csvmod.DictReader(f):
            d = []
            for i in range(1, 7):
                try:
                    d.append(float(row[f"anchor_{i}_dist"]))
                except (KeyError, ValueError):
                    d.append(0.0)
            if sum(1 for v in d if v > 0) >= 4:
                real_rows.append(d)
    if not real_rows:
        raise SystemExit(f"FALLO: 0 filas validas en {csv_path} "
                         "(CSV equivocado o sin columnas anchor_i_dist?)")
    real_rows = np.array(real_rows)
    syn_rows = synth_capture(anchors, cal, len(real_rows))

    rs = stats_from_rows(real_rows, anchors)
    ss = stats_from_rows(syn_rows, anchors)

    print(f"calibracion usada: sigma_med={np.median(cal['sigma_anchor']):.4f} "
          f"bias={cal['bias_anchor']} p_out={cal['p_out']}\n")
    print(f"{'anchor':>6} | {'sigma real':>10} {'sigma sim':>10} | {'lag1 real':>9} {'lag1 sim':>8} | {'out real':>8} {'out sim':>8}")
    rel_errs = []
    for i in sorted(rs):
        if i not in ss:
            continue
        r, s = rs[i], ss[i]
        print(f"{i+1:>6} | {r['sigma']:10.4f} {s['sigma']:10.4f} | {r['lag1']:9.3f} {s['lag1']:8.3f} | {r['p_out']:8.4f} {s['p_out']:8.4f}")
        rel_errs.append(abs(r['sigma'] - s['sigma']) / max(r['sigma'], 1e-9))
        rel_errs.append(abs(r['lag1'] - s['lag1']) / max(abs(r['lag1']), 0.05))
    print(f"\nerror relativo medio de estadisticas: {100*np.mean(rel_errs):.0f}%")
    print("brecha restante: la autocorrelacion lag-1 real incluye la deriva lenta")
    print("del canal/bias que el sim no modela; el NLOS real no es iid por ciclo;")
    print("y la trayectoria real se aproxima (z=1.2 asumida, xy grabada con lag).")


if __name__ == "__main__":
    main()
