import os
import numpy as np
from collections import defaultdict

# fail-closed (carril 8): sin fall_fixes.txt no hay analisis que valga;
# antes moria con un traceback de FileNotFoundError
if not os.path.exists('fall_fixes.txt'):
    raise SystemExit("FALLO: falta fall_fixes.txt (ejecuta antes: "
                     "./generated/emu_fall > fall_fixes.txt)")

# Umbrales de regresion [medido emu full-fidelity, main 8af5843 (SIM)].
# Semillas fijas del emulador -> deterministico. Los "declarado" fijan
# ambiguedades conocidas del detector (NO se relajan ni se ocultan: si el
# detector mejora y los rompe, se actualizan AQUI explicitamente).
fails = []
# Opt-out explicito para barridos que cambian la cadencia a proposito
# (run_fall_vs_ntags.sh): con cadencia baja por tag los umbrales de latencia
# y fix-rate se rompen POR DISEÑO (es lo que se mide); igual que el
# --no-check de montecarlo.py, los checks se imprimen pero no tumban.
NO_CHECK = os.environ.get("EMU_FALL_NO_CHECK") == "1"
def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond: fails.append(name)

runs = defaultdict(list)
for line in open('fall_fixes.txt'):
    n, s, t, x, y, z = line.split()
    runs[(n, s)].append((float(t), float(x), float(y), float(z)))

def detect_uwb(fixes, vz_th=-0.65, z_low=0.35, still_m=0.30, warmup=15):
    """Detector UWB-only: ventana 1 s con vz < vz_th, z posterior < z_low,
    y quietud xy 3 s despues. Devuelve t_deteccion o None.
    vz_th=-0.65 (lote 36): margen equilibrado [medido emu] - peor caida
    vz=-0.76 (margen 0.11), peor no-caida sitfast vz=-0.52 (margen 0.13);
    los FP los rechazan las puertas z_post/quietud (pick llega a vz=-0.91
    y aun asi da 0/6 FP). Con -0.8 la caida lenta fall/6 (-0.76) se perdia."""
    f = [p for p in fixes if p[0] > warmup]
    for i in range(len(f)):
        # ventana de 1 s hacia atras
        j = i
        while j > 0 and f[i][0] - f[j-1][0] < 1.0: j -= 1
        if f[i][0] - f[j][0] < 0.7: continue
        vz = (f[i][3] - f[j][3]) / (f[i][0] - f[j][0])
        # [lote 48e] puerta de caida en z dentro de la ventana: una caida real
        # baja >=0.65 m en ~1 s; el FP estructural de 'lie' bajo ruido real
        # (lag/recuperacion de kalman -> vz aparente -0.66 sostenido) solo baja
        # 0.48 m. drop_th=0.55: margen caidas 0.10 m, margen lie 0.07 m
        # [medido emu full-fidelity: fall 6/6 @0.70 s, lie/sitfast/pick 0/6].
        drop = f[j][3] - f[i][3]
        if vz < vz_th and drop > 0.55:
            post = [p for p in f if f[i][0] + 1.5 < p[0] < f[i][0] + 5]
            if len(post) < 3: continue
            zp = np.median([p[3] for p in post])
            dx = max(p[1] for p in post) - min(p[1] for p in post)
            dy = max(p[2] for p in post) - min(p[2] for p in post)
            if zp < z_low and dx < still_m and dy < still_m:
                return f[i][0]
    return None

def detect_uwb_slow(fixes, z_low=0.35, t_low=5.0, still_m=0.30, warmup=15):
    """Regla lenta (lote 36): z < z_low sostenido >= t_low s + quietud xy.
    Cubre caidas por arrastre/desmayo lento donde vz nunca baja del umbral.
    t_low=5 s [medido emu]: peor 'tumbarse en sofa' aguanta 3.1 s bajo 0.35 m
    (margen 1.9 s); pick/sitfast <=0.3 s. Latencia tipica ~t_evento+5 s."""
    f = [p for p in fixes if p[0] > warmup]
    start = None
    for i in range(len(f)):
        if f[i][3] < z_low:
            if start is None: start = i
            if f[i][0] - f[start][0] >= t_low:
                win = f[start:i+1]
                dx = max(p[1] for p in win) - min(p[1] for p in win)
                dy = max(p[2] for p in win) - min(p[2] for p in win)
                if dx < still_m and dy < still_m:
                    return f[i][0]
        else:
            start = None
    return None

print(f"{'escenario':10s} {'TP/FP':6s} detalles")
res = defaultdict(list)
def tag_en_suelo(fixes, t_det, z_tag=0.10):
    """Heuristica UWB-only (lote 37b): z_post mediana < z_tag -> probable TAG
    en el suelo, no persona. [medido emu] tag caido z_post 0.047-0.057;
    persona en suelo 0.245-0.259; dormir en colchon bajo 0.146-0.158.
    Margenes ~4-5 cm: heuristico, la confirmacion definitiva es el CSI."""
    post = [p for p in fixes if t_det + 1.5 < p[0] < t_det + 5]
    if len(post) < 3:
        return None
    return np.median([p[3] for p in post]) < z_tag

