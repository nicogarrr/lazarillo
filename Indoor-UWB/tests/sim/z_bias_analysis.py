#!/usr/bin/env python3
"""z_bias_analysis.py - por que la z es mala: geometria vs sesgo sistematico.

Contexto: con anchors a 0.8/1.8 m la CRLB da sigma_z ~ 0.39 m (sigma=10 cm),
pero Nico observo en el TFG que subir anchors a 2.2 m NO arreglaba la z.
La CRLB solo modela RUIDO aleatorio; un SESGO sistematico de rango (delay de
antena por anchor, error en la posicion de los anchors, NLOS, patron de
antena) no se promedia y se proyecta a la posicion segun (H'WH)^-1 H'W b.

Partes:
  A [teoria] CRLB sigma_z para 4 geometrias (actual, todo a 2.2, un anchor
     alto, diversidad 0.1/2.5).
  B [teoria] Proyeccion de sesgo: delta_p = (H'WH)^-1 H'W b para b comun
     (+10 cm) y b por anchor (aleatorio +-20 cm, Monte Carlo).
  C [medido] Pipeline REAL (codigo del sketch) con ambas geometrias y sesgos
     inyectados: RMSE z medido.
  D [medido] Ajuste de sesgo por anchor sobre los CSV reales estaticos
     (posicion + 6 sesgos por minimos cuadrados; el modo comun se confunde
     con z por construccion: se fija media(b)=0 y se reportan diferenciales).

Uso: z_bias_analysis.py <pipeline_geom_actual> <pipeline_geom_alta> <sketch> [csv...]
"""
import math
import subprocess
import sys

import numpy as np

from dw3000_sim import RangeSim, load_anchors, rssi_model

SIGMA = 0.10
DT_MS = 33
WARMUP = 200


def geometry_variants(anchors):
    a = np.array(anchors, float)
    low = a.copy();  # actual
    all22 = a.copy(); all22[:, 2] = 2.2                       # todo a 2.2 (TFG?)
    one_high = a.copy(); one_high[5, 2] = 2.5                 # A6 subido
    diverse = a.copy(); diverse[:, 2] = [0.1, 2.5, 0.1, 2.5, 0.1, 2.5]  # max diversidad
    return {"actual 0.8/1.8": low, "todo a 2.2": all22,
            "A6 a 2.5": one_high, "diversidad 0.1/2.5": diverse}


def H_los(anchors, p):
    H = np.array([np.array(p) - np.array(a) for a in anchors], float)
    d = np.linalg.norm(H, axis=1)
    return H / d[:, None]


def crlb_z(anchors, p, sigma=SIGMA):
    H = H_los(anchors, p)
    try:
        cov = sigma**2 * np.linalg.inv(H.T @ H)
    except np.linalg.LinAlgError:
        return [float("inf")] * 3
    return np.sqrt(np.diag(cov))


def bias_projection(anchors, p, b):
    """delta_p = (H'H)^-1 H' b : error de posicion por sesgo de rango b."""
    H = H_los(anchors, p)
    try:
        return np.linalg.solve(H.T @ H, H.T @ b)
    except np.linalg.LinAlgError:
        return np.array([np.nan] * 3)


