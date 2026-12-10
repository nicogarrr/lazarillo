# -*- coding: utf-8 -*-
"""test_house_setup.py - bateria del tunel de viento para el alta de casa.

Escenarios (todo SIMULADO, sin hardware):
  H1 habitacion sencilla: volcado A2A (formato EXACTO del firmware #223) ->
     mapa -> marco casa con 4 registros ARCore no coplanares -> puerta en el
     marco real -> RMSE de ancla bajo.
  H2 casa con paredes: perdida de pares por NLOS; la puerta decide OK o
     "geometria insuficiente", nunca una config a ciegas.
  H3 pasillo degenerado: anclas en linea estrecha -> la puerta RECHAZA.
  H4 ancla movida: segundo volcado con una ancla desplazada -> detectada;
     una ancla ausente del volcado es "sin_datos", NUNCA "no movida".
  H5 perdida de enlace: un ancla sin respuesta (solo fails) -> cierre previo.
  H6 paseo de ensenanza: 2 habitaciones bien paseadas + 1 con pocas
     muestras; clasificacion honesta: dentro -> nombre; fuera, en la mal
     aprendida o en SOLAPE de poligonos -> "ubicacion no confirmada".
  H7 contrato JSON: build/validate + adaptador al cuerpo del POST de #224
     (end-to-end con IDs fijos); configs corruptas (bounds, version,
     duplicados, NO FINITOS) -> errores fail-closed.
  Parseo: fixture literal con el formato del sketch, filas corruptas
     (arrays JSON, filas incompletas, no finitas) descartadas sin excepcion.
  Marco: <4 registros, coplanares, alto residual y quiralidad espejo.
"""
import json
import math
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

# Filas literales en el formato EXACTO que emite anchor.ino (PR #223):
#   {"type":"a2a_range","from":i,"to":j,"d_m":d,"rssi_dbm":r,"fp_dbm":f,"round":k}
#   {"type":"a2a_fail","from":i,"to":j,"reason":"...","round":k}
FIXTURE_VUELCO = (
    '{"type":"a2a_session","event":"start","anchor":1,"rounds":3,"ids":2}\n'
    '{"type":"a2a_range","from":1,"to":2,"d_m":3.000,"rssi_dbm":-71.2,"fp_dbm":-74.0,"round":0}\n'
    '{"type":"a2a_range","from":1,"to":2,"d_m":3.020,"rssi_dbm":-71.4,"fp_dbm":-74.1,"round":1}\n'
    '{"type":"a2a_range","from":1,"to":2,"d_m":2.990,"rssi_dbm":-71.1,"fp_dbm":-73.9,"round":2}\n'
    '{"type":"a2a_session","event":"done","rounds":3,"ok":3,"fail":0}\n'
)


def dump_from_pairs(D, M, seed=7):
    """Sintetiza un volcado JSONL con el formato EXACTO del firmware (#223):
    3 rondas por par medido, IDs 1-based, ruido de re-medida 1 cm."""
    rng = np.random.default_rng(seed)
    n = len(D)
    lines = ['{"type":"a2a_session","event":"start","anchor":1,"rounds":3,"ids":%d}' % n]
    for k in range(3):
        for i in range(n):
            for j in range(i + 1, n):
                if not M[i, j]:
                    if k == 0:
                        lines.append('{"type":"a2a_fail","from":%d,"to":%d,"reason":"timeout","round":%d}'
                                     % (i + 1, j + 1, k))
                    continue
                d = D[i, j] + rng.normal(0, 0.01)
                lines.append(
                    '{"type":"a2a_range","from":%d,"to":%d,"d_m":%.3f,"rssi_dbm":-71.2,"fp_dbm":-74.0,"round":%d}'
                    % (i + 1, j + 1, d, k))
    lines.append('{"type":"a2a_session","event":"done","rounds":3,"ok":1,"fail":0}')
    return "\n".join(lines)


# Filas de registro (4 no coplanares de ROOM6: z = 2.13, 2.49, 0.26, 0.14).
ROWS4 = (0, 1, 3, 4)


def registrar_poses(A_local, A_true, rows=ROWS4, sigma=0.05, seed=11):
    """La app registra >=4 poses del tag con ARCore (alineadas a gravedad)
    junto a anclas NO coplanares: las poses de casa son la verdad + ruido
    de registro; el ajuste NO ve la verdad."""
    rng = np.random.default_rng(seed)
    rows = list(rows)
    P = np.asarray(A_local, float)[rows, :3]
    Q = np.asarray(A_true, float)[rows, :3] + rng.normal(0, sigma, (len(rows), 3))
    return P, Q


