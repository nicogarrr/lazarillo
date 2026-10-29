import glob
import numpy as np
from test_real_wifall import load
import os
base=os.environ.get('WIFALL_DIR', '/tmp/WiFall/WiFall')
X, y, group = [], [], []
for label in ['fall','stand','sit','walk','Jump']:
    for fp in glob.glob(f'{base}/*/{label}/*.csv'):
        A,t = load(fp)
        v_sc = A.var(axis=0)                      # 52 varianzas por subportadora
        X.append(np.log10(v_sc+1e-9))
        y.append(1 if label=='fall' else 0)
        group.append(fp.split('/')[-3])
X, y, group = np.array(X), np.array(y), np.array(group)
mu, sd = X.mean(0), X.std(0)+1e-9
tp=fp_=fn=tn=0
for p in set(group):
    tr, te = group!=p, group==p
    Ztr, Zte = (X[tr]-mu)/sd, (X[te]-mu)/sd
    d = ((Zte[:,None,:]-Ztr[None,:,:])**2).sum(2)
    pred = (y[tr][np.argsort(d,1)[:,:5]].mean(1)>=0.5).astype(int)
    for pr, gt in zip(pred, y[te]):
        tp += pr==1 and gt==1; fp_ += pr==1 and gt==0; fn += pr==0 and gt==1; tn += pr==0 and gt==0
n=len(X)
print(f"var-profile kNN LOSO acc={(tp+tn)/n:.3f} sens={tp/(tp+fn):.3f} espec={tn/(tn+fp_):.3f}")
# random split (misma persona en train/test: cota optimista)
rng=np.random.RandomState(0); idx=rng.permutation(n)
tr,te=idx[:int(.8*n)],idx[int(.8*n):]
d=((X[te][:,None,:]-X[tr][None,:,:])**2).sum(1)
pred=(y[tr][np.argsort(d,1)[:,:5]].mean(1)>=.5).astype(int)
acc=(pred==y[te]).mean()
print(f"var-profile kNN random-split acc={acc:.3f}")
