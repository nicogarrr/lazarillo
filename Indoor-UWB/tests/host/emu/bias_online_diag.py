# bias_online_diag.py - LOTE z10-z12 (carril 1). Diagnostico AISLADO de
# estimabilidad online de sesgos por ancla: solo analiza volcados del
# emulador; no toca firmware ni defaults y no aplica ninguna correccion
# en runtime.
#
# Entrada: volcados generados con (def UWB_SCEN_SEED_OFF=0 = bit-identico):
#   UWB_BIAS_DIAG=<salida> UWB_SCEN_SEED_OFF=<sem> UWB_LINK_NOISE=<ruido> \
#     ./generated/emu_scenarios
# un fichero por celda (semilla x ruido), con nombre s<SEM>_<RUIDO>.txt.
#
# Uso:
#   python3 bias_online_diag.py --inputs 's*_*.txt' \
#       --out-tabla tabla.txt --out-holdout holdout.txt \
#       [--semillas-train 0,100] [--semillas-test 200,300]
# Falla (exit != 0) si falta algun fichero, ancla, escenario o semilla.
import argparse, glob, hashlib, io, json, math, os, re, sys, tempfile
import numpy as np

B_TRUE = np.array([0.12, -0.08, 0.15, -0.05, -0.13, 0.09])  # csv_bias inyectado (verdad emu)
ESCEN = ['S1 estatico', 'S2 paseo', 'S3 futsal', 'S6 drift']
RUIDOS = ['x1', 'x10', 'casa']


def fail(msg):
    sys.stderr.write('FAIL: ' + msg + '\n')
    sys.exit(2)


def fnum(txt, fp, nl):
    try:
        v = float(txt)
    except ValueError:
        fail('%s:%d valor no numerico: %r' % (fp, nl, txt))
    if not math.isfinite(v):
        fail('%s:%d valor no finito: %r' % (fp, nl, txt))
    return v


def load(fp):
    anchors, scens = None, []
    seen_anchor = set()
    cur = None
    seen_scen = set()
    for nl, line in enumerate(open(fp), 1):
        p = line.split()
        if not p:
            fail('%s:%d linea vacia' % (fp, nl))
        if p[0] == 'ANCHOR':
            if len(p) != 5:
                fail('%s:%d linea ANCHOR mal formada' % (fp, nl))
            if anchors is None:
                anchors = np.full((6, 3), np.nan)
            try:
                i = int(p[1])
            except ValueError:
                fail('%s:%d indice de ancla no entero: %r' % (fp, nl, p[1]))
            if not 0 <= i < 6:
                fail('%s:%d indice de ancla fuera de rango: %d' % (fp, nl, i))
            if i in seen_anchor:
                fail('%s:%d ancla duplicada: %d' % (fp, nl, i))
            seen_anchor.add(i)
            anchors[i] = [fnum(p[2], fp, nl), fnum(p[3], fp, nl), fnum(p[4], fp, nl)]
        elif p[0] == 'SCEN':
            name = ' '.join(p[1:])
            if not name or name in seen_scen:
                fail('%s:%d escenario vacio o duplicado' % (fp, nl))
            seen_scen.add(name)
            cur = {'name': ' '.join(p[1:]), 'fix': [], 'last_t': None}
            scens.append(cur)
        elif p[0] == 'FIX':
            if cur is None:
                fail('%s:%d FIX antes de ningun SCEN' % (fp, nl))
            if len(p) < 9:
                fail('%s:%d linea FIX mal formada' % (fp, nl))
            t = fnum(p[1], fp, nl)
            if cur['last_t'] is not None and t < cur['last_t']:
                fail('%s:%d tiempos desordenados: %.1f tras %.1f' % (fp, nl, t, cur['last_t']))
            cur['last_t'] = t
            raw = np.array([fnum(p[2], fp, nl), fnum(p[3], fp, nl), fnum(p[4], fp, nl)])
            for tok in (p[5], p[6], p[7]):
                fnum(tok, fp, nl)  # verdad: validada aunque no se use
            d = {}
            for tok in p[8:]:
                if ':' not in tok:
                    fail('%s:%d par ancla:distancia mal formado: %r' % (fp, nl, tok))
                si, sv = tok.split(':', 1)
                try:
                    i = int(si)
                except ValueError:
                    fail('%s:%d indice de ancla no entero: %r' % (fp, nl, si))
                if not 0 <= i < 6:
                    fail('%s:%d indice de ancla fuera de rango: %d' % (fp, nl, i))
                if i in d:
                    fail('%s:%d ancla duplicada en el mismo FIX: %d' % (fp, nl, i))
                d[i] = fnum(sv, fp, nl)
            cur['fix'].append((t, raw, d))
        else:
            fail('%s:%d tipo de registro desconocido' % (fp, nl))
    return anchors, scens


