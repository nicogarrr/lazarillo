#!/usr/bin/env python3
# bias_tv_diag.py - diagnostico de deriva lenta de bias por ancla (solo emu). [SIMULADO]
#
# La verdad NO se reimplementa aqui: la exporta el emulador en el punto de inyeccion
# (net.h, UWB_TVBIAS_TRUTH, 1 muestra por ancla y 0.1 s) y este parser la consume.
# Guards de integridad (MIN_FIXES, anclas >=50%, condicionamiento) y publicacion con
# manifest + --verify son los de bias_online_diag (#137/#144), reutilizados por import.
#
# Preguntas del diagnostico:
#   1) transferencia medida entre bias exportado y ranging (no prueba de identidad).
#   2) estimador estatico (batch de #137) entrenado en semillas train y aplicado a test:
#      con deriva, ?mejora o empeora frente a no estimar?
#   3) seguimiento causal (EWMA predict-then-update): ?cuando gana?
#
# Uso:
#   python3 host/emu/bias_tv_diag.py --inputs '<glob volcados>' --truth '<glob sidecars>' \
#       --out-tabla T --out-holdout H [--amps 0,0.05,0.1,0.15] [--periods 40,60,80] \
#       [--semillas-train 0,100] [--semillas-test 200,300]
#   python3 host/emu/bias_tv_diag.py --verify T H
import argparse, bisect, glob, math, os, re, sys
import bias_online_diag as bd

np = bd.np
SCENS = ('S1 estatico', 'S2 paseo', 'S6 drift')


def load_truth(fp):
    # Sidecar exportado por el emulador. Formato:
    #   # TVBIAS_TRUTH v1 amp_m=<f> period_s=<f> fase=2*pi*ancla/6
    #   #SCEN <nombre>            (marcador por escenario, escrito por scenarios.cpp)
    #   S <t_s %.17g> <ancla 0-5> <bias_total %.17g>
    hdr, scen, out = None, None, {}
    for nl, line in enumerate(open(fp), 1):
        line = line.rstrip('\n')
        if not line:
            bd.fail('%s:%d linea vacia' % (fp, nl))
        m = re.fullmatch(r'# TVBIAS_TRUTH v1 amp_m=(\S+) period_s=(\S+) fase=2\*pi\*ancla/6', line)
        if m:
            try:
                h = (float(m.group(1)), float(m.group(2)))
            except ValueError:
                bd.fail('%s:%d cabecera con parametros no numericos' % (fp, nl))
            if not (math.isfinite(h[0]) and math.isfinite(h[1])) or h[0] < 0 or h[1] <= 0:
                bd.fail('%s:%d cabecera con parametros no finitos' % (fp, nl))
            if hdr is None:
                hdr = h
            elif hdr != h:
                bd.fail('%s:%d cabecera distinta de la primera (%s vs %s)' % (fp, nl, h, hdr))
            continue
        if line.startswith('#SCEN '):
            scen = line[6:]
            if not scen or scen in out:
                bd.fail('%s:%d marcador de escenario vacio o duplicado: %r' % (fp, nl, scen))
            out[scen] = {i: [] for i in range(6)}
            continue
        m = re.fullmatch(r'S (\S+) (\d) (\S+)', line)
        if m:
            if scen is None:
                bd.fail('%s:%d muestra antes de ningun marcador #SCEN' % (fp, nl))
            try:
                t = float(m.group(1))
                b = float(m.group(3))
            except ValueError:
                bd.fail('%s:%d muestra no numerica' % (fp, nl))
            a = int(m.group(2))
            if not 0 <= a < 6:
                bd.fail('ancla fuera de rango en verdad')
            if not math.isfinite(t) or not math.isfinite(b) or t < 0:
                bd.fail('%s:%d muestra no finita o t negativo' % (fp, nl))
            lst = out[scen][a]
            if lst and t <= lst[-1][0]:
                bd.fail('%s:%d muestras no crecientes o duplicadas (ancla %d, t=%.6f tras %.6f)'
                        % (fp, nl, a, t, lst[-1][0]))
            lst.append((t, b))
            continue
        bd.fail('%s:%d linea desconocida: %r' % (fp, nl, line))
    if hdr is None:
        bd.fail('%s: sin cabecera TVBIAS_TRUTH' % fp)
    return hdr, out


