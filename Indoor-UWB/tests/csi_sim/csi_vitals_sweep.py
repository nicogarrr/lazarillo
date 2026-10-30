#!/usr/bin/env python3
"""csi_vitals_sweep.py - barrido maximo de vitales RuView sobre el tunel CSI.
SIMULADO != REAL. Distancia: ganancia del camino reflejado ~ 1/d^2 [teoria
radar bistatico, conservador]. Atenuacion x2: pladur 3->6 dB, ladrillo 10->20.
"""
import numpy as np
from csi_channel import (Path, CSIChannel, breathing_disp, fall_disp,
                         fidget_disp, detect_presence, detect_fall,
                         breathing_rate, count_people)

# Umbrales fail-closed (carril 8): este barrido era solo informativo (rc=0
# siempre); ahora rc=1 si alguna propiedad se rompe. Semillas fijas ->
# deterministico; margenes ~2x sobre lo medido. Los limites fisicos del sim
# (respiracion que muere a 5-8 m, presencia estatica en ventana corta,
# caidas que mueren a 3-5 m, conteo exacto >1 persona) se fijan como checks
# "declarado": si el sim mejora y los rompe, se actualizan AQUI explicitamente.
fails = []
def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond: fails.append(name)

def person_path(dist_m, depth_mm, rate, wall="none", seed=0):
    g = 0.10 * (2.0/max(dist_m,0.5))**2   # 0.10 a 2 m = human_gain historico [teoria 1/d^2]
    return Path(g, dist_m/3e8, disp_fn=breathing_disp(rate_hz=rate, depth_mm=depth_mm), wall=wall)

def base_paths(n_static=3):
    return [Path(1.0, 0.0), Path(0.4, 5e-9), Path(0.2, 11e-9)][:n_static]

def run_breathing(dist, wall, snr, reps=10, depth=8.0, rate=0.25):
    errs=[]; ok=0
    for s in range(reps):
        ch=CSIChannel(base_paths()+[person_path(dist,depth,rate,wall,s)],snr_db=snr,seed=100+s)
        ts,H=ch.record(20)
        est,spec=breathing_rate(ts,H)
        if est is not None and spec>3.0: ok+=1; errs.append(abs(est-rate))
    return ok, (float(np.mean(errs)) if errs else float('nan'))

def run_presence(dist, wall, snr, reps=10, depth=8.0):
    ok=0
    for s in range(reps):
        ch=CSIChannel(base_paths()+[person_path(dist,depth,0.25,wall,s)],snr_db=snr,seed=200+s)
        ts,H=ch.record(4)
        det,lvl=detect_presence(ts,H)
        if det.any(): ok+=1
    return ok

def run_fall(dist, wall, snr, reps=10):
    ok=0; lats=[]
    for s in range(reps):
        r_=np.random.default_rng(300+s)
        t0=5.0+r_.uniform(0,2)
        fid=fidget_disp(r_); fall=fall_disp(t0); bre=breathing_disp(0.27,6.0,rng=r_)
        disp=lambda t,fid=fid,fall=fall,bre=bre,t0=t0:(fid(t) if t<t0 else fall(t)+bre(t))
        g=0.10*(2.0/max(dist,0.5))**2
        ch=CSIChannel(base_paths()+[Path(g,dist/3e8,disp_fn=disp,wall=wall)],snr_db=snr,seed=300+s)
        ts,H=ch.record(15)
        td,_=detect_fall(ts,H)
        if td is not None: ok+=1; lats.append(td-t0)
    return ok, (float(np.mean(lats)) if lats else float('nan'))

def run_count(npeople, wall, snr, reps=10):
    ok=0; exact=0
    rng=np.random.default_rng(7)
    for s in range(reps):
        paths=base_paths()
        rates=rng.uniform(0.18,0.40,npeople)
        for i in range(npeople):
            paths.append(person_path(rng.uniform(1.5,3.0),8.0,rates[i],wall,seed=s*10+i))
        ch=CSIChannel(paths,snr_db=snr,seed=400+s)
        ts,H=ch.record(20)
        est=count_people(ts,H)
        if (est==1)==(npeople==1): ok+=1
        if est==npeople: exact+=1
    return ok, exact