def prep(scen, warmup=10000):
    if 'AFTER' not in scen['name']:
        return None
    fx = [f for f in scen['fix'] if len(f[2]) >= 4]
    if not fx:
        return None
    t0 = fx[0][0]
    return [f for f in fx if f[0] - t0 > warmup]



# Minimos de fixes por escenario [medido SIM, head de main en el momento de la
# medicion (no un hash fijo; `git rev-parse HEAD` da el HEAD de tu checkout),
# 12 volcados]:
# S1 302, S2 1206, S3 1209, S6 755; umbrales = mitad del minimo medido.
# Un volcado truncado a corte de linea dejaba >=50 fixes y colaba con el
# guard global anterior sin que ninguna celda faltara.
MIN_FIXES = {'S1 estatico': 150, 'S2 paseo': 600, 'S3 futsal': 600, 'S6 drift': 375}


def check_scenario(nm, R, fp):
    # Guards de integridad por celda (carril 8, auditoria mutacional z10):
    # truncados que dejan >=50 fixes y anclas que casi no responden pasaban
    # en silencio y contaminaban la tabla (b=0 y sens=0 sin aviso).
    n = len(R)
    if n < MIN_FIXES[nm]:
        fail('escenario %s con %d fixes (< %d) en %s: volcado truncado o incompleto'
             % (nm, n, MIN_FIXES[nm], fp))
    for i in range(6):
        c = sum(1 for k in range(n) if not np.isnan(R[k][i]))
        if 2 * c < n:
            fail('escenario %s: ancla %d responde en %d/%d fixes (<50%%) en %s: sesgo no estimable'
                 % (nm, i, c, n, fp))


def residuals(fx, anchors):
    R, U = [], []
    for t, raw, d in fx:
        r = np.full(6, np.nan); u = np.zeros((6, 3))
        for i, dv in d.items():
            v = raw - anchors[i]; n = np.linalg.norm(v)
            if n < 1e-9 or dv <= 0:
                fail('geometria nula o distancia no positiva')
            r[i] = dv - n; u[i] = v / n
        R.append(r); U.append(u)
    return np.array(R), np.array(U)


def est_ewma(R, alpha=0.02):
    b = np.zeros(6); cnt = np.zeros(6, dtype=int)
    for r in R:
        ok = ~np.isnan(r)
        rr = r.copy(); rr[ok] -= np.nanmean(r)
        for i in np.where(ok)[0]:
            b[i] = (1 - alpha) * b[i] + alpha * rr[i] if cnt[i] else rr[i]
            cnt[i] += 1
    return b


def est_batch(R, U, iters=12):
    b = np.zeros(6); E = np.zeros((len(R), 3))
    for _ in range(iters):
        for k in range(len(R)):
            ok = ~np.isnan(R[k]); Uu = U[k][ok]
            y = R[k][ok] - b[ok]
            if len(y) >= 4:
                e, *_ = np.linalg.lstsq(Uu, -y, rcond=None)
                E[k] = e.ravel()
        for i in range(6):
            vals = [R[k][i] + U[k][i] @ E[k] for k in range(len(R)) if not np.isnan(R[k][i])]
            if vals:
                b[i] = np.mean(vals)
    return b


def sensitivity(R, U):
    rows, idx = [], []
    for k in range(len(R)):
        for i in range(6):
            if not np.isnan(R[k][i]):
                rows.append(U[k][i]); idx.append(i)
    H = np.array(rows); G = np.zeros((len(H), 6))
    for k, i in enumerate(idx):
        G[k, i] = 1.0
    HtH = H.T @ H
    cond = np.linalg.cond(HtH)
    # [carril 8] inv() solo falla si la matriz es singular exacta; una
    # geometria casi degenerada (anclas colineales) daba sensibilidades
    # basura sin aviso. Medido SIM: cond<=45 en las 48 celdas -> 200 (~4x).
    if not np.isfinite(cond) or cond > 200:
        fail('matriz de geometria mal condicionada (cond=%.3g > 200)' % cond)
    try:
        Win = np.linalg.inv(HtH)
    except np.linalg.LinAlgError:
        fail('matriz de geometria singular (sin diversidad suficiente)')
    sens = np.zeros(6)
    ez = np.array([0, 0, 1.0])
    for i in range(6):
        sens[i] = ez @ Win @ H.T @ G[:, i]
    return sens