def b_true(samples, t):
    # Interpolacion lineal entre muestras exportadas a 0.1 s: cota de error
    # amp*(2pi/P)^2*(0.05)^2/2 ~ 1e-5 m (amp=0.15, P=40 s), despreciable [SIM].
    # Cola: ultimo tramo sin muestra siguiente -> valor plano solo dentro de 0.25 s
    # (error <= amp*2pi/P*0.25 ~ 6 mm para amp=0.15, P=40 s; anclas con huecos de
    # tramas al final del escenario). Mas alla: fail-closed.
    ts = [s[0] for s in samples]
    if t < ts[0] - 1e-9:
        bd.fail('fix en t=%.3f anterior a la primera muestra de verdad (%.3f)' % (t, ts[0]))
    i = bisect.bisect_right(ts, t) - 1
    if i == len(ts) - 1:
        if t - ts[-1] > 0.25:
            bd.fail('fix en t=%.3f sin cobertura de verdad (ultima muestra %.3f)' % (t, ts[-1]))
        return samples[-1][1]
    t0, b0 = samples[i]
    t1, b1 = samples[i + 1]
    if t1 - t0 > 0.5:
        bd.fail('hueco de verdad >0.5 s')
    return b0 + (b1 - b0) * (t - t0) / (t1 - t0)


def load_truth_pos(fp):
    # Segunda pasada SOLO para la posicion de verdad de cada FIX (bd.load la valida
    # pero no la guarda). Se ejecuta despues de bd.load (fichero ya validado) y
    # sigue fail-closed. Devuelve {escenario: {t_ms: (x, y, z)}}.
    res, scen = {}, None
    for nl, line in enumerate(open(fp), 1):
        p = line.split()
        if not p:
            continue
        if p[0] == 'SCEN':
            scen = ' '.join(p[1:])
            res[scen] = {}
        elif p[0] == 'FIX':
            if scen is None or len(p) < 8:
                bd.fail('%s:%d FIX mal formado en segunda pasada' % (fp, nl))
            try:
                res[scen][float(p[1])] = (float(p[5]), float(p[6]), float(p[7]))
            except ValueError:
                bd.fail('%s:%d verdad de posicion no numerica' % (fp, nl))
    return res


def residuals_true(fx, anchors, tpos):
    # Residuo en espacio de MEDIDA frente a la posicion de verdad:
    # r_true = distancia medida - distancia geometrica real = bias_total + ruido.
    R = []
    for t, raw, d in fx:
        tp = tpos.get(t)
        if tp is None:
            bd.fail('FIX en t=%s sin posicion de verdad' % t)
        r = np.full(6, np.nan)
        for i, dv in d.items():
            n = np.linalg.norm(np.array(tp) - anchors[i])
            if n < 1e-9 or dv <= 0:
                bd.fail('geometria nula o distancia no positiva (verdad)')
            r[i] = dv - n
        R.append(r)
    return np.array(R)


def z_correction(R_corr, U):
    # Correccion linealizada de posicion al restar un bias estimado de las medidas:
    # delta = argmin ||U delta - b||; se RESTA delta_z al error crudo por fix.
    # Es un proxy linealizado, no reejecucion del solver ni correccion de runtime.
    dz = np.zeros(len(R_corr))
    for k in range(len(R_corr)):
        ok = ~np.isnan(R_corr[k])
        if ok.sum() >= 4:
            d, *_ = np.linalg.lstsq(U[k][ok], R_corr[k][ok], rcond=None)
            dz[k] = d[2]
    return dz


