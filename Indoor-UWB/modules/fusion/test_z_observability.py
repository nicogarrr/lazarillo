#!/usr/bin/env python3
"""Puerta de observabilidad de z (host fusion) + cableado en Consumer.

Simulacion/geometria pura: no es evidencia de hardware. La z refinada por
el solver solo puede usarse aguas abajo si la geometria de las anclas
usadas la mide de verdad (CRLB) y no hay espejo coplanar plausible.
"""
import math
import unittest
from unittest import mock

from z_observability import assess_z

DIVERSA6 = [[0, 0, .3], [4, 0, 2.4], [0, 4, 2.4],
            [4, 4, .3], [2, 0, 1.4], [2, 4, .8]]
TECHO = [[0, 0, 2.5], [4, 0, 2.5], [0, 4, 2.5],
         [4, 4, 2.5], [2, 0, 2.5], [2, 4, 2.5]]
PLANO_MEDIO = [[a[0], a[1], 1.6] for a in TECHO]
POS = [2, 2, 1.0]


class TestAssessZ(unittest.TestCase):
    def test_diversa6_observable_con_sigma_y_gdop(self):
        r = assess_z(DIVERSA6, POS, [.05] * 6)
        self.assertTrue(r['observable'], r)
        self.assertEqual(r['status'], 'OBSERVABLE')
        self.assertLess(r['sigma_z_m'], 0.25)
        self.assertAlmostEqual(r['gdop_z'], r['sigma_z_m'] / .05, places=9)
        self.assertFalse(r['mirror_plausible'])

    def test_techo_coplanar_espejo_fuera_de_banda_observable(self):
        # Anclas coplanares en el techo: el espejo queda a z=4,0 (sobre el
        # techo, fuera de la banda del tag) y el CRLB es pequeno.
        r = assess_z(TECHO, POS, [.05] * 6)
        self.assertTrue(r['observable'], r)
        self.assertAlmostEqual(r['mirror_z_m'], 4.0, places=9)
        self.assertAlmostEqual(r['anchor_plane_rms_m'], 0.0, places=12)

    def test_coplanar_espejo_plausible_rechaza_aunque_sigma_pequeno(self):
        # Mismo CRLB pequeno, pero el espejo (z=2,2) es una altura creible:
        # los rangos no distinguen tag de espejo. Debe rechazar.
        r = assess_z(PLANO_MEDIO, POS, [.03] * 6)
        self.assertFalse(r['observable'], r)
        self.assertEqual(r['reason'], 'mirror_ambiguity')
        self.assertTrue(r['mirror_plausible'])
        self.assertLess(r['sigma_z_m'], 0.25)  # el CRLB solo no basta
        self.assertAlmostEqual(r['mirror_z_m'], 2.2, places=9)

    def test_sigma_declarada_manda(self):
        # Misma geometria buena: con sigma de rango declarada grande la z
        # deja de estar medida; sin sigma declarada no se aprueba.
        self.assertTrue(assess_z(DIVERSA6, POS, [.05] * 6)['observable'])
        r = assess_z(DIVERSA6, POS, [.30] * 6)
        self.assertFalse(r['observable'])
        self.assertEqual(r['reason'], 'sigma_z')
        self.assertGreater(r['sigma_z_m'], 0.25)
        r = assess_z(DIVERSA6, POS, None)
        self.assertFalse(r['observable'])
        self.assertEqual(r['status'], 'UNKNOWN_SIGMA')

    def test_menos_de_4_rangos_y_colineal(self):
        r = assess_z(DIVERSA6[:3], POS, [.05] * 3)
        self.assertFalse(r['observable'])
        self.assertEqual(r['reason'], 'insufficient_anchors')
        colineal = [[0, 2, 1], [1, 2, 1], [3, 2, 1], [4, 2, 1]]
        r = assess_z(colineal, POS, [.05] * 4)
        self.assertFalse(r['observable'], r)

    def test_entrada_invalida_fail_closed_sin_excepcion(self):
        for anchors, pos, sig in [
                (None, POS, [.05] * 6), (DIVERSA6, None, [.05] * 6),
                (DIVERSA6, [2, 2, float('nan')], [.05] * 6),
                (DIVERSA6, POS, [.05] * 5),
                (DIVERSA6, POS, [0] * 6),
                (DIVERSA6, POS, [-.1] * 6),
                ([[0, 0]] * 6, POS, [.05] * 6),
                ('basura', POS, [.05] * 6)]:
            r = assess_z(anchors, pos, sig)
            self.assertFalse(r['observable'], (anchors, pos, sig, r))


