#!/usr/bin/env python3
"""scenario_bench.py - banco de escenarios de despliegue ("tunel de viento").

Ejecuta los casos de uso del proyecto con el codigo REAL del sketch
(extraccion verbatim + pipeline host, como montecarlo/anchor_house), con
geometrias y canales DECLARADOS y semillas fijas, y emite un informe de
metricas comparable antes/despues (baseline + --check fail-closed).

Escenarios (todo [SIMULADO]; el canal base usa CAL [calibrado con CSVs
reales, lote 19], el modelo de pared y de cuerpo son gruesos [modelo]):

  casa_ha        casa 12x8 m, 12 anclas (3 por habitacion), paseo por las 4
                 habitaciones cruzando puertas, z=1.2 m (domotica / Home
                 Assistant: presencia y recorrido).
  casa_nlos      misma casa en regimen NLOS alto [convencion anchor_optimize:
                 p_nlos=0.30, p_out=0.03] con una persona cruzando el salon
                 [modelo cuerpo]. Referencia de robustez.
  casa_ancianos  misma casa, rutina de persona mayor: paseo, sentarse
                 (z=0.45), tumbarse (z=0.20) y una caida a los 200 s. Mide
                 el error en z a baja altura y el retardo de asentamiento
                 del fix tras la caida (confirmacion por altura, [SIMULADO];
                 el detector de alarma del firmware se evalua en emu_fall).
  pista          pista de futbol sala 25x16 m, 6 anclas [SUPUESTO: esquinas
                 retranqueadas a 5 m, medios de banda a 1 m], jugador en
                 sprints de 4.5 m/s con cortes cada 2 s, z=1.2 m (chaleco).
  pista_nlos     misma pista en NLOS alto con cuerpo cruzando [modelo].

NOTA DE ALCANCE: como dw3000_sim, NO se emula SPI ni tiempo de radio: con
todas las anclas activas el DT=33 ms es un supuesto de cadencia, no un
modelo TDMA (la capacidad multi-tag se mide aparte, host/emu). El banco
mide la robustez del ESTIMADOR por geometria y canal, comparable
antes/despues de cada cambio; no es una validacion contra hardware
(ver docs/FIDELIDAD_TUNEL.md).

Uso:
  scenario_bench.py --sketch <uwb_tag.ino> --workdir <dir> [--scenario S ...]
                    [--check | --update-baseline]

Salida: results/scenario_bench.json (ultimo informe) + tabla por consola.
--check compara contra results/scenario_bench_baseline.json con
tolerancias explicitas (abajo) y sale rc=1 si algo empeora; el baseline
solo se regenera a mano con --update-baseline (nunca en CI).
"""
import argparse, json, math, os, subprocess, sys

import numpy as np

from dw3000_sim import RangeSim, rssi_model
from anchor_sweep import CAL, DT_MS
from anchor_sweep_situaciones import patch_sketch_n, adapt_pipeline
from anchor_house import (ANCHORS as HOUSE_ANCHORS, walls_between,
                          trajectory as house_xy)

WARMUP = 200
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.normpath(os.path.join(HERE, "..", "results"))
REPORT_PATH = os.path.join(RESULTS, "scenario_bench.json")
BASELINE_PATH = os.path.join(RESULTS, "scenario_bench_baseline.json")

# Canales declarados [calibrado CSV lote 19 / convencion anchor_optimize]
CHANNELS = {
    "calibrado": dict(sigma_los=CAL["sigma_los"], p_nlos=CAL["p_nlos"],
                      p_out=CAL["p_out"], p_drop=CAL["p_drop"]),
    "nlos_alto": dict(sigma_los=CAL["sigma_los"], p_nlos=0.30,
                      p_out=0.03, p_drop=0.05),
}

# Geometria pista de futbol sala 25x16 m [SUPUESTO, no medida en pista real]:
# 4 esquinas retranqueadas 0.5 m a 5 m (techo/poste) + 2 medios de banda a 1 m.
COURT_X, COURT_Y = 25.0, 16.0
PISTA_ANCHORS = [
    (0.5, 0.5, 5.0), (24.5, 0.5, 5.0), (24.5, 15.5, 5.0), (0.5, 15.5, 5.0),
    (12.5, 0.5, 1.0), (12.5, 15.5, 1.0),
]

