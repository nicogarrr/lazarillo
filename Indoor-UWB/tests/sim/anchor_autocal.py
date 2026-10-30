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
except ImportError:
    HOUSE12 = None

# 4 anclas/habitacion (alturas 2.2/2.2/0.4/1.4): el firmware exige >=4 para
# fijar, asi cada habitacion tiene fix AISLADO sin roaming (lote 18d)
HOUSE16 = [
    (0.5,0.5,2.2),(5.5,3.5,2.2),(3.0,0.5,0.4),(0.5,3.5,1.4),      # SW
    (6.5,0.5,2.2),(11.5,3.5,2.2),(9.0,0.5,0.4),(6.5,3.5,1.4),     # SE
    (0.5,7.5,2.2),(5.5,4.5,2.2),(3.0,7.5,0.4),(0.5,4.5,1.4),      # NW
    (6.5,7.5,2.2),(11.5,4.5,2.2),(9.0,7.5,0.4),(6.5,4.5,1.4),     # NE
]
ROOMS16 = {"SW": [0,1,2,3], "SE": [4,5,6,7], "NW": [8,9,10,11], "NE": [12,13,14,15]}

SIGMA = 0.06            # [medido CSV] ruido de ranging tras quitar bias
BIAS_ANCHOR = [0.10,-0.45,0.22,-0.18,0.31,0.05, -0.12,0.28,-0.35,0.15,-0.08,0.40][:12]  # [medido CSV] orden de magnitud +-0.10..0.45

def pair_dists(A, sigma=SIGMA, biases=None, seed=1, wall_fn=None, reps=20,
               slow=0.0):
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
            meas = d + b + w*(0.25) + rng.normal(0, sigma, reps).mean()  # media de reps -> sigma/sqrt(reps)
            if slow > 0:
                meas += rng.normal(0, slow)  # deriva lenta: NO se promedia con reps
            D[i,j]=D[j,i]=meas; M[i,j]=M[j,i]=True; W[i,j]=W[j,i]=1.0/(1.0+w)  # pared -> menos confianza
    return D,M,W

def mds_init(D, M, dim=3):
    n=len(D); D2=np.where(M, D**2, np.nan)
    # completar huecos con la media (solo si faltan pocas)
    colmean=np.nanmean(D2,axis=1)
    inds=np.where(np.isnan(D2)); D2[inds]=np.take(colmean,inds[1])
    np.fill_diagonal(D2, 0.0)  # la diagonal es 0 exacta, no un hueco a imputar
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
        # coste del MODELO: distancia estimada + bias estimado vs medicion
        c=sum((np.linalg.norm(P[i]-P[j]) + ((b[i]+b[j]) if b is not None else 0.0)
               - D[i,j])**2 for i,j in pairs)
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
    """CEP95 del tag con anclas A_used vs A_true.

    Aproxima el solver del firmware (uwb_tag.ino, post cambio de pesos):
    WLSQ cuadratico (Chan-Ho) con peso UNIFORME x calidad (1.0 en sim; los CSV
    muestran sigma residual sin correlacion con RSSI ni distancia) + refinado
    Gauss-Newton de 1 iteracion amortiguadas (0.7) sobre el coste de rangos;
    rechazo de solucion NaN o |theta|>50 m (sin fix ese ciclo: se excluye del
    CEP95). No replica filtros de distancia/posicion ni toda la logica
    del sketch: no es un replay end-to-end del firmware."""
    rng=np.random.default_rng(seed); A_true=np.array(A_true,float); A_used=np.array(A_used,float)
    lo=A_true.min(0); hi=A_true.max(0)
    pts=np.column_stack([rng.uniform(lo[0]+0.3,hi[0]-0.3,npts), rng.uniform(lo[1]+0.3,hi[1]-0.3,npts), np.full(npts,1.2)])
    errs=[]
    if len(A_used) < 4:
        return float('nan')  # el firmware exige >=4 anclas (count<4 -> false)
    Hq=np.hstack([-2.0*A_used, np.ones((len(A_used),1))])  # WLSQ: h_i=[-2a_i, 1]
    kq=np.sum(A_used**2,axis=1)
    for p in pts:
        d=np.linalg.norm(A_true-p,axis=1)
        for _ in range(cyc):
            dm=d+rng.normal(0,sigma,len(d))
            # WLSQ (ecuaciones normales, peso 1)
            yq=dm*dm-kq
            A2=Hq.T@Hq
            try: theta=np.linalg.solve(A2, Hq.T@yq)
            except np.linalg.LinAlgError: continue
            if not np.all(np.isfinite(theta)) or np.any(np.abs(theta[:3])>50.0):
                continue  # el firmware devuelve false: sin fix este ciclo
            x=theta[:3].copy()
            valid = True
            for _ in range(1):  # GN amortiguado 0.7 sobre coste de rangos
                dx=x-A_used; r=np.linalg.norm(dx,axis=1)
                if not np.all(np.isfinite(r)) or (r<1e-4).any():
                    valid = False; break
                Hg=dx/r[:,None]; res=r-dm
                J=Hg.T@Hg
                try: delta=np.linalg.solve(J, Hg.T@res)
                except np.linalg.LinAlgError:
                    valid = False; break
                if not np.all(np.isfinite(delta)):
                    valid = False; break
                x=x-0.7*delta
            if valid and np.all(np.isfinite(x)) and not np.any(np.abs(x)>50):
                errs.append(np.linalg.norm(x[:2]-p[:2]))
    return float(np.percentile(errs,95)) if errs else float("nan")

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