slow_only = {}
tags = {}
for (n, s), f in sorted(runs.items()):
    d = detect_uwb(f)
    d_slow = detect_uwb_slow(f)
    if d is None and d_slow is not None:
        slow_only[(n, s)] = d_slow
    det = d if d is not None else d_slow
    res[n].append(det)
    if det is not None:
        tg = tag_en_suelo(f, det)
        if tg: tags[(n, s)] = tg
for n, ds in res.items():
    det = sum(x is not None for x in ds)
    lat = [x - 20 for x in ds if x is not None]
    lat_s = f"latencia media {np.mean(lat):.2f} s" if lat else ""
    base = n.split("_a5")[0]  # _a5 = misma trayectoria con una ancla caida
    kind = "TP" if base in ("fall", "slowfall") else "FP"
    extra = ""
    sl = [v for (nn, ss), v in slow_only.items() if nn == n]
    if sl:
        extra = f" (solo regla lenta: {len(sl)}, lat {np.mean([v-20 for v in sl]):.2f} s)"
    tg = sum(1 for (nn, ss) in tags if nn == n)
    if tg:
        extra += f" [sospecha tag-en-suelo: {tg}/{len(ds)}]"
    print(f"{n:10s} {det}/{len(ds)} {kind} {lat_s}{extra}")
# frecuencia de fix
f0 = runs[("fall", "1")] if ("fall", "1") in runs else runs[("fall_a5", "1")]
ts = [p[0] for p in f0]
fix_hz = 1/np.median(np.diff(ts))
print(f"\nfix rate real: {fix_hz:.1f} Hz (firmware actual, NUM_TAGS=2)")

# ---- veredicto fail-closed (carril 8) ----
def stats(name):
    ds = res.get(name, [])
    det = [x for x in ds if x is not None]
    lat = [x - 20 for x in det]
    return len(ds), len(det), (float(np.mean(lat)) if lat else None)

n_fall, tp_fall, lat_fall = stats("fall")
check("fall: TP >= 6/6", n_fall >= 6 and tp_fall >= 6, f"{tp_fall}/{n_fall}")          # medido 6/6
check("fall: latencia media <= 2 s", lat_fall is not None and lat_fall <= 2.0, f"{lat_fall:.2f} s")  # medido 0.70
n_slow, tp_slow, lat_slow = stats("slowfall")
check("slowfall: TP >= 6/6 (regla lenta)", n_slow >= 6 and tp_slow >= 6, f"{tp_slow}/{n_slow}")     # medido 6/6
check("slowfall: latencia media <= 12 s", lat_slow is not None and lat_slow <= 12.0, f"{lat_slow:.2f} s")  # medido 8.20
for name in ("lie", "pick", "sitfast"):
    n_k, fp_k, _ = stats(name)
    check(f"{name}: FP <= 1/{max(n_k,1)}", fp_k <= 1, f"{fp_k}/{n_k}")                 # medido 0/6
# tag soltado: DISPARA (caida libre pura) pero la heuristica tag-en-suelo
# debe marcarlo [medido: sospecha 6/6]
n_dt, det_dt, _ = stats("droptag")
tg_dt = sum(1 for (nn, ss) in tags if nn == "droptag")
check("droptag: dispara >= 5/6", det_dt >= 5, f"{det_dt}/{n_dt}")                     # medido 6/6
check("droptag: sospecha tag-en-suelo >= 5/6", tg_dt >= 5, f"{tg_dt}/{n_dt}")         # medido 6/6
# dormir en el suelo/colchon bajo: DISPARA la regla lenta (declarado: una
# persona en el suelo quieta es indistinguible por UWB; la confirmacion es
# del CSI) y NO debe marcarse como tag-en-suelo (z_post 0.146-0.158 > 0.10)
n_sf, det_sf, _ = stats("sleepfloor")
tg_sf = sum(1 for (nn, ss) in tags if nn == "sleepfloor")
check("sleepfloor: dispara regla lenta >= 5/6 (declarado)", det_sf >= 5, f"{det_sf}/{n_sf}")  # medido 6/6
check("sleepfloor: NO sospecha tag-en-suelo <= 1/6", tg_sf <= 1, f"{tg_sf}/{n_sf}")   # medido 0/6
check("fix rate >= 10 Hz", fix_hz >= 10.0, f"{fix_hz:.1f} Hz")                        # medido 15.2
print(f"\n{len(fails)} fallos")
if fails and NO_CHECK:
    print("AVISO: EMU_FALL_NO_CHECK=1: no se tumba pese a los fallos (barrido)")
raise SystemExit(1 if (fails and not NO_CHECK) else 0)
