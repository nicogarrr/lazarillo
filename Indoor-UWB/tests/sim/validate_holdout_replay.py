#!/usr/bin/env python3
"""validate_holdout_replay.py - holdout con REPLAY de trayectoria y filtro del firmware.

Diferencia con validate_holdout.py: el sim se alimenta con la trayectoria x,y
SUAVIZADA (media movil 21 filas) de la sesion evaluada, porque el tag real no
esta quieto (std x,y ~0.1 m) y eso explica gran parte de la autocorrelacion
de la primera diferencia. z fija = Z_ASSUMED (z de los CSV es salida del solver,
no verdad de terreno).
LIMITE DE HONESTIDAD: x,y salen de resolver los mismos rangos del test, asi que
esto NO es una prediccion ciega; es "dada la trayectoria, el ruido simulado
reproduce las estadisticas?". sigma_los y p_out se calibran SOLO con train
(con su propia trayectoria). Sin hardware. Etiqueta: [CSV real] / [simulado].
Metricas por separado, sin resumir en un % de fidelidad. Linea base empirica
real-real = usar la sesion de entrenamiento real como modelo del test.

Uso: validate_holdout_replay.py <sketch> <train.csv> <test.csv> [<test2.csv>...]
"""
import csv as csvmod
import sys
import numpy as np
from dw3000_sim import RangeSim, load_anchors
from firmware_filter_ref import FirmwareDistFilter
from validate_holdout import load, stats, agg, relerr, check_disjoint

Z_ASSUMED = 1.0
WIN = 21
KEYS = ("sd", "mad", "zero", "out", "lag1")


def track(path):
    xy = []
    with open(path, newline="") as f:
        for ln, r in enumerate(csvmod.DictReader(f), start=2):
            try:
                xy.append([float(r["x"]), float(r["y"])])
            except (KeyError, TypeError, ValueError):
                raise SystemExit(f"{path}: linea {ln}, x/y ausentes o invalidos")
    xy = np.array(xy)
    if not np.isfinite(xy).all() or len(xy) < WIN:
        raise SystemExit(f"{path}: trayectoria invalida")
    k = np.ones(WIN) / WIN
    pad = WIN // 2
    xp = np.pad(xy, ((pad, pad), (0, 0)), mode="edge")   # sin bordes a cero
    return np.stack([np.convolve(xp[:, j], k, mode="valid") for j in range(2)], 1)


def synth(anchors, tr, sigma, p_out, p_drop, seed):
    sim = RangeSim(anchors, sigma_los=sigma, p_out=p_out, p_drop=p_drop, seed=seed)
    df = FirmwareDistFilter(len(anchors))
    rows = []
    for x, y in tr:
        d, s, r = sim.cycle(x, y, Z_ASSUMED)
        rows.append([df.update(i, d[i]) if (r[i] and d[i] > 0) else 0.0 for i in range(len(anchors))])
    return np.array(rows)


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    sketch, train, tests = sys.argv[1], sys.argv[2], sys.argv[3:]
    check_disjoint(train, tests)
    anchors = load_anchors(sketch)
    tr_rows = load(train)
    st_tr = agg(stats(tr_rows))
    ttr = track(train)
    if len(ttr) != len(tr_rows):
        raise SystemExit("train: filas de trayectoria y distancias no coinciden")
    best = None
    for sg in (0.02, 0.03, 0.04, 0.05, 0.065, 0.08):
        for po in (0.0, 0.01, 0.02, 0.04, 0.08):
            e = relerr(agg(stats(synth(anchors, ttr, sg, po, st_tr["zero"], 1))), st_tr)
            sc = e["sd"] + e["mad"] + e["out"] + e["lag1"]
            if best is None or sc < best[0]:
                best = (sc, sg, po)
    _, sg, po = best
    print(f"[CSV real] train {train.split('/')[-1]}: {len(tr_rows)} filas x {tr_rows.shape[1]} enlaces")
    print(f"[ajuste SOLO en train, trayectoria de train] sigma_los={sg} p_out={po} p_drop={st_tr['zero']:.4f}")
    for t in tests:
        te = load(t)
        if te.shape[1] != tr_rows.shape[1]:
            raise SystemExit(f"{t}: nº de enlaces distinto del train")
        tt = track(t)
        if len(tt) != len(te):
            raise SystemExit(f"{t}: filas de trayectoria y distancias no coinciden")
        st_te = agg(stats(te))
        ss = agg(stats(synth(anchors, tt, sg, po, st_tr["zero"], 3)))
        print(f"\n[HOLDOUT {t.split('/')[-1]}] filas={len(te)} enlaces={te.shape[1]}  (trayectoria de ESTA sesion como entrada)")
        print(f"  {'':10}" + "".join(f"{k:>8}" for k in KEYS))
        for lab, v in (("test real", st_te), ("sim replay", ss), ("train real", st_tr)):
            print(f"  {lab:10}" + "".join(f"{v[k]:8.4f}" for k in KEYS))
        print("  err rel sim vs test :", {k: round(v, 2) for k, v in relerr(ss, st_te).items()})
        print("  err rel real-real   :", {k: round(v, 2) for k, v in relerr(st_tr, st_te).items()}, "(linea base empirica)")


if __name__ == "__main__":
    main()
