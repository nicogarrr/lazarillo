#!/usr/bin/env python3
"""[CALCULADO + SIMULADO PARAMETRICO] Tasa de fix por tag con TDMA fijo y su efecto en la deteccion de
caida por z-UWB (regla lote 25 de sensor_fusion_value.detect_uwb). Sin hardware, sin CSV real.
CALCULADO desde el sketch (firmware/tag/uwb_tag/uwb_tag.ino, lineas 66-72): ranura 33 ms por tag,
ciclo = NUM_TAGS*33 ms, un tag solo transmite en su ranura; el firmware actual fija TDMA_NUM_TAGS=2.
Supuesto NO verificado: como maximo un fix completo (6 anclas) por ranura/ciclo, es decir
tasa maxima por tag = 1000/(NUM_TAGS*33) Hz; no se mide aqui que 6 rangings quepan en 33 ms (no hay hardware).
SIMULADO: caida y sentarse de sensor_fusion_value.trayectoria; ruido UWB sigma 0.22 m (valor del propio sim),
KF sensor_fusion_value.kalman_z con su dt = 1/FS_UWB (se sobrescribe FS_UWB del modulo).
Un punto de operacion por tasa, no ROC. N semillas por celda. Latencia = inicio del evento -> deteccion.
Reproducir: python3 uwb_rate_vs_tags_sim.py   (codigo 0 si las comprobaciones internas pasan)"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sensor_fusion_value as sfv
SLOT_MS = 33
N = 40

def rate_hz(n_tags): return 1000.0 / (n_tags * SLOT_MS)

def trial(kind, fs, seed):
    previous_rate = sfv.FS_UWB
    sfv.FS_UWB = fs
    rng = np.random.default_rng(5000 + seed)
    t, z, t0 = sfv.trayectoria(kind, seed=seed)
    tu = np.arange(0, t[-1], 1 / fs)
    zu = np.interp(tu, t, z) + rng.normal(0, sfv.SIG_UWB, tu.shape)
    zs, vs = sfv.kalman_z(tu, zu)
    d = sfv.detect_uwb(tu, zs, vs)
    sfv.FS_UWB = previous_rate
    return None if d is None else d - t0

if __name__ == '__main__':
    print('[CALCULADO+SIMULADO] N=%d semillas/celda; tasa = 1000/(n_tags*33 ms) (supuesto: 1 fix por ciclo)' % N)
    print('%-7s %-9s | %-22s | %-22s' % ('n_tags', 'tasa Hz', 'caida: det / lat media', 'sentarse: FP'))
    rows = {}
    for n in (1, 2, 4, 6, 8, 12):
        fs = rate_hz(n)
        c = [trial('caida', fs, s) for s in range(N)]
        f = [trial('sentarse', fs, s) for s in range(N)]
        cd = [x for x in c if x is not None]
        rows[n] = len(cd)
        print('%-7d %-9.1f | %3d/%-3d  %-12s | %3d/%-3d' % (n, fs, len(cd), N, ('%.2f s' % np.mean(cd)) if cd else '-', sum(x is not None for x in f), N))
    # comprobacion interna: con tasa alta la caida simulada debe detectarse en casi todas las semillas
    ok = rows[2] >= 0.9 * N
    print('comprobacion: n_tags=2 detecta >=90 %% de caidas simuladas: %s' % ('OK' if ok else 'FALLA'))
    sys.exit(0 if ok else 1)
