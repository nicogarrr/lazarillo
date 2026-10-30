#!/usr/bin/env python3
"""Tests sinteticos de la fusion IMU(opcional)+UWB+inmovilidad/estancia.

[SIMULADO PARAMETRICO]: las trayectorias z y las ventanas IMU son modelos
propios, NO grabaciones. No se afirma sensibilidad ni precision real: se
prueba la MAQUINA DE ESTADOS del contrato (candidato/confirmacion/cancela/
degrada) y que el camino sin IMU reproduce el baseline UWB-only del repo
(mismos umbrales que tests/host/emu/fall_detect.py). Semillas fijas.
Ejecutar:  python3 tests/imu/test_imu_fusion.py   (stdlib only)
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "modules"))
from imu.fusion_imu_uwb import (  # noqa: E402
    FusionIMUUWB, NORMAL, CANDIDATE, CONFIRMED, CANCELED)
from imu.imu_contract import (  # noqa: E402
    MODO_UWB_ONLY, MODO_IMU_OK, MODO_IMU_PERDIDO, MODO_IMU_BIAS, G_NOMINAL)

FS_UWB = 15.0
Z0 = 1.20
T_EVENTO = 20.0   # despues del warmup de 15 s del baseline


def z_trayectoria(kind, t):
    """z verdadera del tag (pecho). Mismas formas que sensor_fusion_value.py."""
    dt = t - T_EVENTO
    if dt < 0:
        return Z0
    if kind == "caida":
        dur = 0.55
        if dt < dur:
            return Z0 - 0.5 * 9.81 * dt * dt * 0.90
        return 0.20
    if kind == "tag_soltado":
        dur = 0.50
        if dt < dur:
            return Z0 - 0.5 * 9.81 * dt * dt
        return 0.05
    if kind == "sentarse":
        return Z0 - 0.60 * (1.0 - pow(2.718281828, -dt / 0.35))
    return Z0


def features(t, seq, still, mean_m=G_NOMINAL, sd_m=0.4, impact=None,
             ff_ms=0, boot=1):
    return {
        "type": "imu_features", "v": 1, "tag_id": 1, "seq": seq,
        "boot_id": boot, "utc_s": 0, "utc_ms": 0,
        "fs_hz": 100, "window_ms": 1000, "samples": 100, "dropped": 0,
        "units": {"acc": "m/s2", "gyro": "rad/s"},
        "acc": {"mean_m": mean_m, "sd_m": sd_m,
                "max_m": mean_m + 3 * sd_m, "min_m": mean_m - 3 * sd_m},
        "still": still, "free_fall_ms": ff_ms, "impact_m_s2": impact,
        "temp_c": 30.0, "_t": t,
    }


def impacto(t, seq, peak=42.0, ffb=180, boot=1):
    return {
        "type": "imu_event", "v": 1, "tag_id": 1, "seq": seq,
        "boot_id": boot, "utc_s": 0, "utc_ms": 0,
        "units": {"acc": "m/s2", "gyro": "rad/s"},
        "event": "impact_candidate", "peak_m_s2": peak,
        "free_fall_ms_before": ffb, "_t": t,
    }


class Escenario(object):
    """Conductor deterministico: alimenta status UWB a 15 Hz y mensajes IMU
    a 1 Hz a la fusion, en orden temporal. Ruido fijo por semilla."""

    def __init__(self, kind, seed=1234, con_imu=True, room="salon"):
        self.f = FusionIMUUWB(room_resolver=lambda x, y, z: room)
        if not con_imu:
            self.f.monitor.note_capability(False)
        self.kind = kind
        self.rng = random.Random(seed)
        self.decisiones = []
        self.seq = 0

    def run(self, t_end=30.0, imu_plan=None, imu_gap=None):
        """imu_plan: dict t_redondeada -> payload IMU extra (p.ej. impacto).
        imu_gap: (t_ini, t_fin) en los que NO se envian features."""
        t = 0.0
        imu_plan = imu_plan or {}
        while t <= t_end:
            # features IMU a 1 Hz
            if abs(t - round(t)) < 1e-9:
                tr = int(round(t))
                if imu_gap is None or not (imu_gap[0] <= t < imu_gap[1]):
                    dt_ev = t - T_EVENTO
                    if self.kind in ("caida", "tag_soltado") and dt_ev >= 0.6:
                        still, sd = True, 0.5
                    elif self.kind == "sentarse" and dt_ev >= 1.5:
                        still, sd = True, 0.5
                    else:
                        still, sd = (dt_ev < 0), 0.4 if dt_ev < 0 else 3.0
                    self.seq += 1
                    self.f.monitor.ingest_payload(
                        features(t, self.seq, still, sd_m=sd), t)
                if tr in imu_plan:
                    self.seq += 1
                    p = dict(imu_plan[tr])
                    p["seq"] = self.seq
                    self.f.monitor.ingest_payload(p, t)
            # status UWB a 15 Hz
            z = z_trayectoria(self.kind, t) + self.rng.gauss(0, 0.02)
            x = 2.0 + self.rng.gauss(0, 0.03 if self._quieto(t) else 0.15)
            y = 3.0 + self.rng.gauss(0, 0.03 if self._quieto(t) else 0.15)
            d = self.f.update_uwb({
                "position": {"x": x, "y": y, "z": z},
                "fix_valid": True, "fix_age_ms": 10, "seq": int(t * FS_UWB),
                "boot_id": 1,
            }, t)
            self.decisiones.append((t, d))
            t += 1.0 / FS_UWB
        return self

    def _quieto(self, t):
        return (t - T_EVENTO) >= 1.0 or (t - T_EVENTO) < 0

    def estado_en(self, t):
        ant = [d for (tt, d) in self.decisiones if tt <= t]
        return ant[-1] if ant else None


class TestFusionEscenarios(unittest.TestCase):
    def test_caida_con_imu_confirma_rapido(self):
        e = Escenario("caida").run(imu_plan={
            int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)})
        d = e.estado_en(30)
        self.assertEqual(d["state"], CONFIRMED)
        self.assertEqual(d["mode"], MODO_IMU_OK)
        self.assertIn("imu_impact", d["sources"])
        self.assertEqual(d["room_id"], "salon")
        self.assertFalse(d["tag_suspect"])
        # El candidato IMU se abre antes de la confirmacion por quietud.
        t_cand = min(tt for tt, dd in e.decisiones if dd["state"] != NORMAL)
        self.assertLessEqual(t_cand, T_EVENTO + 2.0)

    def test_caida_sin_imu_igual_que_baseline_uwb(self):
        # Sin IMU: modo uwb_only, y el candidato lo abre la regla UWB (vz).
        e = Escenario("caida", con_imu=False).run()
        d = e.estado_en(30)
        self.assertEqual(d["mode"], MODO_UWB_ONLY)
        self.assertEqual(d["state"], CONFIRMED)
        self.assertEqual(d["sources"], ["uwb_vz"])
        # Baseline: el candidato se abre despues del inicio del evento y
        # antes de que cierre la ventana posterior. En el firmware real el
        # Kalman anade lag [medido emu ~0.71 s]; aqui z es cruda, asi que
        # la cota inferior es solo "tras el inicio". No es una medida de
        # latencia real, es la maquina de estados.
        t_cand = min(tt for tt, dd in e.decisiones if dd["state"] != NORMAL)
        self.assertGreater(t_cand, T_EVENTO)
        self.assertLessEqual(t_cand, T_EVENTO + 3.0)

    def test_imu_acorta_el_camino(self):
        # Con IMU el candidato llega antes o igual que sin el (misma caida,
        # misma semilla). NO afirma cuanto: eso necesita hardware [SIM].
        con = Escenario("caida", seed=7).run(
            imu_plan={int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)})
        sin = Escenario("caida", seed=7, con_imu=False).run()
        t_con = min(tt for tt, d in con.decisiones if d["state"] != NORMAL)
        t_sin = min(tt for tt, d in sin.decisiones if d["state"] != NORMAL)
        self.assertLessEqual(t_con, t_sin)

    def test_tag_soltado_prioriza_no_suprime(self):
        e = Escenario("tag_soltado").run(imu_plan={
            int(T_EVENTO) + 1: impacto(T_EVENTO + 0.4, 0, peak=95.0)})
        d = e.estado_en(30)
        self.assertEqual(d["state"], CONFIRMED)
        self.assertTrue(d["tag_suspect"])  # z_post < 0.10 m => baja prioridad

    def test_sentarse_no_dispara(self):
        # sentarse rapido: vz max ~-0.52 en el baseline [medido emu] -> no
        # abre candidato UWB; sin evento IMU no hay candidato alguno.
        e = Escenario("sentarse").run()
        self.assertEqual(e.estado_en(30)["state"], NORMAL)
        self.assertEqual(e.f.stats["candidates_uwb"], 0)
        self.assertEqual(e.f.stats["candidates_imu"], 0)

    def test_movimiento_tras_impacto_cancela(self):
        # Deporte: impacto y luego movimiento continuado (still=False).
        e = Escenario("caida").run(imu_plan={
            int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)})
        # Rehacer con still=False forzado tras el evento:
        f = FusionIMUUWB()
        t = 0.0
        f.monitor.ingest_payload(impacto(T_EVENTO + 0.5, 1), T_EVENTO + 0.5)
        d = f.tick(T_EVENTO + 0.5)
        self.assertEqual(d["state"], CANDIDATE)
        for i in range(1, 6):
            f.monitor.ingest_payload(
                features(T_EVENTO + 0.5 + i, 1 + i, still=False, sd_m=4.0),
                T_EVENTO + 0.5 + i)
            d = f.tick(T_EVENTO + 0.5 + i)
        self.assertEqual(d["state"], NORMAL)  # cancelado: se levanto/deporte
        self.assertEqual(f.stats["canceled"], 1)

    def test_imu_perdido_a_mitad_degrada_a_uwb(self):
        # Features hasta justo despues del impacto; luego silencio IMU.
        # El candidato IMU abierto debe poder confirmar por puertas UWB.
        e = Escenario("caida").run(
            imu_plan={int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)},
            imu_gap=(T_EVENTO + 2.0, 100.0))
        d = e.estado_en(30)
        self.assertEqual(d["mode"], MODO_IMU_PERDIDO)
        self.assertEqual(d["state"], CONFIRMED)

    def test_deriva_bias_no_mata_impacto(self):
        f = FusionIMUUWB()
        t = 0.0
        # 12 ventanas quietas con deriva de bias -> bias_suspect
        for i in range(12):
            f.monitor.ingest_payload(features(
                t, i + 1, still=True, mean_m=G_NOMINAL + 0.5 * i), t)
            t += 1.0
        self.assertEqual(f.monitor.mode(t), MODO_IMU_BIAS)
        # Impacto sin caida libre previa (el bias impide medirla): entra
        # igualmente por el pico.
        f.monitor.ingest_payload(impacto(t, 100, peak=40.0, ffb=0), t)
        d = f.tick(t)
        self.assertEqual(d["state"], CANDIDATE)
        self.assertTrue(d["bias_suspect"])
        # La quietud (varianza) sigue confirmando aun con bias.
        for i in range(3):
            t += 1.0
            f.monitor.ingest_payload(features(
                t, 101 + i, still=True, mean_m=G_NOMINAL + 5.5), t)
            d = f.tick(t)
        self.assertEqual(d["state"], CONFIRMED)

    def test_basura_nunca_abre_candidato(self):
        f = FusionIMUUWB()
        t = 25.0
        for i, basura in enumerate(["{roto", '{"type":"x"}', "[1,2]",
                                     '{"type":"imu_event"}', "null"]):
            ok, why = f.monitor.ingest_payload(basura, t + i)
            self.assertFalse(ok)
        d = f.tick(t + 5)
        self.assertEqual(d["state"], NORMAL)
        self.assertEqual(f.monitor.invalid_payloads, 5)

    def test_decision_serializable_json(self):
        import json
        e = Escenario("caida").run(imu_plan={
            int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)})
        json.dumps(e.estado_en(30))  # no debe lanzar


if __name__ == "__main__":
    unittest.main(verbosity=2)
