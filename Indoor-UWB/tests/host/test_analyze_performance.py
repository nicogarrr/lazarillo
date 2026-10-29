#!/usr/bin/env python3
"""test_analyze_performance.py - invariantes A1-A6 sobre analyze_performance.py

Sintetiza CSVs controlados y verifica que las metricas reportadas son
numericamente correctas (RMSE, CEP95, frecuencia, drift) y que los casos
borde no rompen el script."""
import os, re, sys, tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from analyze_performance import analyze_uwb_data

fails = []
def check(name, cond):
    print(("OK  " if cond else "FAIL") + " " + name)
    if not cond: fails.append(name)

tmp = tempfile.mkdtemp()

def make_csv(path, n=1000, gt=(5.0, 3.0), sx=0.10, sy=0.05, freq=38.0, drift=0.0, seed=7):
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2025-11-25 12:00:00")
    ts = t0 + pd.to_timedelta(np.arange(n) * 1000.0 / freq, unit="ms")
    x = gt[0] + rng.normal(0, sx, n) + np.linspace(0, drift, n)
    y = gt[1] + rng.normal(0, sy, n)
    pd.DataFrame({"timestamp": ts.strftime("%Y-%m-%d %H:%M:%S.%f"), "x": x, "y": y}).to_csv(path, index=False)

def run_report(csv_path, gt=(5.0, 3.0)):
    out = os.path.join(tmp, "report.txt")
    analyze_uwb_data(csv_path, gt[0], gt[1], out)
    return open(out).read()

def val(rep, key):
    m = re.search(re.escape(key) + r":\s*([-0-9.]+)", rep)
    return float(m.group(1)) if m else None

# A1: metricas correctas con ruido gaussiano conocido
csv1 = os.path.join(tmp, "a1.csv"); make_csv(csv1)
rep = run_report(csv1)
rmse = val(rep, "RMSE (Root Mean Square Error)")
esperado = np.sqrt(0.10**2 + 0.05**2)
check("A1 RMSE ~= sqrt(sx^2+sy^2)", rmse is not None and abs(rmse - esperado) < 0.02)
check("A1 CEP95 presente y positivo", (val(rep, "CEP95 (95% Circular Error Prob)") or 0) > 0)
check("A1 frecuencia PC ~= 38 Hz", abs((val(rep, "PC Reception Frequency") or 0) - 38.0) < 1.0)
check("A1 drift ~ 0 sin deriva", abs(val(rep, "Drift X") or 99) < 3.0)

# A2: deriva lineal inyectada; la ventana de 380 muestras mide
# drift * (n-380)/n = 0.5 * 620/1000 = 0.31 m
csv2 = os.path.join(tmp, "a2.csv"); make_csv(csv2, drift=0.5)
rep2 = run_report(csv2)
dx = val(rep2, "Drift X")
check("A2 drift inyectado detectado (~31 cm por ventana)", dx is not None and 25.0 < dx < 37.0)

# A3: CSV en reposo -> error medio bajo y CEP95 acotado
csv3 = os.path.join(tmp, "a3.csv"); make_csv(csv3, sx=0.01, sy=0.01)
rep3 = run_report(csv3)
check("A3 RMSE bajo con ruido 1 cm", (val(rep3, "RMSE (Root Mean Square Error)") or 9) < 0.03)

# A4: CSV minimo (<2 filas) no rompe
csv4 = os.path.join(tmp, "a4.csv")
pd.DataFrame({"timestamp": ["2025-11-25 12:00:00"], "x": [5.0], "y": [3.0]}).to_csv(csv4, index=False)
out4 = os.path.join(tmp, "r4.txt")
try:
    analyze_uwb_data(csv4, 5.0, 3.0, out4)
    check("A4 CSV de 1 fila no lanza excepcion", True)
except Exception as e:
    check("A4 CSV de 1 fila no lanza excepcion", False)

# A5: columna device_timestamp ausente -> timing "Unavailable"
rep5 = run_report(csv1)
check("A5 sin device_timestamp -> Unavailable", "Unavailable or Invalid" in rep5)

# A6: ground truth desplazado 1 m -> mean error ~ 1 m
csv6 = os.path.join(tmp, "a6.csv"); make_csv(csv6, sx=0.02, sy=0.02)
rep6 = run_report(csv6, gt=(6.0, 3.0))
me = val(rep6, "Mean Position Error (Accuracy)")
check("A6 sesgo gt +1 m recuperado", me is not None and 0.9 < me < 1.1)

print(f"\n{len(fails)} fallos" if fails else "\nANALYZE_PERFORMANCE TESTS: ALL PASS")
sys.exit(1 if fails else 0)