def write_outputs(texts, paths):
    # [carril 8] commit por marcador: N os.replace sucesivos NUNCA son atomicos
    # (si falla el 2o queda tabla nueva con holdout viejo). Protocolo:
    # 1) temporales de AMBAS salidas + manifest (sha256 de cada salida),
    # 2) renames de las salidas, 3) rename del manifest = punto de commit.
    # Un par de salidas solo es valido con un manifest que cubra ambos hashes;
    # ausente u obsoleto invalida AMBAS (verify_outputs / --verify).
    paths = [os.path.realpath(p) for p in paths]
    manifest_path = paths[0] + '.manifest'
    if len(set(paths + [manifest_path])) != 3:
        fail('manifest y salidas deben tener rutas distintas')
    entries = [{'path': p, 'sha256': hashlib.sha256(t.encode('utf-8')).hexdigest()}
               for p, t in zip(paths, texts)]
    payload = json.dumps({'version': 1, 'tool': 'bias_online_diag.py',
                          'outputs': entries}, indent=1) + '\n'
    tmps = []
    try:
        for text, path in zip(texts + [payload], paths + [manifest_path]):
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),
                                       prefix='.bias_diag_')
            tmps.append(tmp)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text)
        for tmp, path in zip(tmps, paths + [manifest_path]):
            os.replace(tmp, path)   # el manifest es el ultimo: commit
    except OSError as e:
        for tmp in tmps:
            try:
                os.remove(tmp)
            except OSError:
                pass
        fail('error de escritura en salidas: %s (par no confirmado: invalido, verificar con --verify)'
             % e)


def verify_outputs(paths):
    # Contrato de validez del par de salidas: manifest presente, que cubra
    # exactamente estas rutas y cuyos sha256 coincidan con ambos ficheros.
    # Cualquier desacuerdo invalida AMBAS salidas (rc=2), nunca una sola.
    paths = [os.path.realpath(p) for p in paths]
    manifest_path = paths[0] + '.manifest'
    if len(set(paths + [manifest_path])) != 3:
        fail('manifest y salidas deben tener rutas distintas')
    try:
        m = json.loads(open(manifest_path).read())
        if not isinstance(m, dict) or m.get('version') != 1 or m.get('tool') != 'bias_online_diag.py' or len(m['outputs']) != 2:
            raise ValueError('manifest version o numero de salidas invalido')
        entries = {e['path']: e['sha256'] for e in m['outputs']}
        if set(entries) != set(paths):
            raise ValueError('manifest no cubre exactamente estas salidas')
        for p in paths:
            h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            if h != entries[p]:
                raise ValueError('sha256 no coincide: %s' % p)
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.stderr.write('FAIL: par de salidas invalido (%s): AMBAS salidas quedan invalidadas\n'
                         % e)
        sys.exit(2)
    print('OK: par de salidas valido (manifest %s)' % manifest_path)


