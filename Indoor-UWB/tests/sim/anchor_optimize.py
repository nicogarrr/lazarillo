#!/usr/bin/env python3
"""anchor_optimize.py - busca la MEJOR colocacion (x,y,z) de N anclas en la
sala 10.6x6.35 para z fiable, por situacion, con robustez NLOS y perdida de 1
ancla.

Dos etapas:
  1) Criba CRLB (miles de candidatos, sin compilar): FIM con sigma por enlace
     calibrada de los CSV (sigma=6 cm + crecimiento con distancia + inflacion
     NLOS). Metrica: media y peor-caso de sigma_z en rejilla de posiciones de
     tag (z=0.2/1.2/1.8 m) + peor-caso perdiendo 1 ancla.
  2) Finalistas (solver REAL del firmware actual: WLSQ 8-arg + GN + filtros,
     via pipeline adaptado): 4 situaciones x ruido calibrado. Score:
     RMSEz medio + CEP95 futsal + penalizacion por fix<1 + RMSEz peor-minus-1.

Restricciones fisicas: x en [0,10.6], y en [0,6.35], z en [0.1,2.5] (suelo
bajo/techo), separacion minima entre anclas 1.0 m. No coplanaridad: la criba
CRLB la mata sola (sigma_z -> inf).

Uso: anchor_optimize.py --sketch <uwb_tag.ino> --workdir <dir> [--n-list 6,8]
     anchor_optimize.py --sketch ... --workdir ... --mount-compare
       (pregunta de Nico: anclas en techo o en tripie? CRLB + firmware real)
"""
import argparse, itertools, math, os, subprocess, sys
import numpy as np
from anchor_sweep import CAL, DT_MS, WARMUP, ROOM_X, ROOM_Y, run_pipeline
from anchor_sweep_situaciones import (SITUACIONES, patch_sketch_n, adapt_pipeline,
                                      eval_config)
from dw3000_sim import RangeSim

Z_MIN, Z_MAX = 0.1, 2.5
MIN_SEP = 1.0

# Rejilla de posiciones de tag para la criba CRLB (3 alturas de persona)
GX = np.linspace(0.3, ROOM_X - 0.3, 12)
GY = np.linspace(0.3, ROOM_Y - 0.3, 8)
GTAG = [(x, y, z) for z in (0.2, 1.2, 1.8) for x in GX for y in GY]

def sigma_link(d, p_nlos=0.10):
    """sigma efectiva por enlace [calibrada CSV: 6 cm tipico]: crece con la
    distancia y se infla por la fraccion NLOS (sesgo positivo medio ~0.3 m)."""
    s = 0.05 + 0.006 * d
    return s * math.sqrt(1 + p_nlos * (0.3 / max(s, 1e-6)) ** 2)

_T = np.array(GTAG)  # (M,3)

def crlb_sigma_z_grid(anchors):
    """sigma_z CRLB en toda la rejilla, vectorizado. anchors: lista (N,3)."""
    A = np.asarray(anchors, dtype=float)
    d = _T[:, None, :] - A[None, :, :]              # (M,N,3)
    rng = np.linalg.norm(d, axis=2)                 # (M,N)
    if (rng < 0.3).any():
        return np.full(len(_T), 1e9)
    h = d / rng[..., None]
    s = 0.05 + 0.006 * rng
    w = 1.0 / (s * np.sqrt(1 + 0.10 * (0.3 / s) ** 2)) ** 2
    J = np.einsum('mn,mni,mnj->mij', w, h, h)       # (M,3,3)
    det = np.linalg.det(J)
    out = np.full(len(_T), 1e9)
    ok = det > 1e-12
    if ok.any():
        cov = np.linalg.inv(J[ok])
        out[ok] = np.sqrt(np.maximum(cov[:, 2, 2], 0.0))
    return out

def crlb_score(anchors):
    """media + peor caso de sigma_z en la rejilla + peor caso perdiendo 1 ancla."""
    vals = crlb_sigma_z_grid(anchors)
    mean_sz, worst_sz = float(np.mean(vals)), float(np.max(vals))
    worst_drop = 0.0
    for i in range(len(anchors)):
        sub = anchors[:i] + anchors[i+1:]
        if len(sub) < 4:
            worst_drop = 1e9; break
        worst_drop = max(worst_drop, float(np.max(crlb_sigma_z_grid(sub))))
    return mean_sz, worst_sz, worst_drop

