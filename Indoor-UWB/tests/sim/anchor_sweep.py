#!/usr/bin/env python3
"""anchor_sweep.py - barrido de numero de anchors (4..12) x estrategia de altura
para encontrar el sweet spot coste/precision, con el modelo REALISTA calibrado
con los CSV (sigma~0.06, sesgo por anchor +-0.15 m, outliers 1%, NLOS 10%,
dropout 2%) y ejecutando el codigo REAL del firmware (un binario por config,
con NUM_ANCHORS y anchorsPos modificados en una copia del sketch).

Mide sobre una rejilla de 9 posiciones (z=1.2 m), 300 ciclos por posicion:
RMSE x/y/z, CEP95, fix_rate. El objetivo declarado: z fiable, no solo 2D.

Uso: anchor_sweep.py --sketch <uwb_tag.ino> --workdir <dir> [--cycles N]
"""
import argparse
import math
import os
import re
import subprocess

import numpy as np

from dw3000_sim import RangeSim

DT_MS = 33
WARMUP = 100
ROOM_X, ROOM_Y = 10.6, 6.35

GRID = [(x, y, 1.2) for x in (1.5, 5.3, 9.0) for y in (1.5, 3.2, 5.0)]

# Modelo realista calibrado con uwb_positions_20251125_124316.csv:
# sigma_anchor ~0.045-0.075, bias diferencial +-0.19, p_out ~0.01
CAL = dict(sigma_los=0.06, p_nlos=0.10, p_out=0.01, p_drop=0.02)


def perimeter_positions(n):
    """n puntos equiespaciados en el perimetro de la sala (empieza en esquina)."""
    per = 2 * (ROOM_X + ROOM_Y)
    pts = []
    for k in range(n):
        s = per * k / n
        if s < ROOM_X:
            pts.append((s, 0.0))
        elif s < ROOM_X + ROOM_Y:
            pts.append((ROOM_X, s - ROOM_X))
        elif s < 2 * ROOM_X + ROOM_Y:
            pts.append((ROOM_X - (s - ROOM_X - ROOM_Y), ROOM_Y))
        else:
            pts.append((0.0, ROOM_Y - (s - 2 * ROOM_X - ROOM_Y)))
    return pts


def make_layout(n, strategy):
    pts = perimeter_positions(n)
    if strategy == "bajo0.8":
        zs = [0.8] * n
    elif strategy == "alto2.2":
        zs = [2.2] * n
    elif strategy == "alt_0.8_1.8":
        zs = [0.8 if k % 2 == 0 else 1.8 for k in range(n)]
    elif strategy == "alt_0.1_2.5":
        zs = [0.1 if k % 2 == 0 else 2.5 for k in range(n)]
    else:
        raise ValueError(strategy)
    return [(pts[k][0], pts[k][1], zs[k]) for k in range(n)]


def patch_sketch(sketch_src, anchors, out_path):
    n = len(anchors)
    src = re.sub(r"#define NUM_ANCHORS \d+", f"#define NUM_ANCHORS {n}", sketch_src)
    src = re.sub(r"int ID_PONG\[NUM_ANCHORS\] = \{[^}]*\};",
                 "int ID_PONG[NUM_ANCHORS] = {" + ", ".join(str(i+1) for i in range(n)) + "};",
                 sketch_src and src)
    block = "const float anchorsPos[NUM_ANCHORS][3] = {\n"
    block += ",\n".join(f"  {{{a[0]:.2f}, {a[1]:.2f}, {a[2]:.2f}}}" for a in anchors)
    block += "\n};"
    src = re.sub(r"const float anchorsPos\[NUM_ANCHORS\]\[3\] = \{.*?\};", block, src, flags=re.S)
    src = re.sub(r"bool anchor_is_active\[NUM_ANCHORS\] = \{[^}]*\};",
                 "bool anchor_is_active[NUM_ANCHORS] = {" + ", ".join(["true"]*n) + "};", src)
    open(out_path, "w").write(src)


ADAPT_PREFIX = (
    'static float* ones64() { static float q[64]; static bool init = false;'
    ' if (!init) { for (int i = 0; i < 64; i++) q[i] = 1.0f; init = true; } return q; }\n'
)

GENERIC_RUN = r'''
int run_mode() {
  std::string line;
  unsigned long now = 0;
  reset_state(); reset_skip_state();
  while (std::getline(std::cin, line)) {
    if (line.empty()) continue;
    if (line == "RESET") { reset_state(); reset_skip_state(); now = 0; printf("RESET_OK\n"); continue; }
    for (char& c : line) if (c == ',') c = ' ';
    std::istringstream iss(line);
    unsigned long dt = 0; iss >> dt;
    std::vector<float> vals(2 * NUM_ANCHORS); std::vector<int> resp(NUM_ANCHORS);
    for (int i = 0; i < 2 * NUM_ANCHORS; i++) iss >> vals[i];
    for (int i = 0; i < NUM_ANCHORS; i++) iss >> resp[i];
    now += dt;
    CycleOut o = run_cycle(vals.data(), vals.data() + NUM_ANCHORS, resp.data(), now);
    printf("%.6f,%.6f,%.6f,%d,%d,%.6f,%.6f,%.6f,%d\n",
           o.x, o.y, o.z, o.fix_valid ? 1 : 0, o.z_clamped ? 1 : 0,
           o.sigma[0], o.sigma[1], o.sigma[2], o.n_resp);
  }
  return 0;
}
'''


