#!/usr/bin/env python3
"""test_rt_channel_sionna.py - backend fisico opcional. Se salta sin sionna.
Numeros de referencia medidos en el sandbox (ver cabecera de rt_channel_sionna)."""
import time

import numpy as np
import pytest

pytest.importorskip("sionna", reason="backend opcional: pip install sionna")

from rt_channel_sionna import C_M_S, load_room, trace_paths, ranging_bias


@pytest.fixture(scope="module")
def scene():
    return load_room(5.0, 5.0, 2.6)


def test_los_delay_exacto(scene):
    tau, _ = trace_paths(scene, (-2, -2, 2.2), (2, 2, 1.2))
    d = np.linalg.norm(np.array([-2, -2, 2.2]) - np.array([2, 2, 1.2]))
    # medido en sandbox: error <0.01 ns; margen x5
    assert abs(tau.min() - d / C_M_S) < 0.05e-9


def test_hay_multicamino(scene):
    tau, amp = trace_paths(scene, (-2, -2, 2.2), (2, 2, 1.2))
    assert len(tau) > 5  # medido: 57 caminos con max_depth=3
    order = np.argsort(tau)
    # el primer camino es el mas fuerte en LOS con paredes de hormigon
    assert amp[order[0]] == amp.max()


def test_amplitud_los_espacio_libre(scene):
    tau, amp = trace_paths(scene, (-2, -2, 2.2), (2, 2, 1.2))
    d = np.linalg.norm(np.array([-2, -2, 2.2]) - np.array([2, 2, 1.2]))
    fs = (C_M_S / 6.5e9) / (4 * np.pi * d)
    assert abs(amp.max() - fs) / fs < 0.05  # medido: coinciden al <1 %


def test_tiempo_razonable_cpu(scene):
    t0 = time.time()
    trace_paths(scene, (-2, -2, 2.2), (2, 2, 1.2))
    assert time.time() - t0 < 60.0  # medido: ~0.5 s tras compilacion LLVM


def test_ranging_bias_los_pequeno(scene):
    b = ranging_bias(scene, (-2, -2, 2.2), (2, 2, 1.2))
    assert abs(b) < 0.05  # LOS limpio: sesgo <5 cm [medido ~0 cm]