class TestAltaCasa(unittest.TestCase):
    def _autocal_habitacion(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertTrue(res["ok"], res["motivos"])
        return A, res

    def test_h1_habitacion_sencilla(self):
        A, res = self._autocal_habitacion()
        self.assertLess(res["rmse_pares"], 0.15)
        P, Q = registrar_poses(res["A_local"], A)
        res2 = hs.autocal_from_dump(
            dump_from_pairs(*pair_dists(A, seed=1, reps=20)[:2]),
            seed=1, registros_local=None)  # sin registro: puerta en plano principal
        self.assertTrue(res2["ok"], res2["motivos"])
        R, t, reflejado, rmse = hs.kabsch_frame(P, Q)
        self.assertLess(rmse, 0.15)
        A_casa = hs.apply_frame(res["A_local"], R, t)
        ok, motivos = hs.geometry_gate(A_casa, res["D"], res["M"])
        self.assertTrue(ok, motivos)  # puerta en el marco real, alturas acreditadas
        _, err = procrustes_rmse(A_casa, A)
        rmse_anchor = float(np.sqrt(np.mean(err ** 2)))
        self.assertLess(rmse_anchor, 0.20,
                        "RMSE ancla habitacion sencilla: %.3f m" % rmse_anchor)
        cfg = hs.build_house_config(A_casa, res["stats"]["ids"])
        self.assertEqual(hs.validate_house_config(cfg, num_anchors=len(A)), [])

    def test_h1b_pipeline_con_registro_integrado(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        P, Q = registrar_poses(res["A_local"], A)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1,
                                   registros_local=P, registros_casa=Q)
        self.assertTrue(res["ok"], res["motivos"])
        self.assertIsNotNone(res["A_casa"])
        self.assertIsNotNone(res["frame"])
        _, err = procrustes_rmse(res["A_casa"], A)
        self.assertLess(float(np.sqrt(np.mean(err ** 2))), 0.20)

    def test_h2_casa_con_paredes(self):
        if HOUSE12 is None:
            self.skipTest("anchor_house no disponible")
        A = np.array(HOUSE12, float)
        D, M, W = pair_dists(A, seed=1, reps=20, wall_fn=house_walls)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        if res["ok"]:
            self.assertLess(res["rmse_pares"], 0.5)
        else:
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
        A, res = self._autocal_habitacion()
        cfg = hs.build_house_config(res["A_local"], res["stats"]["ids"])
        A2 = A.copy()
        A2[2] += [1.2, 0.0, 0.0]  # la ancla 3 se mueve 1.2 m
        D2, M2, _ = pair_dists(A2, seed=2, reps=20)
        out = hs.detect_moved_anchor(cfg, dump_from_pairs(D2, M2))
        self.assertIn(3, out["movidas"],
                      "ancla movida no detectada; residuales=%s" % (out["residuales"],))
        self.assertEqual(out["sin_datos"], [])

    def test_h4b_ancla_ausente_no_es_no_movida(self):
        A, res = self._autocal_habitacion()
        cfg = hs.build_house_config(res["A_local"], res["stats"]["ids"])
        D2, M2, _ = pair_dists(A, seed=2, reps=20)
        M2[4, :] = M2[:, 4] = False  # la ancla 5 no responde en el nuevo volcado
        out = hs.detect_moved_anchor(cfg, dump_from_pairs(D2, M2))
        self.assertIn(5, out["sin_datos"])
        self.assertNotIn(5, out["movidas"])

    def test_h5_perdida_de_enlace(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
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
        self.assertEqual(hs.classify_room(rooms, np.array([3.0, 2.0])), "comedor")
        self.assertEqual(hs.classify_room(rooms, np.array([8.0, 2.0])), "cocina")
        self.assertEqual(hs.classify_room(rooms, np.array([6.0, 2.0])), hs.NO_CONFIRMADA)
        self.assertEqual(hs.classify_room(rooms, np.array([30.0, 30.0])), hs.NO_CONFIRMADA)

    def test_h6b_solape_no_confirmado(self):
        # dos envolventes que se pisan: el punto del solape es ambiguo
        rooms = [
            {"name": "a", "hull": [[0, 0], [4, 0], [4, 4], [0, 4]]},
            {"name": "b", "hull": [[2, 2], [6, 2], [6, 6], [2, 6]]},
        ]
        self.assertEqual(hs.classify_room(rooms, np.array([1.0, 1.0])), "a")
        self.assertEqual(hs.classify_room(rooms, np.array([5.0, 5.0])), "b")
        self.assertEqual(hs.classify_room(rooms, np.array([3.0, 3.0])), hs.NO_CONFIRMADA)

    def test_h7_contrato_json(self):
        A = np.array(ROOM6, float)
        ids = list(range(1, 7))
        cfg = hs.build_house_config(A, ids, src="house-setup/test")
        self.assertEqual(hs.validate_house_config(cfg, num_anchors=6), [])
        cfg2 = json.loads(json.dumps(cfg))
        self.assertEqual(hs.validate_house_config(cfg2, num_anchors=6), [])
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][0]["x"] = 99.0
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        mal = json.loads(json.dumps(cfg))
        mal["v"] = 99
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][1]["id"] = mal["anchors"][0]["id"]
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        self.assertTrue(hs.validate_house_config(cfg, num_anchors=5))
        # no finitos: NaN e infinito rechazados
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][2]["x"] = float("nan")
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))
        mal = json.loads(json.dumps(cfg))
        mal["anchors"][2]["y"] = float("inf")
        self.assertTrue(hs.validate_house_config(mal, num_anchors=6))

    def test_h7b_adaptador_post_end_to_end(self):
        # IDs fijos DESORDENADOS: el cuerpo del POST los ordena por id; el
        # indice del array es el de ID_PONG en el firmware (#224).
        A = np.array(ROOM6, float)
        cfg = {
            "v": 7, "src": "house-setup/test",
            "anchors": [
                {"id": 3, "x": float(A[2, 0]), "y": float(A[2, 1]), "z": float(A[2, 2])},
                {"id": 1, "x": float(A[0, 0]), "y": float(A[0, 1]), "z": float(A[0, 2])},
                {"id": 2, "x": float(A[1, 0]), "y": float(A[1, 1]), "z": float(A[1, 2])},
            ],
            "rooms": [], "unconfirmed": [],
        }
        body = hs.config_to_post_body(cfg, perfil=[1, 2, 3])
        self.assertEqual(body["version"], 7)
        self.assertEqual(body["source"], "house-setup/test")
        self.assertEqual(body["anchors"][0], [float(A[0, 0]), float(A[0, 1]), float(A[0, 2])])
        self.assertEqual(body["anchors"][1], [float(A[1, 0]), float(A[1, 1]), float(A[1, 2])])
        self.assertEqual(body["anchors"][2], [float(A[2, 0]), float(A[2, 1]), float(A[2, 2])])
        # el cuerpo es JSON serializable tal cual (lo que sube la app)
        body2 = json.loads(json.dumps(body))
        self.assertEqual(body2["anchors"][0], body["anchors"][0])
        # y valida contra los limites del firmware (mismo criterio que
        # anchorConfigValid: finito, |x,y|<=50, z en [-1,10])
        for x, y, z in body2["anchors"]:
            self.assertTrue(math.isfinite(x) and math.isfinite(y) and math.isfinite(z))
            self.assertLessEqual(abs(x), 50.0)
            self.assertLessEqual(abs(y), 50.0)
            self.assertGreaterEqual(z, -1.0)
            self.assertLessEqual(z, 10.0)


