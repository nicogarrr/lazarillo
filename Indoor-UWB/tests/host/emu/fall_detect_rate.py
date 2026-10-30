#!/usr/bin/env python3
"""[SIMULADO EN EMULADOR, firmware real del tag] Fork de fall_detect.py con ventana/umbral de la regla
RAPIDA dependientes de la tasa de fix, comparado con la vigente, en el mismo banco (emu_fall, 6 anclas, 6 semillas,
periodo de fix constante = N*slot). NO modifica fall_detect.py ni el firmware (la regla vive solo en el banco).
Variantes:
  vigente : ventana 1 s, vz<-0.65, drop>0.55 (= fall_detect.detect_uwb) + regla lenta vigente.
  adapt   : como vigente si tasa>=3.5 Hz; si tasa<3.5 Hz: ventana 2 s, vz<-0.325, drop>0.72 (resto igual).
            Tasa = 1/mediana(dt) de los fixes del propio run. Umbral 3.5 Hz y drop 0.72 elegidos MIRANDO este banco
            (circular): no son validacion; el drop 0.72 esta a 0.13 m de la caida del banco (0.85 m).
  zl30    : adapt + regla lenta con z_low=0.30. Solo informativo, NO adoptar: en el banco 'lie' termina en z=0.35,
            asi que z_low<0.35 elimina sus FP por construccion (circular) y deja 0.05-0.1 m de margen frente a caidas
            al suelo (0.25 m); no hay datos reales de z que lo respalden.
Uso: python3 fall_detect_rate.py   (desde tests/; necesita generated/emu_fall de build_emu.sh)
Sale != 0 si falta el binario, no hay fixes, o la variante 'vigente' no reproduce fall_detect.py."""
import os, sys, re, subprocess, tempfile
from collections import defaultdict
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); TESTS = os.path.abspath(os.path.join(HERE, '..', '..'))
EMU = os.path.join(TESTS, 'generated', 'emu_fall')

def load_fixes(path):
    runs = defaultdict(list)
    for line in open(path):
        p = line.split()
        if len(p) != 6: continue
        runs[(p[0], p[1])].append(tuple(map(float, p[2:])))
    return runs

def det_fast(f, W, vz_th, drop_th, z_low=0.35, still=0.30, warmup=15):
    f = [p for p in f if p[0] > warmup]
    for i in range(len(f)):
        j = i
        while j > 0 and f[i][0] - f[j - 1][0] < W: j -= 1
        if f[i][0] - f[j][0] < 0.7 * W: continue
        vz = (f[i][3] - f[j][3]) / (f[i][0] - f[j][0]); drop = f[j][3] - f[i][3]
        if vz < vz_th and drop > drop_th:
            post = [p for p in f if f[i][0] + 1.5 < p[0] < f[i][0] + 5]
            if len(post) < 3: continue
            zp = np.median([p[3] for p in post])
            dx = max(p[1] for p in post) - min(p[1] for p in post); dy = max(p[2] for p in post) - min(p[2] for p in post)
            if zp < z_low and dx < still and dy < still: return f[i][0]
    return None

def det_slow(f, z_low=0.35, t_low=5.0, still=0.30, warmup=15):
    f = [p for p in f if p[0] > warmup]; start = None
    for i in range(len(f)):
        if f[i][3] < z_low:
            if start is None: start = i
            if f[i][0] - f[start][0] >= t_low:
                w = f[start:i + 1]
                if max(p[1] for p in w) - min(p[1] for p in w) < still and max(p[2] for p in w) - min(p[2] for p in w) < still:
                    return f[i][0]
        else: start = None
    return None

def rate_hz(f):
    ts = [p[0] for p in f]
    return 1.0 / float(np.median(np.diff(ts))) if len(ts) > 2 else 0.0

def detect(f, variant):
    r = rate_hz(f)
    if variant == 'vigente' or r >= 3.5: fp = dict(W=1.0, vz_th=-0.65, drop_th=0.55)
    else: fp = dict(W=2.0, vz_th=-0.325, drop_th=0.72)
    sp = dict(z_low=0.30) if variant == 'zl30' else {}
    d = det_fast(f, **fp)
    return d if d is not None else det_slow(f, **sp)

def summarize(runs, variant):
    out = {}
    for k in ('fall', 'slowfall', 'lie', 'sleepfloor', 'pick', 'sitfast'):
        ds = [detect(f, variant) for (n, s), f in sorted(runs.items()) if n == k]
        det = [x for x in ds if x is not None]
        out[k] = (len(det), len(ds), float(np.mean([x - 20 for x in det])) if det else None)
    return out

def fmt(v): return '%d/%d%s' % (v[0], v[1], '@%.2fs' % v[2] if v[2] is not None else '')

def main():
    if not os.access(EMU, os.X_OK): print('FAIL: falta %s (build_emu.sh)' % EMU); return 2
    ref_ok = True
    print('[SIMULADO EN EMULADOR] 6 semillas por escenario; periodo constante N*slot; tasa=1000/(N*slot) Hz')
    print('%-5s %-3s %-6s %-8s | %-12s %-12s %-12s %-12s %-10s' % ('slot', 'N', 'Hz', 'variante', 'fall', 'slowfall', 'lie(FP)', 'sleepfl(FP)', 'pick/sit(FP)'))
    for slot in (16, 33):
        for N in (8, 12, 16, 20):
            with tempfile.TemporaryDirectory() as T:
                open(T + '/c.txt', 'w').write('\n'.join([str(N * slot)] * 1400))
                with open(T + '/fall_fixes.txt', 'w') as fo:
                    subprocess.run([EMU, '6', '-1', T + '/c.txt'], stdout=fo, stderr=subprocess.DEVNULL, check=True)
                runs = load_fixes(T + '/fall_fixes.txt')
                if not runs: print('FAIL: sin fixes'); return 3
                ref = subprocess.run([sys.executable, os.path.join(HERE, 'fall_detect.py')], cwd=T, capture_output=True, text=True, env={**os.environ, 'EMU_FALL_NO_CHECK':'1'}, check=True).stdout
                for var in ('vigente', 'adapt', 'zl30'):
                    s = summarize(runs, var)
                    ps = '%d+%d' % (s['pick'][0], s['sitfast'][0])
                    print('%-5d %-3d %-6.1f %-8s | %-12s %-12s %-12s %-12s %-10s' % (slot, N, 1000.0 / (slot * N), var, fmt(s['fall']), fmt(s['slowfall']), fmt(s['lie']), fmt(s['sleepfloor']), ps))
                    if var == 'vigente':
                        for k in ('fall', 'lie', 'slowfall'):
                            m = re.search(r'^%s\s+(\d+)/6 \w+(?: latencia media ([\d.]+) s)?' % k, ref, re.M)
                            if not m or int(m.group(1)) != s[k][0] or (s[k][2] is not None and abs(float(m.group(2)) - s[k][2]) > 0.006):
                                ref_ok = False; print('  MISMATCH vigente vs fall_detect.py en', k, 'slot', slot, 'N', N)
    print('vigente reproduce fall_detect.py: %s' % ('OK' if ref_ok else 'FALLA'))
    return 0 if ref_ok else 4

if __name__ == '__main__':
    sys.exit(main())
