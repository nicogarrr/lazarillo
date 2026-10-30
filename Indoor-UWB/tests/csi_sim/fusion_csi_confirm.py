# Fusion UWB+CSI: confirmacion CSI post-evento (respiracion a nivel suelo).
#
# TODO LO DE ESTE SCRIPT ES SIMULADO con el tunel CSI del repo
# (csi_channel.py, mismos parametros que lote 21). Ninguna cifra de aqui es
# dato real. Las medidas con datos reales (CSI-Bench, lotes 31/37/43/46)
# viven en tests/results/fusion_uwb_csi.txt y tests/results/csi_confirm_window.txt
# y MANDAN sobre cualquier cifra SIM de este script: en real la confirmacion
# CSI es PRIORIZADORA (vacia 66-78%, persona 66-84%), nunca filtro perfecto.
#
# Que aporta entonces este sim: acotar DONDE deja de funcionar la cadena
# fisica de deteccion (distancia, pared, SNR, tasa de paquetes) y destapar
# falsos positivos no humanos (ventilador) ANTES de fiar el diseno a ellos.
import sys
sys.path.insert(0, '.')
import numpy as np
from csi_channel import Path, CSIChannel, breathing_disp, detect_presence

N = 20  # realizaciones por configuracion (semillas 100+s / 200+s, como lote 25)

def base_paths():
    return [Path(1.0, 0.0), Path(0.4, 5e-9), Path(0.2, 11e-9)]

def human_path(dist, wall="none", seed=0, rate_hz=0.25, depth_mm=7.0):
    g = 0.10 * (2.0 / dist) ** 2 if dist > 2 else 0.10
    r = np.random.default_rng(seed)
    return Path(g, dist/3e8, disp_fn=breathing_disp(rate_hz, depth_mm, rng=r), wall=wall)

def fan_path(dist=1.5, seed=0):
    # Ventilador: reflector pequeno con oscilacion rapida (aspas ~9 Hz),
    # ganancia como un torso a esa distancia. Movimiento NO humano.
    r = np.random.default_rng(seed)
    ph = r.uniform(0, 2 * np.pi)
    g = 0.10 * (2.0 / dist) ** 2 if dist > 2 else 0.10
    return Path(g, dist/3e8, disp_fn=lambda t: 0.002 * np.sin(2 * np.pi * 9.0 * t + ph))

def run(tag, paths_fn, pkt_hz=50, snr_db=25, n=N):
    ok = 0
    for s in range(n):
        ch = CSIChannel(base_paths() + paths_fn(s), snr_db=snr_db, seed=100+s, pkt_hz=pkt_hz)
        ts, H = ch.record(30)
        det, lvl = detect_presence(ts, H, pkt_hz=pkt_hz)
        ok += bool(det.any())
    print(f"[SIM] {tag}: presencia {ok}/{n}")
    return ok

print("== A. Baseline lote 25 (referencia de continuidad) ==")
run("persona caida respirando 2.5 m LOS, 50 Hz", lambda s: [human_path(2.5, seed=s)])
ok_empty = 0
for s in range(N):
    ch = CSIChannel(base_paths(), snr_db=25, seed=200+s)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H, pkt_hz=ch.pkt_hz)
    ok_empty += bool(det.any())
print(f"[SIM] habitacion vacia (tag soltado), 50 Hz: falsa presencia {ok_empty}/{N}")

print("== B. Tasa de paquetes (enlace domestico ahorro energia: 10-20 pkt/s) ==")
for hz in (50, 20, 10):
    run(f"persona 2.5 m LOS, {hz} pkt/s", lambda s: [human_path(2.5, seed=s)], pkt_hz=hz)
ok = 0
for s in range(N):
    ch = CSIChannel(base_paths(), snr_db=25, seed=200+s, pkt_hz=10)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H, pkt_hz=ch.pkt_hz)
    ok += bool(det.any())
print(f"[SIM] habitacion vacia, 10 pkt/s: falsa presencia {ok}/{N}")

print("== C. Distancia LOS (donde muere la confirmacion por alcance) ==")
for d in (1.5, 2.5, 4.0, 6.0):
    run(f"persona {d} m LOS", lambda s, d=d: [human_path(d, seed=s)])

print("== D. Pared entre el nodo CSI y la persona (2.5 m) ==")
for w in ("pladur", "ladrillo"):
    run(f"persona 2.5 m tras {w}", lambda s, w=w: [human_path(2.5, wall=w, seed=s)])

print("== E. SNR (2.5 m LOS) ==")
for snr in (15, 35):
    run(f"persona 2.5 m LOS, SNR {snr} dB", lambda s: [human_path(2.5, seed=s)], snr_db=snr)

print("== F. Respiracion superficial (4 mm; anciano dormido boca arriba) ==")
run("persona 2.5 m LOS, respiracion 4 mm", lambda s: [human_path(2.5, seed=s, depth_mm=4.0)])

print("== G. Negativo duro: ventilador (movimiento periodico NO humano) ==")
run("ventilador 1.5 m, habitacion sin persona", lambda s: [fan_path(1.5, seed=s)])

print("== H. Ventana de observacion minima para la confirmacion (post-alarma UWB) ==")
# La fusion necesita saber a los cuantos segundos de escucha el nodo CSI
# separa persona-respirando de habitacion-vacia. Medimos deteccion vs W
# truncando el mismo registro de 30 s. Complementa el dato real del lote 37
# (techo CV5 con ~200 paquetes, in-situ): aqui se mide la cadena fisica
# completa del detector en sim, no el clasificador ML.
for hz in (50, 20, 10):
    for tag, mk, seed0 in (("persona 2.5 m LOS", lambda s: [human_path(2.5, seed=s)], 100),
                           ("habitacion vacia   ", lambda s: [], 200)):
        recs = []
        for s in range(N):
            ch = CSIChannel(base_paths() + mk(s), snr_db=25, seed=seed0+s, pkt_hz=hz)
            ts, H = ch.record(30)
            recs.append((ts, H))
        line = []
        for W in (5, 10, 15, 20, 30):
            ok = 0
            for ts, H in recs:
                nW = int(W * hz)
                det, _ = detect_presence(ts[:nW], H[:nW], pkt_hz=hz)
                ok += bool(det.any())
            line.append(f"W={W}s:{ok}/{N}")
        print(f"[SIM] {hz:2d} pkt/s {tag}: " + "  ".join(line))

