#!/usr/bin/env python3
"""csi_channel.py - modelo de canal WiFi CSI para sensing (portable a RuView).

SIMULADO != REAL. Modelo: canal multicamino OFDM estilo 802.11n (52
subportadoras, 20 MHz, 2.4 GHz). Cada camino: ganancia compleja + retardo +
desplazamiento dinamico opcional (cuerpo humano). El desplazamiento d(t) de un
camino mete fase 4*pi*d/lambda (ida y vuelta). Ruido termico por SNR.

Supuestos que MANDAN en los resultados (declarados, no ocultos):
  - Atenuacion de pared: tabla propia [teoria ITU-R P.2040]: pladur 3 dB,
    ladrillo 10 dB, hormigon 20 dB. La real varia x2 facilmente.
  - El cuerpo humano = UN camino reflector puntual con desplazamiento de
    torso. No hay modelo de extremidades ni absorcion.
  - Respiracion: senoidal 4-12 mm pico, 0.15-0.45 Hz. Pulso: 1-2 mm, ~1 Hz
    (casi siempre bajo el ruido: lo dicen las metricas).
  - CSI sin fase calibrada (como ESP32: fase util solo diferencial); las
    metricas usan AMPLITUD, como la mayoria de sistemas ESP32-CSI.
  - Tasa de paquetes: 50 Hz configurable.
"""
import numpy as np

C_LIGHT = 3e8
N_SC = 52          # subportadoras utiles 802.11n 20 MHz
F_C = 2.437e9      # canal 6
LAMBDA = C_LIGHT / F_C
SC_SPACING = 312.5e3

WALL_DB = {"pladur": 3.0, "ladrillo": 10.0, "hormigon": 20.0, "none": 0.0}

class Path:
    """Un camino: ganancia (lineal), retardo (s), y desplazamiento dinamico."""
    def __init__(self, gain, delay_s, disp_fn=None, wall="none"):
        self.gain = gain * 10 ** (-WALL_DB[wall] / 20.0)
        self.delay = delay_s
        self.disp_fn = disp_fn or (lambda t: 0.0)

