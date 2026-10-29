"""Modulo ML ligero deteccion de caidas CSI (validacion LOSO sobre WiFall real).
Inspirado en KNN-MMD (sin licencia: NO copiado) y ESP32-CSI-Tool (MIT).
Clasificador: RandomForest (sklearn). Unidad honesta: archivo completo (~3 s)."""
import csv, glob, os
import numpy as np

def load_file(path):
    amps, ts = [], []
    with open(path) as f:
        for row in csv.DictReader(f):
            d = eval(row['data'])
            re_, im_ = np.array(d[0::2]), np.array(d[1::2])
            amps.append(np.sqrt(re_**2 + im_**2))
            ts.append(int(row['local_timestamp']))
    return np.array(amps), np.array(ts)

def file_features(A, fs):
    mcoh = A.mean(axis=1)                          # serie coherente
    v_sc = A.var(axis=0)                           # 52 varianzas
    w = max(1, int(0.4*fs)); k = np.ones(w)/w
    mu = np.convolve(mcoh, k, 'valid'); mu2 = np.convolve(mcoh*mcoh, k, 'valid')
    v = np.maximum(mu2-mu*mu, 0.0)                 # movimiento coherente
    i = int(np.argmax(v))
    win = mcoh[max(0,i-int(0.5*fs)):min(len(mcoh),i+int(0.5*fs))]
    f = np.fft.rfftfreq(len(win), d=1.0/fs)
    S = np.abs(np.fft.rfft((win-win.mean())*np.hanning(len(win))))**2
    dopp = S[(f>=4)&(f<=24)].sum()/(S[(f>=0.3)&(f<2)].sum()+1e-18)
    post = np.median(v[min(len(v)-1,i+int(1.2*fs)):])/(np.median(v)+1e-18)
    smax = v.max()/(np.median(v)+1e-18)
    # bandas espectrales globales
    Sg = np.abs(np.fft.rfft((mcoh-mcoh.mean())*np.hanning(len(mcoh))))**2
    fg = np.fft.rfftfreq(len(mcoh), d=1.0/fs)
    bands = [np.log10(Sg[(fg>=lo)&(fg<hi)].sum()+1e-9) for lo,hi in [(0.3,2),(2,4),(4,24)]]
    return np.concatenate([np.log10(v_sc+1e-9), [smax, dopp, post, *bands]])

def build_dataset(base):
    X, y, P = [], [], []
    labels = {'Jump':0,'fall':1,'sit':2,'stand':3,'walk':4}
    for label, lid in labels.items():
        for fp in glob.glob(f'{base}/*/{label}/*.csv'):
            A, t = load_file(fp)
            fs = 1.0/(np.median(np.diff(t))/1e6)
            X.append(file_features(A, fs)); y.append(lid)
            P.append(fp.split('/')[-3])
    return np.array(X), np.array(y), np.array(P)

def loso_eval(X, y, P, binary=False):
    from sklearn.ensemble import RandomForestClassifier
    if binary: y = (y==1).astype(int)
    accs = []; tp=fp=fn=tn=0
    for p in np.unique(P):
        tr, te = P!=p, P==p
        clf = RandomForestClassifier(n_estimators=300, random_state=0, n_jobs=4,
                                     class_weight='balanced_subsample')
        clf.fit(X[tr], y[tr]); pr = clf.predict(X[te])
        accs.append((pr==y[te]).mean())
        if binary:
            tp+=int(((pr==1)&(y[te]==1)).sum()); fp+=int(((pr==1)&(y[te]==0)).sum())
            fn+=int(((pr==0)&(y[te]==1)).sum()); tn+=int(((pr==0)&(y[te]==0)).sum())
    r = {'acc': float(np.mean(accs))}
    if binary: r.update(sens=tp/max(1,tp+fn), espec=tn/max(1,tn+fp))
    return r

if __name__ == '__main__':
    base = os.environ.get('WIFALL_DIR', '/tmp/WiFall/WiFall')
    X, y, P = build_dataset(base)
    print(f"archivos={len(X)} personas={len(set(P))}")
    print("binario fall-vs-rest:", loso_eval(X, y, P, binary=True))
    print("5 clases:", loso_eval(X, y, P))
