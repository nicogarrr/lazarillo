#!/usr/bin/env python3
"""test_noise_heavytail.py - chequeos estadisticos del ruido heavy-tail
[simulado; forma validada contra las cifras medidas en el sandbox con la
implementacion original de SUPfeiffer/uwb-simulator]."""
import time

import numpy as np

from noise_heavytail import (ScheduledRanging, sample_gauss, sample_ht_cauchy,
                             sample_ht_gamma)


def test_heavy_tail_cauchy_vs_gauss():
    rng = np.random.default_rng(0)
    g = np.abs(sample_gauss(rng, 100000))
    c = np.abs(sample_ht_cauchy(rng, 100000))
    ratio_g = np.percentile(g, 99) / np.percentile(g, 50)
    ratio_c = np.percentile(c, 99) / np.percentile(c, 50)
    # medido con el original: gauss ~3.8x, ht_cauchy ~70x
    assert ratio_g < 5.0
    assert ratio_c > 10.0 * ratio_g


def test_ht_gamma_media_mezcla():
    rng = np.random.default_rng(0)
    x = sample_ht_gamma(rng, 200000)
    # mezcla exacta: (mu + scale*k/lambda) / (1+scale) = (0.1 + 2/3.5)/2 = 0.3357
    assert abs(x.mean() - 0.3357) < 0.01
    # el componente Gamma es >= 0: masa de positivos muy por encima del Gaussiano
    assert (x > 0).mean() > 0.9


def test_vectorizacion_rapida():
    rng = np.random.default_rng(0)
    t0 = time.time()
    sample_ht_gamma(rng, 100000)
    dt = time.time() - t0
    assert dt < 2.0  # el original con fsolve tarda ~12 s [medido]


def test_cadencia_36hz():
    anchors = [(0, 0, 2.2), (5, 0, 1.0), (5, 5, 2.2), (0, 5, 1.0),
               (2.5, 2.5, 2.2), (2.5, 0, 1.5)]
    sim = ScheduledRanging(anchors, interval=1 / 36.0, seed=3)
    counts = {i: 0 for i in range(len(anchors))}
    t = 0.0
    while t < 20.0:
        for i in sim.poll((2.0, 2.0, 1.2), t):
            counts[i] += 1
        t += 0.001
    for i, c in counts.items():
        hz = c / 20.0
        assert 34.0 < hz < 38.0  # medido con el original: 35.9-36.0 Hz


def test_reproducible():
    a = ScheduledRanging([(0, 0, 2.2)], seed=9)
    b = ScheduledRanging([(0, 0, 2.2)], seed=9)
    ra = [a.poll((1, 1, 1), t * 0.01) for t in range(50)]
    rb = [b.poll((1, 1, 1), t * 0.01) for t in range(50)]
    assert ra == rb
