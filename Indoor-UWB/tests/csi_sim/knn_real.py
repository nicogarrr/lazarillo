import glob
import numpy as np
from test_real_wifall import load, motion_series_coherent
import os
base=os.environ.get('WIFALL_DIR', '/tmp/WiFall/WiFall')
X, y, group = [], [], []
for label in ['fall','stand','sit','walk','Jump']:
    for fp in glob.glob(f'{base}/*/{label}/*.csv'):
        person = fp.split('/')[-3]
        A,t = load(fp)
        fs = 1.0/(np.median(np.diff(t))/1e6)
        v = motion_series_coherent(A, fs, 0.4)
        i = np.argmax(v)
        mcoh = A.mean(axis=1)
        w = mcoh[max(0,i-int(0.5*fs)):min(len(mcoh),i+int(0.5*fs))]
        if len(w) < 20: continue
        f = np.fft.rfftfreq(len(w), d=1.0/fs)
        S = np.abs(np.fft.rfft((w-w.mean())*np.hanning(len(w))))**2
        fr = S[(f>=4)&(f<=24)].sum()/(S[(f>=0.3)&(f<2)].sum()+1e-18)
        # features: spike, dopp, post-calma, var total, energia bandas
        X.append([v.max()/np.median(v), fr, np.median(v[min(len(v)-1,i+int(1.2*fs)):])/np.median(v),
                  np.log10(A.var(axis=0).mean()+1e-9), np.log10(v.mean()+1e-9)])
        y.append(1 if label=='fall' else 0)
        group.append(person)
X, y, group = np.array(X), np.array(y), np.array(group)
print(f"muestras={len(X)} falls={y.sum()} personas={len(set(group))}")
# k-NN LOSO (leave-one-subject-out): generaliza a persona nueva
mu, sd = X.mean(0), X.std(0)+1e-9
correct = 0; tp=fp_=fn=tn=0
for p in set(group):
    tr, te = group!=p, group==p
    Ztr, Zte = (X[tr]-mu)/sd, (X[te]-mu)/sd
    d = ((Zte[:,None,:]-Ztr[None,:,:])**2).sum(2)
    knn = y[tr][np.argsort(d,1)[:,:5]]
    pred = (knn.mean(1) >= 0.5).astype(int)
    for pr, gt in zip(pred, y[te]):
        correct += pr==gt
        tp += pr==1 and gt==1; fp_ += pr==1 and gt==0
        fn += pr==0 and gt==1; tn += pr==0 and gt==0
n=len(X)
print(f"kNN-5 LOSO accuracy={correct/n:.3f}  sens(fall)={tp/(tp+fn):.3f} espec={tn/(tn+fp_):.3f}")