def adapt_pipeline(here, workdir):
    # pipeline.cpp es de la era WLSQ 6-arg; se adapta al core actual (8-arg
    # + quality) sin tocar el archivo: quality=1.0 (sin ponderacion NLOS, como
    # el sweep original) + refinamiento GN como el firmware actual.
    src = open(os.path.join(here, "..", "host", "pipeline.cpp")).read()
    src = ADAPT_PREFIX + "#include <sstream>\n" + src
    # run_mode generico: 1 + 3*NUM_ANCHORS campos por linea (el original es sscanf fijo a 6 anclas)
    import re as _re
    src = _re.sub(r"int run_mode\(\) \{.*?\n\}\n", lambda _m: GENERIC_RUN, src, count=1, flags=_re.S)
    src = src.replace(
        "    if (calculateWLSQPosition(responded_idx, responding_anchors, &x, &y, &z,\n"
        "                              (float*)dist, (float*)rssi)) {",
        "    if (calculateWLSQPosition(responded_idx, responding_anchors, &x, &y, &z,\n"
        "                              (float*)dist, (float*)rssi, ones64())) {\n"
        "      refineGaussNewton(responded_idx, responding_anchors, &x, &y, &z,\n"
        "                        (float*)dist, (float*)rssi, ones64(), 1);")
    src = re.sub(r"calculateWLSQPosition\((all|subset\.data\(\)), (\d+), &x, &y, &z, d, s\)",
                 r"calculateWLSQPosition(\1, \2, &x, &y, &z, d, s, ones64())", src)
    out = os.path.join(workdir, "pipeline_adapt.cpp")
    open(out, "w").write(src)
    return out


def run_pipeline(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    out = []
    for ln in p.stdout.strip().split("\n"):
        if ln != "RESET_OK":
            f = ln.split(",")
            out.append([float(f[0]), float(f[1]), float(f[2]), int(f[3])])
    return out


def eval_config(binary, anchors, cycles, seed):
    rng_bias = np.random.default_rng(99)
    biases = rng_bias.uniform(-0.15, 0.15, len(anchors)).tolist()
    sim = RangeSim(anchors, bias_anchor=biases, seed=seed, **CAL)
    lines = ["RESET"]
    truth = []
    for pos in GRID:
        for _ in range(cycles):
            d, s, r = sim.cycle(*pos)
            truth.append(pos)
            lines.append(",".join([str(DT_MS)] + [f"{v:.5f}" for v in d]
                                  + [f"{v:.2f}" for v in s] + [str(v) for v in r]))
    est = np.array(run_pipeline(binary, lines))[WARMUP:]
    truth = np.array(truth)[WARMUP:]
    err = est[:, :3] - truth
    fixes = est[:, 3] == 1
    rmse = np.sqrt(np.mean(err**2, axis=0))
    cep95 = float(np.percentile(np.hypot(err[:, 0], err[:, 1]), 95))
    # RMSE z solo en ciclos con fix (sin fix la salida es "ultima conocida")
    rmse_fix = np.sqrt(np.mean(err[fixes]**2, axis=0)) if fixes.any() else [np.nan]*3
    return rmse, rmse_fix, cep95, fixes.mean()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--cycles", type=int, default=300)
    args = ap.parse_args()
    sketch_src = open(args.sketch).read()
    os.makedirs(args.workdir, exist_ok=True)

    strategies = ["bajo0.8", "alto2.2", "alt_0.8_1.8", "alt_0.1_2.5"]
    print(f"modelo realista: {CAL} + sesgo por anchor U(-0.15,0.15) m")
    print(f"rejilla {len(GRID)} posiciones x {args.cycles} ciclos (warmup {WARMUP})\n")
    print(f"{'N':>3} {'estrategia':>12} | {'RMSE x':>6} {'RMSE y':>6} {'RMSE z':>7} | {'RMSEz*':>7} | {'CEP95':>6} | {'fix':>5} | {'log10cond':>9}")
    results = []
    for n in (4, 6, 8, 10, 12):
        for strat in strategies:
            anchors = make_layout(n, strat)
            sketch_path = os.path.join(args.workdir, f"sketch_n{n}_{strat}.ino")
            patch_sketch(sketch_src, anchors, sketch_path)
            core = os.path.join(args.workdir, "tag_core.cpp")
            binary = os.path.join(args.workdir, f"pipe_n{n}_{strat}")
            subprocess.run(["python3", os.path.join(os.path.dirname(__file__), "..", "host", "extract_core.py"),
                            sketch_path, core], check=True, capture_output=True)
            here = os.path.dirname(__file__)
            subprocess.run(["g++", "-O2", "-std=c++17", "-I", args.workdir,
                            adapt_pipeline(here, args.workdir),
                            "-o", binary], check=True, capture_output=True)
            rmse, rmse_fix, cep95, fix = eval_config(binary, anchors, args.cycles, seed=n*10)
            # condicionamiento de H'WH del solver cuadratico en el centro
            Hw = []
            yw = []
            for (ax, ay, az) in anchors:
                Hw.append([-2*ax, -2*ay, -2*az, 1.0])
            M = np.array(Hw).T @ np.array(Hw)
            cond = float(np.log10(np.linalg.cond(M)))
            results.append((n, strat, rmse, rmse_fix, cep95, fix))
            print(f"{n:>3} {strat:>12} | {rmse[0]:6.3f} {rmse[1]:6.3f} {rmse[2]:7.3f} | {rmse_fix[2]:7.3f} | {cep95:6.3f} | {fix:5.2f} | {cond:9.1f}")
    print("\n(*RMSEz solo en ciclos con fix_valid=1)")


if __name__ == "__main__":
    main()