RUN_SCENARIO = True  # lote 17: reactivado para que el informe sea reproducible

# ---------- (3) estimacion de delays con geometria conocida (tipo ALADIn) ----------
def ols_delays(D, M, A):
    """b_i por minimos cuadrados: residuo_ij = ||pi-pj|| - d_ij = b_i + b_j."""
    n=len(A); pairs=[(i,j) for i in range(n) for j in range(i+1,n) if M[i,j]]
    Am=np.zeros((len(pairs),n)); r=np.zeros(len(pairs))
    for k,(i,j) in enumerate(pairs):
        Am[k,i]=Am[k,j]=1.0
        r[k]=D[i,j]-np.linalg.norm(np.array(A[i])-np.array(A[j]))
    # Sin gauge: con geometria CONOCIDA la matriz de pares (incidencia no
    # orientada de un grafo no bipartito, n>=3) tiene rango n, asi que TODOS
    # los delays son identificables, incluido el nivel comun (los delays de
    # antena reales son tipicamente todos positivos: centrar en media 0
    # introducia un sesgo de -media en cada delay estimado).
    b,res,_,_=np.linalg.lstsq(Am,r,rcond=None)
    return b

def alternating_demo(name, A, wall_fn=None, hand=0.10, rounds=3, seed=5):
    """Cinta burda (+-hand) -> OLS delays -> corregir -> LM geometria -> iterar."""
    A=np.array(A,float); n=len(A); rng=np.random.default_rng(seed)
    b_true=np.array(BIAS_ANCHOR[:n])  # sin centrar: el nivel comun ES estimable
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



# ---------- (4) costura de habitaciones con el tag como testigo movil ----------
# [lote 18] La recomendacion del lote 15 hecha codigo: autocalibrar POR
# HABITACION (anclas en LOS mutuo) y coser los marcos locales con el tag
# parandose en las puertas. Protocolo realista: el instalador mide SOLO las
# alturas con cinta (suelo-techo, 30 s por ancla); x,y se autocalibran por
# ranging ancla-ancla. Con 3 anclas/habitacion la geometria 3D es
# subdeterminada, pero con z conocida el triangulo 2D queda determinado salvo
# espejo, y el espejo lo resuelve la propia costura. SIMULADO: ruido por par
# sigma/sqrt(20), antenas calibradas antes (APS014/ALADIn, lotes 16-17).

