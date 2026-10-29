# -*- coding: utf-8 -*-
"""anchor_autocal.py - autocalibracion de anclas por ranging ancla-ancla.

Escenarios: habitacion 6 anclas (sketch real), casa 12 anclas (anchor_house).
Cadena: distancias ancla-ancla [simulado: sigma medido CSV 0.06 m + bias por
ancla de los CSV reales +-0.10..0.45 m + NLOS paredes casa] -> MDS clasico ->
refinado LM robusto (Huber) con/sin estimacion de bias por ancla ->
alineado Procrustes a la verdad -> RMSE de posicion de ancla -> propagacion
al error del tag (WLSQ python mismo peso que firmware) vs anclas medidas a
mano +-0.05 / +-0.10 m.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

np.set_printoptions(suppress=True)

# ---------- escenarios ----------
ROOM6 = [(1.57,0.34,2.13),(3.71,2.10,2.49),(8.08,4.38,2.50),(1.57,5.06,0.26),(6.38,2.14,0.14),(5.35,5.11,2.50)]
try:
    from anchor_house import ANCHORS as HOUSE12, walls_between as house_walls
except Exception:
    HOUSE12 = None

SIGMA = 0.06            # [medido CSV] ruido de ranging tras quitar bias
BIAS_ANCHOR = [0.10,-0.45,0.22,-0.18,0.31,0.05, -0.12,0.28,-0.35,0.15,-0.08,0.40][:12]  # [medido CSV] orden de magnitud +-0.10..0.45

def pair_dists(A, sigma=SIGMA, biases=None, seed=1, wall_fn=None, reps=20):
    """Distancias ancla-ancla con ruido+bias (reps mediciones medias por par)."""
    rng = np.random.default_rng(seed); n=len(A)
    A=np.array(A,float); D=np.zeros((n,n)); M=np.zeros((n,n),bool); W=np.zeros((n,n))
    for i in range(n):
        for j in range(i+1,n):
            w = wall_fn(A[i][0],A[i][1],A[j][0],A[j][1]) if wall_fn else 0
            if wall_fn and rng.random() < 0.15*w:  # sin respuesta (pared)
                continue
            d = np.linalg.norm(A[i]-A[j])
            b = (biases[i]+biases[j]) if biases is not None else 0.0
            meas = d + b + w*(0.25) + rng.normal(0, sigma/np.sqrt(reps), reps).mean()
            D[i,j]=D[j,i]=meas; M[i,j]=M[j,i]=True; W[i,j]=W[j,i]=1.0/(1.0+w)  # pared -> menos confianza
    return D,M,W

def mds_init(D, M, dim=3):
    n=len(D); D2=np.where(M, D**2, np.nan)
    # completar huecos con la media (solo si faltan pocas)
    colmean=np.nanmean(D2,axis=1)
    inds=np.where(np.isnan(D2)); D2[inds]=np.take(colmean,inds[1])
    J=np.eye(n)-np.ones((n,n))/n
    B=-0.5*J@D2@J
    w,V=np.linalg.eigh(B)
    idx=np.argsort(w)[::-1][:dim]
    return V[:,idx]*np.sqrt(np.clip(w[idx],0,None))

def refine_multi(P0, D, M, W, estimate_bias=False, seed=1, starts=6):
    rng=np.random.default_rng(seed); best=None
    for k in range(starts):
        Pk=P0 if k==0 else P0+rng.normal(0,0.3,P0.shape)
        P,b=refine(Pk,D,M,W,estimate_bias=estimate_bias,seed=seed+k)
        pairs=[(i,j) for i in range(len(P)) for j in range(i+1,len(P)) if M[i,j]]
        c=sum((np.linalg.norm(P[i]-P[j])-(D[i,j]))**2 for i,j in pairs)
        if best is None or c<best[0]: best=(c,P,b)
    return best[1],best[2]

def refine(P0, D, M, W, estimate_bias=False, seed=1):
    n=len(P0); dim=P0.shape[1]
    pairs=[(i,j) for i in range(n) for j in range(i+1,n) if M[i,j]]
    def unpack(x):
        P=x[:n*dim].reshape(n,dim); b=x[n*dim:] if estimate_bias else None
        return P,b
    def resid(x):
        P,b=unpack(x); r=[]
        for i,j in pairs:
            d=np.linalg.norm(P[i]-P[j]); bb=(b[i]+b[j]) if b is not None else 0.0
            r.append(W[i,j]*(d+bb-D[i,j]))
        # gauge: ancla 0 fija en origen (dim eq), ancla 1 en eje x (dim-1), ancla 2 y>0..(dim-2)
        r += [10.0*P[0,k] for k in range(dim)]
        r += [10.0*P[1,k] for k in range(1,dim)]
        if dim>=3: r += [10.0*P[2,2]]
        if b is not None: r.append(10.0*np.mean(b))  # gauge del bias comun
        return np.array(r)
    x0=P0.ravel(); x0=np.concatenate([x0, np.zeros(n)]) if estimate_bias else x0
    sol=least_squares(resid, x0, loss='huber', f_scale=0.5, method='trf', max_nfev=4000)
    P,b=unpack(sol.x)
    return P,b

def procrustes_rmse(P, A):
    """Alinea P a A (rotacion+traslacion, sin escala) y devuelve RMSE por ancla."""
    A=np.array(A,float); P=np.array(P,float)
    ca,cp=A.mean(0),P.mean(0); A0,P0=A-ca,P-cp
    H=P0.T@A0; U,S,Vt=np.linalg.svd(H); R=U@Vt
    if np.linalg.det(R)<0: U[:,-1]*=-1; R=U@Vt
    Pa=P0@R+ca
    err=np.linalg.norm(Pa-A,axis=1)
    return Pa, err

def tag_error(A_true, A_used, sigma=SIGMA, seed=3, npts=25, cyc=40):
    """CEP95 del tag con anclas A_used vs A_true (WLSQ 1/d^2 como firmware)."""
    rng=np.random.default_rng(seed); A_true=np.array(A_true,float); A_used=np.array(A_used,float)
    lo=A_true.min(0); hi=A_true.max(0)
    pts=np.column_stack([rng.uniform(lo[0]+0.3,hi[0]-0.3,npts), rng.uniform(lo[1]+0.3,hi[1]-0.3,npts), np.full(npts,1.2)])
    errs=[]
    for p in pts:
        d=np.linalg.norm(A_true-p,axis=1)
        for _ in range(cyc):
            dm=d+rng.normal(0,sigma,len(d))
            # WLSQ 2 iteraciones, peso 1/(dd^2+0.1) con dd=max(d,2) (firmware post-lote14)
            x=p+rng.normal(0,0.5,3)
            for _ in range(8):
                du=np.linalg.norm(A_used-x,axis=1); dd=np.clip(du,2.0,None)
                w=1.0/(dd*dd+0.1); H=(x-A_used)/np.maximum(du,1e-6)[:,None]; r=dm-du
                Hw=H*np.sqrt(w[:,None]); rw=r*np.sqrt(w)
                try: dx=np.linalg.lstsq(Hw,rw,rcond=None)[0]
                except Exception: break
                x+=dx
                if np.linalg.norm(dx)<1e-4: break
            errs.append(np.linalg.norm(x[:2]-p[:2]))
    return float(np.percentile(errs,95))

def run_scenario(name, A, wall_fn=None, dim=3):
    A=np.array(A,float); n=len(A)
    print(f"\n=== {name} ({n} anclas, {dim}D) ===")
    print(f"{'config':38s} {'MDS RMSE':>9s} {'LM RMSE':>9s} {'LM+bias':>9s} {'tag CEP95 LM+bias':>17s}")
    for label, sigma, biases in [
        ("ideal sigma=0.06 sin bias", SIGMA, None),
        ("antena calibrada: bias residual +-0.05", SIGMA, np.array([0.03,-0.05,0.02,-0.04,0.05,-0.01, -0.02,0.04,-0.05,0.01,-0.03,0.05][:n])),
        ("real sigma=0.06 + bias CSV sin calibrar", SIGMA, np.array(BIAS_ANCHOR[:n])),
    ]:
        D,M,W=pair_dists(A,sigma,biases,seed=1,wall_fn=wall_fn)
        P0=mds_init(D,M,dim)
        _,e0=procrustes_rmse(P0,A)
        P1,_b=refine_multi(P0,D,M,W,estimate_bias=False)
        _,e1=procrustes_rmse(P1,A)
        P2,b2=refine_multi(P0,D,M,W,estimate_bias=True)
        Pa,e2=procrustes_rmse(P2,A)
        cep=tag_error(A,Pa)
        Pa1,_=procrustes_rmse(P1,A); cep1=tag_error(A,Pa1)
        print(f"{label:38s} {np.sqrt((e0**2).mean()):8.3f} {np.sqrt((e1**2).mean()):8.3f} {np.sqrt((e2**2).mean()):8.3f} {cep:16.3f}   (LM sin bias -> tag {cep1:.3f})")
    # referencia: anclas medidas a mano
    for h in (0.05,0.10):
        rng=np.random.default_rng(9)
        Ah=A+rng.normal(0,h,A.shape)
        cep=tag_error(A,Ah)
        print(f"{'mano +-%0.2f m'%h:38s} {'-':>9s} {h:9.3f} {'-':>9s} {cep:16.3f}")
    # z con anclas casi coplanares (todas a 2.2 m)
    Acop=A.copy(); Acop[:,2]=2.2
    D,M,W=pair_dists(Acop,SIGMA,None,seed=1,wall_fn=wall_fn)
    P0=mds_init(D,M,dim); P1,_=refine_multi(P0,D,M,W,estimate_bias=False)
    _,ez=procrustes_rmse(P1,Acop)
    print(f"coplanar (todas z=2.2): LM RMSE total={np.sqrt((ez**2).mean()):.3f}  RMSE_z={np.sqrt((np.linalg.norm((procrustes_rmse(P1,Acop)[0]-Acop)[:,2],axis=0)**2/len(A))):.3f}")

if False:
    run_scenario("HABITACION 6 anclas (sketch)", ROOM6)
    if HOUSE12:
        run_scenario("CASA 12 anclas, paredes", HOUSE12, wall_fn=house_walls)

# ---------- (3) estimacion de delays con geometria conocida (tipo ALADIn) ----------
def ols_delays(D, M, A):
    """b_i por minimos cuadrados: residuo_ij = ||pi-pj|| - d_ij = b_i + b_j."""
    n=len(A); pairs=[(i,j) for i in range(n) for j in range(i+1,n) if M[i,j]]
    Am=np.zeros((len(pairs),n)); r=np.zeros(len(pairs))
    for k,(i,j) in enumerate(pairs):
        Am[k,i]=Am[k,j]=1.0
        r[k]=D[i,j]-np.linalg.norm(np.array(A[i])-np.array(A[j]))
    b,res,_,_=np.linalg.lstsq(Am,r,rcond=None)
    b=b-np.mean(b)  # gauge: media 0 (el delay comun no es separable de un offset global de distancia)
    return b

def alternating_demo(name, A, wall_fn=None, hand=0.10, rounds=3, seed=5):
    """Cinta burda (+-hand) -> OLS delays -> corregir -> LM geometria -> iterar."""
    A=np.array(A,float); n=len(A); rng=np.random.default_rng(seed)
    b_true=np.array(BIAS_ANCHOR[:n]); b_true=b_true-b_true.mean()
    D,M,W=pair_dists(A,SIGMA,b_true,seed=2,wall_fn=wall_fn)
    # linea base ALADIn: geometria conocida EXACTA -> delays por OLS puro
    b0=ols_delays(D,M,A)
    print(f"  [base] geometria exacta: RMSE delays={np.sqrt(np.mean((b0-b_true)**2)):.4f} m (limite ruido sigma/sqrt(reps))")
    Ag=A+rng.normal(0,hand,A.shape)  # geometria a cinta
    print(f"\n--- {name}: cinta +-{hand} m -> alternancia delays/geometria ({rounds} rondas) ---")
    for it in range(rounds+1):
        b=ols_delays(D,M,Ag)
        err_b=np.sqrt(np.mean((b-b_true)**2))
        Dc=D.copy()
        for i in range(n):
            for j in range(i+1,n):
                if M[i,j]: Dc[i,j]=Dc[j,i]=D[i,j]-(b[i]+b[j])
        P0=mds_init(Dc,M,3); P,_=refine_multi(P0,Dc,M,W)
        Pa,e=procrustes_rmse(P,A)          # alineada a la verdad: SOLO para medir
        Ag,_=procrustes_rmse(P,Ag)         # alineada a la estimacion previa: realimentacion real
        cep=tag_error(A,Pa)
        print(f"  ronda {it}: RMSE delays={err_b:.3f} m  RMSE posiciones={np.sqrt((e**2).mean()):.3f} m  tag CEP95={cep:.3f}")

if __name__ == "__main__":
    alternating_demo("HABITACION 6 anclas", ROOM6)
    if HOUSE12:
        alternating_demo("CASA 12 anclas paredes", HOUSE12, wall_fn=house_walls)
