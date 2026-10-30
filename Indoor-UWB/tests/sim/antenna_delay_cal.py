#!/usr/bin/env python3
"""antenna_delay_cal.py - calibracion de antenna delay por unidad (tag + anclas).

ESTADO: codigo listo, validado SOLO en simulacion (modo --selftest, etiquetado
[SIMULADO]). Con las placas es un paso mecanico: capturar el CSV de abajo y
ejecutar `antenna_delay_cal.py cal.csv --current 16385`. NO hay hardware ni datos
reales todavia; no se ha medido ningun delay real.

MODELO (derivado y comprobado numericamente con la formula APS013 de la lib,
ver --selftest): si la unidad i tiene un residuo de antenna delay TX tx_i y RX
rx_i (en ticks de 15.65 ps, residuo = delay real - delay configurado), el ToF
medido por DS-TWR entre i y j sale
        tof_medido = tof_real + D_i + D_j ,   D_i = (tx_i + rx_i) / 2
(el error de rango es c*(D_i+D_j)*15.65 ps = 4.69 mm/tick). Poner TX y RX a
(actual + D_i) en la unidad i lo anula. La deriva de reloj no entra (APS013).

IDENTIFICABILIDAD: el firmware solo mide pares tag-ancla, asi que solo se
conoce D_tag + D_ancla. Cualquier desplazamiento comun (+c en tags, -c en
anclas) da los mismos rangos. Convencion elegida: la media de las anclas queda
SIN CAMBIOS (D medio de anclas = 0) y los tags absorben el resto. Hay que
aplicar la correccion a TODAS las unidades de la misma red a la vez.

PROCEDIMIENTO FISICO (cuando lleguen las placas):
 1. Anclas y tags con el MISMO firmware/canal/preamble, una antena a la misma
    altura y orientacion (el patron de antena sesga el rango; la calibracion
    absorbe el sesgo de ESA geometria, no el de otras).
 2. LOS limpio, sin personas, lejos de paredes/metal. Distancias conocidas con
    cinta metrica (+-5 mm) entre centros de antena: 2, 3 y 5 m minimo.
 3. >=200 rangos validos por par tag-ancla y distancia (se usa la MEDIANA).
 4. >=2 tags y >=3 anclas distintas mejora el condicionamiento (con 1 tag
    tambien resuelve, mismo criterio).
 4b. Antes de calibrar, leer el valor ACTUAL de cada registro (TX_ANTD 0x01:0x04 y RXANTD
    0x0E:0x00, 16 bit): el codigo asume TX 0x3FCA y RX 'sin tocar' pero el valor
    de reset del chip en RXANTD no esta verificado. new_delay = actual + D se
    aplica a TX y a RX por separado (--current es un solo valor: usarlo solo si
    ambos coinciden, si no sumar D a mano a cada uno).
 5. Aplicar new_delay en TX y RX (setTXAntennaDelay y setRXAntennaDelay) en
    cada unidad, repetir la captura y comprobar que el residuo cae a ~1-2 cm.
CSV (con cabecera): tag,anchor,true_m,meas_m   (una fila por rango valido; las
filas con meas_m <= 0.01 se descartan como ranging fallido).
"""
import argparse, csv, math, random, statistics, sys
from collections import defaultdict

TICK_M = 299792458.0 * (1.0 / (499.2e6 * 128.0))   # 4.6917 mm por tick