def truth_matrix(fx, truth):
    n = len(fx)
    B = np.full((n, 6), np.nan)
    for k, (t, raw, d) in enumerate(fx):
        for i in d:
            B[k][i] = b_true(truth[i], t / 1000.0)
    return B


def cell_of(fp, amps, periods):
    m = re.search(r'_a([\d.]+)_P(\d+)_s(\d+)\.txt$', fp)
    if not m:
        bd.fail('nombre fuera de patron _a<amp>_P<periodo>_s<semilla>.txt: %s' % fp)
    a, P, seed = float(m.group(1)), int(m.group(2)), int(m.group(3))
    if a not in amps or P not in periods:
        bd.fail('celda (%g, %d) fuera de --amps/--periods: %s' % (a, P, fp))
    return a, P, seed


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--verify':
        if len(sys.argv) != 4:
            sys.stderr.write('uso: bias_tv_diag.py --verify TABLA HOLDOUT\n')
            sys.exit(2)
        bd.verify_outputs(sys.argv[2:4])
        return
    ap = argparse.ArgumentParser(description='Diagnostico de deriva lenta de bias por ancla (solo emu).')
    ap.add_argument('--inputs', required=True, help='glob de volcados, p.ej. "cell_*.txt"')
    ap.add_argument('--truth', required=True, help='glob de sidecars de verdad, uno por volcado')
    ap.add_argument('--out-tabla', required=True)
    ap.add_argument('--out-holdout', required=True)
    ap.add_argument('--amps', default='0,0.05,0.1,0.15')
    ap.add_argument('--periods', default='40,60,80')
    ap.add_argument('--semillas-train', default='0,100')
    ap.add_argument('--semillas-test', default='200,300')
    a = ap.parse_args()
    try:
        amps = sorted(float(x) for x in a.amps.split(','))
        periods = sorted(int(x) for x in a.periods.split(','))
        tr_seeds = sorted(int(x) for x in a.semillas_train.split(','))
        te_seeds = sorted(int(x) for x in a.semillas_test.split(','))
    except ValueError:
        bd.fail('parametros no numericos')
    if any(s < 0 or s > 100000 for s in tr_seeds + te_seeds):
        bd.fail('semilla fuera de 0..100000')
    if not amps or not periods or not tr_seeds or not te_seeds or any(not math.isfinite(v) or v < 0 for v in amps) or any(v <= 0 for v in periods):
        bd.fail('listas de parametros invalidas')
    if any(len(x) != len(set(x)) for x in (amps, periods, tr_seeds, te_seeds)):
        bd.fail('parametros duplicados')
    if set(tr_seeds) & set(te_seeds):
        bd.fail('semillas train y test no disjuntas')

    files = sorted(glob.glob(a.inputs))
    if not files:
        bd.fail('glob de volcados vacio: %s' % a.inputs)
    paths = [os.path.realpath(a.out_tabla), os.path.realpath(a.out_holdout)]
    if any(os.path.realpath(fp) in paths for fp in files):
        bd.fail('las salidas no pueden estar dentro del glob de entrada')

    dumps, truths = {}, {}
    for fp in files:
        key = cell_of(fp, amps, periods)
        if key in dumps:
            bd.fail('celda de volcado duplicada')
        dumps[key] = fp
    for fp in sorted(glob.glob(a.truth)):
        key = cell_of(fp, amps, periods)
        if key in truths:
            bd.fail('celda de verdad duplicada')
        truths[key] = fp
    if len(set(paths + [paths[0] + '.manifest'])) != 3 or any(os.path.realpath(fp) in paths + [paths[0] + '.manifest'] for fp in files + list(truths.values())):
        bd.fail('colision de salidas/manifest/entradas')
    if set(dumps) != set(truths):
        bd.fail('volcados y sidecars no cubren las mismas celdas: %d vs %d' % (len(dumps), len(truths)))
    esperadas = {(x, y, s) for x in amps for y in periods for s in tr_seeds + te_seeds}
    if set(dumps) != esperadas:
        bd.fail('celdas incompletas: faltan %d de %d' % (len(esperadas - set(dumps)), len(esperadas)))

    # datos por celda: (amp, P, seed, scen) -> metricas + residuos + verdad
    cells = {}
    for (amp, P, seed), fp in sorted(dumps.items()):
        hdr, truth_all = load_truth(truths[(amp, P, seed)])
        if hdr != (amp, float(P)):
            bd.fail('cabecera de verdad %s no coincide con la celda (%g, %d): %s'
                    % (hdr, amp, P, fp))
        anchors, scens = bd.load(fp)
        if anchors is None or not np.isfinite(anchors).all() or np.abs(anchors).max() > 50:
            bd.fail('%s: anclas incompletas' % fp)
        tpos = load_truth_pos(fp)
        for scen in scens:
            nm = scen['name'].replace(' AFTER', '')
            if 'AFTER' not in scen['name'] or nm not in SCENS:
                continue
            fx = bd.prep(scen)
            if fx is None:
                bd.fail('%s: %s sin fixes AFTER validos' % (fp, scen['name']))
            if scen['name'] not in truth_all:
                bd.fail('%s: escenario %s sin seccion en el sidecar de verdad' % (fp, scen['name']))
            truth = truth_all[scen['name']]
            for i in range(6):
                if not truth[i]:
                    bd.fail('%s: %s ancla %d sin muestras de verdad' % (fp, scen['name'], i))
            R, U = bd.residuals(fx, anchors)
            bd.check_scenario(nm, R, fp)
            bd.sensitivity(R, U)  # guard de condicionamiento (#144)
            B = truth_matrix(fx, truth)
            if np.all(np.isnan(B)):
                bd.fail('%s: %s verdad toda NaN' % (fp, scen['name']))
            # Transferencia descriptiva en espacio de medida, no identidad.
            Rt = residuals_true(fx, anchors, tpos[scen['name']])
            ok = ~np.isnan(Rt)
            if not np.all(ok == ~np.isnan(B)):
                bd.fail('cobertura de verdad distinta de la de medidas en %s' % scen['name'])
            # Transferencia DS-TWR medida [SIM]: deriva en ambos sentidos,
            # bias estatico previo solo tag->ancla; el ranging no es la muestra
            # instantanea del sidecar. Se mide la pendiente, no se fuerza a 1.
            z_err = np.array([f[1][2] - tpos[scen['name']][f[0]][2] for f in fx])
            mr, mb = np.nanmedian(Rt, axis=0), np.nanmedian(B, axis=0)
            slope, nse = np.full(6, np.nan), np.full(6, np.nan)
            for i in range(6):
                ok = ~np.isnan(Rt[:, i])
                if ok.sum() < 10:
                    bd.fail('%s: %s ancla %d con %d medidas' % (fp, scen['name'], i, ok.sum()))
                if np.nanstd(B[:, i]) < 1e-12:
                    # amp=0: no hay variacion temporal para estimar pendiente.
                    nse[i] = float(np.nanstd(Rt[ok, i] - B[ok, i]))
                    continue
                slope[i] = float(np.polyfit(B[ok, i], Rt[ok, i], 1)[0])
                nse[i] = float(np.nanstd(Rt[ok, i] - slope[i] * B[ok, i]))
            cells[(amp, P, seed, nm)] = dict(
                corr_a=float(np.corrcoef(mr, mb)[0, 1]),
                slope=slope, nse=nse,
                z_none=z_err, R=R, U=U)

    # tabla por (amp, periodo, escenario): transferencia + proxy en holdout
    out = ['# tabla bias_tv_diag [SIMULADO]: verdad EXPORTADA por el emulador (sin formula duplicada)',
           '# corr_a: correlacion descriptiva, NO prueba de identidad ni fidelidad real.',
           '# pend_min/max: transferencia DS-TWR medida por ancla (',
           '#   deriva simetrica en ambas direcciones + bias estatico previo asimetrico).',
           '# ruido_max: max std por ancla del residuo tras quitar la transferencia',
           '# z_rmse_*: proxy linealizado del error z CRUDO (m) en semillas TEST; none = sin correccion;',
           '#   static = batch #137 entrenado en train; causal = EWMA predict-then-update',
           '# amp_m  P_s escenario    corr_a pend_min pend_max ruido_max z_none  z_static z_causal']
    hold = ['# holdout bias_tv_diag [SIMULADO] (train %s, test %s, disjuntas)'
            % (a.semillas_train, a.semillas_test),
            '# amp_m  P_s escenario    semilla  corr_a  z_none  z_static z_causal']
    for amp in amps:
        for P in periods:
            for nm in SCENS:
                tr, te = [], []
                for s0 in tr_seeds + te_seeds:
                    c = cells.get((amp, P, s0, nm))
                    if c is None:
                        bd.fail('celda ausente: amp=%g P=%d semilla=%d escenario=%s' % (amp, P, s0, nm))
                    (tr if s0 in tr_seeds else te).append(c)
                btr = np.mean([bd.est_batch(c['R'], c['U']) for c in tr], axis=0)

                def z_rmse(c, b):
                    return float(np.sqrt(np.mean((c['z_none'] - z_correction(np.where(np.isnan(c['R']), np.nan, np.broadcast_to(b, c['R'].shape)), c['U'])) ** 2)))
                zn = [float(np.sqrt(np.mean(c['z_none'] ** 2))) for c in te]
                zs = [z_rmse(c, btr) for c in te]
                zc = []
                for c in te:
                    # causal: EWMA predict-then-update, correccion por fix
                    b = np.zeros(6); cnt = np.zeros(6, dtype=int); zc2 = np.zeros(len(c['R']))
                    for k in range(len(c['R'])):
                        r = c['R'][k]; okm = ~np.isnan(r)
                        rr = r.copy(); rr[okm] -= np.nanmean(r)
                        dz = z_correction(np.where(okm, b, np.nan)[None, :], c['U'][k:k + 1])
                        zc2[k] = c['z_none'][k] - dz[0]
                        for i in np.where(okm)[0]:
                            b[i] = (1 - 0.02) * b[i] + 0.02 * rr[i] if cnt[i] else rr[i]
                            cnt[i] += 1
                    zc.append(float(np.sqrt(np.mean(zc2 ** 2))))
                slope = np.array([c['slope'] for c in tr + te])
                nse = np.mean([c['nse'] for c in tr + te], axis=0)
                smin, smax = (np.nan, np.nan) if np.isnan(slope).all() else (np.nanmin(slope), np.nanmax(slope))
                out.append('%.2f %4d %-12s %6.3f %8s %8s %7.4f %7.4f %7.4f %7.4f' % (
                    amp, P, nm,
                    sum(c['corr_a'] for c in tr + te) / len(tr + te),
                    '-' if np.isnan(smin) else '%.4f' % smin,
                    '-' if np.isnan(smax) else '%.4f' % smax,
                    nse.max(),
                    sum(zn) / len(te), sum(zs) / len(te), sum(zc) / len(te)))
                for s, c, a1, a2, a3 in zip(te_seeds, te, zn, zs, zc):
                    hold.append('%.2f %4d %-12s s%-7d %6.3f %7.4f %7.4f %7.4f' % (
                        amp, P, nm, s, c['corr_a'], a1, a2, a3))
    bd.write_outputs(['\n'.join(out) + '\n', '\n'.join(hold) + '\n'],
                     [a.out_tabla, a.out_holdout])
    print('OK: %d volcados x %d escenarios; par publicado con manifest (verificar con --verify)'
          % (len(dumps), len(SCENS)))


if __name__ == '__main__':
    main()
