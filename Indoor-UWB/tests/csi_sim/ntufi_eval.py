import glob, numpy as np, scipy.io as sio
from sklearn.ensemble import RandomForestClassifier

def load_mat(fp):
    A = sio.loadmat(fp)['CSIamp']            # (342,2000) = 3 ant x 114 SC
    A = A.reshape(3, 114, A.shape[1]).mean(0).T  # (2000,114) media antenas
    return A

def feats(A, fs=200.0, nsc=64):
    v_sc = A.var(axis=0)
    # remuestrea el perfil SC a nsc bins (independiente del hardware)
    xi = np.linspace(0, len(v_sc)-1, nsc)
    v_r = np.interp(xi, np.arange(len(v_sc)), v_sc)
    mcoh = A.mean(axis=1)
    w = int(0.4*fs); k = np.ones(w)/w
    mu = np.convolve(mcoh,k,'valid'); mu2 = np.convolve(mcoh*mcoh,k,'valid')
    v = np.maximum(mu2-mu*mu, 0.0)
    i = int(np.argmax(v))
    win = mcoh[max(0,i-int(0.5*fs)):min(len(mcoh),i+int(0.5*fs))]
    f = np.fft.rfftfreq(len(win), d=1.0/fs)
    S = np.abs(np.fft.rfft((win-win.mean())*np.hanning(len(win))))**2
    dopp = S[(f>=4)&(f<=24)].sum()/(S[(f>=0.3)&(f<2)].sum()+1e-18)
    post = np.median(v[min(len(v)-1,i+int(1.2*fs)):])/(np.median(v)+1e-18)
    smax = v.max()/(np.median(v)+1e-18)
    Sg = np.abs(np.fft.rfft((mcoh-mcoh.mean())*np.hanning(len(mcoh))))**2
    fg = np.fft.rfftfreq(len(mcoh), d=1.0/fs)
    bands = [np.log10(Sg[(fg>=lo)&(fg<hi)].sum()+1e-9) for lo,hi in [(0.3,2),(2,4),(4,24)]]
    return np.concatenate([np.log10(v_r+1e-9), [smax, dopp, post, *bands]])

def dataset(base):
    X, y = [], []
    for act in ['box','circle','clean','fall','run','walk']:
        for fp in sorted(glob.glob(f'{base}/{act}/*.mat')):
            X.append(feats(load_mat(fp))); y.append(1 if act=='fall' else 0)
    return np.array(X), np.array(y)

Xtr, ytr = dataset('/tmp/sensefi/NTU-Fi_HAR/train_amp')
Xte, yte = dataset('/tmp/sensefi/NTU-Fi_HAR/test_amp')
clf = RandomForestClassifier(n_estimators=300, random_state=0, n_jobs=4, class_weight='balanced_subsample')
clf.fit(Xtr, ytr); pr = clf.predict(Xte)
tp=int(((pr==1)&(yte==1)).sum()); fp=int(((pr==1)&(yte==0)).sum())
fn=int(((pr==0)&(yte==1)).sum()); tn=int(((pr==0)&(yte==0)).sum())
s,e=tp/(tp+fn),tn/(tn+fp)
print(f"NTU-Fi ESP32 fall-vs-rest (split oficial): acc={(tp+tn)/len(yte):.3f} sens={s:.3f} espec={e:.3f} balanced={(s+e)/2:.3f} (n_test={len(yte)})")
np.save('/tmp/ntufi_Xtr.npy', Xtr); np.save('/tmp/ntufi_ytr.npy', ytr)
np.save('/tmp/ntufi_Xte.npy', Xte); np.save('/tmp/ntufi_yte.npy', yte)
