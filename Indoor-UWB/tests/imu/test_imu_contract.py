#!/usr/bin/env python3
"""Tests sinteticos del validador y monitor del contrato IMU (v1).

Todo [SIMULADO]/[CONTRATO]: no hay hardware IMU; se prueba que el contrato
acepta lo bien formado, rechaza lo roto SIN inventar datos, degrada limpio
cuando el IMU falta y detecta deriva de bias en ventanas quietas.
Ejecutar:  python3 tests/imu/test_imu_contract.py   (stdlib only)
"""
import json
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "modules"))
from imu.imu_contract import (  # noqa: E402
    CONTRACT_VERSION, ImuMonitor, validate_imu_payload,
    MODO_DESCONOCIDO, MODO_UWB_ONLY, MODO_IMU_OK, MODO_IMU_PERDIDO,
    MODO_IMU_BIAS, G_NOMINAL, BIAS_MIN_VENTANAS)


def features_payload(**kw):
    """Payload imu_features bien formado; kw sobreescribe campos."""
    d = {
        "type": "imu_features", "v": CONTRACT_VERSION, "tag_id": 1,
        "seq": 1, "boot_id": 42, "utc_s": 0, "utc_ms": 0,
        "fs_hz": 100, "window_ms": 1000, "samples": 100, "dropped": 0,
        "units": {"acc": "m/s2", "gyro": "rad/s"},
        "acc": {"mean_m": 9.81, "sd_m": 0.4, "max_m": 10.1, "min_m": 9.5},
        "gyro": {"mean_m": None, "sd_m": 0.05, "max_m": 0.2, "min_m": None},
        "still": True, "free_fall_ms": 0, "impact_m_s2": None,
        "temp_c": 31.2,
    }
    d.update(kw)
    return d


def event_payload(**kw):
    d = {
        "type": "imu_event", "v": CONTRACT_VERSION, "tag_id": 1,
        "seq": 2, "boot_id": 42, "utc_s": 0, "utc_ms": 0,
        "units": {"acc": "m/s2", "gyro": "rad/s"},
        "event": "impact_candidate", "peak_m_s2": 42.0,
        "free_fall_ms_before": 180,
    }
    d.update(kw)
    return d


class TestValidador(unittest.TestCase):
    def ok(self, payload):
        msg, why = validate_imu_payload(payload)
        self.assertIsNotNone(msg, why)
        return msg

    def bad(self, payload, motivo_esperado=None):
        msg, why = validate_imu_payload(payload)
        self.assertIsNone(msg, "debio rechazar: %r" % (payload,))
        self.assertIsNotNone(why)
        if motivo_esperado:
            self.assertEqual(why, motivo_esperado)

    def test_features_bien_formado(self):
        m = self.ok(features_payload())
        self.assertEqual(m.mtype, "imu_features")
        self.assertEqual(m.tag_id, 1)
        self.assertFalse(m.clock_synced)  # utc_s=0 => no sincronizado, valido

    def test_features_desde_str_json(self):
        self.ok(json.dumps(features_payload()))

    def test_evento_bien_formado(self):
        m = self.ok(event_payload())
        self.assertEqual(m.event, "impact_candidate")
        self.assertEqual(m.peak_m_s2, 42.0)

    def test_campos_desconocidos_se_ignoran(self):
        p = features_payload(futuro_campo_v2={"x": 1})
        self.ok(p)

    def test_version_desconocida_se_rechaza(self):
        self.bad(features_payload(v=99))
        self.bad(event_payload(v=0))

    def test_units_incorrectas_se_rechazan(self):
        # cm/s2 escritos como m/s2 darian magnitudes x100: igual que el
        # chequeo units=='m' del collector UWB.
        self.bad(features_payload(units={"acc": "cm/s2", "gyro": "rad/s"}),
                 "units_incorrectas")
        self.bad(features_payload(units=None), "units_ausentes")

    def test_no_finitos_se_rechazan(self):
        # Python json acepta NaN/Infinity por defecto: el contrato no.
        p = json.loads('{"type":"imu_features","v":1,"tag_id":1,"seq":1,'
                       '"boot_id":1,"utc_s":0,"utc_ms":0,"fs_hz":100,'
                       '"window_ms":1000,"samples":100,"dropped":0,'
                       '"units":{"acc":"m/s2","gyro":"rad/s"},'
                       '"acc":{"mean_m":NaN,"sd_m":0.4,"max_m":1,"min_m":1},'
                       '"still":true,"free_fall_ms":0,"impact_m_s2":null}')
        self.bad(p, "acc_invalido")
        self.bad(features_payload(
            acc={"mean_m": 9.81, "sd_m": float("inf"),
                 "max_m": 10.0, "min_m": 9.0}), "acc_invalido")

    def test_bool_no_es_numero(self):
        self.bad(features_payload(samples=True), "samples_invalido")
        self.bad(features_payload(seq=True), "cabecera_invalida")

    def test_null_donde_no_se_admite(self):
        self.bad(features_payload(still=None), "still_invalido")
        self.bad(features_payload(seq=None), "cabecera_invalida")

    def test_impact_null_legitimo(self):
        self.ok(features_payload(impact_m_s2=None))
        self.ok(features_payload(impact_m_s2=34.5))

    def test_free_fall_mayor_que_ventana(self):
        self.bad(features_payload(free_fall_ms=1500, window_ms=1000),
                 "free_fall_ms_invalido")

    def test_giroscopo_opcional(self):
        p = features_payload()
        del p["gyro"]
        m = self.ok(p)
        self.assertIsNone(m.gyro)

    def test_json_roto_y_tipos(self):
        self.bad("{no es json", "json_roto")
        self.bad(12345, "no_objeto")
        self.bad([1, 2, 3], "no_objeto")
        self.bad('{"type":"otra_cosa"}', "type_desconocido")
        self.bad('{"type":"imu_features"}', "units_ausentes")

    def test_utc_sincronizado(self):
        m = self.ok(features_payload(utc_s=1730000000, utc_ms=500))
        self.assertTrue(m.clock_synced)


