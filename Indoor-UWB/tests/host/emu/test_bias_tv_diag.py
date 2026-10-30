#!/usr/bin/env python3
# test_bias_tv_diag.py - pruebas del parser de verdad exportada y de --verify. [simulado/host]
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bias_online_diag as bd
import bias_tv_diag as tv

fails = runs = 0
def expect(cond, msg):
    global fails, runs
    runs += 1
    if not cond:
        fails += 1
        print('FAIL: %s' % msg)

def expect_fail(fn, msg):
    global runs
    try:
        fn()
        expect(False, msg + ' (no fallo)')
    except SystemExit as e:
        expect(e.code == 2, msg + ' (rc=%s)' % e.code)

GOOD = ('# TVBIAS_TRUTH v1 amp_m=0.15 period_s=40 fase=2*pi*ancla/6\n'
        '#SCEN S1 estatico AFTER\n'
        'S 10.000000 0 0.11\nS 10.000000 1 -0.03\nS 10.100000 0 0.111\nS 10.200000 0 0.15\n')
def w(body):
    fd, p = tempfile.mkstemp(suffix='.txt')
    with os.fdopen(fd, 'w') as f:
        f.write(body)
    return p

p = w(GOOD)
hdr, out = tv.load_truth(p)
expect(hdr == (0.15, 40.0), 'cabecera parseada')
s0 = out['S1 estatico AFTER'][0]
expect(len(s0) == 3 and not out['S1 estatico AFTER'][2], 'muestras por ancla')
expect(tv.b_true(s0, 10.0) == 0.11, 'interp exacta en nudo')
expect(abs(tv.b_true(s0, 10.15) - (0.111 + 0.039 / 2)) < 1e-15, 'interp lineal entre nudos')
expect(tv.b_true(s0, 10.4) == 0.15, 'cola plana dentro de 0.25 s')
expect_fail(lambda: tv.b_true(s0, 9.0), 'fix anterior a la primera muestra')
expect_fail(lambda: tv.b_true(s0, 10.5), 'fix sin cobertura de verdad')
os.remove(p)

expect_fail(lambda: tv.load_truth(w('S 1.0 0 0.1\n')), 'muestra sin marcador #SCEN')
expect_fail(lambda: tv.load_truth(w(GOOD + '#SCEN S1 estatico AFTER\n')), 'marcador duplicado')
expect_fail(lambda: tv.load_truth(w(GOOD.replace('S 10.100000 0 0.111\n', 'S 10.050000 0 0.1\nS 10.040000 0 0.1\n'))),
            'muestras no crecientes')
expect_fail(lambda: tv.load_truth(w(GOOD.replace('0.15', '0.2', 1) + GOOD)), 'cabeceras distintas')
expect_fail(lambda: tv.load_truth(w(GOOD + 'X 1 2 3\n')), 'linea desconocida')
expect_fail(lambda: tv.load_truth(w(GOOD.replace('0.11', 'nan'))), 'bias no finito')

expect_fail(lambda: tv.load_truth(w(GOOD.replace(' 0 0.11', ' 9 0.11'))), 'ancla fuera de rango')
expect_fail(lambda: tv.b_true([(0, 0.1), (1, 0.2)], 0.5), 'hueco interior de verdad')
# Correccion: se resta U+ b al error crudo, no se vuelve a resolver R-b y se suma.
import numpy as np
U = np.array([[[1.,0,0], [0,1.,0], [0,0,1.], [1.,1.,1.]]])
b = U[0] @ np.array([0., 0., 0.2])
expect(abs(tv.z_correction(b[None,:], U)[0] - 0.2) < 1e-14, 'signo/magnitud de correccion z')
for extra in [['--amps','nan'], ['--amps','0,0'], ['--semillas-train','100001'], ['--semillas-test','0'], ['--periods','0'], ['--amps','x']]:
    r = subprocess.run([sys.executable, os.path.abspath(__file__).replace('test_bias_tv_diag.py','bias_tv_diag.py'), '--inputs','/none', '--truth','/none','--out-tabla','/tmp/tvt','--out-holdout','/tmp/tvh'] + extra, capture_output=True)
    expect(r.returncode == 2, 'CLI fail-closed %s' % extra)

# --verify: par valido OK; manipulado invalida AMBAS (rc 2)
d = tempfile.mkdtemp()
t1, t2 = os.path.join(d, 'tabla.txt'), os.path.join(d, 'holdout.txt')
bd.write_outputs(['tabla\n', 'holdout\n'], [t1, t2])
r = subprocess.run([sys.executable, os.path.abspath(__file__).replace('test_bias_tv_diag.py', 'bias_tv_diag.py'),
                    '--verify', t1, t2], capture_output=True)
expect(r.returncode == 0, 'verify acepta par intacto')
with open(t2, 'a') as f:
    f.write('manipulado\n')
r = subprocess.run([sys.executable, os.path.abspath(__file__).replace('test_bias_tv_diag.py', 'bias_tv_diag.py'),
                    '--verify', t1, t2], capture_output=True)
expect(r.returncode == 2, 'verify rechaza par manipulado (rc 2)')

print('%s (%d/%d checks OK)' % ('FALLOS' if fails else 'TODOS OK', runs - fails, runs))
sys.exit(1 if fails else 0)
