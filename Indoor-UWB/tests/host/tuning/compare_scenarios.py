#!/usr/bin/env python3
"""compare_scenarios.py - comparativa y afinado de estimadores alternativos
sobre el banco de escenarios de despliegue (tests/sim/scenario_bench.py).

Brecha 7 de docs/PRODUCTO_ESTADO.md: antes de decidir ningun filtro opcional
hace falta una comparativa reproducible de alternativas (EKF, GTSAM offline,
LazarilloKalman) contra el firmware actual EN LOS ESCENARIOS DE DESPLIEGUE,
no solo en el escenario generico de sim/evaluate_alternatives.py.

TODO [SIMULADO]: reutiliza los escenarios, geometrias, canales y semillas del
banco existente (sim/scenario_bench.py) sin modificarlo; las mismas lineas de
rangos que consume el firmware alimentan las alternativas. Nada de esto es
evidencia en hardware (ver docs/FIDELIDAD_TUNEL.md) y NINGUNA alternativa se
convierte en default: el firmware del tag no cambia.

Alternativas:
  firmware : pipeline host del sketch real (baseline; misma fila que
             scenario_bench.py, con su propia semantica de fix).
  ekf      : EKF posicion+velocidad (numpy; port de sim/evaluate_alternatives.py)
             sobre fixes Gauss-Newton de los rangos crudos.
  lkalman  : LazarilloKalman (C++, KALMAN<6,3>, mismo modelo y parametros que
             ekf) sobre los mismos fixes GN. Valida ademas que el port C++
             coincide con la referencia numpy.
  gtsam    : suavizado batch OFFLINE (modules/fusion_gtsam). Opcional: se
             salta si gtsam no esta instalado o si no se pasa --gtsam-python.
             Trayectoria limitada a --gtsam-max-cycles por coste (medido
             ~40 s/1200 ciclos en host).

Convencion de fix para las alternativas online: un ciclo es fix si el GN
sobre rangos crudos da solucion (>=4 anclas, RMS < 1 m, |p| < 50 m). Las
tres usan la misma mascara -> fix_rate identico a GN y errores comparables
entre filtros. Antes del primer fix el filtro emite (0,0,0) con fix=0, como
el firmware antes de su primer fix. La metrica es EXACTAMENTE la del banco
(scenario_bench.compute_metrics), incluido el warmup descartado.

Afinado (--tune): rejilla q_pos x q_vel x r_meas sobre ekf y lkalman con el
mismo criterio declarado: minimizar cep95_xy y desempatar por rmse_z. La
rejilla y el criterio son fijos y las semillas las del banco, asi que el
resultado es reproducible bit a bit en la misma maquina.

Uso:
  compare_scenarios.py --sketch <uwb_tag.ino> --workdir <dir>
      [--scenario S ...] [--tune] [--gtsam-python PY] [--gtsam-max-cycles N]
      [--out results/tuning_compare.json]
"""
import argparse, json, math, os, subprocess, sys
from pathlib import Path

import numpy as np

# Todas las rutas salen de __file__ resuelto, nunca del directorio de trabajo.
# Antes se usaba os.path.join(HERE, "..", ...) que, con __file__ relativo,
# dependia del cwd. Guardas explicitas: un checkout incompleto falla en voz alta.
HERE_PATH = Path(__file__).resolve().parent        # tests/host/tuning
ROOT_DIR = HERE_PATH.parents[2]                    # Indoor-UWB/
SIM_PATH = ROOT_DIR / "tests" / "sim"
LKALMAN_HDR_PATH = ROOT_DIR / "LazarilloKalman" / "src"
GTSAM_MOD_PATH = ROOT_DIR / "modules" / "fusion_gtsam"


def _require_path(path, what):
    if not Path(path).exists():
        raise RuntimeError("%s no encontrado: %s (checkout incompleto?)" % (what, path))
    return str(path)


HERE = str(HERE_PATH)
SIM = _require_path(SIM_PATH, "banco tests/sim")
sys.path.insert(0, SIM)

import scenario_bench as sb                       # noqa: E402
import evaluate_alternatives as ea                # noqa: E402
from dw3000_sim import RangeSim                   # noqa: E402

DT = ea.DT
DEFAULT_PARAMS = dict(q_pos=0.02, q_vel=2.0, r_meas=0.15 ** 2)
GRID = dict(q_pos=[0.005, 0.02, 0.08],
            q_vel=[0.5, 2.0, 8.0],
            r_meas=[0.05 ** 2, 0.15 ** 2, 0.30 ** 2])
LKALMAN_HDR = _require_path(LKALMAN_HDR_PATH, "LazarilloKalman/src")
LKALMAN_SRC = _require_path(HERE_PATH / "lkalman_runner.cpp", "lkalman_runner.cpp")
GTSAM_HELPER = _require_path(HERE_PATH / "gtsam_offline.py", "gtsam_offline.py")
GTSAM_MOD = _require_path(GTSAM_MOD_PATH, "modules/fusion_gtsam")


