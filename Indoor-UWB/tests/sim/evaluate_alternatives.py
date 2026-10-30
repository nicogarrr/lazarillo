#!/usr/bin/env python3
"""evaluate_alternatives.py - comparativa de estimadores contra el firmware real.

Todas las alternativas reciben EXACTAMENTE los mismos rangos simulados
(mismas semillas) y se miden con las mismas metricas:
  RMSE x/y/z, CEP95 (error radial xy percentil 95), fix_rate, NaN, excursion max.

Alternativas:
  A firmware   : el codigo REAL extraido del sketch (binario C++). Baseline.
  B gn_raw     : Gauss-Newton iterativo sobre rangos crudos (sin prefiltros).
  C gn_pref    : Gauss-Newton + prefiltro mediana+Kalman de distancia
                 (mismo prefiltro del firmware; aisla el cambio de solver).
  D wlsq_pref  : WLSQ cuadratico del firmware (port numpy) + prefiltro, SIN
                 Kalman de posicion (aisla el efecto del filtro de posicion).
  D2 wlsq_resid: D + rechazo del anchor con peor residuo si > 0.30 m.
  E ekf        : EKF posicion+velocidad sobre fixes Gauss-Newton (sin
                 prefiltro de distancia).
  F z_fija     : Gauss-Newton 2D con z fijada a prior 1.2 m (techo de la z
                 si se conociera la altura; muestra lo que ganaria fusionar
                 otro sensor).

Uso: evaluate_alternatives.py <pipeline> --sketch <uwb_tag.ino>
"""
import argparse
import math
import subprocess

import numpy as np

from dw3000_sim import RangeSim, load_anchors

DT = 0.033
DT_MS = 33
WARMUP = 200


# ---------- prefiltro mediana+Kalman (port fiel del firmware, para C y D) ----------
class DistFilter:
    W = 5
    def __init__(self, n):
        self.buf = np.zeros((n, self.W)); self.idx = np.zeros(n, int)
        self.init = np.zeros(n, bool)
        self.kx = np.zeros(n); self.kp = np.zeros(n)
        self.q = 0.06; self.r = 0.06
    def update(self, i, meas):
        if not self.init[i]:
            self.buf[i, :] = meas; self.init[i] = True
        self.buf[i, self.idx[i]] = meas; self.idx[i] = (self.idx[i] + 1) % self.W
        med = float(np.median(self.buf[i]))
        self.kp[i] += self.q
        k = self.kp[i] / (self.kp[i] + self.r)
        self.kx[i] += k * (med - self.kx[i])
        self.kp[i] *= (1 - k)
        return self.kx[i]
    def reset(self):
        self.__init__(self.buf.shape[0])


def w_firm(d, rssi):
    w = 10.0 ** ((rssi + 90.0) / 20.0) / (d * d + 0.1)
    return max(w, 0.001)


# ---------- solvers ----------
def solve_wlsq_firm(anchors, d, rssi, idx):
    """Port numpy del WLSQ cuadratico del firmware. Devuelve p o None."""
    H, y, w = [], [], []
    for i in idx:
        ax, ay, az = anchors[i]
        H.append([-2*ax, -2*ay, -2*az, 1.0])
        y.append(d[i]**2 - (ax*ax + ay*ay + az*az))
        w.append(w_firm(d[i], rssi[i]))
    H = np.array(H); y = np.array(y); W = np.diag(w)
    try:
        M = H.T @ W @ H
        if np.linalg.cond(M) > 1e7:
            return None
        theta = np.linalg.solve(M, H.T @ W @ y)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(theta)) or np.any(np.abs(theta[:3]) > 50):
        return None
    return theta[:3]


def solve_gn(anchors, d, idx, z_fixed=None, weights=None):
    """Gauss-Newton sobre el modelo de medida real |p - a_i| = d_i."""
    if z_fixed is not None:
        p = np.array([np.mean([anchors[i][0] for i in idx]),
                      np.mean([anchors[i][1] for i in idx])])
    else:
        p = np.array([np.mean([anchors[i][0] for i in idx]),
                      np.mean([anchors[i][1] for i in idx]), 1.0])
    for _ in range(12):
        J, r = [], []
        for k, i in enumerate(idx):
            a = np.array(anchors[i])
            pa = np.array([p[0], p[1], z_fixed if z_fixed is not None else p[2]])
            di = np.linalg.norm(pa - a)
            if di < 1e-6:
                return None
            u = (pa - a) / di
            if z_fixed is not None:
                J.append(u[:2])
            else:
                J.append(u)
            r.append(di - d[i])
        J = np.array(J); r = np.array(r)
        Wm = np.diag(weights) if weights is not None else np.eye(len(idx))
        try:
            M = J.T @ Wm @ J
            if np.linalg.cond(M) > 1e9:
                return None
            step = np.linalg.solve(M, J.T @ Wm @ r)
        except np.linalg.LinAlgError:
            return None
        p = p - step
        if np.linalg.norm(step) < 1e-6:
            break
    if not np.all(np.isfinite(p)) or np.any(np.abs(p) > 50):
        return None
    rms = math.sqrt(np.mean(r**2))
    if rms > 1.0:  # solucion inconsistente con los rangos
        return None
    if z_fixed is not None:
        return np.array([p[0], p[1], z_fixed])
    return p


