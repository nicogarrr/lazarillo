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

# Umbrales fail-closed (carril 8): este script era solo informativo (rc=0
# siempre); ahora rc=1 si alguna propiedad se rompe. Semillas fijas ->
# deterministico. Los hallazgos declarados (alcance que muere a 4 m, ladrillo,
# falso positivo ventilador, cadena de fase rota) se fijan como checks
# "declarado": si el sim mejora y los rompe, hay que actualizarlos AQUI
# explicitamente, no relajarlos. Rebasado sobre #125 (seccion J incluida).
fails = []
def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond: fails.append(name)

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
okA = run("persona caida respirando 2.5 m LOS, 50 Hz", lambda s: [human_path(2.5, seed=s)])
check("A persona 2.5m 50Hz: >=90% deteccion", okA >= 0.9 * N, f"{okA}/{N}")
ok_empty = 0
for s in range(N):
    ch = CSIChannel(base_paths(), snr_db=25, seed=200+s)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H, pkt_hz=ch.pkt_hz)
    ok_empty += bool(det.any())
print(f"[SIM] habitacion vacia (tag soltado), 50 Hz: falsa presencia {ok_empty}/{N}")
check("A vacia 50Hz: <=10% falsas", ok_empty <= 0.1 * N, f"{ok_empty}/{N}")

print("== B. Tasa de paquetes (enlace domestico ahorro energia: 10-20 pkt/s) ==")
for hz in (50, 20, 10):
    ok_hz = run(f"persona 2.5 m LOS, {hz} pkt/s", lambda s: [human_path(2.5, seed=s)], pkt_hz=hz)
    check(f"B persona 2.5m {hz} pkt/s: >=90%", ok_hz >= 0.9 * N, f"{ok_hz}/{N}")
ok = 0
for s in range(N):
    ch = CSIChannel(base_paths(), snr_db=25, seed=200+s, pkt_hz=10)
    ts, H = ch.record(30)
    det, lvl = detect_presence(ts, H, pkt_hz=ch.pkt_hz)
    ok += bool(det.any())
print(f"[SIM] habitacion vacia, 10 pkt/s: falsa presencia {ok}/{N}")
check("B vacia 10 pkt/s: <=10% falsas", ok <= 0.1 * N, f"{ok}/{N}")

print("== C. Distancia LOS (donde muere la confirmacion por alcance) ==")
for d in (1.5, 2.5, 4.0, 6.0):
    ok_d = run(f"persona {d} m LOS", lambda s, d=d: [human_path(d, seed=s)])
    if d <= 2.5:
        check(f"C persona {d} m LOS: >=90%", ok_d >= 0.9 * N, f"{ok_d}/{N}")
    else:
        # HALLAZGO [medido en sim]: la confirmacion por respiracion muere a
        # partir de 4 m LOS con estos parametros; queda declarado.
        check(f"C persona {d} m LOS: NO detectable (declarado)", ok_d <= 0.2 * N, f"{ok_d}/{N}")

print("== D. Pared entre el nodo CSI y la persona (2.5 m) ==")
for w in ("pladur", "ladrillo"):
    ok_w = run(f"persona 2.5 m tras {w}", lambda s, w=w: [human_path(2.5, wall=w, seed=s)])
    if w == "pladur":
        check("D persona tras pladur: >=90%", ok_w >= 0.9 * N, f"{ok_w}/{N}")
    else:
        # HALLAZGO [medido en sim]: ladrillo (-10 dB) + solo respiracion no
        # detectable, coherente con test_csi_scenarios.py. Declarado.
        check("D persona tras ladrillo: NO detectable (declarado)", ok_w <= 0.2 * N, f"{ok_w}/{N}")

print("== E. SNR (2.5 m LOS) ==")
for snr in (15, 35):
    ok_s = run(f"persona 2.5 m LOS, SNR {snr} dB", lambda s: [human_path(2.5, seed=s)], snr_db=snr)
    check(f"E persona SNR {snr} dB: >=90%", ok_s >= 0.9 * N, f"{ok_s}/{N}")

