#!/usr/bin/env python3
"""test_blend.py - guarda de la mezcla de estimadores [SIMULADO].

Comprueba:
  1. Unitario del modulo portable blend_estimator (fallbacks, histeresis,
     pesos acotados, validacion de config) - sin compilar nada.
  2. Reproducibilidad: dos ejecuciones (escenario pista) dan metricas de la
     mezcla IDENTICAS (mismas semillas, pipeline y filtros fijos).
  3. Coherencia: la fila firmware de ese escenario esta dentro de las
     tolerancias del baseline del banco results/scenario_bench_baseline.json
     (misma funcion de tolerancia; no crea un golden nuevo).
  4. Sanidad: fix_rate en (0,1], nan == 0; la mascara de la mezcla es la
     union de las de firmware y EKF (fix_rate >= la de cada componente).
  5. Protocolo honesto: semillas del retenido disjuntas de las del banco
     (y del +7 del modelo de pared) y el criterio/rejilla son los declarados.

Uso: python3 host/tuning/blend/test_blend.py   (desde tests/ o cualquier cwd)
"""
import json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "..", "sim")))

import compare_scenarios as cs                     # noqa: E402
import scenario_bench as sb                        # noqa: E402
from blend_estimator import BlendConfig, BlendEstimator  # noqa: E402
import evaluate_blend as eb                        # noqa: E402
from dw3000_sim import RangeSim                    # noqa: E402

SKETCH = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..",
                                       "firmware", "tag", "uwb_tag", "uwb_tag.ino"))
TEST_SCENARIO = "pista"
failures = []


def check(cond, name):
    print("%s  %s" % ("PASS " if cond else "FAIL ", name))
    if not cond:
        failures.append(name)


def unit_tests():
    b = BlendEstimator(BlendConfig("axis"))
    check(b.step(None, None) == (0.0, 0.0, 0.0, 0), "unit: sin fixes -> sin fix")
    check(b.step((1, 2, 1.2), None) == (1, 2, 1.2, 1), "unit: solo firmware")
    check(b.step(None, (9, 9, 0.5)) == (9, 9, 0.5, 1), "unit: solo alternativo")
    check(b.step((1, 2, 1.2), (1.4, 2.4, 0.5)) == (1.4, 2.4, 1.2, 1),
          "unit: axis = XY alt + Z firmware")
    g = BlendEstimator(BlendConfig("speed_gate", v_gate=2.0, v_hyst=0.3))
    seq = [g.step((0, 0, 1.2), (9, 9, 0.5), alt_speed=v)[0]
           for v in (1.0, 2.5, 1.8, 1.0)]
    check(seq == [0.0, 9.0, 9.0, 0.0], "unit: speed_gate con histeresis")
    g.reset()
    check(g.step((0, 0, 1.2), (9, 9, 0.5), alt_speed=1.8)[0] == 0.0,
          "unit: reset limpia la histeresis")
    w = BlendEstimator(BlendConfig("innov_weight", i0=0.5))
    w0 = w.step((0, 0, 1.2), (2, 0, 0.5), alt_innov=0.0)[0]
    w1 = BlendEstimator(BlendConfig("innov_weight", i0=0.5)).step(
        (0, 0, 1.2), (2, 0, 0.5), alt_innov=0.5)[0]
    w2 = BlendEstimator(BlendConfig("innov_weight", i0=0.5)).step(
        (0, 0, 1.2), (2, 0, 0.5), alt_innov=50.0)[0]
    check(w0 == 2.0 and 0.9 < w1 < 1.1 and w2 < 0.01,
          "unit: innov_weight decrece con la innovacion")
    r = BlendEstimator(BlendConfig("rms_weight", r0=0.3))
    check(r.step((0, 0, 1.2), (2, 0, 0.5), gn_rms=0.0)[0] == 2.0 and
          r.step((0, 0, 1.2), (2, 0, 0.5), gn_rms=0.3)[0] == 0.0,
          "unit: rms_weight 1->0 en [0,r0]")
    for bad in (dict(mode="nope"), dict(mode="speed_gate", v_gate=1.0, v_hyst=1.0),
                dict(mode="innov_weight", i0=0.0), dict(mode="rms_weight", r0=-1.0)):
        try:
            BlendConfig(**bad)
            check(False, "unit: config invalida rechazada %s" % bad)
        except ValueError:
            check(True, "unit: config invalida rechazada %s" % bad)
    d = BlendConfig("speed_gate", v_gate=2.5).as_dict()
    check(BlendConfig.from_dict(d).as_dict() == d, "unit: config round-trip dict")