# ---------- EKF posicion+velocidad sobre fixes ----------
class EKF:
    def __init__(self):
        self.x = np.zeros(6)
        self.P = np.eye(6)
        self.q_pos = 0.02; self.q_vel = 2.0
        self.r_meas = 0.15**2
        self.init = False
    def step(self, z):
        F = np.eye(6)
        for i in range(3):
            F[i, i+3] = DT
        Q = np.diag([self.q_pos]*3 + [self.q_vel]*3)
        if not self.init:
            if z is None:
                return None
            self.x[:3] = z; self.init = True
            return self.x[:3].copy()
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + Q
        if z is not None:
            H = np.zeros((3, 6))
            H[:3, :3] = np.eye(3)
            S = H @ self.P @ H.T + self.r_meas * np.eye(3)
            K = self.P @ H.T @ np.linalg.inv(S)
            self.x = self.x + K @ (z - H @ self.x)
            self.P = (np.eye(6) - K @ H) @ self.P
        return self.x[:3].copy()


# ---------- metricas ----------
def metrics(est, truth):
    est = np.array(est); truth = np.array(truth)
    ok = np.all(np.isfinite(est), axis=1)
    valid = est[ok]
    tv = truth[ok]
    if len(valid) == 0:
        return dict(rmse=[np.nan]*3, cep95=np.nan, fix=0.0, nan=int((~ok).sum()), exc=np.nan)
    err = valid - tv
    rmse = np.sqrt(np.mean(err**2, axis=0))
    radial = np.hypot(err[:, 0], err[:, 1])
    cep95 = float(np.percentile(radial, 95))
    exc = float(np.max(np.linalg.norm(err, axis=1)))
    return dict(rmse=rmse.tolist(), cep95=cep95, fix=len(valid)/len(est),
                nan=int((~ok).sum()), exc=exc)


def gen_scenario(anchors, kind, n, seed):
    if kind == "static":
        sim = RangeSim(anchors, sigma_los=0.10, seed=seed)
        truth = [(5.3, 3.2, 1.2)] * n
    elif kind == "moving_nlos":
        sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.15, p_drop=0.05, seed=seed)
        truth = [(1.0 + 8.6*(0.5+0.5*math.sin(t/400)),
                  1.0 + 4.4*(0.5+0.5*math.sin(t/250+1)), 1.2) for t in range(n)]
    elif kind == "nlos_hard":
        sim = RangeSim(anchors, sigma_los=0.10, p_nlos=0.30, p_drop=0.05, dead={2}, seed=seed)
        truth = [(3.0, 3.0, 1.2)] * n
    cycles = [sim.cycle(*p) for p in truth]
    return truth, cycles


