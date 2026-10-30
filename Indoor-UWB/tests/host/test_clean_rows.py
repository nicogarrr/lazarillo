#!/usr/bin/env python3
"""Tests host de replay/clean_rows.py (SIMULADO: DataFrames sinteticos)."""
import os, sys, io
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "replay"))
from clean_rows import drop_unmeasured_rows, parse_fix_valid, gap_report
fails = []
def check(n, c):
    print(("OK  " if c else "FAIL"), n)
    if not c: fails.append(n)

fv = parse_fix_valid(pd.Series([True, False, 1, 0, "true", "False", "1", "0", "", np.nan, None, "maybe", 1.0, 0.0]))
check("fix_valid bool/0/1/str/NaN/raro", list(fv) == [True, False, True, False, True, False, True, False, None, None, None, None, True, False])
raw = "timestamp,x,y,z,fix_valid\n2026-01-01 00:00:01,1,1,1,True\n2026-01-01 00:00:02,1,1,1,False\n2026-01-01 00:00:03,,2,1,True\n2026-01-01 00:00:04,2,2,1,\n2026-01-01 00:00:05,3,3,1,True\n"
o, i = drop_unmeasured_rows(pd.read_csv(io.StringIO(raw)))
check("descarta fix_valid=False", i["fix_invalid"] == 1)
check("descarta x NaN", i["non_finite_xy"] == 1)
check("vacio (firmware antiguo) se conserva y se cuenta", len(o) == 3 and i["fix_unknown"] == 1)
df = pd.DataFrame({"timestamp": ["2026-01-01 00:00:01"]*3, "x": ["4", "abc", "true"], "y": [1, 1, 1], "z": ["x", 1, 1]})
o, i = drop_unmeasured_rows(df)
check("x/y no numericos: '4' vale 4.0, 'abc' y 'true' descartados", len(o) == 1 and o["x"].iloc[0] == 4.0 and i["non_finite_xy"] == 2)
check("z no numerica -> NaN, no 0.0 inventado", np.isnan(o["z"].iloc[0]) and i["z_non_finite"] == 1)
legacy = pd.DataFrame({"timestamp": ["2026-01-01 00:00:01", "2026-01-01 00:00:02"], "x": [1.0, 2.0], "y": [1.0, 2.0]})
o2, i2 = drop_unmeasured_rows(legacy)
check("CSV antiguo ordenado sin fix_valid: mismas filas, sin reordenar", i2["kept"] == 2 and not i2["reordered"] and list(o2["x"]) == [1.0, 2.0])
unord = pd.DataFrame({"timestamp": ["2026-01-01 00:00:10", "2026-01-01 00:00:02", "2026-01-01 00:00:2", "2026-01-01 00:00:09"], "x": [1.0, 2.0, 3.0, 4.0], "y": 1.0})
o3, i3 = drop_unmeasured_rows(unord)
check("orden por timestamp PARSEADO (no texto: '00:00:2' < '00:00:09'), estable", i3["reordered"] and list(o3["x"]) == [2.0, 3.0, 4.0, 1.0])
bt = pd.DataFrame({"timestamp": ["no", "2026-01-01 00:00:01"], "x": [1.0, 2.0], "y": 1.0})
o4, i4 = drop_unmeasured_rows(bt)
check("timestamp invalido descartado", i4["bad_timestamp"] == 1 and len(o4) == 1)
g = gap_report([0, 50, 100, 1100, 1150])
check("gap_report: hueco de 1000 ms detectado", g["n_gaps"] == 1 and g["gap_max_ms"] == 1000.0)
print("%d fallos" % len(fails)); sys.exit(1 if fails else 0)