def _consumer(anchors):
    from consumer import Consumer
    return Consumer({str(i): a for i, a in enumerate(anchors)},
                    'fake-solver', {'n1': 'room'},
                    frame_id='demo-meters-floor0')


def _msg(anchors, sigma=.05, **over):
    d = dict(tag_id=7, boot_id=3, seq=1, units='m', fix_valid=True,
             fix_age_ms=20, z_clamped=False,
             position=dict(x=2, y=2, z=1), evidence='SIMULATED',
             experiment_ranges=[{'anchor_id': i,
                                 'range_m': math.dist(POS, a),
                                 'uncertainty_m': sigma, 'quality': 1.0}
                                for i, a in enumerate(anchors)])
    d.update(over)
    return d


def _ingest(anchors, stdout, sigma=.05, **over):
    c = _consumer(anchors)
    proc = mock.Mock(stdout=stdout)
    with mock.patch('consumer.subprocess.run', return_value=proc):
        return c.ingest('uwb/tag/7/status', _msg(anchors, sigma, **over), 100)


class TestConsumerGate(unittest.TestCase):
    def test_z_observable_se_conserva(self):
        r = _ingest(DIVERSA6, '2 2 1 0.1 0\n')
        self.assertTrue(r['refined'])
        self.assertEqual(r['position_m'], [2.0, 2.0, 1.0])
        self.assertTrue(r['z_valid'])
        self.assertEqual(r['z_observability']['status'], 'OBSERVABLE')

    def test_z_espejo_se_anula_conservando_xy(self):
        # El solver devuelve el espejo z=2,2 con residuos perfectos: la
        # puerta lo anula y conserva x/y refinado (como z_clamped).
        r = _ingest(PLANO_MEDIO, '2 2 2.2 0.0 0\n')
        self.assertTrue(r['refined'])
        self.assertEqual(r['position_m'], [2.0, 2.0, None])
        self.assertFalse(r['z_valid'])
        self.assertFalse(r['z_clamped'])
        self.assertEqual(r['z_observability']['reason'], 'mirror_ambiguity')

    def test_sin_rangos_observabilidad_unknown_y_z_intacta(self):
        c = _consumer(DIVERSA6)
        d = _msg(DIVERSA6)
        del d['experiment_ranges'], d['evidence']
        r = c.ingest('uwb/tag/7/status', d, 100)
        self.assertEqual(r['position_m'], [2, 2, 1])
        self.assertTrue(r['z_valid'])
        self.assertEqual(r['z_observability']['status'], 'UNKNOWN')

    def test_rechazados_del_solver_cuentan_para_la_puerta(self):
        # Si el solver rechaza las anclas que dan diversidad de altura, la
        # geometria usada puede dejar de medir z aunque el conjunto total
        # si la midiera: la puerta juzga solo las usadas.
        r = _ingest(DIVERSA6, '2 2 1 0.1 4 0 1 2 3\n')
        self.assertEqual(r['rejected_anchors'], [0, 1, 2, 3])
        self.assertEqual(r['z_observability']['n_anchors'], 2)
        self.assertEqual(r['position_m'], [2.0, 2.0, None])
        self.assertFalse(r['z_valid'])


if __name__ == '__main__':
    unittest.main()