def run_sleep(snr=25, reps=10):
    """Dormido vs despierto: nivel de movimiento absoluto + respiracion estable.
    Umbral: media geometrica entre las medianas de ambas clases (calibrado en
    la misma pasada, declarado)."""
    from csi_channel import motion_series_coherent
    ml_dorm=[]; ml_desp=[]; resp_ok=0
    for s in range(reps):
        ch=CSIChannel(base_paths()+[person_path(2.0,5.0,0.22,"none",s)],snr_db=snr,seed=500+s)
        ts,H=ch.record(30); ml_dorm.append(float(np.median(motion_series_coherent(H))))
        est,spec=breathing_rate(ts,H)
        if est is not None and abs(est-0.22)<0.03: resp_ok+=1
        ch2=CSIChannel(base_paths()+[Path(0.10,2/3e8,disp_fn=fidget_disp(np.random.default_rng(s)))],snr_db=snr,seed=600+s)
        ts2,H2=ch2.record(30); ml_desp.append(float(np.median(motion_series_coherent(H2))))
    thr=float(np.sqrt(np.median(ml_dorm)*np.median(ml_desp)))
    dorm=sum(1 for x in ml_dorm if x<thr); desp=sum(1 for x in ml_desp if x>thr)
    print(f"    (nivel movimiento: dormido med={np.median(ml_dorm):.2e}, despierto med={np.median(ml_desp):.2e}, umbral={thr:.2e}; resp nocturna OK {resp_ok}/10)")
    return dorm, desp