def room_autocal_2d(A_room, sigma=SIGMA, reps=20, seed=1, z_known=None,
                    slow=0.0):
    """x,y de las anclas de UNA habitacion por ranging ancla-ancla, z conocida.

    z_known: alturas medidas a cinta (con su error); por defecto las exactas.
    Devuelve (n,3) en marco local (rotacion/espejo arbitrarios)."""
    A = np.array(A_room, float); n = len(A)
    z_use = np.asarray(z_known, float) if z_known is not None else A[:, 2]
    D, M, W = pair_dists(A, sigma, None, seed=seed, slow=slow)
    dz = z_use[:, None] - z_use[None, :]              # z conocida (cinta)
    Dxy = np.sqrt(np.clip(D**2 - dz**2, 0, None))
    P2 = mds_init(Dxy, M, dim=2)
    pairs = [(i, j) for i in range(n) for j in range(i+1, n) if M[i, j]]
    def resid(x):
        P = x.reshape(n, 2)
        r = [np.linalg.norm(P[i]-P[j]) - Dxy[i, j] for i, j in pairs]
        r += [10.0*P[0, 0], 10.0*P[0, 1], 10.0*P[1, 1]]  # gauge
        return np.array(r)
    sol = least_squares(resid, P2.ravel(), loss='huber', f_scale=0.05,
                        method='trf', max_nfev=4000)
    return np.column_stack([sol.x.reshape(n, 2), z_use])

def trilat_2d_linear(A2, z_anchors, d_meas, z_tag=1.2):
    """Trilateracion 2D LINEAL (Chan) con altura de tag aproximada.

    Sin init ni minimos locales: con 3 anclas es exacta. El error de z_tag
    (+-0.3 m) sesga cada rango proyectado ~dz^2/2d < 0.05 m."""
    A2 = np.asarray(A2, float); z_anchors = np.asarray(z_anchors, float)
    rho2 = np.clip(d_meas**2 - (z_tag - z_anchors)**2, 0, None)
    M = 2.0 * (A2[1:] - A2[0])
    b = rho2[0] - rho2[1:] - np.sum(A2[0]**2) + np.sum(A2[1:]**2, axis=1)
    return np.linalg.lstsq(M, b, rcond=None)[0]

def trilat_3d(A_est, d_meas, x0=None):
    """Tag 3D por LS no lineal; init automatico por trilat 2D lineal si no
    se da x0 (el marco local puede estar rotado: un init en coords del plano
    converge a raices falsas - medido lote 18)."""
    A_est = np.asarray(A_est, float)
    if x0 is None:
        p2 = trilat_2d_linear(A_est[:, :2], A_est[:, 2], d_meas)
        x0 = np.array([p2[0], p2[1], 1.2])
    sol = least_squares(lambda x: np.linalg.norm(A_est - x, axis=1) - d_meas,
                        x0, method='lm', max_nfev=2000)
    return sol.x

def fit_similarity_2d(P, Q):
    """Rotacion+traslacion 2D (SIN espejo) llevando P sobre Q; z por offset."""
    pc = P[:, :2] - P[:, :2].mean(0); qc = Q[:, :2] - Q[:, :2].mean(0)
    U, _, Vt = np.linalg.svd(pc.T @ qc)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U[:, -1] *= -1; R = U @ Vt
    t = Q[:, :2].mean(0) - P[:, :2].mean(0) @ R
    dz = float((Q[:, 2] - P[:, 2]).mean())
    return R, t, dz

def apply_sim(P, R, t, dz):
    out = P.copy(); out[:, :2] = P[:, :2] @ R + t; out[:, 2] = P[:, 2] + dz
    return out

