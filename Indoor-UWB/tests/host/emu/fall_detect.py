import numpy as np
from collections import defaultdict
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
print(f"\nfix rate real: {1/np.median(np.diff(ts)):.1f} Hz (firmware actual, NUM_TAGS=2)")
