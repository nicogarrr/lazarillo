import glob, numpy as np, scipy.io as sio, sys
sys.path.insert(0,'/tmp'); from ntufi_eval import feats
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score, StratifiedKFold
X, y = [], []
for d in sorted(glob.glob('/tmp/sensefi/NTU-Fi-HumanID/test_amp/*')):
    pid = d.split('/')[-1]
    for fp in sorted(glob.glob(d+'/*.mat')):
        A = sio.loadmat(fp)['CSIamp']
        A = A.reshape(3,114,A.shape[1]).mean(0).T
        X.append(feats(A, fs=200.0)); y.append(pid)
X, y = np.array(X), np.array(y)
print(f"muestras={len(X)} personas={len(set(y))}")
clf = RandomForestClassifier(n_estimators=300, random_state=0, n_jobs=4)
cv = StratifiedKFold(5, shuffle=True, random_state=0)
sc = cross_val_score(clf, X, y, cv=cv, n_jobs=1)
print(f"person-ID 14 clases (CV5 dentro de test): acc={sc.mean():.3f} +- {sc.std():.3f} (azar=0.071)")
