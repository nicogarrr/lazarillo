#!/usr/bin/env python3
"""battery_z.py - bateria A/B de z para el pipeline del tag (todo SIMULADO).

Escenarios:
  E1 estatico centro LOS            -> RMSE/std/bias por eje
  E2 estatico grid 5 puntos LOS     -> peor RMSE z
  E3 estatico + sesgos por anchor   -> RMSE z (el caso dominante real)
  E4 estatico + NLOS 15%            -> RMSE z
  E5 estatico + NLOS 15% + out 5%   -> RMSE z
  E6 lissajous NLOS15% drop5%       -> RMSE xy, RMSE z
  E7 caida 1.2 -> 0.25              -> ciclos de readquisicion, RMSE tumbado, falsas caidas de pie
  E8 squat lento z 1.2<->0.7        -> lag z (ciclos de retardo) y RMSE z en movimiento vertical
  E9 calibracion estandar (--pos)   -> RMSE z con sesgos antes/despues de calibrar

Uso: battery.py <pipeline> <sketch> [--tag NAME]
"""
import argparse, math, subprocess, sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dw3000_sim import RangeSim, load_anchors
from calibrate_from_csv import fit as calibrate_fit

DT_MS = 33
WARMUP = 200
BIASES = [-0.157, -0.082, 0.201, 0.091, -0.153, 0.017]  # de z_bias_analysis parte C