print("== I. Cadena del FIRMWARE (fase de subportadora primaria) vs AMPLITUD, con ruido de fase ==")
# SIM+SUPUESTO: el firmware (ruview-lite edge_processing.c pasos 1-9) decide
# presencia con la varianza de las ultimas 20 muestras de FASE de la
# subportadora de mayor varianza y umbral media+3*sigma calibrado. El ESP32
# no calibra fase: cada paquete puede traer una rotacion comun (CFO). La
# amplitud es INMUNE a rotaciones comunes (|H*e^jphi|=|H|); la fase no.
# Regimenes de ruido de fase por paquete [SUPUESTO parametrizado, no medido]:
#   0.00 rad  : fase limpia (equivalente al mock del firmware)
#   0.02/0.10 : deriva CFO tipo random walk por paquete (paso sigma)
#   iid       : pesimista, rotacion uniforme por paquete (sin calibrar)
def add_phase_noise(H, sigma_step, seed):
    r = np.random.default_rng(seed)
    n = len(H)
    if sigma_step == "iid":
        ph = r.uniform(0, 2 * np.pi, n)
    else:
        ph = np.cumsum(r.normal(0, sigma_step, n))
    return H * np.exp(1j * ph)[:, None]

def fw_presence(ts, H, pkt_hz, calib_frac=0.4, win=20, k_sig=3.0):
    # Aproximacion Python de la cadena, no ejecuta el firmware ni valida sensores.
    A = np.abs(H)
    n = len(A)
    ncal = min(1200, int(n * calib_frac))
    k0 = int(np.argmax(A[:ncal].var(axis=0)))      # top varianza (Welford en fw)
    ph = np.unwrap(np.angle(H[:, k0]))
    e = np.array([ph[i-win:i].var() for i in range(win, n)])
    mu, sg = e[:max(1, ncal - win)].mean(), e[:max(1, ncal - win)].std()
    thr = mu + k_sig * sg
    return bool((e[ncal - win:] > thr).any()), thr

for hz in (50, 10):
    for sigma in (0.0, 0.02, 0.10, "iid"):
        for tag, mk, seed0 in (("persona 2.5 m", lambda s: [human_path(2.5, seed=s)], 100),
                               ("vacia       ", lambda s: [], 200)):
            fw_ok = amp_ok = 0
            for s in range(N):
                ch = CSIChannel(base_paths() + mk(s), snr_db=25, seed=seed0+s, pkt_hz=hz)
                ts, H = ch.record(30)
                Hn = add_phase_noise(H, sigma, seed=1000+s)
                det, _ = detect_presence(ts, Hn, pkt_hz=hz)     # amplitud
                amp_ok += bool(det.any())
                fw, _ = fw_presence(ts, Hn, hz)                 # fase (cadena fw)
                fw_ok += fw
            print(f"[SIM+SUPUESTO] {hz:2d} pkt/s fase_ruido={str(sigma):5s} {tag}: fw-fase {fw_ok}/{N} | amplitud {amp_ok}/{N}")

print("== J. Discriminante ventilador/persona por banda respiratoria ==")
# SOLO SIM, acotado a lo medible en el tunel: la seccion G mostro que un
# ventilador dispara "presencia" (puerta Doppler) igual que una persona.
# Candidato a discriminante SIN entrenar: el pico espectral en banda
# respiratoria 0.15-0.45 Hz (breathing_rate devuelve snr_espectro). Un
# ventilador a ~9 Hz no pone energia ahi; la respiracion si. Umbral 5
# elegido por separacion medida ABAJO (persona min vs no-persona max);
# NO validado con datos reales: requiere captura real antes de fiar el
# veredicto "confirmada" a el. En la fusion el CSI solo PRIORIZA (lote 43),
# asi que este discriminante como mucho baja la prioridad, nunca suprime.
from csi_channel import breathing_rate
THR_BR = 5.0
for hz in (50, 20, 10):
    for tag, mk, seed0 in (("persona 2.5 m 7mm", lambda s: [human_path(2.5, seed=s)], 100),
                           ("persona 2.5 m 4mm", lambda s: [human_path(2.5, seed=s, depth_mm=4.0)], 100),
                           ("ventilador 1.5 m ", lambda s: [fan_path(1.5, seed=s)], 500),
                           ("habitacion vacia", lambda s: [], 200)):
        pres = disc = 0
        snrs = []
        for s in range(N):
            ch = CSIChannel(base_paths() + mk(s), snr_db=25, seed=seed0+s, pkt_hz=hz)
            ts, H = ch.record(30)
            det, _ = detect_presence(ts, H, pkt_hz=hz)
            pres += bool(det.any())
            f0, snr = breathing_rate(ts, H, pkt_hz=hz)
            snrs.append(snr)
            disc += bool(det.any()) and snr > THR_BR
        print(f"[SIM] {hz:2d} pkt/s {tag}: presencia {pres}/{N} | "
              f"persona-confirmada(pres+banda>{THR_BR:.0f}) {disc}/{N} | "
              f"snr_banda min={min(snrs):.1f} med={sorted(snrs)[N//2]:.1f} max={max(snrs):.1f}")
