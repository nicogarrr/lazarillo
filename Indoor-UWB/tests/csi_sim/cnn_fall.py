import numpy as np, torch, torch.nn as nn, sys, json, os
d='/tmp/KNN-MMD'
M=np.load(d+'/magnitude.npy')[:,::2,:]          # (1857,50,52)
A=np.load(d+'/action.npy'); P=np.load(d+'/people.npy')
y=(A==1).astype(np.float32)
M[M<0]=0; X=np.log10(M+1e-6); X=(X-X.mean(axis=(1,2),keepdims=True)) # normaliza por ventana
X=torch.tensor(X,dtype=torch.float32).unsqueeze(1)         # (n,1,50,52)
yt=torch.tensor(y)
class Net(nn.Module):
    def __init__(s):
        super().__init__()
        s.f=nn.Sequential(nn.Conv2d(1,8,5),nn.ReLU(),nn.MaxPool2d(2),
                          nn.Conv2d(8,16,3),nn.ReLU(),nn.MaxPool2d(2),
                          nn.Flatten(),nn.Linear(16*10*11,64),nn.ReLU(),nn.Linear(64,1))
    def forward(s,x): return s.f(x).squeeze(1)
def run_fold(p):
    tr,te=P!=p,P==p
    torch.manual_seed(0)
    net=Net(); opt=torch.optim.Adam(net.parameters(),lr=1e-3)
    pw=torch.tensor([(y[tr]==0).sum()/max(1,(y[tr]==1).sum())])
    lossf=nn.BCEWithLogitsLoss(pos_weight=pw)
    Xt,yt_=X[tr],yt[tr]
    for ep in range(12):
        perm=torch.randperm(len(Xt))
        for i in range(0,len(Xt),64):
            idx=perm[i:i+64]
            opt.zero_grad(); loss=lossf(net(Xt[idx]),yt_[idx]); loss.backward(); opt.step()
    with torch.no_grad(): pr=(net(X[te])>0).float().numpy()
    g=y[te]
    tp=float(((pr==1)&(g==1)).sum()); fp=float(((pr==1)&(g==0)).sum())
    fn=float(((pr==0)&(g==1)).sum()); tn=float(((pr==0)&(g==0)).sum())
    return dict(p=int(p),acc=float((pr==g).mean()),tp=tp,fp=fp,fn=fn,tn=tn)
out=[]
f0,f1=int(sys.argv[1]),int(sys.argv[2])
for p in range(f0,f1): out.append(run_fold(p))
path='/tmp/cnn_folds.json'
prev=json.load(open(path)) if os.path.exists(path) else []
json.dump(prev+out,open(path,'w'))
for r in out: print(r)
