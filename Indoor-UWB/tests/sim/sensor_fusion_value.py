#!/usr/bin/env python3
"""Valor marginal de sensores adicionales en la fusion de caidas (lote 32).

SIMULACION parametrica 1D (z) con las mismas reglas del lote 25:
- UWB: observacion z con ruido gaussiano sigma_uwb a 15 Hz, Kalman 2 estados
  (pos, vel) como el firmware; detector vz<-0.8 m/s (ventana 1 s) + z_post<0.35 m.
- Barometro (BMP390): altitud relativa, sigma_baro corto plazo, deriva lenta
  random-walk, 10 Hz; se funde como segunda observacion en el Kalman.
- IMU (acelerometro 100 Hz): a_z = z'' + ruido; detector de impacto:
  caida libre (|a|<2 m/s2 >120 ms) seguida de pico |a|>25 m/s2.

Escenarios: caida real, sentarse rapido, agacharse, tumbarse en sofa,
soltar el tag. Salida: RMSE z (UWB vs UWB+baro), latencia de deteccion
(UWB vs IMU vs fusion), FP por escenario, discriminacion tag-soltado.
Todo [SIMULADO]: las trayectorias son parametricas, no grabadas.
"""
import numpy as np

FS_UWB = 15.0      # Hz (medido emu lote 25: 15.2 Hz de fix)
FS_BARO = 10.0
FS_IMU = 100.0
SIG_UWB = 0.22     # m [medido real: bias ancla -> z x4.5; sigma post-bias ~5 cm -> z ~0.2 m]
SIG_BARO = 0.06    # m, precision relativa tipica BMP390 en segundos [leido datasheet]
DRIFT_BARO = 0.02  # m/s deriva random-walk lenta [hipotesis]
SIG_ACC = 0.6      # m/s2 ruido IMU mano/muñeca [leido]
G = 9.81


def trayectoria(kind, T=8.0, seed=0):
    """Devuelve (t, z) de la trayectoria verdadera del tag (llevado en pecho, z0~1.2)."""
    rng = np.random.default_rng(seed)
    dt = 1e-3
    t = np.arange(0, T, dt)
    z = np.full_like(t, 1.20)
    t0 = 3.0  # inicio del evento
    if kind == 'caida':
        dur = 0.55
        m = (t >= t0) & (t < t0 + dur)
        z[m] = 1.20 - 0.5 * G * (t[m] - t0) ** 2 * 0.90  # caida real: el pecho ve casi caida libre
        z[t >= t0 + dur] = 0.20
    elif kind == 'sentarse':
        m = t >= t0
        z[m] = 1.20 - 0.60 * (1 - np.exp(-(t[m] - t0) / 0.35))
    elif kind == 'agacharse':
        m = (t >= t0) & (t < t0 + 1.6)
        z[m] = 1.20 - 0.45 * np.sin(np.pi * (t[m] - t0) / 1.6)
    elif kind == 'sofa':
        m = t >= t0
        z[m] = 1.20 - 0.70 * (1 - np.exp(-(t[m] - t0) / 0.8))
    elif kind == 'tag_soltado':
        dur = 0.50
        m = (t >= t0) & (t < t0 + dur)
        z[m] = 1.20 - 0.5 * G * (t[m] - t0) ** 2 * 1.00  # tag soltado: caida libre pura
        z[t >= t0 + dur] = 0.05
    if seed != 999999:  # 999999 = trayectoria limpia para derivadas
        z += rng.normal(0, 0.005, z.shape)  # micro movimiento
    return t, z, t0


def kalman_z(t_obs, z_obs, baro_obs=None, q=0.35):
    """KF 1D pos+vel con observaciones UWB (y opcional baro). Devuelve z_suave, vz."""
    dt = 1.0 / FS_UWB
    x = np.array([z_obs[0], 0.0]); P = np.eye(2)
    F = np.array([[1, dt], [0, 1.0]]); Q = q * np.array([[dt**3/3, dt**2/2], [dt**2/2, dt]])
    H = np.array([[1.0, 0.0]])
    zs, vs = [], []
    bi = 0
    for i, zo in enumerate(z_obs):
        x = F @ x; P = F @ P @ F.T + Q
        # update UWB
        K = P @ H.T / (H @ P @ H.T + SIG_UWB**2)
        x = x + K[:, 0] * (zo - H @ x); P = (np.eye(2) - np.outer(K[:, 0], H)) @ P
        # update baro (si hay muestra en este instante)
        if baro_obs is not None:
            while bi < len(baro_obs[0]) and baro_obs[0][bi] <= t_obs[i]:
                Kb = P @ H.T / (H @ P @ H.T + SIG_BARO**2)
                x = x + Kb[:, 0] * (baro_obs[1][bi] - H @ x)
                P = (np.eye(2) - np.outer(Kb[:, 0], H)) @ P
                bi += 1
        zs.append(x[0]); vs.append(x[1])
    return np.array(zs), np.array(vs)