def main():
    ap = argparse.ArgumentParser(description='Diagnostico aislado de estimabilidad de sesgos por ancla (solo emu).')
    ap.add_argument('--inputs', required=True, help='glob de volcados, p.ej. "s*_*.txt"')
    ap.add_argument('--out-tabla', required=True, help='fichero de salida: tabla por celda')
    ap.add_argument('--out-holdout', required=True, help='fichero de salida: tablas de holdout')
    ap.add_argument('--semillas-train', default='0,100')
    ap.add_argument('--semillas-test', default='200,300')
    a = ap.parse_args()
    train = a.semillas_train.split(','); test = a.semillas_test.split(',')
    paths = [os.path.realpath(a.out_tabla), os.path.realpath(a.out_holdout)]
    if paths[0] == paths[1]:
        fail('salidas deben tener paths distintos')
    for lst, nm in ((train, 'train'), (test, 'test')):
        if any(not s.isdigit() for s in lst):
            fail('semillas %s no numericas: %s' % (nm, ','.join(lst)))
        if len(set(lst)) != len(lst):
            fail('semillas %s duplicadas: %s' % (nm, ','.join(lst)))
    if set(train) & set(test):
        fail('semillas train y test no disjuntas: %s' % ','.join(sorted(set(train) & set(test))))
    if any(str(int(s)) != s or int(s) > 100000 for s in train + test):
        fail('semillas deben ser canonicas y estar en0..100000')
    semillas = train + test

    files = sorted(glob.glob(a.inputs))
    if not files:
        fail('sin ficheros: %s' % a.inputs)
    if any(os.path.realpath(fp) in paths for fp in files):
        fail('salidas no pueden sobrescribir entradas')
    cells = {}
    for fp in files:
        m = re.fullmatch(r's(\d+)_(\w+)\.txt', os.path.basename(fp))
        if not m:
            fail('nombre sin patron s<SEM>_<RUIDO>.txt: %s' % fp)
        seed, nz = m.groups()
        if seed not in semillas or nz not in RUIDOS:
            fail('celda no esperada: %s' % fp)
        anchors, scens = load(fp)
        if anchors is None or np.isnan(anchors).any():
            fail('anclas incompletas en %s' % fp)
        if np.abs(anchors).max() > 50:
            fail('coordenadas de ancla implausibles en %s' % fp)
        nfix = 0
        for scen in scens:
            nm = scen['name'].replace(' AFTER', '')
            if nm not in ESCEN:
                continue
            fx = prep(scen)
            if fx is None:
                fail('escenario %s sin fixes AFTER utiles en %s' % (nm, fp))
            nfix += len(fx)
            R, U = residuals(fx, anchors)
            check_scenario(nm, R, fp)
            bA = est_ewma(R); bB = est_batch(R, U)
            sens = sensitivity(R, U)
            if (nm, nz, seed) in cells:
                fail('celda duplicada: %s %s %s' % (nm,nz,seed))
            if not all(np.isfinite(v).all() for v in (bA,bB,sens)):
                fail('estimacion no finita')
            cells[(nm, nz, seed)] = dict(
                eA=float(np.sqrt(np.mean((bA - B_TRUE) ** 2))),
                eB=float(np.sqrt(np.mean((bB - B_TRUE) ** 2))),
                zt=float(sens @ B_TRUE),
                zrA=float(sens @ (B_TRUE - bA)),
                zrB=float(sens @ (B_TRUE - bB)),
                bA=bA, bB=bB, sens=sens)
        if nfix == 0:
            fail('sin fixes utiles en %s' % fp)
    for nm in ESCEN:
        for nz in RUIDOS:
            for s in semillas:
                if (nm, nz, s) not in cells:
                    fail('celda ausente: %s %s sem %s' % (nm, nz, s))

    f = io.StringIO()
    f.write('Tabla por celda [SIM, generado por bias_online_diag.py]\n')
    f.write('zt = sesgo z proyectado sin corregir (proxy relativo, ver doc)\n')
    f.write('%-14s %-5s %-4s | %-8s %-8s | %-8s %-8s %-8s\n' %
            ('escenario', 'ruido', 'sem', 'RMSEewma', 'RMSEbatch', 'zt', 'zrEWMA', 'zrBatch'))
    for nm in ESCEN:
        for nz in RUIDOS:
            for s in semillas:
                o = cells[(nm, nz, s)]
                f.write('%-14s %-5s %-4s | %8.4f %8.4f | %8.4f %8.4f %8.4f\n' %
                        (nm, nz, s, o['eA'], o['eB'], o['zt'], o['zrA'], o['zrB']))

    tabla_text = f.getvalue()
    f = io.StringIO()
    f.write('Holdout [SIM, generado por bias_online_diag.py]\n')
    f.write('== Semillas: batch entrenado en {%s}, evaluado en {%s}\n' %
            (','.join(train), ','.join(test)))
    f.write('%-14s %-5s | %-10s %-12s %-12s %s\n' % ('esc', 'ruido', 'z sin corr', 'z in-sample', 'z HOLDOUT', 'empeora?'))
    for nm in ESCEN:
        for nz in RUIDOS:
            btr = np.mean([cells[(nm, nz, s)]['bB'] for s in train], axis=0)
            zt = np.mean([cells[(nm, nz, s)]['zt'] for s in test])
            zins = np.mean([cells[(nm, nz, s)]['zrB'] for s in test])
            zho = np.mean([float(cells[(nm, nz, s)]['sens'] @ (B_TRUE - btr)) for s in test])
            f.write('%-14s %-5s | %10.3f %12.3f %12.3f %s\n' %
                    (nm, nz, zt, zins, zho, 'SI' if abs(zho) > abs(zt) else 'no'))
    f.write('\n== Escenario: batch entrenado en una trayectoria, aplicado a otra (sem %s)\n' % train[0])
    s0 = train[0]
    for nz in RUIDOS:
        for tr, te in [('S2 paseo', 'S3 futsal'), ('S3 futsal', 'S2 paseo'), ('S6 drift', 'S2 paseo')]:
            btr = cells[(tr, nz, s0)]['bB']; o = cells[(te, nz, s0)]
            zho = float(o['sens'] @ (B_TRUE - btr))
            f.write('  train %-12s -> test %-12s %-5s: z %.3f -> %.3f %s\n' %
                    (tr, te, nz, o['zt'], zho, 'EMPEORA' if abs(zho) > abs(o['zt']) else 'mejora'))
    write_outputs([tabla_text, f.getvalue()], [a.out_tabla, a.out_holdout])
    print('OK: %d celdas, tabla en %s, holdout en %s (commit: %s.manifest)'
          % (len(cells), a.out_tabla, a.out_holdout, a.out_tabla))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--verify':
        if len(sys.argv) != 4:
            sys.stderr.write('uso: bias_online_diag.py --verify TABLA HOLDOUT\n')
            sys.exit(2)
        verify_outputs(sys.argv[2:4])
    else:
        main()
