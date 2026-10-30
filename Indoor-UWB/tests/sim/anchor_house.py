#!/usr/bin/env python3
"""anchor_house.py - CASA ENTERA con anclas por habitacion y tag en roaming.

Plano 12x8 m, 4 habitaciones, paredes de pladur con puertas. 12 anclas
(3 por habitacion, alturas mezcladas). El tag pasea por las 4 habitaciones
cruzando puertas (1.0 m/s, z=1.2 m, 300 s, DT=33 ms).

Estrategias por ciclo (sobre las anclas que RESPONDEN):
  ALL     : todas las respondedoras (firmware actual)
  NEAR6   : las 6 con menor distancia medida (roaming por proximidad)
  NEAR6S  : primero filtra rssi >= -85 dB (senal del NLOS/pared que el
            firmware SI tiene: local_pot_sig), luego 6 mas cercanas
  NEAR6R  : filtra por RSSI RESIDUAL (rssi medido - rssi esperado a esa
            distancia >= -4 dB; 1 pared = -8 dB), luego 6 mas cercanas.
            Robusta a la escala: la puerta absoluta de -85 dB excluye
            cualquier ancla a >2.2 m incluso en LOS con este modelo de RSSI.

Modelo de pared [teoria, calibracion gruesa]: cada pared cruzada anade
bias +0.25 m (+-0.15), rssi -8 dB, y 15% de probabilidad de no-respuesta.

SIMULADO != REAL: el modelo de pared UWB es grueso; la conclusion robusta es
cualitativa (no usar anclas tras pared), las cifras exactas pendran de la
pared real.

Uso: anchor_house.py --sketch <uwb_tag.ino> --workdir <dir>
"""
import argparse, math, os, subprocess, sys
import numpy as np
from anchor_sweep import CAL, DT_MS
from anchor_sweep_situaciones import patch_sketch_n, adapt_pipeline
from dw3000_sim import RangeSim, rssi_model

HX, HY = 12.0, 8.0
# paredes como segmentos 2D (con huecos de puerta)
WALLS = [
    ((6, 0), (6, 1.5)), ((6, 2.5), (6, 4)),          # pared x=6 sur (puerta y 1.5-2.5)
    ((6, 4), (6, 5.5)), ((6, 6.5), (6, 8)),          # pared x=6 norte (puerta y 5.5-6.5)
    ((0, 4), (1.5, 4)), ((2.5, 4), (9.5, 4)), ((10.5, 4), (12, 4)),  # pared y=4 (puertas x 1.5-2.5 y 9.5-10.5)
]
ANCHORS = [
    (0.5, 0.5, 2.2), (5.5, 3.5, 2.2), (3.0, 0.5, 0.4),      # SW salon
    (6.5, 0.5, 2.2), (11.5, 3.5, 2.2), (9.0, 0.5, 0.4),     # SE cocina
    (0.5, 7.5, 2.2), (5.5, 4.5, 2.2), (3.0, 7.5, 0.4),      # NW dorm1
    (6.5, 7.5, 2.2), (11.5, 4.5, 2.2), (9.0, 7.5, 0.4),     # NE dorm2
]
N = len(ANCHORS)

def seg_cross(p1, p2, p3, p4):
    def o(a, b, c): return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    d1, d2 = o(p3, p4, p1), o(p3, p4, p2)
    d3, d4 = o(p1, p2, p3), o(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)

def walls_between(px, py, ax, ay):
    return sum(1 for (w1, w2) in WALLS if seg_cross((px, py), (ax, ay), w1, w2))

def room_of(x, y):
    return ("SW", "SE")[x >= 6] + ("", "N")[y >= 4]

