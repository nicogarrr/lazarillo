#!/usr/bin/env python3
"""test_ieee802154a.py - valida el modelo CM1/CM2 contra las dianas publicadas
del informe 802.15.4a [simulado vs leido]. Sin hardware: todo estadistico."""
import numpy as np

from ieee802154a import CM, generate_pdp, pdp_stats, first_path_bias_ns

N_REAL = 200


def _stats(model, n=N_REAL):
    return [pdp_stats(*generate_pdp(model, seed=s)) for s in range(n)]


def test_reproducible_con_seed():
    d1, a1 = generate_pdp("CM1", seed=42)
    d2, a2 = generate_pdp("CM2", seed=42)  # distinto modelo, misma semilla
    d3, a3 = generate_pdp("CM1", seed=42)
    assert np.array_equal(d1, d3) and np.array_equal(a1, a3)


def test_energia_y_sombra():
    # sin sombra la energia de la realizacion es 1 por construccion; con sombra
    # la media en dB sobre muchas realizaciones debe rondar 0 dB
    eds = [10 * np.log10(np.sum(generate_pdp("CM1", seed=s)[1] ** 2)) for s in range(N_REAL)]
    assert abs(np.mean(eds)) < 1.0  # diana del informe: media ~0 dB, std 3 dB
    assert 2.0 < np.std(eds) < 4.5


def test_cm1_dianas_publicadas():
    st = _stats("CM1")
    me = np.mean([s["mean_excess_ns"] for s in st])
    rms = np.mean([s["rms_ds_ns"] for s in st])
    np85 = np.mean([s["np85"] for s in st])
    # dianas del informe [leido]: 5.0 ns / 5 ns / 20.8; tolerancia por n finito
    assert abs(me - CM["CM1"]["mean_excess_ns"]) < 1.5
    assert abs(rms - CM["CM1"]["rms_ds_ns"]) < 1.5
    assert abs(np85 - CM["CM1"]["np85"]) < 0.35 * CM["CM1"]["np85"]


def test_cm2_dianas_publicadas():
    st = _stats("CM2")
    me = np.mean([s["mean_excess_ns"] for s in st])
    rms = np.mean([s["rms_ds_ns"] for s in st])
    np85 = np.mean([s["np85"] for s in st])
    assert abs(me - CM["CM2"]["mean_excess_ns"]) < 2.0
    assert abs(rms - CM["CM2"]["rms_ds_ns"]) < 2.0
    assert abs(np85 - CM["CM2"]["np85"]) < 0.35 * CM["CM2"]["np85"]


def test_cm2_mas_disperso_que_cm1():
    assert np.mean([s["rms_ds_ns"] for s in _stats("CM2")]) > \
           np.mean([s["rms_ds_ns"] for s in _stats("CM1")])


def test_first_path_bias_no_negativo_y_peor_en_nlos():
    # el detector discreto nunca se adelanta al primer camino verdadero
    b1 = [first_path_bias_ns(*generate_pdp("CM1", seed=s)) for s in range(50)]
    b2 = [first_path_bias_ns(*generate_pdp("CM2", seed=s)) for s in range(50)]
    assert min(b1 + b2) >= 0.0
    # y en NLOS (CM2) el sesgo medio es mayor que en LOS (CM1) [simulado]
    assert np.mean(b2) > np.mean(b1)
