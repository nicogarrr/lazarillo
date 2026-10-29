#!/usr/bin/env python3
"""Transferencia CSI-Bench <-> WiFall (caida vs no-caida) [medido real].

Mismo enfoque que xfer_datasets.py (lote 28): features hardware-independientes
de csi_csibench.py (perfil espectral normalizado, sin fs) + RF 300 arboles.
CSI-Bench: /tmp/csibench/fall/<Fall|Nonfall>_UXX_i.h5 (submuestra 890 sesiones,
17 usuarios, todas las dificultades). WiFall: /tmp/WiFall/WiFall/*/<label>/*.csv.

Uso: python xfer_csibench.py
"""
import glob, os, re, sys
import numpy as np
import h5py
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # tests/
from csi_csibench import feats
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_real_wifall import load as wf_load
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import balanced_accuracy_score


def csibench_ds(dir_h5):
    X, y, u = [], [], []
    for f in sorted(os.listdir(dir_h5)):
        m = re.match(r'(Fall|Nonfall)_(U\d+)_\d+\.h5', f)
        if not m:
            continue
        with h5py.File(os.path.join(dir_h5, f)) as h:
            a = h[list(h.keys())[0]][:, :, 0]
        X.append(feats(a))
        y.append(1 if m.group(1) == 'Fall' else 0)
        u.append(m.group(2))
    return np.array(X), np.array(y), np.array(u)


def wifall_ds():
    X, y = [], []
    for label in ['fall', 'stand', 'sit', 'walk', 'Jump']:
        for fp in sorted(glob.glob(f'/tmp/WiFall/WiFall/*/{label}/*.csv')):
            A, t = wf_load(fp)
            X.append(feats(A.T))  # (n_sc, T) como espera feats()
            y.append(1 if label == 'fall' else 0)
    return np.array(X), np.array(y)


def ev(clf, Xt, yt):
    pr = clf.predict(Xt)
    tp = int(((pr == 1) & (yt == 1)).sum()); fp = int(((pr == 1) & (yt == 0)).sum())
    fn = int(((pr == 0) & (yt == 1)).sum()); tn = int(((pr == 0) & (yt == 0)).sum())
    s, e = tp / max(1, tp + fn), tn / max(1, tn + fp)
    return f"acc={(tp+tn)/len(yt):.3f} sens={s:.3f} espec={e:.3f} balanced={(s+e)/2:.3f}"


Xc, yc, uc = csibench_ds('/tmp/csibench/fall')
print(f"CSI-Bench: n={len(yc)} fall={yc.sum()} usuarios={len(set(uc))}")
Xw, yw = wifall_ds()
print(f"WiFall:    n={len(yw)} fall={yw.sum()}")
mk = lambda: RandomForestClassifier(n_estimators=300, random_state=0, n_jobs=4,
                                    class_weight='balanced_subsample')
# referencia intra-dataset (CV5) con las MISMAS features para comparabilidad
for name, X, y in [('CSI-Bench', Xc, yc), ('WiFall', Xw, yw)]:
    bals = []
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=0).split(X, y):
        bals.append(balanced_accuracy_score(y[te], mk().fit(X[tr], y[tr]).predict(X[te])))
    print(f"{name} intra CV5 balanced: {np.mean(bals):.3f}")
# transferencia cruzada
print("CSI-Bench->WiFall:", ev(mk().fit(Xc, yc), Xw, yw))
print("WiFall->CSI-Bench:", ev(mk().fit(Xw, yw), Xc, yc))