def valid_layout(anchors):
    for a in anchors:
        if not (0.0 <= a[0] <= ROOM_X and 0.0 <= a[1] <= ROOM_Y and Z_MIN <= a[2] <= Z_MAX):
            return False
    for i in range(len(anchors)):
        for j in range(i+1, len(anchors)):
            d = math.dist(anchors[i], anchors[j])
            if d < MIN_SEP: return False
    return True

def random_layouts(n, m, rng):
    out = []
    tries = 0
    while len(out) < m and tries < m * 40:
        tries += 1
        cand = [(float(rng.uniform(0, ROOM_X)), float(rng.uniform(0, ROOM_Y)),
                 float(rng.uniform(Z_MIN, Z_MAX))) for _ in range(n)]
        if valid_layout(cand):
            ms, ws, wd = crlb_score(cand)
            if ms < 1e8: out.append((ms, ws, wd, cand))
    return out

def firmware_eval(workdir, sketch_src, here, anchors, seconds, seed, label,
                  robust=False, seeds=None, cal=None):
    """Solver real + filtros, 4 situaciones. Devuelve (score, detalle).

    seeds: lista de seeds (compila UNA vez por config y promedia las
    situaciones sobre seeds). cal: modelo RangeSim alternativo (p.ej. NLOS
    alto) - se inyecta en anchor_sweep_situaciones SIN tocar su fichero."""
    import anchor_sweep_situaciones as ass
    seeds = tuple(seeds) if seeds else (seed,)
    old_cal = ass.CAL
    if cal is not None:
        ass.CAL = cal
    try:
        sp = os.path.join(workdir, f"sketch_opt_{label}.ino")
        patch_sketch_n(sketch_src, anchors, sp)
        core = os.path.join(workdir, "tag_core.cpp")
        binary = os.path.join(workdir, f"pipe_opt_{label}")
        subprocess.run(["python3", os.path.join(here, "..", "host", "extract_core.py"),
                        sp, core], check=True, capture_output=True)
        subprocess.run(["g++", "-O2", "-std=c++17", "-I", workdir,
                        adapt_pipeline(here, workdir), "-o", binary],
                       check=True, capture_output=True)
        det = {}
        zs, ceps, fixes = [], [], []
        for name, traj in SITUACIONES:
            rs, cs, fs = [], [], []
            for sd in seeds:
                rmse, rmse_fix, cep95, fix = eval_config(binary, anchors, traj, seconds, sd)
                rs.append(rmse); cs.append(cep95); fs.append(fix)
            rmse = np.mean(rs, axis=0); cep95 = float(np.mean(cs)); fix = float(np.min(fs))
            det[name] = (rmse, cep95, fix)
            zs.append(rmse[2]); ceps.append(cep95); fixes.append(fix)
        z_mean = float(np.mean(zs)); fix_min = float(np.min(fixes))
        score = z_mean + 0.25 * float(np.mean(ceps)) + 3.0 * max(0.0, 0.98 - fix_min)
        if robust:
            wz = 0.0
            for i in range(len(anchors)):
                sub = anchors[:i] + anchors[i+1:]
                if len(sub) < 4: wz = 9.9; break
                sp2 = os.path.join(workdir, f"sketch_opt_{label}_drop{i}.ino")
                patch_sketch_n(sketch_src, sub, sp2)
                core2 = os.path.join(workdir, "tag_core.cpp")
                b2 = os.path.join(workdir, f"pipe_opt_{label}_drop{i}")
                subprocess.run(["python3", os.path.join(here, "..", "host", "extract_core.py"),
                                sp2, core2], check=True, capture_output=True)
                subprocess.run(["g++", "-O2", "-std=c++17", "-I", workdir,
                                adapt_pipeline(here, workdir), "-o", b2],
                               check=True, capture_output=True)
                for sd in seeds:
                    rmse, _, _, fix = eval_config(b2, sub, SITUACIONES[0][1], seconds * 0.5, sd)
                    wz = max(wz, rmse[2] + 3.0 * max(0.0, 0.95 - fix))
            det["worst_minus1_z"] = wz
            score += 0.5 * wz
        return score, det
    finally:
        ass.CAL = old_cal

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--n-list", default="6,8")
    ap.add_argument("--screen", type=int, default=600)
    ap.add_argument("--finalists", type=int, default=6)
    ap.add_argument("--refine", type=int, default=2)
    ap.add_argument("--seconds", type=float, default=45)
    ap.add_argument("--mount-compare", action="store_true",
                    help="compara montaje techo vs tripie vs mixto (N=6) y sale")
    ap.add_argument("--mount-only", default="",
                    help="sublista de layouts (slug por comas: techo,tripie,mixto_suelo,mixto_tripie,actual)")
    ap.add_argument("--mount-seeds", default="42",
                    help="seeds para la evaluacion firmware (comas)")
    ap.add_argument("--mount-walls", action="store_true",
                    help="segunda pasada con NLOS alto (proxy de paredes): p_nlos=0.30, p_out=0.03")
    args = ap.parse_args()
    here = os.path.dirname(__file__)
    sketch_src = open(args.sketch).read()
    os.makedirs(args.workdir, exist_ok=True)
    rng = np.random.default_rng(7)

    CURRENT = [(0,0,1.8),(0,6.35,0.8),(4,6.35,1.8),(10.6,6.35,0.8),(10.6,0,1.8),(5.5,0,0.8)]
    print("== Baseline config actual (6 anclas) ==")
    ms, ws, wd = crlb_score(CURRENT)
    print(f"CRLB: sigma_z media={ms:.3f} peor={ws:.3f} peor-1={wd:.3f}")
    if not args.mount_compare:
        sc, det = firmware_eval(args.workdir, sketch_src, here, CURRENT, args.seconds, 42,
                                "baseline", robust=True)
        print(f"score={sc:.3f}  " + "  ".join(
            f"{k}: z={v[0][2]:.3f} c95={v[1]:.3f} f={v[2]:.2f}" for k, v in det.items() if k != "worst_minus1_z"))
        print(f"peor-1-ancla z={det['worst_minus1_z']:.3f}\n")

    if args.mount_compare:
        def fmt(v):
            return f"{v:.3f}" if v < 100 else "INF(>100)"
        XY6 = [(0, 0), (0, ROOM_Y), (4, ROOM_Y), (ROOM_X, ROOM_Y), (ROOM_X, 0), (5.5, 0)]
        LAYOUTS = [
            ("techo: 6 a z=2.4", [(x, y, 2.4) for x, y in XY6]),
            ("tripie: 6 a z=1.5", [(x, y, 1.5) for x, y in XY6]),
            ("mixto suelo/techo 0.4-2.4", [(x, y, 2.4 if k % 2 == 0 else 0.4)
                                           for k, (x, y) in enumerate(XY6)]),
            ("mixto tripie/techo 1.5-2.4", [(x, y, 2.4 if k % 2 == 0 else 1.5)
                                            for k, (x, y) in enumerate(XY6)]),
            ("actual 0.8-1.8 (referencia)", CURRENT),
        ]
        only = [s.strip() for s in args.mount_only.split(",") if s.strip()]
        mseeds = tuple(int(s) for s in args.mount_seeds.split(",") if s.strip())
        regimes = [("LOS calibrado CSV", None)]
        if args.mount_walls:
            regimes.append(("NLOS alto p_nlos=0.30 p_out=0.03 [proxy paredes, NO medido]",
                            dict(CAL, p_nlos=0.30, p_out=0.03)))
        print(f"== MONTAJE: techo vs tripie vs mixto (N=6, CRLB + firmware real, seeds={mseeds}) ==")
        for label, lay in LAYOUTS:
            slug = __import__('re').sub(r'[^A-Za-z0-9]+', '_', label)[:24].strip('_').lower()
            if only and not any(slug.startswith(o) for o in only):
                continue
            ms, ws, wd = crlb_score(lay)
            print(f"\n-- {label} --")
            print(f"   CRLB sigma_z: media={fmt(ms)} peor={fmt(ws)} peor-1={fmt(wd)}")
            for rname, cal in regimes:
                sc, det = firmware_eval(args.workdir, sketch_src, here, lay,
                                        args.seconds, mseeds[0],
                                        "mount_" + slug + ("_wl" if cal else ""),
                                        robust=True, seeds=mseeds, cal=cal)
                print(f"   [{rname}]")
                print("   " + "  ".join(
                    f"{k}: z={v[0][2]:.3f} c95={v[1]:.3f} f={v[2]:.2f}"
                    for k, v in det.items() if k != "worst_minus1_z"))
                print(f"   peor-1-ancla z={det['worst_minus1_z']:.3f}  score={sc:.3f}")
        return

    for n in [int(x) for x in args.n_list.split(",")]:
        print(f"== N={n}: criba CRLB de {args.screen} layouts aleatorios ==")
        cands = random_layouts(n, args.screen, rng)
        cands.sort(key=lambda c: c[0] + 0.3 * c[1] + 0.5 * min(c[2], 1.0))
        top = cands[:args.finalists * 3]
        # refinado local de los mejores (perturbacion gaussiana decreciente)
        best = []
        sigma = 1.0
        pool = top[:args.finalists]
        for r in range(args.refine):
            newpool = []
            for (ms, ws, wd, cand) in pool:
                for _ in range(4):
                    pert = [(min(max(a[0] + rng.normal(0, sigma), 0), ROOM_X),
                             min(max(a[1] + rng.normal(0, sigma), 0), ROOM_Y),
                             min(max(a[2] + rng.normal(0, sigma * 0.4), Z_MIN), Z_MAX))
                            for a in cand]
                    if not valid_layout(pert): continue
                    m2, w2, d2 = crlb_score(pert)
                    newpool.append((m2, w2, d2, pert))
            pool = sorted(pool + newpool, key=lambda c: c[0] + 0.3 * c[1] + 0.5 * min(c[2], 1.0))[:args.finalists]
            sigma *= 0.5
        for (ms, ws, wd, cand) in pool:
            print(f"  CRLB media={ms:.3f} peor={ws:.3f} peor-1={wd:.3f}")
        print(f"== N={n}: evaluacion con firmware real de {len(pool)} finalistas ==")
        # fase 1: score sin robustez para todos; fase 2: robustez (peor-1-ancla)
        # para los 2 mejores y re-ranking con score completo comparable
        results = []
        for k, (ms, ws, wd, cand) in enumerate(pool):
            sc, det = firmware_eval(args.workdir, sketch_src, here, cand,
                                    args.seconds, 42, f"n{n}_f{k}", robust=False)
            results.append([sc, cand, det, k])
            zline = "  ".join(f"{nm}: z={v[0][2]:.3f} f={v[2]:.2f}" for nm, v in det.items() if nm != "worst_minus1_z")
            print(f"  f{k}: score_base={sc:.3f} {zline}")
        results.sort(key=lambda r: r[0])
        for r in results[:2]:
            sc2, det2 = firmware_eval(args.workdir, sketch_src, here, r[1],
                                      args.seconds, 42, f"n{n}_f{r[3]}_rob", robust=True)
            r[0] = sc2; r[2] = det2
            print(f"  f{r[3]} +robustez: score={sc2:.3f} peor-1-ancla z={det2['worst_minus1_z']:.3f}")
        # ganador solo entre los evaluados con robustez: los scores base de los
        # demas no son comparables (no incluyen el termino peor-1-ancla)
        evaluated = [r for r in results if "worst_minus1_z" in r[2]]
        evaluated.sort(key=lambda r: r[0])
        sc, cand, det = evaluated[0][0], evaluated[0][1], evaluated[0][2]
        print(f"*** MEJOR N={n}: score={sc:.3f} ***")
        for i, a in enumerate(cand):
            print(f"  A{i+1}: ({a[0]:.2f}, {a[1]:.2f}, {a[2]:.2f})")
        print("  " + "  ".join(f"{nm}: z={v[0][2]:.3f} c95={v[1]:.3f} f={v[2]:.2f}"
                               for nm, v in det.items() if nm != "worst_minus1_z"))
        print(f"  peor-1-ancla z={det.get('worst_minus1_z', float('nan')):.3f}\n")

if __name__ == "__main__":
    main()
