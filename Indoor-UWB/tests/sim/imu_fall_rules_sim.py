#!/usr/bin/env python3
"""Comparacion de dos reglas IMU de caida en trayectorias [SIMULADO PARAMETRICO] (carril 4).
NO es una curva ROC: es UN punto de operacion por regla (umbrales fijos). Ninguna conclusion
sobre caidas reales: los "eventos" son modelos propios; los umbrales del candidato se eligieron
mirando este mismo modelo (circular). Latencia = tiempo desde inicio del evento hasta que la
decision esta disponible (incluye la ventana de inmovilidad futura).
TODO [SIMULADO PARAMETRICO]:
trayectorias de |a| generadas por modelo, NO grabadas; sin hardware ni CSV real de IMU.
Reutiliza detect_imu de sensor_fusion_value.py (free-fall<2.5 m/s2 >=120 ms + impacto>25).
Barre (a) la fraccion de caida libre alcanzada en caidas modeladas (supuesto de modelo, sin validar aqui) y (b) escenarios deportivos/hogar
que pueden dar falsos positivos (salto, aterrizaje, plof en sofa, choque, tag soltado).
Salida: sensibilidad y FP por escenario con detector base y con detector candidato
(umbrales fijos distintos + ventana de inmovilidad posterior).  Reproducible: semillas fijas."""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import sensor_fusion_value as sfv

G = sfv.G; FS = sfv.FS_IMU
N = 200

def base_a(T=8.0, rng=None):
    t = np.arange(0, T, 1 / FS)
    a = np.full(t.shape, G) + rng.normal(0, sfv.SIG_ACC, t.shape)
    return t, a

def add_event(t, a, t0, ff_frac, dur, peak, post_still, rng=None):
    """caida parcial: |a| baja a G*(1-ff_frac) durante dur, pico impacto, luego quieto o no."""
    f = (t >= t0) & (t < t0 + dur)
    a[f] = G * (1 - ff_frac)
    im = (t >= t0 + dur) & (t < t0 + dur + 0.04)
    a[im] = peak
    # tras el impacto: quieto (|a|~G) o movimiento (agitacion)
    if not post_still:
        m = t >= t0 + dur + 0.04
        a[m] += rng.normal(0, 4.0, m.sum())  # ruido post-impacto distinto por semilla

def scen(kind, rng):
    t, a = base_a(rng=rng)
    t0 = 3.0
    if kind.startswith('caida_ff'):                      # caida modelada con fraccion de caida libre
        ff = float(kind.split('_ff')[1])
        add_event(t, a, t0, ff * rng.uniform(0.9, 1.0), rng.uniform(0.35, 0.6),
                  G + rng.uniform(30, 80), True, rng)
    elif kind == 'salto':                                # saltar y caer de pie
        add_event(t, a, t0, 1.0, rng.uniform(0.3, 0.5), G + rng.uniform(20, 45), False, rng)
    elif kind == 'aterrizaje_futsal':                    # salto + choque en carrera
        add_event(t, a, t0, 0.95, rng.uniform(0.25, 0.45), G + rng.uniform(30, 55), False, rng)
    elif kind == 'plof_sofa':                            # sentarse de golpe, sin caida libre
        add_event(t, a, t0, 0.35, 0.2, G + rng.uniform(10, 24), True, rng)
    elif kind == 'tag_soltado':                          # tag cae al suelo (reposo despues, no persona)
        add_event(t, a, t0, 1.0, 0.45, G + rng.uniform(60, 150), True, rng)
    elif kind == 'correr':
        a += 8 * np.sin(2 * np.pi * 2.8 * t) + rng.normal(0, 2, t.shape)
    return t, a, t0

def det_base(t, a):
    return sfv.detect_imu(t, a)

def det_cand(t, a, ff_thr=5.0, imp_thr=22.0, min_ff=0.100, still_win=1.5, still_sd=2.0):
    """Candidato: caida libre parcial (<5 m/s2) >=100 ms, impacto >22, y luego 1.5 s casi quieto
    (sd(|a|)<2 m/s2): descarta saltos/aterrizajes/choques con continuacion de movimiento."""
    low = a < ff_thr
    n = int(min_ff * FS)
    for i in np.where(a > imp_thr)[0]:
        lo = max(0, i - int(1.0 * FS))
        seg = low[lo:i]
        if len(seg) >= n and np.convolve(seg.astype(int), np.ones(n, int), 'valid').max() >= n:
            post = a[i + 5:i + 5 + int(still_win * FS)]
            if len(post) >= int(still_win * FS) and post.std() < still_sd:
                return t[i + 5 + int(still_win * FS) - 1]  # decision disponible al cerrar la ventana
    return None

def truncation_tests():
    """Sin ventana posterior completa (impacto cerca del final) = NO alarma."""
    ok = True
    rng = np.random.default_rng(1)
    t, a = base_a(T=8.0, rng=rng)
    add_event(t, a, 3.0, 0.95, 0.5, G + 50, True, rng)
    decision = det_cand(t, a)
    assert decision is not None
    decision_index = int(np.searchsorted(t, decision))
    # Causal boundary: the decision requires its last observed sample.
    # No tolerance for a failure at the exact window boundary.
    for length, exp in ((decision_index - 1, False), (decision_index, False),
                        (decision_index + 1, True), (len(t), True)):
        found = det_cand(t[:length], a[:length])
        valid = (found is not None) == exp
        if found is not None:
            valid &= found <= t[length - 1]
        print('truncado muestras=%d alarma=%s esperado=%s' % (length, found is not None, exp))
        ok &= valid
    print('truncado OK' if ok else 'truncado FALLA')
    return ok

if __name__ == '__main__':
    kinds = ['caida_ff1.0', 'caida_ff0.8', 'caida_ff0.6', 'caida_ff0.4',
             'salto', 'aterrizaje_futsal', 'plof_sofa', 'tag_soltado', 'correr']
    print('[SIMULADO PARAMETRICO] N=%d por escenario; deteccion = %% de ensayos con alarma' % N)
    print('%-20s %10s %10s' % ('escenario', 'base', 'candidato'))
    tot = {}
    for k in kinds:
        rb = rc = 0; lats = []
        for s in range(N):
            rng = np.random.default_rng(7000 + s)
            t, a, _ = scen(k, rng)
            rb += det_base(t, a) is not None
            dc = det_cand(t, a); rc += dc is not None
            if dc is not None: lats.append(dc - 3.0)
        tot[k] = (rb / N, rc / N)
        print('%-20s %9.0f%% %9.0f%%   latencia cand. media %s' % (k, 100 * rb / N, 100 * rc / N, ('%.2f s' % np.mean(lats)) if lats else '-'))
    print('NOTA: tag_soltado da alarma en ambas reglas; este script no evalua otros sensores.')
    sys.exit(0 if truncation_tests() else 1)