def parse_cycles(lines):
    """Las mismas lineas redondeadas que consume el firmware -> (d, s, r)."""
    cycles = []
    for ln in lines:
        f = ln.split(",")
        n = (len(f) - 1) // 3
        d = [float(x) for x in f[1:1 + n]]
        s = [float(x) for x in f[1 + n:1 + 2 * n]]
        r = [int(x) for x in f[1 + 2 * n:1 + 3 * n]]
        cycles.append((d, s, r))
    return cycles


def gn_fixes(anchors, cycles):
    """Fix GN por ciclo (o None) y mascara de fix, sobre rangos crudos."""
    fixes, mask = [], []
    for d, s, r in cycles:
        idx = [i for i in range(len(d)) if r[i]]
        p = ea.solve_gn(anchors, d, idx) if len(idx) >= 4 else None
        fixes.append(p)
        mask.append(p is not None)
    return fixes, mask


def run_ekf(fixes, params):
    f = ea.EKF()
    f.q_pos, f.q_vel, f.r_meas = params["q_pos"], params["q_vel"], params["r_meas"]
    out = []
    for p in fixes:
        est = f.step(None if p is None else np.array(p, dtype=float))
        out.append((0.0, 0.0, 0.0) if est is None else tuple(float(v) for v in est))
    return out


def build_lkalman(workdir):
    binary = os.path.join(workdir, "lkalman_runner")
    subprocess.run(["g++", "-O2", "-std=c++11", "-I", LKALMAN_HDR,
                    LKALMAN_SRC, "-o", binary], check=True)
    return binary


