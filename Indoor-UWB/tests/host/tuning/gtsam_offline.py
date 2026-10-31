#!/usr/bin/env python3
"""gtsam_offline.py - helper aislado para la comparativa: suavizado batch con
GTSAM (modules/fusion_gtsam). Se ejecuta con el python que tenga gtsam (la
rueda PyPI 4.2 exige numpy<2, distinto del entorno del banco), por eso es un
proceso aparte que recibe y devuelve JSON plano. [SIMULADO, analisis offline]

Uso: gtsam_offline.py <in.json> <out.json>
  in.json : {anchors: [[x,y,z]...], cycles: [[[d...],[s...],[r...]]...],
             init: [[x,y,z]|null ...], gtsam_mod: ruta a modules/fusion_gtsam}
  out.json: {est: [[x,y,z]...], t_solve: segundos}
"""
import json
import sys

import numpy as np


def main():
    inp, outp = sys.argv[1], sys.argv[2]
    data = json.load(open(inp))
    sys.path.insert(0, data["gtsam_mod"])
    import gtsam_smooth as gs

    anchors = [tuple(a) for a in data["anchors"]]
    cycles = [(np.array(c[0]), np.array(c[1]), np.array(c[2])) for c in data["cycles"]]
    # smooth() llama gn_init(anchors, d, idx) una vez por ciclo con >=4
    # anclas, EN ORDEN de ciclo: el k-esimo fix precalculado corresponde a la
    # k-esima llamada.
    inits = [p for c, p in zip(data["cycles"], data["init"])
             if sum(1 for v in c[2] if v) >= 4]
    mean_anchor = np.mean(np.array(anchors), axis=0)
    calls = [0]

    def gn_init(_anchors, _d, _idx):
        p = inits[calls[0]] if calls[0] < len(inits) else None
        calls[0] += 1
        return np.array(p, dtype=float) if p is not None else mean_anchor

    est, t_solve = gs.smooth(anchors, cycles, gn_init=gn_init)
    json.dump({"est": [[float(v) for v in e] for e in est],
               "t_solve": t_solve}, open(outp, "w"))


if __name__ == "__main__":
    main()
