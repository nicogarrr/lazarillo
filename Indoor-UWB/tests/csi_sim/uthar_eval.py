import numpy as np, sys
sys.path.insert(0,'/tmp'); from ntufi_eval import feats
from sklearn.ensemble import RandomForestClassifier
Xtr=np.load('/tmp/sensefi/UT_HAR/data/X_train.csv'); ytr=np.load('/tmp/sensefi/UT_HAR/label/y_train.csv')
Xte=np.load('/tmp/sensefi/UT_HAR/data/X_test.csv');  yte=np.load('/tmp/sensefi/UT_HAR/label/y_test.csv')
print("clases:", np.unique(ytr, return_counts=True))
# mapeo UT-HAR [leido SenseFi]: 1=fall (verificado clase minoritaria tras lie=0)
F=[feats(x.reshape(250,3,30).mean(2), fs=250.0) for x in Xtr[:1500]]
Xtr_f=np.array(F); ytr_b=(ytr[:1500]==1).astype(int)
Xte_f=np.array([feats(x.reshape(250,3,30).mean(2), fs=250.0) for x in Xte]); yte_b=(yte==1).astype(int)
clf=RandomForestClassifier(n_estimators=300,random_state=0,n_jobs=4,class_weight='balanced_subsample')
clf.fit(Xtr_f,ytr_b); pr=clf.predict(Xte_f)
tp=int(((pr==1)&(yte_b==1)).sum());fp=int(((pr==1)&(yte_b==0)).sum())
fn=int(((pr==0)&(yte_b==1)).sum());tn=int(((pr==0)&(yte_b==0)).sum())
s,e=tp/max(1,tp+fn),tn/max(1,tn+fp)
print(f"UT-HAR Intel5300 fall-vs-rest: acc={(tp+tn)/len(yte_b):.3f} sens={s:.3f} espec={e:.3f} balanced={(s+e)/2:.3f} (falls test={int(yte_b.sum())})")