def detect_uwb(t, zs, vs, zpre=1.2):
    """Regla lote 25. Devuelve t_deteccion o None."""
    win = int(1.0 * FS_UWB)
    for i in range(win, len(t)):
        # vz medio sostenido en la ventana de 1 s (como el firmware, mas conservador)
        if vs[i - win:i].mean() < -0.8 and vs[i] < -0.5:
            j = min(i + int(3.0 * FS_UWB), len(t) - 1)
            if zs[i:j].min() < 0.35:
                return t[i]
    return None


def detect_imu(t, a):
    """Free-fall >120 ms seguido de impacto >25 m/s2. Devuelve t_deteccion o None."""
    low = np.abs(a) < 2.5
    imp = np.abs(a) > 25.0
    nlow = int(0.120 * FS_IMU)
    for i in range(len(t)):
        if imp[i]:
            lo = max(0, i - int(1.0 * FS_IMU))
            seg = low[lo:i]
            if len(seg) >= nlow and np.convolve(seg.astype(int), np.ones(nlow, dtype=int), 'valid').max() >= nlow:
                return t[i]
    return None


def detect_baro(t_b, zb, t0):
    """Caida de altitud baro >0.5 m en <1 s (independiente de UWB)."""
    for i in range(1, len(t_b)):
        j = np.searchsorted(t_b, t_b[i] - 1.0)
        if zb[j] - zb[i] > 0.5:
            return t_b[i]
    return None


def run(seed):
    res = {}
    for kind in ['caida', 'sentarse', 'agacharse', 'sofa', 'tag_soltado']:
        rng = np.random.default_rng(1000 + seed)
        t, z, t0 = trayectoria(kind, seed=seed)
        # UWB obs
        tu = np.arange(0, t[-1], 1 / FS_UWB)
        zu_true = np.interp(tu, t, z)
        zu = zu_true + rng.normal(0, SIG_UWB, zu_true.shape)
        # baro obs
        tb = np.arange(0, t[-1], 1 / FS_BARO)
        zb_true = np.interp(tb, t, z)
        drift = np.cumsum(rng.normal(0, DRIFT_BARO / np.sqrt(FS_BARO), tb.shape))
        zb = zb_true + drift + rng.normal(0, SIG_BARO, tb.shape)
        # IMU
        ti = np.arange(0, t[-1], 1 / FS_IMU)
        # fuerza especifica vertical ANALITICA (a = G + z''): reposo = G,
        # caida libre ~0, impacto = pico de deceleracion
        a = np.full(ti.shape, G)
        if kind in ('caida', 'tag_soltado'):
            fac = 0.90 if kind == 'caida' else 1.00
            dur = 0.55 if kind == 'caida' else 0.50
            f = (ti >= 3.0) & (ti < 3.0 + dur)
            a[f] = G - fac * G                    # casi caida libre
            v_imp = fac * G * dur                 # velocidad al llegar al suelo
            t_imp = v_imp / 60.0                  # decel de 60 m/s2
            im = (ti >= 3.0 + dur) & (ti < 3.0 + dur + max(t_imp, 0.03))
            a[im] = G + 60.0                      # pico de impacto
        a += rng.normal(0, SIG_ACC, ti.shape)
        # KFs
        zs_u, vs_u = kalman_z(tu, zu)
        zs_b, vs_b = kalman_z(tu, zu, (tb, zb))
        # metricas
        mask = tu > 1.0
        rmse_u = np.sqrt(np.mean((zs_u[mask] - zu_true[mask]) ** 2))
        rmse_b = np.sqrt(np.mean((zs_b[mask] - zu_true[mask]) ** 2))
        lat = {}
        d = detect_uwb(tu, zs_u, vs_u); lat['uwb'] = None if d is None else d - t0
        d = detect_uwb(tu, zs_b, vs_b); lat['uwb_baro'] = None if d is None else d - t0
        d = detect_imu(ti, a); lat['imu'] = None if d is None else d - t0
        d = detect_baro(tb, zb, t0); lat['baro'] = None if d is None else d - t0
        res[kind] = dict(rmse_u=rmse_u, rmse_b=rmse_b, **lat)
    return res


