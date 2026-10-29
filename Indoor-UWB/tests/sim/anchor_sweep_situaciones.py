#!/usr/bin/env python3
"""anchor_sweep_situaciones.py - barrido de N anchors x estrategia de altura x
SITUACION (estatico/paseo/futsal/residencia), con el modelo calibrado de CSV y
el codigo REAL del firmware (pipeline host por config, como anchor_sweep.py).

Diferencia con anchor_sweep.py: la tag se mueve con trayectorias por situacion
en vez de la rejilla estatica, y el error se evalua contra la posicion real en
el instante de cada ciclo. z=1.2 m (chaleco/cinturon), DT=33 ms.

Uso: anchor_sweep_situaciones.py --sketch <uwb_tag.ino> --workdir <dir> [--seconds S]
"""
import argparse, math, os, re, subprocess
import numpy as np
from anchor_sweep import (CAL, WARMUP, DT_MS, make_layout, patch_sketch,
                          run_pipeline, ROOM_X, ROOM_Y)
from dw3000_sim import RangeSim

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

def patch_sketch_n(sketch_src, anchors, out_path):
    # patch_sketch + inicializadores con literales de 6 elementos
    patch_sketch(sketch_src, anchors, out_path)
    n = len(anchors)
    src = open(out_path).read()
    src = re.sub(r"bool anchor_is_active\[NUM_ANCHORS\] = \{[^}]*\};",
                 "bool anchor_is_active[NUM_ANCHORS] = {" + ", ".join(["true"] * n) + "};", src)
    open(out_path, "w").write(src)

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

# Trayectorias (x(t), y(t)) dentro de 10.6 x 6.35
def traj_estatico(t):  return (5.3, 3.2)
def traj_paseo(t):     # circuito rectangular 1.2 m/s
    P = 2 * (8.0 + 4.0); s = (1.2 * t) % P
    if s < 8:  return (1.3 + s, 1.2)
    s -= 8
    if s < 4:  return (9.3, 1.2 + s)
    s -= 4
    if s < 8:  return (9.3 - s, 5.2)
    return (1.3, 5.2 - (s - 8))
def traj_futsal(t):    # sprints 4.5 m/s con cortes cada 2 s
    seg = int(t // 2); frac = t - seg * 2
    dirs = [(1, 0), (0, 1), (-1, 0.5), (0.7, -1), (-1, -0.3)]
    dx, dy = dirs[seg % len(dirs)]
    n = math.hypot(dx, dy); dx, dy = dx / n, dy / n
    # recorre y rebota en los bordes
    d = 4.5 * frac
    bx, by = traj_futsal._base
    x = min(max(bx + dx * d, 0.3), ROOM_X - 0.3)
    y = min(max(by + dy * d, 0.3), ROOM_Y - 0.3)
    if frac > 1.97:  # siguiente base
        traj_futsal._base = (x, y)
    return (x, y)
traj_futsal._base = (5.3, 3.2)
def traj_residencia(t):  # deambulacion lenta 0.5 m/s con paradas
    if (t % 10) > 7: return traj_residencia._last
    P = 2 * (6.0 + 3.0); s = (0.5 * t) % P
    if s < 6:   p = (2.3 + s, 1.7)
    elif s < 9: p = (8.3, 1.7 + (s - 6))
    elif s < 15: p = (8.3 - (s - 9), 4.7)
    else:       p = (2.3, 4.7 - (s - 15))
    traj_residencia._last = p
    return p
traj_residencia._last = (2.3, 1.7)

SITUACIONES = [("estatico", traj_estatico), ("paseo", traj_paseo),
               ("futsal", traj_futsal), ("residencia", traj_residencia)]

def eval_config(binary, anchors, traj, seconds, seed):
    rng_bias = np.random.default_rng(99)
    biases = rng_bias.uniform(-0.15, 0.15, len(anchors)).tolist()
    sim = RangeSim(anchors, bias_anchor=biases, seed=seed, **CAL)
    cycles = int(seconds * 1000 / DT_MS)
    lines, truth = ["RESET"], []
    for k in range(cycles):
        t = k * DT_MS / 1000.0
        x, y = traj(t)
        pos = (x, y, 1.2)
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
    rmse_fix = np.sqrt(np.mean(err[fixes]**2, axis=0)) if fixes.any() else [np.nan]*3
    return rmse, rmse_fix, cep95, fixes.mean()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--seconds", type=float, default=90)
    args = ap.parse_args()
    sketch_src = open(args.sketch).read()
    os.makedirs(args.workdir, exist_ok=True)
    here = os.path.dirname(__file__)
    strategies = ["alt_0.8_1.8", "alt_0.1_2.5"]
    print(f"modelo: {CAL} + sesgo U(-0.15,0.15); {args.seconds:.0f}s por celda; z=1.2; DT=33ms")
    print("(solver REAL del firmware por config; estatico = 1 posicion, no rejilla)\n")
    hdr = f"{'N':>3} {'estrategia':>12} | " + " | ".join(f"{n:>22}" for n, _ in SITUACIONES)
    print("RMSEz por situacion (m):")
    print(hdr)
    for n in (4, 6, 8, 12):
        for strat in strategies:
            anchors = make_layout(n, strat)
            sp = os.path.join(args.workdir, f"sketch_n{n}_{strat}.ino")
            patch_sketch_n(sketch_src, anchors, sp)
            core = os.path.join(args.workdir, "tag_core.cpp")
            binary = os.path.join(args.workdir, f"pipe_n{n}_{strat}")
            subprocess.run(["python3", os.path.join(here, "..", "host", "extract_core.py"), sp, core],
                           check=True, capture_output=True)
            subprocess.run(["g++", "-O2", "-std=c++17", "-I", args.workdir,
                            adapt_pipeline(here, args.workdir), "-o", binary],
                           check=True, capture_output=True)
            cells = []
            for name, traj in SITUACIONES:
                rmse, rmse_fix, cep95, fix = eval_config(binary, anchors, traj, args.seconds, seed=n * 10)
                cells.append(f"z={rmse[2]:5.3f} f={fix:4.2f} c95={cep95:5.3f}")
            print(f"{n:>3} {strat:>12} | " + " | ".join(cells))

if __name__ == "__main__":
    main()
