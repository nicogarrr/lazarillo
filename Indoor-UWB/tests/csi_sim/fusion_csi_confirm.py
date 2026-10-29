# Fusion UWB+CSI: confirmacion CSI post-evento (respiracion a nivel suelo).
# Lado CSI: SIMULADO con el tunel del repo (mismos parametros que lote 21).
import sys
sys.path.insert(0, '.')
import numpy as np
from csi_channel import Path, CSIChannel, breathing_disp, detect_presence

def base_paths():
    return [Path(1.0, 0.0), Path(0.4, 5e-9), Path(0.2, 11e-9)]

def human_path(dist, wall="none", seed=0):
    g = 0.10 * (2.0 / dist) ** 2 if dist > 2 else 0.10
    r = np.random.default_rng(seed)
    return Path(g, dist/3e8, disp_fn=breathing_disp(0.25, 7.0, rng=r), wall=wall)

# persona caida: respirando a 2.5 m LOS del nodo CSI (SIM)
ok = 0; N = 20
for s in range(N):
    ch = CSIChannel(base_paths() + [human_path(2.5, seed=s)], snr_db=25, seed=100+s)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H)
    ok += bool(det.any())
print(f"CSI SIM persona caida respirando a 2.5 m LOS: presencia {ok}/{N}")

# tag soltado: habitacion sin persona (solo estaticos + ruido)
ok2 = 0
for s in range(N):
    ch = CSIChannel(base_paths(), snr_db=25, seed=200+s)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H)
    ok2 += bool(det.any())
print(f"CSI SIM habitacion vacia (tag soltado): falsa presencia {ok2}/{N}")