class CSIChannel:
    """H_k(t) = sum_p g_p exp(-j 2pi f_k tau_p) exp(-j 4pi d_p(t)/lambda) + ruido."""
    def __init__(self, paths, snr_db=25.0, seed=0, pkt_hz=50):
        self.paths = paths
        self.snr_db = snr_db
        self.pkt_hz = pkt_hz
        self.rng = np.random.default_rng(seed)
        self.f_k = F_C + (np.arange(N_SC) - N_SC // 2) * SC_SPACING

    def sample(self, t):
        H = np.zeros(N_SC, dtype=complex)
        for p in self.paths:
            d = p.disp_fn(t)
            ph = -2 * np.pi * self.f_k * p.delay - 4 * np.pi * d / LAMBDA
            H += p.gain * np.exp(1j * ph)
        sig = np.sqrt(np.mean(np.abs(H) ** 2))
        noise = sig * 10 ** (-self.snr_db / 20.0) / np.sqrt(2)
        H += noise * (self.rng.standard_normal(N_SC) + 1j * self.rng.standard_normal(N_SC))
        return H  # complejo por subportadora

    def record(self, seconds):
        n = int(seconds * self.pkt_hz)
        ts = np.arange(n) / self.pkt_hz
        H = np.stack([self.sample(t) for t in ts])  # (n, N_SC)
        return ts, H

# ---------- desplazamientos humanos ----------
def breathing_disp(rate_hz=0.25, depth_mm=8.0, phase=0.0, rng=None):
    ph = phase + (rng.uniform(0, 2 * np.pi) if rng is not None else 0.0)
    return lambda t: (depth_mm / 1000.0) * np.sin(2 * np.pi * rate_hz * t + ph)

def fall_disp(t_fall, t_drop=0.6, drop_m=1.4):
    """Torso: quieto -> caida libre aprox (rampa suavizada) -> quieto en suelo."""
    def f(t):
        if t < t_fall: return 0.0
        x = (t - t_fall) / t_drop
        if x >= 1.0: return drop_m
        return drop_m * (3 * x * x - 2 * x * x * x)  # smoothstep
    return f

def walking_disp(speed_ms=1.0, rate_hz=1.8, bob_mm=30.0, rng=None):
    ph = rng.uniform(0, 2 * np.pi) if rng is not None else 0.0
    return lambda t: speed_ms * t + (bob_mm / 1000.0) * np.sin(2 * np.pi * rate_hz * t + ph)

def fidget_disp(rng, amp_mm=15.0, rate_hz=0.4):
    """Movimiento normal de actividad (sentado trabajando, gestos)."""
    ph1 = rng.uniform(0, 2 * np.pi); ph2 = rng.uniform(0, 2 * np.pi)
    r2 = rate_hz * 2.7
    return lambda t: (amp_mm / 1000.0) * (np.sin(2 * np.pi * rate_hz * t + ph1)
                                          + 0.5 * np.sin(2 * np.pi * r2 * t + ph2))

# ---------- detectores de referencia (amplitud, estilo ESP32-CSI) ----------

def _resolve_pkt_hz(ts, pkt_hz):
    """Tasa de paquetes efectiva. Si no se pasa explicita, la INFIERE de ts
    (mediana de diffs). Antes el default era 50 Hz aunque el canal se hubiera
    grabado a otra tasa (CSIChannel(pkt_hz=...)): acoplamiento oculto que
    rompia ventanas y suavizados en segundos sin avisar. Fallback 50 Hz."""
    if pkt_hz is not None:
        hz = float(pkt_hz)
        if not np.isfinite(hz) or hz <= 0:
            raise ValueError("pkt_hz must be positive and finite")
        return hz
    if ts is not None and len(ts) > 1:
        dt = float(np.median(np.diff(ts)))
        if dt > 0:
            # redondeo a 1e-6 Hz: ts = arange(n)/50 da dt=0.020000000000000004
            # y 49.99999999999999 truncaba int(0.5*pkt_hz) a 24 en vez de 25,
            # cambiando todas las ventanas en una muestra
            return round(1.0 / dt, 6)
    return 50.0


def amp_matrix(H):
    """Amplitud por subportadora normalizada por su propia media temporal.
    OJO: no promediar subportadoras ANTES: cada una tiene fase estatica
    distinta y el promedio cancela la modulacion del camino humano (error
    habitual; los sistemas ESP32-CSI usan varianza por subportadora o PCA)."""
    A = np.abs(H)
    return A / (A.mean(axis=0, keepdims=True) + 1e-12)

def motion_series(H, pkt_hz=50, win_s=2.0, smooth_s=0.5):
    """Senal de movimiento: SUAVIZADO temporal por subportadora (media movil
    smooth_s: baja el ruido ~sqrt(n)) y luego varianza en ventana win_s,
    promediada entre subportadoras. Sin el suavizado, el ruido termico
    (SNR 25 dB -> std ~4%) entierra la modulacion de la respiracion:
    medido en el propio simulador (ruido var 1.6e-3 vs senal 2e-4)."""
    A = amp_matrix(H)
    sm = max(1, int(smooth_s * pkt_hz))
    if sm > 1:
        k = np.ones(sm) / sm
        A = np.apply_along_axis(lambda x: np.convolve(x, k, mode="valid"), 0, A)
        # mode=valid: sin bordes contaminados por ventanas parciales
    w = max(2, int(win_s * pkt_hz))
    n = max(1, len(A) - w + 1)
    v = np.empty(n)
    for i in range(n):
        v[i] = A[i:i+w].var(axis=0).mean()
    return v

def motion_series_coherent(H, pkt_hz=50, win_s=0.4):
    """Serie de movimiento COHERENTE: promedia amplitud entre subportadoras
    ANTES de la varianza. La modulacion humana es coherente entre
    subportadoras (mismo d(t)); el ruido termico es independiente -> baja
    x7. Sin suavizado temporal: conserva modulacion rapida (caidas)."""
    A = amp_matrix(H)
    m = A.mean(axis=1)
    w = max(1, int(win_s * pkt_hz))
    k = np.ones(w) / w
    mu = np.convolve(m, k, mode="valid")
    mu2 = np.convolve(m * m, k, mode="valid")
    return np.maximum(mu2 - mu * mu, 0.0)

def detect_motion_doppler(H, pkt_hz=50, band=(2.0, 20.0), thr_ratio=15.0):
    """Movimiento brusco/periodico rapido (caminar, gestos): la modulacion de
    amplitud oscila a ~10+ Hz y el suavizado anti-ruido la mataria; en cambio
    un pico espectral en banda 2-20 Hz sobre las subportadoras la saca del
    ruido (integracion larga). Devuelve (detectado, ratio pico/mediana)."""
    A = amp_matrix(H)
    m = A.mean(axis=1)  # coherente: ruido /sqrt(52), senal humana intacta
    m = m - m.mean()
    n = len(m)
    freqs = np.fft.rfftfreq(n, d=1.0 / pkt_hz)
    S = np.abs(np.fft.rfft(m * np.hanning(n))) ** 2
    b = (freqs >= band[0]) & (freqs <= band[1])
    if not b.any(): return False, 0.0
    # pico/mediana en banda sobre la serie coherente: con ruido blanco el
    # maximo de ~100 bins ~ 5x mediana; movimiento FM (caminar) da >>100x
    ratio = S[b].max() / (np.median(S[b]) + 1e-18)
    return ratio > thr_ratio, float(ratio)

def noise_floor(H, pkt_hz=50, smooth_s=0.5):
    """Suelo de ruido de la serie de movimiento, estimado del propio registro.
    Tras el suavizado de media movil (sm muestras), el ruido blanco queda
    correlacionado: var(diff(y)) = 2*sigma_y^2/sm -> sigma_y^2 = var(diff)*sm/2.
    La respiracion (0.15-0.45 Hz) es lenta y apenas pasa al diff. Necesario
    porque el suelo crece como 1/pkt_hz (menos promediado): medido en sim
    6e-5 a 50 Hz, 1.5e-4 a 20 Hz, 3e-4 a 10 Hz; un umbral absoluto calibrado
    a 50 Hz da 20/20 falsas presencias en habitacion vacia a 10 pkt/s."""
    pkt_hz = float(pkt_hz)
    A = amp_matrix(H)
    sm = max(1, int(smooth_s * pkt_hz))
    if sm > 1:
        k = np.ones(sm) / sm
        A = np.apply_along_axis(lambda x: np.convolve(x, k, mode="valid"), 0, A)
    d = np.diff(A, axis=0)
    if d.shape[0] < 4:
        return 0.0
    return float(d.var(axis=0).mean() * sm / 2.0)

def detect_presence(ts, H, win_s=2.0, pkt_hz=None, thr=1.4e-4, doppler=True, adaptive=True):
    """Presencia: nivel medio de la serie de movimiento (respirar ya mueve).
    Umbral ADAPTATIVO por defecto (lote 47): deteccion si el nivel supera
    noise_floor(H) + thr, con thr el margen de senal. Equivalencia con la
    calibracion anterior: a 50 Hz el suelo es ~6e-5, asi que thr=1.4e-4
    reproduce el viejo absoluto 2e-4. El absoluto fijo daba 20/20 falsas
    presencias en vacio a 10 pkt/s [SIM lote 47]. Niveles de referencia SIM
    (senal sobre suelo): respiracion 7 mm 2.5 m LOS ~5.6e-4, 4 mm ~2e-4,
    4 m LOS ~2e-5 (bajo el margen: 0/20, limite de alcance declarado).
    adaptive=False recupera el umbral absoluto antiguo (thr interpretado
    como nivel, no como margen)."""
    pkt_hz = _resolve_pkt_hz(ts, pkt_hz)
    v = motion_series(H, pkt_hz, win_s=4.0, smooth_s=0.5)
    lvl = np.array([v[i:i+int(win_s*pkt_hz)].mean() for i in range(0, len(v), int(win_s*pkt_hz/2))])
    if adaptive:
        det = lvl > noise_floor(H, pkt_hz) + thr
    else:
        det = lvl > thr
    if doppler and not det.any():
        d2, _ = detect_motion_doppler(H, pkt_hz)
        det = det | d2
    return det, lvl

def detect_fall(ts, H, pkt_hz=None, spike=8.0, quiet=0.75, post_s=3.0):
    """Caida: pico de movimiento (>= spike x baseline) seguido de quietud
    (<= quiet x baseline) sostenida post_s despues."""
    pkt_hz = _resolve_pkt_hz(ts, pkt_hz)
    v = motion_series_coherent(H, pkt_hz, win_s=0.4)
    vt = ts[:len(v)]
    base = np.median(v[:int(3 * pkt_hz)]) + 1e-12
    # puerta Doppler: la caida mete energia en banda rapida (4-24 Hz con
    # aliasing a 50 Hz de muestreo); el fidget es lento (<2 Hz) y NO pasa.
    A = amp_matrix(H)
    mcoh = A.mean(axis=1)
    def fast_ratio(x):
        n = len(x)
        if n < 20: return 0.0
        f = np.fft.rfftfreq(n, d=1.0 / pkt_hz)
        S = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(n))) ** 2
        fast = S[(f >= 4) & (f <= 24)].sum()
        slow = S[(f >= 0.3) & (f < 2)].sum()
        return fast / (slow + 1e-18)
    gate_ref = fast_ratio(mcoh[:int(3 * pkt_hz)])
    for i in range(len(v)):
        if v[i] > spike * base:
            w0 = max(0, i - int(0.5 * pkt_hz)); w1 = min(len(mcoh), i + int(0.5 * pkt_hz))
            if fast_ratio(mcoh[w0:w1]) < 1.5 * max(gate_ref, 0.5):
                continue  # pico sin energia Doppler rapida: no es caida
            j = i + int(post_s * pkt_hz)
            if j < len(v) and np.median(v[j:j + int(1.5 * pkt_hz)]) < quiet * base:
                # la caida CAMBIA la postura/posicion: el nivel medio de la
                # serie coherente salta (>=2%); el fidget vuelve a su nivel
                # (max 1.6% medido en 24 h simuladas) -> separa FA
                pre = mcoh[max(0, i - int(3 * pkt_hz)):i]
                post = mcoh[j:j + int(3 * pkt_hz)]
                if len(pre) > 50 and len(post) > 50:
                    shift = abs(post.mean() - pre.mean()) / (mcoh.mean() + 1e-18)
                    if shift >= 0.02:
                        return vt[i] + post_s, v
    return None, v