def trajectory(t):
    """Circuito por las 4 habitaciones via puertas, 1.0 m/s aprox."""
    wp = [(3,2),(6,2),(9,2),(10,2),(10,3.9),(10,4.1),(10,6),(9,7),(7,7),(6,6.2),
          (6,6),(5,6),(3,7),(2,6),(2,4.1),(2,3.9),(2,2),(3,2)]
    per = 0.0; segs = []
    for i in range(len(wp)-1):
        L = math.hypot(wp[i+1][0]-wp[i][0], wp[i+1][1]-wp[i][1])
        segs.append((per, per+L, wp[i], wp[i+1])); per += L
    s = (t * 1.0) % per
    for (s0, s1, a, b) in segs:
        if s0 <= s <= s1:
            f = (s - s0) / max(s1 - s0, 1e-9)
            return (a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f)
    return wp[0]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sketch", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--seconds", type=float, default=300.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--rssi-gate", type=float, default=-6.0,
                    help="puerta residual NEAR6R en dB (defecto -6; 1 pared ~ -8)")
    ap.add_argument("--nlos-alto", action="store_true",
                    help="regimen NLOS alto [proxy, convencion de anchor_optimize]: p_nlos=0.30, p_out=0.03")
    ap.add_argument("--stitched-map", action="store_true",
                    help="el firmware usa el mapa AUTOCALIBRADO (costura lote 18) "
                         "en vez de la verdad; el mundo fisico sigue siendo el real")
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    sk = os.path.join(a.workdir, "sketch_house.ino")
    map_anchors = ANCHORS
    if a.stitched_map:
        # mapa cosido por autocalibracion (lote 18), alineado a la verdad SOLO
        # para evaluar (en despliegue el marco lo fijan las 3 anclas declaradas)
        import contextlib, io
        from anchor_autocal import stitch_demo
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rmse_map, _, map_anchors = stitch_demo(seed=a.seed)
        print(f"[mapa cosido: RMSE vs verdad = {rmse_map:.3f} m]")
        map_anchors = [tuple(r) for r in map_anchors]
    patch_sketch_n(open(a.sketch).read(), map_anchors, sk)
    # Los smooth limits ya NO van cableados: applySoftLimits se extrae
    # verbatim del sketch parcheado y deriva x/y de las anclas de la casa
    # (x [0.5, 11.5], y [0.5, 7.55], z [0, 3.0] con este plano).
    subprocess.run(["python3", "host/extract_core.py", sk,
                    os.path.join(a.workdir, "tag_core.cpp")], check=True,
                   cwd=os.path.dirname(os.path.abspath(__file__)) + "/..")
    binary = os.path.join(a.workdir, "pipe_house")
    here = os.path.dirname(os.path.abspath(__file__))
    adsrc = adapt_pipeline(here, a.workdir)
    # desactiva el skipping INTERNO del pipeline: se emula en Python por
    # estrategia (el interno no distingue "no polleada" de "fallo de ranging")
    src = open(adsrc).read()
    skip = "    if (!anchor_is_active[ii] && (long)(now_ms - anchor_inactive_ts[ii]) < (long)anchor_backoff_ms[ii]) {"
    assert src.count(skip) == 1, "pipeline skip guard changed; refusing silent no-op"
    src = src.replace(skip, "    if (false) {  // skipping emulado en driver Python")
    assert "applySoftLimits(x, y, z);" in src, "pipeline sin applySoftLimits (extract_core desactualizado?)"
    open(adsrc, "w").write(src)
    subprocess.run(["g++", "-O2", "-std=c++17", "-I" + a.workdir,
                    adsrc, "-o", binary], check=True)

    rng = np.random.default_rng(a.seed)
    sim = RangeSim(ANCHORS, sigma_los=CAL["sigma_los"],
                   p_nlos=0.30 if a.nlos_alto else CAL["p_nlos"],
                   p_out=0.03 if a.nlos_alto else CAL["p_out"],
                   p_drop=CAL["p_drop"], seed=a.seed)
    cycles = int(a.seconds * 1000 / DT_MS)
    strategies = ("ALL", "ALL_D1", "NEAR6", "NEAR6_D1",
                  "NEAR6S", "NEAR6S_D1", "NEAR6R", "NEAR6R_D1")
    lines = {s_: [] for s_ in strategies}
    truth = []
    # estado por estrategia: skip (fails/inactive_until), estimaciones, subset
    stt = {s_: dict(fails=[0]*N, inact=[-1e9]*N, est_d=[1e9]*N,
                    est_s=[-120.0]*N, polled=[0]*N) for s_ in strategies}
    PROBE_EVERY = 30   # cada ~1 s el tag roaming pollea TODAS (descubrimiento)
    K_SUB = 6
    RSSI_GATE = -85.0     # NEAR6S [doc]: puerta absoluta en dB
    RSSI_RES_GATE = a.rssi_gate  # NEAR6R [propuesta]: exceso de atenuacion vs d (1 pared ~ -8 dB)
    for c in range(cycles):
        t = c * DT_MS / 1000.0
        now_ms = c * DT_MS
        px, py = trajectory(t); pz = 1.2
        truth.append((px, py, pz, room_of(px, py)))
        d, s, r = sim.cycle(px, py, pz)
        # paredes: sesgo + rssi + no-respuesta
        for i, (ax, ay, az) in enumerate(ANCHORS):
            if not r[i]: continue
            w = walls_between(px, py, ax, ay)
            if w > 0:
                if rng.random() < 0.15 * w:
                    r[i] = 0; continue
                d[i] += w * (0.25 + rng.normal(0, 0.15))
                s[i] -= 8 * w
        for st in strategies:
            S = stt[st]
            rr = [0] * N
            probe_all = st.startswith("ALL") or (c % PROBE_EVERY == 0) or c < 30
            # subset: K_SUB menores est_d (con puerta rssi para NEAR6S)
            cand = [i for i in range(N) if now_ms >= S["inact"][i]]
            if "6S" in st:   # NEAR6S: puerta RSSI absoluta (doc original)
                strong = [i for i in cand if S["est_s"][i] >= RSSI_GATE]
                pool = strong if len(strong) >= 4 else cand
                subset = set(sorted(pool, key=lambda i: S["est_d"][i])[:K_SUB])
            elif "6R" in st: # NEAR6R [propuesta]: RSSI residual vs distancia;
                             # rellena con las sospechosas mas cercanas si no
                             # llega a K_SUB fuertes (no morir de hambre)
                strong = [i for i in cand
                          if S["est_s"][i] - rssi_model(max(S["est_d"][i], 0.1)) >= RSSI_RES_GATE]
                weak = [i for i in cand if i not in strong]
                ordered = (sorted(strong, key=lambda i: S["est_d"][i])
                           + sorted(weak, key=lambda i: S["est_d"][i]))
                subset = set(ordered[:K_SUB])
            else:
                subset = set(sorted(cand, key=lambda i: S["est_d"][i])[:K_SUB])
            polled_now = 0
            for i in range(N):
                if now_ms < S["inact"][i]:
                    continue  # skipping: ni se pollea
                poll = probe_all or (i in subset)
                if not poll:
                    continue  # no polleada: estado intacto, no cuenta fallo
                polled_now += 1
                if r[i]:
                    # regla D1 [propuesta]: anclas a <1.0 m no entran al solver
                    # (peso rssix1/d^2 las hace dominar y tumban el fix: medido)
                    if st.endswith("_D1") and d[i] < 1.0:
                        S["fails"][i] = 0
                        S["est_d"][i] = d[i]; S["est_s"][i] = s[i]
                        continue
                    rr[i] = 1; S["fails"][i] = 0
                    S["est_d"][i] = d[i]; S["est_s"][i] = s[i]
                else:
                    S["fails"][i] += 1
                    if S["fails"][i] >= 2:
                        S["inact"][i] = now_ms + 2000; S["fails"][i] = 0
            S["polled"][c % len(S["polled"])] = polled_now
            row = ",".join("%.3f" % (d[i] if rr[i] else 0.0) for i in range(N)) + "," + \
                  ",".join("%.1f" % (s[i] if rr[i] else -120.0) for i in range(N)) + "," + \
                  ",".join(str(x) for x in rr)
            lines[st].append("%d,%s" % (DT_MS, row))
    def run_pipe(lines):
        p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                           capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(f"pipeline failed rc={p.returncode}: {p.stderr[:400]}")
        out = []
        for ln in p.stdout.strip().split("\n"):
            if ln and ln != "RESET_OK":
                f = ln.split(",")
                out.append([float(f[0]), float(f[1]), float(f[2]), int(f[3]),
                            0, 0, 0, 0, int(f[8])])
        return out
    print("%-8s %-5s %-6s %-22s %-6s %-6s %s" % ("estrategia", "fix", "CEP95", "RMSE(x,y,z)", "zbias", "activas", "transicion fix/RMSExy"))
    for st in strategies:
        out = run_pipe(lines[st])
        rows = [(truth[i], o) for i, o in enumerate(out) if o is not None]
        rows = rows[200:]  # warmup
        nact = [o[8] for (_, o) in rows]
        err = [(o[0]-t_[0], o[1]-t_[1], o[2]-t_[2], o[3]) for (t_, o) in rows]
        fixes = [e[3] for e in err]
        xy = sorted(math.hypot(e[0], e[1]) for e in err if e[3])
        rmse = tuple(math.sqrt(np.mean([e[k]**2 for e in err if e[3]])) for k in range(3))
        zb = np.mean([e[2] for e in err if e[3]])
        # transiciones: ciclos en los 3 s tras cambiar de habitacion
        tr = []
        for i in range(1, len(rows)):
            if rows[i-1][0][3] != rows[i][0][3]:
                tr.extend(rows[i:min(i + 90, len(rows))])
        tfix = np.mean([o[3] for (_, o) in tr]) if tr else 0
        trxy = math.sqrt(np.mean([(o[0]-t_[0])**2 + (o[1]-t_[1])**2
                                  for (t_, o) in tr if o[3]])) if tr else 0
        print("%-8s %-5.2f %-6.3f (%.3f,%.3f,%.3f)  %+-.3f %-6.1f %.2f/%.3f" % (
            st, np.mean(fixes), xy[int(0.95*len(xy))] if xy else 9,
            rmse[0], rmse[1], rmse[2], zb, np.mean(nact), tfix, trxy))
        rooms = {}
        for (t_, o) in rows:
            rooms.setdefault(t_[3], []).append((o[0]-t_[0], o[1]-t_[1], o[2]-t_[2], o[3]))
        for room in sorted(rooms):
            e = rooms[room]
            fr = np.mean([x[3] for x in e])
            rz = math.sqrt(np.mean([x[2]**2 for x in e if x[3]]))
            print("   hab %-4s fix %.2f RMSEz %.3f (n=%d)" % (room, fr, rz, len(e)))

if __name__ == "__main__":
    main()