def run_once(workdir, params):
    sc = sb.SCENARIOS[TEST_SCENARIO]
    built = sb.build_pipeline(SKETCH, sb.GEOMS[sc["geom"]], workdir, sc["geom"])
    ch = sb.CHANNELS[sc["channel"]]
    sim = RangeSim(sb.GEOMS[sc["geom"]], seed=sc["seed"], **ch)
    lines, truth = sb.gen_lines(sc, sim)
    cycles = cs.parse_cycles(lines)
    out_firm = sb.run_pipe(built, lines)
    m_firm = sb.compute_metrics(truth, out_firm, speed_seg=sc.get("speed_seg", False))
    fw_pts = [None if o[3] != 1 else (o[0], o[1], o[2]) for o in out_firm]
    fixes, rms, _n = eb.gn_features(sb.GEOMS[sc["geom"]], cycles)
    mask_gn = [p is not None for p in fixes]
    ekf_pts, spds, innovs = eb.run_ekf_probe(fixes, params)
    m_ekf = cs.metrics_of(truth, [p or (0, 0, 0) for p in ekf_pts], mask_gn,
                          sc.get("speed_seg", False))
    est, mask = eb.run_blend(fw_pts, ekf_pts, spds, innovs, rms, dict(mode="axis"))
    m_blend = cs.metrics_of(truth, est, mask, sc.get("speed_seg", False))
    return m_firm, m_ekf, m_blend


def main():
    unit_tests()

    tune_seeds = {sc["seed"] for sc in sb.SCENARIOS.values()}
    tune_seeds |= {s + 7 for s in tune_seeds}
    ho_seeds = {sc["seed"] for sc, _ in eb.HELDOUT.values()}
    ho_seeds |= {s + 7 for s in ho_seeds}
    check(not (tune_seeds & ho_seeds),
          "protocolo: semillas retenidas %s disjuntas del banco" % sorted(ho_seeds))
    check(eb.WIN_RULE["mean_cep95_mejora_min"] > 0 and len(eb.CANDIDATES) == 13,
          "protocolo: rejilla y regla de victoria declaradas")

    ekf_params = {k: v["ekf_params"] for k, v in json.load(
        open(os.path.join(HERE, "..", "results", "tuning_compare.json"),
             encoding="utf-8"))["scenarios"].items()}
    check(TEST_SCENARIO in ekf_params, "ekf_params de %s en tuning_compare.json"
          % TEST_SCENARIO)

    with tempfile.TemporaryDirectory(prefix="blend_test.") as w1, \
         tempfile.TemporaryDirectory(prefix="blend_test.") as w2:
        f1, e1, b1 = run_once(w1, ekf_params[TEST_SCENARIO])
        f2, e2, b2 = run_once(w2, ekf_params[TEST_SCENARIO])
        check(b1 == b2, "reproducibilidad: metricas de la mezcla identicas")
        check(f1 == f2 and e1 == e2, "reproducibilidad: firmware y ekf identicos")

        base_path = sb.BASELINE_PATH
        check(os.path.exists(base_path), "existe scenario_bench_baseline.json")
        if os.path.exists(base_path):
            base = json.load(open(base_path, encoding="utf-8"))
            bm = base["scenarios"].get(TEST_SCENARIO, {}).get("metrics")
            bad = []
            if bm is not None:
                for k, v in f1.items():
                    if k in ("cycles", "clamp_rate"):
                        continue
                    ok, msg = sb.check_metric(k, v, bm.get(k))
                    if not ok:
                        bad.append(msg)
            check(bm is not None and not bad,
                  "%s firmware dentro de tolerancias del baseline%s"
                  % (TEST_SCENARIO, (": " + "; ".join(bad)) if bad else ""))

        for name, m in (("firmware", f1), ("ekf", e1), ("blend", b1)):
            check(0.0 < m["fix_rate"] <= 1.0, "%s: fix_rate en (0,1]" % name)
            check(m["nan"] == 0, "%s: sin NaN" % name)
        check(b1["fix_rate"] >= max(f1["fix_rate"], e1["fix_rate"]) - 1e-9,
              "blend: fix_rate = union de componentes (%.3f >= %.3f/%.3f)"
              % (b1["fix_rate"], f1["fix_rate"], e1["fix_rate"]))

    print("\n%s" % ("BLEND TEST: ALL PASS" if not failures
                    else "BLEND TEST: %d FAILURES" % len(failures)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
