#!/usr/bin/env python3
"""CORREGIDO (feedback piloto): por defecto separa PRE_EVENT (primera alerta antes de t=20 s, alarma ya latched; NO es TP ni se
sustituye por una deteccion posterior), POST_EVENT y NO_ALERT, denominador 30. Latencias solo de POST (sin alerta previa).
La primera alerta es el minimo en el tiempo entre regla rapida y lenta. --raw reproduce el diagnostico bruto original
(rapida primero, cualquier alerta, latencias negativas incluidas), conservado en results/fall_burst_anchor_30seed_raw.txt.
[SIMULADO EN EMULADOR, firmware real del tag] Detector de caida VIGENTE (detect_uwb + detect_uwb_slow de
fall_detect.py, cargadas por AST como summarize_fall_stress.py; sin copiar umbrales ni regla nueva) bajo
(a) rafaga sorda de fixes durante el descenso y (b) una ancla perdida, con 30 semillas.
Perfil de ruido: laboratorio (link_noise_csv_20251125_120726) y, solo para ancla perdida, S8 hipotetico
(link_noise_casa_real_s8). Cadencia: traza cadence_csv_20251125_120726 (la de #133).
(a) rafaga: los fixes con t en [t_ini, t_ini+b] se ELIMINAN a posteriori del stream del emulador (igual que el
    lote 42b); no es un modelo fisico de oclusion. fall: descenso 20.0-20.6 s; slowfall: 20.0-23.5 s.
(b) ancla perdida: emu_fall 5 <idx> (ancla idx apagada; el tag sigue intentando rangearla), idx=0..5.
Salida por celda: detecciones n/30, MISS (sin deteccion por ninguna regla), latencia CONDICIONAL a detectar
(media, mediana, p90, max), recuento >5 s y >10 s sobre los 30 (MISS cuenta como >10 s), y cuantas por regla lenta.
Latencia = t_det - 20 s (evento sintetico). NO es sensibilidad/cobertura de personas reales ni validacion clinica.
Uso: python3 fall_burst_anchor_stress.py [--raw]   (desde cualquier dir; necesita generated/emu_fall de build_emu.sh)
Sale 2 sin binario/trazas, 3 si faltan semillas/escenarios, 4 si el baseline lab (6 anclas, sin rafaga) no
reproduce fall/slowfall de results/fall_current_30seed_stress.txt."""
import ast, math, os, re, subprocess, sys
from collections import defaultdict
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent; TESTS = HERE.parents[1]
EMU = TESTS / 'generated' / 'emu_fall'; TR = HERE / 'traces'
CAD = TR / 'cadence_csv_20251125_120726.txt'
NOISE = {'lab': TR / 'link_noise_csv_20251125_120726.txt', 's8': TR / 'link_noise_casa_real_s8.txt'}
NSEED = 30

def load_detectors():
    tree = ast.parse((HERE / 'fall_detect.py').read_text())
    names = {'detect_uwb', 'detect_uwb_slow'}
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in funcs} != names: raise ValueError('detector vigente ausente')
    ns = {'np': np}; exec(compile(ast.Module(body=funcs, type_ignores=[]), 'fall_detect.py', 'exec'), ns)
    return ns['detect_uwb'], ns['detect_uwb_slow']

def run_emu(na, di, noise):
    r = subprocess.run([str(EMU), str(na), str(di), str(CAD), str(noise), str(NSEED), '1'], capture_output=True, text=True, env=dict(os.environ, EMU_FALL_NO_CHECK='1'))
    if r.returncode != 0: raise ValueError('emu_fall fallo: ' + r.stderr[-200:])
    runs = defaultdict(list)
    for line in r.stdout.splitlines():
        n, seed, *raw = line.split(); p = tuple(map(float, raw))
        if len(p) != 4 or not all(map(math.isfinite, p)): raise ValueError('fix mal formado')
        key = (n.replace('_a5', ''), int(seed))
        if runs[key] and p[0] <= runs[key][-1][0]: raise ValueError('tiempos no crecientes')
        runs[key].append(p)
    sc = {'fall', 'slowfall', 'lie', 'pick', 'sitfast', 'sleepfloor', 'droptag'}
    seeds = {s for _, s in runs}
    if {n for n, _ in runs} != sc or seeds != set(range(1,NSEED+1)) or any(len([k for k in runs if k[1] == s]) != 7 for s in seeds):
        raise ValueError('semillas/escenarios incompletos')
    return runs

def detect(det, f):
    """Diagnostico BRUTO (resultado original): regla rapida primero, lenta si no; cualquier alerta, incluso previa."""
    fast, slow = det
    d = fast(f)
    if d is not None: return d - 20, False
    d = slow(f)
    return (None, False) if d is None else (d - 20, True)

def first_alert(det, f):
    """Primera alerta en el tiempo entre ambas reglas (alarma latched). lat<0 => PRE_EVENT. Devuelve (lat, por_lenta)."""
    fast, slow = det
    c = [(d - 20, i == 1) for i, d in enumerate((fast(f), slow(f))) if d is not None]
    return min(c) if c else (None, False)

