# -*- coding: utf-8 -*-
"""test_house_setup.py - bateria del tunel de viento para el alta de casa.

Escenarios (todo SIMULADO, sin hardware):
  H1 habitacion sencilla: volcado A2A -> mapa -> puerta OK -> marco casa ->
     RMSE de ancla bajo.
  H2 casa con paredes: perdida de pares por NLOS; la puerta decide OK o
     "geometria insuficiente", nunca una config a ciegas.
  H3 pasillo degenerado: anclas en linea estrecha -> la puerta RECHAZA.
  H4 ancla movida: segundo volcado con una ancla desplazada -> detectada
     como sospechosa; la config vigente no se reaplica.
  H5 perdida de enlace: un ancla sin respuesta (solo fails) -> parseo la
     marca ausente y la puerta rechaza si la conectividad no llega.
  H6 paseo de ensenanza: 2 habitaciones bien paseadas + 1 con pocas
     muestras; clasificacion honesta: dentro -> nombre; fuera o en la mal
     aprendida -> "ubicacion no confirmada".
  H7 contrato JSON: build/validate round-trip; configs corruptas (bounds,
     version, duplicados) -> errores fail-closed.
"""
import json
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from anchor_autocal import ROOM6, pair_dists, procrustes_rmse
try:
    from anchor_house import ANCHORS as HOUSE12, walls_between as house_walls
except ImportError:
    HOUSE12 = None

import house_setup as hs


def dump_from_pairs(D, M, seed=7):
    """Sintetiza un volcado JSONL como el del modo mantenimiento (PR #223):
    3 rondas por par medido, IDs 1-based."""
    rng = np.random.default_rng(seed)
    n = len(D)
    lines = ['{"t":"a2a_session","rounds":3,"anchors":%d}' % n]
    for k in range(3):
        for i in range(n):
            for j in range(i + 1, n):
                if not M[i, j]:
                    if k == 0:
                        lines.append('{"t":"a2a_fail","from":%d,"to":%d,"round":%d}'
                                     % (i + 1, j + 1, k))
                    continue
                d = D[i, j] + rng.normal(0, 0.01)
                lines.append(
                    '{"t":"a2a_range","from":%d,"to":%d,"dist_m":%.4f,"rssi":-71.2,"round":%d}'
                    % (i + 1, j + 1, d, k))
    return "\n".join(lines)


def registrar_poses(A_local, A_true, rows=(0, 1, 2), sigma=0.05, seed=11):
    """La app registra 3 poses del tag con ARCore junto a 3 anclas: las
    poses de casa son la verdad + ruido de registro; el ajuste NO ve la
    verdad. ARCore devuelve (x,y,z) alineado a gravedad."""
    rng = np.random.default_rng(seed)
    rows = list(rows)
    P = np.asarray(A_local, float)[rows, :3]
    Q = np.asarray(A_true, float)[rows, :3] + rng.normal(0, sigma, (3, 3))
    return P, Q


