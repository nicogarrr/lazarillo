#!/usr/bin/env python3
"""[DATOS REALES, EXPLORACION CON SUPUESTOS] Reglas de umbral simples sobre ShimFall&ADL.
NO valida la IMU ni el detector del proyecto (sensor_fusion_value.detect_imu usa duracion
de caida libre; la Regla A de abajo no usa duracion, la Regla B si, a 50 Hz documentados).
No demuestra que z-UWB sea necesaria ni suficiente.
Fuente: https://zenodo.org/records/3901285  (CC BY-NC-ND 4.0, solo investigacion; NO incluir en repo)
Descarga: https://zenodo.org/api/records/3901285/files/Data.zip/content
  1484301 bytes, md5 9a8a999215bf7ee8c0c9b161ea171bb8 (Zenodo), sha256 f2a3188889db754759fe573ff3da5190a447015e504720a1993831aa22722342
Formato verificado: 525 .dat, 3 columnas separadas por tab (x,y,z), 524 con 101 filas y 1 con 103
(adl_liedown_19.dat; la doc dice 101). Nombres adl_<act>_<id>.dat / <tipo>fall_<soft|hard>_<id>.dat.
35 participantes x 15 clases = 525.
Documentado (Zenodo https://zenodo.org/records/3901285 y articulo Sensors 2020, 20(13), 3777, copia PMC
https://pmc.ncbi.nlm.nih.gov/articles/PMC7378757/ sec. 3.1-3.2):
Shimmer v2 en PECHO con correa, 50 Hz, 35 sanos de 19-34 anos, laboratorio, colchoneta de espuma al caer,
segmentacion declarada por la fuente: 2 s = 1 s antes y 1 s despues del pico mas alto (101 muestras). Excepciones
observadas aqui: 1 archivo con 103 filas, y el indice de argmax|a| va de 0 a 97 (su pico no es necesariamente el de la norma).
No se supone 1 s posterior al pico para todos los eventos.
NO documentado (buscado en articulo y Zenodo): unidad ni rango del acelerometro, ni filtrado previo.
SUPUESTO inferido: 1 g := mediana de |a| media en adl_liedown (unidad no documentada).
Con 50 Hz se puede evaluar duracion. Convencion: N muestras consecutivas = N*20 ms por conteo (cada muestra
cubre 20 ms) o (N-1)*20 ms de primera a ultima muestra (6 muestras = 120 ms por conteo = 100 ms entre
primera y ultima; 3 muestras = 60 / 40 ms). Ventana: la 1 s previa al pico. Limite: segun la segmentacion declarada hay ~1 s posterior al pico, insuficiente para la regla de inmovilidad de 1.5 s.
Regla A (sin duracion): min|a|[:pico] < ff*g y max|a| > imp*g.
Regla B (con duracion): >= ndur muestras consecutivas con |a| < ff*g antes del pico, y max|a| > imp*g.
Uso: python3 imu_shimfall_explore.py DIR_CON_DAT [md5_zip_opcional ignorado]. Sale !=0 si DIR no tiene datos validos."""
import sys, glob, re, collections
import numpy as np

def load(d):
    ev, skipped = {}, []
    for f in sorted(glob.glob(d + '/*.dat')):
        name = f.split('/')[-1]
        k = re.sub(r'_\d+\.dat$', '', name)
        try:
            a = np.loadtxt(f, ndmin=2)
        except Exception:
            skipped.append(name); continue
        if a.ndim != 2 or a.shape[1] != 3 or a.shape[0] < 2 or not np.isfinite(a).all():
            skipped.append(name); continue
        ev.setdefault(k, []).append(np.linalg.norm(a, axis=1))
    return ev, skipped

def alarm(m, g, ff, imp):
    i = int(np.argmax(m))
    return bool(m[i] > imp * g and m[:i + 1].min() < ff * g)

def alarm_dur(m, g, ff, imp, ndur):
    i = int(np.argmax(m))
    if m[i] <= imp * g:
        return False
    run = best = 0
    for v in m[max(0, i - 50):i + 1] < ff * g:
        run = run + 1 if v else 0
        best = max(best, run)
    return best >= ndur

def main(d):
    ev, skipped = load(d)
    n = sum(len(v) for v in ev.values())
    if n == 0 or 'adl_liedown' not in ev:
        print('ERROR: sin eventos validos (o falta adl_liedown para calibrar 1 g) en %r' % d); return 2
    g = float(np.median([m.mean() for m in ev['adl_liedown']]))
    if not np.isfinite(g) or g <= 0:
        print("ERROR: referencia inferida 1g no valida"); return 2
    print('[DATOS REALES, exploracion] eventos validos=%d omitidos=%d %s; 1 g inferido=%.2f unidades' % (n, len(skipped), skipped[:3], g))
    rules = [(.25, 2.55), (.5, 2.25), (.6, 2.0), (.7, 2.5)]
    print('%-24s %4s ' % ('clase', 'n') + ''.join('ff<%.2fg,imp>%.2fg  ' % r for r in rules))
    for k in sorted(ev):
        print('%-24s %4d ' % (k, len(ev[k])) + ''.join('%4d/%-3d=%3.0f%%       ' % ((c := sum(alarm(m, g, *r) for m in ev[k])), len(ev[k]), 100 * c / len(ev[k])) for r in rules))
    for name, sel in (('caidas (todas)', lambda k: 'fall' in k), ('ADL (todas)', lambda k: k.startswith('adl')),
                      ('ADL sin salto', lambda k: k.startswith('adl') and 'jump' not in k)):
        ms = [m for k in ev if sel(k) for m in ev[k]]
        if not ms: continue
        print('%-24s %4d ' % (name, len(ms)) + ''.join('%4d/%-3d=%3.0f%%       ' % ((c := sum(alarm(m, g, *r) for m in ms)), len(ms), 100 * c / len(ms)) for r in rules))
    print('\nRegla B (con duracion, 50 Hz; ndur muestras = ndur*20 ms por conteo, (ndur-1)*20 ms primera-ultima): ndur muestras consecutivas |a|<ff*g antes del pico, pico>imp*g')
    rulesB = [(.5, 2.25, 3), (.5, 2.25, 6), (.7, 2.0, 3), (.7, 2.0, 6), (.8, 2.0, 6)]
    print('%-24s %4s ' % ('clase', 'n') + ''.join('ff<%.1f,imp>%.2f,%dm  ' % r for r in rulesB))
    for name, sel in (('caidas (todas)', lambda k: 'fall' in k), ('caidas blandas', lambda k: 'soft' in k),
                      ('caidas duras', lambda k: 'hard' in k), ('ADL (todas)', lambda k: k.startswith('adl')),
                      ('ADL salto', lambda k: k == 'adl_jump'), ('ADL sin salto', lambda k: k.startswith('adl') and 'jump' not in k)):
        ms = [m for k in ev if sel(k) for m in ev[k]]
        if ms: print('%-24s %4d ' % (name, len(ms)) + ''.join('%3d/%-3d=%3.0f%%     ' % ((c := sum(alarm_dur(m, g, *r) for m in ms)), len(ms), 100 * c / len(ms)) for r in rulesB))
    pk = [int(np.argmax(m)) for k in ev for m in ev[k]]
    print('indice del pico: mediana %d, min %d, max %d (segun la segmentacion declarada se esperaria ~50; excepciones observadas)' % (np.median(pk), min(pk), max(pk)))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '.'))
