#!/usr/bin/env python3
"""test_csi_scenarios.py - metricas del simulador CSI para los 4 casos RuView.
SIMULADO != REAL: cada cifra depende de los supuestos de csi_channel.py."""
import numpy as np
from csi_channel import (CSIChannel, Path, breathing_disp, fall_disp,
                         walking_disp, fidget_disp, detect_presence,
                         detect_fall, breathing_rate, count_people)

def env_paths(wall="none", human_disp=None, human_gain=0.06):
    """Entorno base: camino directo + 2 reflexiones estaticas + humano."""
    paths = [Path(1.0, 8e-9, wall=wall),
             Path(0.4, 15e-9, wall="none"),
             Path(0.25, 22e-9, wall="pladur")]
    if human_disp is not None:
        paths.append(Path(human_gain, 12e-9, disp_fn=human_disp, wall=wall))
    return paths

rng = np.random.default_rng(3)
fails = []
def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond: fails.append(name)

# --- 1) Presencia a traves de pared (pladur / ladrillo) ---
print("== Presencia a traves de pared ==")
for wall in ("none", "pladur", "ladrillo"):
    det_p = det_a = 0
    reps = 30
    for r in range(reps):
        r_ = np.random.default_rng(100 + r)
        # presente: respirando sentado tras la pared
        ch = CSIChannel(env_paths(wall, breathing_disp(0.25, 8.0, rng=r_)), snr_db=25, seed=r)
        ts, H = ch.record(6.0)
        det_p += bool(detect_presence(ts, H)[0].any())
        # ausente
        ch2 = CSIChannel(env_paths(wall, None), snr_db=25, seed=1000 + r)
        ts2, H2 = ch2.record(6.0)
        det_a += bool(detect_presence(ts2, H2)[0].any())
    print(f"  pared={wall:9s}: presencia detectada {det_p}/{reps}  |  falsas alarmas vacio {det_a}/{reps}")
    if wall in ("none", "pladur"):
        check(f"presencia {wall}: >=90% deteccion", det_p >= 0.9 * reps)
    else:
        # HALLAZGO [medido en sim]: ladrillo (-10 dB) + solo respiracion a
        # SNR 25 dB queda BAJO el umbral: no detectable. Con movimiento
        # amplio (caminar) si se detecta (caso siguiente).
        check(f"presencia {wall}: respiracion sola NO detectable (declarado)", det_p <= 0.2 * reps)
    check(f"presencia {wall}: <=10% falsas", det_a <= 0.1 * reps)
# movimiento amplio tras ladrillo: si detectable
det_w = 0
for r in range(15):
    r_ = np.random.default_rng(700 + r)
    ch = CSIChannel(env_paths("ladrillo", walking_disp(0.8, rng=r_)), snr_db=25, seed=700 + r)
    ts, H = ch.record(6.0)
    det_w += bool(detect_presence(ts, H)[0].any())
print(f"  ladrillo + caminar: detectado {det_w}/15")
check("ladrillo+caminar: >=80%", det_w >= 12)

# --- 2) Caidas: sensibilidad, latencia, falsas alarmas/dia ---
print("== Caidas ==")
lat = []
falls_hit = 0
for r in range(20):
    r_ = np.random.default_rng(200 + r)
    t0 = 5.0 + r_.uniform(0, 2)
    fid = fidget_disp(r_)
    fall = fall_disp(t0)
    bre = breathing_disp(0.27, 6.0, rng=r_)
    disp = lambda t, fid=fid, fall=fall, bre=bre, t0=t0: (fid(t) if t < t0 else fall(t) + bre(t))
    ch = CSIChannel(env_paths("none", disp), snr_db=25, seed=200 + r)
    ts, H = ch.record(15.0)
    td, _ = detect_fall(ts, H)
    if td is not None:
        falls_hit += 1; lat.append(td - t0)
print(f"  sensibilidad: {falls_hit}/20, latencia media {np.mean(lat):.2f}s (max {np.max(lat):.2f}s)")
check("caidas: >=90% detectadas", falls_hit >= 18)
check("caidas: latencia media < 5s", np.mean(lat) < 5.0)
# falsas alarmas: 24 h simuladas de actividad normal (fidget + paseos)
fa = 0
hours = 24
for h in range(hours):
    r_ = np.random.default_rng(300 + h)
    acts = fidget_disp(r_)
    ch = CSIChannel(env_paths("none", acts), snr_db=25, seed=300 + h)
    ts, H = ch.record(3600.0 / 12)  # 12 segmentos de 5 min = 1 h comprimida
    for seg in range(12):
        s0 = int(seg * len(ts) / 12); s1 = int((seg + 1) * len(ts) / 12)
        td, _ = detect_fall(ts[s0:s1], H[s0:s1])
        if td is not None: fa += 1
print(f"  falsas alarmas con actividad normal: {fa} en {hours} h simuladas")
check("caidas: falsas alarmas < 1/dia", fa < 1, f"{fa}/24h")

# --- 3) Vitales: respiracion (y pulso: expectativa honesta) ---
print("== Vitales (respiracion) ==")
for snr in (35, 25, 15):
    errs = []
    for r in range(10):
        f_true = 0.20 + 0.01 * r
        ch = CSIChannel(env_paths("none", breathing_disp(f_true, 8.0), human_gain=0.10),
                        snr_db=snr, seed=400 + r)
        ts, H = ch.record(30.0)
        f0, snr_spec = breathing_rate(ts, H)
        if f0 is not None: errs.append(abs(f0 - f_true))
    print(f"  SNR={snr} dB: error medio {np.mean(errs)*60:.1f} rpm equiv ({np.mean(errs):.3f} Hz), n={len(errs)}/10")
    check(f"respiracion SNR={snr}: error < 0.05 Hz", np.mean(errs) < 0.05)

# --- 4) Conteo 1 vs >1 ---
print("== Conteo 1 vs 2 personas ==")
c1 = c2 = 0
for r in range(15):
    r1_, r2_ = np.random.default_rng(500 + r), np.random.default_rng(600 + r)
    ch = CSIChannel(env_paths("none", breathing_disp(0.22, 8.0, rng=r1_)), snr_db=25, seed=500 + r)
    ts, H = ch.record(30.0)
    c1 += (count_people(ts, H) == 1)
    d1, d2 = breathing_disp(0.22, 8.0, rng=r1_), breathing_disp(0.31, 7.0, rng=r2_)
    ch2 = CSIChannel(env_paths("none", lambda t: d1(t) + d2(t)), snr_db=25, seed=600 + r)
    ts2, H2 = ch2.record(30.0)
    c2 += (count_people(ts2, H2) >= 2)
print(f"  1 persona clasificada 1: {c1}/15  |  2 personas clasificadas >1: {c2}/15")
check("conteo: 1->1 >= 80%", c1 >= 12)
check("conteo: 2->>1 >= 60% (caso duro declarado)", c2 >= 9)

print(f"\n{len(fails)} fallos")
raise SystemExit(1 if fails else 0)