print("== F. Respiracion superficial (4 mm; anciano dormido boca arriba) ==")
okF = run("persona 2.5 m LOS, respiracion 4 mm", lambda s: [human_path(2.5, seed=s, depth_mm=4.0)])
check("F respiracion 4 mm: >=90%", okF >= 0.9 * N, f"{okF}/{N}")

print("== G. Negativo duro: ventilador (movimiento periodico NO humano) ==")
okG = run("ventilador 1.5 m, habitacion sin persona", lambda s: [fan_path(1.5, seed=s)])
# HALLAZGO [medido en sim]: la puerta Doppler de presencia NO distingue un
# ventilador de una persona (falso positivo conocido, declarado). El
# discriminante por banda respiratoria de la seccion J (#125) es el
# candidato a separarlos, SIN validar aun con datos reales.
check("G ventilador: falso positivo conocido (declarado)", okG >= 0.9 * N, f"{okG}/{N}")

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
            if seed0 == 100 and W == 5:
                check(f"H persona {hz} pkt/s W=5s: >=90%", ok >= 0.9 * N, f"{ok}/{N}")
            if seed0 == 200 and W == 30:
                check(f"H vacia {hz} pkt/s W=30s: <=10% falsas", ok <= 0.1 * N, f"{ok}/{N}")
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
            if seed0 == 100:
                # la amplitud es inmune a rotaciones comunes de fase: invariante
                check(f"I amplitud persona {hz} pkt/s ruido={sigma}: >=90%", amp_ok >= 0.9 * N, f"{amp_ok}/{N}")
            else:
                check(f"I amplitud vacia {hz} pkt/s ruido={sigma}: <=10% falsas", amp_ok <= 0.1 * N, f"{amp_ok}/{N}")
                # HALLAZGO [SIM+SUPUESTO declarado]: la cadena de FASE del
                # firmware dispara falsas alarmas en habitacion vacia incluso
                # con fase limpia, y peor con ruido CFO: no es usable sin
                # calibracion. Si se arregla, actualizar este check.
                check(f"I fw-fase vacia {hz} pkt/s ruido={sigma}: falsas >=50% (declarado)",
                      fw_ok >= 0.5 * N, f"{fw_ok}/{N}")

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
        if tag.startswith("persona"):
            # medido #125: confirmada 20/20 a 50/20/10 pkt/s (7 y 4 mm)
            check(f"J {tag} {hz} pkt/s: confirmada >=90%", disc >= 0.9 * N, f"{disc}/{N}")
        elif tag.startswith("ventilador"):
            # medido #125: el discriminante rechaza al ventilador (0-4/20
            # confirmadas). Candidato NO validado con datos reales (leer la
            # cabecera de la seccion J): como mucho baja prioridad, nunca suprime.
            check(f"J ventilador {hz} pkt/s: confirmada <=25% (declarado, sin validar en real)",
                  disc <= 0.25 * N, f"{disc}/{N}")
        else:
            check(f"J vacia {hz} pkt/s: confirmada <=10%", disc <= 0.1 * N, f"{disc}/{N}")

print("== K. Negativos duros de la confirmacion amplitud/banda (lote 54) ==")
# SOLO SIM. Espejo del test de firmware test_amp_hard_negatives.c (misma
# fisica debil, mismo ruido relativo). Negativos mas duros que el ventilador
# de G/J: mascota (ritmo justo encima de la banda 0.15-0.45 Hz), rafagas de
# paseo, persona estatica FUERA del trayecto y cambios de geometria. Como en
# J: "confirmada" = presencia(amplitud) AND snr_banda > 5. En la fusion el
# CSI solo PRIORIZA: estos checks acotan falsas confirmaciones, nada se
# suprime. Sin validar con datos reales (misma salvedad que la seccion J).
def pet_path(rate_hz, depth_mm, dist=1.5, seed=0):
    # Mascota: reflector pequeno con respiracion mas rapida y superficial
    # que la humana (gato ~0.5 Hz / perrito ~0.7 Hz vs banda humana 0.15-0.45).
    r = np.random.default_rng(seed)
    g = 0.10 * (2.0 / dist) ** 2 if dist > 2 else 0.10
    return Path(g, dist / 3e8, disp_fn=breathing_disp(rate_hz, depth_mm, rng=r))