def run_firmware(binary, cycles):
    lines = ["RESET"]
    for d, s, r in cycles:
        lines.append(",".join([str(DT_MS)] + [f"{v:.5f}" for v in d]
                              + [f"{v:.2f}" for v in s] + [str(v) for v in r]))
    p = subprocess.run([binary, "run"], input="\n".join(lines)+"\n",
                       capture_output=True, text=True)
    # fail-closed: si el binario falla o devuelve basura, la comparativa no vale
    if p.returncode != 0:
        raise SystemExit(f"evaluate_alternatives: pipeline rc={p.returncode}: "
                         f"{p.stderr.strip() or 'sin stderr'}")
    out = []
    n_cycles = 0
    for ln in p.stdout.strip().split("\n"):
        if ln in ("RESET_OK", "BIAS_OK"):
            continue
        f = ln.split(",")
        if len(f) != 9:
            raise SystemExit(f"evaluate_alternatives: linea de salida inesperada "
                             f"({len(f)} campos, se esperaban 9): {ln!r}")
        n_cycles += 1
        # fix_valid=0: el firmware RETIENE la ultima posicion (fallback 2 s);
        # contarla como fix nuevo inflaria A frente a B-F (que emiten NaN)
        if int(f[3]):
            out.append([float(f[0]), float(f[1]), float(f[2])])
        else:
            out.append([np.nan] * 3)
    if n_cycles != len(cycles):
        raise SystemExit(f"evaluate_alternatives: pipeline devolvio {n_cycles} "
                         f"ciclos, se alimentaron {len(cycles)}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pipeline")
    ap.add_argument("--sketch", required=True)
    args = ap.parse_args()
    anchors = load_anchors(args.sketch)

    scenarios = [("E1 estatico LOS", "static", 2000, 11),
                 ("E2 movimiento NLOS15%+drop5%", "moving_nlos", 5000, 22),
                 ("E3 estatico NLOS30% + A3 muerto", "nlos_hard", 2000, 33)]

    for name, kind, n, seed in scenarios:
        truth, cycles = gen_scenario(anchors, kind, n, seed)
        results = {}

        # A: firmware real
        est = run_firmware(args.pipeline, cycles)
        results["A firmware (real)"] = metrics(est[WARMUP:], truth[WARMUP:])

        # preparar prefiltro compartido
        def filtered(cycles):
            df = DistFilter(len(anchors))
            out = []
            for d, s, r in cycles:
                fd, fs, idx = [0.0]*6, [-120.0]*6, []
                for i in range(6):
                    if r[i]:
                        idx.append(i)
                        fd[i] = df.update(i, d[i]) if d[i] > 0 else 0.0
                        fs[i] = s[i]
                out.append((fd, fs, idx))
            return out

        # B: GN crudo
        est = []
        for d, s, r in cycles:
            idx = [i for i in range(6) if r[i] and d[i] > 0]
            p = solve_gn(anchors, d, idx) if len(idx) >= 4 else None
            est.append(p if p is not None else [np.nan]*3)
        results["B gn_raw"] = metrics(est[WARMUP:], truth[WARMUP:])

        # C: GN + prefiltro
        est = []
        for fd, fs, idx in filtered(cycles):
            p = solve_gn(anchors, fd, idx) if len(idx) >= 4 else None
            est.append(p if p is not None else [np.nan]*3)
        results["C gn_pref"] = metrics(est[WARMUP:], truth[WARMUP:])

        # D: WLSQ firmware + prefiltro, sin Kalman de posicion
        est = []
        for fd, fs, idx in filtered(cycles):
            p = solve_wlsq_firm(anchors, fd, fs, idx) if len(idx) >= 4 else None
            est.append(p if p is not None else [np.nan]*3)
        results["D wlsq_pref"] = metrics(est[WARMUP:], truth[WARMUP:])

        # D2: D + rechazo por residuo
        est = []
        for fd, fs, idx in filtered(cycles):
            p = None
            cur = list(idx)
            while len(cur) >= 4:
                p = solve_wlsq_firm(anchors, fd, fs, cur)
                if p is None:
                    break
                res = [abs(np.linalg.norm(p - np.array(anchors[i])) - fd[i]) for i in cur]
                worst = int(np.argmax(res))
                if res[worst] > 0.30 and len(cur) > 4:
                    cur.pop(worst); p = None
                else:
                    break
            est.append(p if p is not None else [np.nan]*3)
        results["D2 wlsq_resid"] = metrics(est[WARMUP:], truth[WARMUP:])

        # E: EKF sobre fixes GN crudos
        ekf = EKF(); est = []
        for d, s, r in cycles:
            idx = [i for i in range(6) if r[i] and d[i] > 0]
            z = solve_gn(anchors, d, idx) if len(idx) >= 4 else None
            p = ekf.step(z)
            est.append(p if p is not None else [np.nan]*3)
        results["E ekf"] = metrics(est[WARMUP:], truth[WARMUP:])

        # F: GN con z fija 1.2 (techo si la altura se conociera)
        est = []
        for d, s, r in cycles:
            idx = [i for i in range(6) if r[i] and d[i] > 0]
            p = solve_gn(anchors, d, idx, z_fixed=1.2) if len(idx) >= 3 else None
            est.append(p if p is not None else [np.nan]*3)
        results["F z_fija(1.2)"] = metrics(est[WARMUP:], truth[WARMUP:])

        print(f"\n## {name} ({n} ciclos, warmup {WARMUP})")
        print(f"{'estimador':<20} | {'RMSE x':>7} {'RMSE y':>7} {'RMSE z':>7} | {'CEP95':>6} | {'fix':>5} | {'s/fix':>4} | {'exc_max':>7}")
        for k, m in results.items():
            print(f"{k:<20} | {m['rmse'][0]:7.3f} {m['rmse'][1]:7.3f} {m['rmse'][2]:7.3f} | "
                  f"{m['cep95']:6.3f} | {m['fix']:5.2f} | {m['nan']:4d} | {m['exc']:7.2f}")


if __name__ == "__main__":
    main()