def run_pipeline(binary, lines):
    p = subprocess.run([binary, "run"], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    # sin este chequeo, un crash del pipeline a mitad de salida dejaba
    # datos TRUNCADOS y las metricas se computaban sobre ellos en silencio
    if p.returncode != 0:
        raise SystemExit(f"pipeline fallo (rc={p.returncode}): {p.stderr[:500]}")
    out = []
    for ln in p.stdout.strip().split("\n"):
        if ln != "RESET_OK":
            f = ln.split(",")
            out.append([float(f[0]), float(f[1]), float(f[2])])
    return out


def mc_with_bias(binary, anchors, biases, seed, n=2000, p_nlos=0.0):
    """Monte Carlo con el codigo real: sesgo constante por anchor (m)."""
    sim = RangeSim(anchors, sigma_los=SIGMA, p_nlos=p_nlos, seed=seed)
    center = (5.3, 3.2, 1.2)
    lines = ["RESET"]
    for _ in range(n):
        d, s, r = sim.cycle(*center)
        d = [di + biases[i] if r[i] else 0.0 for i, di in enumerate(d)]
        lines.append(",".join([str(DT_MS)] + [f"{v:.5f}" for v in d]
                              + [f"{v:.2f}" for v in s] + [str(v) for v in r]))
    est = np.array(run_pipeline(binary, lines))[WARMUP:]
    err = est - np.array(center)
    rmse = np.sqrt(np.mean(err**2, axis=0))
    return rmse, np.mean(err, axis=0)


def fit_biases(csv_path, anchors):
    """Ajusta posicion por fila + sesgo constante por anchor (media 0)."""
    import csv as csvmod
    rows = []
    with open(csv_path, newline="") as f:
        for row in csvmod.DictReader(f):
            d = []
            for i in range(1, 7):
                try:
                    d.append(float(row[f"anchor_{i}_dist"]))
                except (KeyError, ValueError):
                    d.append(0.0)
            if sum(1 for v in d if v > 0) >= 4:
                rows.append(d)
    if len(rows) < 50:
        return None
    rows = np.array(rows)[:: max(1, len(rows)//400)]  # subsampleo: posicion casi estatica
    n = len(rows)
    anchors = np.array(anchors, float)

    # Minimos cuadrados alternados (posiciones <-> sesgos), 30 iter:
    # converge rapido y es O(n) por iteracion.
    pos = np.tile(np.array([5.3, 3.2, 1.2]), (n, 1))
    b = np.zeros(6)
    for _ in range(30):
        # fijado b, ajusta cada posicion por Gauss-Newton (5 it)
        for k in range(n):
            p = pos[k].copy()
            for _ in range(5):
                J, rr = [], []
                for i in range(6):
                    if rows[k, i] > 0:
                        dv = p - anchors[i]
                        di = np.linalg.norm(dv)
                        if di > 1e-9:
                            J.append(dv / di)
                            rr.append(di + b[i] - rows[k, i])
                if len(J) < 4:
                    break
                J = np.array(J); rr = np.array(rr)
                try:
                    step = np.linalg.solve(J.T @ J + 1e-6*np.eye(3), J.T @ rr)
                except np.linalg.LinAlgError:
                    break
                p = p - step
            pos[k] = p
        # fijadas posiciones, sesgo = media de residuos por anchor
        for i in range(6):
            res = [rows[k, i] - np.linalg.norm(pos[k] - anchors[i])
                   for k in range(n) if rows[k, i] > 0]
            b[i] = np.mean(res) if res else 0.0
        b = b - b.mean()  # gauge: el modo comun se lo come z
    # residual RMS con y sin sesgos
    def rms(with_b):
        rr = []
        for k in range(n):
            for i in range(6):
                if rows[k, i] > 0:
                    rr.append(np.linalg.norm(pos[k] - anchors[i]) + (b[i] if with_b else 0.0) - rows[k, i])
        return float(np.sqrt(np.mean(np.array(rr)**2)))
    return b, rms(True), rms(False), n


def main():
    pipe_cur, pipe_high, sketch = sys.argv[1], sys.argv[2], sys.argv[3]
    csvs = sys.argv[4:]
    anchors = load_anchors(sketch)
    center = (5.3, 3.2, 1.2)
    layouts = geometry_variants(anchors)

    print("## A. CRLB sigma_z por geometria [teoria, sigma=10cm]\n")
    print(f"{'geometria':>20} | {'sigma_x':>7} {'sigma_y':>7} {'sigma_z':>7}")
    for name, lay in layouts.items():
        sx, sy, sz = crlb_z(lay, center)
        print(f"{name:>20} | {sx:7.3f} {sy:7.3f} {sz:7.3f}")

    print("\n## B. Proyeccion de sesgo a posicion [teoria]\n")
    for name, lay in layouts.items():
        dz_common = bias_projection(lay, center, np.full(6, 0.10))
        rng = np.random.default_rng(7)
        dz = []
        dxy = []
        for _ in range(2000):
            b = rng.uniform(-0.20, 0.20, 6)
            dp = bias_projection(lay, center, b)
            dz.append(dp[2]); dxy.append(np.hypot(dp[0], dp[1]))
        print(f"{name:>20} | sesgo comun +10cm -> dz={dz_common[2]:+.3f} m | "
              f"sesgo por anchor ±20cm -> RMS dz={np.sqrt(np.mean(np.array(dz)**2)):.3f} m, "
              f"RMS dxy={np.sqrt(np.mean(np.array(dxy)**2)):.3f} m")

    print("\n## C. Codigo real del firmware con sesgos inyectados [medido]\n")
    zero = np.zeros(6)
    rng = np.random.default_rng(3)
    per_anchor = rng.uniform(-0.20, 0.30, 6)
    print(f"sesgos por anchor usados (m): {np.round(per_anchor, 3)}")
    for label, binary, lay in [("geometria actual", pipe_cur, anchors),
                               ("diversidad 0.1/2.5", pipe_high, layouts["diversidad 0.1/2.5"])]:
        # el binario alto lleva la geometria alta compilada; los rangos se generan con esa geometria
        rmse0, _ = mc_with_bias(binary, lay, zero, seed=11)
        rmse1, bias1 = mc_with_bias(binary, lay, np.full(6, 0.15), seed=11)
        rmse2, bias2 = mc_with_bias(binary, lay, per_anchor, seed=11)
        rmse3, _ = mc_with_bias(binary, lay, zero, seed=11, p_nlos=0.15)
        print(f"{label:>22}: sin sesgo RMSEz={rmse0[2]:.3f} | comun+15cm RMSEz={rmse1[2]:.3f} (bias z={bias1[2]:+.3f}) | "
              f"por-anchor RMSEz={rmse2[2]:.3f} (bias z={bias2[2]:+.3f}) | NLOS15% RMSEz={rmse3[2]:.3f}")

    if csvs:
        print("\n## D. Sesgo por anchor estimado de los CSV reales [medido]\n")
        for c in csvs:
            r = fit_biases(c, anchors)
            if r is None:
                print(f"{c}: pocas filas")
                continue
            b, rms_b, rms_0, n = r
            print(f"{c.split('/')[-1]}: n={n} filas")
            print(f"  sesgo diferencial por anchor (m): {np.round(b, 3)}")
            print(f"  residual RMS: sin sesgos {rms_0:.3f} m -> con sesgos {rms_b:.3f} m")


if __name__ == "__main__":
    main()