class TestParseoVolcado(unittest.TestCase):
    def test_h7c_adaptador_exige_perfil_exacto(self):
        # Caso de auditoria: 6 IDs unicos [1,2,3,4,6,7] contra el perfil del
        # tag [1,2,3,4,5,6] pasaban el validador y el adaptador soltaba los
        # IDs: el tag asignaba las dos ultimas ternas a anclas equivocadas.
        A = np.array(ROOM6, float)
        cfg = hs.build_house_config(A, [1, 2, 3, 4, 6, 7], src="house-setup/test")
        self.assertEqual(hs.validate_house_config(cfg, num_anchors=6), [])  # sin perfil: pasa (como antes)
        self.assertTrue(hs.validate_house_config(cfg, perfil=hs.TAG_ID_PONG))
        with self.assertRaises(ValueError):
            hs.config_to_post_body(cfg)
        # duplicado con el numero correcto de anclas: tambien ValueError
        mal = hs.build_house_config(A, [1, 2, 3, 4, 5, 5], src="house-setup/test")
        with self.assertRaises(ValueError):
            hs.config_to_post_body(mal)
        # config correcta DESORDENADA: pasa y el orden lo manda el perfil
        buena = hs.build_house_config(A, list(range(1, 7)), src="house-setup/test")
        buena["anchors"] = buena["anchors"][::-1]
        body = hs.config_to_post_body(buena)
        self.assertEqual(len(body["anchors"]), 6)
        for i, (x, y, z) in enumerate(body["anchors"]):
            self.assertAlmostEqual(x, float(A[i, 0]))
            self.assertAlmostEqual(z, float(A[i, 2]))
        self.assertEqual(hs.validate_house_config(buena, perfil=hs.TAG_ID_PONG), [])
        # coordenada entera enorme: el validador la rechaza SIN lanzar
        mal = hs.build_house_config(A, list(range(1, 7)), src="house-setup/test")
        mal["anchors"][0]["x"] = 10 ** 400
        self.assertTrue(hs.validate_house_config(mal, perfil=hs.TAG_ID_PONG))

    def test_h7d_id_sin_coercion(self):
        # Caso de auditoria: [1,2,3,4,5.9,6] pasaba el perfil estricto por
        # int(5.9) == 5 y la terna de la ancla fantasma 5.9 iba al ancla 5.
        A = np.array(ROOM6, float)
        mal = hs.build_house_config(A, list(range(1, 7)), src="house-setup/test")
        mal["anchors"][4]["id"] = 5.9
        self.assertTrue(hs.validate_house_config(mal, perfil=hs.TAG_ID_PONG))
        with self.assertRaises(ValueError):
            hs.config_to_post_body(mal)
        # ni string ni bool valen como ID
        mal2 = hs.build_house_config(A, list(range(1, 7)), src="house-setup/test")
        mal2["anchors"][0]["id"] = "1"
        with self.assertRaises(ValueError):
            hs.config_to_post_body(mal2)
        mal3 = hs.build_house_config(A, list(range(1, 7)), src="house-setup/test")
        mal3["anchors"][0]["id"] = True
        with self.assertRaises(ValueError):
            hs.config_to_post_body(mal3)

    def test_entero_de_miles_de_digitos_no_aborta(self):
        # Un entero decimal de 5000 digitos supera el limite de CPython
        # (int_max_str_digits, ~4300): json.loads lanza ValueError antes de
        # _es_finito. La fila se descarta, no aborta la lectura.
        enorme = "9" * 5000
        txt = ('{"type":"a2a_range","from":1,"to":2,"d_m":3.00,"rssi_dbm":-71.0,"round":0}\n'
               '{"type":"a2a_range","from":1,"to":2,"d_m":' + enorme + ',"round":1}\n')
        D, M, W, stats = hs.parse_a2a_jsonl(txt, min_ranges=1)
        self.assertEqual(stats["ranges_parsed"], 1)
        self.assertEqual(stats["filas_descartadas"], 1)
        self.assertAlmostEqual(D[0, 1], 3.00, places=3)

    def test_fixture_formato_firmware(self):
        D, M, W, stats = hs.parse_a2a_jsonl(FIXTURE_VUELCO)
        self.assertEqual(stats["ids"], [1, 2])
        self.assertEqual(stats["ranges_parsed"], 3)
        self.assertEqual(stats["filas_descartadas"], 0)
        self.assertAlmostEqual(D[0, 1], (3.000 + 3.020 + 2.990) / 3, places=4)

    def test_filas_corruptas_no_abortan(self):
        txt = ('{"type":"a2a_range","from":1,"to":2,"d_m":3.00,"rssi_dbm":-71.0,"round":0}\n'
               'linea rota del serial\n'
               '[1, 2, 3]\n'                                                        # array JSON
               '{"type":"a2a_range","from":1,"to":2,"d_m":3.02,"round":1}\n'        # sin rssi: ok
               '{"type":"a2a_range","from":1,"to":2,"d_m":999.0,"round":2}\n'       # implausible
               '{"type":"a2a_range","from":1,"to":2,"d_m":"tres","round":2}\n'      # tipo malo
               '{"type":"a2a_range","from":1,"to":2}\n'                             # incompleta
               '{"type":"a2a_range","from":1,"to":2,"d_m":null,"round":2}\n'        # null
               '{"type":"a2a_range","from":1,"to":1,"d_m":0.5,"round":2}\n'         # mismo id
               '{"type":"a2a_fail","from":1,"to":3,"reason":"timeout","round":0}\n')
        D, M, W, stats = hs.parse_a2a_jsonl(txt)
        self.assertAlmostEqual(D[0, 1], 3.01, places=3)
        self.assertEqual(stats["ranges_parsed"], 2)
        self.assertEqual(stats["filas_descartadas"], 7)
        self.assertEqual(stats["fails"], {(1, 3): 1})


    def test_enteros_enormes_no_abortan(self):
        # Un entero JSON valido pero fuera del rango de float (10**400)
        # hacia saltar OverflowError en math.isfinite ANTES del filtro de
        # distancia (confirmado por auditoria): la fila debe DESCARTARSE.
        enorme = "1" + "0" * 400
        txt = ('{"type":"a2a_range","from":1,"to":2,"d_m":3.00,"rssi_dbm":-71.0,"round":0}\n'
               '{"type":"a2a_range","from":1,"to":2,"d_m":' + enorme + ',"round":1}\n'
               '{"type":"a2a_range","from":1,"to":2,"d_m":3.02,"rssi_dbm":' + enorme + ',"round":1}\n'
               '{"type":"a2a_fail","from":' + enorme + ',"to":2,"reason":"x","round":0}\n')
        D, M, W, stats = hs.parse_a2a_jsonl(txt)
        self.assertEqual(stats["ranges_parsed"], 2)     # las dos buenas
        self.assertEqual(stats["filas_descartadas"], 2) # d_m enorme + id enorme
        self.assertAlmostEqual(D[0, 1], 3.01, places=3)