if __name__ == '__main__':
    kinds = ['caida', 'sentarse', 'agacharse', 'sofa', 'tag_soltado']
    sens = ['uwb', 'uwb_baro', 'imu', 'baro']
    agg = {k: {s: [] for s in sens} | {'rmse_u': [], 'rmse_b': []} for k in kinds}
    N = 12
    for seed in range(N):
        r = run(seed)
        for k in kinds:
            for key in agg[k]:
                v = r[k].get(key)
                if v is not None:
                    agg[k][key].append(v)
    print('%-13s %-9s %-9s | latencias de deteccion (s) desde inicio del evento' % ('escenario', 'RMSEz UWB', 'RMSEz +baro'))
    print('%-13s %-9s %-9s | %-19s %-19s %-19s %-19s' % ('', '', '', 'UWB (lote25)', 'UWB+baro', 'IMU impacto', 'baro solo'))
    for k in kinds:
        a = agg[k]
        cells = []
        for s in sens:
            v = a[s]
            if s == 'imu' and k != 'caida' and k != 'tag_soltado':
                cells.append('FP %d/%d' % (len(v), N))
            elif len(v) == 0:
                cells.append('sin deteccion (0/%d)' % N)
            elif len(v) < N:
                cells.append('%.2f (%d/%d)' % (np.mean(v), len(v), N))
            else:
                cells.append('%.2f' % np.mean(v))
        print('%-13s %-9.3f %-9.3f | %-19s %-19s %-19s %-19s' % (
            k, np.mean(a['rmse_u']), np.mean(a['rmse_b']), *cells))

    # ---- umbrales fail-closed (carril 8) ----
    # Este informe era solo informativo (rc=0 siempre). Ahora rc=1 si se
    # rompe una propiedad de seguridad de la fusion de caidas. Semillas
    # fijas -> deterministico; margenes ~2x sobre lo medido [todo SIMULADO
    # parametrico 1D]. Los "declarado" fijan limites conocidos: si el sim
    # mejora y los rompe, se actualizan AQUI explicitamente.
    fails = []
    def check(name, cond, extra=""):
        print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
        if not cond: fails.append(name)

    def mean(v):
        return float(np.mean(v)) if v else float('nan')

    for k in kinds:
        a = agg[k]
        rmse_u, rmse_b = mean(a['rmse_u']), mean(a['rmse_b'])
        # medido: rmse_u 0.104-0.135, rmse_b 0.050-0.087 (~0.65x)
        check(f"{k}: RMSE z UWB <= 0.30 m", rmse_u <= 0.30, f"{rmse_u:.3f}")
        check(f"{k}: baro mejora RMSE z >=20%", rmse_b <= 0.8 * rmse_u,
              f"{rmse_b:.3f} vs {rmse_u:.3f}")
    for k in ('caida', 'tag_soltado'):
        a = agg[k]
        check(f"{k}: UWB detecta >=11/12", len(a['uwb']) >= 11, f"{len(a['uwb'])}/12")
        check(f"{k}: latencia UWB <= 2 s", mean(a['uwb']) <= 2.0, f"{mean(a['uwb']):.2f} s")
        check(f"{k}: IMU detecta >=11/12", len(a['imu']) >= 11, f"{len(a['imu'])}/12")
        check(f"{k}: latencia IMU <= 1.5 s", mean(a['imu']) <= 1.5, f"{mean(a['imu']):.2f} s")
    for k in ('sentarse', 'agacharse', 'sofa'):
        a = agg[k]
        # medido: 0/12 FP en UWB e IMU
        check(f"{k}: UWB sin falsa alarma (<=1/12)", len(a['uwb']) <= 1, f"{len(a['uwb'])}/12")
        check(f"{k}: IMU sin falsa alarma (<=1/12)", len(a['imu']) <= 1, f"{len(a['imu'])}/12")
        # HALLAZGO [SIMULADO]: el barometro SOLO no discrimina sentarse/
        # agacharse/sofa de una caida (dispara en 10-12/12). Declarado.
        check(f"{k}: baro solo dispara (declarado)", len(a['baro']) >= 8, f"{len(a['baro'])}/12")
    print(f"\n{len(fails)} fallos")
    raise SystemExit(1 if fails else 0)