class TestAltaCasa(unittest.TestCase):
    def test_h1_habitacion_sencilla(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertTrue(res["ok"], res["motivos"])
        self.assertLess(res["rmse_pares"], 0.15)
        P, Q = registrar_poses(res["A_local"], A)
        R, t, _ = hs.kabsch_frame(P, Q)
        A_casa = hs.apply_frame(res["A_local"], R, t)
        _, err = procrustes_rmse(A_casa[:, :2], A[:, :2])
        rmse = float(np.sqrt(np.mean(err ** 2)))
        self.assertLess(rmse, 0.20, "RMSE ancla habitacion sencilla: %.3f m" % rmse)
        cfg = hs.build_house_config(A_casa, res["stats"]["ids"])
        self.assertEqual(hs.validate_house_config(cfg, num_anchors=len(A)), [])

    def test_h2_casa_con_paredes(self):
        if HOUSE12 is None:
            self.skipTest("anchor_house no disponible")
        A = np.array(HOUSE12, float)
        D, M, W = pair_dists(A, seed=1, reps=20, wall_fn=house_walls)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        if res["ok"]:
            # geometria suficiente pese a las paredes: el mapa existe y el
            # residual de pares es razonable
            self.assertLess(res["rmse_pares"], 0.5)
        else:
            # rechazo honesto con motivo, nunca config a ciegas
            self.assertTrue(res["motivos"])

    def test_h3_pasillo_degenerado(self):
        # 5 anclas a lo largo de un pasillo de 0.8 m de ancho: la coordenada
        # transversal no queda fijada -> geometria insuficiente
        A = np.array([[x, 0.8 * (k % 2), 2.2] for k, x in
                      enumerate([0.5, 2.5, 4.5, 6.5, 8.5])], float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertFalse(res["ok"], "un pasillo de 0.8 m NO debe publicar config")
        self.assertTrue(any("geometria" in m or "extension" in m or "colineal" in m
                            for m in res["motivos"]), res["motivos"])

    def test_h4_ancla_movida(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertTrue(res["ok"], res["motivos"])
        cfg = hs.build_house_config(res["A_local"], res["stats"]["ids"])
        # la ancla 3 se mueve 1.2 m: nuevo volcado con la geometria nueva
        A2 = A.copy()
        A2[2] += [1.2, 0.0, 0.0]
        D2, M2, _ = pair_dists(A2, seed=2, reps=20)
        sospechosas, residuales = hs.detect_moved_anchor(cfg, dump_from_pairs(D2, M2))
        self.assertIn(3, sospechosas,
                      "ancla movida no detectada; residuales=%s" % (residuales,))

    def test_h5_perdida_de_enlace(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        # la ancla 6 no responde a nadie: solo fails
        M5 = M.copy()
        M5[5, :] = M5[:, 5] = False
        Dp, Mp, Wp, stats = hs.parse_a2a_jsonl(dump_from_pairs(D, M5))
        self.assertEqual(stats["pairs_measured"], 10)  # C(5,2)
        res = hs.autocal_from_dump(dump_from_pairs(D, M5), seed=1)
        self.assertFalse(res["ok"], "una ancla sorda no puede salir en la config")
        self.assertTrue(any("sin pares" in m for m in res["motivos"]), res["motivos"])

    def test_h6_paseo_ensenanza(self):
        rng = np.random.default_rng(3)
        comedor = np.column_stack([rng.uniform(0.5, 5.5, 120), rng.uniform(0.5, 3.5, 120)])
        cocina = np.column_stack([rng.uniform(6.5, 10.5, 120), rng.uniform(0.5, 3.5, 120)])
        pasillo = np.column_stack([rng.uniform(5.8, 6.2, 8), rng.uniform(0.5, 3.5, 8)])
        rooms, unconfirmed = hs.learn_rooms(
            {"comedor": comedor, "cocina": cocina, "pasillo": pasillo})
        nombres = {r["name"] for r in rooms}
        self.assertEqual(nombres, {"comedor", "cocina"})
        self.assertEqual([u["name"] for u in unconfirmed], ["pasillo"])
        self.assertEqual(unconfirmed[0]["status"], "zona no comprobada")
        # dentro de una habitacion aprendida -> su nombre
        self.assertEqual(hs.classify_room(rooms, np.array([3.0, 2.0])), "comedor")
        self.assertEqual(hs.classify_room(rooms, np.array([8.0, 2.0])), "cocina")
        # en la zona mal aprendida o nunca paseada -> NO confirmada, nunca inventada
        self.assertEqual(hs.classify_room(rooms, np.array([6.0, 2.0])), hs.NO_CONFIRMADA)
        self.assertEqual(hs.classify_room(rooms, np.array([30.0, 30.0])), hs.NO_CONFIRMADA)

    def test_h7_contrato_json(self):
        A = np.array(ROOM6, float)
        ids = list(range(1, 7))
        cfg = hs.build_house_config(A, ids, src="house-setup/test")
        self.assertEqual(hs.validate_house_config(cfg, num_anchors=6), [])
        # round-trip JSON (lo que subiria la app)
        cfg2 = json.loads(json.dumps(cfg))
        self.assertEqual(hs.validate_house_config(cfg2, num_anchors=6), [])
        # fuera de bounds -> fail-closed
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][0]["x"] = 99.0
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        # version no soportada
        mal = json.loads(json.dumps(cfg))
        mal["v"] = 99
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        # id duplicado
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][1]["id"] = mal["anchors"][0]["id"]
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        # numero de anclas distinto del firmware
        self.assertTrue(hs.validate_house_config(cfg, num_anchors=5))


class TestParseoVolcado(unittest.TestCase):
    def test_lineas_corruptas_no_abortan(self):
        txt = ('{"t":"a2a_range","from":1,"to":2,"dist_m":3.00,"round":0}\n'
               'linea rota del serial\n'
               '{"t":"a2a_range","from":1,"to":2,"dist_m":3.02,"round":1}\n'
               '{"t":"a2a_range","from":1,"to":2,"dist_m":999.0,"round":2}\n')  # implausible
        D, M, W, stats = hs.parse_a2a_jsonl(txt)
        self.assertAlmostEqual(D[0, 1], 3.01, places=3)
        self.assertEqual(stats["ranges_parsed"], 2)  # la implausible no entra

    def test_triada_colineal_rechazada(self):
        P = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], float)
        Q = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], float)
        with self.assertRaises(ValueError):
            hs.kabsch_frame(P, Q)

    def test_quiralidad_espejo(self):
        # mapa local en espejo respecto al marco casa: la triada de casa manda
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertTrue(res["ok"], res["motivos"])
        P, Q = registrar_poses(res["A_local"], A)
        R, t, _ = hs.kabsch_frame(P, Q)
        A_casa = hs.apply_frame(res["A_local"], R, t)
        _, err = procrustes_rmse(A_casa[:, :2], A[:, :2])
        self.assertLess(float(np.sqrt(np.mean(err ** 2))), 0.20)


if __name__ == "__main__":
    unittest.main()