class TestMarcoCasa(unittest.TestCase):
    def _mapa(self):
        A = np.array(ROOM6, float)
        D, M, W = pair_dists(A, seed=1, reps=20)
        res = hs.autocal_from_dump(dump_from_pairs(D, M), seed=1)
        self.assertTrue(res["ok"], res["motivos"])
        return A, res

    def test_menos_de_4_rechazado(self):
        A, res = self._mapa()
        P, Q = registrar_poses(res["A_local"], A, rows=(0, 1, 2))
        with self.assertRaises(ValueError):
            hs.kabsch_frame(P, Q)

    def test_coplanares_rechazados(self):
        # 4 puntos todos a la misma altura: coplanares aunque no colineales
        P = np.array([[0, 0, 1.8], [1, 0, 1.8], [1, 1, 1.8], [0, 1, 1.8]], float)
        Q = P + 0.01
        with self.assertRaises(ValueError):
            hs.kabsch_frame(P, Q)

    def test_alto_residual_rechazado(self):
        A, res = self._mapa()
        P, Q = registrar_poses(res["A_local"], A)
        Q[3] += [3.0, 0.0, 0.0]  # un registro mal tomado
        with self.assertRaises(ValueError):
            hs.kabsch_frame(P, Q)

    def test_quiralidad_espejo(self):
        # mapa local en espejo respecto al marco casa: con 4 no coplanares
        # el residual SI lo distingue y el ajuste queda bien
        A, res = self._mapa()
        P, Q = registrar_poses(res["A_local"], A)
        R, t, reflejado, rmse = hs.kabsch_frame(P, Q)
        A_casa = hs.apply_frame(res["A_local"], R, t)
        _, err = procrustes_rmse(A_casa, A)
        self.assertLess(float(np.sqrt(np.mean(err ** 2))), 0.20)
        # espejo forzado: el ajuste debe detectarlo y corregirlo
        F = np.diag([1.0, 1.0, -1.0])
        A_mir = res["A_local"] @ F
        Pm, Qm = registrar_poses(A_mir, A)
        R2, t2, ref2, rmse2 = hs.kabsch_frame(Pm, Qm)
        self.assertTrue(ref2, "mapa en espejo no detectado")
        A_casa2 = hs.apply_frame(A_mir, R2, t2)
        _, err2 = procrustes_rmse(A_casa2, A)
        self.assertLess(float(np.sqrt(np.mean(err2 ** 2))), 0.20)

    def test_triada_horizontal_no_desambigua(self):
        # el contraejemplo del auditor: triada horizontal + espejo -> mismo
        # residual en la triada pero z invertida; con <4 puntos RECHAZAMOS
        # en vez de arriesgar
        P = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        with self.assertRaises(ValueError):
            hs.kabsch_frame(P, P)


if __name__ == "__main__":
    unittest.main()
