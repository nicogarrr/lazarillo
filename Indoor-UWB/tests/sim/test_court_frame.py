#!/usr/bin/env python3
"""Regresiones del marco de pista, sesiones, recorridos y mapa de calor.

Todo modelo cerrado [SIMULADO]: las "medidas UWB" de los tests se fabrican
aplicando una transformacion conocida al modelo; no hay datos reales.
"""
import math
import os
import tempfile
import unittest

import numpy as np

from court_frame import CourtModel, fit_frame
from court_sessions import Session, heatmap
import court_trajectories as ct


def make_measured(model, names, scale=1.0, theta=0.0, t=(0.0, 0.0), noise=0.0,
                  seed=0):
    """Fabrica puntos 'medidos UWB' = T^{-1}(punto pista) + ruido [SIMULADO]."""
    rng = np.random.default_rng(seed)
    c, s = math.cos(-theta), math.sin(-theta)  # inversa: rota -theta
    out = {}
    for n in names:
        qx, qy = model.point(n)
        dx, dy = (qx - t[0]) / scale, (qy - t[1]) / scale
        p = (c * dx - s * dy, s * dx + c * dy)
        if noise:
            p = (p[0] + rng.normal(0, noise), p[1] + rng.normal(0, noise))
        out[n] = p
    return out


def rot(theta, p):
    c, s = math.cos(theta), math.sin(theta)
    return (c * p[0] - s * p[1], s * p[0] + c * p[1])


class FrameExactTests(unittest.TestCase):
    def setUp(self):
        self.model = CourtModel()
        self.corners = ["corner_sw", "corner_se", "corner_ne", "corner_nw"]

    def test_exact_recovery_rotation_translation(self):
        theta, t = 0.7, (13.2, -4.5)
        meas = make_measured(self.model, self.corners, theta=theta, t=t)
        fr = fit_frame(self.model, points=meas)
        self.assertAlmostEqual(fr.scale, 1.0, places=9)
        self.assertLess(fr.rms_residual(), 1e-9)
        q = fr.transform([meas["corner_sw"]])[0]
        self.assertAlmostEqual(q[0], 0.0, places=9)
        self.assertAlmostEqual(q[1], 0.0, places=9)

    def test_exact_recovery_with_scale(self):
        theta, t, k = -1.3, (3.0, 7.0), 1.004  # 4 mm/m de deriva [sim]
        meas = make_measured(self.model, self.corners, scale=k, theta=theta, t=t)
        fr = fit_frame(self.model, points=meas)
        self.assertAlmostEqual(fr.scale, k, places=9)
        self.assertLess(fr.rms_residual(), 1e-8)

    def test_roundtrip_inverse(self):
        meas = make_measured(self.model, self.corners, theta=2.2, t=(1, 2))
        fr = fit_frame(self.model, points=meas)
        p = (7.7, -3.1)
        back = fr.inverse(fr.transform([p]))[0]
        self.assertAlmostEqual(back[0], p[0], places=9)
        self.assertAlmostEqual(back[1], p[1], places=9)

    def test_noisy_corners_bounded_residual(self):
        meas = make_measured(self.model, self.corners, theta=0.3, t=(5, 5),
                             noise=0.03, seed=7)
        fr = fit_frame(self.model, points=meas)
        self.assertLess(fr.rms_residual(), 0.10)
        self.assertAlmostEqual(fr.scale, 1.0, delta=0.01)

    def test_center_and_penalty_as_extra_control(self):
        names = self.corners + ["center", "penalty_w", "penalty_e"]
        meas = make_measured(self.model, names, theta=-0.5, t=(2, -8),
                             noise=0.02, seed=3)
        fr = fit_frame(self.model, points=meas)
        self.assertEqual(len(fr.residuals), 7)
        self.assertLess(fr.rms_residual(), 0.10)

    def test_collinear_rejected_with_free_scale(self):
        model = self.model
        meas = {"a": (0.0, 0.0), "b": (10.0, 0.0), "c": (20.0, 0.0)}
        # puntos colineales con nombres del modelo via lineas? aqui directos
        with self.assertRaises(ValueError):
            fit_frame(model, points={"corner_sw": (0.0, 0.0),
                                     "penalty_w": (10.0, 0.0),
                                     "halfway_dummy": (20.0, 0.0)})

    def test_too_few_points_rejected(self):
        with self.assertRaises(ValueError):
            fit_frame(self.model,
                      points={"corner_sw": (0, 0), "corner_se": (40, 0)})

    def test_assume_scale_two_points(self):
        theta, t = 1.1, (4.0, 4.0)
        meas = make_measured(self.model, ["corner_sw", "corner_ne"],
                             theta=theta, t=t)
        fr = fit_frame(self.model, points=meas, assume_scale=True)
        self.assertAlmostEqual(fr.scale, 1.0, places=12)
        self.assertLess(fr.rms_residual(), 1e-9)

    def test_unknown_point_name_rejected(self):
        with self.assertRaises(ValueError):
            fit_frame(self.model, points={"narnia": (0, 0)})


