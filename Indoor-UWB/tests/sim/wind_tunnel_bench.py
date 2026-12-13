#!/usr/bin/env python3
"""Banco reproducible del tunel de viento UWB sobre los 3 pisos sinteticos.

ETIQUETA: SIMULADO. Este banco usa las casas sinteticas CC0 de
``houses/layouts/``, el canal de ``dw3000_sim.py`` y el solver de
``wind_tunnel.py``. No es una placa, no es una vivienda real y no es una
validacion en hardware ni en campo.

Matriz por defecto (acotada y reproducible):

  3 casas x 5 trayectorias (static, walk, fall, lie, sit)
  x 3 tasas (2, 5, 10 Hz) x 3 semillas fijas (11, 22, 33)
  = 135 ejecuciones simuladas.

Metricas por ejecucion: RMSE xy/z (solo fixes y tambien con hold-last),
CEP95 xy, fix rate, bias_z, error z en baja altura (z_verdad < 0.5 m),
outliers (error xy > 1 m y > 2 m) y asentamiento tras caida.

Optimizaciones evaluadas con las MISMAS semillas y matriz que el baseline:

  robust_cauchy       IRLS con pesos Cauchy redescendentes (NLOS/outliers).
  robust_ransac      subconjuntos de 4 anclas + inliers + Cauchy.
  rssi_weighted      pesos por sigma derivados de RSSI.
  bias_online        correccion online del sesgo positivo por ancla.
  smoothing          filtro alpha con puerta de salto (filtro/regularizacion).
  geometry_low_corners  anclas bajas en esquinas opuestas.
  geometry_low_raised   anclas bajas subidas a 1.0 m.
  geometry_high_only    control negativo: todas las anclas arriba (z coplanar).

Una variante solo se marca "recomendada" si mejora el baseline en las tres
casas; si mejora unas y empeora otras se descarta y queda documentada.

Uso:
  python Indoor-UWB/tests/sim/wind_tunnel_bench.py
  python Indoor-UWB/tests/sim/wind_tunnel_bench.py --check
  python Indoor-UWB/tests/sim/wind_tunnel_bench.py --update-baseline
  python Indoor-UWB/tests/sim/wind_tunnel_bench.py --quick --check
  python Indoor-UWB/tests/sim/wind_tunnel_bench.py --variant robust_ransac

Artefactos por defecto (bajo Indoor-UWB/tests/results/):
  wind_tunnel_bench.json            ultima ejecucion
  wind_tunnel_bench_baseline.json   baseline committed (solo --update-baseline)
  wind_tunnel_bench_variants.json   comparativa de variantes
  wind_tunnel_bench.md              resumen legible
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
import os
import sys
from dataclasses import dataclass

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel as wt
from dw3000_sim import RangeSim

SCHEMA_VERSION = 1
LABEL = ("SIMULADO (SIMULATED): casas sinteticas + canal RangeSim + solver; "
         "no es placa, ni vivienda real, ni validacion en hardware")
GENERATOR = "Indoor-UWB/tests/sim/wind_tunnel_bench.py"
RESULTS_DIR = os.path.normpath(os.path.join(HERE, "..", "results"))
BASELINE_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_bench_baseline.json")
REPORT_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_bench.json")
VARIANTS_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_bench_variants.json")
SUMMARY_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_bench.md")

HOUSE_NAMES = ("es_t2_65", "es_t2_78", "es_t3_88")
TRAJECTORIES = tuple(wt.TRAJECTORIES)
MATRIX_RATES_HZ = (2.0, 5.0, 10.0)
MATRIX_SEEDS = (11, 22, 33)
DURATION_BY_TRAJECTORY = {
    "static": 20.0,
    "walk": 20.0,
    "fall": 12.0,
    "lie": 12.0,
    "sit": 12.0,
}

# Perfil de canal declarado para todo el banco (no medido en una vivienda).
BENCH_PROFILE = {
    "sigma_los": 0.10,
    "p_nlos": 0.08,
    "nlos_bias": (0.10, 0.50),
    "sigma_nlos": 0.15,
    "p_drop": 0.03,
    "p_out": 0.01,
}

# Perfil de estres declarado para comprobar robustez NLOS/outliers. No forma
# parte de la matriz baseline: es evidencia adicional con las mismas semillas.
STRESS_PROFILE = {
    "sigma_los": 0.10,
    "p_nlos": 0.30,
    "nlos_bias": (0.10, 0.50),
    "sigma_nlos": 0.15,
    "p_drop": 0.08,
    "p_out": 0.05,
}
STRESS_MATRIX = dict(
    houses=HOUSE_NAMES,
    trajectories=("static", "walk", "fall", "lie"),
    rates_hz=(2.0, 5.0),
    seeds=MATRIX_SEEDS,
)
STRESS_VARIANTS = ("robust_cauchy", "robust_gated", "robust_ransac", "rssi_weighted")

FALL_FLOOR_Z = 0.15
FALL_SECONDS = wt.FALL_SECONDS
LOW_Z_M = 0.5
OUTLIER_XY_1M = 1.0
OUTLIER_XY_2M = 2.0
SETTLE_Z_TOL_M = 0.25

METRIC_KEYS = (
    "rmse_xy", "rmse_xy_all", "rmse_z", "rmse_z_all",
    "cep95_xy", "cep95_3d", "fix_rate", "bias_z", "p95_abs_z",
    "lowz_absz_p95", "lowz_absz_mean",
    "outlier_frac_xy_gt_1m", "outlier_frac_xy_gt_2m",
    "fall_settle_s", "mean_anchors_used",
)


def layout_path(house_name):
    return os.path.join(HERE, "houses", "layouts", house_name + ".json")


def load_house(house_name):
    return wt.load_house(layout_path(house_name))


def matrix(houses=HOUSE_NAMES, trajectories=TRAJECTORIES,
           rates_hz=MATRIX_RATES_HZ, seeds=MATRIX_SEEDS):
    return {
        "houses": list(houses),
        "trajectories": list(trajectories),
        "rates_hz": [float(r) for r in rates_hz],
        "seeds": [int(s) for s in seeds],
        "duration_s": {k: float(DURATION_BY_TRAJECTORY[k])
                       for k in trajectories},
    }


# ---------------------------------------------------------------------------
# Metricas
# ---------------------------------------------------------------------------

def _finite(value):
    return value is not None and math.isfinite(float(value))


def compute_metrics(fixes, trajectory, duration_s):
    """Metricas de una ejecucion a partir de los fixes por muestra."""
    n = len(fixes)
    valid = [f for f in fixes if f["fix_valid"]]
    n_fix = len(valid)
    fix_rate = (n_fix / n) if n else 0.0

    exy = [math.hypot(f["x_est"] - f["x_true"], f["y_est"] - f["y_true"])
           for f in valid]
    ez = [f["z_est"] - f["z_true"] for f in valid]
    exy_all = [math.hypot(f["x_est"] - f["x_true"], f["y_est"] - f["y_true"])
               for f in fixes]
    ez_all = [f["z_est"] - f["z_true"] for f in fixes]

    def rmse(values):
        if not values:
            return None
        return float(math.sqrt(sum(v * v for v in values) / len(values)))

    def percentile(values, q):
        if not values:
            return None
        return float(np.percentile(np.asarray(values, float), q))

    e3d = [math.sqrt((f["x_est"] - f["x_true"]) ** 2 +
                     (f["y_est"] - f["y_true"]) ** 2 +
                     (f["z_est"] - f["z_true"]) ** 2) for f in valid]
    low_z = [abs(f["z_est"] - f["z_true"]) for f in valid
             if f["z_true"] < LOW_Z_M]
    bias_z = float(np.mean(ez)) if ez else None

    out1 = (sum(1 for e in exy if e > OUTLIER_XY_1M) / n_fix) if n_fix else None
    out2 = (sum(1 for e in exy if e > OUTLIER_XY_2M) / n_fix) if n_fix else None

    fall_settle = None
    if trajectory == "fall":
        fall_start = min(1.0, max(0.0, duration_s * 0.1))
        fall_end = fall_start + FALL_SECONDS
        for f in fixes:
            if (f["t_s"] >= fall_end - 1e-9 and f["fix_valid"]
                    and abs(f["z_est"] - f["z_true"]) <= SETTLE_Z_TOL_M):
                fall_settle = float(f["t_s"] - fall_end)
                break

    metrics = {
        "n_samples": int(n),
        "n_fixes": int(n_fix),
        "fix_rate": float(fix_rate),
        "rmse_xy": rmse(exy),
        "rmse_xy_all": rmse(exy_all),
        "rmse_z": rmse(ez),
        "rmse_z_all": rmse(ez_all),
        "cep95_xy": percentile(exy, 95.0),
        "cep95_3d": percentile(e3d, 95.0),
        "bias_z": bias_z,
        "p95_abs_z": percentile([abs(v) for v in ez], 95.0),
        "lowz_absz_p95": percentile(low_z, 95.0),
        "lowz_absz_mean": (float(np.mean(low_z)) if low_z else None),
        "outlier_frac_xy_gt_1m": out1,
        "outlier_frac_xy_gt_2m": out2,
        "fall_settle_s": fall_settle,
        "mean_anchors_used": (float(np.mean([f["n_used"] for f in fixes]))
                              if fixes else None),
    }
    for key, value in metrics.items():
        if value is not None and not math.isfinite(float(value)):
            raise RuntimeError(f"metrica no finita: {key}={value!r}")
    return metrics


def _mean_std(values):
    clean = [float(v) for v in values if _finite(v)]
    if not clean:
        return {"mean": None, "std": None, "n": 0}
    return {
        "mean": float(np.mean(clean)),
        "std": float(np.std(clean)),
        "n": len(clean),
    }


def _aggregate(runs, group_keys):
    groups = {}
    for run in runs:
        key = "/".join(str(run[name]) for name in group_keys)
        groups.setdefault(key, []).append(run)
    out = {}
    for key, items in groups.items():
        out[key] = {
            "n_runs": len(items),
            "n_seeds": len({run["seed"] for run in items}),
        }
        for metric in METRIC_KEYS:
            out[key][metric] = _mean_std(
                [run["metrics"].get(metric) for run in items])
        out[key]["n_samples"] = _mean_std(
            [run["metrics"].get("n_samples") for run in items])
        out[key]["n_fixes"] = _mean_std(
            [run["metrics"].get("n_fixes") for run in items])
    return out


# ---------------------------------------------------------------------------
# Solvers candidatos (todos SIMULADOS y deterministas)
# ---------------------------------------------------------------------------

def _candidate_indices(anchors, ranges, valid, min_anchors=4):
    anchors = np.asarray(anchors, dtype=float)
    ranges = np.asarray(ranges, dtype=float)
    valid = np.asarray(valid, dtype=bool)
    ok = valid & np.isfinite(ranges) & (ranges > 0.0)
    idx = np.flatnonzero(ok)
    if idx.size < min_anchors:
        return None
    if np.ptp(anchors[idx][:, 2]) < wt.MIN_Z_SPAN:
        return None
    return idx


def _solution_ok(solution, anchors, bounds, ceiling_m):
    solution = np.asarray(solution, dtype=float).reshape(3)
    if not np.all(np.isfinite(solution)):
        return False
    if np.ptp(np.asarray(anchors, dtype=float)[:, 2]) < wt.MIN_Z_SPAN:
        return False
    if ceiling_m is not None:
        if solution[2] < -0.25 or solution[2] > ceiling_m + 0.25:
            return False
    if bounds is not None:
        xmin, ymin, xmax, ymax = bounds
        if (solution[0] < xmin - 0.5 or solution[0] > xmax + 0.5 or
                solution[1] < ymin - 0.5 or solution[1] > ymax + 0.5):
            return False
    return True


def _linear_solution(used, dist, prior):
    used = np.asarray(used, dtype=float)
    dist = np.asarray(dist, dtype=float)
    prior = np.asarray(prior, dtype=float).reshape(3)
    if used.shape[0] < 4:
        return None
    ref = int(np.argmin(np.linalg.norm(used - prior[None, :], axis=1)))
    ar = used[ref]
    dr = dist[ref]
    a = np.delete(used, ref, axis=0)
    d = np.delete(dist, ref)
    A = 2.0 * (a - ar)
    b = dr * dr - d * d + np.sum(a * a, axis=1) - np.sum(ar * ar)
    try:
        solution, _, rank, singular = np.linalg.lstsq(A, b, rcond=None)
    except np.linalg.LinAlgError:
        return None
    if rank < 3 or singular.size < 3 or not np.all(np.isfinite(solution)):
        return None
    tol = 1e-4 * max(float(singular[0]), 1.0)
    if float(singular[-1]) <= tol:
        return None
    return solution


def _gauss_newton(used, dist, start, weights=None, robust=False,
                  iters=12, cauchy_scale=0.15):
    used = np.asarray(used, dtype=float)
    dist = np.asarray(dist, dtype=float)
    p = np.asarray(start, dtype=float).reshape(3).copy()
    base_w = (np.ones(len(used), dtype=float) if weights is None
              else np.asarray(weights, dtype=float))
    if not np.all(np.isfinite(base_w)) or np.any(base_w <= 0.0):
        return None
    for _ in range(iters):
        diff = p[None, :] - used
        rng = np.linalg.norm(diff, axis=1)
        if np.any(rng < 1e-6):
            return None
        residual = dist - rng
        w = base_w
        if robust:
            med = float(np.median(residual))
            mad = float(np.median(np.abs(residual - med)))
            scale = max(cauchy_scale, 1.4826 * mad)
            w = base_w / (1.0 + (residual / scale) ** 2)
        J = diff / rng[:, None]
        H = J.T @ (w[:, None] * J)
        g = J.T @ (w * residual)
        try:
            delta = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            return None
        step = float(np.linalg.norm(delta))
        if not math.isfinite(step):
            return None
        if step > 1.0:
            delta = delta * (1.0 / step)
        p += delta
        if step < 1e-4:
            break
    return p


def _fallback(anchors, ranges, valid, prior, bounds, ceiling_m):
    return wt.solve_position(anchors, ranges, valid, prior,
                             bounds=bounds, ceiling_m=ceiling_m)


def _best_subset_seed(used, dist, prior):
    """Semilla LMedS: mejor subconjunto de 4 anclas (robusta a outliers).

    Se puntua con la suma de los residuos mas pequenos dejando fuera el peor
    (trimmed least squares): un unico outlier de alta palanca no puede ganar
    la seleccion.
    """
    best = None
    best_score = None
    keep = max(4, len(used) - 1)
    for combo in itertools.combinations(range(len(used)), 4):
        subset = used[list(combo)]
        if np.ptp(subset[:, 2]) < wt.MIN_Z_SPAN:
            continue
        solution = _linear_solution(subset, dist[list(combo)], prior)
        if solution is None:
            continue
        residuals = np.abs(
            dist - np.linalg.norm(solution[None, :] - used, axis=1))
        ordered = np.sort(residuals)
        score = float(np.sum(ordered[:keep]))
        if best_score is None or score < best_score:
            best = (solution, combo, residuals)
            best_score = score
    return best


def _refine_with_inliers(used, dist, solution):
    """Tras el solver robusto, descarta anclas muy desviadas y refina."""
    residuals = dist - np.linalg.norm(
        solution[None, :] - used, axis=1)
    med = float(np.median(residuals))
    mad = float(np.median(np.abs(residuals - med)))
    scale = max(0.05, 1.4826 * mad)
    threshold = max(0.5, 3.0 * scale)
    inliers = (residuals >= -threshold) & (residuals <= threshold)
    if (int(np.sum(inliers)) >= 4 and
            np.ptp(used[inliers][:, 2]) >= wt.MIN_Z_SPAN):
        refined = _gauss_newton(used[inliers], dist[inliers], solution,
                                robust=True)
        if refined is not None:
            return refined
    return solution


class CauchySolver:
    """IRLS con pesos Cauchy: limita el dano de NLOS/outliers de alta palanca."""

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        anchors = np.asarray(anchors, dtype=float)
        ranges = np.asarray(ranges, dtype=float)
        idx = _candidate_indices(anchors, ranges, valid)
        if idx is None:
            return np.asarray(prior, float).reshape(3).copy(), False, 0
        used = anchors[idx]
        dist = ranges[idx]
        starts = [np.asarray(prior, float).reshape(3)]
        linear = _linear_solution(used, dist, prior)
        if linear is not None:
            starts.insert(0, linear)
        subset = _best_subset_seed(used, dist, prior)
        if subset is not None:
            starts.insert(0, subset[0])
        best = None
        best_cost = None
        for start in starts:
            p = _gauss_newton(used, dist, start, robust=True)
            if p is None or not _solution_ok(p, used, bounds, ceiling_m):
                continue
            p = _refine_with_inliers(used, dist, p)
            if not _solution_ok(p, used, bounds, ceiling_m):
                continue
            residual = np.abs(dist - np.linalg.norm(p[None, :] - used, axis=1))
            cost = float(np.sum(np.minimum(residual, 0.5) ** 2))
            if best_cost is None or cost < best_cost:
                best = p
                best_cost = cost
        if best is None:
            return _fallback(anchors, ranges, valid, prior, bounds, ceiling_m)
        return best, True, int(idx.size)


class GatedCauchySolver(CauchySolver):
    """Cauchy con puerta de salto: rechaza fixes que saltan > gate_m.

    Pensado para trayectorias suaves (static/walk/fall/lie/sit). No usa
    tiempo desde el ultimo fix: un salto real tras un dropout largo tambien
    se rechazaria. Se evalua como variante, no como sustituto universal.
    """

    def __init__(self, gate_m=1.0):
        self.gate_m = float(gate_m)
        self.seen_fix = False

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        solution, fixed, n_used = super().__call__(
            anchors, ranges, valid, prior, bounds=bounds,
            ceiling_m=ceiling_m, rssi=rssi)
        if fixed:
            if (self.seen_fix and
                    float(np.linalg.norm(solution[:2] - prior[:2])) > self.gate_m):
                linear, linear_fixed, _ = wt.solve_position(
                    anchors, ranges, valid, prior, bounds=bounds,
                    ceiling_m=ceiling_m)
                if (linear_fixed and
                        float(np.linalg.norm(linear[:2] - prior[:2])) <= self.gate_m):
                    return np.asarray(linear, float), True, n_used
                return np.asarray(prior, float).reshape(3).copy(), False, n_used
            self.seen_fix = True
        return solution, fixed, n_used


class RansacSolver:
    """Subconjuntos de 4 anclas + inliers + refinado Cauchy."""

    def __init__(self, inlier_m=0.35):
        self.inlier_m = float(inlier_m)

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        anchors = np.asarray(anchors, dtype=float)
        ranges = np.asarray(ranges, dtype=float)
        idx = _candidate_indices(anchors, ranges, valid)
        if idx is None:
            return np.asarray(prior, float).reshape(3).copy(), False, 0
        used = anchors[idx]
        dist = ranges[idx]
        best = _best_subset_seed(used, dist, prior)
        if best is None:
            return _fallback(anchors, ranges, valid, prior, bounds, ceiling_m)
        solution, combo, residuals = best
        threshold = max(self.inlier_m,
                        3.0 * float(np.median(residuals[list(combo)])))
        inliers = residuals <= threshold
        if (int(np.sum(inliers)) >= 4 and
                np.ptp(used[inliers][:, 2]) >= wt.MIN_Z_SPAN):
            refined = _linear_solution(used[inliers], dist[inliers], solution)
            if refined is not None:
                solution = refined
            robust = _gauss_newton(used[inliers], dist[inliers], solution,
                                   robust=True)
            if robust is not None:
                solution = robust
        if not _solution_ok(solution, used, bounds, ceiling_m):
            return _fallback(anchors, ranges, valid, prior, bounds, ceiling_m)
        return solution, True, int(idx.size)


class RssiWeightedSolver:
    """Pondera cada ancla por la sigma implicita del RSSI (1/sigma^2)."""

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        anchors = np.asarray(anchors, dtype=float)
        ranges = np.asarray(ranges, dtype=float)
        idx = _candidate_indices(anchors, ranges, valid)
        if idx is None:
            return np.asarray(prior, float).reshape(3).copy(), False, 0
        used = anchors[idx]
        dist = ranges[idx]
        if rssi is None:
            weights = None
        else:
            rssi = np.asarray(rssi, dtype=float)[idx]
            finite = rssi[np.isfinite(rssi)]
            ref = float(np.max(finite)) if finite.size else -78.0
            weights = np.clip(10.0 ** ((rssi - ref) / 10.0), 0.05, 1.0)
        start = _linear_solution(used, dist, prior)
        if start is None:
            start = np.asarray(prior, float).reshape(3)
        solution = _gauss_newton(used, dist, start, weights=weights,
                                 robust=False)
        if solution is not None and _solution_ok(solution, used, bounds,
                                                 ceiling_m):
            solution = _refine_with_inliers(used, dist, solution)
        if solution is None or not _solution_ok(solution, used, bounds,
                                                ceiling_m):
            return _fallback(anchors, ranges, valid, prior, bounds, ceiling_m)
        return solution, True, int(idx.size)


class BiasOnlineSolver:
    """Resta un sesgo positivo por ancla estimado con los residuos online."""

    def __init__(self, alpha=0.02, limit=0.6):
        self.alpha = float(alpha)
        self.limit = float(limit)
        self.bias = None

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        anchors = np.asarray(anchors, dtype=float)
        ranges = np.asarray(ranges, dtype=float)
        if self.bias is None:
            self.bias = np.zeros(len(anchors), dtype=float)
        idx = _candidate_indices(anchors, ranges, valid)
        if idx is None:
            return np.asarray(prior, float).reshape(3).copy(), False, 0
        corrected = ranges.copy()
        corrected[idx] = np.maximum(0.0, corrected[idx] - self.bias[idx])
        solution, fixed, n_used = wt.solve_position(
            anchors, corrected, valid, prior, bounds=bounds,
            ceiling_m=ceiling_m)
        if not fixed:
            solution, fixed, n_used = wt.solve_position(
                anchors, ranges, valid, prior, bounds=bounds,
                ceiling_m=ceiling_m)
        if fixed:
            residuals = ranges[idx] - np.linalg.norm(
                solution[None, :] - anchors[idx], axis=1)
            positive = np.maximum(0.0, residuals)
            self.bias[idx] = np.minimum(
                self.limit,
                (1.0 - self.alpha) * self.bias[idx] + self.alpha * positive)
        return solution, fixed, n_used


class SmoothingSolver:
    """Filtro alpha con puerta: suaviza quieto, deja pasar saltos grandes."""

    def __init__(self, alpha=0.5, jump_gate_m=0.30):
        self.alpha = float(alpha)
        self.jump_gate_m = float(jump_gate_m)
        self.prev = None

    def __call__(self, anchors, ranges, valid, prior, bounds=None,
                 ceiling_m=None, rssi=None):
        solution, fixed, n_used = wt.solve_position(
            anchors, ranges, valid, prior, bounds=bounds,
            ceiling_m=ceiling_m)
        if fixed:
            solution = np.asarray(solution, dtype=float).reshape(3)
            if self.prev is not None:
                jump = float(np.linalg.norm(solution - self.prev))
                if jump <= self.jump_gate_m:
                    solution = (self.alpha * solution +
                                (1.0 - self.alpha) * self.prev)
            self.prev = solution.copy()
        return solution, fixed, n_used


# ---------------------------------------------------------------------------
# Variantes de geometria
# ---------------------------------------------------------------------------

def _copy_house(house):
    return copy.deepcopy(house)


def _low_anchor_indices(house):
    return [i for i, anchor in enumerate(house["anchors"])
            if float(anchor[2]) <= 0.8]


def geometry_low_corners(house):
    """Mueve las anclas bajas a esquinas opuestas (mejor base horizontal)."""
    variant = _copy_house(house)
    low = _low_anchor_indices(variant)
    xmin, ymin, xmax, ymax = variant["bounds"]
    corners = ((xmin + 0.4, ymin + 0.4), (xmax - 0.4, ymax - 0.4),
               (xmax - 0.4, ymin + 0.4), (xmin + 0.4, ymax - 0.4))
    anchors = [list(anchor) for anchor in variant["anchors"]]
    for order, index in enumerate(low):
        x, y = corners[order % len(corners)]
        anchors[index][0] = float(x)
        anchors[index][1] = float(y)
    variant["anchors"] = [tuple(anchor) for anchor in anchors]
    return variant


def geometry_low_raised(house):
    """Sube las anclas bajas a 1.0 m (hipotesis de montaje en mueble)."""
    variant = _copy_house(house)
    anchors = [list(anchor) for anchor in variant["anchors"]]
    for index in _low_anchor_indices(variant):
        anchors[index][2] = 1.0
    variant["anchors"] = [tuple(anchor) for anchor in anchors]
    return variant


def geometry_high_only(house):
    """Control negativo: todas las anclas a la altura de techo (z coplanar)."""
    variant = _copy_house(house)
    top = max(float(anchor[2]) for anchor in variant["anchors"])
    variant["anchors"] = [(float(anchor[0]), float(anchor[1]), top)
                          for anchor in variant["anchors"]]
    return variant


@dataclass(frozen=True)
class Variant:
    name: str
    description: str
    solver_factory: object = None
    house_transform: object = None
    control: bool = False
    notes: str = ""


def variants():
    return {
        "baseline": Variant(
            "baseline", "solver LS actual de wind_tunnel.py"),
        "robust_cauchy": Variant(
            "robust_cauchy",
            "IRLS con pesos Cauchy redescendentes (NLOS/outliers)",
            solver_factory=CauchySolver),
        "robust_gated": Variant(
            "robust_gated",
            "Cauchy + puerta de salto de 1.0 m entre fixes",
            solver_factory=GatedCauchySolver),
        "robust_ransac": Variant(
            "robust_ransac",
            "subconjuntos de 4 anclas + inliers + Cauchy",
            solver_factory=RansacSolver),
        "rssi_weighted": Variant(
            "rssi_weighted",
            "pesos por sigma implicita del RSSI",
            solver_factory=RssiWeightedSolver),
        "bias_online": Variant(
            "bias_online",
            "correccion online del sesgo positivo por ancla",
            solver_factory=BiasOnlineSolver),
        "smoothing": Variant(
            "smoothing",
            "filtro alpha con puerta de salto",
            solver_factory=SmoothingSolver),
        "geometry_low_corners": Variant(
            "geometry_low_corners",
            "anclas bajas en esquinas opuestas",
            house_transform=geometry_low_corners),
        "geometry_low_raised": Variant(
            "geometry_low_raised",
            "anclas bajas subidas a 1.0 m",
            house_transform=geometry_low_raised),
        "geometry_high_only": Variant(
            "geometry_high_only",
            "control negativo: todas las anclas a techo (z coplanar)",
            house_transform=geometry_high_only,
            control=True,
            notes="esperado: sin span z no hay fix valido"),
    }


CANDIDATE_VARIANTS = (
    "robust_cauchy", "robust_gated", "robust_ransac", "rssi_weighted",
    "bias_online", "smoothing", "geometry_low_corners",
    "geometry_low_raised", "geometry_high_only",
)


# ---------------------------------------------------------------------------
# Ejecucion de la matriz
# ---------------------------------------------------------------------------

def _channel_kwargs(profile=None):
    data = dict(BENCH_PROFILE if profile is None else profile)
    return data


def run_case(house_name, trajectory_kind, rate_hz, seed, variant_name,
             profile=None, house_cache=None, trajectory_cache=None):
    variant = variants()[variant_name]
    house = (house_cache or {}).get(house_name)
    if house is None:
        house = load_house(house_name)
        if house_cache is not None:
            house_cache[house_name] = house
    run_house = (variant.house_transform(house)
                 if variant.house_transform is not None else house)
    key = (house_name, trajectory_kind, float(rate_hz))
    trajectory = (trajectory_cache or {}).get(key)
    if trajectory is None:
        trajectory = wt.generate_trajectory(
            house, kind=trajectory_kind,
            duration=DURATION_BY_TRAJECTORY[trajectory_kind],
            rate_hz=float(rate_hz))
        if trajectory_cache is not None:
            trajectory_cache[key] = trajectory
    solver = (variant.solver_factory()
              if variant.solver_factory is not None else None)
    result = wt.run_seed(
        run_house, trajectory, seed=int(seed), collect_fixes=True,
        solver=solver, **_channel_kwargs(profile))
    metrics = compute_metrics(
        result["fixes"], trajectory_kind,
        DURATION_BY_TRAJECTORY[trajectory_kind])
    if abs(metrics["rmse_xy_all"] - result["rmse_xy"]) > 1e-9:
        raise RuntimeError("rmse_xy_all no coincide con wind_tunnel.run_seed")
    if abs(metrics["rmse_z_all"] - result["rmse_z"]) > 1e-9:
        raise RuntimeError("rmse_z_all no coincide con wind_tunnel.run_seed")
    return {
        "house": house_name,
        "trajectory": trajectory_kind,
        "rate_hz": float(rate_hz),
        "seed": int(seed),
        "variant": variant_name,
        "metrics": metrics,
    }


def run_matrix(variant_name="baseline", houses=HOUSE_NAMES,
               trajectories=TRAJECTORIES, rates_hz=MATRIX_RATES_HZ,
               seeds=MATRIX_SEEDS, profile=None):
    channel = dict(BENCH_PROFILE if profile is None else profile)
    house_cache = {}
    trajectory_cache = {}
    runs = []
    for house_name in houses:
        for trajectory_kind in trajectories:
            for rate_hz in rates_hz:
                for seed in seeds:
                    runs.append(run_case(
                        house_name, trajectory_kind, rate_hz, seed,
                        variant_name, profile=profile,
                        house_cache=house_cache,
                        trajectory_cache=trajectory_cache))
    return {
        "schema_version": SCHEMA_VERSION,
        "label": LABEL,
        "generator": GENERATOR,
        "variant": variant_name,
        "variant_description": variants()[variant_name].description,
        "matrix": matrix(houses, trajectories, rates_hz, seeds),
        "channel": {
            "name": ("estres_declarado" if profile is not None
                     else "bench_declarado"),
            "sigma_los": float(channel["sigma_los"]),
            "p_nlos": float(channel["p_nlos"]),
            "nlos_bias": [float(v) for v in channel["nlos_bias"]],
            "sigma_nlos": float(channel["sigma_nlos"]),
            "p_drop": float(channel["p_drop"]),
            "p_out": float(channel["p_out"]),
        },
        "runs": runs,
        "cells": _aggregate(runs, ("house", "trajectory", "rate_hz")),
        "by_house": _aggregate(runs, ("house",)),
        "by_trajectory": _aggregate(runs, ("trajectory",)),
        "overall": _aggregate(runs, ())[""],
    }


# ---------------------------------------------------------------------------
# Comparacion / guarda de regresion
# ---------------------------------------------------------------------------

CHECK_KEYS = (
    "rmse_xy", "rmse_xy_all", "rmse_z", "rmse_z_all", "cep95_xy",
    "cep95_3d", "fix_rate", "bias_z", "p95_abs_z", "lowz_absz_p95",
    "lowz_absz_mean", "outlier_frac_xy_gt_1m", "outlier_frac_xy_gt_2m",
    "fall_settle_s",
)


def _tolerance_check(key, now, base):
    if now is None and base is None:
        return True, ""
    if now is None:
        return False, f"{key}: sin muestras ahora (baseline {base})"
    if base is None:
        return False, f"{key}: baseline sin muestras y ahora {now}"
    now = float(now)
    base = float(base)
    if key == "fix_rate":
        ok = now >= base - 0.02
        return ok, f"{key}: {now:.4f} < {base:.4f} - 0.02"
    if key == "bias_z":
        ok = abs(now) <= abs(base) * 1.10 + 0.01
        return ok, f"{key}: |{now:.4f}| > |{base:.4f}|*1.10+0.01"
    if key == "fall_settle_s":
        ok = now <= base * 1.5 + 0.5
        return ok, f"{key}: {now:.3f} > {base:.3f}*1.5+0.5"
    ok = now <= base * 1.10 + 0.01
    return ok, f"{key}: {now:.4f} > {base:.4f}*1.10+0.01"


def check_against_baseline(report, baseline):
    """Exige la matriz del informe; --quick solo cubre parte del baseline."""
    cells = report.get("cells")
    if not isinstance(cells, dict) or not cells:
        return ["informe sin celdas: no se pudo comparar"]
    base_cells = baseline.get("cells")
    if not isinstance(base_cells, dict) or not base_cells:
        return ["baseline sin celdas: no se pudo comparar"]

    selection = report.get("matrix")
    try:
        expected = {
            f"{house}/{kind}/{float(rate)}"
            for house, kind, rate in itertools.product(
                selection["houses"], selection["trajectories"],
                selection["rates_hz"])
        }
    except (KeyError, TypeError, ValueError):
        return ["matriz del informe incompleta o invalida"]
    if not expected:
        return ["matriz del informe vacia"]

    problems = []
    for cell in sorted(expected - cells.keys()):
        problems.append(f"{cell}: falta en informe")
    for cell in sorted(cells.keys() - expected):
        problems.append(f"{cell}: fuera de la matriz del informe")
    for cell in sorted(expected & cells.keys()):
        data = cells[cell]
        base = base_cells.get(cell)
        if base is None:
            problems.append(f"{cell}: falta en baseline")
            continue
        if not isinstance(data, dict) or not isinstance(base, dict):
            problems.append(f"{cell}: celda invalida")
            continue
        has_metrics = False
        for key in CHECK_KEYS:
            now = data.get(key, {}).get("mean")
            old = base.get(key, {}).get("mean")
            if now is None and old is None:
                continue  # p.ej., tiempo de asentamiento fuera de una caida
            has_metrics = True
            ok, message = _tolerance_check(key, now, old)
            if not ok:
                problems.append(f"{cell}: {message}")
        if not has_metrics:
            problems.append(f"{cell}: sin metricas comparables")
    return problems


def _mean_of(group, key):
    value = group.get(key)
    if isinstance(value, dict):
        return value.get("mean")
    return value


def _relative_delta(now, base):
    if not _finite(now) or not _finite(base):
        return None
    if abs(base) < 1e-12:
        return 0.0
    return float((now - base) / base)


def _group_not_worse(base_group, now_group):
    """Guarda explicita: no empeorar xy/z/fix ni asentamiento de caida."""
    checks = []

    def _not_worse(now, base):
        return (now is not None and base is not None and
                now <= base * 1.02 + 0.005)

    base_xy = _mean_of(base_group, "rmse_xy_all")
    now_xy = _mean_of(now_group, "rmse_xy_all")
    base_z = _mean_of(base_group, "rmse_z_all")
    now_z = _mean_of(now_group, "rmse_z_all")
    base_fix = _mean_of(base_group, "fix_rate")
    now_fix = _mean_of(now_group, "fix_rate")
    checks.append(_not_worse(now_xy, base_xy))
    checks.append(_not_worse(now_z, base_z))
    checks.append(now_fix is not None and base_fix is not None and
                  now_fix >= base_fix - 0.01)

    base_settle = _mean_of(base_group, "fall_settle_s")
    now_settle = _mean_of(now_group, "fall_settle_s")
    if base_settle is not None and now_settle is not None:
        checks.append(now_settle <= base_settle * 1.5 + 0.5)
    return all(checks)


def _group_outlier_caveat(base_group, now_group):
    base_out = _mean_of(base_group, "outlier_frac_xy_gt_1m")
    now_out = _mean_of(now_group, "outlier_frac_xy_gt_1m")
    if base_out is None or now_out is None:
        return False
    return now_out > base_out * 1.10 + 0.005


def _variant_verdict(report, baseline, control=False):
    """Decide si una variante mejora y generaliza entre las 3 casas."""
    if control:
        return "descartada: control negativo (sin span z)", False, []
    base_overall = baseline["overall"]
    now_overall = report["overall"]
    base_xy = _mean_of(base_overall, "rmse_xy_all")
    now_xy = _mean_of(now_overall, "rmse_xy_all")
    base_z = _mean_of(base_overall, "rmse_z_all")
    now_z = _mean_of(now_overall, "rmse_z_all")

    if not _group_not_worse(base_overall, now_overall):
        return ("descartada: no mejora global (xy/z/fix/settle)",
                False, [])

    per_house = []
    caveats = []
    for house in baseline["matrix"]["houses"]:
        base_house = baseline["by_house"].get(house)
        now_house = report["by_house"].get(house)
        per_house.append(base_house is not None and now_house is not None and
                         _group_not_worse(base_house, now_house))
        if (base_house is not None and now_house is not None and
                _group_outlier_caveat(base_house, now_house)):
            caveats.append(f"outliers xy>1m empeoran en {house}")
    if _group_outlier_caveat(base_overall, now_overall):
        caveats.append("outliers xy>1m empeoran en el global")
    generalizes = all(per_house)
    if not generalizes:
        return "descartada: no generaliza entre casas", False, caveats

    gain_xy = _relative_delta(now_xy, base_xy)
    gain_z = _relative_delta(now_z, base_z)
    gain_xy = -gain_xy if gain_xy is not None else 0.0
    gain_z = -gain_z if gain_z is not None else 0.0
    if gain_xy >= 0.02 or gain_z >= 0.02:
        if caveats:
            return "recomendada con reserva: outliers", True, caveats
        return "recomendada: mejora y generaliza", True, caveats
    return "neutra: sin mejora material", False, caveats


def compare_variants(baseline, reports):
    comparison = {}
    for name, report in reports.items():
        verdict, accepted, caveats = _variant_verdict(
            report, baseline, control=variants()[name].control)
        deltas = {}
        houses = baseline["matrix"]["houses"]
        for house in ("__overall__",) + tuple(houses):
            base_group = (baseline["overall"] if house == "__overall__"
                          else baseline["by_house"].get(house, {}))
            now_group = (report["overall"] if house == "__overall__"
                         else report["by_house"].get(house, {}))
            row = {}
            for key in (
                "rmse_xy_all", "rmse_z_all", "rmse_xy", "rmse_z",
                "cep95_xy", "fix_rate", "bias_z", "lowz_absz_p95",
                "outlier_frac_xy_gt_1m", "fall_settle_s",
            ):
                old = _mean_of(base_group, key)
                new = _mean_of(now_group, key)
                row[key] = {
                    "baseline": old,
                    "variant": new,
                    "delta_abs": (None if not (_finite(old) and _finite(new))
                                  else float(new - old)),
                    "delta_rel": _relative_delta(new, old),
                }
            deltas[house] = row
        generalizes = all(
            baseline["by_house"].get(house) is not None and
            report["by_house"].get(house) is not None and
            _group_not_worse(baseline["by_house"][house],
                             report["by_house"][house])
            for house in houses)
        comparison[name] = {
            "description": variants()[name].description,
            "notes": variants()[name].notes,
            "verdict": verdict,
            "accepted": bool(accepted),
            "caveats": caveats,
            "generalizes": bool(generalizes),
            "deltas": deltas,
        }
    return comparison


# ---------------------------------------------------------------------------
# Informes
# ---------------------------------------------------------------------------

def _fmt(value, digits=3):
    if value is None:
        return "n/d"
    return f"{float(value):.{digits}f}"


def _row(label, metrics):
    return (f"| {label} | {_fmt(_mean_of(metrics, 'fix_rate'))} | "
            f"{_fmt(_mean_of(metrics, 'rmse_xy_all'))} | "
            f"{_fmt(_mean_of(metrics, 'rmse_z_all'))} | "
            f"{_fmt(_mean_of(metrics, 'cep95_xy'))} | "
            f"{_fmt(_mean_of(metrics, 'bias_z'))} | "
            f"{_fmt(_mean_of(metrics, 'lowz_absz_p95'))} | "
            f"{_fmt(_mean_of(metrics, 'outlier_frac_xy_gt_1m'))} | "
            f"{_fmt(_mean_of(metrics, 'fall_settle_s'))} |")


def summary_markdown(baseline, comparison=None, stress=None):
    lines = [
        "# Tunel de viento UWB: baseline y optimizaciones (SIMULADO)",
        "",
        f"> **{LABEL}**",
        "",
        "Generado por `" + GENERATOR + "`. No es una placa ni una vivienda "
        "real; las casas son tipologias sinteticas CC0.",
        "",
        "## Matriz ejecutada",
        "",
        f"- Casas: {', '.join(baseline['matrix']['houses'])}",
        f"- Trayectorias: {', '.join(baseline['matrix']['trajectories'])}",
        f"- Tasas: {', '.join(str(r) for r in baseline['matrix']['rates_hz'])} Hz",
        f"- Semillas fijas: {', '.join(str(s) for s in baseline['matrix']['seeds'])}",
        f"- Duracion por trayectoria (s): {baseline['matrix']['duration_s']}",
        "- Canal declarado: sigma_los="
        f"{baseline['channel']['sigma_los']} m, p_nlos="
        f"{baseline['channel']['p_nlos']}, p_out="
        f"{baseline['channel']['p_out']}, p_drop="
        f"{baseline['channel']['p_drop']}",
        "",
        "## Baseline por casa",
        "",
        "| casa | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | bias z | "
        "p95 |z| z<0.5 | outs>1m | settle caida |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for house in baseline["matrix"]["houses"]:
        lines.append(_row(house, baseline["by_house"][house]))
    lines.append(_row("global", baseline["overall"]))
    lines.extend([
        "",
        "## Baseline por trayectoria",
        "",
        "| trayectoria | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | "
        "bias z | p95 |z| z<0.5 | outs>1m | settle caida |",
        "|---|---|---|---|---|---|---|---|---|",
    ])
    for kind in baseline["matrix"]["trajectories"]:
        lines.append(_row(kind, baseline["by_trajectory"][kind]))

    if comparison:
        lines.extend([
            "",
            "## Variantes contra el baseline (mismas semillas y matriz)",
            "",
            "Deltas globales y por casa. `RMSE xy` y `RMSE z` incluyen "
            "hold-last cuando no hay fix.",
            "",
            "| variante | veredicto | dRMSE xy | dRMSE z | dCEP95 | "
            "dfix | douts>1m | generaliza |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for name, item in comparison.items():
            overall = item["deltas"]["__overall__"]

            def _d(key):
                cell = overall.get(key, {})
                value = cell.get("delta_rel")
                base = cell.get("baseline")
                if (base is not None and abs(float(base)) < 1e-9):
                    absolute = cell.get("delta_abs")
                    if absolute is None:
                        return "n/d"
                    return f"{100.0 * float(absolute):+.1f}pp"
                return "n/d" if value is None else f"{100.0 * value:+.1f}%"

            lines.append(
                f"| {name} | {item['verdict']} | {_d('rmse_xy_all')} | "
                f"{_d('rmse_z_all')} | {_d('cep95_xy')} | "
                f"{_d('fix_rate')} | {_d('outlier_frac_xy_gt_1m')} | "
                f"{'si' if item['generalizes'] else 'no'} |")
        lines.extend([
            "",
            "## Decisiones",
            "",
        ])
        accepted = [name for name, item in comparison.items()
                    if item["accepted"]]
        if accepted:
            lines.append("- Recomendadas: " + ", ".join(
                f"`{name}`" for name in accepted))
        else:
            lines.append("- Ninguna variante cumple mejora + generalizacion.")
        for name, item in comparison.items():
            if not item["accepted"]:
                lines.append(f"- `{name}`: {item['verdict']}.")
            elif item.get("caveats"):
                lines.append(f"- `{name}`: {item['verdict']} ("
                             + "; ".join(item["caveats"]) + ").")
        if stress:
            lines.append(
                "- El veredicto de arriba es con el canal del banco; bajo "
                "estres NLOS/outliers manda la seccion de estres.")
        lines.extend([
            "",
            "## Limites y bloqueos",
            "",
            "- Todo es SIMULADO: no hay SPI, radio, antena, placas ni "
            "capturas nuevas.",
            "- No hay g++ en el entorno de esta ejecucion, asi que el banco "
            "host/emu (scenario_bench, emulador de firmware) no se usa como "
            "evidencia aqui.",
            "- `dw3000_sim` no modela paredes ni trazado de rayos; el NLOS es "
            "un parametro declarado.",
            "- Las casas son tipologias sinteticas, no planos ni viviendas "
            "reales.",
            "- Un resultado mejor en simulacion no demuestra mejora en una "
            "vivienda real.",
            "",
        ])

    if stress:
        base = stress["baseline"]
        lines.extend([
            "",
            "## Estres NLOS/outliers (evidencia adicional, SIMULADA)",
            "",
            "Canal declarado: sigma_los="
            f"{stress['profile']['sigma_los']} m, p_nlos="
            f"{stress['profile']['p_nlos']}, p_out="
            f"{stress['profile']['p_out']}, p_drop="
            f"{stress['profile']['p_drop']}.",
            "",
            "| variante | veredicto | RMSE xy | RMSE z | outs>1m | "
            "outs>2m | settle caida |",
            "|---|---|---|---|---|---|---|",
        ])

        def _stress_row(label, group):
            return (f"| {label} | - | "
                    f"{_fmt(_mean_of(group, 'rmse_xy_all'))} | "
                    f"{_fmt(_mean_of(group, 'rmse_z_all'))} | "
                    f"{_fmt(_mean_of(group, 'outlier_frac_xy_gt_1m'))} | "
                    f"{_fmt(_mean_of(group, 'outlier_frac_xy_gt_2m'))} | "
                    f"{_fmt(_mean_of(group, 'fall_settle_s'))} |")

        lines.append(_stress_row("baseline", base["overall"]))
        for name, item in stress["variants"].items():
            lines.append(
                f"| {name} | {item['verdict']} | "
                f"{_fmt(_mean_of(item['overall'], 'rmse_xy_all'))} | "
                f"{_fmt(_mean_of(item['overall'], 'rmse_z_all'))} | "
                f"{_fmt(_mean_of(item['overall'], 'outlier_frac_xy_gt_1m'))} | "
                f"{_fmt(_mean_of(item['overall'], 'outlier_frac_xy_gt_2m'))} | "
                f"{_fmt(_mean_of(item['overall'], 'fall_settle_s'))} |")
        lines.extend([
            "",
            "El estres no sustituye a la matriz baseline: solo comprueba si "
            "las variantes robustas empeoran bajo mas NLOS/outliers.",
            "",
        ])
    return "\n".join(lines).rstrip() + "\n"


def write_json(path, payload):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.write("\n")


def write_text(path, text):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _strip_runs(report):
    """Version compacta para comparativas (sin las 135 filas por semilla)."""
    compact = dict(report)
    compact.pop("runs", None)
    return compact


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

QUICK = dict(
    houses=HOUSE_NAMES,
    trajectories=("static", "walk", "fall"),
    rates_hz=(2.0, 5.0),
    seeds=(11, 22, 33),
)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Bench reproducible del tunel de viento UWB (SIMULADO)")
    parser.add_argument("--variant", choices=tuple(variants()),
                        default="baseline")
    parser.add_argument("--quick", action="store_true",
                        help="matriz reducida para tests")
    parser.add_argument("--check", action="store_true",
                        help="compara con el baseline committed (fail-closed)")
    parser.add_argument("--update-baseline", action="store_true",
                        help="regenera baseline y comparativa (solo a mano)")
    parser.add_argument("--evaluate-variants", action="store_true",
                        help="ejecuta todas las variantes candidatas")
    parser.add_argument("--out", default=REPORT_PATH)
    parser.add_argument("--summary", default=SUMMARY_PATH)
    parser.add_argument("--baseline", default=BASELINE_PATH)
    parser.add_argument("--variants-out", default=VARIANTS_PATH)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.check and args.update_baseline:
        print("wind_tunnel_bench: --check y --update-baseline son "
              "excluyentes", file=sys.stderr)
        return 2
    selection = QUICK if args.quick else {}
    try:
        report = run_matrix(args.variant, **selection)
        if args.check:
            if not os.path.isfile(args.baseline):
                print(f"wind_tunnel_bench: falta baseline {args.baseline}",
                      file=sys.stderr)
                return 2
            with open(args.baseline, "r", encoding="utf-8") as handle:
                baseline = json.load(handle)
            problems = check_against_baseline(report, baseline)
            if problems:
                for problem in problems:
                    print(f"REGRESION: {problem}", file=sys.stderr)
                return 1
            print("wind_tunnel_bench: baseline OK (sin regresiones)")

        comparison = None
        stress = None
        variants_report = None
        if args.update_baseline or args.evaluate_variants:
            variant_reports = {}
            for name in CANDIDATE_VARIANTS:
                variant_reports[name] = run_matrix(name, **selection)
            comparison = compare_variants(report, variant_reports)

            stress_baseline = run_matrix(
                "baseline", profile=STRESS_PROFILE,
                houses=STRESS_MATRIX["houses"],
                trajectories=STRESS_MATRIX["trajectories"],
                rates_hz=STRESS_MATRIX["rates_hz"],
                seeds=STRESS_MATRIX["seeds"])
            stress_reports = {}
            for name in STRESS_VARIANTS:
                stress_reports[name] = run_matrix(
                    name, profile=STRESS_PROFILE,
                    houses=STRESS_MATRIX["houses"],
                    trajectories=STRESS_MATRIX["trajectories"],
                    rates_hz=STRESS_MATRIX["rates_hz"],
                    seeds=STRESS_MATRIX["seeds"])
            stress_variants = {}
            for name in STRESS_VARIANTS:
                stress_report = stress_reports[name]
                entry = compare_variants(
                    stress_baseline, {name: stress_report})[name]
                entry["overall"] = stress_report["overall"]
                entry["by_house"] = stress_report["by_house"]
                stress_variants[name] = entry
            stress = {
                "label": "SIMULADO: estres NLOS/outliers",
                "profile": {
                    "sigma_los": float(STRESS_PROFILE["sigma_los"]),
                    "p_nlos": float(STRESS_PROFILE["p_nlos"]),
                    "nlos_bias": [float(v)
                                  for v in STRESS_PROFILE["nlos_bias"]],
                    "sigma_nlos": float(STRESS_PROFILE["sigma_nlos"]),
                    "p_drop": float(STRESS_PROFILE["p_drop"]),
                    "p_out": float(STRESS_PROFILE["p_out"]),
                },
                "matrix": matrix(
                    STRESS_MATRIX["houses"], STRESS_MATRIX["trajectories"],
                    STRESS_MATRIX["rates_hz"], STRESS_MATRIX["seeds"]),
                "baseline": _strip_runs(stress_baseline),
                "variants": stress_variants,
            }
            variants_report = {
                "schema_version": SCHEMA_VERSION,
                "label": LABEL,
                "generator": GENERATOR,
                "baseline": _strip_runs(report),
                "variants": comparison,
                "stress": stress,
            }

        if args.update_baseline:
            write_json(args.baseline, report)
            write_json(args.variants_out, variants_report)
            write_text(args.summary,
                       summary_markdown(report, comparison, stress))
            print(f"baseline escrito en {args.baseline}")
            print(f"comparativa escrita en {args.variants_out}")
            print(f"resumen escrito en {args.summary}")
        else:
            write_json(args.out, report)
            if args.evaluate_variants and variants_report is not None:
                write_json(args.variants_out, variants_report)
                print(f"comparativa escrita en {args.variants_out}")
            write_text(args.summary,
                       summary_markdown(report, comparison, stress))
            print(f"informe escrito en {args.out}")
            print(f"resumen escrito en {args.summary}")
        # Tabla corta por consola (siempre con etiqueta SIMULADO)
        print(LABEL)
        print("%-14s %-7s %-9s %-9s %-8s %-8s" %
              ("variant", "fix", "rmse_xy", "rmse_z", "cep95", "zbias"))
        overall = report["overall"]
        print("%-14s %-7s %-9s %-9s %-8s %-8s" % (
            args.variant,
            _fmt(_mean_of(overall, "fix_rate"), 3),
            _fmt(_mean_of(overall, "rmse_xy_all"), 3),
            _fmt(_mean_of(overall, "rmse_z_all"), 3),
            _fmt(_mean_of(overall, "cep95_xy"), 3),
            _fmt(_mean_of(overall, "bias_z"), 3)))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"wind_tunnel_bench: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
