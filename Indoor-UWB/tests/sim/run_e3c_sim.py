#!/usr/bin/env python3
"""E3c SIMULADO: z con anclas a dos alturas frente a geometria coplanar.

No es una campana real ni valida hardware: usa el tunel de viento
(``wind_tunnel.py``) y los pisos sinteticos de ``houses/``. Compara RMSE,
sesgo y P95 de z (y la tasa de fix) entre:

- ``mixed``: anclas a dos alturas (layout tal cual; una baja <=0.8 m y una
  alta >=2.0 m, como exige el protocolo E1/E3c),
- ``coplanar``: las mismas anclas con TODAS las z iguales (z no resoluble;
  el solver rechaza el fix y cae al prior).

Salida JSON con etiqueta SIMULATED y semillas fijas. Uso:

    python3 tests/sim/run_e3c_sim.py --out e3c.json
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import wind_tunnel as wt  # noqa: E402

DEFAULT_HOUSE = HERE / "houses" / "layouts" / "es_t2_65.json"
EVIDENCE = "SIMULATED"


def coplanar_house(house, z=None):
    """Copia normalizada con todas las anclas a la misma altura."""
    out = copy.deepcopy(house)
    heights = [float(a[2]) for a in out["anchors"]]
    target = (sum(heights) / len(heights)) if z is None else float(z)
    anchors = []
    for anchor in out["anchors"]:
        anchors.append([float(anchor[0]), float(anchor[1]), target])
    out["anchors"] = anchors
    return out


def _summary(result):
    summary = result["summary"]
    return {key: summary[key] for key in
            ("rmse_xy", "rmse_z", "bias_z", "p95_z", "fix_rate")}


def run_e3c(house_path=None, trajectory="static", duration=20.0, rate_hz=2.0,
            seeds=(0, 1, 2), static_position=None, z=2.0, sigma_los=0.05,
            p_nlos=0.0, p_drop=0.0):
    house_path = Path(house_path) if house_path else DEFAULT_HOUSE
    mixed = wt.load_house(str(house_path))
    coplanar = coplanar_house(mixed)
    common = dict(trajectory=trajectory, duration=duration, rate_hz=rate_hz,
                  seeds=list(seeds), static_position=static_position, z=z,
                  sigma_los=sigma_los, p_nlos=p_nlos, p_drop=p_drop)
    mixed_result = wt.run_wind_tunnel(mixed, **common)
    cop_result = wt.run_wind_tunnel(coplanar, **common)
    mix, cop = _summary(mixed_result), _summary(cop_result)

    def mean(field):
        return mix[field]["mean"]

    delta = {
        "rmse_z_mixed_minus_coplanar": mean("rmse_z") - cop["rmse_z"]["mean"],
        "bias_z_mixed_minus_coplanar": mean("bias_z") - cop["bias_z"]["mean"],
        "p95_z_mixed_minus_coplanar": mean("p95_z") - cop["p95_z"]["mean"],
        "fix_rate_mixed_minus_coplanar": mean("fix_rate") - cop["fix_rate"]["mean"],
    }
    return {
        "schema": "lazarillo/sim/e3c/1",
        "evidence": EVIDENCE,
        "label": "SIMULATED: no es una campana real ni prueba hardware",
        "warning": ("Geometria y rangos sinteticos. Un resultado positivo aqui "
                    "NO valida z en una vivienda ni sustituye E1/E3c real; "
                    "las cifras de aceptacion siguen pendientes (PROTOCOLO_Z.md)."),
        "house": {"name": mixed["name"], "source": mixed["source"]},
        "trajectory": {"kind": trajectory, "duration_s": float(duration),
                       "rate_hz": float(rate_hz), "z_requested_m": z},
        "seeds": [int(s) for s in seeds],
        "mixed_heights": {
            "anchors_z": [float(a[2]) for a in mixed["anchors"]],
            "z_span_m": float(max(a[2] for a in mixed["anchors"])
                              - min(a[2] for a in mixed["anchors"])),
            "summary": mix,
        },
        "coplanar": {
            "anchors_z": [float(a[2]) for a in coplanar["anchors"]],
            "z_span_m": 0.0,
            "summary": cop,
        },
        "delta": delta,
        "reading": {
            "z_resolvable_mixed": mix["fix_rate"]["mean"] > 0.5,
            "z_resolvable_coplanar": cop["fix_rate"]["mean"] > 0.5,
            "mixed_better_rmse_z": (mix["rmse_z"]["mean"] is not None
                                    and cop["rmse_z"]["mean"] is not None
                                    and mix["rmse_z"]["mean"] < cop["rmse_z"]["mean"]),
        },
        "per_seed": {"mixed": mixed_result["results"],
                     "coplanar": cop_result["results"]},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="E3c SIMULADO: z dos alturas vs coplanar (sin hardware)")
    parser.add_argument("--house", default=str(DEFAULT_HOUSE))
    parser.add_argument("--trajectory", default="static",
                        choices=wt.TRAJECTORIES)
    parser.add_argument("--duration", type=float, default=20.0)
    parser.add_argument("--rate", type=float, default=2.0)
    parser.add_argument("--seeds", default="0,1,2")
    parser.add_argument("--z", type=float, default=2.0)
    parser.add_argument("--sigma-los", type=float, default=0.05)
    parser.add_argument("--p-nlos", type=float, default=0.0)
    parser.add_argument("--p-drop", type=float, default=0.0)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]
    result = run_e3c(args.house, trajectory=args.trajectory,
                     duration=args.duration, rate_hz=args.rate, seeds=seeds,
                     z=args.z, sigma_los=args.sigma_los, p_nlos=args.p_nlos,
                     p_drop=args.p_drop)
    payload = json.dumps(wt._json_safe(result), indent=2, sort_keys=True,
                         allow_nan=False)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
