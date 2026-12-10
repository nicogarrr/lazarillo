#!/usr/bin/env python3
"""evaluate_blend.py - evaluacion HONESTA de la mezcla de estimadores.

Protocolo (declarado aqui y en README.md ANTES de mirar el retenido):

  AFINADO  : los 5 escenarios del banco (scenario_bench.SCENARIOS) con sus
             semillas originales (101-105) - los mismos datos donde PR #181
             afino los EKF. Aqui se eligen los parametros de la mezcla
             (rejilla fija CANDIDATES, criterio fijo: min cep95_xy medio,
             desempate rmse_z medio).
  RETENIDO : 6 variantes NO usadas para afinar: semillas nuevas
             (2101-2106, disjuntas de 101-105 y de seed+7 del modelo de
             pared), fases de trayectoria desplazadas donde la metrica no
             depende del instante absoluto, y un escenario nuevo
             (pista_lenta: 3.2 m/s, cortes cada 2.6 s, direcciones distintas)
             que prueba generalizacion de regimen. Los parametros EKF del
             retenido son los afinados en su escenario base (los de
             results/tuning_compare.json); la mezcla usa EXACTAMENTE la
             configuracion ganadora del afinado, congelada.

  Regla de victoria (contra firmware, en el retenido; margen pre-declarado):
    1. mejora media de cep95_xy >= 5% respecto a firmware, Y
    2. ningun escenario retenido empeora cep95_xy > 2% respecto a firmware, Y
    3. ningun escenario retenido empeora rmse_z  > 2% respecto a firmware.
  Se reporta ademas la mezcla contra ekf y lkalman (mismos params afinados).
  Aunque gane, el firmware SIGUE siendo el default: este carril no toca
  firmware y cualquier adopcion necesita la verdad-terreno de la brecha 4.

TODO [SIMULADO]: mismas lineas de rangos del banco (semillas fijas), mismos
canales y geometrias declaradas; no es evidencia en hardware
(docs/FIDELIDAD_TUNEL.md). La verdad-terreno retenida fisica es la brecha 4.

Uso:
  evaluate_blend.py --sketch <uwb_tag.ino> --workdir <dir>
      [--tuning-compare host/tuning/results/tuning_compare.json]
      [--out results/blend_compare.json]
"""
import argparse, json, math, os, pickle, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TUNING = os.path.normpath(os.path.join(HERE, ".."))
SIM = os.path.normpath(os.path.join(HERE, "..", "..", "..", "sim"))
sys.path.insert(0, TUNING)
sys.path.insert(0, SIM)

import compare_scenarios as cs                     # noqa: E402
import evaluate_alternatives as ea                 # noqa: E402
import scenario_bench as sb                        # noqa: E402
from blend_estimator import BlendConfig, BlendEstimator, MODES  # noqa: E402
from dw3000_sim import RangeSim                    # noqa: E402

TUNE_NAMES = list(sb.SCENARIOS)  # casa_ha, casa_nlos, casa_ancianos, pista, pista_nlos
HELDOUT_SEED_BASE = 2100         # retenido: 2101..2106 (disjunto de 101..105 y 108..112)

# Rejilla FIJA de candidatos de mezcla (declarada antes de correr).
CANDIDATES = [("axis", dict(mode="axis"))]
CANDIDATES += [("speed_gate v=%.1f" % v, dict(mode="speed_gate", v_gate=v))
               for v in (1.0, 1.5, 2.0, 2.5, 3.0)]
CANDIDATES += [("innov i0=%.2f" % i, dict(mode="innov_weight", i0=i))
               for i in (0.25, 0.5, 1.0, 2.0)]
CANDIDATES += [("rms r0=%.2f" % r, dict(mode="rms_weight", r0=r))
               for r in (0.15, 0.3, 0.6)]

# Regla de victoria pre-declarada (margen sobre el conjunto RETENIDO).
WIN_RULE = dict(mean_cep95_mejora_min=0.05,   # mejora media >= 5% vs firmware
                max_empeora_cep95=0.02,       # ningun retenido empeora cep95 > 2%
                max_empeora_rmse_z=0.02)      # ningun retenido empeora rmse_z > 2%


