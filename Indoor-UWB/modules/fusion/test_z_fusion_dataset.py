#!/usr/bin/env python3
"""Dataset Monte Carlo etiquetado: la clasificacion de observabilidad de z
predice el error real de un estimador de rangos, no solo el CRLB teorico.

Estimador Gauss-Newton ponderado propio del test (no el solver Rust ni el
firmware): sirve para contrastar la puerta contra verdad simulada con
semilla fija. Simulacion: no es evidencia de hardware ni de la campana z
de docs/PROTOCOLO_Z.md, que sigue pendiente de captura real.
"""
import math
import random
import unittest

from z_observability import assess_z

DIVERSA6 = [[0, 0, .3], [4, 0, 2.4], [0, 4, 2.4],
            [4, 4, .3], [2, 0, 1.4], [2, 4, .8]]
TECHO = [[0, 0, 2.5], [4, 0, 2.5], [0, 4, 2.5],
         [4, 4, 2.5], [2, 0, 2.5], [2, 4, 2.5]]
PLANO_MEDIO = [[a[0], a[1], 1.6] for a in TECHO]
TRUTH = [2.0, 2.0, 1.0]


def _solve3(m, b):
    (a, c, d), (e, f, g), (h, i, j) = m
    A = f * j - g * i
    B = -(e * j - g * h)
    C = e * i - f * h
    det = a * A + c * B + d * C
    if abs(det) < 1e-18:
        return None
    inv = [[A, -(c * j - d * i), c * g - d * f],
           [B, a * j - d * h, -(a * g - d * e)],
           [C, -(a * i - c * h), a * f - c * e]]
    return [sum(inv[r][k] * b[k] for k in range(3)) / det for r in range(3)]


def estimate(anchors, ranges, sigma, init):
    """Gauss-Newton ponderado con amortiguacion; None si no converge."""
    p = list(init)
    for _ in range(60):
        info = [[0.0] * 3 for _ in range(3)]
        grad = [0.0] * 3
        for a, meas in zip(anchors, ranges):
            d = [p[k] - a[k] for k in range(3)]
            r = math.sqrt(sum(x * x for x in d))
            if r < 1e-9:
                return None
            u = [x / r for x in d]
            w = 1.0 / (sigma * sigma)
            for i in range(3):
                grad[i] += w * u[i] * (meas - r)
                for j in range(3):
                    info[i][j] += w * u[i] * u[j]
        for i in range(3):
            info[i][i] += 1e-9
        step = _solve3(info, grad)
        if step is None or not all(math.isfinite(x) for x in step):
            return None
        # paso acotado: evita saltos a otra cuenca en geometria pobre
        n = math.sqrt(sum(x * x for x in step))
        if n > 0.5:
            step = [x * 0.5 / n for x in step]
        p = [p[k] + step[k] for k in range(3)]
        if n < 1e-10:
            break
    return p


def run_dataset(anchors, sigma, init, trials=300, seed=20261213,
                bias_m=0.0):
    rng = random.Random(seed)
    errs_z, errs_xy, fails = [], [], 0
    for _ in range(trials):
        ranges = [math.dist(TRUTH, a) + bias_m + rng.gauss(0, sigma)
                  for a in anchors]
        p = estimate(anchors, ranges, sigma, init)
        if p is None:
            fails += 1
            continue
        errs_z.append(p[2] - TRUTH[2])
        errs_xy.append(math.hypot(p[0] - TRUTH[0], p[1] - TRUTH[1]))
    rmse_z = math.sqrt(sum(e * e for e in errs_z) / len(errs_z))
    return {'rmse_z': rmse_z,
            'bias_z': sum(errs_z) / len(errs_z),
            'rmse_xy': math.sqrt(sum(e * e for e in errs_xy) / len(errs_xy)),
            'fails': fails, 'n': len(errs_z)}


class TestZFusionDataset(unittest.TestCase):
    def test_observable_rmse_z_bajo_umbral_de_altura(self):
        for anchors in (DIVERSA6, TECHO):
            gate = assess_z(anchors, TRUTH, [.05] * len(anchors))
            self.assertTrue(gate['observable'], gate)
            ds = run_dataset(anchors, .05, [2, 2, 1.2])
            self.assertEqual(ds['fails'], 0)
            self.assertLess(ds['rmse_z'], 0.25, ds)  # umbral PROTOCOLO_Z
            self.assertLess(ds['rmse_xy'], 0.15, ds)

    def test_rmse_empirico_acompana_crlb(self):
        gate = assess_z(DIVERSA6, TRUTH, [.05] * 6)
        ds = run_dataset(DIVERSA6, .05, [2, 2, 1.2], trials=600)
        # Monte Carlo con semilla: el RMSE empirico debe caer cerca del
        # CRLB predicho (factor holgado, no igualdad inventada).
        self.assertGreater(ds['rmse_z'], 0.6 * gate['sigma_z_m'], ds)
        self.assertLess(ds['rmse_z'], 1.6 * gate['sigma_z_m'], ds)

    def test_no_observable_por_sigma_rmse_alto_de_verdad(self):
        # Sigma declarada grande: la puerta rechaza y el dataset confirma
        # que el RMSE de z supera el umbral de altura de verdad.
        gate = assess_z(DIVERSA6, TRUTH, [.30] * 6)
        self.assertFalse(gate['observable'])
        self.assertEqual(gate['reason'], 'sigma_z')
        ds = run_dataset(DIVERSA6, .30, [2, 2, 1.2])
        self.assertGreater(ds['rmse_z'], 0.25, ds)

    def test_espejo_coplanar_atrae_al_estimador(self):
        # Inicializado sobre el plano medio, el estimador converge al
        # espejo z~2,2 con rangos casi perfectos: error de z ~1,2 m que
        # ningun residuo delata. La puerta debe rechazar esta geometria.
        gate = assess_z(PLANO_MEDIO, TRUTH, [.03] * 6)
        self.assertFalse(gate['observable'])
        self.assertEqual(gate['reason'], 'mirror_ambiguity')
        ds = run_dataset(PLANO_MEDIO, .03, [2, 2, 2.0])
        self.assertGreater(ds['bias_z'], 0.9, ds)
        self.assertLess(ds['rmse_xy'], 0.15, ds)  # x/y bien, z espejo

    def test_sesgo_comun_sigue_la_ganancia_predicha(self):
        # Sesgo comun de rango (p. ej. retardo de antena sin calibrar):
        # desplaza z segun la geometria; en techo coplanar el desplazamiento
        # es mayor que con alturas diversas. La puerta no lo corrige: lo
        # que se afirma es solo el orden, medido en el dataset.
        techo = run_dataset(TECHO, .01, [2, 2, 1.2], trials=200,
                            bias_m=0.10)
        diversa = run_dataset(DIVERSA6, .01, [2, 2, 1.2], trials=200,
                              bias_m=0.10)
        self.assertGreater(abs(techo['bias_z']),
                           abs(diversa['bias_z']), (techo, diversa))

    def test_clasificacion_etiquetada(self):
        casos = [
            (DIVERSA6, .05, True), (TECHO, .05, True),
            (PLANO_MEDIO, .03, False), (DIVERSA6, .30, False),
            (TECHO, .30, True),  # techo: sigma_z sigue bajo el umbral
            (PLANO_MEDIO, .30, False),
        ]
        for anchors, sigma, esperado in casos:
            gate = assess_z(anchors, TRUTH, [sigma] * len(anchors))
            self.assertEqual(gate['observable'], esperado,
                             (sigma, gate))


if __name__ == '__main__':
    unittest.main()
