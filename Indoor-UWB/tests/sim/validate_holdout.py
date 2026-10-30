#!/usr/bin/env python3
"""validate_holdout.py - validacion del simulador con HOLDOUT real (sin fuga).

Problema de validate_sim.py (auditado): calibra Y valida sobre el MISMO CSV
(in-sample), el sim se coloca en una pose (7.4,4.9) que no es la de la captura
(2.1,3.4) y 'sigma real' incluye deriva de pose. Eso NO prueba fidelidad.

Aqui: se calibra sigma_los/p_out/p_drop SOLO con la sesion de entrenamiento
(busqueda en rejilla que iguala la std de la primera diferencia) y se evalua en
OTRA sesion no vista. Estadisticas de la primera diferencia (reduce, NO elimina, la dinamica de
pose/trayectoria), tasa de ceros, outliers de la diferencia y lag-1 de la
diferencia; se informan por separado, sin resumir en un % de fidelidad.
Linea base empirica (NO techo matematico): error de usar la sesion de
entrenamiento REAL como 'modelo' del test.
Etiqueta: [CSV real] vs [simulado]. No hay hardware real.

Uso: validate_holdout.py <sketch> <train.csv> <test.csv> [<test2.csv>...] [--heavy] [--perlink]
--heavy: ajusta ademas el modelo2 (cola pesada + AR1; lento, ~1 min).
"""
import csv as csvmod
import sys
import numpy as np
from dw3000_sim import RangeSim, load_anchors
from evaluate_alternatives import DistFilter


def load(path):
    """Lee anchor_1..6_dist. Un 0 es dropout real (el firmware lo graba asi);
    columna ausente, vacio o texto no numerico se RECHAZA (no se convierte a 0)."""
    rows = []
    with open(path, newline="") as f:
        rd = csvmod.DictReader(f)
        cols = [f"anchor_{i}_dist" for i in range(1, 7)]
        missing = [c for c in cols if c not in (rd.fieldnames or [])]
        if missing:
            raise SystemExit(f"{path}: faltan columnas {missing}")
        for ln, r in enumerate(rd, start=2):
            d = []
            for c in cols:
                try:
                    d.append(float(r[c]))
                except (TypeError, ValueError):
                    raise SystemExit(f"{path}: linea {ln}, {c} invalido: {r.get(c)!r}")
            rows.append(d)
    rows = np.array(rows)
    if rows.ndim != 2 or len(rows) < 100:
        raise SystemExit(f"{path}: filas insuficientes ({len(rows)} < 100)")
    if not np.isfinite(rows).all() or (rows < 0).any():
        raise SystemExit(f"{path}: NaN/inf/negativos en distancias")
    return rows


