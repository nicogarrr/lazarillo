#!/usr/bin/env python3
"""Inventario de traces del emulador (tests/host/emu/traces): columnas, origen,
calidad del signo de outliers y comprobacion de integridad. SOLO LEE: no modifica
ningun trace. Etiquetas: [CSV real] medido de un CSV, [calibrado] derivado por
calibrate_link_noise.py, [SUPUESTO] escalado a mano, sin captura.

Uso: python3 host/emu/trace_inventory.py [--check]   (desde tests/, o cualquier cwd)
--check sale con 1 si un trace cambio de sha256 o es incoherente con su origen.
"""
import hashlib, math, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TR = os.path.join(HERE, "traces")
CSV = os.path.join(HERE, "../../../uwb_data/uwb_positions_20251125_120726.csv")

# sha256 fijados el dia del inventario (head de main en ese momento; no un hash
# fijo: `git rev-parse HEAD` identifica el HEAD de tu checkout). Si un trace cambia a
# proposito, hay que actualizar esto Y declararlo: nada se cambia a escondidas.
PINNED = {
    "cadence_csv_20251120_134419.txt": "171d5649c46895ec24d60219dfc240d7d4cd1de08eeca75e9850b5a22cd68798",
    "cadence_csv_20251125_120726.txt": "4f22afe485b8e474fc08cc56851bfbbed15833d97f3006bb32b330e7021cc012",
    "cadence_csv_20251125_124316.txt": "80cdf80cb2f906a9387bff1167d9a11db980c8bff238b4be2593c7394370338f",
    "link_noise_bias_diag_x1_4col.txt": "32a6cb9c29b10586c474810a96c0bd4677f8bab616c356f622c4dbe78a25c524",
    "link_noise_bias_diag_x10_positive.txt": "c690aebc603eb1475f4a907c887e578c32b4ef2bb17978518fc361d26034a08f",
    "link_noise_casa_real_s8.txt": "cac6d9bf04692148dd6ec41e78388159f283da2e9753abc5fa27304390a7710e",
    "link_noise_csv_20251125_120726.txt": "d754e9c94e1f8c6d22be10439e79ca209f3e1136f126394a382334c794c0b5cf",
}
KIND = {
    "cadence_csv_20251120_134419.txt": ("1 col", "[CSV real] intervalos entre muestras (ms), sin signo"),
    "cadence_csv_20251125_120726.txt": ("1 col", "[CSV real] intervalos entre muestras (ms), sin signo"),
    "cadence_csv_20251125_124316.txt": ("1 col", "[CSV real] intervalos entre muestras (ms), sin signo"),
    "link_noise_csv_20251125_120726.txt": ("3 col", "[calibrado] p_out,sigma,p_cero de CSV 120726; SIN frac_pos: el cargador asume 1.0 (SUPUESTO todo-positivo, ya no 50/50)"),
    "link_noise_bias_diag_x1_4col.txt": ("4 col", "[calibrado] frac_pos medido en CSV 120726 (reproducible con calibrate_link_noise.py --rows)"),
    "link_noise_bias_diag_x10_positive.txt": ("4 col", "[SUPUESTO] p_out x10 y frac_pos=1 forzado en todas las anclas (incluye A3, que se midio 0.294)"),
    "link_noise_casa_real_s8.txt": ("4 col", "[SUPUESTO] p_out x10, p_cero x3 sobre x1; frac_pos del lab; NO son capturas de vivienda"),
}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def rows_of(name):
    out = []
    for ln in open(os.path.join(TR, name)):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s.split())
    return out


def loader_mirror(rows):
    """Replica en Python de load_link_noise (scenarios.cpp): 3 col -> frac 1.0.
    [espejo, no el C++]. Devuelve lista de (p,sigma,pz,frac)."""
    res = []
    for r in rows:
        v = [float(x) for x in r[:4]]
        if len(v) < 3:
            continue
        res.append((*v[:3], v[3] if len(v) > 3 else 1.0))
    return res


