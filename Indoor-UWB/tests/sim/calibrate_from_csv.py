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

Uso: calibrate_from_csv.py <sketch> <csv_estatico> [csv...] [--pos X Y Z | --z Z]

IMPORTANTE (medido, lote z-1): sin referencia de altura la captura estatica
solo identifica los sesgos DIFERENCIALES (media 0); el modo comun se confunde
con z y NO se corrige (el pipeline con los sesgos auto-ajustados reproduce el
mismo bias de z: el ajuste es autoconsistente). Para corregir la z hay que
capturar con el tag a una altura conocida (cinta metrica) y pasar --pos o
--z (solo ajuste parcial; preferir xyz medido). Las capturas 20251125 tienen posiciones y disponibilidad distintas;
no demuestran deriva ni transferencia de sesgos. Calibrar con geometria
y altura conocidas, y comprobar la captura antes de aplicar sesgos.
"""
import csv as csvmod
import json
import math
import sys

import numpy as np

from dw3000_sim import load_anchors


def load_rows(csv_path):
    rows = []
    with open(csv_path, newline="") as f:
        for row in csvmod.DictReader(f):
            d = []
            for i in range(1, 7):
                try:
                    v = float(row[f"anchor_{i}_dist"])
                    d.append(v if math.isfinite(v) and v > 0 else 0.0)
                except (KeyError, ValueError, TypeError):
                    d.append(0.0)
            if sum(1 for v in d if v > 0) >= 4:
                rows.append(d)
    # fail-closed: un CSV sin filas validas no puede calibrar nada;
    # antes seguia con 0 filas y devolvia una calibracion vacia con rc=0
    if not rows:
        raise SystemExit(f"FALLO: 0 filas validas en {csv_path} "
                         "(CSV equivocado o sin columnas anchor_i_dist?)")
    return np.array(rows)


def _rms_with(rows, anchors, b):
    """Residual RMS de unas filas con sesgos fijos (posicion por fila libre)."""
    anchors = np.array(anchors, float)
    rows = np.array(rows)
    pos = np.tile(np.array([5.3, 3.2, 1.2]), (len(rows), 1))
    for k in range(len(rows)):
        p = pos[k].copy()
        for _ in range(8):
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
            J = np.array(J); rr = np.array(rr)
            try:
                step = np.linalg.solve(J.T @ J + 1e-6 * np.eye(3), J.T @ rr)
            except np.linalg.LinAlgError:
                break
            p = p - step
        pos[k] = p
    res = []
    for k in range(len(rows)):
        for i in range(6):
            if rows[k, i] > 0:
                res.append(np.linalg.norm(pos[k] - anchors[i]) + b[i] - rows[k, i])
    return float(np.sqrt(np.mean(np.array(res) ** 2)))


def fit(csv_path, anchors, fix_pos=None, fix_z=None):
    if fix_pos is not None and fix_z is not None:
        raise ValueError("--pos y --z son mutuamente excluyentes")
    if fix_pos is not None and (len(fix_pos) != 3 or not all(math.isfinite(v) for v in fix_pos)):
        raise ValueError("posicion conocida no finita o incompleta")
    if fix_z is not None and not math.isfinite(fix_z):
        raise ValueError("altura conocida no finita")
    rows_all = load_rows(csv_path)
    rows = rows_all[:: max(1, len(rows_all)//400)]
    n = len(rows)
    anchors = np.array(anchors, float)
    pos = np.tile(np.array([5.3, 3.2, 1.2]), (n, 1))
    if fix_pos is not None:
        pos[:] = np.array(fix_pos, float)
    b = np.zeros(6)
    for _ in range(30):
        for k in range(n):
            if fix_pos is not None:
                break  # posicion conocida: no se ajusta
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
            if fix_z is not None:
                p[2] = fix_z  # altura conocida (cinta metrica): el modo comun se vuelve identificable
            pos[k] = p
        for i in range(6):
            res = [rows[k, i] - np.linalg.norm(pos[k] - anchors[i])
                   for k in range(n) if rows[k, i] > 0]
            b[i] = np.mean(res) if res else 0.0
        if fix_pos is None and fix_z is None:
            b -= b.mean()  # gauge: sin referencia de altura el modo comun NO es identificable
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
    # Calidad de la captura (medido en los CSV reales 20251125, lote z-1):
    # con un anchor muerto (5 de 6) el ajuste de sesgos SOBREAJUSTA: validado
    # mitad/mitad, aplicar los sesgos EMPEORA el residual de la otra mitad
    # (0.134 -> 0.162). Con los 6 anchors mejora mucho (0.249 -> 0.099). La
    # prueba definitiva de calidad es esa validacion cruzada.
    avail = [round(float(np.mean(rows_all[:, i] > 0)), 3) if len(rows_all) else 0.0
             for i in range(6)]
    skew = []
    for i in range(6):
        res = np.array([rows[k, i] - np.linalg.norm(pos[k] - anchors[i]) - b[i]
                        for k in range(n) if rows[k, i] > 0])
        if len(res) > 20:
            p50 = np.percentile(res, 50)
            skew.append(round(float((np.percentile(res, 95) - p50) - (p50 - np.percentile(res, 5))), 4))
        else:
            skew.append(None)
    # Validacion cruzada mitad/mitad (mide si los sesgos capturan algo real
    # y transferible dentro de la propia captura)
    half_a, half_b = rows[::2], rows[1::2]
    b_half = np.zeros(6)
    r0 = _rms_with(half_b, anchors, np.zeros(6)) if len(half_b) else None
    # re-ajusta sesgos sobre la mitad A (mismo gauge/reglas que el fit principal)
    pos_h = np.tile(np.array([5.3, 3.2, 1.2]), (len(half_a), 1))
    if fix_pos is not None:
        pos_h[:] = np.array(fix_pos, float)
    for _ in range(20):
        for k in range(len(half_a)):
            p = pos_h[k].copy()
            for _ in range(5):
                J, rr = [], []
                for i in range(6):
                    if half_a[k, i] > 0:
                        dv = p - anchors[i]
                        di = np.linalg.norm(dv)
                        if di > 1e-9:
                            J.append(dv / di)
                            rr.append(di + b_half[i] - half_a[k, i])
                if len(J) < 4:
                    break
                J = np.array(J); rr = np.array(rr)
                try:
                    step = np.linalg.solve(J.T @ J + 1e-6 * np.eye(3), J.T @ rr)
                except np.linalg.LinAlgError:
                    break
                p = p - step
            if fix_pos is not None:
                p = pos_h[k]
            elif fix_z is not None:
                p[2] = fix_z
            pos_h[k] = p
        for i in range(6):
            res = [half_a[k, i] - np.linalg.norm(pos_h[k] - anchors[i])
                   for k in range(len(half_a)) if half_a[k, i] > 0]
            b_half[i] = np.mean(res) if res else 0.0
        if fix_pos is None and fix_z is None:
            b_half -= b_half.mean()
    rb = _rms_with(half_b, anchors, b_half) if len(half_b) else None
    xval_gain = round(r0 - rb, 4) if r0 is not None else None
    recommended = bool(len(half_b) >= 20 and min(avail) >= 0.95 and xval_gain is not None and math.isfinite(xval_gain) and xval_gain > 0.2 * r0)
    return dict(bias_anchor=[round(float(v), 4) for v in b],
                sigma_anchor=[round(float(v), 4) for v in sigma],
                p_out=round(outliers / max(total, 1), 4), n_rows=int(n),
                quality=dict(
                    avail=avail,
                    skew_p95_p5=skew,
                    xval_rms_sin=round(r0, 4) if r0 is not None else None,
                    xval_rms_con=round(rb, 4) if rb is not None else None,
                    xval_gain=xval_gain,
                    calibration_recommended=recommended,
                    nota="sin --pos/--z los sesgos son DIFERENCIALES (media 0): el modo comun sigue en z" if (fix_pos is None and fix_z is None) else ("posicion xyz conocida: sesgos absolutos" if fix_pos is not None else "solo z conocida: ajuste parcial, no garantiza identificabilidad")))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("sketch")
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("--pos", nargs=3, type=float, metavar=("X", "Y", "Z"),
                    help="posicion conocida del tag durante la captura (medida con cinta): hace identificables TODOS los sesgos, incluido el modo comun que se proyecta a z")
    ap.add_argument("--z", type=float,
                    help="solo altura conocida; x/y se ajustan. No identifica por si sola todos los sesgos; preferir --pos")
    args = ap.parse_args()
    anchors = load_anchors(args.sketch)
    out = {}
    for c in args.csvs:
        out[c.split("/")[-1]] = fit(c, anchors, fix_pos=args.pos, fix_z=args.z)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