GEOMS = {"casa": HOUSE_ANCHORS, "pista": PISTA_ANCHORS}


def casa_body(t):
    """Persona cruzando el salon [modelo]: bias +0.1..0.3 m si tapa la LOS."""
    return (3.0 + 2.0 * math.sin(t / 7.0), 2.0 + 1.5 * math.cos(t / 9.0))


def pista_body(t):
    """Otro jugador cruzando el centro de la pista [modelo]."""
    return (12.5 + 8.0 * math.sin(t / 3.1), 8.0 + 5.0 * math.cos(t / 4.3))


def casa_rutina(t):
    """xy,z de una rutina de persona mayor: paseo, sentarse, paseo, caida, suelo."""
    if t < 60.0:
        x, y = house_xy(t); return (x, y, 1.2)
    if t < 61.0:
        return (7.0, 7.0, 1.2 - 0.75 * (t - 60.0))
    if t < 120.0:
        return (7.0, 7.0, 0.45)
    if t < 122.0:
        return (7.0, 7.0, 0.45 + 0.75 * (t - 120.0) / 2.0)
    if t < 200.0:
        x, y = house_xy(t - 122.0); return (x, y, 1.2)
    if t < 200.6:
        f = (t - 200.0) / 0.6
        return (house_xy(78.0)[0], house_xy(78.0)[1], 1.2 - 1.0 * f * f)
    return (house_xy(78.0)[0], house_xy(78.0)[1], 0.20)