def solve(rows, current=None):
    """rows: lista (tag, anchor, true_m, meas_m). Devuelve dict con D por nodo."""
    by = defaultdict(list)
    for t, a, d, m in rows:
        if m > 0.01:
            by[(t, a, round(d, 4))].append(m - d)
    if not by:
        raise ValueError("sin filas validas")
    eq = []   # (tag, anchor, error_ticks, n)
    for (t, a, d), errs in by.items():
        eq.append((t, a, statistics.median(errs) / TICK_M, len(errs)))
    tags = sorted({e[0] for e in eq}); anchors = sorted({e[1] for e in eq})
    if len(anchors) < 2:
        raise ValueError("hacen falta >=2 anclas")
    names = [("T", t) for t in tags] + [("A", a) for a in anchors]
    idx = {n: i for i, n in enumerate(names)}
    n = len(names)
    # minimos cuadrados normales: sum (D_t + D_a - e)^2 + constraint mean(D_anchors)=0 (peso alto)
    ATA = [[0.0] * n for _ in range(n)]; ATb = [0.0] * n
    for t, a, e, w in eq:
        i, j = idx[("T", t)], idx[("A", a)]
        for p, q in ((i, i), (j, j), (i, j), (j, i)):
            ATA[p][q] += 1.0
        ATb[i] += e; ATb[j] += e
    big = 1e6
    for a in anchors:
        for b in anchors:
            ATA[idx[("A", a)]][idx[("A", b)]] += big / (len(anchors) ** 2)
    # eliminacion gaussiana
    M = [row[:] + [ATb[i]] for i, row in enumerate(ATA)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            raise ValueError("sistema singular: faltan pares tag-ancla")
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    D = {names[i]: M[i][n] / M[i][i] for i in range(n)}
    res = [e - (D[("T", t)] + D[("A", a)]) for t, a, e, w in eq]
    out = {"D_ticks": D, "n_equations": len(eq),
           "resid_rms_mm": math.sqrt(sum(r * r for r in res) / len(res)) * TICK_M * 1000,
           "pre_rms_mm": math.sqrt(sum(e * e for _, _, e, _ in eq) / len(eq)) * TICK_M * 1000}
    out["new_delay"] = {k: (None if current is None else int(round(current + v))) for k, v in D.items()}
    return out

# ---- selftest [SIMULADO]: timestamps con residuos tx/rx, formula APS013, ruido por trama
def ds_tof(Ra, Da, Rb, Db):
    return (Ra * Rb - Da * Db) / (Ra + Rb + Da + Db)

def sim_range(rng, d_m, tx_i, rx_i, tx_j, rx_j, ppm_i, ppm_j, sigma_m=0.06, p_out=0.02):
    tof = d_m / 299792458.0 / (1 / (499.2e6 * 128.0))
    da, db = rng.uniform(2e7, 4e7), rng.uniform(2e7, 4e7)
    # el reloj de cada nodo escala sus intervalos
    ci, cj = 1 + ppm_i * 1e-6, 1 + ppm_j * 1e-6
    t1 = 0.0; r1 = tof; tb = r1 + db; ra = tb + tof; t2 = ra + da; r2 = t2 + tof
    nz = lambda: rng.gauss(0, sigma_m / TICK_M / 2)
    A_tx1 = (t1 - tx_i) * ci; B_rx1 = (r1 + rx_j) * cj + nz(); B_tx = (tb - tx_j) * cj
    A_rx = (ra + rx_i) * ci + nz(); A_tx2 = (t2 - tx_i) * ci; B_rx2 = (r2 + rx_j) * cj + nz()
    est = ds_tof(A_rx - A_tx1, A_tx2 - A_rx, B_rx2 - B_tx, B_tx - B_rx1)
    m = est * TICK_M
    if rng.random() < p_out:
        m += rng.choice([-1, 1]) * rng.uniform(0.3, 1.0)
    return m

def selftest():
    rng = random.Random(7)
    ok = True
    # residuos "verdaderos" por unidad (ticks); tx y rx distintos
    truth = {("T", 1): (60, 20), ("T", 2): (-35, 10), ("A", 1): (10, 15), ("A", 2): (-20, -5),
             ("A", 3): (35, 12), ("A", 4): (-25, -22)}
    # k: error de 1 nodo con tx=rx=100 -> D=100 ticks
    e = sim_range(random.Random(1), 3.0, 100, 100, 0, 0, 0, 0, sigma_m=0, p_out=0)
    k_ok = abs(e - 3.0 - 100 * TICK_M) < 1e-3
    print("%s  modelo: tx_i=rx_i=100 ticks -> error de rango = D_i*4.69 mm (%.1f mm esperado %.1f mm)"
          % ("PASS" if k_ok else "FAIL", (e - 3.0) * 1000, 100 * TICK_M * 1000)); ok &= k_ok
    rows = []
    for (kt, tg), (tx_t, rx_t) in [(k, v) for k, v in truth.items() if k[0] == "T"]:
        for (ka, an), (tx_a, rx_a) in [(k, v) for k, v in truth.items() if k[0] == "A"]:
            for d in (2.0, 3.0, 5.0):
                for _ in range(200):
                    m = sim_range(rng, d, tx_t, rx_t, tx_a, rx_a, rng.uniform(-20, 20), rng.uniform(-20, 20))
                    rows.append((tg, an, d, m))
    r = solve(rows, current=16385)
    D = r["D_ticks"]
    Dt = {k: (v[0] + v[1]) / 2 for k, v in truth.items()}
    a_mean = sum(Dt[k] for k in Dt if k[0] == "A") / 4
    # verdad con la convencion (media de anclas = 0)
    exp = {k: (Dt[k] - a_mean if k[0] == "A" else Dt[k] + a_mean) for k in Dt}
    worst = max(abs(D[k] - exp[k]) for k in D)
    c1 = worst < 3.0
    print("%s  recupera D por unidad: peor error %.2f ticks (%.1f mm) con +-20 ppm, 6 cm de ruido, 2%% outliers; n=%d filas"
          % ("PASS" if c1 else "FAIL", worst, worst * TICK_M * 1000, len(rows))); ok &= c1
    c2 = r["pre_rms_mm"] > 100 and r["resid_rms_mm"] < 5
    print("%s  RMS de sesgo por par: antes %.1f mm -> residuo del ajuste %.1f mm"
          % ("PASS" if c2 else "FAIL", r["pre_rms_mm"], r["resid_rms_mm"])); ok &= c2
    # tras aplicar: nuevos residuos reales
    rows2 = []
    for (kt, tg) in [k for k in truth if k[0] == "T"]:
        for (ka, an) in [k for k in truth if k[0] == "A"]:
            for d in (2.5, 4.0):   # distancias NO usadas para calibrar
                tx_t, rx_t = truth[(kt, tg)]; tx_a, rx_a = truth[(ka, an)]
                dT, dA = D[("T", tg)], D[("A", an)]
                for _ in range(200):
                    m = sim_range(rng, d, tx_t - dT, rx_t - dT, tx_a - dA, rx_a - dA,
                                  rng.uniform(-20, 20), rng.uniform(-20, 20))
                    rows2.append(m - d)
    med = statistics.median(abs(x) for x in rows2)
    c3 = med < 0.02
    print("%s  validacion a 2.5 y 4.0 m (no usadas) tras aplicar: mediana |error| %.1f mm (< 20 mm)"
          % ("PASS" if c3 else "FAIL", med * 1000)); ok &= c3
    # singular
    try:
        solve([("1", "1", 3.0, 3.1)], None); c4 = False
    except ValueError:
        c4 = True
    print("%s  rechaza datos insuficientes (1 ancla)" % ("PASS" if c4 else "FAIL")); ok &= c4
    print("ANTENNA DELAY CAL [SIMULADO]: %s" % ("ALL PASS" if ok else "FAIL"))
    return 0 if ok else 1

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv", nargs="?"); ap.add_argument("--current", type=int, default=None,
        help="antenna delay configurado actualmente (ticks); la lib por defecto usa TX 0x3FCA y RX 0")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.csv:
        sys.exit(selftest())
    rows = []
    with open(a.csv) as f:
        for r in csv.DictReader(f):
            rows.append((r["tag"], r["anchor"], float(r["true_m"]), float(r["meas_m"])))
    r = solve(rows, a.current)
    print("pares: %d  sesgo RMS antes: %.1f mm  residuo ajuste: %.1f mm" % (r["n_equations"], r["pre_rms_mm"], r["resid_rms_mm"]))
    for (k, v) in sorted(r["D_ticks"].items()):
        print("%s %s: D=%+.1f ticks (%+.1f mm) -> new_delay=%s" % (k[0], k[1], v, v * TICK_M * 1000, r["new_delay"][k]))