def offpath_person_path(seed=0):
    # Persona estatica respirando 7 mm a 0.25 Hz pero FUERA del trayecto
    # del enlace: acoplo debil (x0.16 de ganancia, equivalente ~5 m LOS).
    r = np.random.default_rng(seed)
    return Path(0.10 * 0.16, 5.0 / 3e8, disp_fn=breathing_disp(0.25, 7.0, rng=r))

def walk_bursts_disp(seed=0, speed=0.3, on_s=3.0, cycle_s=10.0, jitter=False):
    # Rafagas: ~3 s caminando cada ~10 s, quieto donde paro el resto.
    # jitter=True: duraciones de ciclo aleatorias 7-14 s (mascota real no
    # patrulla con periodo exacto); jitter=False: periodo exacto (caso
    # patologico: los ARMONICOS del ciclo de 0.1 Hz caen en 0.2/0.3/0.4 Hz,
    # dentro de la banda respiratoria).
    r = np.random.default_rng(seed)
    ph = r.uniform(0, 2 * np.pi)
    if not jitter:
        def f(t):
            c = t % cycle_s
            if c < on_s:
                return speed * c + 0.030 * np.sin(2 * np.pi * 1.8 * c + ph)
            return speed * on_s
        return f
    starts = []
    t0 = 0.0
    while t0 < 60.0:
        starts.append(t0)
        t0 += r.uniform(7.0, 14.0)
    def g(t):
        base = 0.0
        for st in starts:
            if t < st:
                break
            if t < st + on_s:
                c = t - st
                return base + speed * c + 0.030 * np.sin(2 * np.pi * 1.8 * c + ph)
            base += speed * on_s
        return base
    return g

def burst_path(seed=0, dist=1.5, jitter=False):
    return Path(0.10, dist / 3e8, disp_fn=walk_bursts_disp(seed, jitter=jitter))

def run_k(tag, paths_fn, pkt_hz=50, snr_db=25, n=N, seed0=100):
    pres = disc = 0
    snrs = []
    for s in range(n):
        ch = CSIChannel(base_paths() + paths_fn(s), snr_db=snr_db, seed=seed0 + s, pkt_hz=pkt_hz)
        ts, H = ch.record(30)
        det, _ = detect_presence(ts, H, pkt_hz=pkt_hz)
        pres += bool(det.any())
        f0, snr = breathing_rate(ts, H, pkt_hz=pkt_hz)
        snrs.append(snr)
        disc += bool(det.any()) and snr > THR_BR
    print(f"[SIM] K {tag}: presencia {pres}/{n} | confirmada {disc}/{n} | "
          f"snr_banda min={min(snrs):.1f} med={sorted(snrs)[n//2]:.1f} max={max(snrs):.1f}")
    return pres, disc, snrs

# K1: regresion, la persona en trayecto sigue confirmada (presencia publicada intacta)
p, d, _ = run_k("persona 2.5 m 7mm (regresion)", lambda s: [human_path(2.5, seed=s)])
check("K1 persona confirmada >=90%", d >= 0.9 * N, f"{d}/{N}")
# K2: gato 0.5 Hz 2.5 mm (un vecino Goertzel por encima del borde 0.45 Hz)
p, d, sn = run_k("gato 0.5 Hz 2.5 mm", lambda s: [pet_path(0.50, 2.5, seed=s)], seed0=600)
check("K2 gato: confirmada <=25% (declarado, sin validar en real)", d <= 0.25 * N, f"{d}/{N}")
# K3: perrito 0.7 Hz 2 mm
p, d, sn = run_k("perrito 0.7 Hz 2 mm", lambda s: [pet_path(0.70, 2.0, seed=s)], seed0=700)
check("K3 perrito: confirmada <=25%", d <= 0.25 * N, f"{d}/{N}")
# K4: rafagas de paseo IRREGULARES (mascota): movimiento real sin
# periodicidad respiratoria; la confirmacion no debe dispararse.
p, d, sn = run_k("rafagas paseo irregulares 0.3 m/s", lambda s: [burst_path(seed=s, jitter=True)], seed0=800)
check("K4 rafagas irregulares: confirmada <=25%", d <= 0.25 * N, f"{d}/{N}")
# K4b: rafagas con periodo EXACTO de 10 s (caso patologico). HALLAZGO
# [medido en sim, declarado]: los armonicos del ciclo de 0.1 Hz caen dentro
# de la banda (0.2/0.3/0.4 Hz) y la confirmacion SI puede disparar (~8/20).
# Limite del discriminante espectral, misma categoria de salvedad que el
# ventilador de la seccion G/J: requiere datos reales antes de fiar nada.
p, d, sn = run_k("rafagas periodo exacto 10 s (patologico)", lambda s: [burst_path(seed=s, jitter=False)], seed0=850)
check("K4b rafagas exactas: falsa confirmacion posible (declarado)", d >= 0.25 * N, f"{d}/{N}")
# K5: persona estatica fuera del trayecto: no debe confirmar a quien el
# enlace no ve (coherente con la seccion C: muere a partir de 4 m LOS).
p, d, sn = run_k("persona fuera del trayecto (x0.16)", lambda s: [offpath_person_path(seed=s)], seed0=900)
check("K5 fuera del trayecto: confirmada <=10%", d <= 0.1 * N, f"{d}/{N}")

