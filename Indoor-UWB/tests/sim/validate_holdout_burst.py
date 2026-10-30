#!/usr/bin/env python3
"""validate_holdout_burst.py - modelo de EPISODIOS por enlace frente a CSV reales.

Hallazgo [medido, CSV real]: los outliers de la primera diferencia llegan en
rachas (P(outlier | outlier previo) = 0.3-0.67 por enlace) mientras que el sim
con ruido iid da 0.0-0.13, y el p99 de |dif| real es ~10 cm frente a ~6 cm del
sim. Los enlaces no coinciden entre si (ver informe), asi que son episodios
por enlace, no un evento comun.
Modelo [simulado]: ruido gaussiano sigma + por enlace un Markov de 2 estados
(p_start, p_stay) que anade un sesgo de episodio b ~ N(mu_b, sd_b) mantenido
durante el episodio. Parametros (sigma, p_start, p_stay, mu_b) ajustados SOLO
con train (trayectoria de train); evaluacion en tests no vistos con la
trayectoria de ESA sesion como entrada (misma limitacion que
validate_holdout_replay.py: no es prediccion ciega). Mismo filtro real del firmware.
Metricas por separado: sd, mad, zero, out, lag1 + clust=P(out|out previo) y p99.
Uso: validate_holdout_burst.py <sketch> <train.csv> <test.csv> [<test2.csv>...]
"""
import sys
import numpy as np
from dw3000_sim import load_anchors
from firmware_filter_ref import FirmwareDistFilter
from validate_holdout import load, stats, relerr, check_disjoint
from validate_holdout_replay import track, Z_ASSUMED

KEYS = ("sd", "mad", "zero", "out", "lag1", "clust", "p99")


def stats_ext(rows):
    base = stats(rows)
    res = []
    for i, st in enumerate(base):
        if st is None:
            res.append(None); continue
        x = rows[:, i]; ok = (x[1:] > 0) & (x[:-1] > 0)
        d = (x[1:] - x[:-1])[ok]
        big = np.abs(d - np.median(d)) > 4 * st["mad"]
        st = dict(st)
        st["clust"] = float((big[:-1] & big[1:]).sum() / max(big[:-1].sum(), 1))
        st["p99"] = float(np.percentile(np.abs(d), 99))
        res.append(st)
    return res


def agg(st):
    ok = [s for s in st if s]
    if not ok:
        raise SystemExit("ningun enlace con datos suficientes")
    return {k: float(np.median([s[k] for s in ok])) for k in KEYS}


def rel(a, b):
    floors = {"sd": .005, "mad": .005, "zero": .01, "out": .01, "lag1": .1, "clust": .05, "p99": .01}
    return {k: abs(a[k] - b[k]) / max(abs(b[k]), floors[k]) for k in KEYS}


def synth(anchors, tr, sigma, p_start, p_stay, mu_b, p_drop, seed):
    rng = np.random.default_rng(seed)
    A = np.array(anchors); n = len(A)
    df = FirmwareDistFilter(n)
    ep = np.zeros(n, bool); bias = np.zeros(n)
    rows = []
    for x, y in tr:
        d = np.sqrt((x - A[:, 0]) ** 2 + (y - A[:, 1]) ** 2 + (Z_ASSUMED - A[:, 2]) ** 2)
        start = (~ep) & (rng.random(n) < p_start)
        stay = ep & (rng.random(n) < p_stay)
        newb = start
        bias = np.where(newb, rng.normal(mu_b, 0.5 * abs(mu_b) + 1e-9, n), bias)
        ep = start | stay
        meas = d + rng.normal(0, sigma, n) + np.where(ep, bias, 0.0)
        drop = rng.random(n) < p_drop
        rows.append([0.0 if drop[i] else df.update(i, meas[i]) for i in range(n)])
    return np.array(rows)


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    sketch, train, tests = sys.argv[1], sys.argv[2], sys.argv[3:]
    check_disjoint(train, tests)
    anchors = load_anchors(sketch)
    tr = load(train); st_tr = agg(stats_ext(tr)); ttr = track(train)
    best = None
    for sg in (0.02, 0.03, 0.04, 0.05, 0.06):
        for ps in (0.003, 0.006, 0.01, 0.02, 0.03):
            for pk in (0.5, 0.7, 0.8, 0.9, 0.95):
                for mu in (0.03, 0.05, 0.08, 0.12, 0.2):
                    e = rel(agg(stats_ext(synth(anchors, ttr, sg, ps, pk, mu, st_tr["zero"], 1))), st_tr)
                    sc = sum(e.values())
                    if best is None or sc < best[0]:
                        best = (sc, sg, ps, pk, mu)
    _, sg, ps, pk, mu = best
    print(f"[CSV real] train {train.split('/')[-1]}: {len(tr)} filas x {tr.shape[1]} enlaces")
    print(f"[ajuste SOLO en train] sigma={sg} p_start={ps} p_stay={pk} mu_b={mu} m")
    for t in tests:
        te = load(t)
        if te.shape[1] != tr.shape[1]:
            raise SystemExit(f"{t}: nº de enlaces distinto del train")
        tt = track(t)
        if len(tt) != len(te):
            raise SystemExit(f"{t}: filas de trayectoria y distancias no coinciden")
        st_te = agg(stats_ext(te)); ss = agg(stats_ext(synth(anchors, tt, sg, ps, pk, mu, st_tr["zero"], 3)))
        print(f"\n[HOLDOUT {t.split('/')[-1]}] filas={len(te)} enlaces={te.shape[1]} (trayectoria de ESTA sesion como entrada)")
        print(f"  {'':10}" + "".join(f"{k:>8}" for k in KEYS))
        for lab, v in (("test real", st_te), ("sim burst", ss), ("train real", st_tr)):
            print(f"  {lab:10}" + "".join(f"{v[k]:8.4f}" for k in KEYS))
        print("  err rel sim vs test :", {k: round(v, 2) for k, v in rel(ss, st_te).items()})
        print("  err rel real-real   :", {k: round(v, 2) for k, v in rel(st_tr, st_te).items()}, "(linea base empirica)")


if __name__ == "__main__":
    main()