if __name__=="__main__":
    print("== RESP: distancia x pared (SNR25, 10 reps, error Hz) ==")
    for wall in ("none","pladur","ladrillo"):
        for d in (1,3,5,8):
            ok,err=run_breathing(d,wall,25)
            print(f"  {wall:8s} {d} m: {ok}/10, err={err:.3f} Hz")
            # medido: 9-10/10 a <=3 m (err<=0.017), 6-9/10 a 5 m, 4-7/10 a 8 m
            need = 8 if d <= 3 else (5 if d == 5 else 3)
            check(f"RESP {wall} {d} m: >={need}/10", ok >= need, f"{ok}/10")
            if ok:
                check(f"RESP {wall} {d} m: err <= 0.15 Hz", err <= 0.15, f"{err:.3f} Hz")
    print("== RESP: atenuacion x2 (pladur 6dB) ==")
    import csi_channel as cc
    cc.WALL_DB["pladur"]=6.0; cc.WALL_DB["ladrillo"]=20.0
    for d in (1,3,5):
        ok,err=run_breathing(d,"pladur",25); print(f"  pladurx2 {d} m: {ok}/10, err={err:.3f} Hz")
        need = 9 if d <= 3 else 6  # medido: 10, 10, 7
        check(f"RESP pladurx2 {d} m: >={need}/10", ok >= need, f"{ok}/10")
    cc.WALL_DB["pladur"]=3.0; cc.WALL_DB["ladrillo"]=10.0
    print("== PRESENCIA estatica: distancia x pared (SNR25, 10 reps) ==")
    for wall in ("none","pladur","ladrillo"):
        for d in (1,3,5,8):
            ok = run_presence(d,wall,25)
            print(f"  {wall:8s} {d} m: {ok}/10")
            if d == 1 or (d == 3 and wall == "none"):
                check(f"PRES {wall} {d} m: >=9/10", ok >= 9, f"{ok}/10")  # medido 10/10
            else:
                # HALLAZGO [medido en sim]: con ventana de 4 s la presencia
                # estatica muere a partir de 3 m tras pared (1-3/10).
                # Declarado; con 30 s (fusion_csi_confirm) aguanta a 2.5 m.
                check(f"PRES {wall} {d} m (ventana 4 s): <=50% (declarado)", ok <= 5, f"{ok}/10")
    print("== PRESENCIA pladur x2 (6 dB) ==")
    cc.WALL_DB["pladur"]=6.0
    for d in (1,3,5):
        ok = run_presence(d,'pladur',25)
        print(f"  pladurx2 {d} m: {ok}/10")
        if d == 1:
            check("PRES pladurx2 1 m: >=9/10", ok >= 9, f"{ok}/10")  # medido 10/10
        else:
            check(f"PRES pladurx2 {d} m: <=50% (declarado)", ok <= 5, f"{ok}/10")
    cc.WALL_DB["pladur"]=3.0
    print("== CAIDAS: distancia x pared (SNR25, 10 reps) ==")
    for wall in ("none","pladur","ladrillo"):
        for d in (1,3,5,8):
            ok,lat=run_fall(d,wall,25); print(f"  {wall:8s} {d} m: {ok}/10, lat={lat:.2f} s")
            if d == 1:
                check(f"CAIDA {wall} 1 m: >=7/10", ok >= 7, f"{ok}/10")  # medido 8-10
                check(f"CAIDA {wall} 1 m: latencia media < 5 s", ok == 0 or lat <= 5.0, f"{lat:.2f} s")
            elif d == 3 and wall == "none":
                check("CAIDA none 3 m: >=5/10", ok >= 5, f"{ok}/10")  # medido 6
            else:
                # HALLAZGO [medido en sim]: la deteccion de caida muere a 3 m
                # tras pared y a partir de 5 m LOS (0-1/10). Declarado.
                check(f"CAIDA {wall} {d} m: NO detectable (declarado)", ok <= 2, f"{ok}/10")
    print("== PULSO 1.5 mm @1 Hz (SNR 35/25, d=1-3 m, LOS) ==")
    for snr in (35,25):
        for d in (1,3):
            ok,err=run_breathing(d,"none",snr,depth=1.5,rate=1.0)
            # banda por defecto 0.15-0.45 no cubre 1 Hz: usar banda cardiaca
            errs=[];ok=0
            for s in range(10):
                ch=CSIChannel(base_paths()+[person_path(d,1.5,1.0,"none",s)],snr_db=snr,seed=700+s)
                ts,H=ch.record(20)
                est,spec=breathing_rate(ts,H,band=(0.8,1.6))
                if est is not None and spec>3.0: ok+=1; errs.append(abs(est-1.0))
            print(f"  SNR{snr} {d} m: {ok}/10, err={np.mean(errs) if errs else float('nan'):.3f} Hz")
            check(f"PULSO SNR{snr} {d} m: >=8/10", ok >= 8, f"{ok}/10")  # medido 9-10
            if ok:
                check(f"PULSO SNR{snr} {d} m: err <= 0.1 Hz", float(np.mean(errs)) <= 0.1)
    print("== CONTEO personas (LOS, SNR25, 10 reps): 1vs>1 | exacto ==")
    for np_ in (1,2,3,4,5):
        ok,exact=run_count(np_,"none",25); print(f"  {np_} personas: 1vs>1 {ok}/10 | exacto(techo 3) {exact}/10")
        if np_ == 1:
            check("CONTEO 1 persona: 1vs>1 >=9/10", ok >= 9, f"{ok}/10")  # medido 10
        else:
            # HALLAZGO [medido en sim]: el conteo mas alla de 1 persona es
            # no fiable (1vs>1 0-6/10, exacto 0-1/10). Declarado.
            check(f"CONTEO {np_} personas: exacto NO fiable (declarado)", exact <= 3, f"{exact}/10")
    print("== SUENO (LOS 2 m, SNR25, 10 reps): dormido | despierto ==")
    d,w=run_sleep(); print(f"  dormido {d}/10, despierto {w}/10")
    check("SUENO dormido: >=9/10", d >= 9, f"{d}/10")   # medido 10
    check("SUENO despierto: >=9/10", w >= 9, f"{w}/10")  # medido 10
    print(f"\n{len(fails)} fallos")
    raise SystemExit(1 if fails else 0)