class FrameLineTests(unittest.TestCase):
    def setUp(self):
        self.model = CourtModel()
        # marco UWB girado +30 deg y trasladado; fabrica puntos sobre lineas
        self.theta, self.t = 0.5, (10.0, -6.0)

    def to_uwb(self, q):
        dx, dy = (q[0] - self.t[0]), (q[1] - self.t[1])
        return rot(-self.theta, (dx, dy))

    def measured_line(self, name, fracs=(0.2, 0.8)):
        (p, d) = self.model.line(name)
        L = self.model.length if d[0] == 1.0 else self.model.width
        p1 = (p[0] + d[0] * L * fracs[0], p[1] + d[1] * L * fracs[0])
        p2 = (p[0] + d[0] * L * fracs[1], p[1] + d[1] * L * fracs[1])
        return (self.to_uwb(p1), self.to_uwb(p2))

    def test_intersections_add_control_corners(self):
        lines = {n: self.measured_line(n)
                 for n in ("touch_south", "touch_north", "goal_west",
                           "goal_east")}
        fr = fit_frame(self.model, lines=lines)
        # 4 bandas/fondos -> 4 esquinas de control por interseccion
        self.assertEqual(len(fr.control), 4)
        self.assertLess(fr.rms_residual(), 1e-9)
        q = fr.transform([fr.control["goal_west_x_touch_south"][0]])[0]
        self.assertAlmostEqual(q[0], 0.0, places=9)
        self.assertAlmostEqual(q[1], 0.0, places=9)

    def test_parallel_angles_zero(self):
        lines = {n: self.measured_line(n)
                 for n in ("touch_south", "touch_north", "goal_west")}
        # 2 esquinas por interseccion: con escala libre pediria 3; el marco
        # fabricado es isometrico, asi que assume_scale=True es lo correcto
        fr = fit_frame(self.model, lines=lines, assume_scale=True)
        self.assertAlmostEqual(
            fr.line_angle_residuals["touch_north/touch_south"], 0.0, places=9)
        self.assertAlmostEqual(
            fr.line_angle_residuals["goal_west/touch_south"], 0.0, places=9)

    def test_mixed_points_and_lines(self):
        lines = {n: self.measured_line(n)
                 for n in ("touch_south", "goal_west", "halfway")}
        pts = make_measured(self.model, ["corner_ne"], theta=self.theta,
                            t=self.t)
        fr = fit_frame(self.model, points=pts, lines=lines)
        self.assertLess(fr.rms_residual(), 1e-9)
        self.assertIn("goal_west_x_touch_south", fr.control)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.model = CourtModel()

    def test_json_roundtrip(self):
        s = ct.sprint_wing(self.model, laps=1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            s.save_json(p)
            s2 = Session.load_json(p)
        self.assertEqual(s2.session_id, s.session_id)
        self.assertEqual(s2.samples, s.samples)
        self.assertEqual(s2.source, "SIMULADO")

    def test_non_increasing_time_rejected(self):
        with self.assertRaises(ValueError):
            Session("bad", [(0, 0, 0, 1.4, True), (0, 1, 0, 1.4, True)])

    def test_stats_distance_and_speed(self):
        s = ct.sprint_wing(self.model, laps=1)
        st = s.stats(court_length=self.model.length)
        self.assertGreater(st["distance_m"], 30.0)
        self.assertLessEqual(st["v_max_mps"], ct.V_PLAYER_MAX + 1e-6)
        self.assertEqual(st["n_samples"], st["n_valid"])
        self.assertAlmostEqual(sum(st["thirds_s"]), st["tracked_s"], places=9)

    def test_gap_breaks_distance(self):
        s = Session("gap", [(0, 0, 0, 1.4, True), (0.1, 1, 0, 1.4, True),
                            (5.0, 100, 0, 1.4, True)])
        st = s.stats()
        self.assertAlmostEqual(st["distance_m"], 1.0, places=9)


class TrajectoryTests(unittest.TestCase):
    def setUp(self):
        self.model = CourtModel()

    def test_all_inside_court(self):
        for s in (ct.sprint_wing(self.model), ct.figure_eight(self.model),
                  ct.random_cuts(self.model, seed=2), ct.keeper(self.model)):
            for (_, x, y, _, _) in s.samples:
                self.assertGreaterEqual(x, 0.0, s.session_id)
                self.assertLessEqual(x, self.model.length, s.session_id)
                self.assertGreaterEqual(y, 0.0, s.session_id)
                self.assertLessEqual(y, self.model.width, s.session_id)

    def test_speed_cap(self):
        for s in (ct.sprint_wing(self.model),
                  ct.figure_eight(self.model),
                  ct.random_cuts(self.model, seed=5)):
            st = s.stats()
            self.assertLessEqual(st["v_max_mps"], ct.V_PLAYER_MAX + 1e-6,
                                 s.session_id)

    def test_deterministic_seed(self):
        a = ct.random_cuts(self.model, seed=42)
        b = ct.random_cuts(self.model, seed=42)
        self.assertEqual(a.samples, b.samples)


class HeatmapTests(unittest.TestCase):
    def setUp(self):
        self.model = CourtModel()

    def test_dwell_conserved(self):
        s1 = ct.random_cuts(self.model, seed=1, seconds=60)
        s2 = ct.figure_eight(self.model, seconds=60)
        hm = heatmap([s1, s2], cell=1.0,
                     extent=(0, 0, self.model.length, self.model.width))
        total_grid = sum(sum(r) for r in hm["grid"])
        self.assertAlmostEqual(total_grid + hm["fuera_extent_s"],
                               hm["total_tracked_s"], places=9)
        self.assertEqual(hm["ny"], 20)
        self.assertEqual(hm["nx"], 40)

    def test_single_cell_concentration(self):
        # 10 s quieto en (5,5): toda la permanencia en una celda
        s = Session("quieto", [(i * 0.1, 5.0, 5.0, 1.4, True)
                               for i in range(101)])
        hm = heatmap([s], cell=1.0, extent=(0, 0, 40, 20))
        self.assertAlmostEqual(sum(sum(r) for r in hm["grid"]), 10.0, places=6)
        self.assertEqual(hm["grid"][5][5], max(max(r) for r in hm["grid"]))

    def test_out_of_extent_counted(self):
        s = Session("fuera", [(i * 0.1, 100.0 + i * 0.1, 5.0, 1.4, True)
                              for i in range(20)])
        hm = heatmap([s], cell=1.0, extent=(0, 0, 40, 20))
        self.assertGreater(hm["fuera_extent_s"], 0)
        self.assertAlmostEqual(sum(sum(r) for r in hm["grid"]), 0.0, places=9)


if __name__ == "__main__":
    unittest.main(verbosity=1)