def file_hash(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check_disjoint(train, tests):
    """Impide fuga: mismo fichero (ruta resuelta) o mismo contenido (hash)."""
    import os
    seen = {os.path.realpath(train): file_hash(train)}
    hashes = {seen[os.path.realpath(train)]}
    for t in tests:
        rp = os.path.realpath(t)
        if rp in seen:
            raise SystemExit(f"FUGA: test {t} es el mismo fichero que train")
        h = file_hash(t)
        if h in hashes:
            raise SystemExit(f"FUGA: test {t} tiene el mismo contenido que train/otro test (copia)")
        seen[rp] = h
        hashes.add(h)


def stats(rows):
    """Por anchor: std dif, zero-rate, outlier-rate dif (>4*MAD), lag1 dif."""
    out = []
    for i in range(rows.shape[1]):
        x = rows[:, i]
        zero = float(np.mean(x <= 0))
        ok = (x[1:] > 0) & (x[:-1] > 0)
        dd = (x[1:] - x[:-1])[ok]
        if len(dd) < 50:
            out.append(None); continue
        mad = np.median(np.abs(dd - np.median(dd))) * 1.4826 + 1e-9
        c = dd - dd.mean()
        l1 = float(np.corrcoef(c[:-1], c[1:])[0, 1]) if c.std() > 1e-12 else 0.0
        out.append(dict(sd=float(dd.std()), mad=float(mad), zero=zero,
                        out=float(np.mean(np.abs(dd) > 4 * mad)), lag1=l1))
    return out


def synth(anchors, n, sigma, p_out, p_drop, seed):
    sim = RangeSim(anchors, sigma_los=sigma, p_out=p_out, p_nlos=0.0,
                   p_drop=p_drop, seed=seed)
    df = DistFilter(len(anchors))
    rows = []
    for _ in range(n):
        d, s, r = sim.cycle(2.1, 3.4, 1.0)
        rows.append([df.update(i, d[i]) if (r[i] and d[i] > 0) else 0.0
                     for i in range(len(anchors))])
    return np.array(rows)


def synth2(n, na, sigma, p_imp, a_imp, rho, p_drop, seed):
    """Ruido heavy-tail: AR(1) lento (rho) + impulsos de amplitud a_imp,
    por el MISMO prefiltro mediana+Kalman. [simulado]"""
    rng = np.random.default_rng(seed)
    df = DistFilter(na)
    ar = np.zeros(na)
    rows = []
    for _ in range(n):
        ar = rho * ar + np.sqrt(1 - rho * rho) * rng.normal(0, sigma, na)
        imp = (rng.random(na) < p_imp) * rng.choice([-1, 1], na) * rng.uniform(.3, 1, na) * a_imp
        d = 5.0 + ar + imp
        rows.append([0.0 if rng.random() < p_drop else df.update(i, d[i]) for i in range(na)])
    return np.array(rows)


def fit2(tr, na, st_tr):
    best = None
    for sg in (0.01, 0.02, 0.03, 0.05, 0.08):
        for rho in (0.0, 0.5, 0.8, 0.95):
            for pi in (0.002, 0.01, 0.03, 0.06):
                for ai in (0.1, 0.3, 0.6, 1.0):
                    a = agg(stats(synth2(len(tr), na, sg, pi, ai, rho, st_tr["zero"], 1)))
                    e = relerr(a, st_tr)
                    sc = sum(e.values())
                    if best is None or sc < best[0]:
                        best = (sc, sg, pi, ai, rho)
    return best[1:]


def synth_link(n, sigma, p_imp, a_imp, rho, p_drop, seed):
    """Un enlace: AR(1)+impulsos, mismo prefiltro. [simulado]"""
    rng = np.random.default_rng(seed)
    df = DistFilter(1)
    ar = 0.0
    out = np.zeros((n, 1))
    for t in range(n):
        ar = rho * ar + np.sqrt(1 - rho * rho) * rng.normal(0, sigma)
        imp = (rng.random() < p_imp) * rng.choice([-1, 1]) * rng.uniform(.3, 1) * a_imp
        out[t, 0] = 0.0 if rng.random() < p_drop else df.update(0, 5.0 + ar + imp)
    return out


def fit_perlink(tr):
    """Ajusta cada enlace por separado SOLO con train."""
    sts = stats(tr)
    params = []
    for i, st in enumerate(sts):
        if st is None:
            params.append(None); continue
        best = None
        for sg in (0.01, 0.02, 0.04, 0.07, 0.1):
            for rho in (0.0, 0.5, 0.8, 0.95):
                for pi in (0.005, 0.02, 0.05, 0.1):
                    for ai in (0.1, 0.2, 0.4, 0.8):
                        a = stats(synth_link(len(tr), sg, pi, ai, rho, st["zero"], 1))[0]
                        if a is None: continue
                        e = relerr(a, st)
                        sc = e["sd"] + e["mad"] + e["out"] + e["lag1"]
                        if best is None or sc < best[0]:
                            best = (sc, sg, pi, ai, rho, st["zero"])
        params.append(best[1:])
    return params


def synth_perlink(n, params, seed):
    cols = []
    for i, p in enumerate(params):
        cols.append(synth_link(n, *p, seed + i) if p else np.zeros((n, 1)))
    return np.hstack(cols)


def agg(st):
    ok = [s for s in st if s]
    if not ok:
        raise SystemExit("ningun enlace con datos suficientes (>=50 diferencias validas)")
    return {k: float(np.median([s[k] for s in ok])) for k in ("sd", "mad", "zero", "out", "lag1")}


def relerr(a, b):
    return {k: abs(a[k] - b[k]) / max(abs(b[k]), {"sd": .005, "mad": .005, "zero": .01, "out": .01, "lag1": .1}[k]) for k in a}


def main():
    args = [a for a in sys.argv[1:] if a not in ("--heavy", "--perlink")]
    perlink = "--perlink" in sys.argv
    heavy = "--heavy" in sys.argv
    if len(args) < 3:
        raise SystemExit(__doc__)
    check_disjoint(args[1], args[2:])
    anchors = load_anchors(args[0])
    tr = load(args[1])
    print(f"[CSV real] train {args[1].split('/')[-1]}: {len(tr)} filas x {tr.shape[1]} enlaces")
    st_tr = agg(stats(tr))
    best = None
    for sg in np.linspace(0.005, 0.12, 24):
        for po in (0.0, 0.005, 0.01, 0.02, 0.04):
            a = agg(stats(synth(anchors, len(tr), sg, po, st_tr["zero"], 1)))
            e = relerr(a, st_tr)
            sc = e["sd"] + e["mad"] + e["out"] * .5
            if best is None or sc < best[0]:
                best = (sc, sg, po)
    _, sg, po = best
    print(f"[entrenamiento {args[1].split('/')[-1]}, CSV real] sigma_los={sg:.3f} p_out={po} p_drop={st_tr['zero']:.4f}")
    print("[in-sample, NO es evidencia] sim vs train:", {k: round(v, 2) for k, v in relerr(agg(stats(synth(anchors, len(tr), sg, po, st_tr['zero'], 2))), st_tr).items()})
    p2 = fit2(tr, tr.shape[1], st_tr) if heavy else None
    if heavy: print(f"[modelo2 heavy-tail+AR1, ajustado SOLO en train] sigma={p2[0]} p_imp={p2[1]} a_imp={p2[2]} rho={p2[3]}")
    pl = fit_perlink(tr) if perlink else None
    if perlink: print("[modelo3 por enlace (sigma,p_imp,a_imp,rho,p_drop), ajustado SOLO en train]", [tuple(round(float(v), 3) for v in p) if p else None for p in pl])
    for t in args[2:]:
        te = load(t)
        st_te = agg(stats(te))
        ssim = agg(stats(synth(anchors, len(te), sg, po, st_tr["zero"], 3)))
        if te.shape[1] != tr.shape[1]:
            raise SystemExit(f"{t}: nº de enlaces distinto del train")
        print(f"\n[HOLDOUT {t.split('/')[-1]}]  filas={len(te)} enlaces={te.shape[1]}")
        print(f"  {'':8}{'sd':>8}{'mad':>8}{'zero':>8}{'out':>8}{'lag1':>8}")
        for lab, v in (("test real", st_te), ("sim", ssim), ("train real", st_tr)):
            print(f"  {lab:10}" + "".join(f"{v[k]:8.4f}" for k in ("sd", "mad", "zero", "out", "lag1")))
        if heavy:
          s2 = agg(stats(synth2(len(te), te.shape[1], *p2[:2], p2[2], p2[3], st_tr["zero"], 3)))
          print(f"  {'sim2':10}" + "".join(f"{s2[k]:8.4f}" for k in ("sd", "mad", "zero", "out", "lag1")))
          e2 = relerr(s2, st_te)
          print("  err rel sim2 vs test:", {k: round(v, 2) for k, v in e2.items()})
        if perlink:
            s3 = agg(stats(synth_perlink(len(te), pl, 3)))
            print(f"  {'sim3':10}" + "".join(f"{s3[k]:8.4f}" for k in ("sd", "mad", "zero", "out", "lag1")))
            print("  err rel sim3 vs test:", {k: round(v, 2) for k, v in relerr(s3, st_te).items()})
        es, er = relerr(ssim, st_te), relerr(st_tr, st_te)
        print("  err rel sim vs test :", {k: round(v, 2) for k, v in es.items()})
        print("  err rel real-real   :", {k: round(v, 2) for k, v in er.items()}, "(linea base empirica real-real)")


if __name__ == "__main__":
    main()