def pista_sprint(t):
    """Sprints 4.5 m/s con cortes cada 2 s, rebote en margen de 1 m."""
    seg = int(t // 2); frac = t - seg * 2
    dirs = [(1, 0), (0, 1), (-1, 0.5), (0.7, -1), (-1, -0.3), (0.3, 1)]
    x, y = 2.0, 2.0
    for s in range(seg + 1):
        dx, dy = dirs[s % len(dirs)]
        n = math.hypot(dx, dy); vx, vy = 4.5 * dx / n, 4.5 * dy / n
        rem = frac if s == seg else 2.0
        while rem > 1e-12:
            tx = ((COURT_X - 1.0) - x) / vx if vx > 0 else ((1.0 - x) / vx if vx < 0 else 1e18)
            ty = ((COURT_Y - 1.0) - y) / vy if vy > 0 else ((1.0 - y) / vy if vy < 0 else 1e18)
            tb = min(tx, ty, rem)
            x += vx * tb; y += vy * tb; rem -= tb
            if rem > 1e-9:
                if tb == tx: vx = -vx
                if tb == ty: vy = -vy
    return (x, y, 1.2)

SCENARIOS = {
    "casa_ha": dict(geom="casa", channel="calibrado", seconds=240, seed=101,
                    traj=lambda t: (*house_xy(t), 1.2), body=None,
                    desc="domotica: paseo por 4 habitaciones, z=1.2"),
    "casa_nlos": dict(geom="casa", channel="nlos_alto", seconds=240, seed=102,
                      traj=lambda t: (*house_xy(t), 1.2), body=casa_body,
                      desc="casa en NLOS alto con cuerpo cruzando [modelo]"),
    "casa_ancianos": dict(geom="casa", channel="calibrado", seconds=300, seed=103,
                          traj=casa_rutina, body=None,
                          desc="rutina persona mayor + caida a los 200 s"),
    "pista": dict(geom="pista", channel="calibrado", seconds=120, seed=104,
                  traj=pista_sprint, body=None, speed_seg=True,
                  desc="futsal: sprints 4.5 m/s, z=1.2 (chaleco)"),
    "pista_nlos": dict(geom="pista", channel="nlos_alto", seconds=120, seed=105,
                       traj=pista_sprint, body=pista_body, speed_seg=True,
                       desc="futsal en NLOS alto con cuerpo cruzando [modelo]"),
}


def build_pipeline(sketch, anchors, workdir, tag):
    """Parchea el sketch con N anclas/geometria y compila el pipeline host."""
    sk = os.path.join(workdir, f"sketch_{tag}.ino")
    patch_sketch_n(open(sketch, encoding="utf-8").read(), anchors, sk)
    subprocess.run(["python3", "host/extract_core.py", sk,
                    os.path.join(workdir, f"tag_core_{tag}.cpp")],
                   check=True, cwd=os.path.join(HERE, ".."))
    adsrc = adapt_pipeline(HERE, workdir)
    src = open(adsrc).read()
    inc = '#include "tag_core.cpp"'
    assert inc in src, "pipeline sin include de tag_core.cpp"
    src = src.replace(inc, f'#include "tag_core_{tag}.cpp"')
    open(adsrc, "w").write(src)
    binary = os.path.join(workdir, f"pipe_{tag}")
    subprocess.run(["g++", "-O2", "-std=c++17", "-I" + workdir, adsrc,
                    "-o", binary], check=True)
    return binary


def gen_lines(sc, sim):
    """Genera ciclos (dt,d...,s...,r...) para el escenario. Devuelve (lines, truth)."""
    anchors = GEOMS[sc["geom"]]
    n = len(anchors)
    cycles = int(sc["seconds"] * 1000 / DT_MS)
    rng = np.random.default_rng(sc["seed"] + 7)
    lines, truth = [], []
    t = 0.0
    for c in range(cycles):
        px, py, pz = sc["traj"](t)
        truth.append((px, py, pz))
        if sc["body"]:
            sim.set_body(sc["body"](t))
        d, s, r = sim.cycle(px, py, pz)
        if sc["geom"] == "casa":
            # modelo de pared [grueso]: +0.25+-0.15 m y -8 dB por pared,
            # 15% de no-respuesta por pared (como anchor_house.py)
            for i, (ax, ay, az) in enumerate(anchors):
                if not r[i]:
                    continue
                w = walls_between(px, py, ax, ay)
                if w > 0:
                    if rng.random() < 0.15 * w:
                        r[i] = 0
                        continue
                    d[i] += w * (0.25 + rng.normal(0, 0.15))
                    s[i] -= 8 * w
        row = ",".join("%.3f" % (d[i] if r[i] else 0.0) for i in range(n)) + "," + \
              ",".join("%.1f" % (s[i] if r[i] else -120.0) for i in range(n)) + "," + \
              ",".join(str(int(r[i])) for i in range(n))
        lines.append("%d,%s" % (DT_MS, row))
        t += DT_MS / 1000.0
    return lines, truth


def run_pipe(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"pipeline rc={p.returncode}: {p.stderr[:400]}")
    out = []
    for ln in p.stdout.strip().split("\n"):
        if ln and ln != "RESET_OK":
            f = ln.split(",")
            out.append((float(f[0]), float(f[1]), float(f[2]),
                        int(f[3]), int(f[4]), int(f[8])))
    return out


def compute_metrics(truth, out, speed_seg=False):
    rows = [(truth[i], o) for i, o in enumerate(out)][WARMUP:]
    n = len(rows)
    nan = sum(1 for (_, o) in rows
              if not all(math.isfinite(v) for v in o[:3]))
    fixed = [(t_, o) for (t_, o) in rows if o[3] == 1]
    fix_rate = len(fixed) / n if n else 0.0
    clamp_rate = sum(o[4] for (_, o) in rows) / n if n else 0.0
    exy = [math.hypot(o[0] - t_[0], o[1] - t_[1]) for (t_, o) in fixed]
    e3d = [math.sqrt((o[0] - t_[0])**2 + (o[1] - t_[1])**2 + (o[2] - t_[2])**2)
           for (t_, o) in fixed]
    ez = [o[2] - t_[2] for (t_, o) in fixed]
    rmse = lambda v: math.sqrt(np.mean([e * e for e in v])) if v else float("nan")
    rmse_x = rmse([o[0] - t_[0] for (t_, o) in fixed])
    rmse_y = rmse([o[1] - t_[1] for (t_, o) in fixed])
    rmse_z = rmse(ez)
    # tiempo al primer fix (desde el inicio, sin descartar warmup)
    tff = next((i for i, o in enumerate(out) if o[3] == 1), None)
    tff_s = (tff * DT_MS / 1000.0) if tff is not None else float("nan")
    # reenganche: rachas sin fix >= 1 s tras el primer fix, p95 en segundos
    runs, cur = [], 0
    for o in out[tff or 0:]:
        if o[3] == 1:
            if cur >= 30:
                runs.append(cur)
            cur = 0
        else:
            cur += 1
    if cur >= 30:
        runs.append(cur)
    reacq_p95_s = (float(np.percentile(runs, 95)) * DT_MS / 1000.0) if runs else 0.0
    # metricas por segmento de verdad-terreno
    lowz = [abs(o[2] - t_[2]) for (t_, o) in fixed if t_[2] < 0.5]
    spd = []
    for i in range(1, len(rows)):
        (t_, o) = rows[i]
        tp = rows[i - 1][0]
        v = math.hypot(t_[0] - tp[0], t_[1] - tp[1]) / (DT_MS / 1000.0)
        if speed_seg and o[3] == 1 and v > 3.0:
            spd.append(math.hypot(o[0] - t_[0], o[1] - t_[1]))
    # retardo de asentamiento del fix tras la caida (casa_ancianos)
    fall_settle = None
    for i, (t_, o) in enumerate(rows):
        if t_[2] < 0.21 and o[3] == 1 and abs(o[2] - t_[2]) < 0.25:
            fall_settle = (i + WARMUP) * DT_MS / 1000.0 - 200.6
            if fall_settle < -0.5:  # segmento de tumbarse previo a la caida
                fall_settle = None
                continue
            break
    return dict(cycles=n, nan=nan, fix_rate=round(fix_rate, 4),
                clamp_rate=round(clamp_rate, 4),
                rmse_x=round(rmse_x, 4), rmse_y=round(rmse_y, 4),
                rmse_z=round(rmse_z, 4), rmse_xy=round(rmse(exy), 4),
                cep95_xy=round(float(np.percentile(exy, 95)), 4) if exy else None,
                p95_3d=round(float(np.percentile(e3d, 95)), 4) if e3d else None,
                max_3d=round(max(e3d), 4) if e3d else None,
                bias_z=round(float(np.mean(ez)), 4) if ez else None,
                tff_s=round(tff_s, 3), reacq_p95_s=round(reacq_p95_s, 3),
                lowz_absz_p95=round(float(np.percentile(lowz, 95)), 4) if lowz else None,
                fast_rmse_xy=round(rmse(spd), 4) if spd else None,
                fall_settle_s=(round(fall_settle, 3)
                               if fall_settle is not None and fall_settle >= 0 else None))


# Tolerancias explicitas del --check (como montecarlo: margen sobre lo medido
# para absorber ruido de ultimo bit entre maquinas; si un cambio legitimo las
# rompe, se actualiza el baseline a mano con --update-baseline).
def check_metric(name, val, base):
    if val is None:
        return (base is None, f"{name}: sin muestras")
    if base is None:
        return (False, f"{name}: baseline sin muestras y ahora {val}")
    if name == "fix_rate":
        return (val >= base - 0.03, f"{name}: {val} < {base} - 0.03")
    if name in ("nan",):
        return (val == 0, f"{name}: {val} != 0")
    if name in ("tff_s", "reacq_p95_s", "fall_settle_s"):
        return (val <= base * 1.5 + 0.5, f"{name}: {val} > {base}*1.5+0.5")
    if name in ("max_3d",):
        return (val <= base * 1.5 + 0.10, f"{name}: {val} > {base}*1.5+0.10")
    if name in ("bias_z",):
        return (abs(val) <= abs(base) * 1.25 + 0.02,
                f"{name}: |{val}| > |{base}|*1.25+0.02")
    return (val <= base * 1.25 + 0.02, f"{name}: {val} > {base}*1.25+0.02")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--scenario", action="append", choices=list(SCENARIOS),
                    help="repetible; por defecto todos")
    ap.add_argument("--check", action="store_true",
                    help="compara con results/scenario_bench_baseline.json (fail-closed)")
    ap.add_argument("--update-baseline", action="store_true",
                    help="regenera el baseline (solo a mano, nunca en CI)")
    a = ap.parse_args()
    if a.check and a.update_baseline:
        raise SystemExit("--check y --update-baseline son excluyentes")
    os.makedirs(a.workdir, exist_ok=True)
    os.makedirs(RESULTS, exist_ok=True)
    names = a.scenario or list(SCENARIOS)
    built = {}
    report = {"version": 1, "generator": "sim/scenario_bench.py",
              "aviso": "SIMULADO (ver docstring); no es validacion en hardware",
              "scenarios": {}}
    print("%-14s %-5s %-6s %-24s %-6s %-7s %-7s %-6s %s" %
          ("escenario", "fix", "CEP95", "RMSE(x,y,z)", "zbias", "p95_3d",
           "tff_s", "reacq", "extra"))
    for name in names:
        sc = SCENARIOS[name]
        g = sc["geom"]
        if g not in built:
            built[g] = build_pipeline(a.sketch, GEOMS[g], a.workdir, g)
        ch = CHANNELS[sc["channel"]]
        sim = RangeSim(GEOMS[g], seed=sc["seed"], **ch)
        lines, truth = gen_lines(sc, sim)
        out = run_pipe(built[g], lines)
        m = compute_metrics(truth, out, speed_seg=sc.get("speed_seg", False))
        report["scenarios"][name] = dict(
            desc=sc["desc"], channel=sc["channel"], channel_params=ch,
            seed=sc["seed"], seconds=sc["seconds"], geom=g, metrics=m)
        extra = []
        if m["lowz_absz_p95"] is not None:
            extra.append("p95|ez|_bajoz=%.3f" % m["lowz_absz_p95"])
        if m["fast_rmse_xy"] is not None:
            extra.append("rmse_xy_rapido=%.3f" % m["fast_rmse_xy"])
        if m["fall_settle_s"] is not None:
            extra.append("asentamiento_caida=%.2fs" % m["fall_settle_s"])
        print("%-14s %-5.2f %-6.3f %-24s %-6.3f %-7.3f %-7.3f %-6.2f %s" %
              (name, m["fix_rate"], m["cep95_xy"] or 9.99,
               "(%.3f, %.3f, %.3f)" % (m["rmse_x"], m["rmse_y"], m["rmse_z"]),
               m["bias_z"] or 0.0, m["p95_3d"] or 9.99, m["tff_s"],
               m["reacq_p95_s"], " ".join(extra)))
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\ninforme: {os.path.relpath(REPORT_PATH)}")
    if a.update_baseline:
        with open(BASELINE_PATH, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print(f"baseline regenerado: {os.path.relpath(BASELINE_PATH)} (revisalo en la PR)")
        return
    if a.check:
        if not os.path.exists(BASELINE_PATH):
            raise SystemExit("FALLO: no hay baseline; generalo a mano con --update-baseline")
        base = json.load(open(BASELINE_PATH, encoding="utf-8"))
        fails = 0
        for name in names:
            bm = base["scenarios"].get(name, {}).get("metrics")
            if bm is None:
                print(f"FAIL {name}: no esta en el baseline"); fails += 1; continue
            for k, v in report["scenarios"][name]["metrics"].items():
                if k in ("cycles", "clamp_rate"):
                    continue  # informativos, sin umbral
                ok, msg = check_metric(k, v, bm.get(k))
                if not ok:
                    print(f"FAIL {name}: {msg}"); fails += 1
        if fails:
            raise SystemExit(f"FALLO: {fails} metricas peores que el baseline")
        print("OK: metricas dentro de las tolerancias del baseline")


if __name__ == "__main__":
    main()
