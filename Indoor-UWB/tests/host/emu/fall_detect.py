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
        if vz < vz_th:
            post = [p for p in f if f[i][0] + 1.5 < p[0] < f[i][0] + 5]
            if len(post) < 3: continue
            zp = np.median([p[3] for p in post])
            dx = max(p[1] for p in post) - min(p[1] for p in post)
            dy = max(p[2] for p in post) - min(p[2] for p in post)
            if zp < z_low and dx < still_m and dy < still_m:
                return f[i][0]
    return None

print(f"{'escenario':10s} {'TP/FP':6s} detalles")
res = defaultdict(list)
for (n, s), f in sorted(runs.items()):
    d = detect_uwb(f)
    res[n].append(d)
for n, ds in res.items():
    det = sum(x is not None for x in ds)
    lat = [x - 20 for x in ds if x is not None]
    lat_s = f"latencia media {np.mean(lat):.2f} s" if lat else ""
    kind = "TP" if n in ("fall",) else "FP"
    print(f"{n:10s} {det}/{len(ds)} {kind} {lat_s}")
# frecuencia de fix
f0 = runs[("fall", "1")]
ts = [p[0] for p in f0]
print(f"\nfix rate real: {1/np.median(np.diff(ts)):.1f} Hz (firmware actual, NUM_TAGS=2)")