class TestMonitor(unittest.TestCase):
    def test_ausencia_total_es_uwb_only(self):
        mon = ImuMonitor()
        mon.note_capability(False)
        self.assertEqual(mon.mode(100.0), MODO_UWB_ONLY)
        # Sin capability declarada y sin mensajes: desconocido, no error.
        mon2 = ImuMonitor()
        self.assertEqual(mon2.mode(100.0), MODO_DESCONOCIDO)

    def test_features_frescas_dan_imu_ok(self):
        mon = ImuMonitor()
        ok, _ = mon.ingest_payload(features_payload(), 10.0)
        self.assertTrue(ok)
        self.assertEqual(mon.mode(10.5), MODO_IMU_OK)

    def test_perdida_por_timeout(self):
        mon = ImuMonitor()
        mon.ingest_payload(features_payload(), 10.0)
        # timeout = 2.5 x 1 s = 2.5 s
        self.assertEqual(mon.mode(12.4), MODO_IMU_OK)
        self.assertEqual(mon.mode(12.6), MODO_IMU_PERDIDO)

    def test_reboot_no_es_perdida(self):
        mon = ImuMonitor()
        mon.ingest_payload(features_payload(seq=100, boot_id=1), 10.0)
        mon.ingest_payload(features_payload(seq=1, boot_id=2), 11.0)
        self.assertEqual(mon.reboots, 1)
        self.assertEqual(mon.lost_msgs, 0)  # seq reset tras reboot: 0 perdidos
        mon.ingest_payload(features_payload(seq=5, boot_id=2), 12.0)
        self.assertEqual(mon.lost_msgs, 3)  # hueco real (seq 2,3,4) en el boot 2

    def test_invalidos_nunca_cambian_estado(self):
        mon = ImuMonitor()
        mon.ingest_payload(features_payload(), 10.0)
        for i in range(5):
            ok, why = mon.ingest_payload("{roto", 11.0 + i)
            self.assertFalse(ok)
        self.assertEqual(mon.invalid_payloads, 5)
        self.assertEqual(mon.mode(11.0), MODO_IMU_OK)
        self.assertEqual(mon.last_seq, 1)

    def test_deriva_bias_marca_y_recupera(self):
        mon = ImuMonitor()
        t = 0.0
        # Bias creciente: |a| medio en reposo sube 0.5 m/s2 por ventana.
        for i in range(BIAS_MIN_VENTANAS + 6):
            p = features_payload(
                seq=i + 1,
                acc={"mean_m": G_NOMINAL + 0.5 * i, "sd_m": 0.3,
                     "max_m": 10.0, "min_m": 9.0})
            mon.ingest_payload(p, t)
            t += 1.0
        self.assertTrue(mon.bias_suspect)
        self.assertEqual(mon.mode(t), MODO_IMU_BIAS)
        # Recuperacion: bias vuelve a 0 de golpe (re-calibracion).
        for i in range(BIAS_MIN_VENTANAS + 10):
            p = features_payload(seq=100 + i,
                                 acc={"mean_m": G_NOMINAL, "sd_m": 0.3,
                                      "max_m": 10.0, "min_m": 9.0})
            mon.ingest_payload(p, t)
            t += 1.0
        self.assertFalse(mon.bias_suspect)
        self.assertEqual(mon.mode(t), MODO_IMU_OK)

    def test_movimiento_no_alimenta_bias(self):
        mon = ImuMonitor()
        # Ventanas con impacto/movimiento no deben tocar la EMA de reposo.
        for i in range(BIAS_MIN_VENTANAS + 3):
            p = features_payload(seq=i + 1, still=False,
                                 impact_m_s2=50.0,
                                 acc={"mean_m": 25.0, "sd_m": 5.0,
                                      "max_m": 55.0, "min_m": 5.0})
            mon.ingest_payload(p, float(i))
        self.assertFalse(mon.bias_suspect)

    def test_eventos_recientes_acotados_por_edad(self):
        mon = ImuMonitor()
        mon.ingest_payload(event_payload(seq=2), 10.0)
        self.assertEqual(len(mon.recent_events(11.0)), 1)
        self.assertEqual(len(mon.recent_events(20.0)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