def breathing_rate(ts, H, band=(0.15, 0.45), pkt_hz=None):
    """Respiracion: subportadora con mas potencia en banda -> FFT -> pico."""
    pkt_hz = _resolve_pkt_hz(ts, pkt_hz)
    A = amp_matrix(H)
    A = A - A.mean(axis=0, keepdims=True)
    n = len(A)
    freqs = np.fft.rfftfreq(n, d=1.0 / pkt_hz)
    m = (freqs >= band[0]) & (freqs <= band[1])
    S = np.abs(np.fft.rfft(A * np.hanning(n)[:, None], axis=0)) ** 2
    band_pow = S[m].sum(axis=0)
    k = int(np.argmax(band_pow))
    Sk = S[:, k]
    if Sk[m].max() < 1e-12: return None, 0.0
    f0 = freqs[m][np.argmax(Sk[m])]
    snr_spec = Sk[m].max() / (np.median(Sk[m]) + 1e-18)
    return f0, snr_spec

def count_people(ts, H, band=(0.15, 0.45), pkt_hz=None, sep_hz=0.05, ratio=0.3, top_k=6):
    """1 vs >1: cuenta picos respiratorios distintos fusionando las top_k
    subportadoras por potencia de banda (dos personas raramente comparten
    frecuencia ni fase en todas las subportadoras)."""
    pkt_hz = _resolve_pkt_hz(ts, pkt_hz)
    A = amp_matrix(H)
    A = A - A.mean(axis=0, keepdims=True)
    n = len(A)
    freqs = np.fft.rfftfreq(n, d=1.0 / pkt_hz)
    m = (freqs >= band[0]) & (freqs <= band[1])
    S = np.abs(np.fft.rfft(A * np.hanning(n)[:, None], axis=0)) ** 2
    fb = freqs[m]
    band_pow = S[m].sum(axis=0)
    ks = np.argsort(band_pow)[-top_k:]
    peaks = []
    for k in ks:
        Sk = S[m, k]
        for i in range(1, len(Sk) - 1):
            if Sk[i] > Sk[i-1] and Sk[i] >= Sk[i+1] and Sk[i] > ratio * S[m].max():
                if all(abs(fb[i] - fb[p]) > sep_hz for p in peaks):
                    peaks.append(i)
    return max(1, min(len(peaks), 3))
