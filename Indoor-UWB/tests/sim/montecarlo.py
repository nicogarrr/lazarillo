#!/usr/bin/env python3
"""montecarlo.py - Monte Carlo sobre el codigo REAL del sketch via pipeline.

Escenarios (cada uno alimenta ciclos al binario `pipeline run`):
  S1  estatico centro, LOS 10 cm, 6 anchors       -> std medido vs CRLB/teoria
  S2  muerte de A3+A6 (supervivientes coplanares) -> rechazo limpio, sin NaN
  S3  los 15 subsets de 4 anchors                  -> tasa rechazo + std z
  S4  trayectoria en movimiento + NLOS + dropouts  -> robustez global

Uso: montecarlo.py <pipeline> --sketch <uwb_tag.ino> [--cycles N] [--no-check]

Por defecto es FAIL-CLOSED: cada escenario comprueba umbrales de regresion
(sobre semillas fijas, determinista) y el proceso sale rc=1 si alguno cae.
Los umbrales dejan ~2x de margen sobre los valores medidos en main para
absorber ruido de ultimo bit entre maquinas; si un cambio legitimo del
algoritmo los rompe, se actualizan AQUI de forma explicita, no se relajan.
--no-check deja la salida solo informativa (exploracion manual).
"""
import argparse
import itertools
import math
import subprocess
import sys

from dw3000_sim import RangeSim, load_anchors
from crlb import crlb, firmware_theory

DT_MS = 33
WARMUP = 200

# Subsets de 4 anchors con geometria degenerada (coplanares en z con la
# disposicion actual de anchorsPos): el firmware DEBE rechazarlos.
# Par (anclas muertas, 0-indexado). Recalcular si cambia anchorsPos.
DEGENERATE_DEAD = {(1, 4), (2, 5)}

_checks = []


def expect(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if not cond else ""))
    _checks.append((name, cond))


def run_pipeline(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"pipeline fallo: {p.stderr[:500]}")
    out = []
    for ln in p.stdout.strip().split("\n"):
        if ln == "RESET_OK":
            out.append(None)
        else:
            f = ln.split(",")
            out.append((float(f[0]), float(f[1]), float(f[2]),
                        int(f[3]), int(f[4]), int(f[8])))
    return out


def stats(rows, true_pos, warmup=WARMUP):
    rows = [r for r in rows if r is not None][warmup:]
    n = len(rows)
    nan = sum(1 for r in rows if not all(math.isfinite(v) for v in r[:3]))
    fixes = sum(1 for r in rows if r[3] == 1)
    clamped = sum(1 for r in rows if r[4] == 1)
    errs = [[r[i] - true_pos[i] for r in rows if all(math.isfinite(v) for v in r[:3])]
            for i in range(3)]
    std = [math.sqrt(sum(e*e for e in errs[i]) / max(len(errs[i]), 1)) for i in range(3)]
    return dict(n=n, nan=nan, fix_rate=fixes/n if n else 0,
                clamp_rate=clamped/n if n else 0, std=std)


