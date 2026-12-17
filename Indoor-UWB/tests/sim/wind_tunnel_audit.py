#!/usr/bin/env python3
"""wind_tunnel_audit.py - auditoria de huecos del tunel UWB (SIMULADO).

Mide, con las tres casas sinteticas CC0 y el solver LS de ``wind_tunnel.py``,
los huecos que el banco actual no reporta de forma explicita:

  - re-adquisicion tras un hueco total de enlaces (burst de 2 s);
  - perdida de las anclas bajas (geometria/altura de z);
  - ancla baja ausente de forma permanente;
  - cola de error z, sesgo z, outliers xy y asentamiento de caida;
  - dilucion vertical (DOP z) de la geometria usada en cada fix.

Perfiles de canal declarados (no medidos en una vivienda):

  nominal  sigma_los=0.10 m, p_nlos=0.08, p_drop=0.03, p_out=0.01
  stress   sigma_los=0.10 m, p_nlos=0.30, p_drop=0.08, p_out=0.05

Escenarios de hueco:

  none         sin huecos inyectados (solo los del canal)
  burst_all    todos los enlaces sin respuesta durante ventanas de 2 s
  burst_low    una ancla baja (z<=0.8 m) cae en cada ventana, alternando
  low_missing  una ancla baja muere de forma permanente

ETIQUETA: SIMULADO. Usa casas sinteticas, ``RangeSim`` y el solver LS; no
ejecuta el firmware, no modela TDMA, SPI, radio, antena ni placa, y no tiene
verdad externa. Un resultado mejor aqui no demuestra mejora en hardware.

Los solvers robustos, variantes de geometria y el baseline por pisos se
evaluan en la rama/PR ``audit/uwb-windtunnel`` (PR #207); este modulo no los
duplica ni modifica ``wind_tunnel.py``.

Uso:
  python Indoor-UWB/tests/sim/wind_tunnel_audit.py
  python Indoor-UWB/tests/sim/wind_tunnel_audit.py --quick
  python Indoor-UWB/tests/sim/wind_tunnel_audit.py --out r.json --summary r.md
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import wind_tunnel as wt
from dw3000_sim import RangeSim

SCHEMA_VERSION = 1
LABEL = ("SIMULADO (SIMULATED): casas sinteticas + RangeSim + solver LS; "
         "no es firmware, ni placa, ni vivienda real, ni verdad externa")
GENERATOR = "Indoor-UWB/tests/sim/wind_tunnel_audit.py"
RESULTS_DIR = os.path.normpath(os.path.join(HERE, "..", "results"))
REPORT_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_audit.json")
SUMMARY_PATH = os.path.join(RESULTS_DIR, "wind_tunnel_audit.md")

HOUSE_NAMES = ("es_t2_65", "es_t2_78", "es_t3_88")
TRAJECTORIES = ("static", "walk", "fall")
RATES_HZ = (5.0,)
SEEDS = (11, 22, 33)
DURATION_BY_TRAJECTORY = {"static": 30.0, "walk": 30.0, "fall": 12.0}

PROFILES = {
    "nominal": {
        "sigma_los": 0.10, "p_nlos": 0.08, "nlos_bias": (0.10, 0.50),
        "sigma_nlos": 0.15, "p_drop": 0.03, "p_out": 0.01,
    },
    "stress": {
        "sigma_los": 0.10, "p_nlos": 0.30, "nlos_bias": (0.10, 0.50),
        "sigma_nlos": 0.15, "p_drop": 0.08, "p_out": 0.05,
    },
}
OUTAGES = ("none", "burst_all", "burst_low", "low_missing")

LOW_Z_M = 0.8
LOW_TAG_Z_M = 0.5
OUTLIER_XY_1M = 1.0
OUTLIER_XY_2M = 2.0
SETTLE_Z_TOL_M = 0.25
BURST_SECONDS = 2.0
MIN_GAP_SAMPLES = 3
REACQ_WINDOW_S = 5.0

METRIC_KEYS = (
    "n_samples", "n_fixes", "fix_rate", "tff_s",
    "rmse_xy", "rmse_xy_all", "rmse_z", "rmse_z_all",
    "cep95_xy", "cep95_3d", "bias_z", "p95_abs_z",
    "lowz_absz_p95", "outlier_frac_xy_gt_1m",
    "outlier_frac_xy_gt_1m_all", "outlier_frac_xy_gt_2m",
    "mean_anchors_used", "dop_z_mean", "dop_z_p95", "dop_z_gt2_frac",
    "z_abs_err_dop_gt2_p95", "fall_settle_s", "reacq_p95_s", "reacq_mean_s",
    "gap_total_p95_s", "burst_recovered_frac",
    "first_fix_after_burst_xy_mean", "first_fix_after_burst_z_mean",
    "gap_p95_s",
)


def layout_path(house_name):
    return os.path.join(HERE, "houses", "layouts", house_name + ".json")


def load_house(house_name):
    return wt.load_house(layout_path(house_name))


def matrix(houses=HOUSE_NAMES, trajectories=TRAJECTORIES,
           rates_hz=RATES_HZ, seeds=SEEDS, profiles=tuple(PROFILES),
           outages=OUTAGES):
    return {
        "houses": list(houses),
        "trajectories": list(trajectories),
        "rates_hz": [float(r) for r in rates_hz],
        "seeds": [int(s) for s in seeds],
        "profiles": list(profiles),
        "outages": list(outages),
        "duration_s": {k: float(DURATION_BY_TRAJECTORY[k])
                       for k in trajectories},
        "tier": "SIL (wind_tunnel.py + dw3000_sim.py)",
        "single_tag": True,
    }


def burst_windows(duration_s):
    """Ventanas declaradas de 2 s, una al 25% y otra al 60% de la duracion."""
    windows = []
    for frac in (0.25, 0.60):
        start = round(float(frac * duration_s), 3)
        end = round(min(float(duration_s), start + BURST_SECONDS), 3)
        if start < end - 1e-9:
            windows.append((start, end))
    return windows


def _low_anchor_indices(house):
    return [i for i, anchor in enumerate(house["anchors"])
            if float(anchor[2]) <= LOW_Z_M]


def _vertical_dop(anchors, position, indices):
    """sqrt((H'H)^-1[z,z]) de la geometria usada; None si no es calculable."""
    idx = np.asarray(list(indices), dtype=int)
    if idx.size < 4:
        return None
    used = np.asarray(anchors, dtype=float)[idx]
    diff = np.asarray(position, dtype=float).reshape(3)[None, :] - used
    dist = np.linalg.norm(diff, axis=1)
    if np.any(dist < 1e-6):
        return None
    h = diff / dist[:, None]
    try:
        cov = np.linalg.inv(h.T @ h)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(cov)):
        return None
    var_z = float(cov[2, 2])
    if not math.isfinite(var_z) or var_z <= 0.0:
        return None
    return math.sqrt(var_z)


def _window_index(t_s, windows):
    for index, (start, end) in enumerate(windows):
        if start <= t_s < end:
            return index
    return None


def _gap_runs(flags):
    runs = []
    current = 0
    for fixed in flags:
        if fixed:
            if current:
                runs.append(current)
            current = 0
        else:
            current += 1
    if current:
        runs.append(current)
    return [run for run in runs if run >= MIN_GAP_SAMPLES]


def _percentile(values, q):
    clean = [float(v) for v in values if v is not None and math.isfinite(v)]
    if not clean:
        return None
    return float(np.percentile(np.asarray(clean, float), q))


def _mean(values):
    clean = [float(v) for v in values if v is not None and math.isfinite(v)]
    if not clean:
        return None
    return float(np.mean(clean))


def _rmse(values):
    clean = [float(v) for v in values if v is not None and math.isfinite(v)]
    if not clean:
        return None
    return float(math.sqrt(sum(v * v for v in clean) / len(clean)))


def _safe_ratio(numerator, denominator):
    if not denominator:
        return None
    return float(numerator) / float(denominator)


def run_case(house_name, trajectory_kind, rate_hz, seed, profile_name,
             outage_name):
    """Ejecuta un caso declarado y devuelve metricas + muestra resumida."""
    if profile_name not in PROFILES:
        raise ValueError(f"perfil desconocido: {profile_name!r}")
    if outage_name not in OUTAGES:
        raise ValueError(f"hueco desconocido: {outage_name!r}")
    house = load_house(house_name)
    anchors = np.asarray(house["anchors"], dtype=float)
    low_indices = _low_anchor_indices(house)
    if outage_name in ("burst_low", "low_missing") and not low_indices:
        raise ValueError(f"{house_name} no tiene anclas bajas (z<={LOW_Z_M})")
    dead = frozenset()
    if outage_name == "low_missing":
        dead = frozenset({low_indices[-1]})

    duration_s = DURATION_BY_TRAJECTORY[trajectory_kind]
    trajectory = wt.generate_trajectory(
        house, kind=trajectory_kind, duration=duration_s,
        rate_hz=float(rate_hz))
    windows = (burst_windows(duration_s)
               if outage_name in ("burst_all", "burst_low") else [])
    channel = dict(PROFILES[profile_name])
    sim = RangeSim(house["anchors"], seed=int(seed), dead=dead, **channel)

    truth = trajectory.positions
    n_samples = truth.shape[0]
    dt = 1.0 / float(rate_hz)
    estimates = np.zeros_like(truth)
    fixed_flags = [False] * n_samples
    used_counts = [0] * n_samples
    dop_values = [None] * n_samples
    last = wt._default_prior(house).copy()

    for k in range(n_samples):
        px, py, pz = truth[k]
        measured, _rssi, responded = sim.cycle(px, py, pz)
        responded = list(responded)
        window_index = _window_index(k * dt, windows)
        if window_index is not None:
            if outage_name == "burst_all":
                for i in range(len(responded)):
                    responded[i] = 0
            elif outage_name == "burst_low":
                drop = low_indices[window_index % len(low_indices)]
                responded[drop] = 0
        valid = [bool(responded[i]) and math.isfinite(measured[i])
                 and measured[i] > 0.0 for i in range(len(anchors))]
        solution, fixed, n_used = wt.solve_position(
            anchors, measured, valid, last, bounds=house["bounds"],
            ceiling_m=house["ceiling_m"])
        if fixed:
            last = solution.copy()
            estimates[k] = solution
            indices = [i for i, ok in enumerate(valid) if ok]
            dop_values[k] = _vertical_dop(anchors, solution, indices)
        else:
            estimates[k] = last
        fixed_flags[k] = bool(fixed)
        # Match run_seed: a retained prior is not an accepted fix.
        used_counts[k] = int(n_used) if fixed else 0

    err = estimates - truth
    exy = np.hypot(err[:, 0], err[:, 1])
    ez = err[:, 2]
    fixed_mask = np.asarray(fixed_flags, dtype=bool)
    n_fixes = int(np.sum(fixed_mask))
    low_mask = fixed_mask & (truth[:, 2] < LOW_TAG_Z_M)
    dop_clean = [v for v in dop_values
                 if v is not None and math.isfinite(v)]
    dop_gt2 = [abs(ez[k]) for k in range(n_samples)
               if fixed_flags[k] and dop_values[k] is not None
               and dop_values[k] > 2.0]

    fall_settle = None
    if trajectory_kind == "fall":
        start = min(1.0, max(0.0, duration_s * 0.1))
        fall_end = start + wt.FALL_SECONDS
        first_index = int(math.ceil(fall_end / dt - 1e-9))
        for k in range(first_index, n_samples):
            if fixed_flags[k] and abs(float(ez[k])) <= SETTLE_Z_TOL_M:
                fall_settle = float(k * dt - fall_end)
                break

    first_fix = next((k for k, fixed in enumerate(fixed_flags) if fixed),
                     None)
    tff_s = (first_fix * dt) if first_fix is not None else None

    reacq_latencies = []
    gap_latencies = []
    first_fix_xy = []
    first_fix_z = []
    burst_recovered = 0
    for index, (start, end) in enumerate(windows):
        first_sample = int(math.ceil(end / dt - 1e-9))
        burst_start = int(math.ceil(start / dt - 1e-9))
        limit = min(n_samples, first_sample
                    + int(math.ceil(REACQ_WINDOW_S / dt)) + 1)
        if index + 1 < len(windows):
            # El siguiente corte cierra esta busqueda, incluso si solo cae
            # un ancla. Un mismo fix no puede recuperar ambas ventanas.
            next_start = windows[index + 1][0]
            limit = min(limit, int(math.ceil(next_start / dt - 1e-9)))
        next_fix = next((k for k in range(first_sample, limit)
                         if fixed_flags[k]), None)
        if next_fix is not None:
            burst_recovered += 1
            reacq_latencies.append(float((next_fix - first_sample) * dt))
            gap_latencies.append(float((next_fix - burst_start) * dt))
            first_fix_xy.append(float(exy[next_fix]))
            first_fix_z.append(float(abs(ez[next_fix])))

    gap_runs = _gap_runs(fixed_flags)
    metrics = {
        "n_samples": int(n_samples),
        "n_fixes": n_fixes,
        "fix_rate": _safe_ratio(n_fixes, n_samples),
        "tff_s": tff_s,
        "rmse_xy": _rmse(exy[fixed_mask]),
        "rmse_xy_all": _rmse(exy),
        "rmse_z": _rmse(ez[fixed_mask]),
        "rmse_z_all": _rmse(ez),
        "cep95_xy": _percentile(exy[fixed_mask], 95.0),
        "cep95_3d": _percentile(
            np.sqrt(exy[fixed_mask] ** 2 + ez[fixed_mask] ** 2), 95.0),
        "bias_z": _mean(ez[fixed_mask]),
        "p95_abs_z": _percentile(np.abs(ez[fixed_mask]), 95.0),
        "lowz_absz_p95": _percentile(np.abs(ez[low_mask]), 95.0),
        "outlier_frac_xy_gt_1m": _safe_ratio(
            int(np.sum(exy[fixed_mask] > OUTLIER_XY_1M)), n_fixes),
        "outlier_frac_xy_gt_1m_all": _safe_ratio(
            int(np.sum(exy > OUTLIER_XY_1M)), n_samples),
        "outlier_frac_xy_gt_2m": _safe_ratio(
            int(np.sum(exy[fixed_mask] > OUTLIER_XY_2M)), n_fixes),
        "mean_anchors_used": _mean(used_counts),
        "dop_z_mean": _mean(dop_clean),
        "dop_z_p95": _percentile(dop_clean, 95.0),
        "dop_z_gt2_frac": _safe_ratio(
            int(sum(1 for v in dop_clean if v > 2.0)), len(dop_clean)),
        "z_abs_err_dop_gt2_p95": _percentile(dop_gt2, 95.0),
        "fall_settle_s": fall_settle,
        "reacq_p95_s": _percentile(reacq_latencies, 95.0),
        "reacq_mean_s": _mean(reacq_latencies),
        "gap_total_p95_s": _percentile(gap_latencies, 95.0),
        "burst_recovered_frac": _safe_ratio(burst_recovered, len(windows)),
        "first_fix_after_burst_xy_mean": _mean(first_fix_xy),
        "first_fix_after_burst_z_mean": _mean(first_fix_z),
        "gap_p95_s": _percentile([run * dt for run in gap_runs], 95.0),
    }
    for key, value in metrics.items():
        if value is not None and not math.isfinite(float(value)):
            raise RuntimeError(f"metrica no finita: {key}={value!r}")
    return {
        "house": house_name,
        "trajectory": trajectory_kind,
        "rate_hz": float(rate_hz),
        "seed": int(seed),
        "profile": profile_name,
        "outage": outage_name,
        "num_anchors": len(anchors),
        "num_low_anchors": len(low_indices),
        "dead": sorted(int(i) for i in dead),
        "burst_windows_s": [[float(a), float(b)] for a, b in windows],
        "metrics": metrics,
    }


def _mean_std(values):
    clean = [float(v) for v in values if v is not None and math.isfinite(v)]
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
        cell = {
            "n_runs": len(items),
            "n_seeds": len({run["seed"] for run in items}),
        }
        for metric in METRIC_KEYS:
            cell[metric] = _mean_std(
                [run["metrics"].get(metric) for run in items])
        out[key] = cell
    return out


def run_matrix(houses=HOUSE_NAMES, trajectories=TRAJECTORIES,
               rates_hz=RATES_HZ, seeds=SEEDS,
               profiles=tuple(PROFILES), outages=OUTAGES):
    runs = []
    for house in houses:
        for trajectory in trajectories:
            for rate in rates_hz:
                for seed in seeds:
                    for profile in profiles:
                        for outage in outages:
                            runs.append(run_case(
                                house, trajectory, rate, seed,
                                profile, outage))
    return {
        "schema_version": SCHEMA_VERSION,
        "label": LABEL,
        "generator": GENERATOR,
        "matrix": matrix(houses, trajectories, rates_hz, seeds,
                         profiles, outages),
        "profiles": {
            name: {
                "sigma_los": float(p["sigma_los"]),
                "p_nlos": float(p["p_nlos"]),
                "nlos_bias": [float(v) for v in p["nlos_bias"]],
                "sigma_nlos": float(p["sigma_nlos"]),
                "p_drop": float(p["p_drop"]),
                "p_out": float(p["p_out"]),
            }
            for name, p in PROFILES.items()
        },
        "burst_seconds": float(BURST_SECONDS),
        "bursts_by_trajectory": {
            trajectory: [
                [float(a), float(b)] for a, b in
                burst_windows(DURATION_BY_TRAJECTORY[trajectory])
            ]
            for trajectory in trajectories
        },
        "runs": runs,
        "by_profile_outage": _aggregate(
            runs, ("profile", "outage")),
        "by_house": _aggregate(runs, ("house",)),
        "by_trajectory": _aggregate(runs, ("trajectory",)),
        "overall": _aggregate(runs, ())[""],
    }


def _fmt(value, digits=3):
    if value is None:
        return "n/d"
    return f"{float(value):.{digits}f}"


def _mean_of(group, key):
    value = group.get(key)
    if isinstance(value, dict):
        return value.get("mean")
    return value


def _row(label, group):
    return (f"| {label} | {_fmt(_mean_of(group, 'fix_rate'))} | "
            f"{_fmt(_mean_of(group, 'rmse_xy_all'))} | "
            f"{_fmt(_mean_of(group, 'rmse_z_all'))} | "
            f"{_fmt(_mean_of(group, 'cep95_xy'))} | "
            f"{_fmt(_mean_of(group, 'bias_z'))} | "
            f"{_fmt(_mean_of(group, 'p95_abs_z'))} | "
            f"{_fmt(_mean_of(group, 'outlier_frac_xy_gt_1m'))} | "
            f"{_fmt(_mean_of(group, 'gap_total_p95_s'))} | "
            f"{_fmt(_mean_of(group, 'dop_z_p95'))} | "
            f"{_fmt(_mean_of(group, 'fall_settle_s'))} |")


def summary_markdown(report):
    lines = [
        "# Auditoria de huecos del tunel UWB (SIMULADO)",
        "",
        f"> **{report['label']}**",
        "",
        f"Generado por `{report['generator']}`. Casas sinteticas CC0, canal "
        "`RangeSim` y solver LS; no hay firmware, TDMA, radio, placa ni "
        "verdad externa.",
        "",
        "## Matriz",
        "",
        f"- Casas: {', '.join(report['matrix']['houses'])}",
        f"- Trayectorias: {', '.join(report['matrix']['trajectories'])}",
        f"- Tasa: {', '.join(str(r) for r in report['matrix']['rates_hz'])} Hz",
        f"- Semillas: {', '.join(str(s) for s in report['matrix']['seeds'])}",
        f"- Perfiles: {', '.join(report['matrix']['profiles'])}",
        f"- Huecos: {', '.join(report['matrix']['outages'])}",
        f"- Ventanas de hueco total por trayectoria (s): "
        f"{report['bursts_by_trajectory']}",
        "",
        "## Resultados por perfil y hueco",
        "",
        "| perfil/hueco | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | "
        "bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for profile in report["matrix"]["profiles"]:
        for outage in report["matrix"]["outages"]:
            key = f"{profile}/{outage}"
            lines.append(_row(key, report["by_profile_outage"][key]))

    lines.extend([
        "",
        "## Por trayectoria (todos los perfiles y huecos)",
        "",
        "| trayectoria | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | "
        "bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ])
    for trajectory in report["matrix"]["trajectories"]:
        lines.append(_row(trajectory, report["by_trajectory"][trajectory]))

    lines.extend([
        "",
        "## Por casa (todos los perfiles y huecos)",
        "",
        "| casa | fix | RMSE xy(all) | RMSE z(all) | CEP95 xy | "
        "bias z | p95 |z| | outs>1m | hueco p95 | DOPz p95 | settle |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ])
    for house in report["matrix"]["houses"]:
        lines.append(_row(house, report["by_house"][house]))

    lines.extend([
        "",
        "## Limites",
        "",
        "- Todo es SIMULADO: no hay SPI, radio, antena, firmware, placas ni "
        "capturas nuevas.",
        "- Un solo tag por ejecucion; no se modela TDMA ni colisiones. La "
        "capacidad multi-tag se mide en `tests/host/emu` (requiere g++).",
        "- `dw3000_sim` no traza paredes ni muebles; el NLOS y los huecos son "
        "parametros declarados, no medidas de una vivienda.",
        "- Las casas son tipologias sinteticas, no planos reales.",
        "- La re-adquisicion cuenta ciclos desde la primera muestra tras "
        "cada ventana de 2 s. El siguiente corte cierra la busqueda anterior. "
        "No equivale a latencia de radio ni a jitter real.",
        "- Sin verdad externa (mocap/vision/cinta) no hay validacion de "
        "exactitud en hardware.",
        "",
    ])
    return "\n".join(lines)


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


def build_parser():
    parser = argparse.ArgumentParser(
        description="Auditoria de huecos del tunel UWB (SIMULADO)")
    parser.add_argument("--quick", action="store_true",
                        help="matriz reducida (1 casa, 2 trayectorias, "
                             "2 semillas)")
    parser.add_argument("--out", default=REPORT_PATH)
    parser.add_argument("--summary", default=SUMMARY_PATH)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    selection = {}
    if args.quick:
        selection = dict(houses=("es_t2_65",),
                         trajectories=("static", "walk"),
                         seeds=(11, 22))
    try:
        report = run_matrix(**selection)
        write_json(args.out, report)
        write_text(args.summary, summary_markdown(report))
        print(f"informe escrito en {args.out}")
        print(f"resumen escrito en {args.summary}")
        print(LABEL)
        print("%-22s %-7s %-9s %-9s %-8s" %
              ("perfil/hueco", "fix", "rmse_xy", "rmse_z", "hueco_p95"))
        for profile in report["matrix"]["profiles"]:
            for outage in report["matrix"]["outages"]:
                group = report["by_profile_outage"][f"{profile}/{outage}"]
                print("%-22s %-7s %-9s %-9s %-8s" % (
                    f"{profile}/{outage}",
                    _fmt(_mean_of(group, "fix_rate")),
                    _fmt(_mean_of(group, "rmse_xy_all")),
                    _fmt(_mean_of(group, "rmse_z_all")),
                    _fmt(_mean_of(group, "gap_total_p95_s"))))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"wind_tunnel_audit: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
