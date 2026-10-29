#!/usr/bin/env python3
"""Evaluacion sobre CSI-Bench (Kaggle: guozhenjennzhu/csi-bench, CC BY-NC-ND 4.0).

Tareas evaluadas con datos reales:
  - BreathingDetection: presencia de respiracion (act_sleep vs act_empty)
  - FallDetection: caida vs no-caida (17 usuarios, 6 entornos)

Metodo: features genericos por sesion (perfil de varianza por subportadora,
ratios de bandas espectrales en frecuencia normalizada - fs desconocida -,
estadisticos de movimiento coherente) + RandomForest. Mismo enfoque que en
tests/ml_fall.py para WiFall, para comparabilidad cruzada.

Uso:
  python tests/csi_csibench.py --dir DIR_H5 --task {breathing,fall}
Los .h5 deben renombrarse como <actividad>_<usuario>_<idx>.h5
(actividad: sleep/empty o Fall/Nonfall).
"""
import argparse, os, re
import numpy as np
import h5py
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import balanced_accuracy_score, accuracy_score, confusion_matrix


def feats(a):
    """a: (n_subportadoras, T). Devuelve vector de 15 features."""
    x = a - a.mean(axis=1, keepdims=True)
    v = x.var(axis=1)
    X = np.abs(np.fft.rfft(x, axis=1)) ** 2
    S = X.mean(axis=0)
    S = S / (S.sum() + 1e-12)
    nb = S.shape[0]

    def band(lo, hi):
        return S[int(lo * nb):max(int(hi * nb), int(lo * nb) + 1)].sum()

    b = [band(0, .02), band(.02, .07), band(.07, .15),
         band(.15, .3), band(.3, .5), band(.5, 1.0)]
    Sp = S.copy(); Sp[0] = 0
    pk = np.argmax(Sp) / nb
    prom = Sp.max() / (Sp.mean() + 1e-12)
    coh = np.abs(a.mean(axis=0))
    return np.array([v.mean(), v.std(), v.max(), np.median(v),
                     coh.var(), coh.std() / (coh.mean() + 1e-12),
                     *b, pk, prom, np.log1p(v.max() / (v.mean() + 1e-12))])


def load(dir_h5, task):
    pat = {'breathing': r'(sleep|empty)_U(\d+)_\d+\.h5',
           'fall': r'(Fall|Nonfall)_(U\d+)_\d+\.h5'}[task]
    X, y, u = [], [], []
    for f in sorted(os.listdir(dir_h5)):
        m = re.match(pat, f)
        if not m:
            continue
        with h5py.File(os.path.join(dir_h5, f)) as h:
            key = list(h.keys())[0]
            a = h[key][:, :, 0] if h[key].ndim == 3 else h[key][:]
        X.append(feats(a))
        pos = 'sleep' if task == 'breathing' else 'Fall'
        y.append(1 if m.group(1) == pos else 0)
        u.append('U' + m.group(2) if task == 'breathing' else m.group(2))
    if task == 'breathing':
        u = ['U' + m.group(2) for f in sorted(os.listdir(dir_h5))
             for m in [re.match(pat, f)] if m]
    return np.array(X), np.array(y), np.array(u)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--task', choices=['breathing', 'fall'], required=True)
    a = ap.parse_args()
    X, y, u = load(a.dir, a.task)
    print('n=%d pos=%d neg=%d usuarios=%d' % (len(y), y.sum(), (1 - y).sum(), len(set(u))))
    rf = RandomForestClassifier(n_estimators=300, class_weight='balanced',
                                random_state=0, n_jobs=-1)
    skf = StratifiedKFold(5, shuffle=True, random_state=0)
    accs, baccs = [], []
    for tr, te in skf.split(X, y):
        rf.fit(X[tr], y[tr])
        p = rf.predict(X[te])
        accs.append(accuracy_score(y[te], p))
        baccs.append(balanced_accuracy_score(y[te], p))
    print('CV5 acc %.3f bal %.3f' % (np.mean(accs), np.mean(baccs)))
    bals, sens, specs = [], [], []
    for usr in sorted(set(u)):
        te = u == usr; tr = ~te
        if y[te].sum() < 3 or (1 - y[te]).sum() < 3:
            continue
        rf.fit(X[tr], y[tr])
        p = rf.predict(X[te])
        c = confusion_matrix(y[te], p, labels=[1, 0])
        bals.append(balanced_accuracy_score(y[te], p))
        sens.append(c[0, 0] / c[0].sum()); specs.append(c[1, 1] / c[1].sum())
    if bals:
        print('LOSO bal %.3f sens %.3f spec %.3f (%d usuarios)'
              % (np.mean(bals), np.mean(sens), np.mean(specs), len(bals)))


if __name__ == '__main__':
    main()