def run_lkalman(binary, fixes, params):
    lines = []
    for p in fixes:
        lines.append("N" if p is None else "F %.9f %.9f %.9f" % (p[0], p[1], p[2]))
    proc = subprocess.run([binary, "%.9g" % params["q_pos"], "%.9g" % params["q_vel"],
                           "%.9g" % params["r_meas"]],
                          input="\n".join(lines) + "\n", capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("lkalman_runner rc=%d: %s" % (proc.returncode, proc.stderr[:400]))
    out = []
    for ln in proc.stdout.strip().split("\n"):
        x, y, z, _init = ln.split()
        out.append((float(x), float(y), float(z)))
    return out


def run_gtsam(python_exe, anchors, cycles, fixes, max_cycles, workdir):
    """Devuelve (est, t_solve, n_usados) o None si gtsam no esta disponible."""
    inp = os.path.join(workdir, "gtsam_in.json")
    outp = os.path.join(workdir, "gtsam_out.json")
    n = min(max_cycles, len(cycles))
    json.dump(dict(anchors=[list(a) for a in anchors],
                   cycles=[[list(c[0]), list(c[1]), list(c[2])] for c in cycles[:n]],
                   init=[None if p is None else list(p) for p in fixes[:n]],
                   gtsam_mod=GTSAM_MOD),
              open(inp, "w"))
    proc = subprocess.run([python_exe, GTSAM_HELPER, inp, outp],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    res = json.load(open(outp))
    return res["est"], res["t_solve"], n


def metrics_of(truth, est, mask, speed_seg):
    out = [(e[0], e[1], e[2], 1 if m else 0, 0, 0) for e, m in zip(est, mask)]
    return sb.compute_metrics(truth, out, speed_seg=speed_seg)


def tune_scenario(name, anchors, fixes, mask, truth, speed_seg, lk_binary, log):
    """Rejilla fija; criterio: min cep95_xy, desempate rmse_z."""
    best = {}
    rows = []
    for q_pos in GRID["q_pos"]:
        for q_vel in GRID["q_vel"]:
            for r_meas in GRID["r_meas"]:
                params = dict(q_pos=q_pos, q_vel=q_vel, r_meas=r_meas)
                est = run_ekf(fixes, params)
                m = metrics_of(truth, est, mask, speed_seg)
                rows.append(dict(params=params, metrics=m))
    def key(row):
        m = row["metrics"]
        return (m["cep95_xy"] if m["cep95_xy"] is not None else 9.99,
                m["rmse_z"] if m["rmse_z"] is not None else 9.99)
    rows.sort(key=key)
    best["ekf"] = rows[0]
    # lkalman con los parametros ganadores de ekf (mismo modelo): el port C++
    # se valida contra ekf en el test; afinar dos rejillas no aporta.
    p = rows[0]["params"]
    best["lkalman"] = dict(params=p,
                           metrics=metrics_of(truth, run_lkalman(lk_binary, fixes, p),
                                              mask, speed_seg))
    best["grid"] = rows
    log("  tune %s: mejor ekf q_pos=%g q_vel=%g r_meas=%g -> cep95=%.3f rmse_z=%.3f"
        % (name, p["q_pos"], p["q_vel"], p["r_meas"],
           rows[0]["metrics"]["cep95_xy"], rows[0]["metrics"]["rmse_z"]))
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--scenario", action="append", choices=list(sb.SCENARIOS))
    ap.add_argument("--tune", action="store_true", help="rejilla de afinado (mas lento)")
    ap.add_argument("--gtsam-python", default=None,
                    help="python con gtsam instalado (opcional; sin el, gtsam se salta)")
    ap.add_argument("--gtsam-max-cycles", type=int, default=2400)
    ap.add_argument("--out", default=os.path.join(HERE, "results", "tuning_compare.json"))
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    names = a.scenario or list(sb.SCENARIOS)
    built, lk_binary = {}, None

    report = {"version": 1, "generator": "tests/host/tuning/compare_scenarios.py",
              "aviso": "SIMULADO: mismas lineas de rangos del banco scenario_bench "
                       "(semillas fijas); no es evidencia en hardware y ninguna "
                       "alternativa es default del firmware",
              "fix_alternativas": "fix = GN sobre rangos crudos (>=4 anclas, RMS<1 m)",
              "params_default": DEFAULT_PARAMS,
              "tuning": {"grid": GRID, "criterio": "min cep95_xy, desempate rmse_z"},
              "scenarios": {}}

    print("%-14s %-9s %-5s %-6s %-24s %-7s %s"
          % ("escenario", "estimador", "fix", "CEP95", "RMSE(x,y,z)", "p95_3d", "nota"))
    for name in names:
        sc = sb.SCENARIOS[name]
        g = sc["geom"]
        if g not in built:
            built[g] = sb.build_pipeline(a.sketch, sb.GEOMS[g], a.workdir, g)
        ch = sb.CHANNELS[sc["channel"]]
        sim = RangeSim(sb.GEOMS[g], seed=sc["seed"], **ch)
        lines, truth = sb.gen_lines(sc, sim)
        cycles = parse_cycles(lines)
        anchors = sb.GEOMS[g]
        speed_seg = sc.get("speed_seg", False)

        out_firm = sb.run_pipe(built[g], lines)
        m_firm = sb.compute_metrics(truth, out_firm, speed_seg=speed_seg)

        fixes, mask = gn_fixes(anchors, cycles)
        entry = {"firmware": m_firm}

        if a.tune:
            if lk_binary is None:
                lk_binary = build_lkalman(a.workdir)
            best = tune_scenario(name, anchors, fixes, mask, truth, speed_seg,
                                 lk_binary, print)
            entry["ekf"] = best["ekf"]["metrics"]
            entry["ekf_params"] = best["ekf"]["params"]
            entry["lkalman"] = best["lkalman"]["metrics"]
            entry["lkalman_params"] = best["lkalman"]["params"]
            entry["ekf_grid"] = best["grid"]
            p_ekf, p_lk = best["ekf"]["params"], best["lkalman"]["params"]
        else:
            p_ekf = p_lk = DEFAULT_PARAMS
            entry["ekf"] = metrics_of(truth, run_ekf(fixes, p_ekf), mask, speed_seg)
            if lk_binary is None:
                lk_binary = build_lkalman(a.workdir)
            entry["lkalman"] = metrics_of(truth, run_lkalman(lk_binary, fixes, p_lk),
                                          mask, speed_seg)

        note_g = "omitido"
        if a.gtsam_python:
            res = run_gtsam(a.gtsam_python, anchors, cycles, fixes,
                            a.gtsam_max_cycles, a.workdir)
            if res is None:
                note_g = "gtsam no disponible en %s" % a.gtsam_python
            else:
                est, t_solve, n = res
                m_g = metrics_of(truth[:n], [tuple(e) for e in est], mask[:n], speed_seg)
                m_g["n_ciclos"] = n
                m_g["t_solve_s"] = round(t_solve, 2)
                entry["gtsam"] = m_g
                note_g = "n=%d, %.1f s" % (n, t_solve)
        entry["gtsam_nota"] = note_g
        report["scenarios"][name] = entry

        rows = [("firmware", m_firm, ""),
                ("ekf", entry["ekf"], "q=%.3g/%.3g r=%.3g" % (p_ekf["q_pos"], p_ekf["q_vel"], p_ekf["r_meas"])),
                ("lkalman", entry["lkalman"], "mismos params que ekf"),
                ("gtsam", entry.get("gtsam"), note_g)]
        for est_name, m, note in rows:
            if m is None:
                print("%-14s %-9s %-5s %-6s %-24s %-7s %s" % (name, est_name, "-", "-", "-", "-", note))
                continue
            print("%-14s %-9s %-5.2f %-6.3f %-24s %-7.3f %s"
                  % (name, est_name, m["fix_rate"], m["cep95_xy"] or 9.99,
                     "(%.3f, %.3f, %.3f)" % (m["rmse_x"], m["rmse_y"], m["rmse_z"]),
                     m["p95_3d"] or 9.99, note))

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print("\ninforme: %s" % os.path.relpath(a.out))


if __name__ == "__main__":
    main()