def run_pipeline(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n", capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"pipeline fallo: {p.stderr[:400]}")
    out = []
    for ln in p.stdout.strip().split("\n"):
        if ln in ("RESET_OK", "BIAS_OK"): continue
        f = ln.split(",")
        out.append((float(f[0]), float(f[1]), float(f[2]), int(f[3]), int(f[4])))
    return out

def lines_for(sim, positions):
    lines = ["RESET"]
    for pos in positions:
        d, s, r = sim.cycle(*pos)
        lines.append(",".join([str(DT_MS)] + [f"{v:.5f}" for v in d] + [f"{v:.2f}" for v in s] + [str(v) for v in r]))
    return lines

def rmse(rows, poss, warmup=WARMUP):
    pairs = list(zip(rows, poss))[warmup:]
    n = len(pairs)
    e = [[r[i]-p[i] for r, p in pairs] for i in range(3)]
    rm = [math.sqrt(sum(v*v for v in e[i])/n) for i in range(3)]
    sd = []
    for i in range(3):
        m = sum(e[i])/n
        sd.append(math.sqrt(sum((v-m)**2 for v in e[i])/n))
    bias = [sum(e[i])/n for i in range(3)]
    return rm, sd, bias

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pipeline"); ap.add_argument("sketch"); ap.add_argument("--tag", default="?")
    args = ap.parse_args()
    anchors = load_anchors(args.sketch)
    C = (5.3, 3.2, 1.2)
    P = args.pipeline

    # E1
    sim = RangeSim(anchors, sigma_los=0.10, seed=101)
    poss = [C]*3000
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, sd, bias = rmse(rows, poss)
    print(f"E1 estatico LOS        RMSE x={rm[0]:.3f} y={rm[1]:.3f} z={rm[2]:.3f} | std z={sd[2]:.3f} | bias z={bias[2]:+.3f}")

    # E2 grid
    grid = [(1.0,1.0,1.2),(9.6,1.0,1.2),(1.0,5.4,1.2),(9.6,5.4,1.2),(5.3,3.2,0.4)]
    worst = 0.0; tot_se = 0.0; tot_n = 0
    for g in grid:
        sim = RangeSim(anchors, sigma_los=0.10, seed=777)
        poss = [g]*1200
        rows = run_pipeline(P, lines_for(sim, poss))
        rm, _, _ = rmse(rows, poss, warmup=150)
        tot_se += rm[2]**2 * (len(poss)-150); tot_n += len(poss)-150
        worst = max(worst, rm[2])
    print(f"E2 grid 5 puntos LOS   peor RMSE z={worst:.3f} | RMSE z global={math.sqrt(tot_se/tot_n):.3f}")

    # E3 sesgos por anchor + comun 10cm
    sim = RangeSim(anchors, sigma_los=0.10, seed=11, bias_anchor=[b+0.10 for b in BIASES])
    poss = [C]*3000
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, sd, bias = rmse(rows, poss)
    print(f"E3 sesgos anchor+comun RMSE x={rm[0]:.3f} y={rm[1]:.3f} z={rm[2]:.3f} | bias z={bias[2]:+.3f}")

    # E4 NLOS
    sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.15, seed=21)
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, sd, bias = rmse(rows, poss)
    print(f"E4 NLOS 15%            RMSE x={rm[0]:.3f} y={rm[1]:.3f} z={rm[2]:.3f} | bias z={bias[2]:+.3f}")

    # E5 NLOS + outliers
    sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.15, p_out=0.05, seed=33)
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, sd, bias = rmse(rows, poss)
    print(f"E5 NLOS15%+out5%       RMSE x={rm[0]:.3f} y={rm[1]:.3f} z={rm[2]:.3f} | bias z={bias[2]:+.3f}")

    # E6 movimiento
    sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.15, p_drop=0.05, seed=404)
    poss = [(1.0+8.6*(0.5+0.5*math.sin(t/400)), 1.0+4.4*(0.5+0.5*math.sin(t/250+1)), 1.2) for t in range(5000)]
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, sd, bias = rmse(rows, poss)
    print(f"E6 lissajous NLOS+drop RMSE x={rm[0]:.3f} y={rm[1]:.3f} z={rm[2]:.3f}")

    # E7 caida: 5s de pie, 25s tumbado
    sim = RangeSim(anchors, sigma_los=0.10, seed=55)
    poss = [C]*150 + [(5.3, 3.2, 0.25)]*750
    rows = run_pipeline(P, lines_for(sim, poss))
    reacq = None
    for i in range(150, len(rows)):
        if abs(rows[i][2] - 0.25) < 0.10:
            reacq = i - 150; break
    lying = rows[150+60:]
    rmse_lie = math.sqrt(sum((r[2]-0.25)**2 for r in lying)/len(lying))
    stand = rows[30:150]
    false_fall = sum(1 for r in stand if r[2] < 0.35)
    print(f"E7 caida               readquisicion={reacq} ciclos | RMSE tumbado={rmse_lie:.3f} | falsas caidas de pie={false_fall}")

    # E8 squat lento
    sim = RangeSim(anchors, sigma_los=0.10, seed=66)
    poss = [(5.3, 3.2, 0.95 - 0.25*math.sin(t/120)) for t in range(3000)]
    rows = run_pipeline(P, lines_for(sim, poss))
    rm, _, _ = rmse(rows, poss)
    # lag por correlacion cruzada
    zs = [r[2] for r in rows[WARMUP:]]
    zt = [p[2] for p in poss[WARMUP:]]
    best_lag, best_c = 0, -2
    mz = sum(zs)/len(zs); mt = sum(zt)/len(zt)
    for lag in range(0, 40):
        num = sum((zs[i]-mz)*(zt[i-lag]-mt) for i in range(lag, len(zs)))
        den = math.sqrt(sum((v-mz)**2 for v in zs)*sum((v-mt)**2 for v in zt))
        c = num/den
        if c > best_c: best_c, best_lag = c, lag
    print(f"E8 squat z 0.7-1.2     RMSE z={rm[2]:.3f} | lag z={best_lag} ciclos ({best_lag*DT_MS} ms)")

    # E9 calibracion como paso estandar del despliegue [sim]: captura estatica
    # a altura conocida -> calibrate_from_csv.fit(fix_pos) -> BIAS al pipeline
    # -> misma evaluacion que E3. Es el UNICO remedio medido al caso dominante
    # (sesgos por anchor): sin referencia de altura es inidentificable (ver
    # tests/results/z_solver_lote_z1.txt).
    import csv as csvmod, tempfile
    CAL_BIAS = [0.12, -0.08, 0.15, -0.05, -0.13, 0.09]
    cal_pos = (3.9, 2.0, 1.2)
    sim = RangeSim(anchors, sigma_los=0.10, seed=9, bias_anchor=CAL_BIAS)
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as f:
        w = csvmod.writer(f)
        w.writerow(["timestamp", "x", "y", "z"] + [f"anchor_{i}_dist" for i in range(1, 7)])
        for t in range(900):
            d, s, r = sim.cycle(*cal_pos)
            w.writerow([t * 0.066, "", "", ""] + [f"{v:.4f}" if r[i] else "" for i, v in enumerate(d)])
        cal_csv = f.name
    fitted = calibrate_fit(cal_csv, anchors, fix_pos=cal_pos)["bias_anchor"]
    os.unlink(cal_csv)
    sim = RangeSim(anchors, sigma_los=0.10, seed=11, bias_anchor=CAL_BIAS)
    poss = [cal_pos] * 3000
    lines = lines_for(sim, poss)
    rows = run_pipeline(P, lines)
    rm0, _, bias0 = rmse(rows, poss)
    lines_cal = ["RESET", "BIAS," + ",".join(f"{v:.4f}" for v in fitted)] + lines[1:]
    rows = run_pipeline(P, lines_cal)
    rm1, _, bias1 = rmse(rows, poss)
    print(f"E9 calibracion --pos   RMSE z {rm0[2]:.3f} -> {rm1[2]:.3f} | bias z {bias0[2]:+.3f} -> {bias1[2]:+.3f} | x {rm0[0]:.3f} -> {rm1[0]:.3f}")

if __name__ == "__main__":
    main()
