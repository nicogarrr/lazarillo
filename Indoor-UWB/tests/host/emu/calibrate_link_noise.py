#!/usr/bin/env python3
"""Calibra el modelo de ruido de enlace del emulador (net.h) desde un CSV real.

Salida: por ancla, (sigma_core_cm, p_outlier, sigma_outlier_m, p_cero, frac_pos).
Modelo: con prob p_cero el ranging falla (el CSV graba 0); con prob p_outlier
la medida trae un error impulsivo grande (multipath/NLOS transitorio); si no,
ruido gaussiano de sigma_core. frac_pos = fraccion de outliers positivos
(NLOS real: casi todos positivos, camino reflejado mas largo).
Uso: python3 host/emu/calibrate_link_noise.py CSV [--rows OUT.txt]
  --rows escribe por ancla una linea "p_outlier sigma_outlier_m p_cero frac_pos"
  lista para emu_fall / emu_fall2 / UWB_LINK_NOISE (emu_scenarios).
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
    frac_pos = float((r[big] > 0).mean()) if big.any() else 1.0
    out[f"anchor_{a+1}"] = dict(sigma_core_cm=round(sigma_core*100,1),
                                p_outlier=round(p_out,4),
                                sigma_outlier_m=round(sig_out,2),
                                p_cero=round(p_cero,4),
                                frac_pos=round(frac_pos,3))
    print(f"ancla{a+1}: sigma_core={sigma_core*100:.1f} cm  p_outlier={p_out:.3f} "
          f"sigma_outlier={sig_out:.2f} m  p_cero={p_cero:.3f}  frac_pos={frac_pos:.2f}  (n={nz.sum()})")
print("\nJSON:", json.dumps(out))

if "--rows" in sys.argv:
    path = sys.argv[sys.argv.index("--rows") + 1]
    with open(path, "w") as f:
        for a in range(1, na + 1):
            o = out.get(f"anchor_{a}")
            if o is None:  # ancla sin datos: enlace muerto
                f.write("0 0 1.0 1.0\n")
            else:
                f.write(f"{o['p_outlier']} {o['sigma_outlier_m']} {o['p_cero']} {o['frac_pos']}\n")
    print(f"rows -> {path}  (p_outlier sigma_outlier_m p_cero frac_pos)")