def stitch_demo(seed=5, reps=50, witness_per_door=3, z_tape_sigma=0.0,
                anchors=None, rooms=None, witness_mode="static",
                slow_wander=0.0, meas_T=0.3):
    """Casa 4 habitaciones: autocal 2D por habitacion + costura por testigo.

    El tag se para en witness_per_door puntos de cada puerta (LOS con ambas
    habitaciones) y su posicion se resuelve en el marco LOCAL de cada lado:
    cada testigo es una correspondencia entre marcos. El espejo de cada
    habitacion se elige minimizando el residual de costura (BFS desde SW).
    Evaluacion: Procrustes global a la verdad + CEP95 del tag por habitacion.
    """
    from collections import deque
    if witness_mode not in ("static", "walk"):
        raise ValueError("witness_mode must be static or walk")
    A = np.array(anchors if anchors is not None else HOUSE12, float)
    if rooms is None:
        rooms = {"SW": [0, 1, 2], "SE": [3, 4, 5], "NW": [6, 7, 8], "NE": [9, 10, 11]}
    doors = [("SW", "SE", (6, 2), "y"), ("SW", "NW", (2, 4), "x"),
             ("SE", "NE", (10, 4), "x"), ("NW", "NE", (6, 6), "y")]
    rng = np.random.default_rng(seed)
    # deriva lenta [lote 19b, NO VERIFICADA en CSV]: OU por ancla con
    # tau~0.04 s; promediar durante meas_T segundos deja sigma*sqrt(2*tau/T)
    if not np.isfinite(meas_T) or meas_T <= 0 or not np.isfinite(slow_wander) or slow_wander < 0:
        raise ValueError("meas_T must be positive and slow_wander nonnegative")
    slow = slow_wander * np.sqrt(min(1.0, 2 * 0.04 / meas_T))
    local = {}
    for k, (name, idx) in enumerate(rooms.items()):
        zk = (A[idx][:, 2] + rng.normal(0, z_tape_sigma, len(idx))
              if z_tape_sigma > 0 else None)
        local[name] = room_autocal_2d(A[idx], reps=reps, seed=seed + k,
                                      z_known=zk, slow=slow)
    # testigos: correspondencias marco_a <-> marco_b por puerta.
    # CRITICO [medido]: los testigos NO pueden ser colineales (3 puntos en la
    # linea de la puerta amplifican el ruido perpendicular en la rotacion:
    # ~0.1 m / 0.8 m de base -> 0.7 m de error a escala de habitacion).
    # Cruz 2D: centro, +-0.8 a lo largo de la puerta, +-0.6 entrando en cada
    # habitacion (todo junto a la puerta: LOS con ambas).
    corresp = {}
    for (ra, rb, (dx, dy), axis) in doors:
        if axis == "y":
            offs = [(0, 0), (0, 0.8), (0, -0.8), (0.6, 0), (-0.6, 0)]
        else:
            offs = [(0, 0), (0.8, 0), (-0.8, 0), (0, 0.6), (0, -0.6)]
        if witness_mode == "walk":
            # SIMULATED: ideal paired observations along a non-collinear path.
            # No timing, dropout, multipath or moving-tag radio model here.
            offs = []
            for k in range(60):
                advance = -1.5 + 3.0 * k / 59.0
                perpendicular = 0.6 * np.sin(2 * np.pi * k / 20.0)
                offs.append((advance, perpendicular) if axis == "x" else (perpendicular, advance))
        sample_offsets = offs if witness_mode == "walk" else offs[:witness_per_door + 2]
        effective_reps = 1 if witness_mode == "walk" else reps
        W = {}
        for room in (ra, rb):
            idx = rooms[room]; pts = []
            for (ox, oy) in sample_offsets:
                p = np.array([dx + ox, dy + oy, 1.2])
                dm = np.linalg.norm(A[idx] - p, axis=1) \
                    + rng.normal(0, SIGMA / np.sqrt(effective_reps), len(idx)) \
                    + rng.normal(0, slow, len(idx))
                pts.append(trilat_3d(local[room], dm))
            W[room] = np.array(pts)
        corresp[frozenset((ra, rb))] = W
    # BFS desde SW eligiendo espejo por residual de costura
    adj = {}
    for (ra, rb, _, _) in doors:
        adj.setdefault(ra, []).append(rb); adj.setdefault(rb, []).append(ra)
    trans = {"SW": (False, np.eye(2), np.zeros(2), 0.0)}
    residuals = {}
    q = deque(["SW"])
    while q:
        ra = q.popleft()
        refl_a, Ra, ta, dza = trans[ra]
        for rb in adj.get(ra, []):
            if rb in trans:
                continue
            W = corresp[frozenset((ra, rb))]
            Wa = W[ra].copy()
            if refl_a: Wa[:, 1] *= -1
            Wa = apply_sim(Wa, Ra, ta, dza)  # testigos en marco mundo (lado ra)
            best = None
            for refl in (False, True):
                Wb = W[rb].copy()
                if refl: Wb[:, 1] *= -1
                R, t, dz = fit_similarity_2d(Wb, Wa)
                res = float(np.sqrt(np.mean(np.sum((apply_sim(Wb, R, t, dz) - Wa)**2, axis=1))))
                if best is None or res < best[0]:
                    best = (res, refl, R, t, dz)
            residuals[(ra, rb)] = best[0]
            trans[rb] = (best[1], best[2], best[3], best[4])
            q.append(rb)
    # refinado conjunto (cierre de lazo): ajusta (theta, tx, ty) de cada
    # habitacion (espejos ya fijados por el BFS) minimizando TODAS las
    # correspondencias de testigos a la vez, incluida la puerta NW-NE que el
    # arbol BFS no usa. SW queda fija (gauge). Sin esto, cada habitacion
    # hereda un error de rotacion ~residual/base_puerta que a escala de casa
    # (12 m) son ~0.5-1 m [medido lote 18].
    order = ["SW", "SE", "NW", "NE"]
    mirrored = {}
    for name in order:
        refl = trans[name][0]
        L = local[name].copy()
        if refl: L[:, 1] *= -1
        mirrored[name] = L
    def unpack(x):
        out = {"SW": (0.0, 0.0, 0.0)}
        for k, name in enumerate(order[1:]):
            out[name] = (x[3*k], x[3*k+1], x[3*k+2])
        return out
    def rot(th):
        return np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    def world_pts(name, P, par):
        th, tx, ty = par[name]
        return P[:, :2] @ rot(th) + np.array([tx, ty])
    # los testigos se espejan POR PUERTA (cada puerta tiene sus propios
    # puntos; no vale un unico conjunto por habitacion)
    def resid_all(x):
        par = unpack(x); r = []
        for key, W in corresp.items():
            ra, rb = sorted(key)
            Pa = W[ra].copy(); Pb = W[rb].copy()
            if trans[ra][0]: Pa[:, 1] *= -1
            if trans[rb][0]: Pb[:, 1] *= -1
            r.extend((world_pts(ra, Pa, par) - world_pts(rb, Pb, par)).ravel())
        return np.array(r)
    # init desde la solucion BFS (NO ceros: los marcos locales traen
    # rotaciones grandes arbitrarias del gauge)
    x0 = np.zeros(9)
    for k, name in enumerate(order[1:]):
        _, R, t, _ = trans[name]
        x0[3*k] = np.arctan2(R[1, 0], R[0, 0]); x0[3*k+1] = t[0]; x0[3*k+2] = t[1]
    sol = least_squares(resid_all, x0, method='lm', max_nfev=4000)
    par = unpack(sol.x)
    res_final = float(np.sqrt(np.mean(np.array(resid_all(sol.x))**2)))
    world = {}
    for name, idx in rooms.items():
        th, tx, ty = par[name]
        Wd = mirrored[name].copy()
        Wd[:, :2] = Wd[:, :2] @ rot(th) + np.array([tx, ty])
        world[name] = Wd
    print(f"  cierre de lazo conjunto: residual medio testigos={res_final:.3f} m")
    A_all = np.vstack([world[n] for n in ("SW", "SE", "NW", "NE")])
    # quiralidad GLOBAL: el BFS fija los espejos relativos entre habitaciones
    # pero no el de SW respecto al mundo. En el despliegue real lo fija la
    # referencia minima declarada (ancla origen + eje +X + plano, ver lote
    # 15); aqui, SOLO para evaluar, se elige la quiralidad que alinea.
    A_mir = A_all.copy(); A_mir[:, 1] *= -1
    _, e1 = procrustes_rmse(A_all, A)
    _, e2 = procrustes_rmse(A_mir, A)
    if np.mean(e2**2) < np.mean(e1**2):
        A_all = A_mir
    A_all, e = procrustes_rmse(A_all, A)  # alineado SOLO para evaluar
    rmse_map = float(np.sqrt((e**2).mean()))
    print(f"\n=== COSTURA POR HABITACIONES + TAG TESTIGO (seed {seed}, "
          f"z_cinta_sigma={z_tape_sigma}, modo={witness_mode}, testigos/puerta={len(sample_offsets)}) ===")
    print(f"residuales de costura por puerta: " +
          ", ".join(f"{a}-{b}: {r:.3f} m" for (a, b), r in residuals.items()))
    print(f"RMSE mapa global (Procrustes, {len(A)} anclas): {rmse_map:.3f} m "
          f"[vs MDS global con paredes ~1.5-1.9 m]")

    # si hay >=4 anclas/habitacion, metrica extra: fix AISLADO por habitacion
    # con el solver replicado del firmware (tag_error exige >=4 como el real),
    # usando el mapa YA ALINEADO (A_all) en el orden de apilado SW,SE,NW,NE.
    if all(len(idx) >= 4 for idx in rooms.values()):
        off = 0
        for name in ("SW", "SE", "NW", "NE"):
            idx = rooms[name]; k = len(idx)
            cep_room = tag_error(A[idx], A_all[off:off + k])
            print(f"  hab {name}: tag CEP95 aislado (anclas propias) = {cep_room:.3f}")
            off += k
    # tag CEP95 sobre rejilla de la casa con las 6 anclas mas cercanas del
    # mapa cosido (con 3 anclas/habitacion el firmware no puede fijar: exige
    # 4; en roaming el tag usa las vecinas de ambas habitaciones)
    gx = np.linspace(1.0, 11.0, 7); gy = np.linspace(1.0, 7.0, 5)
    rng2 = np.random.default_rng(seed + 100)
    cep95_out = None
    for z_tag, label in ((1.2, "de pie/llevado"),
                         (0.15, "CAIDO en el suelo")):
        # [lote 18f] caso mayores: persona caida = tag a ~0.15 m del suelo,
        # POR DEBAJO de casi todas las anclas (mala geometria vertical)
        errs = []
        for px in gx:
            for py in gy:
                for _ in range(3):
                    p = np.array([px, py, z_tag])
                    d = np.linalg.norm(A - p, axis=1)
                    near = np.argsort(d)[:6]
                    dm = d[near] + rng2.normal(0, SIGMA, 6)
                    est = trilat_3d(A_all[near], dm, p + rng2.normal(0, 0.3, 3))
                    errs.append(np.linalg.norm(est[:2] - p[:2]))
        cep = float(np.percentile(errs, 95))
        if z_tag == 1.2:
            cep95_out = cep
            print(f"  tag CEP95 rejilla casa (6 anclas cercanas del mapa cosido): "
                  f"{cep:.3f} m  "
                  f"[ref cinta +-0.05: 0.155, +-0.10: 0.245]")
        else:
            print(f"  tag CEP95 {label} (z=0.15): {cep:.3f} m  "
                  f"[caso mayores: deteccion/confirmacion de caida]")
    return rmse_map, cep95_out, A_all


if __name__ == "__main__":
    if RUN_SCENARIO:
        run_scenario("HABITACION 6 anclas (sketch)", ROOM6)
        if HOUSE12:
            run_scenario("CASA 12 anclas, paredes", HOUSE12, wall_fn=house_walls)
    alternating_demo("HABITACION 6 anclas", ROOM6)
    if HOUSE12:
        alternating_demo("CASA 12 anclas paredes", HOUSE12, wall_fn=house_walls)
        for s in (5, 11, 77):
            stitch_demo(seed=s)
        for s in (5, 11):
            stitch_demo(seed=s, anchors=HOUSE16, rooms=ROOMS16)

        for s in (5, 11):
            stitch_demo(seed=s, witness_mode="walk")
        # lote 19b: estres con deriva lenta hipotetica (NO VERIFICADA en CSV)
        stitch_demo(seed=5, slow_wander=0.2, meas_T=0.3)
        stitch_demo(seed=5, slow_wander=0.2, meas_T=2.0)