# K6/K7: cambio de geometria a mitad del registro (mueble/puerta: cambia un
# camino estatico de ganancia y retardo en t=15 s). Se concatenan dos
# segmentos de 15 s con la MISMA semilla base por realizacion.
def record_geo(paths_before, paths_after, seconds=30, pkt_hz=50, seed=0, snr_db=25):
    half = seconds // 2
    ch1 = CSIChannel(paths_before, snr_db=snr_db, seed=seed, pkt_hz=pkt_hz)
    ts1, H1 = ch1.record(half)
    ch2 = CSIChannel(paths_after, snr_db=snr_db, seed=seed + 5000, pkt_hz=pkt_hz)
    ts2, H2 = ch2.record(half)
    return np.concatenate([ts1, ts2 + half]), np.vstack([H1, H2])

def geo_paths(step=False):
    p = base_paths()
    if step:
        p[1] = Path(0.52, 7e-9)   # el camino de 0.4/5ns pasa a 0.52/7ns
    return p

pres = disc = 0
for s in range(N):
    ts, H = record_geo(geo_paths(False), geo_paths(True), seed=200 + s)
    det, _ = detect_presence(ts, H, pkt_hz=50)
    pres += bool(det.any())
    f0, snr = breathing_rate(ts, H, pkt_hz=50)
    disc += bool(det.any()) and snr > THR_BR
print(f"[SIM] K6 salto de geometria, habitacion vacia: presencia {pres}/{N} | confirmada {disc}/{N}")
check("K6 salto geometria vacia: confirmada <=10%", disc <= 0.1 * N, f"{disc}/{N}")

pres = disc = 0
for s in range(N):
    hp = [human_path(2.5, seed=s)]
    ts, H = record_geo(geo_paths(False) + hp, geo_paths(True) + hp, seed=100 + s)
    det, _ = detect_presence(ts, H, pkt_hz=50)
    pres += bool(det.any())
    f0, snr = breathing_rate(ts, H, pkt_hz=50)
    disc += bool(det.any()) and snr > THR_BR
print(f"[SIM] K7 salto de geometria CON persona (30 s, salto en t=15): presencia {pres}/{N} | confirmada {disc}/{N}")
# HALLAZGO [medido en sim, declarado]: la FFT sobre los 30 s completos ve el
# salto como energia de banda ancha; la confirmacion puede caer transitoria-
# mente. En firmware (ventana deslizante de 25.6 s) el enmascaramiento dura
# un flush del anillo y luego RECUPERA (test N6). Aqui se fija lo medido.
check("K7 salto geometria + persona: presencia >=90%", pres >= 0.9 * N, f"{pres}/{N}")
check("K7 salto geometria + persona: confirmacion degradada (declarado)", disc <= 0.5 * N, f"{disc}/{N}")

print(f"\n{len(fails)} fallos")
raise SystemExit(1 if fails else 0)
