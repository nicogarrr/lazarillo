#!/usr/bin/env python3
"""crlb.py - limites teoricos para la geometria real de anchors.

Dos cotas para el error (std) con ruido de ranging sigma:

1) CRLB (trilateracion optima, matriz de unidades LOS):
     cov >= sigma^2 * (H^T H)^-1 ,  H_i = (p - a_i)/|p - a_i|
   Es la cota inferior de CUALQUIER estimador insesgado.

2) Teoria del estimador EXACTO del firmware (cuadratico pesado):
     y_i = d_i^2 - |a_i|^2,  h_i = [-2ax -2ay -2az 1],  theta = (x,y,z,|p|^2)
     w_i = max(10^((rssi_i+90)/20) / (d_i^2 + 0.1), 0.001)
     Var(y_i) ~ 4 d_i^2 sigma^2
     Cov(theta) = M^-1 H^T W S W H M^-1 ,  M = H^T W H
   Esto predice lo que debe medir el Monte Carlo ANTES de los filtros
   (mediana + Kalman reducen aun mas el ruido efectivo; ver informe).

Uso CLI: crlb.py <uwb_tag.ino> -> tabla por posicion y subset.
"""
import math
import sys

import numpy as np

from dw3000_sim import load_anchors, rssi_model


def firmware_weights(anchors, p):
    w = []
    for (ax, ay, az) in anchors:
        d = math.dist(p, (ax, ay, az))
        w_i = 10.0 ** ((rssi_model(d) + 90.0) / 20.0) / (d * d + 0.1)
        w.append(max(w_i, 0.001))
    return np.array(w)


def crlb(anchors, p, sigma):
    H = np.array([[(p[0]-a[0]), (p[1]-a[1]), (p[2]-a[2])] for a in anchors])
    d = np.linalg.norm(H, axis=1)
    H = H / d[:, None]
    cov = sigma**2 * np.linalg.inv(H.T @ H)
    return np.sqrt(np.diag(cov))


def firmware_theory(anchors, p, sigma):
    H, yvar = [], []
    w = firmware_weights(anchors, p)
    for (ax, ay, az) in anchors:
        d = math.dist(p, (ax, ay, az))
        H.append([-2*ax, -2*ay, -2*az, 1.0])
        yvar.append(4 * d * d * sigma * sigma)
    H = np.array(H)
    W = np.diag(w)
    S = np.diag(yvar)
    M = H.T @ W @ H
    Minv = np.linalg.inv(M)
    cov = Minv @ H.T @ W @ S @ W @ H @ Minv
    return np.sqrt(np.diag(cov)[:3])


def main():
    anchors = load_anchors(sys.argv[1] if len(sys.argv) > 1 else
                           "../firmware/tag/uwb_tag/uwb_tag.ino")
    sigma = 0.10
    print(f"anchors: {anchors}")
    print(f"sigma_ranging = {sigma} m")
    print(f"{'posicion':>22} | {'CRLB x y z':>26} | {'firmware x y z':>26} | z/x (firm)")
    for p in [(5.3, 3.2, 1.2), (1.0, 1.0, 1.0), (9.5, 5.5, 1.5), (5.3, 3.2, 0.5)]:
        c = crlb(anchors, p, sigma)
        f = firmware_theory(anchors, p, sigma)
        print(f"{str(p):>22} | {c[0]:.3f} {c[1]:.3f} {c[2]:.3f}     | "
              f"{f[0]:.3f} {f[1]:.3f} {f[2]:.3f}     | {f[2]/f[0]:.1f}x")


if __name__ == "__main__":
    main()
