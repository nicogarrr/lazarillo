#!/usr/bin/env python3
"""noise_heavytail.py - ruido de ranging heavy-tail y cadencia por anchor.

Adaptado de SUPfeiffer/uwb-simulator (licencia MIT, (c) 2021 Sven Pfeiffer):
  https://github.com/SUPfeiffer/uwb-simulator
Modelos de ruido de su publicacion (Pfeiffer, de Wagter, de Croon, IEEE RA-L
2021, DOI 10.1109/LRA.2021.3095519), ajustados a medidas reales con UWB:
  - HT-Cauchy: mezcla Gaussiana (LOS) + cola Cauchy (rebotes NLOS fuertes).
  - HT-Gamma:  mezcla Gaussiana + Gamma (sesgo positivo NLOS).
La implementacion original es escalar (fsolve por muestra, ~120 us); aqui va
vectorizada con numpy (~1 us/muestra) [medido, ver test].

Complementa a dw3000_sim.py (que usa outliers uniformes): colas con forma de
literatura medida, p99/p50 ~ 70x vs ~3x del Gaussiano [medido abajo].

MIT License (porciones adaptadas de SUPfeiffer/uwb-simulator):
Copyright (c) 2021 Sven Pfeiffer
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions: the above copyright
notice and this permission notice shall be included in all copies or
substantial portions of the Software.
"""
import numpy as np
from scipy.special import erfinv

# Parametros por defecto de RangingParams de uwb-simulator [leido de su repo]
GAUSS_SIGMA = 0.05      # m
HTC_GAMMA = 0.1         # m, escala Cauchy
HTG_MU = 0.1            # m, media del componente Gaussiano desplazado
HTG_LAMBDA = 3.5        # 1/m, rate de la Gamma
HTG_K = 2.0             # forma de la Gamma
HTG_SCALE = 1.0         # peso relativo de la cola Gamma (0 = Gaussiano puro)


def sample_gauss(rng, n, sigma=GAUSS_SIGMA):
    return rng.normal(0.0, sigma, n)


def sample_ht_cauchy(rng, n, gauss_sigma=GAUSS_SIGMA, htc_gamma=HTC_GAMMA):
    """Mezcla Gaussiana + cola Cauchy, misma ley de muestreo que
    UWBsim/utils/uwb_ranging.py (metodo TWR), vectorizada (erfinv y mezcla por componentes)."""
    alpha = (2.0 * np.pi * htc_gamma) / (
        np.sqrt(2.0 * np.pi * gauss_sigma ** 2) + np.pi * htc_gamma)
    cdf_limit = (2.0 - alpha) * 0.5
    u = rng.random(n)
    out = np.empty(n)
    m_gauss = u < cdf_limit
    # parte Gaussiana: cuantil sobre el tramo [0, cdf_limit), como el original
    ug = u[m_gauss]
    out[m_gauss] = gauss_sigma * np.sqrt(2.0) * erfinv(2.0 * ug / (2.0 - alpha) - 1.0)
    # cola Cauchy (volcada como en el original)
    uc = 1.0 - u[~m_gauss]
    out[~m_gauss] = -htc_gamma * np.tan(np.pi * (uc / alpha - 0.5))
    return out


def sample_ht_gamma(rng, n, mu=HTG_MU, lam=HTG_LAMBDA, k=HTG_K,
                    scale=HTG_SCALE, gauss_sigma=GAUSS_SIGMA):
    """Mezcla N(mu, sigma) + Gamma(k, rate=lam) con pesos 1/(1+scale) y
    scale/(1+scale). Es EXACTAMENTE la CDF del original (mezcla, no suma),
    pero muestreada por componentes: O(n) sin fsolve."""
    w_tail = scale / (1.0 + scale)
    tail = rng.random(n) < w_tail
    out = rng.normal(mu, gauss_sigma, n)
    out[tail] = rng.gamma(k, 1.0 / lam, int(tail.sum()))
    return out


class ScheduledRanging:
    """Cadencia realista por anchor: una medida por intervalo medio con
    jitter uniforme +-10 % (igual que UWBGenerator) y ruido elegible."""

    def __init__(self, anchors, interval=1.0 / 36.0, model="ht_cauchy", seed=1, **kw):
        self.anchors = [tuple(a) for a in anchors]
        self.interval = interval
        self.jitter = 0.1 * interval
        self.model = model
        self.kw = kw
        self.rng = np.random.default_rng(seed)
        self.next_meas = interval + self.rng.uniform(-self.jitter, self.jitter, len(anchors))

    def _noise(self):
        if self.model == "gauss":
            return float(sample_gauss(self.rng, 1, **self.kw)[0])
        if self.model == "ht_cauchy":
            return float(sample_ht_cauchy(self.rng, 1, **self.kw)[0])
        if self.model == "ht_gamma":
            return float(sample_ht_gamma(self.rng, 1, **self.kw)[0])
        raise ValueError(self.model)

    def poll(self, pos, t):
        """Devuelve {anchor_idx: distancia_medida} de las medidas que tocan en t."""
        pos = np.asarray(pos, dtype=float)
        out = {}
        for i, a in enumerate(self.anchors):
            if t >= self.next_meas[i]:
                self.next_meas[i] += self.interval + self.rng.uniform(-self.jitter, self.jitter)
                true_d = float(np.linalg.norm(pos - np.asarray(a)))
                out[i] = true_d + self._noise()
        return out


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    for name, fn in [("gauss", sample_gauss), ("ht_cauchy", sample_ht_cauchy), ("ht_gamma", sample_ht_gamma)]:
        e = np.abs(fn(rng, 100000))
        print(f"{name}: MAE={e.mean():.4f} m p50={np.percentile(e,50):.4f} "
              f"p95={np.percentile(e,95):.4f} p99={np.percentile(e,99):.4f} [simulado]")
    anchors = [(0, 0, 2.2), (5, 0, 1.0), (5, 5, 2.2), (0, 5, 1.0)]
    sim = ScheduledRanging(anchors, seed=3)
    counts = {i: 0 for i in range(len(anchors))}
    t = 0.0
    while t < 20.0:
        for i in sim.poll((2.0, 2.0, 1.2), t):
            counts[i] += 1
        t += 0.001
    print("Hz por anchor en 20 s:", {i: c / 20.0 for i, c in counts.items()}, "[simulado]")
