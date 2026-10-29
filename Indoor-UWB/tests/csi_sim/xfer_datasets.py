import sys, glob, csv, numpy as np
sys.path.insert(0,'/tmp'); from ntufi_eval import feats
from sklearn.ensemble import RandomForestClassifier
from test_real_wifall import load as wf_load
def wifall_ds():
    X,y=[],[]
    for label in ['fall','stand','sit','walk','Jump']:
        for fp in sorted(glob.glob(f'/tmp/WiFall/WiFall/*/{label}/*.csv')):
            A,t=wf_load(fp); fs=1.0/(np.median(np.diff(t))/1e6)
            X.append(feats(A,fs=fs)); y.append(1 if label=='fall' else 0)
    return np.array(X),np.array(y)
Xw,yw=wifall_ds()
Xn_tr=np.load('/tmp/ntufi_Xtr.npy'); yn_tr=np.load('/tmp/ntufi_ytr.npy')
Xn_te=np.load('/tmp/ntufi_Xte.npy'); yn_te=np.load('/tmp/ntufi_yte.npy')
def ev(clf,Xt,yt):
    pr=clf.predict(Xt)
    tp=int(((pr==1)&(yt==1)).sum());fp=int(((pr==1)&(yt==0)).sum())
    fn=int(((pr==0)&(yt==1)).sum());tn=int(((pr==0)&(yt==0)).sum())
    s,e=tp/max(1,tp+fn),tn/max(1,tn+fp)
    return f"acc={(tp+tn)/len(yt):.3f} sens={s:.3f} espec={e:.3f} balanced={(s+e)/2:.3f}"
mk=lambda: RandomForestClassifier(n_estimators=300,random_state=0,n_jobs=4,class_weight='balanced_subsample')
c=mk().fit(Xw,yw);  print("WiFall->NTU-Fi  :", ev(c,Xn_te,yn_te))
c=mk().fit(Xn_tr,yn_tr); print("NTU-Fi->WiFall  :", ev(c,Xw,yw))
# WiFall LOSO con las nuevas features comunes (referencia misma-feature)
P=np.array([fp.split('/')[-3] for fp in sorted(glob.glob('/tmp/WiFall/WiFall/*/fall/*.csv'))])
