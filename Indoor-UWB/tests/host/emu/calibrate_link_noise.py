#!/usr/bin/env python3
"""Calibra el modelo de ruido de enlace del emulador (net.h) desde un CSV real.

Salida: por ancla, (sigma_core_cm, p_outlier, sigma_outlier_m, p_cero).
Modelo: con prob p_cero el ranging falla (el CSV graba 0); con prob p_outlier
la medida trae un error impulsivo grande (multipath/NLOS transitorio); si no,
ruido gaussiano de sigma_core.
Uso: python3 host/emu/calibrate_link_noise.py CSV [n_anchor...]
"""
import csv, sys, json
import numpy as np

def detrend(v, k=21):
    ma = np.convolve(v, np.ones(k)/k, 'same')
    r = v - ma
    r[:k] = 0; r[-k:] = 0
    return r

fp = sys.argv[1]
rows = list(csv.reader(open(fp)))
hdr = rows[0]
# anclas = columnas anchor_*_dist (robusto al orden/numero de columnas)
acols = [i for i,h in enumerate(hdr) if 'anchor' in h.lower() and 'dist' in h.lower()]
na = len(acols)
data = [r for r in rows[1:] if len(r) == len(hdr)]
print(f"# {fp}: {len(data)} filas, {na} anclas")
out = {}
for a in range(na):
    v = np.array([float(r[acols[a]]) for r in data])
    nz = v > 0.01
    p_cero = 1 - nz.mean()
    if nz.sum() < 50:
        print(f"ancla{a+1}: casi sin datos utiles ({nz.sum()}); p_cero={p_cero:.3f}")
        out[f"anchor_{a+1}"] = None
        continue
    r = detrend(v[nz])
    mad = np.median(np.abs(r - np.median(r)))
    sigma_core = 1.4826 * mad                      # robusto a outliers
    big = np.abs(r) > max(5*sigma_core, 0.30)      # cola impulsiva
    p_out = big.mean()
    sig_out = float(np.abs(r[big]).mean()) if big.any() else 0.0
    out[f"anchor_{a+1}"] = dict(sigma_core_cm=round(sigma_core*100,1),
                                p_outlier=round(p_out,4),
                                sigma_outlier_m=round(sig_out,2),
                                p_cero=round(p_cero,4))
    print(f"ancla{a+1}: sigma_core={sigma_core*100:.1f} cm  p_outlier={p_out:.3f} "
          f"sigma_outlier={sig_out:.2f} m  p_cero={p_cero:.3f}  (n={nz.sum()})")
print("\nJSON:", json.dumps(out))
