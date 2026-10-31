#!/usr/bin/env python3
"""test_tuning_bench.py - guarda de la comparativa de estimadores (brecha 7).

Comprueba, con las semillas fijas del banco [SIMULADO]:
  1. Reproducibilidad: dos ejecuciones de la comparativa (casa_ha, pista) dan
     metricas IDENTICAS (mismas semillas, mismo pipeline, filtros fijos).
  2. Coherencia con el banco: la fila `firmware` de cada escenario esta dentro
     de las tolerancias del baseline existente results/scenario_bench_baseline.json
     (misma funcion de tolerancia del banco; no crea un golden nuevo).
  3. Port C++: lkalman (LazarilloKalman) y ekf (referencia numpy) con los
     mismos parametros y entradas difieren < 2 cm en mediana (float vs double).
  4. Sanidad: fix_rate en (0,1], nan == 0 en todas las filas.
  5. gtsam: si no esta instalado se reporta SKIP (dependencia opcional); si
     lo esta, corre con 300 ciclos y las metricas son finitas.

Uso: python3 test_tuning_bench.py [--gtsam-python PY]  (desde tests/ o desde
cualquier cwd; compila en un workdir temporal).
"""
import argparse, json, math, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "sim")))

import compare_scenarios as cs   # noqa: E402
import scenario_bench as sb      # noqa: E402
import numpy as np               # noqa: E402

SKETCH = os.path.normpath(os.path.join(HERE, "..", "..", "..", "firmware", "tag", "uwb_tag", "uwb_tag.ino"))
SCENARIOS = ["casa_ha", "pista"]

failures = []


def check(cond, name):
    print("%s  %s" % ("PASS " if cond else "FAIL ", name))
    if not cond:
        failures.append(name)


def run_once(workdir):
    built, lk = {}, cs.build_lkalman(workdir)
    res = {}
    for name in SCENARIOS:
        sc = sb.SCENARIOS[name]
        g = sc["geom"]
        if g not in built:
            built[g] = sb.build_pipeline(SKETCH, sb.GEOMS[g], workdir, g)
        ch = sb.CHANNELS[sc["channel"]]
        sim = cs.RangeSim(sb.GEOMS[g], seed=sc["seed"], **ch)
        lines, truth = sb.gen_lines(sc, sim)
        cycles = cs.parse_cycles(lines)
        speed_seg = sc.get("speed_seg", False)
        m_firm = sb.compute_metrics(truth, sb.run_pipe(built[g], lines), speed_seg=speed_seg)
        fixes, mask = cs.gn_fixes(sb.GEOMS[g], cycles)
        est_ekf = cs.run_ekf(fixes, cs.DEFAULT_PARAMS)
        est_lk = cs.run_lkalman(lk, fixes, cs.DEFAULT_PARAMS)
        res[name] = dict(firmware=m_firm,
                         ekf=cs.metrics_of(truth, est_ekf, mask, speed_seg),
                         lkalman=cs.metrics_of(truth, est_lk, mask, speed_seg),
                         est_ekf=est_ekf, est_lk=est_lk, fixes=fixes, mask=mask,
                         truth=truth, cycles=cycles, anchors=sb.GEOMS[g],
                         speed_seg=speed_seg)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gtsam-python", default=None)
    a = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="tuning_test.") as w1, \
         tempfile.TemporaryDirectory(prefix="tuning_test.") as w2:
        r1 = run_once(w1)
        r2 = run_once(w2)

        # 1. reproducibilidad bit a bit de las metricas
        for name in SCENARIOS:
            for alt in ("firmware", "ekf", "lkalman"):
                check(r1[name][alt] == r2[name][alt],
                      "%s/%s: metricas identicas entre ejecuciones" % (name, alt))

        # 2. coherencia firmware vs baseline del banco (misma tolerancia)
        base_path = sb.BASELINE_PATH
        check(os.path.exists(base_path), "existe scenario_bench_baseline.json")
        if os.path.exists(base_path):
            base = json.load(open(base_path, encoding="utf-8"))
            for name in SCENARIOS:
                bm = base["scenarios"].get(name, {}).get("metrics")
                check(bm is not None, "%s esta en el baseline" % name)
                if bm is None:
                    continue
                bad = []
                for k, v in r1[name]["firmware"].items():
                    if k in ("cycles", "clamp_rate"):
                        continue
                    ok, msg = sb.check_metric(k, v, bm.get(k))
                    if not ok:
                        bad.append(msg)
                check(not bad, "%s firmware dentro de tolerancias del baseline%s"
                      % (name, (": " + "; ".join(bad)) if bad else ""))

        # 3. port C++ == referencia numpy (float vs double)
        for name in SCENARIOS:
            diffs = []
            for e_n, e_c in zip(r1[name]["est_ekf"], r1[name]["est_lk"]):
                diffs.append(math.dist(e_n, e_c))
            med = float(np.median(diffs))
            p95 = float(np.percentile(diffs, 95))
            check(med < 0.02 and p95 < 0.10,
                  "%s: lkalman ~= ekf (mediana %.4f m, p95 %.4f m)" % (name, med, p95))

        # 4. sanidad
        for name in SCENARIOS:
            for alt in ("firmware", "ekf", "lkalman"):
                m = r1[name][alt]
                check(0.0 < m["fix_rate"] <= 1.0, "%s/%s: fix_rate en (0,1] (%.3f)"
                      % (name, alt, m["fix_rate"]))
                check(m["nan"] == 0, "%s/%s: sin NaN" % (name, alt))

        # 5. gtsam opcional
        py = a.gtsam_python or sys.executable
        sc1 = r1[SCENARIOS[0]]
        res = cs.run_gtsam(py, sc1["anchors"], sc1["cycles"], sc1["fixes"], 300, w1)
        if res is None:
            print("SKIP  gtsam no instalado en %s (dependencia opcional)" % py)
        else:
            est, t_solve, n = res
            m = cs.metrics_of(sc1["truth"][:n], [tuple(e) for e in est],
                              sc1["mask"][:n], sc1["speed_seg"])
            ok = all(math.isfinite(v) for k, v in m.items()
                     if isinstance(v, float) and not math.isnan(v) or v is None
                     for v in [v if v is not None else 0.0])
            check(ok and m["fix_rate"] > 0.9,
                  "gtsam (n=%d): metricas finitas, fix_rate %.2f" % (n, m["fix_rate"]))

    print("\n%s" % ("TUNING BENCH TEST: ALL PASS" if not failures
                    else "TUNING BENCH TEST: %d FAILURES" % len(failures)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
