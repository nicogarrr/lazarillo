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
from dw3000_sim import RangeSim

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
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    sk = os.path.join(a.workdir, "sketch_house.ino")
    patch_sketch_n(open(a.sketch).read(), ANCHORS, sk)
    # NOTA [medido]: los smooth limits del firmware/driver son de la SALA
    # 10.6x6.35; en la casa hay que parametrizarlos (se parchea el driver abajo)
    subprocess.run(["python3", "host/extract_core.py", sk,
                    os.path.join(a.workdir, "tag_core.cpp")], check=True,
                   cwd=os.path.dirname(os.path.abspath(__file__)) + "/..")
    binary = os.path.join(a.workdir, "pipe_house")
    here = os.path.dirname(os.path.abspath(__file__))
    adsrc = adapt_pipeline(here, a.workdir)
    # desactiva el skipping INTERNO del pipeline: se emula en Python por
    # estrategia (el interno no distingue "no polleada" de "fallo de ranging")
    src = open(adsrc).read()
    src = src.replace(
        "    if (!anchor_is_active[ii] && (long)(now_ms - anchor_inactive_ts[ii]) < (long)RETRY_INTERVAL) {",
        "    if (false) {  // skipping emulado en el driver Python (anchor_house.py)")
    # los smooth limits (port del driver, era sala 10.6x6.35) -> casa 12x8
    src = src.replace("if (x > 10.6f) x = 10.6f + (x - 10.6f) * 0.1f;",
                      "if (x > 12.0f) x = 12.0f + (x - 12.0f) * 0.1f;")
    src = src.replace("if (y > 6.40f) y = 6.40f + (y - 6.40f) * 0.1f;",
                      "if (y > 8.00f) y = 8.00f + (y - 8.00f) * 0.1f;")
    assert "12.0f" in src and "8.00f" in src, "smooth limits no parcheados"
    open(adsrc, "w").write(src)
    subprocess.run(["g++", "-O2", "-std=c++17", "-I" + a.workdir,
                    adsrc, "-o", binary], check=True)

    rng = np.random.default_rng(42)
    sim = RangeSim(ANCHORS, sigma_los=CAL["sigma_los"], p_nlos=CAL["p_nlos"],
                   p_out=CAL["p_out"], p_drop=CAL["p_drop"], seed=42)
    cycles = int(a.seconds * 1000 / DT_MS)
    strategies = ("ALL", "ALL_D1", "NEAR6", "NEAR6_D1")
    lines = {s_: [] for s_ in strategies}
    truth = []
    # estado por estrategia: skip (fails/inactive_until), estimaciones, subset
    stt = {s_: dict(fails=[0]*N, inact=[-1e9]*N, est_d=[1e9]*N,
                    est_s=[-120.0]*N, polled=[0]*N) for s_ in strategies}
    PROBE_EVERY = 30   # cada ~1 s el tag roaming pollea TODAS (descubrimiento)
    K_SUB = 6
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