def scenario_lines(sim, positions, anchors, resp_override=None):
    lines = ["RESET"]
    for pos in positions:
        d, s, r = sim.cycle(*pos)
        if resp_override is not None:
            r = resp_override
        fields = [str(DT_MS)] + [f"{v:.5f}" for v in d] + [f"{v:.2f}" for v in s] + [str(v) for v in r]
        lines.append(",".join(fields))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pipeline")
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--cycles", type=int, default=2000)
    ap.add_argument("--no-check", action="store_true",
                    help="solo informativo: no aplica umbrales ni cambia el rc")
    args = ap.parse_args()
    anchors = load_anchors(args.sketch)
    center = (5.3, 3.2, 1.2)

    print(f"# Monte Carlo sobre {args.pipeline} (codigo extraido de {args.sketch})\n")

    # ---- S1: estatico, LOS, 6 anchors ----
    sim = RangeSim(anchors, sigma_los=0.10, seed=101)
    lines = scenario_lines(sim, [center] * args.cycles, anchors)
    rows = run_pipeline(args.pipeline, lines)
    st = stats(rows, center)
    c = crlb(anchors, center, 0.10)
    f = firmware_theory(anchors, center, 0.10)
    print(f"## S1 estatico centro {center}, sigma=0.10, {args.cycles} ciclos (warmup {WARMUP})")
    print(f"std medido   x={st['std'][0]:.3f} y={st['std'][1]:.3f} z={st['std'][2]:.3f}  (ratio z/x={st['std'][2]/max(st['std'][0],1e-9):.1f}x)")
    print(f"teoria firm  x={f[0]:.3f} y={f[1]:.3f} z={f[2]:.3f}")
    print(f"CRLB         x={c[0]:.3f} y={c[1]:.3f} z={c[2]:.3f}")
    print(f"NaN={st['nan']} fix_rate={st['fix_rate']:.2f} z_clamped={st['clamp_rate']:.2f}\n")
    expect("S1 sin NaN", st['nan'] == 0)
    expect("S1 fix_rate >= 0.99", st['fix_rate'] >= 0.99, f"{st['fix_rate']:.3f}")
    expect("S1 std x <= 0.060 (medido 0.026)", st['std'][0] <= 0.060, f"{st['std'][0]:.3f}")
    expect("S1 std y <= 0.060 (medido 0.026)", st['std'][1] <= 0.060, f"{st['std'][1]:.3f}")
    expect("S1 std z <= 0.400 (medido 0.167)", st['std'][2] <= 0.400, f"{st['std'][2]:.3f}")

    # ---- S2: muerte de A3 y A6 -> supervivientes {1,2,4,5} coplanares ----
    sim = RangeSim(anchors, sigma_los=0.10, dead={2, 5}, seed=202)
    lines = scenario_lines(sim, [center] * args.cycles, anchors)
    rows = run_pipeline(args.pipeline, lines)
    st2 = stats(rows, center, warmup=50)
    print(f"## S2 caida permanente de A3+A6 (subset coplanar), {args.cycles} ciclos")
    print(f"fix_rate={st2['fix_rate']:.3f} (esperado ~0: geometria degenerada rechazada)")
    print(f"NaN={st2['nan']} z_clamped={st2['clamp_rate']:.2f}")
    print(f"salida final: {rows[-1][:5]}\n")
    expect("S2 geometria degenerada rechazada (fix_rate <= 0.05)",
           st2['fix_rate'] <= 0.05, f"{st2['fix_rate']:.3f}")
    expect("S2 sin NaN", st2['nan'] == 0)

    # ---- S3: los 15 subsets de 4 anchors ----
    print(f"## S3 subsets de 4 anchors, sigma=0.10, 300 ciclos x 5 posiciones")
    print(f"{'subset (sin)':>14} | {'fix_rate':>8} | {'std x':>6} {'std y':>6} {'std z':>6} | NaN")
    for dead in itertools.combinations(range(6), 2):
        sim = RangeSim(anchors, sigma_los=0.10, dead=set(dead), seed=300 + dead[0]*10 + dead[1])
        poss = [(1.5 + i, 1.5 + i, 1.0 + 0.2 * i) for i in range(5)]
        lines = []
        for pos in poss:
            lines += scenario_lines(sim, [pos] * 300, anchors)
        rows = run_pipeline(args.pipeline, lines)
        st3 = stats(rows, (0, 0, 0), warmup=50)  # std sobre posiciones distintas: usar solo finitud/rechazo
        # std por posicion: rehacer por bloques
        per_std = []
        ok = True
        for bi in range(5):
            block = [r for r in rows if r is not None][bi*300:(bi+1)*300]
            block = [r for r in block[50:] if r[3] == 1]
            if len(block) > 20:
                per_std.append([math.sqrt(sum((r[i]-poss[bi][i])**2 for r in block)/len(block)) for i in range(3)])
        if per_std:
            mx = [max(s[i] for s in per_std) for i in range(3)]
            print(f"sin {{{dead[0]+1},{dead[1]+1}}}     | {st3['fix_rate']:8.2f} | {mx[0]:6.3f} {mx[1]:6.3f} {mx[2]:6.3f} | {st3['nan']}")
        else:
            mx = None
            print(f"sin {{{dead[0]+1},{dead[1]+1}}}     | {st3['fix_rate']:8.2f} |  (sin fixes)        | {st3['nan']}")
        tag = f"S3 sin {{{dead[0]+1},{dead[1]+1}}}"
        expect(f"{tag}: sin NaN", st3['nan'] == 0)
        if dead in DEGENERATE_DEAD:
            expect(f"{tag}: degenerado rechazado (fix_rate <= 0.05)",
                   st3['fix_rate'] <= 0.05, f"{st3['fix_rate']:.3f}")
        else:
            expect(f"{tag}: fix_rate >= 0.99", st3['fix_rate'] >= 0.99,
                   f"{st3['fix_rate']:.3f}")
            if mx is not None:
                expect(f"{tag}: std x <= 0.45 (peor medido 0.387)", mx[0] <= 0.45, f"{mx[0]:.3f}")
                expect(f"{tag}: std y <= 0.40 (peor medido 0.342)", mx[1] <= 0.40, f"{mx[1]:.3f}")
                expect(f"{tag}: std z <= 1.00 (peor medido 0.758)", mx[2] <= 1.00, f"{mx[2]:.3f}")

    # ---- S4: movimiento + NLOS + dropouts ----
    sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.15, p_drop=0.05, seed=404)
    path = []
    for t in range(5000):
        x = 1.0 + 8.6 * (0.5 + 0.5 * math.sin(t / 400))
        y = 1.0 + 4.4 * (0.5 + 0.5 * math.sin(t / 250 + 1))
        path.append((x, y, 1.2))
    lines = scenario_lines(sim, path, anchors)
    rows = run_pipeline(args.pipeline, lines)
    valid = [(r, p) for r, p in zip([r for r in rows if r is not None], path)
             if r is not None and all(math.isfinite(v) for v in r[:3])][WARMUP:]
    nan = sum(1 for r in rows if r is not None and not all(math.isfinite(v) for v in r[:3]))
    rmse_xy = math.sqrt(sum((r[0]-p[0])**2 + (r[1]-p[1])**2 for r, p in valid) / len(valid))
    fix_rate = sum(1 for r, p in valid if r[3] == 1) / len(valid)
    clamp = sum(1 for r, p in valid if r[4] == 1) / len(valid)
    print(f"\n## S4 movimiento (lissajous), NLOS 15%, dropout 5%, 5000 ciclos")
    print(f"RMSE_xy={rmse_xy:.3f} m, fix_rate={fix_rate:.2f}, z_clamped={clamp:.2f}, NaN={nan}")
    expect("S4 sin NaN", nan == 0)
    expect("S4 RMSE_xy <= 0.30 (medido 0.158)", rmse_xy <= 0.30, f"{rmse_xy:.3f}")
    expect("S4 fix_rate >= 0.80 (medido 0.90)", fix_rate >= 0.80, f"{fix_rate:.3f}")

    n_bad = sum(1 for _, c in _checks if not c)
    if args.no_check:
        print(f"\n(--no-check: {n_bad} umbrales en rojo, rc sin efecto)")
    elif n_bad:
        print(f"\nMONTE CARLO: {n_bad} umbrales de regresion ROTOS")
        sys.exit(1)
    else:
        print(f"\nMONTE CARLO: {len(_checks)} umbrales OK")


if __name__ == "__main__":
    main()