def pista_sprint_lento(t):
    """Escenario NUEVO (no usado en afinado): sprint 3.2 m/s, cortes cada
    2.6 s y otro juego de direcciones. Mismo esquema de rebote con margen
    de 1 m que scenario_bench.pista_sprint."""
    speed, cut = 3.2, 2.6
    seg = int(t // cut); frac = t - seg * cut
    dirs = [(0.8, 0.6), (-0.4, 1.0), (-1.0, -0.6), (0.5, -1.0),
            (1.0, 0.2), (-0.7, 0.7), (0.2, -1.0)]
    x, y = 3.0, 12.0
    for s in range(seg + 1):
        dx, dy = dirs[s % len(dirs)]
        n = math.hypot(dx, dy); vx, vy = speed * dx / n, speed * dy / n
        rem = frac if s == seg else cut
        while rem > 1e-12:
            tx = ((sb.COURT_X - 1.0) - x) / vx if vx > 0 else ((1.0 - x) / vx if vx < 0 else 1e18)
            ty = ((sb.COURT_Y - 1.0) - y) / vy if vy > 0 else ((1.0 - y) / vy if vy < 0 else 1e18)
            tb = min(tx, ty, rem)
            x += vx * tb; y += vy * tb; rem -= tb
            if rem > 1e-9:
                if tb == tx: vx = -vx
                if tb == ty: vy = -vy
    return (x, y, 1.2)


def _shift(fn, off):
    return lambda t: fn(t + off)


def heldout_scenarios():
    """Variantes retenidas: semilla nueva siempre; fase desplazada donde la
    metrica no depende del instante absoluto (casa_ancianos mide el
    asentamiento tras la caida a los 200.6 s -> sin desplazamiento)."""
    out = {}
    spec = [("casa_ha_h", "casa_ha", 2101, 37.0),
            ("casa_nlos_h", "casa_nlos", 2102, 53.0),
            ("casa_ancianos_h", "casa_ancianos", 2103, 0.0),
            ("pista_h", "pista", 2104, 11.0),
            ("pista_nlos_h", "pista_nlos", 2105, 23.0)]
    for name, base, seed, off in spec:
        b = sb.SCENARIOS[base]
        sc = dict(b)
        sc["seed"] = seed
        sc["desc"] = "RETENIDO de %s (seed %d, fase +%.0f s)" % (base, seed, off)
        if off:
            sc["traj"] = _shift(b["traj"], off)
            if b["body"] is not None:
                sc["body"] = _shift(b["body"], off)
        out[name] = (sc, base)
    sc = dict(sb.SCENARIOS["pista"])
    sc["seed"] = 2106
    sc["traj"] = pista_sprint_lento
    sc["desc"] = "RETENIDO nuevo: pista 3.2 m/s, cortes 2.6 s (regimen no visto)"
    out["pista_lenta_h"] = (sc, "pista")
    return out

HELDOUT = heldout_scenarios()


class EKFProbe(ea.EKF):
    """EKF de evaluate_alternatives que ademas expone velocidad e innovacion
    del ultimo ciclo (entradas online de la mezcla)."""
    def __init__(self):
        super().__init__()
        self.last_speed = 0.0
        self.last_innov = None

    def step(self, z):
        if self.init:
            x_pri = self.x[:3] + self.x[3:6] * ea.DT
            self.last_innov = (float(np.linalg.norm(np.asarray(z, dtype=float) - x_pri))
                               if z is not None else None)
        else:
            self.last_innov = 0.0 if z is not None else None
        est = super().step(z)
        self.last_speed = float(np.linalg.norm(self.x[3:6])) if self.init else 0.0
        return est


def run_ekf_probe(fixes, params):
    f = EKFProbe()
    f.q_pos, f.q_vel, f.r_meas = params["q_pos"], params["q_vel"], params["r_meas"]
    pts, spds, innovs = [], [], []
    for p in fixes:
        est = f.step(None if p is None else np.array(p, dtype=float))
        pts.append(None if est is None else tuple(float(v) for v in est))
        spds.append(f.last_speed)
        innovs.append(f.last_innov)
    return pts, spds, innovs


def gn_features(anchors, cycles):
    """(fix o None, rms residual o None, n_anclas) por ciclo, rangos crudos."""
    fixes, rms, nanc = [], [], []
    for d, s, r in cycles:
        idx = [i for i in range(len(d)) if r[i]]
        p = ea.solve_gn(anchors, d, idx) if len(idx) >= 4 else None
        fixes.append(p)
        if p is None:
            rms.append(None); nanc.append(len(idx))
        else:
            res = [math.dist(p, anchors[i]) - d[i] for i in idx]
            rms.append(math.sqrt(sum(e * e for e in res) / len(res)))
            nanc.append(len(idx))
    return fixes, rms, nanc


def run_blend(fw_pts, alt_pts, spds, innovs, rms, cfg):
    b = BlendEstimator(BlendConfig.from_dict(cfg))
    est, mask = [], []
    for fw, alt, v, inn, r in zip(fw_pts, alt_pts, spds, innovs, rms):
        x, y, z, fix = b.step(fw, alt, alt_speed=v, alt_innov=inn, gn_rms=r)
        est.append((x, y, z)); mask.append(bool(fix))
    return est, mask


def ensure_pipeline(sketch, geom, workdir):
    """Compila (una vez por workdir) el pipeline host de una geometria."""
    binary = os.path.join(workdir, "pipe_%s" % geom)
    if not os.path.exists(binary):
        sb.build_pipeline(sketch, sb.GEOMS[geom], workdir, geom)
    return binary


def ensure_lkalman(workdir):
    binary = os.path.join(workdir, "lkalman_runner")
    if not os.path.exists(binary):
        cs.build_lkalman(workdir)
    return binary


def scenario_data(name, sc, built, sketch, workdir, lk_binary, params):
    """Corre firmware + GN + EKF + lkalman de un escenario; devuelve todo lo
    necesario para evaluar mezclas sin recomputar."""
    g = sc["geom"]
    if g not in built:
        built[g] = ensure_pipeline(sketch, g, workdir)
    ch = sb.CHANNELS[sc["channel"]]
    sim = RangeSim(sb.GEOMS[g], seed=sc["seed"], **ch)
    lines, truth = sb.gen_lines(sc, sim)
    cycles = cs.parse_cycles(lines)
    anchors = sb.GEOMS[g]
    speed_seg = sc.get("speed_seg", False)

    out_firm = sb.run_pipe(built[g], lines)
    m_firm = sb.compute_metrics(truth, out_firm, speed_seg=speed_seg)
    fw_pts = [None if o[3] != 1 else (o[0], o[1], o[2]) for o in out_firm]

    fixes, rms, nanc = gn_features(anchors, cycles)
    mask_gn = [p is not None for p in fixes]
    ekf_pts, spds, innovs = run_ekf_probe(fixes, params)
    m_ekf = cs.metrics_of(truth, [p if p is not None else (0, 0, 0) for p in ekf_pts],
                          mask_gn, speed_seg)
    est_lk = cs.run_lkalman(lk_binary, fixes, params)
    m_lk = cs.metrics_of(truth, est_lk, mask_gn, speed_seg)
    return dict(name=name, truth=truth, speed_seg=speed_seg,
                fw_pts=fw_pts, ekf_pts=ekf_pts, spds=spds, innovs=innovs,
                rms=rms, m_firm=m_firm, m_ekf=m_ekf, m_lk=m_lk)


def agg(rows, key):
    vals = [r[key] for r in rows]
    return sum(9.99 if v is None else v for v in vals) / len(vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--tuning-compare",
                    default=os.path.join(TUNING, "results", "tuning_compare.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "results", "blend_compare.json"))
    ap.add_argument("--compute", default=None,
                    help="nombre de escenario (afinado o retenido): calcula y "
                         "cachea sus datos en workdir/cache (para corridas por "
                         "etapas; no cambia el protocolo)")
    ap.add_argument("--aggregate", action="store_true",
                    help="lee los datos cacheados y produce el informe")
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)

    ekf_params = {k: v["ekf_params"] for k, v in
                  json.load(open(a.tuning_compare, encoding="utf-8"))["scenarios"].items()}
    missing = [n for n in TUNE_NAMES if n not in ekf_params]
    if missing:
        raise SystemExit("FALLO: %s sin ekf_params en %s (corre antes "
                         "compare_scenarios.py --tune)" % (missing, a.tuning_compare))

    cache = os.path.join(a.workdir, "cache")
    os.makedirs(cache, exist_ok=True)

    if a.compute:
        name = a.compute
        if name in sb.SCENARIOS:
            sc, params = sb.SCENARIOS[name], ekf_params[name]
        elif name in HELDOUT:
            sc, base = HELDOUT[name]
            params = ekf_params[base]
        else:
            raise SystemExit("escenario desconocido: %s" % name)
        ensure_lkalman(a.workdir)
        d = scenario_data(name, sc, {}, a.sketch, a.workdir,
                          ensure_lkalman(a.workdir), params)
        with open(os.path.join(cache, "%s.pkl" % name), "wb") as f:
            pickle.dump(d, f)
        print("cacheado %s (%d ciclos) en %s" % (name, len(d["truth"]), cache))
        return

    built = {}
    lk_binary = ensure_lkalman(a.workdir)
    report = {"version": 1, "generator": "tests/host/tuning/blend/evaluate_blend.py",
              "aviso": "SIMULADO: banco scenario_bench con semillas fijas; no es "
                       "evidencia en hardware; la mezcla NO es default del firmware",
              "protocolo": {
                  "afinado": {"escenarios": TUNE_NAMES,
                              "semillas": [sb.SCENARIOS[n]["seed"] for n in TUNE_NAMES]},
                  "retenido": {n: dict(seed=sc["seed"], base=base, desc=sc["desc"])
                               for n, (sc, base) in HELDOUT.items()},
                  "criterio_afinado": "min cep95_xy medio, desempate rmse_z medio",
                  "regla_victoria": WIN_RULE},
              "ekf_params": ekf_params,
              "tuning": {"candidates": {}}, "heldout": {}}

    # ---------- fase 1: AFINADO (solo escenarios/semillas del banco) ----------
    print("== AFINADO (escenarios del banco, semillas originales) ==")
    tune_data = {}
    for name in TUNE_NAMES:
        cp = os.path.join(cache, "%s.pkl" % name)
        if a.aggregate and os.path.exists(cp):
            tune_data[name] = pickle.load(open(cp, "rb"))
        else:
            sc = sb.SCENARIOS[name]
            tune_data[name] = scenario_data(name, sc, built, a.sketch, a.workdir,
                                            lk_binary, ekf_params[name])
        print("  %-14s firmware cep95=%.3f z=%.3f | ekf cep95=%.3f z=%.3f"
              % (name, tune_data[name]["m_firm"]["cep95_xy"],
                 tune_data[name]["m_firm"]["rmse_z"],
                 tune_data[name]["m_ekf"]["cep95_xy"],
                 tune_data[name]["m_ekf"]["rmse_z"]))

    best = None
    for label, cfg in CANDIDATES:
        rows = []
        for name in TUNE_NAMES:
            d = tune_data[name]
            est, mask = run_blend(d["fw_pts"], d["ekf_pts"], d["spds"],
                                  d["innovs"], d["rms"], cfg)
            rows.append(cs.metrics_of(d["truth"], est, mask, d["speed_seg"]))
        score = (agg(rows, "cep95_xy"), agg(rows, "rmse_z"))
        report["tuning"]["candidates"][label] = {
            "config": BlendConfig.from_dict(cfg).as_dict(),
            "score_cep95_xy_medio": round(score[0], 4),
            "score_rmse_z_medio": round(score[1], 4),
            "por_escenario": {n: rows[i] for i, n in enumerate(TUNE_NAMES)}}
        marca = ""
        if best is None or score < best[1]:
            best = ((label, cfg), score); marca = "  <-- mejor"
        print("  %-20s cep95_medio=%.4f z_medio=%.4f%s"
              % (label, score[0], score[1], marca))
    (win_label, win_cfg), win_score = best
    report["tuning"]["winner"] = {"label": win_label,
                                  "config": BlendConfig.from_dict(win_cfg).as_dict(),
                                  "score_cep95_xy_medio": round(win_score[0], 4),
                                  "score_rmse_z_medio": round(win_score[1], 4)}
    print("ganador del afinado: %s %s" % (win_label, win_cfg))

    # ---------- fase 2: RETENIDO (semillas/escenarios no usados) ----------
    print("\n== RETENIDO (semillas y variantes NO usadas para afinar) ==")
    print("%-16s %-9s %-5s %-6s %-7s %-6s" % ("escenario", "estimador", "fix",
                                              "CEP95", "RMSE_z", "p95_3d"))
    cond1, cond2, cond3 = [], [], []
    for name, (sc, base) in HELDOUT.items():
        cp = os.path.join(cache, "%s.pkl" % name)
        if a.aggregate and os.path.exists(cp):
            d = pickle.load(open(cp, "rb"))
        else:
            d = scenario_data(name, sc, built, a.sketch, a.workdir,
                              lk_binary, ekf_params[base])
        est, mask = run_blend(d["fw_pts"], d["ekf_pts"], d["spds"],
                              d["innovs"], d["rms"], win_cfg)
        m_blend = cs.metrics_of(d["truth"], est, mask, d["speed_seg"])
        entry = {"base": base, "seed": sc["seed"], "desc": sc["desc"],
                 "firmware": d["m_firm"], "ekf": d["m_ekf"],
                 "lkalman": d["m_lk"], "blend": m_blend}
        report["heldout"][name] = entry
        for est_name in ("firmware", "ekf", "lkalman", "blend"):
            m = entry[est_name]
            print("%-16s %-9s %-5.2f %-6.3f %-7.3f %-6.3f"
                  % (name, est_name, m["fix_rate"], m["cep95_xy"] or 9.99,
                     m["rmse_z"], m["p95_3d"] or 9.99))
        fw_c, bl_c = d["m_firm"]["cep95_xy"], m_blend["cep95_xy"]
        fw_z, bl_z = d["m_firm"]["rmse_z"], m_blend["rmse_z"]
        cond1.append((fw_c - bl_c) / fw_c)
        cond2.append((bl_c - fw_c) / fw_c <= WIN_RULE["max_empeora_cep95"])
        cond3.append((bl_z - fw_z) / fw_z <= WIN_RULE["max_empeora_rmse_z"])

    mejora_media = sum(cond1) / len(cond1)
    gana = (mejora_media >= WIN_RULE["mean_cep95_mejora_min"]
            and all(cond2) and all(cond3))
    report["decision"] = {
        "mejora_media_cep95_vs_firmware": round(mejora_media, 4),
        "cond_mejora_media": mejora_media >= WIN_RULE["mean_cep95_mejora_min"],
        "cond_no_peor_cep95": all(cond2), "cond_no_peor_rmse_z": all(cond3),
        "mezcla_gana_en_retenido": gana,
        "nota": "aunque gane, el firmware sigue siendo el default; la adopcion "
                "exige la verdad-terreno retenida de la brecha 4 [NO PROBADO "
                "en hardware]"}
    print("\nmejora media cep95 vs firmware en retenido: %.1f%% (min %.0f%%)"
          % (100 * mejora_media, 100 * WIN_RULE["mean_cep95_mejora_min"]))
    print("ningun retenido empeora cep95 >2%%: %s | rmse_z >2%%: %s"
          % (all(cond2), all(cond3)))
    print("DECISION [SIMULADO]: la mezcla %s en el retenido%s"
          % (("GANA" if gana else "NO GANA"),
             "" if gana else "; el firmware queda como default sin discusion"))

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print("\ninforme: %s" % os.path.relpath(a.out))


if __name__ == "__main__":
    main()
