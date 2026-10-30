#!/usr/bin/env python3
"""Tests sinteticos de la fusion IMU(experimental)+UWB (PR #171).

INVARIANTE AUDITADO: el baseline UWB es independiente y NO suprimible por
el IMU. Los tests de cancelacion prueban que NINGUNA entrada IMU
(movimiento, impacto, perdida, basura, bias, enable_imu) elimina, altera
o acelera un candidato/estado del baseline: con la misma entrada UWB, el
baseline produce EXACTAMENTE la misma trayectoria de estados con y sin
IMU.

[SIMULADO PARAMETRICO]: trayectorias z y ventanas IMU son modelos propios,
NO grabaciones. No se afirma sensibilidad ni precision real. Semillas fijas.
Ejecutar:  python3 tests/imu/test_imu_fusion.py   (stdlib only)
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "modules"))
from imu.fusion_imu_uwb import (  # noqa: E402
    FusionIMUUWB, NORMAL, CANDIDATE, CONFIRMED,
    ADV_NONE, ADV_CANDIDATE, ADV_CANCELED, FALL_NOT_INFERRED)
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
        "temp_c": 30.0,
    }


def impacto(t, seq, peak=42.0, ffb=180, boot=1):
    return {
        "type": "imu_event", "v": 1, "tag_id": 1, "seq": seq,
        "boot_id": boot, "utc_s": 0, "utc_ms": 0,
        "units": {"acc": "m/s2", "gyro": "rad/s"},
        "event": "impact_candidate", "peak_m_s2": peak,
        "free_fall_ms_before": ffb,
    }


class Escenario(object):
    """Conductor deterministico: status UWB a 15 Hz y mensajes IMU a 1 Hz,
    en orden temporal. Ruido fijo por semilla."""

    def __init__(self, kind, seed=1234, enable_imu=False, room="salon"):
        self.f = FusionIMUUWB(room_resolver=lambda x, y, z: room,
                              enable_imu=enable_imu)
        self.kind = kind
        self.rng = random.Random(seed)
        self.decisiones = []
        self.seq = 0

    def run(self, t_end=30.0, imu_plan=None, imu_gap=None,
            imu_still_override=None):
        t = 0.0
        imu_plan = imu_plan or {}
        # Eventos a su instante exacto (no al tick entero de 1 Hz de
        # features): un imu_event es el camino rapido y llega cuando ocurre.
        pendientes = sorted(imu_plan.items())
        while t <= t_end:
            if abs(t - round(t)) < 1e-9:
                tr = int(round(t))
                if imu_gap is None or not (imu_gap[0] <= t < imu_gap[1]):
                    dt_ev = t - T_EVENTO
                    if imu_still_override is not None and dt_ev >= 0:
                        still, sd = imu_still_override
                    elif self.kind in ("caida", "tag_soltado") and dt_ev >= 0.6:
                        still, sd = True, 0.5
                    elif self.kind == "sentarse" and dt_ev >= 1.5:
                        still, sd = True, 0.5
                    else:
                        still, sd = (dt_ev < 0), 0.4 if dt_ev < 0 else 3.0
                    self.seq += 1
                    self.f.monitor.ingest_payload(
                        features(t, self.seq, still, sd_m=sd), t)
            while pendientes and pendientes[0][0] <= t + 1e-9:
                _, p = pendientes.pop(0)
                self.seq += 1
                p = dict(p)
                p["seq"] = self.seq
                self.f.monitor.ingest_payload(p, t)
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

    def trayectoria_baseline(self):
        """Solo la trayectoria de estados del carril baseline."""
        return [d["baseline"]["state"] for (_, d) in self.decisiones]


class TestFusionEscenarios(unittest.TestCase):
    def test_caida_sin_imu_baseline_confirma(self):
        e = Escenario("caida", enable_imu=False).run()
        d = e.estado_en(30)
        self.assertEqual(d["state"], CONFIRMED)
        self.assertEqual(d["baseline"]["state"], CONFIRMED)
        self.assertFalse(d["imu"]["enabled"])
        self.assertEqual(d["imu"]["fall"], FALL_NOT_INFERRED)
        self.assertEqual(d["imu"]["mode"], MODO_UWB_ONLY)
        self.assertEqual(d["room_id"], "salon")
        self.assertFalse(d["tag_suspect"])
        t_cand = min(tt for tt, dd in e.decisiones
                     if dd["baseline"]["state"] != NORMAL)
        self.assertGreater(t_cand, T_EVENTO)
        self.assertLessEqual(t_cand, T_EVENTO + 3.0)

    def test_tag_soltado_prioriza_no_suprime(self):
        e = Escenario("tag_soltado").run()
        d = e.estado_en(30)
        self.assertEqual(d["baseline"]["state"], CONFIRMED)
        self.assertTrue(d["tag_suspect"])  # z_post < 0.10 m => baja prioridad

    def test_sentarse_no_dispara(self):
        e = Escenario("sentarse").run()
        self.assertEqual(e.estado_en(30)["baseline"]["state"], NORMAL)
        self.assertEqual(e.f.baseline.stats["candidates"], 0)

    # ---- INVARIANTE: el IMU no suprime ni altera el baseline -------------

    def test_invariante_baseline_identico_con_y_sin_imu(self):
        """Misma semilla, misma entrada UWB: la trayectoria de estados del
        baseline debe ser IDENTICA con IMU activado (con impacto y con
        movimiento que cancela el advisory) y sin IMU."""
        plan = {T_EVENTO + 0.5: impacto(T_EVENTO + 0.5, 0)}
        sin = Escenario("caida", seed=99, enable_imu=False).run()
        con = Escenario("caida", seed=99, enable_imu=True).run(imu_plan=plan)
        con_mov = Escenario("caida", seed=99, enable_imu=True).run(
            imu_plan=plan, imu_still_override=(False, 4.0))
        self.assertEqual(sin.trayectoria_baseline(),
                         con.trayectoria_baseline())
        self.assertEqual(sin.trayectoria_baseline(),
                         con_mov.trayectoria_baseline())
        # Y ambos llegan a confirmed_down: la cancelacion del advisory no
        # se lleva al baseline por delante.
        self.assertEqual(con.estado_en(30)["baseline"]["state"], CONFIRMED)
        self.assertEqual(con_mov.estado_en(30)["baseline"]["state"], CONFIRMED)

    def test_cancelacion_advisory_no_toca_candidato_baseline(self):
        """Candidato baseline ABIERTO y luego movimiento IMU: el advisory se
        cancela, el candidato del baseline sigue abierto y confirma por sus
        puertas UWB."""
        e = Escenario("caida", seed=7, enable_imu=True).run(
            imu_plan={T_EVENTO + 0.5: impacto(T_EVENTO + 0.5, 0)},
            imu_still_override=(False, 4.0))
        # Hubo candidato baseline en algun momento:
        self.assertTrue(any(d["baseline"]["state"] == CANDIDATE
                            for (_, d) in e.decisiones))
        # El advisory se cancelo por el movimiento:
        self.assertEqual(e.estado_en(30)["imu"]["advisory"], ADV_CANCELED)
        # Pero el baseline confirma igualmente (sus puertas UWB mandan):
        d = e.estado_en(30)
        self.assertEqual(d["baseline"]["state"], CONFIRMED)
        self.assertEqual(d["state"], CONFIRMED)
        # Y el advisory NUNCA infirio una caida:
        self.assertTrue(all(dd["imu"]["fall"] == FALL_NOT_INFERRED
                            for (_, dd) in e.decisiones))

    def test_movimiento_imu_solo_no_abre_ni_cierra_baseline(self):
        """Sin caida UWB: ruido IMU (impacto + movimiento) no crea ni destruye
        nada en el baseline."""
        e = Escenario("sentarse", seed=5, enable_imu=True).run(
            imu_plan={T_EVENTO: impacto(T_EVENTO, 0)},
            imu_still_override=(False, 4.0))
        self.assertEqual(e.estado_en(30)["baseline"]["state"], NORMAL)
        self.assertEqual(e.f.baseline.stats["candidates"], 0)

    # ---- Carril advisory -------------------------------------------------

    def test_advisory_acompana_sin_reemplazar_al_baseline(self):
        # Con IMU habilitado, el advisory aparece (impacto) Y el baseline
        # abre su propio candidato de forma independiente. NO se afirma
        # orden ni latencia: en este mundo sintetico la z es cruda (sin el
        # lag del Kalman del firmware [medido emu ~0.71 s]), asi que que el
        # advisory llegue "antes" no es demostrable sin hardware.
        e = Escenario("caida", seed=7, enable_imu=True).run(
            imu_plan={T_EVENTO + 0.5: impacto(T_EVENTO + 0.5, 0)})
        t_adv = min(tt for tt, d in e.decisiones
                    if d["imu"]["advisory"] == ADV_CANDIDATE)
        t_base = min(tt for tt, d in e.decisiones
                     if d["baseline"]["state"] != NORMAL)
        self.assertGreaterEqual(t_adv, T_EVENTO)
        self.assertLessEqual(t_adv, t_base + 1.0)  # misma ventana de evento
        self.assertEqual(e.estado_en(30)["baseline"]["state"], CONFIRMED)

    def test_desactivado_por_defecto_ignora_mensajes(self):
        """enable_imu por defecto (False): llegan impactos y features, y la
        decision es IDENTICA a no tener IMU: advisory none, NOT_INFERRED."""
        e = Escenario("caida", seed=42).run(  # enable_imu no se pasa
            imu_plan={T_EVENTO + 0.5: impacto(T_EVENTO + 0.5, 0)})
        d = e.estado_en(30)
        self.assertFalse(d["imu"]["enabled"])
        self.assertEqual(d["imu"]["advisory"], ADV_NONE)
        self.assertEqual(d["imu"]["fall"], FALL_NOT_INFERRED)
        self.assertEqual(d["baseline"]["state"], CONFIRMED)
        ref = Escenario("caida", seed=42, enable_imu=False).run()
        self.assertEqual(e.trayectoria_baseline(), ref.trayectoria_baseline())

    def test_imu_perdido_no_afecta_al_baseline(self):
        e = Escenario("caida", seed=11, enable_imu=True).run(
            imu_plan={T_EVENTO + 0.5: impacto(T_EVENTO + 0.5, 0)},
            imu_gap=(T_EVENTO + 2.0, 100.0))
        d = e.estado_en(30)
        self.assertEqual(d["imu"]["mode"], MODO_IMU_PERDIDO)
        self.assertEqual(d["baseline"]["state"], CONFIRMED)
        ref = Escenario("caida", seed=11, enable_imu=False).run()
        self.assertEqual(e.trayectoria_baseline(), ref.trayectoria_baseline())

    def test_deriva_bias_no_mata_impacto_ni_toca_baseline(self):
        f = FusionIMUUWB(enable_imu=True)
        t = 0.0
        for i in range(12):
            f.monitor.ingest_payload(features(
                t, i + 1, still=True, mean_m=G_NOMINAL + 0.5 * i), t)
            t += 1.0
        self.assertEqual(f.monitor.mode(t), MODO_IMU_BIAS)
        f.monitor.ingest_payload(impacto(t, 100, peak=40.0, ffb=0), t)
        d = f.tick(t)
        self.assertEqual(d["imu"]["advisory"], ADV_CANDIDATE)
        self.assertTrue(d["imu"]["bias_suspect"])
        self.assertEqual(d["imu"]["fall"], FALL_NOT_INFERRED)
        self.assertEqual(d["baseline"]["state"], NORMAL)  # intocable

    def test_basura_nunca_cambia_estado(self):
        f = FusionIMUUWB(enable_imu=True)
        t = 25.0
        for i, basura in enumerate(["{roto", '{"type":"x"}', "[1,2]",
                                     '{"type":"imu_event"}', "null"]):
            ok, why = f.monitor.ingest_payload(basura, t + i)
            self.assertFalse(ok)
        d = f.tick(t + 5)
        self.assertEqual(d["baseline"]["state"], NORMAL)
        self.assertEqual(d["imu"]["advisory"], ADV_NONE)
        self.assertEqual(d["imu"]["invalid_payloads"], 5)

    def test_decision_serializable_json(self):
        import json
        e = Escenario("caida", enable_imu=True).run(imu_plan={
            int(T_EVENTO) + 1: impacto(T_EVENTO + 0.5, 0)})
        json.dumps(e.estado_en(30))  # no debe lanzar


if __name__ == "__main__":
    unittest.main(verbosity=2)