def problems():
    bad = []
    files = sorted(f for f in os.listdir(TR) if f.endswith(".txt"))
    for f in files:
        if f not in PINNED:
            bad.append(f"{f}: trace no inventariado (no esta en PINNED)")
    for f, h in PINNED.items():
        p = os.path.join(TR, f)
        if not os.path.isfile(p):
            bad.append(f"{f}: falta"); continue
        if h and sha(p) != h:
            bad.append(f"{f}: sha256 cambio ({sha(p)[:12]} != {h[:12]})")
        r = rows_of(f)
        want = int(KIND[f][0].split()[0])
        if any(len(x) != want for x in r):
            bad.append(f"{f}: numero de columnas distinto de {want}")
            continue
        valid = True
        for x in r:
            for t in x:
                try:
                    v = float(t)
                except ValueError:
                    bad.append(f"{f}: valor no numerico {t!r}"); valid = False; break
                if not math.isfinite(v) or v < 0:
                    bad.append(f"{f}: valor no finito o negativo {t!r}"); valid = False; break
        if f.startswith("link_noise") and len(r) != 6:
            bad.append(f"{f}: {len(r)} lineas de datos (se esperan 6, una por ancla)")
        if valid and want in (3,4):
            for x in r:
                if (want == 4 and not (0 <= float(x[3]) <= 1)) or not (0 <= float(x[0]) <= 1) or not (0 <= float(x[2]) <= 1):
                    bad.append(f"{f}: probabilidad fuera de [0,1]"); break
    # coherencia entre derivados
    try:
        x1 = rows_of("link_noise_bias_diag_x1_4col.txt"); c3 = rows_of("link_noise_csv_20251125_120726.txt")
        x10 = rows_of("link_noise_bias_diag_x10_positive.txt"); casa = rows_of("link_noise_casa_real_s8.txt")
        for i in range(6):
            if [float(t) for t in c3[i]] != [float(t) for t in x1[i][:3]]:
                bad.append(f"3col vs x1 difieren en ancla {i + 1}")
            a, b = float(x10[i][0]), float(x1[i][0]) * 10
            if abs(a - b) > 1e-9 or float(x10[i][3]) != 1.0:
                bad.append(f"x10 no es x1 con p_out*10 y frac 1 en ancla {i + 1}")
            if abs(float(casa[i][0]) - float(x1[i][0]) * 10) > 1e-9 or abs(float(casa[i][2]) - float(x1[i][2]) * 3) > 1e-9 \
               or float(casa[i][3]) != float(x1[i][3]):
                bad.append(f"casa no es x1 con p_out*10, p_cero*3 y frac_pos del lab en ancla {i + 1}")
    except (IndexError, ValueError, KeyError, FileNotFoundError) as e:
        bad.append(f"coherencia no evaluable: {e}")
    # x1 reproducible desde el CSV
    if os.path.isfile(CSV):
        tmp = tempfile.TemporaryDirectory()
        out = os.path.join(tmp.name, "r.txt")
        r = subprocess.run([sys.executable, os.path.join(HERE, "calibrate_link_noise.py"), CSV, "--rows", out],
                           capture_output=True, text=True)
        if r.returncode != 0:
            bad.append("calibrate_link_noise.py fallo: " + r.stderr[-200:])
        elif not os.path.isfile(os.path.join(TR, "link_noise_bias_diag_x1_4col.txt")) or open(out).read() != open(os.path.join(TR, "link_noise_bias_diag_x1_4col.txt")).read():
            bad.append("x1 NO se reproduce desde el CSV 120726")
        tmp.cleanup()
    else:
        bad.append("CSV 20251125_120726 no disponible: x1 no verificable")
    return bad


def exact_sign_counts(csv_path=CSV):
    """Conteo EXACTO de outliers por ancla desde el CSV, con la misma definicion
    que calibrate_link_noise.py (detrend MA-21, |r| > max(5*1.4826*MAD, 0.30 m),
    solo muestras con dist > 0.01). Devuelve [(n_out, n_pos) por ancla]; None si
    la ancla tiene < 50 muestras utiles."""
    import csv
    import numpy as np
    rows = list(csv.reader(open(csv_path)))
    hdr = rows[0]
    ac = [i for i, h in enumerate(hdr) if 'anchor' in h.lower() and 'dist' in h.lower()]
    data = [r for r in rows[1:] if len(r) == len(hdr)]
    res = []
    for c in ac:
        v = np.array([float(r[c]) for r in data]); v = v[v > 0.01]
        if len(v) < 50:
            res.append(None); continue
        ma = np.convolve(v, np.ones(21) / 21, 'same'); r = v - ma; r[:21] = 0; r[-21:] = 0
        sc = 1.4826 * np.median(np.abs(r - np.median(r)))
        big = np.abs(r) > max(5 * sc, 0.30)
        res.append((int(big.sum()), int((r[big] > 0).sum())))
    return res


def clopper_pearson(k, n, alpha=0.05):
    """IC exacto binomial (biseccion, solo stdlib); se calcula, no se escribe a mano."""
    from math import comb
    def cdf(kk, p): return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(kk + 1))
    lo = hi = None
    if k == 0: lo = 0.0
    else:
        a, b = 0.0, 1.0
        for _ in range(60):
            m = (a + b) / 2
            if 1 - cdf(k - 1, m) > alpha / 2: b = m
            else: a = m
        lo = a
    if k == n: hi = 1.0
    else:
        a, b = 0.0, 1.0
        for _ in range(60):
            m = (a + b) / 2
            if cdf(k, m) > alpha / 2: a = m
            else: b = m
        hi = a
    return lo, hi


def report():
    print("INVENTARIO DE TRACES. CSV historicos y perfiles derivados; sin hardware nuevo.")
    print("Version del filtro historico desconocida. Los hashes fijan artefactos, no validan fidelidad.\n")
    b = problems()
    for f in sorted(PINNED):
        path = os.path.join(TR,f)
        digest = sha(path) if os.path.isfile(path) else 'AUSENTE'
        print(f"{f}\n  {KIND[f][0]} | {KIND[f][1]}\n  sha256 {digest}")
    if not b:
        cnt = exact_sign_counts()
        print("\nConteos exactos del CSV120726 (misma definicion del calibrador):")
        for i,c in enumerate(cnt,1):
            if c is None: continue
            n,k=c
            ci=clopper_pearson(k,n) if n else (float('nan'),float('nan'))
            print(f"A{i}: {n} outliers, {k} positivos; IC95 binomial [{ci[0]:.3f},{ci[1]:.3f}]")
        print("IC binomial descriptivo bajo supuesto de eventos independientes; correlacion temporal no corregida.")
        print("Un CSV no valida transferencia ni fidelidad. 3col frac_pos=1 y x10 positivo son supuestos.")
    print("\nINTEGRIDAD:", "OK" if not b else "PROBLEMAS")
    for problem in b:
        print(" -",problem)
    return b


if __name__ == '__main__':
    b = report()
    if "--check" in sys.argv and b:
        sys.exit(1)