def cell(det, fixes_list, raw=False):
    n = len(fixes_list)
    if raw:
        res = [detect(det, f) for f in fixes_list]
        lat = [l for l, _ in res if l is not None]; miss = n - len(lat)
        txt = 'BRUTO det %2d/%d MISS %2d' % (len(lat), n, miss)
        if lat: txt += ' | lat med %.2f p90 %.2f max %.2f mean %.2f min %.2f' % (np.median(lat), np.quantile(lat, .9), max(lat), np.mean(lat), min(lat))
        return txt, len(lat), res
    res = [first_alert(det, f) for f in fixes_list]
    pre = sum(1 for l, _ in res if l is not None and l < 0)
    post = [(l, s) for l, s in res if l is not None and l >= 0]; no = sum(1 for l, _ in res if l is None)
    lat = [l for l, _ in post]
    txt = 'PRE %2d POST %2d NO_ALERT %2d (/%d)' % (pre, len(post), no, n)
    if lat: txt += ' | lat POST med %.2f p90 %.2f max %.2f mean %.2f' % (np.median(lat), np.quantile(lat, .9), max(lat), np.mean(lat))
    txt += ' | POST>5s %d >10s %d (+NO_ALERT: >5s %d >10s %d) lenta %d' % (sum(l > 5 for l in lat), sum(l > 10 for l in lat), sum(l > 5 for l in lat) + no, sum(l > 10 for l in lat) + no, sum(1 for _, s in post if s))
    return txt, len(post), res

def burst(f, t0, b): return [p for p in f if not (t0 <= p[0] <= t0 + b)]

def main(raw=False):
    if not os.access(EMU, os.X_OK) or not CAD.exists() or not all(p.exists() for p in NOISE.values()):
        print('FAIL: falta generated/emu_fall o trazas (build_emu.sh)'); return 2
    try:
        det = load_detectors(); lab = run_emu(6, -1, NOISE['lab'])
    except ValueError as e:
        print('FAIL:', e); return 3
    print('[SIMULADO EN EMULADOR] detector vigente, %d semillas; PRE=primera alerta antes de t=20 s (no TP), POST=primera alerta >=20 s, NO_ALERT; lat solo de POST (t-20 s)' % NSEED)
    ref = (TESTS / 'results' / 'fall_current_30seed_stress.txt').read_text()
    base = {}
    for k in ('fall', 'slowfall'):
        txt, nd, res = cell(det, [lab[(k, s)] for s in range(1, NSEED + 1)], raw=True); base[k] = res
    m1 = re.search(r'^fall\s+TP 30/30 latency mean=([\d.]+)s', ref, re.M); m2 = re.search(r'^slowfall\s+TP 30/30 latency mean=([\d.]+)s', ref, re.M)
    lf = np.mean([l for l, _ in base['fall']]); ls = np.mean([l for l, _ in base['slowfall']])
    ok = m1 and m2 and abs(lf - float(m1.group(1))) < 0.006 and abs(ls - float(m2.group(1))) < 0.006
    print('baseline lab 6 anclas sin rafaga reproduce fall_current_30seed_stress.txt: %s (fall %.2f, slowfall %.2f)' % ('OK' if ok else 'FALLA', lf, ls))
    if not ok: return 4
    print('\n== (a) RAFAGA SORDA durante el descenso, perfil lab, 6 anclas ==')
    for k, starts in (('fall', (19.8, 20.0, 20.3)), ('slowfall', (20.0, 21.0, 22.0))):
        for t0 in starts:
            for b in (0.5, 1.0, 1.5, 2.0, 3.0):
                txt, _, _ = cell(det, [burst(lab[(k, s)], t0, b) for s in range(1, NSEED + 1)], raw)
                print('%-8s ini %.1f b=%.1f s | %s' % (k, t0, b, txt))
    print('\nFP bajo rafaga (ini 20.0), 30 semillas por escenario:')
    for k in ('lie', 'pick', 'sitfast'):
        for b in (1.0, 3.0):
            txt, _, _ = cell(det, [burst(lab[(k, s)], 20.0, b) for s in range(1, NSEED + 1)], raw)
            print('%-8s b=%.1f s | %s' % (k, b, txt.split(' | ')[0]))
    for prof in ('lab', 's8'):
        print('\n== (b) ANCLA PERDIDA (5 de 6 activas), perfil %s ==' % prof)
        for di in range(6):
            try: runs = run_emu(5, di, NOISE[prof])
            except ValueError as e: print('FAIL:', e); return 3
            for k in ('fall', 'slowfall'):
                txt, _, _ = cell(det, [runs[(k, s)] for s in range(1, NSEED + 1)], raw)
                print('ancla %d perdida %-8s | %s' % (di, k, txt))
            fp = [sum(first_alert(det, runs[(k, s)])[0] is not None for s in range(1, NSEED + 1)) for k in ('lie', 'pick', 'sitfast')]
            print('ancla %d perdida FP lie %d/30 pick %d/30 sitfast %d/30' % ((di,) + tuple(fp)))
    return 0

if __name__ == '__main__':
    sys.exit(main(raw='--raw' in sys.argv[1:]))
