#!/usr/bin/env python3
"""Extrae la traza de cadencia (periodo entre ciclos, ms) de un CSV real.
Salida: un periodo por linea (ms, 1 decimal) + histograma a stderr.
Uso: extract_cadence.py CSV trace_out.txt"""
import csv, sys
import numpy as np
fp, out = sys.argv[1], sys.argv[2]
rows = list(csv.reader(open(fp)))
hdr = rows[0]
# columna de timestamp host: buscar 'time'/'timestamp'/'ts'
ts_col = next(i for i,h in enumerate(hdr) if any(k in h.lower() for k in ('time','ts','stamp')))
from datetime import datetime
def parse(v):
    try: return float(v)*1000.0 if float(v) < 1e6 else float(v)
    except ValueError:
        try: return datetime.fromisoformat(v).timestamp()*1000.0
        except ValueError: return None
vals = [parse(r[ts_col]) for r in rows[1:] if len(r)==len(hdr)]
vals = [v for v in vals if v is not None]
ts = np.array(vals)
d = np.diff(ts)
d = d[d > 0]
np.savetxt(out, d, fmt='%.1f')
qs = np.percentile(d,[5,25,50,75,95,99])
print(f"n={len(d)} med={np.median(d):.1f} std={d.std():.1f} "
      f"p5={qs[0]:.0f} p25={qs[1]:.0f} p75={qs[3]:.0f} p95={qs[4]:.0f} p99={qs[5]:.0f} max={d.max():.0f}", file=sys.stderr)
h,_ = np.histogram(d, bins=[0,40,60,80,100,150,200,300,500,1000,1e9])
print("hist ms [0-40,40-60,60-80,80-100,100-150,150-200,200-300,300-500,500-1000,>1000]:", h.tolist(), file=sys.stderr)
